"""Tabel, uitdraai en figuren."""
import pytest
from fod_shallow import ALLES
from test_shallow_models import KLEI, POER, STROOK, ZAND, model, slope

from a_foundations import shallow
from a_foundations.shallow import output

LASTEN = [shallow.Load(name="ugt", V=300, H_b=20, M_b=20),
          shallow.Load(name="ugt gunstig", V=150, H_b=20, M_b=60)]


def test_details_add_up():
    """De uitvoer bevat genoeg om elke weerstand na te rekenen."""
    for som in ALLES:
        for r in som.model.calculate():
            for t in r.checks:
                if d := t.bearing_capacity:
                    assert t.resistance == pytest.approx(
                        max(0, d.b_eff * d.l_eff * sum(d.stress_terms)), abs=1e-6)
                    c, q, g = (n * s * i * lam for n, s, i, lam in zip(
                        d.bearing_factors, d.shape_factors, d.inclination_factors, d.slope_factors))
                    strength = d.cohesion if d.cu is None else d.cu
                    weight = 0 if d.gamma is None else 0.5 * d.gamma * d.b_eff
                    assert d.stress_terms == pytest.approx((c * strength, q * d.overburden, g * weight))
                    assert sum(p.weight for p in d.layers) == pytest.approx(1)
                    assert t.load == d.V
                else:
                    assert t.sliding_capacity.V and (t.sliding_capacity.delta or t.sliding_capacity.cu)


def test_table_has_every_check_per_load():
    results = model(layers=[ZAND, KLEI], loads=LASTEN).calculate()
    blocks = shallow.check_table(results).split("\n\n\n")
    assert [b.splitlines()[0].split(":")[0] for b in blocks] == ["Belasting ugt", "Belasting ugt gunstig"]
    for block, r in zip(blocks, results):
        rows = [x for x in block.splitlines() if " gedraineerd " in x or " ongedraineerd " in x]
        assert len(rows) == len(r.checks) and sum("*" in x for x in rows) == 1
        assert all(m in " ".join(block.split()) for m in r.messages)
        assert max(map(len, block.splitlines())) < 80
    assert shallow.check_table(results[0]) == blocks[0]


def test_printout_shows_the_values_used():
    m = model(layers=[ZAND, KLEI], loads=LASTEN, slope=slope("ground_level", "foundation_edge"))
    text = shallow.report(m)
    assert text == shallow.report(m, m.calculate())
    d = m.calculate()[0].checks[0].bearing_capacity
    for part in (f"rep. {d.phi_rep:.2f}, reken {d.phi:.2f}", f"{d.influence_depth:.3f} m",
                 f"{d.influence_width:.3f} m", f"{d.overburden:.2f} kPa", f"rekenhoek {d.slope_angle:.1f}",
                 f"methode {output.SLOPE_METHODS[d.slope_method]}", "maaiveld en funderingsrand", "te valideren",
                 *(f"{x:.3f}" for x in (*d.bearing_factors, *d.shape_factors, *d.inclination_factors,
                                        *d.slope_factors))):
        assert part in text, part


def test_printout_for_all_benchmarks():
    for som in ALLES:
        assert "Niet getoetst" in shallow.report(som.model)


def test_insitu_flag():
    def delta(flag):
        r = model(loads=LASTEN, foundation=POER.replace(cast_in_situ=flag)).calculate()[0]
        return next(t for t in r.checks if t.sliding_capacity).sliding_capacity
    assert delta(True).delta == delta(True).phi and delta(False).delta == pytest.approx(delta(True).phi * 2 / 3)
    assert shallow.StripFooting(width=1) == shallow.StripFooting(width=1, cast_in_situ=False)


def test_steep_slope_is_in_the_messages():
    r = model(slope=shallow.Slope(berm=0, length=1, height=2)).calculate()[0]
    assert any("te steil" in m for m in r.messages)


@pytest.mark.parametrize("kw", [
    dict(), dict(slope=slope()), dict(foundation=STROOK), dict(foundation_level=0),
    dict(foundation=shallow.CircularFooting(diameter=1.5)), dict(loads=LASTEN[:1]),
    dict(loads=[shallow.Load(name="ugt", V=300, H_b=-20, M_b=-20)], slope=slope()),
], ids=str)
def test_figures(kw):
    plt = pytest.importorskip("matplotlib.pyplot")
    m = model(**dict(layers=[ZAND, KLEI], loads=LASTEN) | kw)
    fig = shallow.plot_model(m)
    fig.canvas.draw()
    for r in m.calculate():
        fig = shallow.plot_result(m, r)
        fig.canvas.draw()
        cells = fig.axes[1].tables[0].get_celld()
        assert max(row for row, _ in cells) == len(r.checks)
        bold = {row for (row, _), c in cells.items() if row and c.get_text().get_fontweight() == "bold"}
        assert bold == {r.checks.index(r.governing) + 1}
    plt.close("all")


def test_figure_needs_a_result_of_the_model():
    pytest.importorskip("matplotlib")
    with pytest.raises(ValueError, match="does not belong"):
        shallow.plot_result(model(), model(loads=LASTEN).calculate()[0].replace(load="x"))
