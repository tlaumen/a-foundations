"""De adapter voor `DFoundationsModel`, van GEOLib-model tot resultaat.

De verwachte waarden komen uit de uitvoer van D-Foundations 25.1 in de .fod-bestanden.
"""
import re
import warnings
from pathlib import Path

import pytest

pytest.importorskip("geolib", reason="pip install d-geolib")

from geolib.geometry import Point
from geolib.models import DFoundationsModel
from geolib.models.dfoundations import piles as gp
from geolib.models.dfoundations import profiles as gprof
from geolib.models.dfoundations.dfoundations_model import (BearingPilesModel, CalculationOptions,
                                                           CalculationType)
from geolib.models.dfoundations.internal import LoadSettlementCurve, ReductionConeResistanceEnum
from geolib.models.dfoundations.internal import Bool
from geolib.soils import Soil
from geolib.soils.soil import SoilType

from a_foundations import bearing as dp
from a_foundations.bearing import geolib as ga
from fod import Fod, blocks, table
from test_benchmarks import DATA, EXCAVATED, FILES, KN, PRELIM, VERIF, VERIF_TOL

DESIGN = ["Tutorial-4c", "Tutorial-4f"]


def load(path) -> DFoundationsModel:
    model = DFoundationsModel()
    model.parse(Path(path))
    return model


def used_beta(name) -> dict[str, float]:
    """beta uit het resultaat; zo telt de afleesfout van figuur 7.i niet mee in de vergelijking."""
    f = Fod(FILES[name])
    known = {f.piles[ip].name: e["beta"] for ip, _, e in f.preliminary()}
    return known or {p.name: 0.88 for p in f.piles if name == "bm1-4"}


# ------------------------------------------------------------------ omzetting van bestanden
@pytest.mark.parametrize("name", sorted(FILES))
def test_conversion_equals_independent_reader(name):
    """Zelfde invoer als de losse tekstlezer in fod.py, die GEOLib niet gebruikt."""
    converted, f = ga.convert(load(FILES[name])), Fod(FILES[name])
    assert converted.profiles == f.profiles
    assert converted.piles == f.piles
    assert converted.tip_levels == [m["tip"] for m in f.meta]
    assert converted.options.surcharge == f.surcharge


@pytest.mark.parametrize("name", ["bm1-2", "bm1-6b", "Tutorial-4c"])
def test_input_and_dump_file_give_same_input(name):
    assert ga.convert(load(DATA / f"{name}.foi")) == ga.convert(load(DATA / f"{name}.fod"))


# ------------------------------------------------------------------ resultaten
@pytest.mark.parametrize("name", PRELIM)
def test_preliminary_results(name):
    f, rel = Fod(FILES[name]), EXCAVATED.get(name, 0.0)
    got = {(r.pile, r.cpt, r.level): r
           for r in ga.calculate(load(FILES[name]), beta=used_beta(name))}
    expected = list(f.preliminary())
    assert len(got) == len(expected)
    for ip, ic, e in expected:
        r = got[f.piles[ip].name, f.profiles[ic].name, e["level"]]
        for value, key, slack in ((r.rb_cal_max, "rb", KN), (r.rs_cal_max, "rs", KN),
                                  (r.rc_cal_max, "rc", 1.01), (r.rc_d, "rcd", 1.51),
                                  (r.fnk_k, "fk", KN), (r.fnk_d, "fd", KN),
                                  (r.rc_net_d, "net", 2.01)):
            assert abs(value - e[key]) <= slack + rel * abs(e[key]), (r.pile, r.level, key)


@pytest.mark.parametrize("name", VERIF)
def test_verification_results(name):
    """Rb, Rs en Rc;d (dus ook xi en gamma) op het paalpuntniveau van elke sondering."""
    f, tol = Fod(FILES[name]), VERIF_TOL.get(name, 0.0005)
    got = {r.cpt: r for r in ga.calculate(load(FILES[name]), beta=used_beta(name))}
    names = [p.name for p in f.profiles]
    for ic, rb, rs, _ in f.verification():
        r = got[names[ic]]
        assert r.level == f.meta[ic]["tip"]
        assert r.rb_cal_max == pytest.approx(rb, rel=tol, abs=0.1)
        assert r.rs_cal_max == pytest.approx(rs, rel=tol, abs=0.1)
    for row in table(blocks(f.text, "MAX SHAFT AND POINT")[0]):
        if row[1] == "GT1B":
            total = float(row[2]) + float(row[3])
            assert got[names[int(row[0]) - 1]].rc_d == pytest.approx(total, rel=tol, abs=0.1)


@pytest.mark.parametrize("name", DESIGN)
def test_design_results(name):
    f = Fod(FILES[name])
    got = {(r.cpt, r.level): r for r in ga.calculate(load(FILES[name]))}
    rows = list(f.design())
    assert len(got) == len(rows)
    for ic, level, rb, rs in rows:
        r = got[f.profiles[ic].name, level]
        assert r.rb_cal_max == pytest.approx(rb, rel=3e-4, abs=0.01)
        assert r.rs_cal_max == pytest.approx(rs, rel=5e-4, abs=0.01)


@pytest.mark.parametrize("name", ["Tutorial-4a", "Tutorial-4b"])
def test_own_levels_for_net_capacity_option(name):
    """D-Foundations zoekt hier het puntniveau; op dat niveau moet de kern hetzelfde geven."""
    model = load(DATA / f"{name}.fod")
    with pytest.raises(ga.UnsupportedModel):
        ga.calculate(model)
    checked = 0
    for block in blocks(Fod(DATA / f"{name}.fod").text, "PILE"):
        pile = re.search("PileName = (.*)", block)[1].strip()
        for row in table(blocks(block, "NET RESULTS")[0]):
            level, rb_d, rs_d, fnk_d, net = map(float, row[1:6])
            if rb_d + rs_d == 0:
                continue
            r = next(x for x in ga.calculate(model, levels=[level]) if x.pile == pile)
            assert r.rc_d == pytest.approx(rb_d + rs_d, abs=1.1)
            assert r.fnk_d == pytest.approx(fnk_d, abs=KN)
            assert r.rc_net_d == pytest.approx(net, abs=1.7)
            checked += 1
    assert checked


def test_group_area_is_passed_on():
    for r in ga.calculate(load(FILES["bm1-2"]), group_area=11.4):
        assert r.fnk_d == pytest.approx(444.133, abs=0.002)


def test_fixed_level_option_uses_level_of_each_profile():
    model = load(FILES["Tutorial-1"])
    data = model.datastructure.dumpfile.input_data
    data.calculationtype.sub_calculationtype = CalculationType.BEARING_CAPACITY_AT_FIXED_PILETIP_LEVELS
    results = ga.calculate(model)
    assert [(r.cpt, r.level) for r in results[:2]] == [("01", -27.28), ("02", -27.56)]


@pytest.mark.parametrize("name", ["bm1-6b", "bm1-10", "bm1-16", "Tutorial-1"])
def test_calculated_beta(name):
    """Zonder opgegeven beta wijkt Rb hooguit 0,7 % af van D-Foundations."""
    f = Fod(FILES[name])
    got = {(r.pile, r.cpt, r.level): r.rb_cal_max for r in ga.calculate(load(FILES[name]))}
    for ip, ic, e in f.preliminary():
        value = got[f.piles[ip].name, f.profiles[ic].name, e["level"]]
        assert value == pytest.approx(e["rb"], rel=7e-3, abs=KN)


def test_model_is_not_changed():
    model = load(DATA / "bm1-6b.foi")
    before = model.model_dump_json()
    ga.calculate(model, beta=used_beta("bm1-6b"))
    assert model.model_dump_json() == before


# ------------------------------------------------------------------ model via de GEOLib-API
def _soil(name, kind, dry, wet, phi, d50):
    s = Soil(name=name, soil_type_nl=kind)
    s.soil_weight_parameters.unsaturated_weight.mean = dry
    s.soil_weight_parameters.saturated_weight.mean = wet
    s.mohr_coulomb_parameters.friction_angle.mean = phi
    s.soil_classification_parameters.d_50 = d50
    return s


SOILS = {"Gravel": (SoilType.GRAVEL, 21, 21, 37, .3), "Sand": (SoilType.SAND, 18, 20, 35, .3),
         "Loam": (SoilType.SILT, 13, 13, 22, .2), "Clay": (SoilType.CLAY, 15, 15, 25, .2),
         "Peat": (SoilType.PEAT, 11, 11, 20, .2)}


def _api_pile(cls, name, low, alpha_p, alpha_s, alpha_clay, adhesion, beta, s, **size):
    kind = gp.BasePileType
    return cls(
        pile_name=name,
        pile_type=kind.USER_DEFINED_LOW_VIBRATING if low else kind.USER_DEFINED_VIBRATING,
        pile_class_factor_shaft_sand_gravel=alpha_s, pile_class_factor_tip=alpha_p,
        preset_pile_class_factor_shaft_clay_silt_peat=gp.BasePileTypeForClaySiltPeat.USER_DEFINED,
        pile_class_factor_shaft_clay_silt_peat=alpha_clay, elasticity_modulus=2e7,
        load_settlement_curve=LoadSettlementCurve.ONE, user_defined_pile_type_as_prefab=True,
        use_manual_reduction_for_qc=False, characteristic_adhesion=adhesion,
        overrule_pile_tip_shape_factor=True, pile_tip_shape_factor=beta,
        overrule_pile_tip_cross_section_factors=True, pile_tip_cross_section_factor=s, **size)


def build_api_model() -> DFoundationsModel:
    """bm1-6b, maar dan opgebouwd met uitsluitend de openbare GEOLib-API."""
    model = DFoundationsModel()
    model.set_model(BearingPilesModel(is_rigid=False, factor_xi3=1.0, factor_xi4=1.0),
                    CalculationOptions(calculationtype=CalculationType.INDICATION_BEARING_CAPACITY,
                                       trajectory_begin=-25, trajectory_end=-26,
                                       trajectory_interval=1))
    for name, (kind, dry, wet, phi, d50) in SOILS.items():
        model.add_soil(_soil(name, kind, dry, wet, phi, d50))
    steps = [("Gravel", 10), ("Sand", 7), ("Loam", 5), ("Clay", 2), ("Peat", 1)] * 2
    data, layers = [], []
    for i, (name, qc) in enumerate(steps):
        top = -2.5 * i
        data += [{"z": top, "qc": qc}, {"z": top - 2.499 if i < 9 else -30.0, "qc": qc}]
        layers.append({"name": f"Layer ({i + 1})", "material": name, "top_level": top,
                       "excess_pore_pressure_top": 0.0, "excess_pore_pressure_bottom": 0.0,
                       "ocr_value": 1.0, "reduction_cone_resistance": 0.0})
    model.add_profile(gprof.Profile(
        name="CPT 1", location=Point(x=1, y=1), phreatic_level=-1, pile_tip_level=-14.2,
        cpt=gprof.CPT(cptname="CPT 1", groundlevel=0.0, measured_data=data,
                      timeorder_type=gprof.TimeOrderType.CPT_EXCAVATION_INSTALL),
        excavation=gprof.Excavation(
            reduction_of_cone_resistance=ReductionConeResistanceEnum.MANUAL,
            excavation_level=0.5),
        overconsolidation_ratio=5.0, top_of_positive_skin_friction=-12.5,
        bottom_of_negative_skin_friction=-12.5, layers=layers))
    where = gp.BearingPileLocation(point=Point(x=0, y=0), pile_head_level=0, surcharge=0,
                                   limit_state_str=1800, limit_state_service=1400)
    for low in (False, True):
        end = " low" if low else ""
        for pile in (
            _api_pile(gp.BearingRoundPile, "Round 550 user" + end, low, 1.3, .03, .02, 20,
                      .7, .8, diameter=.55),
            _api_pile(gp.BearingRoundTaperedPile, "Taper 550 user" + end, low, .6, .006, .006, 10,
                      1.3, 1.05, diameter_at_pile_tip=.55, increase_in_diameter=.02),
            _api_pile(gp.BearingRoundHollowPileWithClosedBase, "Hollow 550 user" + end, low, .53,
                      .0069, .0033, 10, .6, 1.5, external_diameter=.55, wall_thickness=.02),
            _api_pile(gp.BearingRoundPileWithLostTip, "LostTip 550 user" + end, low, .004, .001,
                      .002, 60, 1.0, 1.0, base_diameter=.55, pile_diameter=.43),
            _api_pile(gp.BearingRoundPileWithInSituFormedBase, "DrivenBase user" + end, low, .4,
                      .025, .03, 80, .8, .9, base_diameter=.55, pile_diameter=.43,
                      base_height=.6),
        ):
            model.add_pile_if_unique(pile, where)
    return model


def _check_against_bm1_6b(results):
    f = Fod(FILES["bm1-6b"])
    expected = {(f.piles[ip].name, e["level"]): e for ip, _, e in f.preliminary()}
    assert len(results) == 20
    for r in results:
        e = expected[r.pile, r.level]
        for value, key, slack in ((r.rb_cal_max, "rb", KN), (r.rs_cal_max, "rs", KN),
                                  (r.rc_d, "rcd", 1.51), (r.fnk_d, "fd", KN)):
            assert abs(value - e[key]) <= slack, (r.pile, r.level, key, value, e[key])


def test_model_built_with_geolib_api_matches_dfoundations():
    _check_against_bm1_6b(ga.calculate(build_api_model()))


def test_api_model_survives_writing_and_reading(tmp_path):
    model = build_api_model()
    path = tmp_path / "model.foi"
    model.serialize(path)
    _check_against_bm1_6b(ga.calculate(load(path)))


# ------------------------------------------------------------------ grenzen
def test_unsupported_input_is_refused():
    for name in ("bm1-19a.fod", "Tutorial-8.foi"):      # Almere-regels, trekpalen
        with pytest.raises(ga.UnsupportedModel):
            ga.calculate(load(DATA / name))
    for option in ("use_almere_rules", "use_interaction_model", "is_overrule_excavation"):
        model = build_api_model()
        setattr(model.input.calculation_options, option, Bool.TRUE)
        with pytest.raises(ga.UnsupportedModel):
            ga.convert(model)


def test_empty_model_and_wrong_beta_are_refused():
    with pytest.raises(ga.UnsupportedModel):
        ga.convert(DFoundationsModel())
    with pytest.raises(ValueError, match="unknown pile"):
        ga.calculate(build_api_model(), beta={"bestaat niet": 1.0})


def test_warns_for_ignored_input():
    model = build_api_model()
    model.profiles.profiles[0].layers[2].excess_pore_pressure_top = 5.0
    with pytest.warns(UserWarning, match="excess pore pressure"):
        ga.convert(model)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        ga.convert(build_api_model())
