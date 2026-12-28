"""Tabellen en figuren: inhoud, keuzes en foutmeldingen."""
from pathlib import Path

import pytest

from a_foundations import bearing, lateral

mpl = pytest.importorskip("matplotlib")
mpl.use("Agg")
VOORBEELDEN = Path(__file__).parents[1] / "voorbeelden"

CPT = bearing.Cpt.from_file(VOORBEELDEN / "sondering_1.gef")
KLEI = bearing.Layer(top=-4.25, soil="clay", gamma_dry=15, gamma_sat=15, phi=17.5)
ZAND = bearing.Layer(top=-11, soil="sand", gamma_dry=18, gamma_sat=20, phi=32.5)
S1 = bearing.Profile.from_cpt(CPT, layers=[KLEI, ZAND], phreatic=-5, top_positive=-11,
                              bottom_negative=-11)
P1, P2 = (bearing.PrefabHeipaal(name=n, side=z) for n, z in (("290", .29), ("350", .35)))


@pytest.fixture(autouse=True)
def close_figures():
    yield
    import matplotlib.pyplot as plt

    plt.close("all")


def texts(fig):
    fig.canvas.draw()
    return " ".join(t.get_text() for ax in fig.axes for t in ax.texts)


def lines(ax):
    return {x.get_label(): x for x in ax.get_lines() if not x.get_label().startswith("_")}


# --------------------------------------------------------------------------------- Rf
def test_friction_ratio_is_read_and_kept():
    assert len(CPT.rf) == len(CPT.z) and S1.rf == CPT.rf
    assert sorted(v for v in CPT.rf if v is not None)[1000] == pytest.approx(.552, abs=.01)
    voids = bearing.Cpt.from_file(Path(__file__).parent / "bearing/sonderingen/CPT000000155283.xml")
    assert None in voids.rf and max(v for v in voids.rf if v is not None) == 8.6
    with pytest.raises(ValueError, match="z and rf"):
        CPT.replace(rf=[1.0])


def test_friction_ratio_has_no_influence():
    a, b = (bearing.bearing_capacity(p, P1, -14) for p in (S1, S1.replace(rf=None)))
    assert a == b


# ---------------------------------------------------------------------- reeks en tabellen
def test_series_equals_single_calculations():
    s2 = S1.replace(name="S2")
    r = bearing.bearing_capacities([S1, s2], [P1, P2], top=-12, bottom=-13, step=.25)
    assert [(x.pile, x.cpt, x.level) for x in r[:6]] == [
        ("290", "CPT-01", -12), ("290", "CPT-01", -12.25), ("290", "CPT-01", -12.5),
        ("290", "CPT-01", -12.75), ("290", "CPT-01", -13), ("290", "S2", -12)]
    assert len(r) == 20
    assert r[2] == bearing.bearing_capacity(S1, P1, -12.5, n_cpts=2)
    one = bearing.bearing_capacities(S1, P1, top=-12, bottom=-12, n_cpts=3)
    assert one == [bearing.bearing_capacity(S1, P1, -12, n_cpts=3)]


@pytest.mark.parametrize("args, kw, match", [
    (([S1, S1], P1), {}, "profile"), ((S1, [P1, P1]), {}, "pile"),
    ((S1, P1), dict(step=0), "step"), ((S1, P1), dict(bottom=-10), "bottom"),
])
def test_series_checks_input(args, kw, match):
    with pytest.raises(ValueError, match=match):
        bearing.bearing_capacities(*args, **{"top": -12, "bottom": -13} | kw)


def test_tables():
    r = bearing.bearing_capacities(S1, [P1, P2], top=-12, bottom=-14, step=.5)
    tables = bearing.capacity_tables(r[::-1])
    assert set(tables) == {("290", "CPT-01"), ("350", "CPT-01")}
    t = tables["290", "CPT-01"]
    assert t.columns == ["Niveau", "Rb;cal;max", "Rs;cal;max", "Rc;d", "Fnk;d", "Rc;net;d"]
    first = r[0]
    assert t.row(0) == (-12, first.rb_cal_max, first.rs_cal_max, first.rc_d, first.fnk_d,
                        first.rc_net_d)
    figs = bearing.plot_tables(r)
    assert set(figs) == set(tables)
    cells = figs["290", "CPT-01"].axes[0].tables[0].get_celld()
    assert cells[1, 1].get_text().get_text() == f"{first.rb_cal_max:.0f}"
    assert cells[1, 0].get_text().get_text() == "\u221212,00"


# ------------------------------------------------------------------------------ figuren
def test_profile_figure():
    fig = bearing.plot_profile(S1.replace(excavation_level=-6.5))
    words = texts(fig)
    assert all(w in words for w in ("Klei", "Zand", "negatief", "positief", "ontgraving \u22126,50"))
    labels = [ax.get_xlabel() for ax in fig.axes]
    assert labels == ["Grond", "qc [MPa]", "Rf [%]", "Kleef"]
    assert "ontgraving" not in texts(bearing.plot_profile(S1))
    assert len(bearing.plot_profile(S1.replace(rf=None)).axes) == 3
    assert bearing.plot_profile(S1, bottom=-15).axes[0].get_ylim()[0] == -15
    with pytest.raises(ValueError, match="ground level"):
        bearing.plot_profile(S1, bottom=0)


@pytest.mark.parametrize("quantity", ["rc_cal_max", "rb_cal_max", "rc_net_d"])
def test_capacity_figure(quantity):
    r = bearing.bearing_capacities([S1, S1.replace(name="S2")], [P1, P2], top=-12, bottom=-14)
    fig = bearing.plot_capacity(S1, r, quantity=quantity)
    shown = lines(fig.axes[2])
    assert list(shown) == ["290", "350"]
    own = [x for x in r if (x.pile, x.cpt) == ("350", "CPT-01")]
    assert list(shown["350"].get_xdata()) == [getattr(x, quantity) for x in own]
    assert list(shown["350"].get_ydata()) == [x.level for x in own]
    assert ("\u03be" in fig.axes[2].get_xlabel()) == quantity.endswith("cal_max")


def test_capacity_figure_checks_input():
    r = bearing.bearing_capacities(S1, P1, top=-12, bottom=-12)
    with pytest.raises(ValueError, match="quantity"):
        bearing.plot_capacity(S1, r, quantity="rc")
    with pytest.raises(ValueError, match="no results"):
        bearing.plot_capacity(S1.replace(name="S9"), r)
    many = bearing.bearing_capacities(S1, [P1.replace(name=str(i)) for i in range(9)], top=-12,
                                      bottom=-12)
    with pytest.raises(ValueError, match="at most 8"):
        bearing.plot_capacity(S1, many)


def model(**kw):
    layers = lateral.layers_from_bearing(S1, cohesion=[5, 0], k_top=[3000, 40000],
                                         k_bottom=[6000, None], gamma_phi=1, gamma_c=1)
    base = dict(top=-3.5, layers=layers, water_level=-5,
                sections=[lateral.PileSection(bottom=-15, EI=3e4, width=.35)],
                forces=[lateral.HorizontalForce(level=-3.5, force=30)])
    return lateral.LateralPileModel(**base | kw)


def test_stiffness_figure():
    fig = lateral.plot_stiffness(model(), CPT)
    assert [ax.get_xlabel() for ax in fig.axes] == ["Grond", "qc [MPa]", "k [kN/m\u00b3]"]
    k = fig.axes[2].get_lines()
    assert any(list(x.get_xdata()) == [3000, 6000, 40000, 40000]
               and list(x.get_ydata()) == [-4.25, -11, -11, -15] for x in k)
    assert all(w in texts(fig) for w in ("3.000", "6.000", "40.000", "Klei", "paalpunt"))
    assert len(lateral.plot_stiffness(model()).axes) == 2


def test_result_figure():
    H = lateral
    m = model(normal_force=1500, moments=[H.Moment(level=-4, moment=20)],
              rigid_supports=[H.RigidSupport(level=-3.5, translation=False, rotation=True),
                              H.RigidSupport(level=-15, translation=True)],
              spring_supports=[H.SpringSupport(level=-8, translation=2000)])
    r = H.solve(m)
    fig = H.plot_result(m, r)
    words = texts(fig)
    for w in ("30 kN", "20 kNm", "1.500 kN", "rotatie vast", "verplaatsing vast",
              "2.000 kN/m", "Klei", "Zand", f"{1000 * r.max_displacement:.1f} mm".replace(".", ",")):
        assert w in words, w
    u = [x for x in fig.axes[1].get_lines() if len(x.get_xdata()) == len(r.level)]
    assert list(u[0].get_xdata()) == [1000 * v for v in r.displacement]
    clamp = m.replace(rigid_supports=[H.RigidSupport(level=-3.5, rotation=True)])
    assert "ingeklemd" in texts(H.plot_result(clamp, H.solve(clamp)))


@pytest.mark.parametrize("force, down", [(400, True), (-400, False)])
def test_normal_force_is_an_arrow(force, down):
    m = model(normal_force=force)
    ax = lateral.plot_result(m, lateral.solve(m)).axes[0]
    arrows = [t for t in ax.texts if getattr(t, "arrow_patch", None) and t.xy[0] == .5]
    assert len(arrows) == 1
    (_, tip), (_, tail) = arrows[0].xy, arrows[0].xyann
    assert min(tip, tail) == m.top and (tip < tail) == down
    assert "400 kN" in [t.get_text() for t in ax.texts]


def test_extremes_are_shown_when_relevant():
    from a_foundations.lateral.figures import _extremes

    assert _extremes([0, 10, 0, -4, 0], .5) == [1, 3]
    assert _extremes([0, 10, 0, -.4, 0], .5) == [1]          # onder 5 %
    assert _extremes([0, 1, 0, -.3, 0], .5) == [1]           # wel 30 %, maar te klein
    assert _extremes([0, -10, 0, 4], .5) == [3, 1]
    assert _extremes([0, .1, 0], .5) == [1]                  # het grootste staat er altijd
    assert _extremes([0, 0], .5) == []
    m = model(rigid_supports=[lateral.RigidSupport(level=-3.5, translation=False,
                                                   rotation=True)])
    r = lateral.solve(m)
    fig = lateral.plot_result(m, r)
    words = [t.get_text() for t in fig.axes[2].texts]
    assert words == [f"{max(r.moment):.0f} kNm", f"\u2212{-min(r.moment):.0f} kNm"]
    assert len(fig.axes[1].texts) == 1


def test_allowable_moment_and_warning_are_shown():
    m = model()
    peak = abs(lateral.solve(m).max_moment)
    m = m.replace(sections=[m.sections[0].replace(max_moment=.9 * peak)])
    fig = lateral.plot_result(m, lateral.solve(m))
    assert "toelaatbaar" in lines(fig.axes[2])
    assert "overschreden" in " ".join(t.get_text() for t in fig.texts)


def test_clear_error_without_matplotlib(monkeypatch):
    import sys

    monkeypatch.setitem(sys.modules, "matplotlib.pyplot", None)
    with pytest.raises(ImportError, match=r"a-foundations\[plot\]"):
        bearing.plot_profile(S1)


def test_example_script(tmp_path):
    import subprocess
    import sys

    subprocess.run([sys.executable, VOORBEELDEN / "figuren.py", tmp_path], check=True,
                   env={"MPLBACKEND": "Agg", "PATH": "", "HOME": str(tmp_path)})
    assert len(list(tmp_path.glob("*.png"))) == 5
