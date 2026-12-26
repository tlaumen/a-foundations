"""De paaltypen: verplichte invoer, vertaling naar de kern en vergelijking met D-Foundations."""
import json
from pathlib import Path
from typing import get_args

import pytest
from pydantic import TypeAdapter, ValidationError

from a_foundations import druk
from a_foundations.druk.modellen import GenericPile, Shape
from fod import Fod

DATA = Path(__file__).parent / "benchmarks"
KLASSEN = get_args(get_args(druk.Paal)[0])
PAAL = TypeAdapter(druk.Paal)
P = druk.PileClass
HEI = druk.Install.DRIVING

EIGEN = druk.EigenPaal(name="e", geometrie=druk.Rechthoek(breedte=1, lengte=3), alpha_p=.35,
                       alpha_s=.006, trillend=False, in_de_grond_gevormd=True)
VOORBEELDEN = [
    druk.PrefabHeipaal(name="p", zijde=.35),
    druk.Vibropaal(name="p", diameter_buis=.456, diameter_voetplaat=.48, trekmethode="heiend"),
    druk.SchroefpaalInGrondGevormd(name="p", diameter_schacht=.46, diameter_punt=.56),
    druk.SchroefpaalPrefabElementZonderGrout(name="p", diameter_schacht=.273, diameter_punt=.4),
    druk.SchroefpaalPrefabElementMetGrout(name="p", diameter_schacht=.273, diameter_punt=.4),
    druk.Avegaarpaal(name="p", diameter=.5),
    druk.BoorpaalSteunvloeistof(name="p", diameter=.8),
    druk.BoorpaalMetCasing(name="p", diameter=.3),
    druk.StalenBuispaalMetPunt(name="p", diameter=.273, installatie=HEI),
    druk.OpenStalenBuispaal(name="p", diameter=.508, wanddikte=.0125, installatie="vibrating"),
    druk.StalenProfiel(name="p", hoogte=.3, breedte=.3, lijfdikte=.011, flensdikte=.019,
                       installatie="pressing"),
    druk.HoutenPaalRecht(name="p", diameter=.15, installatie=HEI),
    druk.HoutenPaalTaps(name="p", diameter_punt=.13, tapsheid=.01, installatie=HEI),
    druk.AnkerpaalTypeA(name="p", diameter=.18, afgeperst=True),
    druk.AnkerpaalTypeB(name="p", diameter=.18, afgeperst=False),
    druk.AnkerpaalTypeC(name="p", diameter=.18),
    druk.AnkerpaalTypeD(name="p", diameter=.18),
    druk.AnkerpaalTypeE(name="p", diameter=.18),
    EIGEN,
]
SAND = druk.Layer(top=0, soil="sand", gamma_dry=18, gamma_sat=20, phi=30)
PROFILE = druk.Profile(name="S", z=[0, -30], qc=[10, 10], layers=[SAND], phreatic=-1,
                       top_positive=-5, bottom_negative=-5, ocr=2)


@pytest.mark.parametrize("paal", VOORBEELDEN, ids=lambda p: p.paaltype)
def test_every_type_calculates_and_survives_json(paal):
    text = paal.model_dump_json()
    back = PAAL.validate_json(text)
    assert back == paal and type(back) is type(paal)
    assert "paaltype" in json.loads(text)
    r = druk.bearing_capacity(PROFILE, paal, -12)
    assert r.rb_cal_max > 0 and r.rs_cal_max > 0
    assert r == druk.bearing_capacity(PROFILE, paal.to_generic(), -12)


def test_examples_cover_all_types_and_classes():
    assert {type(p) for p in VOORBEELDEN} == set(KLASSEN)
    seen = {p.pile_class for p in VOORBEELDEN}
    seen |= {VOORBEELDEN[1].replace(trekmethode="trillend").pile_class,
             VOORBEELDEN[13].replace(afgeperst=False).pile_class,
             VOORBEELDEN[14].replace(afgeperst=True).pile_class,
             EIGEN.replace(trillend=True).pile_class}
    assert seen == set(P)


# -------------------------------------------------------------------- groutschil en voet
def test_grout_diameter_is_the_mean():
    prefab = druk.SchroefpaalPrefabElementMetGrout(name="p", diameter_schacht=.3, diameter_punt=.5)
    grond = druk.SchroefpaalInGrondGevormd(name="p", diameter_schacht=.3, diameter_punt=.5)
    assert prefab.diameter_grout == pytest.approx(.4)
    for paal in (prefab, grond):
        g = paal.to_generic()
        assert (g.d, g.shaft_d, g.beta) == (.5, pytest.approx(.4), 1)
        assert g.pile_class.factors.code == "B4"
        assert paal.replace(beta=.9).to_generic().beta == .9
    a, b = (druk.bearing_capacity(PROFILE, p, -12) for p in (prefab, grond))
    assert a == b


def test_without_grout_the_shaft_itself_counts():
    paal = druk.SchroefpaalInGrondGevormd(name="p", diameter_schacht=.3, diameter_punt=.5,
                                          groutinjectie=False)
    assert paal.to_generic().shaft_d == .3
    grout = paal.replace(groutinjectie=True)
    ratio = [druk.shaft_resistance(PROFILE, p, -12) for p in (grout, paal)]
    assert ratio[0] / ratio[1] == pytest.approx(.4 / .3)


def test_beta_is_calculated_unless_given():
    f = druk.base_shape_factor
    grond = druk.SchroefpaalInGrondGevormd(name="p", diameter_schacht=.46, diameter_punt=.56)
    vibro = druk.Vibropaal(name="p", diameter_buis=.4, diameter_voetplaat=.45, trekmethode="heiend")
    # met grout en bij een teruggewonnen buis met (punt/buis)^2 <= 1,5 is beta 1
    assert grond.paalvoetvormfactor == 1
    assert grond.replace(groutinjectie=False).paalvoetvormfactor == 1
    assert vibro.paalvoetvormfactor == 1
    assert grond.replace(diameter_punt=.65).paalvoetvormfactor == 1
    # daarboven, en als de buis of het element achterblijft, geldt figuur 7.i
    assert grond.replace(diameter_punt=.65, groutinjectie=False).paalvoetvormfactor \
        == f((.65 / .46) ** 2) < .7
    assert vibro.replace(diameter_voetplaat=.52).paalvoetvormfactor == f((.52 / .4) ** 2) < .8
    prefab = druk.SchroefpaalPrefabElementZonderGrout(name="p", diameter_schacht=.46,
                                                      diameter_punt=.56)
    staal = druk.StalenBuispaalMetPunt(name="p", diameter=.273, diameter_voetplaat=.283,
                                       installatie=HEI)
    assert prefab.paalvoetvormfactor == f((.56 / .46) ** 2) < .82
    assert staal.paalvoetvormfactor == pytest.approx(.91, abs=.005)
    for paal in (grond, vibro, prefab, staal):
        eigen = paal.replace(beta=.5)
        assert eigen.paalvoetvormfactor == .5
        assert druk.bearing_capacity(PROFILE, eigen, -12).tip.beta == .5


# --------------------------------------------------------------------------- foute invoer
@pytest.mark.parametrize("klasse, velden, tekst", [
    (druk.PrefabHeipaal, {}, "zijde"),
    (druk.PrefabHeipaal, dict(zijde=.3, installatie="vibrating"), "Extra inputs"),
    (druk.Vibropaal, dict(diameter_buis=.4, diameter_voetplaat=.4), "trekmethode"),
    (druk.SchroefpaalPrefabElementMetGrout, dict(diameter_schacht=.5, diameter_punt=.4), "smaller"),
    (druk.StalenBuispaalMetPunt, dict(diameter=.3), "installatie"),
    (druk.OpenStalenBuispaal, dict(diameter=.3, wanddikte=.01), "installatie"),
    (druk.OpenStalenBuispaal, dict(diameter=.3, wanddikte=.15, installatie=HEI), "wanddikte"),
    (druk.StalenProfiel, dict(hoogte=.3, breedte=.3, lijfdikte=.01, flensdikte=.01), "installatie"),
    (druk.StalenProfiel, dict(hoogte=.3, breedte=.3, lijfdikte=.01, flensdikte=.15,
                              installatie=HEI), "flenzen"),
    (druk.HoutenPaalRecht, dict(diameter=.2), "installatie"),
    (druk.HoutenPaalTaps, dict(diameter_punt=.2, tapsheid=.01), "installatie"),
    (druk.AnkerpaalTypeA, dict(diameter=.2), "afgeperst"),
])
def test_missing_or_wrong_input_is_refused(klasse, velden, tekst):
    with pytest.raises(ValidationError, match=tekst):
        klasse(name="p", **velden)


def test_eigen_paal():
    with pytest.raises(ValidationError, match="vorm"):
        EIGEN.replace(geometrie=dict(vorm="driehoek"))
    high = EIGEN.replace(geometrie=druk.RondMetVoet(diameter_schacht=.3, diameter_punt=.5,
                                                    voethoogte=1.0))
    assert high.to_generic().tip_beta() == 1
    # eigen factoren gelijk aan de norm geven dezelfde uitkomst
    prefab = druk.PrefabHeipaal(name="e", zijde=.29)
    own = EIGEN.replace(geometrie=druk.Rechthoek(breedte=.29, lengte=.29), alpha_p=.7,
                        alpha_s=.01, trillend=True, in_de_grond_gevormd=False, installatie=HEI)
    assert druk.bearing_capacity(PROFILE, own, -12) == druk.bearing_capacity(PROFILE, prefab, -12)


# ------------------------------------------------------------------ tegen D-Foundations
def typed(g: GenericPile, beta: float):
    """Paaltype voor een paal uit een benchmark; None als er geen bij past."""
    kw = dict(name=g.name, adhesion=g.adhesion, qc3_reduction=g.qc3_reduction,
              use_pre_2025=g.use_pre_2025)
    c, s = g.pile_class, g.shape
    if c is P.PREFAB_HEIPAAL:
        return druk.PrefabHeipaal(zijde=g.a, **kw) if s is Shape.RECTANGULAR and g.a == g.b else None
    if c in (P.VIBROPAAL_HEIEND_GETROKKEN, P.VIBROPAAL_TRILLEND_GETROKKEN):
        return druk.Vibropaal(
            diameter_buis=g.shaft_d or g.d, diameter_voetplaat=g.d, beta=beta,
            trekmethode="heiend" if c is P.VIBROPAAL_HEIEND_GETROKKEN else "trillend",
            **kw) if not g.base_height else None
    if c in (P.SCHROEFPAAL_IN_GROND_GEVORMD, P.SCHROEFPAAL_PREFAB_ELEMENT_ZONDER_GROUT):
        k = druk.SchroefpaalPrefabElementZonderGrout
        if c is P.SCHROEFPAAL_IN_GROND_GEVORMD:
            k = druk.SchroefpaalInGrondGevormd
            kw["groutinjectie"] = False
        return k(diameter_schacht=g.shaft_d or g.d, diameter_punt=g.d, beta=beta, **kw)
    simple = {P.AVEGAARPAAL: druk.Avegaarpaal, P.BOORPAAL_STEUNVLOEISTOF: druk.BoorpaalSteunvloeistof,
              P.BOORPAAL_BLIJVENDE_CASING: druk.BoorpaalMetCasing,
              P.ANKERPAAL_TYPE_C: druk.AnkerpaalTypeC, P.ANKERPAAL_TYPE_D: druk.AnkerpaalTypeD,
              P.ANKERPAAL_TYPE_E: druk.AnkerpaalTypeE}
    if c in simple:
        return simple[c](diameter=g.d, **kw) if g.round else None
    if c.name.startswith("ANKERPAAL"):
        k = druk.AnkerpaalTypeA if "_A_" in c.name else druk.AnkerpaalTypeB
        return k(diameter=g.d, afgeperst="NIET" not in c.name, **kw)
    kw["installatie"] = g.install
    if c is P.STALEN_BUISPAAL_MET_PUNT:
        return druk.StalenBuispaalMetPunt(diameter=g.d, **kw)
    if c is P.OPEN_STALEN_BUISPAAL:
        return druk.OpenStalenBuispaal(diameter=g.d, wanddikte=(g.d - g.d_inner) / 2, **kw)
    if c is P.STALEN_PROFIEL and s is Shape.H_PROFILE:
        return druk.StalenProfiel(hoogte=g.a, breedte=g.b, lijfdikte=g.web, flensdikte=g.flange, **kw)
    if c is P.HOUTEN_PAAL_RECHT:
        return druk.HoutenPaalRecht(diameter=g.d, **kw)
    if c is P.HOUTEN_PAAL_TAPS:
        return druk.HoutenPaalTaps(diameter_punt=g.d, tapsheid=2 * g.taper, **kw)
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
            paal = typed(g, g.beta or e["beta"]) if g.s is None and g.alpha_p is None else None
            if paal is None:
                continue
            opt = druk.Options(xi=e["xi"], gamma_b=e["gb"], gamma_s=e["gs"], surcharge=f.surcharge)
            r = druk.bearing_capacity(f.profiles[ic], paal, e["level"], opt)
            seen.add(type(paal))
            for want, got in ((e["rb"], r.rb_cal_max), (e["rs"], r.rs_cal_max), (e["fk"], r.fnk_k)):
                if abs(want - got) > .58:
                    bad.append((path.stem, paal.name, e["level"], want, got))
    assert not bad, bad[:5]
    assert set(KLASSEN) - seen == {druk.EigenPaal, druk.SchroefpaalPrefabElementMetGrout}
