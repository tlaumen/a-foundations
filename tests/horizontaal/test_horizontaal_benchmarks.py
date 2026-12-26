"""Vergelijking met D-Sheet Piling-uitvoer uit de GEOLib-testsuite."""
import numpy as np
import pytest
from hulp import solve
from shd import at_levels, read

from a_foundations.horizontaal.grond import layer_coefficients

# naam, factor op k, elementlengte, toleranties: M [kNm], V [kN], u [mm]
FULL = [
    ("Tutorial-13", 1, 0.05, 0.4, 0.4, 0.02),
    ("bm5-5", 1, 0.05, 0.1, 0.4, 0.07),
    ("bm1-12", 1, 0.25, 0.5, 0.01, 0.05),
    # Handmatige K0: de grond werkt aan twee kanten, dus 2k. Alleen een solvertest.
    ("bm1-11", 2, 0.05, 0.03, 0.02, 0.65),
    ("bm1-10", 2, 0.05, 0.02, 0.02, 0.25),
]


@pytest.mark.parametrize("name,factor,size,tol_m,tol_v,tol_u", FULL)
def test_lines_over_depth(name, factor, size, tol_m, tol_v, tol_u):
    b = read(name, factor)
    r = solve(b.model, size)
    assert np.abs(at_levels(r, r.moment, b) - b.moment).max() < tol_m
    assert np.abs(at_levels(r, r.shear, b) - b.shear).max() < tol_v
    assert np.abs(at_levels(r, r.displacement, b) - b.displacement).max() * 1e3 < tol_u
    assert not r.warnings


@pytest.mark.parametrize("name", ["Tutorial-13", "bm5-5", "bm1-12", "ComplexProjects09"])
def test_brinch_hansen_per_layer(name):
    b = read(name)
    for layer, (kq, kc), kp, cf in zip(b.model.layers, layer_coefficients(b.model), b.kp,
                                       b.fictive_cohesion):
        assert kq == pytest.approx(kp, abs=0.0051)
        # D-Sheet rapporteert c_fictief zodat 2 c_f sqrt(Kp) = c Kc
        assert layer.cohesion * kc / (2 * kq**0.5) == pytest.approx(cf, abs=0.0051)


def test_complex09_pile_below_buckling_stub():
    """Hulpstuk boven -5,1 m zit boven de kniklast; de echte paal eronder moet kloppen."""
    b = read("ComplexProjects09")
    r = solve(b.model)
    pile = b.level < -5.1 - 1e-6
    assert any("KNIK" in w for w in r.warnings)
    assert r.max_moment == pytest.approx(b.moment[np.abs(b.moment).argmax()], rel=1e-3)
    assert np.abs(at_levels(r, r.moment, b) - b.moment)[pile].max() < 0.1
    assert np.abs(at_levels(r, r.shear, b) - b.shear)[pile].max() < 0.02
    assert np.abs(at_levels(r, r.displacement, b) - b.displacement)[pile].max() < 2e-6
