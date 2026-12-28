import numpy as np
import pytest

from helpers import HorizontalForce, LateralPileModel, PileSection, SoilLayer, solve

from a_foundations.lateral.soil import spring_properties


def model(h=100, **kw):
    clay = SoilLayer(0, 15, 15, 5, 17.5, 5600, **kw)
    return LateralPileModel(0, [PileSection(-20, 61360, 0.5)],
                            [clay, SoilLayer(-10, 18, 20, 0, 32.5, 55000)], 0,
                            [HorizontalForce(0, h)], normal_force=500)


def test_off_by_default_and_no_effect_on_input():
    m = model()
    before = list(m.layers)
    assert solve(m).max_moment == pytest.approx(solve(m, max_layer_thickness=100).max_moment)
    solve(m, max_layer_thickness=0.5)
    assert m.layers == before


def test_layer_count_and_thickness():
    m = model().split_layers(3)
    assert [round(l.top, 3) for l in m.layers] == [0, -2.5, -5, -7.5, -10, -12.5, -15, -17.5]
    assert m.toe == -20


def test_k_and_pore_pressure_keep_their_course():
    m = model(k_bottom=9000, pore_top=2, pore_bottom=12)
    s = m.split_layers(0.7)
    z = np.linspace(-0.01, -9.99, 37)
    def k(mod):
        tops = np.array([l.top for l in mod.layers])
        return spring_properties(mod, z, np.array([(tops > v).sum() - 1 for v in z]))[0]
    assert k(s) == pytest.approx(k(m))
    last = [l for l in s.layers if l.top > -10][-1]
    assert (last.k_bottom, last.pore_bottom) == pytest.approx((9000, 12))


def test_thick_layer_overestimates_resistance_and_split_converges():
    u = [solve(model(), max_layer_thickness=t).max_displacement for t in (None, 1, 0.5, 0.25)]
    assert u[1] > 1.4 * u[0]
    assert u[2] == pytest.approx(u[3], rel=0.01)


def test_layers_below_toe_are_left_alone():
    m = model()
    m = m.replace(layers=[*m.layers, SoilLayer(-25, 18, 20, 0, 35, 1e5)])
    s = m.split_layers(1)
    assert s.layers[-1] == m.layers[-1] and len(s.layers) == 21
    assert solve(s).max_moment == pytest.approx(
        solve(model(), max_layer_thickness=1).max_moment)


@pytest.mark.parametrize("bad", [0, -1])
def test_bad_thickness(bad):
    with pytest.raises(ValueError):
        solve(model(), max_layer_thickness=bad)
