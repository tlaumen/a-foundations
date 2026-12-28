# SPDX-License-Identifier: AGPL-3.0-or-later
"""Figures of the input and the results of a shallow foundation."""
from __future__ import annotations

from typing import TYPE_CHECKING

from .. import figures as common
from .models import CircularFooting, Load, Result, ShallowFoundationModel, SoilType, StripFooting
from .output import check_name

if TYPE_CHECKING:
    from matplotlib.axes import Axes
    from matplotlib.figure import Figure

CONCRETE, LOAD, SLIP = "#8a8a8a", common.SERIES[1], common.SERIES[6]
_NAMES = {"grind": "gravel", "zand": "sand", "leem": "loam", "klei": "clay", "veen": "peat"}


def _appearance(soil: SoilType) -> tuple[str, str]:
    """Colour and hatch, from the (Dutch) name and otherwise from cu."""
    kind = next((k for n, k in _NAMES.items() if n in soil.name.lower()), "clay" if soil.cu else "sand")
    return common.SOILS[kind][1:]


def _width(model: ShallowFoundationModel) -> float:
    f = model.foundation
    return f.diameter if isinstance(f, CircularFooting) else f.width


class _Section:
    """Section to scale, with the centre of the foundation at x = 0 and the slope on the right."""

    def __init__(self, ax: Axes | None, model: ShallowFoundationModel, reach: float, bottom: float):
        self.ax, self.model = ax, model
        self.B, self.base, self.surface = _width(model), model.foundation_level, model.ground_level
        self.left, self.right, self.bottom = -reach, reach, bottom
        self.top = self.surface + 0.95 * self._scale()
        if t := model.slope:
            self.right = max(reach, self.B / 2 + t.berm + t.length + 0.4 * self.B)

    def _scale(self) -> float:
        """Length of an arrow [m]."""
        return max(0.6, 0.7 * self.B)

    def ground(self) -> None:
        from matplotlib.patches import Polygon, Rectangle

        ax, m = self.ax, self.model
        outline = [(self.left, self.surface)]
        if t := m.slope:
            crest = self.B / 2 + t.berm
            outline += [(crest, self.surface), (crest + t.length, self.surface - t.height),
                        (self.right, self.surface - t.height)]
        else:
            outline.append((self.right, self.surface))
        shape = Polygon([*outline, (self.right, self.bottom), (self.left, self.bottom)], closed=True,
                        transform=ax.transData)
        tops = [lay.top for lay in m.layers]
        for i, (lay, top) in enumerate(zip(m.layers, tops)):
            low = max(tops[i + 1] if i + 1 < len(tops) else self.bottom, self.bottom)
            if top <= self.bottom:
                break
            color, hatch = _appearance(lay.soil)
            patch = Rectangle((self.left, low), self.right - self.left, top - low, facecolor=color,
                              edgecolor="#b9b9b9", hatch=hatch, linewidth=0, zorder=0)
            ax.add_patch(patch)
            patch.set_clip_path(shape)
            line, = ax.plot([self.left, self.right], [top, top], color="#9c9c9c", linewidth=0.8, zorder=1)
            line.set_clip_path(shape)
            if top - low > 0.03 * (self.top - self.bottom):
                self.text(self.left + 0.02 * (self.right - self.left), (top + low) / 2, lay.soil.name)
        ax.plot(*zip(*outline), color=common.INK, linewidth=1.4, zorder=3)
        if m.water_level > self.bottom:
            water, = ax.plot([self.left, self.right], [m.water_level] * 2, color=common.WATER, linewidth=1,
                             linestyle=(0, (6, 3)), zorder=2)
            water.set_clip_path(shape)
            ax.plot([self.left + 0.2 * (-self.B / 2 - self.left)], [m.water_level], marker="v",
                    color=common.WATER, markersize=8, markeredgecolor="white", zorder=6)

    def foundation(self) -> float:
        """Footing with a schematic height; returns the top of the wall."""
        height = min(0.3, 0.3 * self.B)
        half, wall = self.B / 2, 0.14 * self.B
        head = max(self.surface, self.base + height) + 0.12 * self._scale()
        self.ax.fill([-half, half, half, wall, wall, -wall, -wall, -half],
                     [self.base] * 2 + [self.base + height] * 2 + [head] * 2 + [self.base + height] * 2,
                     facecolor=CONCRETE, edgecolor=common.INK, linewidth=1, zorder=5)
        return head

    def text(self, x: float, y: float, text: str, ha: str = "left", va: str = "center",
             size: float = 8.5) -> None:
        self.ax.text(x, y, text, ha=ha, va=va, fontsize=size, color=common.INK, zorder=9,
                     bbox=dict(facecolor="white", edgecolor="none", alpha=0.85, pad=1.5))

    def arrow(self, start: tuple[float, float], end: tuple[float, float], color: str = LOAD,
              style: str = "-|>", width: float = 2) -> None:
        self.ax.annotate("", end, xytext=start, zorder=8, arrowprops=dict(
            arrowstyle=style, color=color, linewidth=width, shrinkA=0, shrinkB=0))

    def load(self, head: float, load: Load | None) -> None:
        """Arrows of a load, or the positive directions if there are more."""
        size = 0.6 * self._scale()
        unit = "kN/m" if isinstance(self.model.foundation, StripFooting) else "kN"
        self.arrow((0, head + size), (0, head))
        v = "V" if load is None else f"V = {common.number(load.V, 0)} {unit}"
        aside = -1 if load is not None and load.M_b < 0 else 1      # M_b is on the other side
        self.text(aside * 0.06 * self.B, head + size, v, va="top", ha="left" if aside > 0 else "right")
        half = self.B / 2
        if load is None or load.H_b:
            sign = 1 if load is None or load.H_b > 0 else -1
            y = self.base + 0.05 * self._scale()
            self.arrow((-sign * (half + size), y), (-sign * half, y))
            h = "H$_b$" if load is None else f"H$_b$ = {common.number(abs(load.H_b), 0)} {unit}"
            self.text(-sign * (half + size + 0.05 * self._scale()), y, h, ha="right" if sign > 0 else "left")
        if load is None or load.M_b:
            sign = 1 if load is None or load.M_b > 0 else -1
            self.ax.plot([-0.33 * self.B * sign], [head + 0.45 * size], marker=r"$\circlearrowright$" if sign > 0
                         else r"$\circlearrowleft$", markersize=18, color=LOAD, zorder=8)
            moment = "kNm/m" if isinstance(self.model.foundation, StripFooting) else "kNm"
            m = "M$_b$" if load is None else f"M$_b$ = {common.number(abs(load.M_b), 0)} {moment}"
            self.text(-sign * (0.33 * self.B + 0.25 * self._scale()), head + 0.45 * size, m,
                      ha="right" if sign > 0 else "left")

    def dimension(self, x0: float, x1: float, y: float, text: str, color: str = common.INK) -> None:
        """Horizontal dimension line with text below."""
        self.arrow((x0, y), (x1, y), color, "<|-|>", 1)
        self.text((x0 + x1) / 2, y - 0.02 * (self.top - self.bottom), text, ha="center", va="top")

    @property
    def ratio(self) -> float:
        """Height divided by width."""
        return (self.top - self.bottom) / (self.right - self.left)

    def finish(self) -> None:
        ax = self.ax
        ax.set_xlim(self.left, self.right)
        ax.set_ylim(self.bottom, self.top)
        ax.set_aspect("equal")
        ax.set_ylabel("Niveau [m]", color=common.MUTED)
        ax.set_xlabel("Afstand tot het hart van de fundering [m]", color=common.MUTED)
        ax.tick_params(colors=common.MUTED, length=0)
        common._comma_ticks(ax.xaxis)
        common._comma_ticks(ax.yaxis)
        for spine in ax.spines.values():
            spine.set_color(common.GRID)


def _table(ax: Axes, head: list[str], rows: list[list[str]], widths: list[float]) -> dict:
    """Table filling the whole panel; returns the cells, per (row, column)."""
    ax.axis("off")
    table = ax.table(rows, colLabels=head, colWidths=widths, cellLoc="right", bbox=[0, 0, 1, 1])
    table.auto_set_font_size(False)
    table.set_fontsize(9)
    for (i, j), cell in table.get_celld().items():
        cell.set_edgecolor(common.MUTED if i == 0 else common.GRID)
        cell.set_linewidth(0.7)
        cell.visible_edges = "B"
        cell.get_text().set_color(common.INK)
        if j == 0:
            cell.set_text_props(ha="left")
        if i == 0:
            cell.get_text().set_fontweight("bold")
    return table.get_celld()


def plot_model(model: ShallowFoundationModel) -> Figure:
    """Input: section to scale with soil, foundation and slope, and tables with soils and loads."""
    plt = common.pyplot()
    B = _width(model)
    deepest = max((lay.top for lay in model.layers if lay.top >= model.foundation_level - 3 * B),
                  key=lambda top: -top)
    fig = plt.figure(figsize=(9.5, 9), facecolor="white", layout="constrained")
    soils, loads = model.soil_types, model.loads
    d = _Section(None, model, 2.6 * B, min(deepest - 0.6 * B, model.foundation_level - 1.8 * B))
    heights = [8.9 * d.ratio + 0.6, 0.31 * (len(soils) + 1), 0.31 * (len(loads) + 1)]
    fig.set_figheight(sum(heights) + 0.7)
    grid = fig.add_gridspec(3, 1, height_ratios=heights)
    d.ax = fig.add_subplot(grid[0])
    d.ground()
    head = d.foundation()
    d.load(head, loads[0] if len(loads) == 1 else None)
    d.dimension(-B / 2, B / 2, model.foundation_level - 0.12 * B,
                f"{'D' if isinstance(model.foundation, CircularFooting) else 'B'} = {common.number(B, 2)} m")
    if model.slope and model.slope.berm:
        berm = model.slope.berm
        d.dimension(B / 2, B / 2 + berm, model.ground_level - 0.08 * B, f"berm {common.number(berm, 2)} m")
    d.finish()
    fig.suptitle("Fundering op staal: invoer", x=0.01, ha="left", fontsize=12, fontweight="bold",
                 color=common.INK)
    _table(fig.add_subplot(grid[1]),
           ["Grondsoort (representatief)", "\u03b3 [kN/m\u00b3]", "\u03b3sat [kN/m\u00b3]", "\u03c6\u2032 [\u00b0]",
            "c\u2032 [kPa]", "cu [kPa]"],
           [[g.name, *(common.number(x, 1) for x in (g.gamma_dry, g.gamma_sat, g.phi, g.cohesion)),
             "\u2013" if g.cu is None else common.number(g.cu, 1)] for g in soils],
           [0.3] + [0.14] * 5)
    unit = "kN/m" if isinstance(model.foundation, StripFooting) else "kN"
    moment = "kNm/m" if isinstance(model.foundation, StripFooting) else "kNm"
    _table(fig.add_subplot(grid[2]),
           ["Belasting (rekenwaarden)", f"V [{unit}]", f"H_b [{unit}]", f"H_l [{unit}]", f"M_b [{moment}]",
            f"M_l [{moment}]"],
           [[b.name, *(common.number(x, 1) for x in (b.V, b.H_b, b.H_l, b.M_b, b.M_l))] for b in loads],
           [0.3] + [0.14] * 5)
    return fig


def _slip_surface(d: _Section, x0: float, x1: float, ze: float, ae: float) -> None:
    """Influence zone, schematic: depth ze and width ae next to the foundation."""
    from matplotlib.patches import PathPatch
    from matplotlib.path import Path

    y, end = d.base, x1 + ae
    low = x0 + 0.42 * (end - x0)
    path = Path([(x0, y), (x0 + 0.25 * (low - x0), y - ze), (low - 0.35 * (low - x0), y - ze), (low, y - ze),
                 (low + 0.45 * (end - low), y - ze), (end - 0.3 * (end - low), y - 0.35 * ze), (end, y)],
                [Path.MOVETO] + [Path.CURVE4] * 6)
    d.ax.add_patch(PathPatch(path, facecolor=SLIP, alpha=0.13, edgecolor="none", zorder=2.5))
    d.ax.add_patch(PathPatch(path, facecolor="none", edgecolor=SLIP, linewidth=1.5, zorder=4))
    d.arrow((low, y), (low, y - ze), SLIP, "<|-|>", 1)
    d.text(low + 0.03 * d.B, y - 0.6 * ze, f"ze = {common.number(ze, 2)} m")
    d.arrow((x1, y), (end, y), SLIP, "<|-|>", 1)
    d.text((x1 + end) / 2, y + 0.03 * d.B, f"ae = {common.number(ae, 2)} m", ha="center", va="bottom")
    d.ax.text(0.99, 0.015, "invloedsgebied schematisch", transform=d.ax.transAxes, ha="right", va="bottom",
              fontsize=8, color=common.MUTED, zorder=9, bbox=dict(facecolor="white", edgecolor="none", alpha=0.85, pad=1.5))


def plot_result(model: ShallowFoundationModel, result: Result) -> Figure:
    """Section with b', influence zone and punching plane, with a table of the checks below."""
    from .core import LOAD_SPREAD

    load = next((b for b in model.loads if b.name == result.load), None)
    if load is None:
        raise ValueError(f"load {result.load} does not belong to this model")
    plt = common.pyplot()
    B, base = _width(model), model.foundation_level
    r = result.checks[0].bearing_capacity
    planes = sorted({t.level for t in result.checks if t.level < base})
    low = min(base - r.influence_depth, *planes) if planes else base - r.influence_depth
    d = _Section(None, model, max(2.2 * B, B / 2 + r.influence_width + 0.25 * B), low - 0.4 * B)
    d.left = -3.2 * B
    heights = [8.9 * d.ratio + 0.6, 0.31 * (len(result.checks) + 1) + 0.2]
    fig, (ax, table) = plt.subplots(2, 1, figsize=(9.5, sum(heights) + 0.5), facecolor="white",
                                    height_ratios=heights, layout="constrained")
    d.ax = ax
    d.ground()
    d.load(d.foundation(), load)
    half = B / 2 - abs(load.M_b / load.V)
    e = load.M_b / load.V
    _slip_surface(d, e - half, e + half, r.influence_depth, r.influence_width)
    ax.plot([e - half, e + half], [base, base], color=common.SERIES[0], linewidth=5, solid_capstyle="butt",
            zorder=7)
    d.text(e, base - 0.05 * B, f"effectief {common.number(2 * half, 2)} m", ha="center", va="top")
    for level in planes:
        wide = B / 2 + (base - level) * LOAD_SPREAD
        for side in (-1, 1):
            ax.plot([side * B / 2, side * wide], [base, level], color=common.INK, linewidth=1, linestyle="--",
                    zorder=6)
        ax.plot([-wide, wide], [level, level], color=common.INK, linewidth=2, zorder=6)
        d.text(-wide, level - 0.03 * B, f"doorponsen {common.number(level, 2)} m", ha="left", va="top")
    d.finish()

    checks = result.checks
    unit = "kN/m" if isinstance(model.foundation, StripFooting) else "kN"
    cells = _table(
        table, ["Toets", "Niveau [m]", f"Ed [{unit}]", f"Rd [{unit}]", "Unity check", "Oordeel"],
        [[check_name(t), common.number(t.level, 2), common.number(t.load, 1), common.number(t.resistance, 1),
          "\u2013" if t.unity_check is None else common.number(t.unity_check, 2),
          "voldoet" if t.passes else "voldoet niet"] for t in checks], [0.35] + [0.13] * 5)
    for (row, column), cell in cells.items():
        if row and checks[row - 1] is result.governing:
            cell.set_text_props(fontweight="bold")
        if row and column >= 4 and not checks[row - 1].passes:
            cell.get_text().set_color("#c22f30")
    table.set_title("Vet is maatgevend", loc="left", fontsize=8.5, color=common.MUTED, pad=4)
    verdict = "voldoet" if result.passes else "voldoet niet"
    fig.suptitle(f"Fundering op staal: {result.load}, {verdict}", x=0.01, ha="left", fontsize=12,
                 fontweight="bold", color=common.INK)
    return fig
