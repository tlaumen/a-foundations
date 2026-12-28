# SPDX-License-Identifier: AGPL-3.0-or-later
"""Shared building blocks for the figures of `bearing`, `lateral` and `shallow`, with matplotlib."""
from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from matplotlib.axes import Axes
    from matplotlib.figure import Figure

INK, MUTED, GRID = "#191919", "#666666", "#e3e3e3"
WATER, EXCAVATION = "#2370cd", "#666666"
# fixed order, also distinguishable with colour blindness; never cycle
SERIES = ("#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647")
STYLES = ("-", "--", "-.", ":", "-", "--", "-.", ":")
NEGATIVE, POSITIVE = "#ec4647", "#257de0"
# soil -> (Dutch name, colour, hatch)
SOILS = {
    "gravel": ("Grind", "#f3d9b8", "oo"),
    "sand": ("Zand", "#fbf0c4", "..."),
    "loam": ("Leem", "#e4dcd0", "\\\\\\"),
    "clay": ("Klei", "#d3e6cf", "///"),
    "peat": ("Veen", "#d9c3ae", "---"),
}


def pyplot():
    """matplotlib.pyplot, or a clear error if matplotlib is missing."""
    try:
        import matplotlib.pyplot as plt
    except ImportError as error:
        raise ImportError('figures need matplotlib: pip install "a-foundations[plot]"') \
            from error
    return plt


def number(value: float, decimals: int = 1) -> str:
    """Number with a decimal comma, without minus zero."""
    text = f"{value:.{decimals}f}"
    if float(text) == 0:
        text = text.lstrip("-")
    return text.replace(".", ",").replace("-", "\u2212")


def thousands(value: float) -> str:
    """Integer with dots between the thousands."""
    return f"{value:,.0f}".replace(",", ".").replace("-", "\u2212")


def panels(widths: Sequence[float], *, title: str, top: float, bottom: float,
           height: float = 8.0) -> tuple[Figure, list[Axes]]:
    """Panels side by side with the same depth axis."""
    plt = pyplot()
    fig, axes = plt.subplots(1, len(widths), sharey=True, figsize=(sum(widths), height),
                             width_ratios=widths, layout="constrained", squeeze=False,
                             facecolor="white")
    axes = list(axes[0])
    fig.suptitle(title, x=0.01, ha="left", fontsize=12, fontweight="bold", color=INK)
    axes[0].set_ylim(bottom, top)
    axes[0].set_ylabel("Niveau [m]", color=MUTED)
    return fig, axes


def style_column(ax: Axes, label: str) -> None:
    """Panel without a scale, such as the soil profile."""
    ax.set_xlim(0, 1)
    ax.set_xticks([])
    ax.set_xlabel(label, color=MUTED)
    ax.tick_params(colors=MUTED, length=0)
    _comma_ticks(ax.yaxis)
    for spine in ax.spines.values():
        spine.set_color(GRID)


def style_values(ax: Axes, label: str) -> None:
    """Panel with a quantity along the horizontal axis, at the top."""
    ax.xaxis.set_label_position("top")
    ax.xaxis.tick_top()
    ax.set_xlabel(label, color=MUTED)
    ax.tick_params(colors=MUTED, length=0)
    ax.grid(color=GRID, linewidth=0.7)
    ax.set_axisbelow(True)
    _comma_ticks(ax.xaxis)
    for spine in ax.spines.values():
        spine.set_visible(False)


def _comma_ticks(axis: Any) -> None:
    from matplotlib.ticker import FuncFormatter

    axis.set_major_formatter(FuncFormatter(
        lambda v, _: f"{v:g}".replace(".", ",").replace("-", "\u2212")))


def soil_layers(ax: Axes, layers: Sequence[tuple[float, str]], bottom: float, *,
                names_at: float | None = 0.5) -> None:
    """Soil layers as areas; `layers` are (top, soil or name)."""
    for i, (top, soil) in enumerate(layers):
        end = max(layers[i + 1][0] if i + 1 < len(layers) else bottom, bottom)
        if top <= bottom:
            break
        name, color, hatch = SOILS.get(soil, (soil or f"Laag {i + 1}", "#eeeeee", ""))
        ax.axhspan(end, top, facecolor=color, edgecolor="#b9b9b9", hatch=hatch, linewidth=0,
                   zorder=0)
        if names_at is not None:
            ax.text(names_at, (top + end) / 2, name, ha="center", va="center", color=INK,
                    fontsize=9, zorder=5, clip_on=True,
                    bbox=dict(facecolor="white", edgecolor="none", alpha=0.85, pad=2))


def layer_lines(axes: Sequence[Axes], tops: Sequence[float]) -> None:
    """Layer boundaries through all panels."""
    for ax in axes:
        for top in tops:
            ax.axhline(top, color="#9c9c9c", linewidth=0.8, zorder=1)


def water_table(axes: Sequence[Axes], level: float) -> None:
    """Groundwater level: line through all panels and the usual triangle."""
    for ax in axes:
        ax.axhline(level, color=WATER, linewidth=1, linestyle=(0, (6, 3)), zorder=3.5)
    axes[0].plot([0.03], [level], marker="v", color=WATER, markersize=8, zorder=6,
                 markeredgecolor="white", transform=axes[0].get_yaxis_transform(), clip_on=False)


def cone_resistance(ax: Axes, z: Sequence[float], qc: Sequence[float], bottom: float) -> None:
    """Cone resistance over depth."""
    ax.plot(qc, z, color=INK, linewidth=1)
    visible = [q for level, q in zip(z, qc) if level >= bottom] or list(qc)
    ax.set_xlim(0, max(5.0, 1.05 * max(visible)))
    style_values(ax, "qc [MPa]")
