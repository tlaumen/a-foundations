"""Invoer, toetsen en meldingen."""
from math import exp, pi, radians, tan

import pytest
from pydantic import ValidationError

from a_foundations import bearing, shallow
from a_foundations.shallow import core

ZANDGROND = shallow.SoilType(name="Zand", gamma_dry=18, gamma_sat=20, phi=32.5)
KLEIGROND = shallow.SoilType(name="Klei", gamma_dry=16, gamma_sat=16, phi=20, cohesion=5, cu=40)
ZAND = shallow.Layer(top=0, soil=ZANDGROND)
KLEI = shallow.Layer(top=-1.5, soil=KLEIGROND)
POER = shallow.RectangularFooting(width=1, length=2, cast_in_situ=False)
STROOK = shallow.StripFooting(width=1, cast_in_situ=True)


def zand(top, phi):
    return shallow.Layer(top=top, soil=ZANDGROND.replace(name=f"Zand {phi}", phi=phi))


def model(**kw):
    kw.setdefault("loads", [shallow.Load(name="ugt", V=200)])
    return shallow.ShallowFoundationModel(**dict(layers=[ZAND], water_level=-1, foundation_level=-0.8, foundation=POER) | kw)


def drained(**kw):
    return model(**kw).calculate()[0].checks[0].resistance


def soorten(result):
    return [(t.kind.value, t.level) for t in result.checks]


def slope(*methods, berm=0.5, height=1.5):
    return shallow.Slope(berm=berm, length=3, height=height, methods=list(methods) or ["ground_level"])


def test_checks_for_sand_on_clay():
    r = model(layers=[ZAND, KLEI]).calculate()[0]
    assert soorten(r) == [("bearing_drained", -.8), ("punching_drained", -1.5),
                          ("punching_undrained", -1.5)]
    assert r.governing.unity_check == max(t.unity_check for t in r.checks)
    assert r.passes == (r.governing.unity_check <= 1)


def test_checks_on_clay():
    load = shallow.Load(name="a", V=50, H_b=5)
    r = model(layers=[KLEI.replace(top=0)], loads=[load]).calculate()[0]
    assert [s for s, _ in soorten(r)] == ["bearing_drained", "bearing_undrained",
                                          "sliding_drained", "sliding_undrained"]


@pytest.mark.parametrize("phi, top, expected", [
    (26.6, -1.5, False), (26.4, -1.5, True),        # meer dan 6 graden
    (20, -4, False),                                # onder de invloedsdiepte
    (40, -1.5, False),                              # sterker
])
def test_when_punching_is_checked(phi, top, expected):
    r = model(layers=[ZAND, zand(top, phi)]).calculate()[0]
    assert (("punching_drained", top) in soorten(r)) == expected


def test_punching_compares_with_all_layers_above():
    layers = [ZAND, zand(-1.2, 28), zand(-1.5, 24)]
    assert soorten(model(layers=layers).calculate()[0]) == [
        ("bearing_drained", -.8), ("punching_drained", -1.5)]


def test_width_and_length_can_be_swapped():
    a = shallow.Load(name="a", V=200, H_b=20, H_l=5, M_b=30, M_l=10)
    b = shallow.Load(name="a", V=200, H_b=5, H_l=20, M_b=10, M_l=30)
    turned = POER.replace(width=2, length=1)
    assert drained(loads=[a]) == pytest.approx(drained(loads=[b], foundation=turned))


def test_sign_of_the_load():
    def r(H, M):
        m = model(layers=[ZAND, KLEI], loads=[shallow.Load(name="a", V=200, H_b=H, M_b=M)])
        return next(t for t in m.calculate()[0].checks
                    if t.kind == "punching_drained").bearing_capacity.b_eff
    assert r(20, 20) == pytest.approx(r(-20, -20))
    assert r(-20, 20) > r(20, 20)                   # H stuurt de resultante terug


def test_load_is_used_as_given():
    a, b = model(loads=[shallow.Load(name=n, V=v, H_b=10) for n, v in (("a", 100), ("b", 90))]
                 ).calculate()
    slide = [next(t for t in r.checks if t.kind == "sliding_drained").resistance for r in (a, b)]
    assert slide[1] == pytest.approx(0.9 * slide[0])
    assert [r.load for r in (a, b)] == ["a", "b"]


def test_strip_along_its_length_is_reduced():
    along = drained(foundation=STROOK, loads=[shallow.Load(name="a", V=200, H_l=40)])
    across = drained(foundation=STROOK, loads=[shallow.Load(name="a", V=200, H_b=40)])
    assert across < along < drained(foundation=STROOK)


# ------------------------------------------------------------------------------------ talud
def test_slope_methods_and_the_highest_of_both():
    a, b, both = (drained(slope=slope(*m)) for m in
                  (["ground_level"], ["foundation_edge"], ["ground_level", "foundation_edge"]))
    assert a != b and both == max(a, b) and both < drained()
    # vlak onder maaiveld telt de dekking weinig: dan is B gunstiger
    each = {m: drained(slope=slope(m), foundation_level=-0.1) for m in ("ground_level", "foundation_edge")}
    r = model(slope=slope("ground_level", "foundation_edge"), foundation_level=-0.1).calculate()[0].checks[0]
    assert r.resistance == max(each.values())
    assert each[r.bearing_capacity.slope_method.value] == r.resistance


def test_slope_far_away_or_gentle_has_no_effect():
    assert drained(slope=slope(berm=20)) == drained()
    assert drained(slope=slope(height=0.9).replace(length=6)) == drained()    # flauwer dan phi'd/2


def test_foundation_below_the_toe():
    low = drained(slope=slope(height=0.6).replace(length=1), foundation_level=-0.8)
    lower_ground = [ZAND.replace(top=-0.6)]
    assert low == pytest.approx(drained(layers=lower_ground))


def test_too_steep_gives_a_warning(caplog):
    steep = drained(slope=shallow.Slope(berm=0, length=1, height=2))
    assert [(r.name, r.levelname) for r in caplog.records] == [("a_foundations.shallow", "WARNING")]
    assert "too steep" in caplog.text
    assert 0 <= steep < drained(slope=shallow.Slope(berm=0, length=4, height=2))


# -------------------------------------------------------------------- invloedsgrafiek en rest
def test_influence_graph():
    assert core._influence(30, 0) == pytest.approx((4.29, 1.59))
    assert core._influence(32.5, 0.5) == pytest.approx(((5.03 + 1.815) / 2, (1.745 + 0.62) / 2))
    assert core._influence(30, 3) == core._influence(30, 1)
    assert core._hv(core.INFLUENCE_UNDRAINED, 0.5) == pytest.approx((0.78, 0.55))


def eccentric(e, **kw):
    return model(loads=[shallow.Load(name="a", V=100, M_b=100 * e)], **kw).calculate()[0]


def test_large_eccentricity():
    """Boven B/3 geldt ook een glijvlak zonder dekking en met i = 1; de laagste telt."""
    small, large = eccentric(0.333), eccentric(0.334)
    assert not small.large_eccentricity and not small.messages
    assert large.large_eccentricity and "gevalideerd" in large.messages[0]
    a, b = (r.checks[0].bearing_capacity for r in (small, large))
    assert b.slip_below_foundation and b.overburden == 0 and b.resistance < 0.5 * a.resistance
    # met de hand: alleen het gewicht van de grond onder de fundering, want c = 0
    phi = radians(b.phi)
    nq = exp(pi * tan(phi)) * tan(pi / 4 + phi / 2) ** 2
    assert b.resistance == pytest.approx(
        b.b_eff * b.l_eff * 0.5 * b.gamma * b.b_eff * 2 * (nq - 1) * tan(phi) * (1 - 0.3 * b.b_eff / b.l_eff))


def test_large_eccentricity_undrained_and_round():
    r = eccentric(0.4, layers=[KLEI.replace(top=0)]).checks[1].bearing_capacity
    assert r.resistance == pytest.approx(r.b_eff * 2 * (pi + 2) * 40 / 1.35 * (1 + 0.2 * r.b_eff / 2))
    pad = shallow.CircularFooting(diameter=2, cast_in_situ=False)
    assert [eccentric(e, foundation=pad).large_eccentricity for e in (0.59, 0.61)] == [False, True]


def test_normal_slip_plane_can_still_govern():
    load = shallow.Load(name="a", V=100, M_b=35, H_b=45)
    r = model(loads=[load], foundation_level=0).calculate()[0]
    assert r.large_eccentricity and not r.checks[0].bearing_capacity.slip_below_foundation


@pytest.mark.parametrize("V, gap, expected", [
    (50, True, 20), (50, False, 2 * 40 / 1.35), (400, True, 2 * 40 / 1.35)])
def test_undrained_sliding_with_a_gap(V, gap, expected):
    load = shallow.Load(name="a", V=V, H_b=5)
    r = model(layers=[KLEI.replace(top=0)], loads=[load], gap_possible=gap).calculate()[0]
    assert r.checks[-1].kind == "sliding_undrained"
    assert r.checks[-1].resistance == pytest.approx(expected)
    assert any("0,4 Vd" in m and "gevalideerd" in m for m in r.messages) == (expected == 20)


def test_gap_does_not_matter_on_a_deeper_layer():
    m = model(layers=[ZAND, KLEI], loads=[shallow.Load(name="a", V=50, H_b=5)])
    assert m.calculate() == m.replace(gap_possible=False).calculate()


def test_messages():
    r = model(layers=[KLEI.replace(top=0), ZAND.replace(top=-1.2)], foundation_level=-0.8).calculate()[0]
    assert any("squeezing" in m for m in r.messages)
    assert not model().calculate()[0].messages
    assert any("dekking" in m for m in model(foundation_level=-3).calculate()[0].messages)
    assert any("stabiliteit" in m for m in model(slope=slope()).calculate()[0].messages)


def test_soil_from_druk_and_json():
    lay = bearing.Layer(top=0, soil="clay", gamma_dry=16, gamma_sat=16, phi=20)
    assert shallow.SoilType.from_bearing(lay, name="Klei", cohesion=5, cu=40) == KLEIGROND
    m = model(layers=[ZAND, KLEI], slope=slope())
    assert shallow.ShallowFoundationModel.model_validate_json(m.model_dump_json()) == m
    r = m.calculate()[0]
    assert shallow.Result.model_validate_json(r.model_dump_json()) == r


@pytest.mark.parametrize("change, match", [
    (dict(layers=[ZAND, shallow.Layer(top=-1, soil=ZANDGROND.replace(phi=30))]), "conflicting properties"),
    (dict(foundation_level=1), "ground level"), (dict(layers=[KLEI, ZAND]), "from top to bottom"),
    (dict(loads=[shallow.Load(name="a", V=1)] * 2), "unique name"),
    (dict(foundation=STROOK, loads=[shallow.Load(name="a", V=1, M_l=1)]), "strip footing"),
])
def test_wrong_input(change, match):
    with pytest.raises(ValidationError, match=match):
        model(**change)


def test_resultant_outside_the_foundation():
    with pytest.raises(ValueError, match="outside the foundation"):
        drained(loads=[shallow.Load(name="a", V=100, M_b=60)])
