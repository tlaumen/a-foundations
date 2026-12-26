"""Adapter: .shi-bestanden en GEOLib-modellen moeten dezelfde som opleveren als D-Sheet Piling."""

import numpy as np
import pytest
from hulp import replace, solve
from shd import DATA, at_levels, read

from a_foundations.horizontaal.geolib import UnsupportedModel, calculate, convert as from_geolib
from a_foundations.horizontaal.geolib import read_shi

NAMES = ["Tutorial-13", "bm5-5", "bm1-12", "ComplexProjects09"]
pytestmark = pytest.mark.filterwarnings("ignore:bovenbelasting")


def k_of(bench):
    return {l.name: (l.k_top, l.k_bottom) for l in bench.model.layers}


def shi_text(name):
    return (DATA / f"{name}.shi").read_text(encoding="cp1252")


def from_shi(path, k=None):
    return read_shi(path, k_values=k)


def convert(tmp_path, text, k=None):
    path = tmp_path / "t.shi"
    path.write_text(text, encoding="cp1252")
    return from_shi(path, k)


@pytest.mark.parametrize("name", NAMES)
def test_shi_gives_the_benchmark_model(name):
    b = read(name)
    m = from_shi(DATA / f"{name}.shi", k_of(b))
    m = replace(m, sections=[replace(s, max_moment=None) for s in m.sections])
    assert m == b.model


@pytest.mark.parametrize("name", NAMES)
def test_parsed_geolib_model_equals_shi(name, tmp_path):
    dsp = pytest.importorskip("geolib.models.dsheetpiling")
    g = dsp.DSheetPilingModel()
    path = tmp_path / "utf8.shi"  # GEOLib leest alleen UTF-8, D-Sheet schrijft cp1252
    path.write_text(shi_text(name), encoding="utf-8")
    g.parse(path)
    k = k_of(read(name))
    assert from_geolib(g, k_values=k) == from_shi(DATA / f"{name}.shi", k)


@pytest.fixture
def ex():
    pytest.importorskip("geolib")
    import geolib_model
    return geolib_model


@pytest.mark.parametrize("name,size,tol_m,tol_u", [
    ("Tutorial-13", 0.05, 0.6, 0.02), ("bm5-5", 0.05, 0.2, 0.1), ("bm1-12", 0.25, 0.5, 0.05),
    ("ComplexProjects09", 0.05, 0.1, 0.01)])
def test_model_built_from_scratch_in_geolib(ex, name, size, tol_m, tol_u):
    """Zelfgebouwd GEOLib-model -> adapter -> rekenkern, naast D-Sheet Piling-uitvoer."""
    b = read(name)
    src = b.model
    kinds = {(True, False): "TRANSLATION", (False, True): "ROTATION",
             (True, True): "TRANSLATION_AND_ROTATION"}
    g = ex.build(
        src.top, [(s.bottom, s.EI, s.width) for s in src.sections],
        [(l.top, ex.soil(l.name, l.gamma_dry, l.gamma_sat, l.cohesion, l.phi, l.k_top))
         for l in src.layers], src.water_level,
        [(f.level, f.force) for f in src.forces], [(f.level, f.moment) for f in src.moments],
        src.normal_force, [(s.level, kinds[s.translation, s.rotation])
                           for s in src.rigid_supports],
        [(s.level, s.translation, s.rotation) for s in src.spring_supports])
    g.datastructure.input_data.water.unit_weight_of_water = src.gamma_water
    r = solve(from_geolib(g), size)
    assert calculate(g, element_size=size).max_moment == r.max_moment
    part = b.level < (-5.1 - 1e-6 if name == "ComplexProjects09" else 1e9)  # zonder hulpstuk
    assert np.abs(at_levels(r, r.moment, b) - b.moment)[part].max() < tol_m
    assert np.abs(at_levels(r, r.displacement, b) - b.displacement)[part].max() * 1e3 < tol_u


def test_geolib_default_curve_number_is_reported(ex):
    from geolib.models.dsheetpiling.settings import CurveSettings
    g = ex.build(0, [(-10, 1e4, 0.5)], [(0, ex.soil("a", 18, 20, 0, 30, 1e4))], 0, [(0, 5)])
    g.set_curve_settings(CurveSettings())
    with pytest.raises(UnsupportedModel, match="curve_number=1"):
        from_geolib(g)


def test_forgotten_k_bottom_warns(ex):
    s = ex.soil("a", 18, 20, 0, 30, 1e4)
    s.subgrade_reaction_parameters.k_1_bottom = None
    g = ex.build(0, [(-10, 1e4, 0.5)], [(0, s)], 0, [(0, 5)])
    with pytest.warns(UserWarning, match="k_1_bottom"):
        assert from_geolib(g).layers[0].k_bottom == 5


def test_only_loads_active_in_the_stage_count(ex):
    from geolib.models.dsheetpiling.loads import HorizontalLineLoad
    g = ex.build(0, [(-10, 1e4, 0.5)], [(0, ex.soil("a", 18, 20, 0, 30, 1e4))], 0, [(0, 5)])
    stage = g.datastructure.input_data.construction_stages.stages[0]
    g.add_load(HorizontalLineLoad(name="uit", level=0, load=99), 0)
    stage.horizontal_line_loads.remove("uit")
    assert [f.force for f in from_geolib(g).forces] == [5]


def test_menard_needs_k_values():
    with pytest.raises(UnsupportedModel, match="Menard"):
        from_shi(DATA / "Tutorial-13.shi")
    with pytest.raises(ValueError, match="onbekende"):
        from_shi(DATA / "Tutorial-13.shi", {"bestaat niet": 1})


def test_manual_earth_pressure_and_displacements_are_refused():
    with pytest.raises(UnsupportedModel, match="Ka/K0/Kp"):
        from_shi(DATA / "bm1-11.shi")
    with pytest.raises(UnsupportedModel, match="grondverplaatsingen"):
        from_shi(DATA / "bm4-14a.shi")


@pytest.mark.parametrize("old,new,match", [
    ("1 : Single pile", "0 : Sheet piling", "single pile"),
    ("1 : Elastic calculation = TRUE", "0 : Elastic calculation = FALSE", "plastische"),
    ("InputCalculationType=0", "InputCalculationType=2", "partiele"),
    ("         0             Use top displacement", "         1             Use top displacement",
     "paalkop"),
    ("  1       0.00       0.00\n", "  1       0.00      -0.50\n", "maaiveld"),
])
def test_unsupported_options_are_refused(tmp_path, old, new, match):
    text = shi_text("bm1-12")
    assert old in text
    with pytest.raises(UnsupportedModel, match=match):
        convert(tmp_path, text.replace(old, new))


def test_moment_capacity_and_reduction_factors(tmp_path):
    text = shi_text("bm1-12")
    for old, new in [("ReductionFactorEI=1.00", "ReductionFactorEI=0.50"),
                     ("ElementMaxCharacteristicMoment=0.00", "ElementMaxCharacteristicMoment=47.00"),
                     ("SheetPilingElementMaterialFactor=1.00",
                      "SheetPilingElementMaterialFactor=1.10")]:
        assert old in text
        text = text.replace(old, new)
    s = convert(tmp_path, text).sections[0]
    assert s.EI == pytest.approx(0.5e9)
    assert s.max_moment == pytest.approx(42.73, abs=0.01)  # zoals in het 22.2-rapport


def test_varying_normal_force_is_refused(tmp_path):
    text = shi_text("ComplexProjects09")
    assert "1517.00    1517.00    1517.00    1517.00" in text
    text = text.replace("1517.00    1517.00    1517.00    1517.00",
                        "1517.00    1517.00    1517.00     900.00")
    with pytest.raises(UnsupportedModel, match="constant"):
        convert(tmp_path, text, k_of(read("ComplexProjects09")))
