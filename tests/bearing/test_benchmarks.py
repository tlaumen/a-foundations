"""Vergelijking met D-Foundations 25.1 (dumpbestanden uit de testsuite van GEOLib).

Geen benchmark gebruikt letterlijk de optie "fixed pile tip levels". De voorontwerpbestanden
(optie "indication") geven dezelfde grootheden per sondering en puntniveau; de
verificatiebestanden geven Rb en Rs op het puntniveau van de sondering.
"""
from pathlib import Path

import pytest

from a_foundations import bearing as dp
from fod import Fod

DATA = Path(__file__).parent / "benchmarks"
ADAPTER_ONLY = {"bm1-19a", "Tutorial-4a", "Tutorial-4b"}   # zie test_geolib_adapter.py
FILES = {p.stem: p for p in sorted(DATA.glob("*.fod")) if p.stem not in ADAPTER_ONLY}
KN = 0.58            # uitvoer is afgerond op hele kN, plus 0,08 numeriek verschil
# ontgraving: toegestane relatieve afwijking van Rs
EXCAVATED = {"bm1-11a": 0.01, "bm1-11b": 0.01, "bm1-11f": 0.01, "bm1-12a": 0.02, "bm1-12b": 0.02}
PRELIM = [n for n, p in FILES.items() if "PRELIMINARY DESIGN RESULTS" in p.read_text("latin-1")]
VERIF = [n for n, p in FILES.items() if "MAX SHAFT AND POINT" in p.read_text("latin-1")
         and "VERIFICATION DESIGN RESULTS" not in p.read_text("latin-1")]
VERIF_TOL = {"bm1-14a": 0.001, "bm1-14b": 0.001, "bm1-13": 0.001}


def compare_preliminary(name):
    f = Fod(FILES[name])
    for ip, ic, e in f.preliminary():
        pile = f.piles[ip]
        assert pile.tip_shape_factor() == pytest.approx(e["s"], abs=0.0051)
        assert pile.tip_beta() == pytest.approx(e["beta"], abs=0.0051)
        # figuur 7.i is afgelezen; de rest van de kern wordt los van die afleesfout getoetst
        pile = pile.replace(beta=e["beta"])
        opt = dp.Options(xi=e["xi"], gamma_b=e["gb"], gamma_s=e["gs"], surcharge=f.surcharge)
        r = dp.bearing_capacity(f.profiles[ic], pile, e["level"], opt)
        for key, val in (("rb", r.rb_cal_max), ("rs", r.rs_cal_max), ("rc", r.rc_cal_max),
                         ("rcd", r.rc_d), ("fk", r.fnk_k), ("net", r.rc_net_d)):
            # D-Foundations rondt Rb en Rs af en rekent daarmee verder; deze kern niet.
            # De marge is de grootst mogelijke opgetelde afronding.
            slack = {"rc": 1.01, "rcd": 1.51, "net": 2.01}.get(key, KN)
            yield (pile.name, ic, e["level"], key), e[key], val, slack


@pytest.mark.parametrize("name", PRELIM)
def test_preliminary(name):
    rel = EXCAVATED.get(name, 0.0)
    rows = list(compare_preliminary(name))
    assert rows
    bad = [(k, e, round(v, 1)) for k, e, v, s in rows if abs(v - e) > s + rel * abs(e)]
    assert not bad, f"{len(bad)}/{len(rows)}: {bad[:10]}"


@pytest.mark.parametrize("name", ["Tutorial-4c", "Tutorial-4f"])
def test_design_real_cpts(name):
    """Echte sonderingen, 21 en 41 puntniveaus, resultaten in drie decimalen."""
    f = Fod(FILES[name])
    rows = list(f.design())
    assert len(rows) == {"Tutorial-4c": 42, "Tutorial-4f": 82}[name]
    for ic, level, rb, rs in rows:
        r = dp.bearing_capacity(f.profiles[ic], f.design_pile, level)
        assert r.rb_cal_max == pytest.approx(rb, rel=3e-4, abs=0.01)
        assert r.rs_cal_max == pytest.approx(rs, rel=5e-4, abs=0.01)


def test_true_minimum_is_separate_and_never_higher():
    f = Fod(FILES["Tutorial-1"])
    lower = 0
    for ip, ic, e in f.preliminary():
        pile = f.piles[ip]
        pile = pile.replace(beta=e["beta"])
        std = dp.tip_resistance(f.profiles[ic], pile, e["level"])
        low = dp.tip_resistance(f.profiles[ic], pile, e["level"], rule=dp.DepthRule.TRUE_MINIMUM)
        assert low.qb <= std.qb + 1e-9
        lower += low.qb < std.qb * 0.999
    assert lower == 5
    assert dp.Options().depth_rule is dp.DepthRule.DFOUNDATIONS


@pytest.mark.parametrize("name", VERIF)
def test_verification(name):
    f = Fod(FILES[name])
    used = [l for l in f.text.splitlines() if ": Pile type = " in l][-1].split(" = ")[1].strip()
    pile = next((p for p in f.piles if p.name == used), f.piles[0])
    tol = VERIF_TOL.get(name, 0.0005)
    for ic, rb, rs, (beta, _) in f.verification():
        assert pile.tip_beta() == pytest.approx(beta, abs=0.0051)
        pile = pile.replace(beta=beta)
        r = dp.bearing_capacity(f.profiles[ic], pile, f.meta[ic]["tip"])
        assert r.rb_cal_max == pytest.approx(rb, rel=tol, abs=0.1)
        assert r.rs_cal_max == pytest.approx(rs, rel=tol, abs=0.1)


def _fnk_range(name):
    f = Fod(FILES[name])
    return f, [float(l.split("=")[0]) for l in f.text.splitlines() if "value Fs;nk;d" in l]


@pytest.mark.parametrize("name, cpt, area", [("bm1-2", 0, 11.4), ("bm1-8", 0, 12.0),
                                             ("Tutorial-3a", 0, 4.0)])
def test_group_negative_friction(name, cpt, area):
    """Rekenwaarde per paal in een groep; Tutorial-3a heeft een raster van 2 x 2 m."""
    f, values = _fnk_range(name)
    pile, prof = f.piles[0], f.profiles[cpt]
    pile = pile.replace(beta=1.0)
    opt = dp.Options(group_area=area, surcharge=f.surcharge)
    r = dp.bearing_capacity(prof, pile, f.meta[cpt]["tip"], opt)
    assert r.fnk_d == pytest.approx(1.2 * r.fnk_k)
    assert min(abs(r.fnk_d - v) for v in values) < 0.002


def test_group_tends_to_single_pile():
    f = Fod(FILES["bm1-8"])
    p, pile = f.profiles[0], f.piles[0]
    single = dp.negative_friction(p, pile, -12.5, 25)
    assert dp.group_negative_friction(p, pile, -12.5, 1e7, 25) == pytest.approx(single, rel=1e-4)
    assert dp.group_negative_friction(p, pile, -12.5, 0.1, 25) <= 0.1 * dp.effective_stress(p, -12.5, 25)


def test_begemann_limits():
    f = Fod(FILES["bm1-14b"])
    p, pile = f.profiles[0], f.piles[0]
    p = p.replace(edge_distance=1e9)
    far = dp.shaft_resistance(p, pile, -15)
    near = []
    for b in (5.0, 2.0, 0.0):
        p = p.replace(edge_distance=b)
        near.append(dp.shaft_resistance(p, pile, -15))
    p = p.replace(excavation_method=dp.ExcavationMethod.SAFE)
    assert far == pytest.approx(dp.shaft_resistance(p, pile, -15))
    assert far < near[0] < near[1] < near[2]


@pytest.mark.parametrize("n, name, rigid", [(1, "bm1-21", False), (2, "Tutorial-1", False),
                                            (3, "bm1-1a", False), (2, "Tutorial-3b", True)])
def test_xi(n, name, rigid):
    text = FILES[name].read_text("latin-1")
    used = float(text.split("Ksi3Used = ")[1].split()[0])
    assert dp.xi_factors(n, rigid)[0] == pytest.approx(used, abs=1e-4)


# ------------------------------------------------------- handberekening, los van benchmarks
SAND = dp.Layer(top=0, soil=dp.Soil.SAND, gamma_dry=18, gamma_sat=20, phi=30)


def test_constant_qc_by_hand():
    prof = dp.Profile(name="hand", z=[0, -30], qc=[10, 10], layers=[SAND], phreatic=0,
                      top_positive=-10, bottom_negative=0)
    pile = dp.Vibropaal(name="round", casing_diameter=0.5, base_plate_diameter=0.5, extraction_method="driven")
    r = dp.bearing_capacity(prof, pile, -15)
    assert r.rb_cal_max == pytest.approx(0.7 * 10000 * 3.14159265 / 4 * 0.25)
    assert r.rs_cal_max == pytest.approx(3.14159265 * 0.5 * 5 * 0.014 * 10000)


def test_cpt_too_short():
    prof = dp.Profile(name="kort", z=[0, -10], qc=[10, 10], layers=[SAND], phreatic=0,
                      top_positive=-5, bottom_negative=0)
    pile = dp.PrefabHeipaal(name="p", side=.4)
    with pytest.raises(ValueError, match="does not reach"):
        dp.bearing_capacity(prof, pile, -10)


# ----------------------------------------------------------- paalvoetvormfactor, figuur 7.i
@pytest.mark.parametrize("ratio, height, beta", [
    ((.55 / .43) ** 2, 0, .77), ((.55 / .43) ** 2, .6 / .55, .90),      # D-Foundations, bm1-6b
    ((.65 / .45) ** 2, .9 / (1.13 * .65), .88),                         # D-Foundations, bm1-4
    # stalen buispalen met voetplaat uit een funderingsadvies: 168/178, 219/229, 273/283, 324/334
    ((178 / 168) ** 2, 0, .89), ((229 / 219) ** 2, 0, .90), ((283 / 273) ** 2, 0, .91),
    ((334 / 324) ** 2, 0, .92),
    (1, 0, 1), (.9, 0, 1), (2.5, 2, 1), (2.5, 5, 1), (9, 0, .6),
])
def test_base_shape_factor(ratio, height, beta):
    assert dp.base_shape_factor(ratio, height) == pytest.approx(beta, abs=0.0051)


def test_base_shape_factor_is_monotone_and_continuous():
    ratios = [1 + i * .005 for i in range(500)]
    heights = [i * .01 for i in range(221)]
    grid = [[dp.base_shape_factor(x, h) for h in heights] for x in ratios]
    for row in grid:
        assert all(0 <= b - a < .02 for a, b in zip(row, row[1:]))
    for upper, lower in zip(grid, grid[1:]):
        assert all(-1e-12 <= a - b < .02 for a, b in zip(upper, lower))
