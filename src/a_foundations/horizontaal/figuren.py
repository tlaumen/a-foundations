# SPDX-License-Identifier: AGPL-3.0-or-later
"""Figuren van de horizontaal belaste paal."""
from __future__ import annotations

from typing import TYPE_CHECKING

from .. import druk
from .. import figuren as basis
from .modellen import PaalHorizontaalModel, Result

if TYPE_CHECKING:
    from matplotlib.figure import Figure

PILE = "#8a8a8a"
HEIGHT = 7.0            # hoogte van een paneel [inch], bij benadering
# een tweede uiterste staat er alleen bij als het ertoe doet
RELEVANT = 0.05         # deel van het grootste uiterste


def _ground(model: PaalHorizontaalModel, bottom: float, axes, names_at: float) -> None:
    layers = [(lay.top, lay.name) for lay in model.layers]
    basis.soil_layers(axes[0], layers, bottom, names_at=names_at)
    basis.layer_lines(axes, [top for top, _ in layers if top > bottom])
    basis.water_table(axes, model.water_level)


def plot_stiffness(model: PaalHorizontaalModel, cpt: druk.Cpt | druk.Profile | None = None) -> Figure:
    """Grondprofiel, qc en de horizontale beddingsconstante k over de diepte.

    cpt   sondering voor het paneel met qc; None = zonder dat paneel
    """
    length = model.top - model.toe
    bottom = model.toe - 0.08 * length
    top = max(model.top, model.surface) + 0.04 * length
    widths = [1.6, 3.6, 3.6] if cpt is not None else [1.6, 4.4]
    fig, axes = basis.panels(widths, title="Horizontale beddingsconstante"
                             + (f", sondering {cpt.name}" if cpt is not None else ""),
                             top=top, bottom=bottom)
    _ground(model, bottom, axes, 0.5)
    basis.style_column(axes[0], "Grond")
    if cpt is not None:
        basis.cone_resistance(axes[1], cpt.z, cpt.qc, bottom)

    ax = axes[-1]
    level, k = [], []
    for i, lay in enumerate(model.layers):
        if lay.top <= model.toe:
            break
        level += [lay.top, model.layer_bottom(i)]
        k += [lay.k_top, lay.k_top if lay.k_bottom is None else lay.k_bottom]
    ax.fill_betweenx(level, k, color=basis.SERIES[0], alpha=0.15, linewidth=0)
    ax.plot(k, level, color=basis.SERIES[0], linewidth=2)
    ax.set_xlim(0, 1.25 * max(k) or 1)
    basis.style_values(ax, "k [kN/m\u00b3]")
    ax.xaxis.set_major_formatter(lambda v, _: basis.thousands(v))
    for i in range(0, len(k), 2):
        same = k[i] == k[i + 1]
        for value, y, va in (((k[i], (level[i] + level[i + 1]) / 2, "center"),) if same else
                             ((k[i], level[i], "top"), (k[i + 1], level[i + 1], "bottom"))):
            ax.annotate(basis.thousands(value), (value, y), xytext=(6, 0),
                        textcoords="offset points", va=va, fontsize=9, color=basis.INK)
    for ax in axes:
        ax.axhline(model.toe, color=basis.INK, linewidth=1, linestyle=":")
    axes[0].text(0.5, model.toe, "paalpunt", ha="center", va="center", fontsize=8, color=basis.INK,
                 bbox=dict(facecolor="white", edgecolor="none", pad=2))
    return fig


def _sliding_clamp(ax, x: float, level: float, inch: float) -> None:
    """Schuifinklemming: een stijve arm op rollen tussen twee vaste geleiders.

    De paal kan zo wel horizontaal schuiven, maar niet draaien. `inch` is het aantal meters
    langs de as per inch in de figuur.
    """
    bar, rail = 0.05 * inch, 0.15 * inch
    ax.fill([x, x + 0.16, x + 0.16, x], [level - bar, level - bar, level + bar, level + bar],
            color=basis.INK, zorder=8)
    for side in (-1, 1):
        ax.plot([x + 0.05, x + 0.09, x + 0.13], [level + side * (bar + rail) / 2] * 3,
                linestyle="none", marker="o", markersize=5.5, markerfacecolor="white",
                markeredgecolor=basis.INK, markeredgewidth=1.1, zorder=9)
        y = level + side * rail
        ax.plot([x + 0.02, x + 0.18], [y, y], color=basis.INK, linewidth=1.6, zorder=8)
        for i in range(8):
            start = x + 0.025 + 0.02 * i
            ax.plot([start, start + 0.015], [y, y + side * 0.07 * inch], color=basis.INK,
                    linewidth=0.8, zorder=8)


def _supports(ax, model: PaalHorizontaalModel, half: float, height: float, inch: float) -> None:
    """Steunpunten rechts van de paal, met tekst erbij."""
    side = 0.5 + half

    def text(level, words, gap=0.14):
        ax.annotate(words, (side + gap, level), ha="left", va="center", fontsize=8,
                    color=basis.INK, zorder=9,
                    bbox=dict(facecolor="white", edgecolor="none", alpha=0.85, pad=1))

    def wall(x, level):
        ax.plot([x, x], [level - height, level + height], color=basis.INK, linewidth=1.5, zorder=8)
        for i in range(5):
            y = level - height + i * height / 2
            ax.plot([x, x + 0.025], [y - height / 3, y], color=basis.INK, linewidth=0.8, zorder=8)

    for s in model.rigid_supports:
        low, high = s.level - height, s.level + height
        if s.translation and s.rotation:
            ax.fill([side, side + 0.1, side + 0.1, side], [low, low, high, high],
                    color=basis.INK, zorder=8)
            wall(side + 0.1, s.level)
            text(s.level, "ingeklemd")
        elif s.translation:
            ax.fill([side + 0.1, side, side + 0.1], [low, s.level, high], facecolor="white",
                    edgecolor=basis.INK, linewidth=1.5, zorder=8)
            wall(side + 0.1, s.level)
            text(s.level, "verplaatsing vast")
        elif s.rotation:
            _sliding_clamp(ax, side, s.level, inch)
            text(s.level, "rotatie vast", 0.21)
    for s in model.spring_supports:
        words = []
        if s.translation:
            x = [side + 0.13 * i / 8 for i in range(9)]
            y = [s.level + (0 if i in (0, 1, 7, 8) else height * 0.7 * (-1) ** i) for i in range(9)]
            ax.plot(x, y, color=basis.INK, linewidth=1.5, zorder=8)
            wall(side + 0.13, s.level)
            words.append(f"{basis.thousands(s.translation)} kN/m")
        if s.rotation:
            if not s.translation:
                ax.plot([side + 0.05], [s.level], marker=r"$\circlearrowleft$", markersize=14,
                        color=basis.INK, zorder=8)
            words.append(f"{basis.thousands(s.rotation)} kNm/rad")
        if words:
            text(s.level, "\n".join(words), 0.175)


def _loads(ax, model: PaalHorizontaalModel, half: float, inch: float) -> None:
    """Belasting links van de paal en op de kop; een pijl van de paal af is trek of naar links."""
    side, tail = 0.5 - half, 0.5 - half - 0.24
    arrow = dict(arrowstyle="-|>", color=basis.SERIES[1], linewidth=2, shrinkA=0, shrinkB=0)
    for f in model.forces:
        if f.force:
            start, end = (tail, side) if f.force > 0 else (side, tail)
            ax.annotate("", (end, f.level), xytext=(start, f.level), zorder=9, arrowprops=arrow)
            ax.annotate(f"{basis.number(abs(f.force), 0)} kN", ((side + tail) / 2, f.level),
                        xytext=(0, 5), textcoords="offset points", ha="center", fontsize=9,
                        color=basis.INK, zorder=9)
    for m in model.moments:
        if m.moment:
            turn = r"$\circlearrowleft$" if m.moment > 0 else r"$\circlearrowright$"
            ax.plot([0.5], [m.level], marker=turn, markersize=20, color=basis.SERIES[1], zorder=10)
            ax.annotate(f"{basis.number(abs(m.moment), 0)} kNm", (side, m.level), xytext=(-8, -6),
                        textcoords="offset points", ha="right", va="top", fontsize=9,
                        color=basis.INK, zorder=9,
                        bbox=dict(facecolor="white", edgecolor="none", alpha=0.85, pad=1))
    if model.normal_force:
        # iets hoger als er ook een moment op de kop staat
        free = 0.18 if any(m.moment and abs(m.level - model.top) < 0.3 * inch
                           for m in model.moments) else 0.0
        low, high = model.top + free * inch, model.top + (free + 0.5) * inch
        start, end = (high, low) if model.normal_force > 0 else (low, high)
        ax.annotate("", (0.5, end), xytext=(0.5, start), zorder=9, arrowprops=arrow)
        ax.annotate(f"{basis.thousands(abs(model.normal_force))} kN", (0.5, high),
                    xytext=(8, 0), textcoords="offset points", ha="left", va="top", fontsize=9,
                    color=basis.INK, zorder=9)


def _extremes(values: list[float], smallest: float) -> list[int]:
    """Plaats van het maximum en minimum, zonder uitersten die er niet toe doen."""
    high = max(range(len(values)), key=values.__getitem__)
    low = min(range(len(values)), key=values.__getitem__)
    peak = max(values[high], -values[low])
    limit = max(RELEVANT * peak, smallest)
    return [i for i, size in ((high, values[high]), (low, -values[low]))
            if size > 0 and (size == peak or size >= limit)]


def plot_result(model: PaalHorizontaalModel, result: Result) -> Figure:
    """Paal met steunpunten en belasting, verplaatsing en moment over de diepte.

    Bij de lijnen staan het maximum en het minimum. Het kleinste van die twee vervalt onder 5 % van
    het grootste, en onder 0,5 mm of 1 kNm.
    """
    length = model.top - model.toe
    head = 0.15 if model.normal_force else 0.08
    top = max(model.top + head * length, model.surface + 0.04 * length)
    bottom = model.toe - 0.05 * length
    fig, axes = basis.panels([4.0, 3.0, 3.0], title="Horizontaal belaste paal", top=top,
                             bottom=bottom)
    _ground(model, bottom, axes, 0.12)
    inch = (top - bottom) / HEIGHT
    left, half = axes[0], 0.045
    basis.style_column(left, "Paal en grond")
    widest = max(s.width for s in model.sections)
    start = model.top
    for s in model.sections:
        w = half * s.width / widest
        left.fill([0.5 - w, 0.5 + w, 0.5 + w, 0.5 - w], [start, start, s.bottom, s.bottom],
                  facecolor=PILE, edgecolor=basis.INK, linewidth=1, zorder=7)
        start = s.bottom
    _supports(left, model, half, 0.018 * length, inch)
    _loads(left, model, half, inch)

    for ax, values, label, unit, color, smallest in (
            (axes[1], [1000 * u for u in result.displacement], "Verplaatsing [mm]", "mm",
             basis.SERIES[0], 0.5),
            (axes[2], result.moment, "Moment [kNm]", "kNm", basis.SERIES[1], 1.0)):
        ax.fill_betweenx(result.level, values, color=color, alpha=0.15, linewidth=0, zorder=3)
        ax.plot(values, result.level, color=color, linewidth=2, zorder=4)
        ax.axvline(0, color=basis.MUTED, linewidth=1, zorder=2)
        low, high = min(0.0, *values), max(0.0, *values)
        room = 0.4 * ((high - low) or 1)
        ax.set_xlim(low - room, high + room)
        for i in _extremes(values, smallest):
            value, side = values[i], 1 if values[i] > 0 else -1
            ax.plot([value], [result.level[i]], marker="o", markersize=8, color=color,
                    markeredgecolor="white", markeredgewidth=2, zorder=6)
            decimals = 1 if unit == "mm" or abs(value) < 10 else 0
            ax.annotate(f"{basis.number(value, decimals)} {unit}", (value, result.level[i]),
                        xytext=(8 * side, 0), textcoords="offset points", va="center",
                        ha="left" if side > 0 else "right", fontsize=9, color=basis.INK, zorder=6,
                        bbox=dict(facecolor="white", edgecolor="none", alpha=0.75, pad=1))
        basis.style_values(ax, label)
    start = model.top
    for s in model.sections:
        if s.max_moment and s.max_moment < 1.6 * abs(result.max_moment):
            for sign in (-1, 1):
                axes[2].plot([sign * s.max_moment] * 2, [start, s.bottom], color=basis.MUTED,
                             linestyle="--", linewidth=1.2, zorder=3,
                             label="toelaatbaar" if sign > 0 and start == model.top else None)
            axes[2].set_xlim(-1.3 * max(s.max_moment, abs(result.max_moment)),
                             1.3 * max(s.max_moment, abs(result.max_moment)))
        start = s.bottom
    if axes[2].get_legend_handles_labels()[0]:
        axes[2].legend(loc="lower right", frameon=False, fontsize=8, labelcolor=basis.INK)
    if result.warnings:
        fig.text(0.01, -0.01, "Let op: " + " ".join(result.warnings), fontsize=8, va="top",
                 color=basis.INK, wrap=True)
    return fig
