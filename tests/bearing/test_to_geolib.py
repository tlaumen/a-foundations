"""Van `bearing` naar een DFoundationsModel: heen en terug moet dezelfde uitkomst geven."""
import logging
from pathlib import Path

import pytest

pytest.importorskip("geolib")
from geolib.models import DFoundationsModel  # noqa: E402

from a_foundations import bearing  # noqa: E402
from a_foundations.bearing import geolib as ga  # noqa: E402
from a_foundations.bearing.models import DepthRule  # noqa: E402
from test_piles import VOORBEELDEN  # noqa: E402

CPTS = Path(__file__).parents[2] / "voorbeelden"
PALEN = [p.replace(name=p.pile_type) for p in VOORBEELDEN]
ROND = bearing.PrefabHeipaal(name="Prefab 290", side=.29)


def profile(n, **kw):
    cpt = bearing.Cpt.from_file(CPTS / f"sondering_{n}.gef")
    layers = [bearing.Layer(top=cpt.ground_level, soil="clay", gamma_dry=15, gamma_sat=15.5, phi=17.5),
              bearing.Layer(top=-11, soil="sand", gamma_dry=18, gamma_sat=20, phi=32.5, d50=.7)]
    base = dict(phreatic=-5, top_positive=-11, bottom_negative=-11, layers=layers)
    return bearing.Profile.from_cpt(cpt, **base | kw)


S1, S2 = profile(1), profile(2)


def reread(model, tmp_path):
    path = tmp_path / "model.foi"
    model.serialize(path)
    out = DFoundationsModel()
    out.parse(path)
    return out


def check(model, profiles, piles, levels, options=bearing.Options()):
    got = ga.calculate(model)
    want = {(p.name, s.name, level): bearing.bearing_capacity(s, p, level, options, n_cpts=len(profiles))
            for p in piles for s in profiles for level in levels}
    assert {(r.pile, r.cpt, r.level) for r in got} == set(want) and len(got) == len(want)
    for r in got:
        w = want[r.pile, r.cpt, r.level]
        for field in ("rb_cal_max", "rs_cal_max", "rc_d", "fnk_k", "fnk_d", "rc_net_d"):
            assert getattr(r, field) == pytest.approx(getattr(w, field), rel=1e-9, abs=1e-9), \
                (r.pile, r.cpt, field)


# ------------------------------------------------------------------------- heen en terug
def test_all_pile_types():
    model = ga.to_geolib([S1, S2], PALEN, tip_level=-14)
    check(model, [S1, S2], PALEN, [-14])


def test_all_pile_types_through_a_file(tmp_path):
    """Met maten op hele centimeters verandert er ook via het bestand niets."""
    piles = []
    for p in PALEN:
        g = p.to_generic()
        size = {n: max(round(getattr(g, n), 2), .01) for n in
                ("d", "shaft_d", "a", "b", "d_inner", "web", "flange", "taper") if getattr(g, n)}
        piles.append(g.replace(**size).replace(beta=round(g.tip_beta(), 2)) if g.shaft_d
                     else g.replace(**size))
    check(reread(ga.to_geolib([S1, S2], piles, tip_level=-14), tmp_path), [S1, S2], piles, [-14])


@pytest.mark.parametrize("change", [
    dict(ocr=2), dict(excavation_level=-7), dict(excavation_level=-7, excavation_reduction=False),
    dict(excavation_level=-7, excavation_method="begemann", edge_distance=3),
    dict(order="cpt_before_and_after_install"), dict(order="install_excavation_cpt"),
    dict(top_positive=-1e9),
], ids=str)
def test_profile_settings(change, tmp_path):
    profiles = [S1.replace(**change), S2.replace(**change)]
    piles = [ROND, bearing.Avegaarpaal(name="Avegaar", diameter=.5)]
    model = ga.to_geolib(profiles, piles, tip_level=-14)
    check(model, profiles, piles, [-14])
    check(reread(model, tmp_path), profiles, piles, [-14])


def test_manual_reduction_per_layer():
    s = S1.replace(layers=[S1.layers[0], S1.layers[1].replace(qc_reduction=20)])
    check(ga.to_geolib(s, ROND, tip_level=-14), [s], [ROND], [-14])
    with pytest.raises(ga.UnsupportedModel, match="qc_reduction"):
        ga.to_geolib(s.replace(excavation_level=-7), ROND, tip_level=-14)


@pytest.mark.parametrize("options", [
    dict(surcharge=5), dict(xi=1.2, gamma_b=1.1, gamma_s=1.3, gamma_fnk=1.4), dict(rigid=True),
    dict(qb_max=10, qcza_low=8, qcza_high=10),
], ids=str)
def test_options(options, tmp_path):
    options = bearing.Options(**options)
    model = ga.to_geolib([S1, S2], ROND, tip_level=-14, options=options)
    check(model, [S1, S2], [ROND], [-14], options)
    if not options.rigid:                    # xi3 / 1,1 heeft meer dan 2 decimalen
        check(reread(model, tmp_path), [S1, S2], [ROND], [-14], options)


def test_trajectory(tmp_path):
    model = ga.to_geolib([S1, S2], ROND, top=-13, bottom=-15, step=.5)
    levels = [-13, -13.5, -14, -14.5, -15]
    check(model, [S1, S2], [ROND], levels)
    check(reread(model, tmp_path), [S1, S2], [ROND], levels)


def test_pile_settings():
    piles = [ROND.replace(name="kleeflaag", adhesion=10, qc3_reduction=30, use_pre_2025=True),
             ROND.replace(name="alfa", alpha_p=.6, alpha_s=.009),
             bearing.Avegaarpaal(name="alfa klei", diameter=.5, alpha_s_clay=.02),
             VOORBEELDEN[-1].replace(name="eigen", alpha_s_clay=.01, s=.9)]
    check(ga.to_geolib(S1, piles, tip_level=-14), [S1], piles, [-14])


def test_converted_model_can_go_back():
    c = ga.convert(ga.to_geolib([S1, S2], PALEN, tip_level=-14))
    again = ga.to_geolib(c.profiles, c.piles, tip_level=-14)
    assert [r.rc_net_d for r in ga.calculate(again)] == [
        r.rc_net_d for r in ga.calculate(ga.to_geolib([S1, S2], PALEN, tip_level=-14))]


# ----------------------------------------------------------------------- wat er in staat
def test_norm_types_stay_norm_types():
    piles = {p.pile_name: p for p in ga.to_geolib(S1, PALEN, tip_level=-14).bearing_piles}
    assert piles["prefab_heipaal"].pile_type.name == "B1_PREFABRICATED_CONCRETE_PILE"
    assert piles["avegaarpaal"].pile_type.name == "B7_CONTINUOUS_FLIGHT_AUGER_PILE"
    assert piles["schroefpaal_in_grond_gevormd"].pile_type == 7           # met grout
    assert piles["schroefpaal_prefab_element_met_grout"].pile_type == 7
    assert piles["custom_pile"].pile_type.name.startswith("USER_DEFINED")
    zonder = bearing.SchroefpaalInGrondGevormd(name="p", shaft_diameter=.46, tip_diameter=.56,
                                               grout_injection=False)
    pile = ga.to_geolib(S1, zonder, tip_level=-14).bearing_piles[0]
    assert pile.pile_type == 6
    assert (pile.overrule_pile_tip_shape_factor, pile.pile_tip_shape_factor) == (1, 1.0)


def test_equal_soils_are_shared_and_defaults_not_overruled():
    model = ga.to_geolib([S1, S2], ROND, tip_level=-14)
    names = [s.name for s in model.soils.soil]
    assert names[-2:] == ["klei 1", "zand 1"] and len(set(names)) == len(names)
    options = model.input.calculation_options
    assert not any(getattr(options, n) for n in type(options).model_fields if n.endswith("_overruled"))


# ---------------------------------------------------------------------- meldingen en fouten
def test_rounding_is_logged(caplog):
    def messages():                          # GEOLib logt zelf ook
        return [r for r in caplog.records if r.name.startswith("a_foundations")]

    tube = bearing.OpenStalenBuispaal(name="Buis", diameter=.508, wall_thickness=.0125, installation="driving")
    with caplog.at_level(logging.INFO, "a_foundations"):
        ga.to_geolib(S1, ROND, tip_level=-14)
        assert not messages()
        ga.to_geolib(S1, tube, tip_level=-14)
    assert [r.levelname for r in messages()] == ["INFO"]
    assert "external_diameter 0.508 becomes 0.51" in caplog.text
    assert "internal_diameter 0.483 becomes 0.48" in caplog.text


@pytest.mark.parametrize("profiles, piles, kw, match", [
    ([S1, S1], ROND, {}, "profile"), (S1, [ROND, ROND], {}, "pile"), (S1, [], {}, "at least one"),
    (S1, ROND, dict(tip_level=None), "tip_level"), (S1, ROND, dict(top=-13, bottom=-15), "tip_level"),
    (S1, ROND, dict(tip_level=None, top=-13), "tip_level"),
    (S1, ROND, dict(tip_level=None, top=-15, bottom=-13), "bottom"),
])
def test_wrong_calls(profiles, piles, kw, match):
    with pytest.raises(ValueError, match=match):
        ga.to_geolib(profiles, piles, **dict(tip_level=-14) | kw)


@pytest.mark.parametrize("profiles, piles, options, match", [
    ([S1.replace(excavation_level=-7), S2.replace(excavation_level=-6)], ROND, {}, "excavation level"),
    ([S1.replace(excavation_level=-7), S2], ROND, {}, "excavation level"),
    ([S1, S2.replace(order="excavation_cpt_install")], ROND, {}, "order"),
    (S1.replace(far_edge_distance=5), ROND, {}, "far_edge"),
    (S1, ROND, dict(group_area=4), "group_area"),
    (S1, ROND, dict(depth_rule=DepthRule.TRUE_MINIMUM), "depth_rule"),
    (S1, ROND.replace(qc3_reduction=10), {}, "qc3_reduction"),
    (S1, bearing.OpenStalenBuispaal(name="b", diameter=.5, wall_thickness=.01, installation="driving",
                                    alpha_s=.01), {}, "CustomPile"),
])
def test_unsupported(profiles, piles, options, match):
    with pytest.raises(ga.UnsupportedModel, match=match):
        ga.to_geolib(profiles, piles, tip_level=-14, options=bearing.Options(**options))


def test_different_ground_levels_without_excavation():
    for order in ([S1, S2], [S2, S1]):
        check(ga.to_geolib(order, ROND, tip_level=-14), order, [ROND], [-14])
