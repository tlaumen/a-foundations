"""Toetsen aan analytische oplossingen, evenwicht en grensgevallen."""
from math import exp, pi, sin

import numpy as np
import pytest

from a_foundations.horizontaal import NumericalError, PileFailure, brinch_hansen
from a_foundations.horizontaal.grond import effective_stress
from hulp import (HorizontalForce, Moment, PaalHorizontaalModel, PileSection, RigidSupport, SoilLayer,
                  SpringSupport, replace, solve)

STRONG = SoilLayer(0, 20, 20, 1e6, 30, 10000)          # bezwijkt niet
AIR = SoilLayer(0, 0, 0, 0, 0, 0)                      # geen grondreactie
CLAY = SoilLayer(0, 15, 15, 5, 17.5, 5000, 8000)
SAND = SoilLayer(-10, 18, 20, 0, 32.5, 40000)


def pile(layers=(CLAY, SAND), length=20.0, ei=60000.0, **kw):
    return PaalHorizontaalModel(0, [PileSection(-length, ei, 0.5)], list(layers), 0, **kw)


def test_long_beam_on_elastic_foundation():
    h, ei, kb = 50, 60000, 10000 * 0.5
    r = solve(pile([STRONG], 30, forces=[HorizontalForce(0, h)]))
    beta = (kb / 4 / ei) ** 0.25
    assert r.displacement[0] == pytest.approx(2 * h * beta / kb, rel=1e-3)
    assert abs(r.max_moment) == pytest.approx(h / beta * exp(-pi / 4) * sin(pi / 4), rel=1e-3)


def test_cantilever():
    r = solve(pile([AIR], 5, forces=[HorizontalForce(0, 10)], moments=[Moment(0, 3)],
                   rigid_supports=[RigidSupport(-5, True, True)]))
    assert r.displacement[0] == pytest.approx((10 * 5**3 / 3 - 3 * 5**2 / 2) / 60000, rel=1e-6)
    assert r.reactions[0].force == pytest.approx(-10, rel=1e-6)
    assert abs(r.reactions[0].moment) == pytest.approx(10 * 5 - 3, rel=1e-6)
    assert r.moment[-1] == pytest.approx(-(10 * 5 - 3), rel=1e-6)


def test_second_order_against_exact_beam_column():
    n, h, length, ei = 1000, 10, 5, 60000
    r = solve(pile([AIR], length, normal_force=n, forces=[HorizontalForce(0, h)],
                   rigid_supports=[RigidSupport(-length, True, True)]))
    kl = (n / ei) ** 0.5 * length
    assert r.displacement[0] == pytest.approx(h * length / n * (np.tan(kl) / kl - 1), rel=1e-5)


@pytest.mark.parametrize("factor,buckles", [(0.99, False), (1.01, True)])
def test_buckling_warning_at_euler_load(factor, buckles):
    euler = pi**2 * 60000 / (4 * 5**2)
    r = solve(pile([AIR], 5, normal_force=factor * euler, forces=[HorizontalForce(0, 1e-3)],
                   rigid_supports=[RigidSupport(-5, True, True)]))
    assert bool(r.warnings) == buckles


def test_spring_support():
    r = solve(pile([AIR], 5, forces=[HorizontalForce(0, 10)],
                   spring_supports=[SpringSupport(0, 2000), SpringSupport(-5, 1000)]))
    assert r.displacement[0] == pytest.approx(10 / 2000)
    assert r.reactions[0].force == pytest.approx(-10)


def test_equilibrium_and_moment_shear_relation():
    r = solve(pile(forces=[HorizontalForce(0, 80)], moments=[Moment(-3, 20)]))
    z, p = r.level.reshape(-1, 2), r.soil_pressure.reshape(-1, 2)
    soil = (p.mean(axis=1) * (z[:, 0] - z[:, 1])).sum() * 0.5
    assert r.plastic.any()
    assert soil == pytest.approx(80, rel=1e-6)
    assert r.shear[-1] == pytest.approx(0, abs=1e-6)
    assert r.moment[-1] == pytest.approx(0, abs=1e-4)
    ds = z[:, 0] - z[:, 1]
    slope = np.diff(r.moment.reshape(-1, 2), axis=1)[:, 0] / ds
    assert slope == pytest.approx(r.shear.reshape(-1, 2).mean(axis=1), abs=0.3)


def test_symmetry_and_soil_limit():
    a = solve(pile(forces=[HorizontalForce(0, 80)]))
    b = solve(pile(forces=[HorizontalForce(0, -80)]))
    assert a.displacement == pytest.approx(-b.displacement)
    assert (np.abs(a.soil_pressure) <= a.max_pressure + 1e-9).all()
    assert a.mobilisation.max() == pytest.approx(1)


def test_mesh_convergence():
    m = pile(forces=[HorizontalForce(0, 100)], normal_force=500)
    a, b = solve(m, 0.05), solve(m, 0.01)
    assert a.max_displacement == pytest.approx(b.max_displacement, rel=1e-3)
    assert a.max_moment == pytest.approx(b.max_moment, rel=1e-3)


def test_converges_up_to_failure_then_raises():
    short = pile([CLAY], 5)
    last, failed = 0, False
    for h in np.arange(2, 200, 2.0):
        try:
            u = solve(replace(short, forces=[HorizontalForce(0, h)])).max_displacement
        except PileFailure:
            failed = True
            break
        assert u > last
        last = u
    assert failed and h > 10
    with pytest.raises(PileFailure):
        solve(replace(short, forces=[HorizontalForce(0, 1000)]))


def test_unsupported_pile_raises():
    with pytest.raises(PileFailure):
        solve(pile([AIR], 5, forces=[HorizontalForce(0, 10)]))


def test_rounding_errors_are_detected():
    with pytest.raises((NumericalError, PileFailure)):
        solve(pile([replace(STRONG, k_top=1)], 5, ei=1e12, forces=[HorizontalForce(0, 1)]), 0.005)


def test_effective_stress_by_hand():
    layers = [SoilLayer(0, 17, 20, 0, 30, 1), SoilLayer(-4, 16, 16, 0, 20, 1, pore_top=0,
                                                       pore_bottom=10)]
    m = PaalHorizontaalModel(0, [PileSection(-10, 1, 1)], layers, -1, gamma_water=10)
    assert effective_stress(m, 0, np.array([-0.5, -1, -4])) == pytest.approx([8.5, 17, 47])
    # onderin: 17 + 60 + 96 - 90 - 10 = 73
    assert effective_stress(m, 1, np.array([-4.0, -10])) == pytest.approx([47, 73])
    m = replace(m, water_level=3)  # water boven maaiveld telt niet mee in de effectieve spanning
    assert effective_stress(m, 0, np.array([-4.0])) == pytest.approx([40])


def test_brinch_hansen_phi_zero_is_the_limit():
    assert brinch_hansen(0, 3, 0.5)[1] == pytest.approx(brinch_hansen(0.01, 3, 0.5)[1], rel=1e-3)
    assert brinch_hansen(0.01, 3, 0.5)[0] == pytest.approx(0, abs=0.01)
    assert brinch_hansen(0, 0, 0.5)[1] == pytest.approx(1 + pi / 2)


def test_allowable_moment_and_input_errors(tmp_path):
    m = pile(forces=[HorizontalForce(0, 80)])
    m = replace(m, sections=[replace(m.sections[0], max_moment=50)])
    r = solve(m)
    assert r.moment_utilisation == pytest.approx(abs(r.max_moment) / 50) and r.warnings
    r.to_csv(tmp_path / "uit.csv")
    assert len((tmp_path / "uit.csv").read_text().splitlines()) == len(r.level) + 1
    with pytest.raises(ValueError):
        solve(pile(forces=[HorizontalForce(1, 10)]))
    with pytest.raises(ValueError):
        solve(pile([SAND, CLAY]))
