"""De paaltypen: verplichte invoer, vertaling naar de kern en vergelijking met D-Foundations."""
import json
from pathlib import Path
from typing import get_args

import pytest
from pydantic import TypeAdapter, ValidationError

from a_foundations import bearing
from a_foundations.bearing.models import GenericPile, Shape
from fod import Fod

DATA = Path(__file__).parent / "benchmarks"
KLASSEN = get_args(get_args(bearing.Pile)[0])
PAAL = TypeAdapter(bearing.Pile)
P = bearing.PileClass
HEI = bearing.Install.DRIVING

EIGEN = bearing.CustomPile(name="e", geometry=bearing.Rectangular(width=1, length=3), alpha_p=.35,
                           alpha_s=.006, vibrating=False, cast_in_situ=True)
VOORBEELDEN = [
    bearing.PrefabHeipaal(name="p", side=.35),
    bearing.Vibropaal(name="p", casing_diameter=.456, base_plate_diameter=.48, extraction_method="driven"),
    bearing.SchroefpaalInGrondGevormd(name="p", shaft_diameter=.46, tip_diameter=.56),
    bearing.SchroefpaalPrefabElementZonderGrout(name="p", shaft_diameter=.273, tip_diameter=.4),
    bearing.SchroefpaalPrefabElementMetGrout(name="p", shaft_diameter=.273, tip_diameter=.4),
    bearing.Avegaarpaal(name="p", diameter=.5),
    bearing.BoorpaalSteunvloeistof(name="p", diameter=.8),
    bearing.BoorpaalMetCasing(name="p", diameter=.3),
    bearing.StalenBuispaalMetPunt(name="p", diameter=.273, installation=HEI),
    bearing.OpenStalenBuispaal(name="p", diameter=.508, wall_thickness=.0125, installation="vibrating"),
    bearing.StalenProfiel(name="p", height=.3, width=.3, web_thickness=.011, flange_thickness=.019,
                          installation="pressing"),
    bearing.HoutenPaalRecht(name="p", diameter=.15, installation=HEI),
    bearing.HoutenPaalTaps(name="p", tip_diameter=.13, taper=.01, installation=HEI),
    bearing.AnkerpaalTypeA(name="p", diameter=.18, pressure_grouted=True),
    bearing.AnkerpaalTypeB(name="p", diameter=.18, pressure_grouted=False),
    bearing.AnkerpaalTypeC(name="p", diameter=.18),
    bearing.AnkerpaalTypeD(name="p", diameter=.18),
    bearing.AnkerpaalTypeE(name="p", diameter=.18),
    EIGEN,
]
SAND = bearing.Layer(top=0, soil="sand", gamma_dry=18, gamma_sat=20, phi=30)
PROFILE = bearing.Profile(name="S", z=[0, -30], qc=[10, 10], layers=[SAND], phreatic=-1,
                          top_positive=-5, bottom_negative=-5, ocr=2)


@pytest.mark.parametrize("pile", VOORBEELDEN, ids=lambda p: p.pile_type)
def test_every_type_calculates_and_survives_json(pile):
    text = pile.model_dump_json()
    back = PAAL.validate_json(text)
    assert back == pile and type(back) is type(pile)
    assert "pile_type" in json.loads(text)
    r = bearing.bearing_capacity(PROFILE, pile, -12)
    assert r.rb_cal_max > 0 and r.rs_cal_max > 0
    assert r == bearing.bearing_capacity(PROFILE, pile.to_generic(), -12)


def test_examples_cover_all_types_and_classes():
    assert {type(p) for p in VOORBEELDEN} == set(KLASSEN)
    seen = {p.pile_class for p in VOORBEELDEN}
    seen |= {VOORBEELDEN[1].replace(extraction_method="vibrating").pile_class,
             VOORBEELDEN[13].replace(pressure_grouted=False).pile_class,
             VOORBEELDEN[14].replace(pressure_grouted=True).pile_class,
             EIGEN.replace(vibrating=True).pile_class}
    assert seen == set(P)


# -------------------------------------------------------------------- groutschil en voet
def test_grout_diameter_is_the_mean():
    prefab = bearing.SchroefpaalPrefabElementMetGrout(name="p", shaft_diameter=.3, tip_diameter=.5)
    soil = bearing.SchroefpaalInGrondGevormd(name="p", shaft_diameter=.3, tip_diameter=.5)
    assert prefab.grout_diameter == pytest.approx(.4)
    for pile in (prefab, soil):
        g = pile.to_generic()
        assert (g.d, g.shaft_d, g.beta) == (.5, pytest.approx(.4), 1)
        assert g.pile_class.factors.code == "B4"
        assert pile.replace(beta=.9).to_generic().beta == .9
    a, b = (bearing.bearing_capacity(PROFILE, p, -12) for p in (prefab, soil))
    assert a == b


def test_without_grout_the_shaft_itself_counts():
    pile = bearing.SchroefpaalInGrondGevormd(name="p", shaft_diameter=.3, tip_diameter=.5,
                                             grout_injection=False)
    assert pile.to_generic().shaft_d == .3
    grout = pile.replace(grout_injection=True)
    ratio = [bearing.shaft_resistance(PROFILE, p, -12) for p in (grout, pile)]
    assert ratio[0] / ratio[1] == pytest.approx(.4 / .3)


def test_beta_is_calculated_unless_given():
    f = bearing.base_shape_factor
    soil = bearing.SchroefpaalInGrondGevormd(name="p", shaft_diameter=.46, tip_diameter=.56)
    vibro = bearing.Vibropaal(name="p", casing_diameter=.4, base_plate_diameter=.45, extraction_method="driven")
    # met grout en bij een teruggewonnen buis met (punt/buis)^2 <= 1,5 is beta 1
    assert soil.base_shape_factor == 1
    assert soil.replace(grout_injection=False).base_shape_factor == 1
    assert vibro.base_shape_factor == 1
    assert soil.replace(tip_diameter=.65).base_shape_factor == 1
    # daarboven, en als de buis of het element achterblijft, geldt figuur 7.i
    assert soil.replace(tip_diameter=.65, grout_injection=False).base_shape_factor \
        == f((.65 / .46) ** 2) < .7
    assert vibro.replace(base_plate_diameter=.52).base_shape_factor == f((.52 / .4) ** 2) < .8
    prefab = bearing.SchroefpaalPrefabElementZonderGrout(name="p", shaft_diameter=.46,
                                                         tip_diameter=.56)
    staal = bearing.StalenBuispaalMetPunt(name="p", diameter=.273, base_plate_diameter=.283,
                                          installation=HEI)
    assert prefab.base_shape_factor == f((.56 / .46) ** 2) < .82
    assert staal.base_shape_factor == pytest.approx(.91, abs=.005)
    for pile in (soil, vibro, prefab, staal):
        eigen = pile.replace(beta=.5)
        assert eigen.base_shape_factor == .5
        assert bearing.bearing_capacity(PROFILE, eigen, -12).tip.beta == .5


# --------------------------------------------------------------------------- foute invoer
@pytest.mark.parametrize("strength_class, velden, text", [
    (bearing.PrefabHeipaal, {}, "side"),
    (bearing.PrefabHeipaal, dict(side=.3, installation="vibrating"), "Extra inputs"),
    (bearing.Vibropaal, dict(casing_diameter=.4, base_plate_diameter=.4), "extraction_method"),
    (bearing.SchroefpaalPrefabElementMetGrout, dict(shaft_diameter=.5, tip_diameter=.4), "narrower"),
    (bearing.StalenBuispaalMetPunt, dict(diameter=.3), "installation"),
    (bearing.OpenStalenBuispaal, dict(diameter=.3, wall_thickness=.01), "installation"),
    (bearing.OpenStalenBuispaal, dict(diameter=.3, wall_thickness=.15, installation=HEI), "wall thickness"),
    (bearing.StalenProfiel, dict(height=.3, width=.3, web_thickness=.01, flange_thickness=.01), "installation"),
    (bearing.StalenProfiel, dict(height=.3, width=.3, web_thickness=.01, flange_thickness=.15,
                                 installation=HEI), "flanges"),
    (bearing.HoutenPaalRecht, dict(diameter=.2), "installation"),
    (bearing.HoutenPaalTaps, dict(tip_diameter=.2, taper=.01), "installation"),
    (bearing.AnkerpaalTypeA, dict(diameter=.2), "pressure_grouted"),
])
def test_missing_or_wrong_input_is_refused(strength_class, velden, text):
    with pytest.raises(ValidationError, match=text):
        strength_class(name="p", **velden)


def test_eigen_paal():
    with pytest.raises(ValidationError, match="shape"):
        EIGEN.replace(geometry=dict(shape="driehoek"))
    high = EIGEN.replace(geometry=bearing.RoundWithBase(shaft_diameter=.3, tip_diameter=.5,
                                                        base_height=1.0))
    assert high.to_generic().tip_beta() == 1
    # eigen factoren gelijk aan de norm geven dezelfde uitkomst
    prefab = bearing.PrefabHeipaal(name="e", side=.29)
    own = EIGEN.replace(geometry=bearing.Rectangular(width=.29, length=.29), alpha_p=.7,
                        alpha_s=.01, vibrating=True, cast_in_situ=False, installation=HEI)
    assert bearing.bearing_capacity(PROFILE, own, -12) == bearing.bearing_capacity(PROFILE, prefab, -12)


# ------------------------------------------------------------------ tegen D-Foundations
def typed(g: GenericPile, beta: float):
    """Paaltype voor een paal uit een benchmark; None als er geen bij past."""
    kw = dict(name=g.name, adhesion=g.adhesion, qc3_reduction=g.qc3_reduction,
              use_pre_2025=g.use_pre_2025)
    c, s = g.pile_class, g.shape
    if c is P.PREFAB_HEIPAAL:
        return bearing.PrefabHeipaal(side=g.a, **kw) if s is Shape.RECTANGULAR and g.a == g.b else None
    if c in (P.VIBROPAAL_HEIEND_GETROKKEN, P.VIBROPAAL_TRILLEND_GETROKKEN):
        return bearing.Vibropaal(
            casing_diameter=g.shaft_d or g.d, base_plate_diameter=g.d, beta=beta,
            extraction_method="driven" if c is P.VIBROPAAL_HEIEND_GETROKKEN else "vibrating",
            **kw) if not g.base_height else None
    if c in (P.SCHROEFPAAL_IN_GROND_GEVORMD, P.SCHROEFPAAL_PREFAB_ELEMENT_ZONDER_GROUT):
        k = bearing.SchroefpaalPrefabElementZonderGrout
        if c is P.SCHROEFPAAL_IN_GROND_GEVORMD:
            k = bearing.SchroefpaalInGrondGevormd
            kw["grout_injection"] = False
        return k(shaft_diameter=g.shaft_d or g.d, tip_diameter=g.d, beta=beta, **kw)
    simple = {P.AVEGAARPAAL: bearing.Avegaarpaal, P.BOORPAAL_STEUNVLOEISTOF: bearing.BoorpaalSteunvloeistof,
              P.BOORPAAL_BLIJVENDE_CASING: bearing.BoorpaalMetCasing,
              P.ANKERPAAL_TYPE_C: bearing.AnkerpaalTypeC, P.ANKERPAAL_TYPE_D: bearing.AnkerpaalTypeD,
              P.ANKERPAAL_TYPE_E: bearing.AnkerpaalTypeE}
    if c in simple:
        return simple[c](diameter=g.d, **kw) if g.round else None
    if c.name.startswith("ANKERPAAL"):
        k = bearing.AnkerpaalTypeA if "_A_" in c.name else bearing.AnkerpaalTypeB
        return k(diameter=g.d, pressure_grouted="NIET" not in c.name, **kw)
    kw["installation"] = g.install
    if c is P.STALEN_BUISPAAL_MET_PUNT:
        return bearing.StalenBuispaalMetPunt(diameter=g.d, **kw)
    if c is P.OPEN_STALEN_BUISPAAL:
        return bearing.OpenStalenBuispaal(diameter=g.d, wall_thickness=(g.d - g.d_inner) / 2, **kw)
    if c is P.STALEN_PROFIEL and s is Shape.H_PROFILE:
        return bearing.StalenProfiel(height=g.a, width=g.b, web_thickness=g.web, flange_thickness=g.flange, **kw)
    if c is P.HOUTEN_PAAL_RECHT:
        return bearing.HoutenPaalRecht(diameter=g.d, **kw)
    if c is P.HOUTEN_PAAL_TAPS:
        return bearing.HoutenPaalTaps(tip_diameter=g.d, taper=2 * g.taper, **kw)
    return None


def test_types_against_dfoundations():
    """Rb, Rs en negatieve kleef per paaltype, met dezelfde marge als de kern."""
    seen, bad = set(), []
    for path in sorted(DATA.glob("*.fod")):
        if path.stem[:6] in ("bm1-11", "bm1-12", "bm1-19"):    # ontgraving, Almere
            continue
        f = Fod(path)
        for ip, ic, e in f.preliminary():
            g = f.piles[ip]
            pile = typed(g, g.beta or e["beta"]) if g.s is None and g.alpha_p is None else None
            if pile is None:
                continue
            opt = bearing.Options(xi=e["xi"], gamma_b=e["gb"], gamma_s=e["gs"], surcharge=f.surcharge)
            r = bearing.bearing_capacity(f.profiles[ic], pile, e["level"], opt)
            seen.add(type(pile))
            for want, got in ((e["rb"], r.rb_cal_max), (e["rs"], r.rs_cal_max), (e["fk"], r.fnk_k)):
                if abs(want - got) > .58:
                    bad.append((path.stem, pile.name, e["level"], want, got))
    assert not bad, bad[:5]
    assert set(KLASSEN) - seen == {bearing.CustomPile, bearing.SchroefpaalPrefabElementMetGrout}
