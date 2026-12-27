"""Omzetten van en naar `druk`, afgeleide paaleigenschappen en JSON."""
import json
import logging
from math import atan, degrees, pi, radians, sqrt, tan

import numpy as np
import pytest
from pydantic import ValidationError

from a_foundations import druk
from a_foundations import horizontaal as h
from a_foundations.horizontaal import band

KLEI = druk.Layer(top=0, soil="clay", gamma_dry=15, gamma_sat=16, phi=17.5)
ZAND = druk.Layer(top=-10, soil="sand", gamma_dry=18, gamma_sat=20, phi=32.5, d50=.7)
PROFIEL = druk.Profile(name="S", z=[0, -30], qc=[1, 10], layers=[KLEI, ZAND], phreatic=-1,
                       top_positive=-10, bottom_negative=-10)
GEEN = dict(gamma_phi=1, gamma_c=1)
HEI = druk.Install.DRIVING


# ------------------------------------------------------------------------------- grond
def test_layer_goes_both_ways():
    lay = h.Layer.from_druk(ZAND, cohesion=2, k_top=4e4, gamma_phi=1.2, gamma_c=1.5)
    assert (lay.phi, lay.cohesion, lay.name) == (32.5, 2, "sand")
    assert lay.phi_d == pytest.approx(degrees(atan(tan(radians(32.5)) / 1.2)))
    assert lay.cohesion_d == pytest.approx(2 / 1.5)
    assert lay.to_druk("sand", d50=.7) == ZAND


def test_partial_factors_are_required_and_used():
    with pytest.raises(TypeError, match="gamma_phi"):
        h.Layer.from_druk(KLEI, cohesion=5, k_top=5600)

    def u(**f):
        lay = h.Layer.from_druk(KLEI, cohesion=5, k_top=5600, **f)
        return som([lay]).max_displacement

    # factoren geven hetzelfde als vooraf gereduceerde waarden
    low = KLEI.replace(phi=degrees(atan(tan(radians(17.5)) / 1.2)))
    direct = h.Layer.from_druk(low, cohesion=5 / 1.5, k_top=5600, **GEEN)
    assert u(gamma_phi=1.2, gamma_c=1.5) == pytest.approx(som([direct]).max_displacement)
    assert u(gamma_phi=1.2, gamma_c=1.5) > u(**GEEN)


def som(layers, force=80):
    return h.solve(h.PaalHorizontaalModel(
        top=0, sections=[h.PileSection(bottom=-15, EI=60000, width=.5)], layers=layers,
        water_level=-1, forces=[h.HorizontalForce(level=0, force=force)]))


def test_profile_goes_both_ways():
    layers = h.layers_from_druk(PROFIEL, cohesion=[5, 0], k_top=[5e3, 4e4], k_bottom=[8e3, None],
                                **GEEN)
    assert [(x.top, x.k_top, x.k_bottom) for x in layers] == [(0, 5e3, 8e3), (-10, 4e4, None)]
    assert h.layers_to_druk(layers, ["clay", "sand"]) == [KLEI, ZAND.replace(d50=.2)]
    with pytest.raises(ValueError, match="per laag"):
        h.layers_to_druk(layers, ["clay"])
    with pytest.raises(ValueError, match="per laag"):
        h.layers_from_druk(PROFIEL, cohesion=[5], k_top=[5e3, 4e4], **GEEN)


@pytest.mark.parametrize("level, tops", [(-4, [-4, -10]), (-10, [-10]), (-12, [-12]), (2, [0, -10])])
def test_excavated_profile_starts_at_the_excavation(level, tops):
    layers = h.layers_from_druk(PROFIEL.replace(excavation_level=level), cohesion=[5, 0],
                                k_top=[5e3, 4e4], **GEEN)
    assert [x.top for x in layers] == tops


# -------------------------------------------------------------------------------- paal
def rond(d):
    return pi / 64 * d ** 4


def buis(d, t):
    return rond(d) - rond(d - 2 * t)


ECM45, ECM20 = 22e6 * 5.3 ** .3, 22e6 * 2.8 ** .3
VOL = h.Beton(gescheurd=False)
S355 = h.Staal(klasse="S355", wanddikte=.01)
SCHROEF = dict(name="p", diameter_schacht=.3, diameter_punt=.45)


@pytest.mark.parametrize("paal, materiaal, EI, width", [
    (druk.PrefabHeipaal(name="p", zijde=.4), VOL, ECM45 * .4 ** 4 / 12, .4),
    (druk.PrefabHeipaal(name="p", zijde=.4), h.Beton(gescheurd=True), ECM45 * .4 ** 4 / 36, .4),
    (druk.PrefabHeipaal(name="p", zijde=.4), h.Beton(gescheurd=False, klasse="C20/25"),
     ECM20 * .4 ** 4 / 12, .4),
    (druk.Vibropaal(name="p", diameter_buis=.4, diameter_voetplaat=.45, trekmethode="heiend"),
     VOL, ECM20 * rond(.4), .4),
    (druk.SchroefpaalInGrondGevormd(**SCHROEF), VOL, ECM20 * rond(.3), .3),
    (druk.Avegaarpaal(name="p", diameter=.5), VOL, ECM20 * rond(.5), .5),
    (druk.BoorpaalSteunvloeistof(name="p", diameter=.8), VOL, ECM20 * rond(.8), .8),
    (druk.BoorpaalMetCasing(name="p", diameter=.3), VOL, ECM20 * rond(.3), .3),
    (druk.SchroefpaalPrefabElementMetGrout(**SCHROEF), S355, 210e6 * buis(.3, .01), .3),
    (druk.SchroefpaalPrefabElementZonderGrout(**SCHROEF), VOL, ECM45 * rond(.3), .3),
    (druk.StalenBuispaalMetPunt(name="p", diameter=.3, installatie=HEI), S355,
     210e6 * buis(.3, .01), .3),
    (druk.OpenStalenBuispaal(name="p", diameter=.5, wanddikte=.0125, installatie=HEI),
     h.Staal(klasse="S235"), 210e6 * buis(.5, .0125), .5),
    (druk.HoutenPaalRecht(name="p", diameter=.2, installatie=HEI), h.Hout(E=9000),
     9e6 * rond(.2), .2),
    (druk.HoutenPaalTaps(name="p", diameter_punt=.13, tapsheid=.01, installatie=HEI),
     h.Hout(E=9000), 9e6 * rond(.13), .13),
], ids=lambda x: getattr(x, "paaltype", ""))
def test_section_from_pile(paal, materiaal, EI, width):
    s = h.PileSection.from_druk(paal, bottom=-20, materiaal=materiaal)
    assert (s.EI, s.width, s.bottom) == (pytest.approx(EI), width, -20)
    assert s.to_druk() is paal
    assert any(n.startswith("EI = ") for n in s.notes)
    assert any(n.startswith("breedte = ") for n in s.notes)
    assert h.PileSection.model_validate_json(s.model_dump_json()) == s


def test_diagonal_only_changes_the_width():
    paal = druk.PrefabHeipaal(name="p", zijde=.4)
    recht, schuin = (h.PileSection.from_druk(paal, bottom=-20, materiaal=VOL, diagonaal=d)
                     for d in (False, True))
    assert schuin.EI == recht.EI and schuin.width == pytest.approx(.4 * sqrt(2))


def test_steel_section_moment_and_axis():
    # HEB 300: Iy = 25170 cm4, Iz = 8563 cm4, Wy = 1678 cm3 in de profieltabel, met afrondingen
    heb = druk.StalenProfiel(name="HEB 300", hoogte=.3, breedte=.3, lijfdikte=.011, flensdikte=.019,
                             installatie=HEI)
    y, z = (h.PileSection.from_druk(heb, bottom=-10, materiaal=h.Staal(klasse="S235"), buigas=b)
            for b in ("sterk", "zwak"))
    assert y.EI / 210e6 == pytest.approx(25170e-8, rel=.045)
    assert z.EI / 210e6 == pytest.approx(8563e-8, rel=.01)
    assert y.max_moment == pytest.approx(1678e-6 * 235e3, rel=.045)
    # de staalklasse bepaalt alleen het moment
    s460 = h.PileSection.from_druk(heb, bottom=-10, materiaal=h.Staal(klasse="S460"), buigas="sterk")
    assert s460.EI == y.EI and s460.max_moment == pytest.approx(y.max_moment * 460 / 235)
    own = h.PileSection.from_druk(heb, bottom=-10, materiaal=h.Staal(klasse="S460"), buigas="sterk",
                                  max_moment=99)
    assert own.max_moment == 99 and not any("toelaatbaar" in n for n in own.notes)


@pytest.mark.parametrize("paal, kw, tekst", [
    (druk.PrefabHeipaal(name="p", zijde=.4), {}, "Beton"),
    (druk.PrefabHeipaal(name="p", zijde=.4), dict(materiaal=S355), "Beton"),
    (druk.Avegaarpaal(name="p", diameter=.5), dict(materiaal=VOL, diagonaal=True), "diagonaal"),
    (druk.Avegaarpaal(name="p", diameter=.5), dict(materiaal=VOL, buigas="sterk"), "buigas"),
    (druk.StalenBuispaalMetPunt(name="p", diameter=.3, installatie=HEI),
     dict(materiaal=h.Staal(klasse="S355")), "wanddikte"),
    (druk.OpenStalenBuispaal(name="p", diameter=.5, wanddikte=.0125, installatie=HEI),
     dict(materiaal=S355), "wanddikte"),
    (druk.StalenProfiel(name="p", hoogte=.3, breedte=.3, lijfdikte=.011, flensdikte=.019,
                        installatie=HEI), dict(materiaal=S355), "buigas"),
    (druk.AnkerpaalTypeC(name="p", diameter=.2), dict(materiaal=S355), "zelf in"),
    (druk.EigenPaal(name="p", geometrie=druk.Rond(diameter=.3), alpha_p=.7, alpha_s=.01,
                    trillend=False, in_de_grond_gevormd=False), dict(materiaal=VOL), "zelf in"),
])
def test_missing_or_wrong_material(paal, kw, tekst):
    with pytest.raises(ValueError, match=tekst):
        h.PileSection.from_druk(paal, bottom=-10, **kw)


def test_assumptions_are_logged(caplog):
    paal = druk.PrefabHeipaal(name="Prefab", zijde=.4)
    with caplog.at_level(logging.INFO, "a_foundations"):
        s = h.PileSection.from_druk(paal, bottom=-20, materiaal=VOL)
        assert [r.message for r in caplog.records] == [f"Prefab: {n}" for n in s.notes]
        assert "C45/55 aangenomen" in caplog.text and caplog.records[0].levelname == "INFO"
        caplog.clear()
        h.PileSection.from_druk(paal, bottom=-20,
                                materiaal=h.Beton(gescheurd=False, klasse="C45/55"))
        assert "aangenomen" not in caplog.text


def test_manual_section():
    s = h.PileSection(bottom=-20, EI=5e4, width=.4)
    with pytest.raises(ValueError, match="paaltype"):
        s.to_druk()
    auto = h.PileSection.from_druk(druk.PrefabHeipaal(name="p", zijde=.4), bottom=-20,
                                   materiaal=VOL)
    assert "EI = 5" in auto.replace(EI=5).notes[-1]
    assert auto.replace(bottom=-21).notes == auto.notes
    with pytest.raises(ValidationError):
        h.PileSection(bottom=-20, ei=5e4, width=.4)


# -------------------------------------------------------------------- model en resultaat
def test_json_round_trip():
    lay = h.Layer.from_druk(KLEI, cohesion=5, k_top=5600, gamma_phi=1.2, gamma_c=1.5)
    m = h.PaalHorizontaalModel(top=0, water_level=-1, layers=[lay], forces=[h.HorizontalForce(level=0, force=5)],
                    sections=[h.PileSection.from_druk(druk.PrefabHeipaal(name="p", zijde=.4),
                                                      bottom=-15, materiaal=VOL)])
    r = h.solve(m)
    assert h.PaalHorizontaalModel.model_validate_json(m.model_dump_json()) == m
    assert h.Result.model_validate_json(r.model_dump_json()) == r
    json.loads(r.model_dump_json(), parse_constant=pytest.fail)
    assert h.PaalHorizontaalModel.model_json_schema() and h.Result.model_json_schema()
    assert r.max_displacement == r.displacement[0] and max(r.mobilisation) <= 1 + 1e-9


def test_failures_are_value_errors():
    assert issubclass(h.PileFailure, ValueError) and issubclass(h.NumericalError, ValueError)


# ------------------------------------------------------------------------ eigen oplosser
def test_band_solver_against_numpy():
    rng = np.random.default_rng(1)
    for n in (4, 7, 60):
        b = rng.normal(size=(4, n))
        b[0] += 12
        for d in (1, 2, 3):
            b[d, n - d:] = 0
        full, rhs = band._dense(b), rng.normal(size=n)
        assert band.solve(b, rhs) == pytest.approx(np.linalg.solve(full, rhs), rel=1e-10)
        assert band.is_positive_definite(b)
        b[0, n // 2] = -12                          # niet positief definiet
        assert not band.is_positive_definite(b)
        assert band.solve(b, rhs) == pytest.approx(np.linalg.solve(band._dense(b), rhs), rel=1e-9)
    with pytest.raises(band.SingularMatrix):
        band.solve(np.zeros((4, 5)), np.ones(5))


def test_calculate_is_solve():
    lay = h.Layer(top=0, gamma_dry=18, gamma_sat=20, phi=30, cohesion=0, k_top=2e4, gamma_phi=1, gamma_c=1)
    m = h.PaalHorizontaalModel(top=0, water_level=-1, layers=[lay],
                               forces=[h.HorizontalForce(level=0, force=5)],
                               sections=[h.PileSection(bottom=-10, EI=2e4, width=.3)])
    assert m.calculate() == h.solve(m)
    assert m.calculate(max_layer_thickness=.5) == h.solve(m, max_layer_thickness=.5)
