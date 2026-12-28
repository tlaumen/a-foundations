# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tables and figures of the bearing pile calculation."""
from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

from .. import figures as common
from .core import bearing_capacity
from .model import check_names, level_range
from .models import Options, Profile, Result
from .piles import BasePile

if TYPE_CHECKING:
    import polars
    from matplotlib.figure import Figure

_COLUMNS = {"rb_cal_max": "Rb;cal;max", "rs_cal_max": "Rs;cal;max", "rc_d": "Rc;d",
            "fnk_d": "Fnk;d", "rc_net_d": "Rc;net;d"}
_QUANTITIES = {**_COLUMNS, "rc_cal_max": "Rc;cal;max"}


def bearing_capacities(profiles: Profile | Sequence[Profile], piles: BasePile | Sequence[BasePile],
                       *, top: float, bottom: float, step: float = 0.25,
                       options: Options = Options(), n_cpts: int | None = None) -> list[Result]:
    """Capacity per pile, CPT and tip level, from `top` down to and including `bottom`.

    n_cpts   number of CPTs for xi; None = the number of profiles given
    """
    profiles = [profiles] if isinstance(profiles, Profile) else list(profiles)
    piles = [piles] if isinstance(piles, BasePile) else list(piles)
    check_names(profiles, piles)
    levels = level_range(top, bottom, step)
    n = len(profiles) if n_cpts is None else n_cpts
    return [bearing_capacity(prof, pile, level, options, n_cpts=n)
            for pile in piles for prof in profiles for level in levels]


def _group(results: Sequence[Result]) -> dict[tuple[str, str], list[Result]]:
    groups: dict[tuple[str, str], list[Result]] = {}
    for r in results:
        groups.setdefault((r.pile, r.cpt), []).append(r)
    return {key: sorted(rows, key=lambda r: -r.level) for key, rows in groups.items()}


def capacity_tables(results: Sequence[Result]) -> dict[tuple[str, str], polars.DataFrame]:
    """One table per (pile, CPT) with the capacity over depth, in kN."""
    import polars

    return {key: polars.DataFrame(
        {"Niveau": [r.level for r in rows]}
        | {name: [getattr(r, field) for r in rows] for field, name in _COLUMNS.items()})
        for key, rows in _group(results).items()}


def plot_tables(results: Sequence[Result]) -> dict[tuple[str, str], Figure]:
    """The tables of `capacity_tables` as figures, one per (pile, CPT)."""
    plt = common.pyplot()
    figures = {}
    for (pile, cpt), rows in _group(results).items():
        row = 0.24
        fig, ax = plt.subplots(figsize=(7.2, 0.95 + row * (len(rows) + 1)), facecolor="white")
        fig.subplots_adjust(left=0.03, right=0.97, bottom=0.12 / fig.get_figheight(),
                            top=1 - 0.55 / fig.get_figheight())
        ax.axis("off")
        fig.text(0.03, 1 - 0.32 / fig.get_figheight(), f"{pile}, sondering {cpt}", fontsize=12,
                 fontweight="bold", color=common.INK)
        table = ax.table(
            [[common.number(r.level, 2)] + [common.number(getattr(r, f), 0) for f in _COLUMNS]
             for r in rows],
            colLabels=["Niveau [m]"] + [f"{name} [kN]" for name in _COLUMNS.values()],
            cellLoc="right", colLoc="right", bbox=[0, 0, 1, 1])
        table.auto_set_font_size(False)
        table.set_fontsize(9)
        for (i, _), cell in table.get_celld().items():
            cell.set_edgecolor(common.GRID)
            cell.set_linewidth(0.7)
            cell.visible_edges = "B"
            cell.get_text().set_color(common.INK)
            if i == 0:
                cell.get_text().set_fontweight("bold")
                cell.set_edgecolor(common.MUTED)
        figures[pile, cpt] = fig
    return figures


def _ground(prof: Profile, bottom: float, axes) -> None:
    """Soil profile in the first panel; layer boundaries, water and excavation through all panels."""
    common.soil_layers(axes[0], [(lay.top, str(lay.soil)) for lay in prof.layers], bottom)
    common.style_column(axes[0], "Grond")
    common.layer_lines(axes, [lay.top for lay in prof.layers])
    if prof.surface < prof.layers[0].top:
        for ax in axes:
            ax.axhspan(prof.surface, prof.layers[0].top, facecolor="white", alpha=0.72, zorder=3)
            ax.axhline(prof.surface, color=common.EXCAVATION, linewidth=1.8, zorder=4)
        axes[0].text(0.5, prof.surface, f"ontgraving {common.number(prof.surface, 2)}",
                     ha="center", va="bottom", fontsize=8, color=common.INK, zorder=6)
    common.water_table(axes, prof.phreatic)


def _limits(prof: Profile, bottom: float | None) -> tuple[float, float]:
    end = prof.z[-1] if bottom is None else bottom
    top = max(prof.layers[0].top, prof.z[0])
    if end >= top:
        raise ValueError("bottom must be below ground level")
    return top + 0.02 * (top - end), end


def plot_profile(profile: Profile, *, bottom: float | None = None) -> Figure:
    """Soil profile, qc and Rf with the friction zones, groundwater level and excavation.

    bottom   bottom of the figure [m]; None = the whole CPT
    """
    top, end = _limits(profile, bottom)
    has_rf = profile.rf is not None
    widths = [1.5, 4.2, 2.2, 1.0] if has_rf else [1.5, 4.8, 1.0]
    fig, axes = common.panels(widths, title=f"Sondering {profile.name}", top=top, bottom=end)
    _ground(profile, end, axes[:-1])
    common.cone_resistance(axes[1], profile.z, profile.qc, end)
    if has_rf:
        axes[2].plot([float("nan") if v is None else v for v in profile.rf], profile.z,
                     color=common.MUTED, linewidth=1)
        axes[2].set_xlim(0, 10)
        common.style_values(axes[2], "Rf [%]")

    zone = axes[-1]
    common.style_column(zone, "Kleef")
    surface = profile.surface
    for upper, lower, color, text in (
            (surface, max(profile.bottom_negative, end), common.NEGATIVE, "negatief \u2193"),
            (min(profile.top_positive, surface), end, common.POSITIVE, "positief \u2191")):
        if lower >= upper:
            continue
        zone.axhspan(lower, upper, facecolor=color, alpha=0.28, linewidth=0)
        zone.text(0.5, (upper + lower) / 2, text, rotation=90, ha="center", va="center",
                  rotation_mode="anchor", fontsize=9, color=common.INK, clip_on=True)
        for level in (upper, lower):
            zone.axhline(level, color=color, linewidth=1)
    return fig


def plot_capacity(profile: Profile, results: Sequence[Result], *, quantity: str = "rc_cal_max",
                  bottom: float | None = None) -> Figure:
    """Soil profile, qc and capacity per pile over the tip level, for one CPT.

    results    results of `bearing_capacities`; other CPTs are skipped
    quantity   rc_cal_max (default, before division by xi and gamma), rb_cal_max, rs_cal_max,
               rc_d, fnk_d or rc_net_d
    bottom     bottom of the figure [m]; None = the whole CPT
    """
    if quantity not in _QUANTITIES:
        raise ValueError(f"quantity must be one of {', '.join(_QUANTITIES)}")
    groups = {pile: rows for (pile, cpt), rows in _group(results).items() if cpt == profile.name}
    if not groups:
        raise ValueError(f"no results for CPT {profile.name}")
    if len(groups) > len(common.SERIES):
        raise ValueError(f"a figure shows at most {len(common.SERIES)} piles, these are "
                         f"{len(groups)}; split them over more figures")
    top, end = _limits(profile, bottom)
    fig, axes = common.panels([1.5, 3.2, 4.8], title=f"Draagvermogen bij sondering {profile.name}",
                              top=top, bottom=end)
    _ground(profile, end, axes)
    common.cone_resistance(axes[1], profile.z, profile.qc, end)
    ax = axes[2]
    for (pile, rows), color, line in zip(groups.items(), common.SERIES, common.STYLES):
        ax.plot([getattr(r, quantity) for r in rows], [r.level for r in rows], color=color,
                linestyle=line, linewidth=2, label=pile, zorder=5,
                marker="o" if len(rows) == 1 else None)
    if min(getattr(r, quantity) for rows in groups.values() for r in rows) >= 0:
        ax.set_xlim(left=0)
    note = ", zonder \u03be en \u03b3" if quantity.endswith("cal_max") else ""
    common.style_values(ax, f"{_QUANTITIES[quantity]} [kN]{note}")
    ax.legend(loc="upper right", frameon=True, facecolor="white", edgecolor="none",
              framealpha=0.9, fontsize=9, labelcolor=common.INK).set_zorder(7)
    return fig
