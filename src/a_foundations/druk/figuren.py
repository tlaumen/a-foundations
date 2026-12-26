# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tabellen en figuren van de drukpaalberekening."""
from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

from .. import figuren as basis
from .kern import bearing_capacity
from .modellen import Options, Profile, Result
from .palen import BasisPaal

if TYPE_CHECKING:
    import polars
    from matplotlib.figure import Figure

_COLUMNS = {"rb_cal_max": "Rb;cal;max", "rs_cal_max": "Rs;cal;max", "rc_d": "Rc;d",
            "fnk_d": "Fnk;d", "rc_net_d": "Rc;net;d"}
_QUANTITIES = {**_COLUMNS, "rc_cal_max": "Rc;cal;max"}


def bearing_capacities(profiles: Profile | Sequence[Profile], piles: BasisPaal | Sequence[BasisPaal],
                       *, top: float, bottom: float, step: float = 0.25,
                       options: Options = Options(), n_cpts: int | None = None) -> list[Result]:
    """Draagkracht per paal, sondering en puntniveau, van `top` tot en met `bottom`.

    n_cpts   aantal sonderingen voor xi; None = het aantal opgegeven profielen
    """
    profiles = [profiles] if isinstance(profiles, Profile) else list(profiles)
    piles = [piles] if isinstance(piles, BasisPaal) else list(piles)
    for kind, items in (("sondering", profiles), ("paal", piles)):
        names = [x.name for x in items]
        if len(set(names)) < len(names):
            raise ValueError(f"elke {kind} moet een eigen naam hebben")
    if not step > 0 or bottom > top:
        raise ValueError("bottom moet onder top liggen en step moet positief zijn")
    levels = [round(top - i * step, 6) for i in range(int((top - bottom) / step + 1e-9) + 1)]
    n = len(profiles) if n_cpts is None else n_cpts
    return [bearing_capacity(prof, pile, level, options, n_cpts=n)
            for pile in piles for prof in profiles for level in levels]


def _group(results: Sequence[Result]) -> dict[tuple[str, str], list[Result]]:
    groups: dict[tuple[str, str], list[Result]] = {}
    for r in results:
        groups.setdefault((r.pile, r.cpt), []).append(r)
    return {key: sorted(rows, key=lambda r: -r.level) for key, rows in groups.items()}


def capacity_tables(results: Sequence[Result]) -> dict[tuple[str, str], polars.DataFrame]:
    """Een tabel per (paal, sondering) met de draagkracht over de diepte, in kN."""
    import polars

    return {key: polars.DataFrame(
        {"Niveau": [r.level for r in rows]}
        | {name: [getattr(r, field) for r in rows] for field, name in _COLUMNS.items()})
        for key, rows in _group(results).items()}


def plot_tables(results: Sequence[Result]) -> dict[tuple[str, str], Figure]:
    """De tabellen van `capacity_tables` als figuur, een per (paal, sondering)."""
    plt = basis.pyplot()
    figures = {}
    for (pile, cpt), rows in _group(results).items():
        row = 0.24
        fig, ax = plt.subplots(figsize=(7.2, 0.95 + row * (len(rows) + 1)), facecolor="white")
        fig.subplots_adjust(left=0.03, right=0.97, bottom=0.12 / fig.get_figheight(),
                            top=1 - 0.55 / fig.get_figheight())
        ax.axis("off")
        fig.text(0.03, 1 - 0.32 / fig.get_figheight(), f"{pile}, sondering {cpt}", fontsize=12,
                 fontweight="bold", color=basis.INK)
        table = ax.table(
            [[basis.number(r.level, 2)] + [basis.number(getattr(r, f), 0) for f in _COLUMNS]
             for r in rows],
            colLabels=["Niveau [m]"] + [f"{name} [kN]" for name in _COLUMNS.values()],
            cellLoc="right", colLoc="right", bbox=[0, 0, 1, 1])
        table.auto_set_font_size(False)
        table.set_fontsize(9)
        for (i, _), cell in table.get_celld().items():
            cell.set_edgecolor(basis.GRID)
            cell.set_linewidth(0.7)
            cell.visible_edges = "B"
            cell.get_text().set_color(basis.INK)
            if i == 0:
                cell.get_text().set_fontweight("bold")
                cell.set_edgecolor(basis.MUTED)
        figures[pile, cpt] = fig
    return figures


def _ground(prof: Profile, bottom: float, axes) -> None:
    """Grondprofiel in het eerste paneel; laaggrenzen, water en ontgraving door alle panelen."""
    basis.soil_layers(axes[0], [(lay.top, str(lay.soil)) for lay in prof.layers], bottom)
    basis.style_column(axes[0], "Grond")
    basis.layer_lines(axes, [lay.top for lay in prof.layers])
    if prof.surface < prof.layers[0].top:
        for ax in axes:
            ax.axhspan(prof.surface, prof.layers[0].top, facecolor="white", alpha=0.72, zorder=3)
            ax.axhline(prof.surface, color=basis.EXCAVATION, linewidth=1.8, zorder=4)
        axes[0].text(0.5, prof.surface, f"ontgraving {basis.number(prof.surface, 2)}",
                     ha="center", va="bottom", fontsize=8, color=basis.INK, zorder=6)
    basis.water_table(axes, prof.phreatic)


def _limits(prof: Profile, bottom: float | None) -> tuple[float, float]:
    end = prof.z[-1] if bottom is None else bottom
    top = max(prof.layers[0].top, prof.z[0])
    if end >= top:
        raise ValueError("bottom moet onder maaiveld liggen")
    return top + 0.02 * (top - end), end


def plot_profile(profile: Profile, *, bottom: float | None = None) -> Figure:
    """Grondprofiel, qc en Rf met de kleefzones, grondwaterstand en ontgraving.

    bottom   onderkant van de figuur [m]; None = hele sondering
    """
    top, end = _limits(profile, bottom)
    has_rf = profile.rf is not None
    widths = [1.5, 4.2, 2.2, 1.0] if has_rf else [1.5, 4.8, 1.0]
    fig, axes = basis.panels(widths, title=f"Sondering {profile.name}", top=top, bottom=end)
    _ground(profile, end, axes[:-1])
    basis.cone_resistance(axes[1], profile.z, profile.qc, end)
    if has_rf:
        axes[2].plot([float("nan") if v is None else v for v in profile.rf], profile.z,
                     color=basis.MUTED, linewidth=1)
        axes[2].set_xlim(0, 10)
        basis.style_values(axes[2], "Rf [%]")

    zone = axes[-1]
    basis.style_column(zone, "Kleef")
    surface = profile.surface
    for upper, lower, color, text in (
            (surface, max(profile.bottom_negative, end), basis.NEGATIVE, "negatief \u2193"),
            (min(profile.top_positive, surface), end, basis.POSITIVE, "positief \u2191")):
        if lower >= upper:
            continue
        zone.axhspan(lower, upper, facecolor=color, alpha=0.28, linewidth=0)
        zone.text(0.5, (upper + lower) / 2, text, rotation=90, ha="center", va="center",
                  rotation_mode="anchor", fontsize=9, color=basis.INK, clip_on=True)
        for level in (upper, lower):
            zone.axhline(level, color=color, linewidth=1)
    return fig


def plot_capacity(profile: Profile, results: Sequence[Result], *, quantity: str = "rc_cal_max",
                  bottom: float | None = None) -> Figure:
    """Grondprofiel, qc en draagvermogen per paal over het puntniveau, voor een sondering.

    results    uitkomsten van `bearing_capacities`; andere sonderingen worden overgeslagen
    quantity   rc_cal_max (standaard, voor deling door xi en gamma), rb_cal_max, rs_cal_max,
               rc_d, fnk_d of rc_net_d
    bottom     onderkant van de figuur [m]; None = hele sondering
    """
    if quantity not in _QUANTITIES:
        raise ValueError(f"quantity moet een van {', '.join(_QUANTITIES)} zijn")
    groups = {pile: rows for (pile, cpt), rows in _group(results).items() if cpt == profile.name}
    if not groups:
        raise ValueError(f"geen resultaten voor sondering {profile.name}")
    if len(groups) > len(basis.SERIES):
        raise ValueError(f"een figuur toont hooguit {len(basis.SERIES)} palen, dit zijn er "
                         f"{len(groups)}; verdeel ze over meer figuren")
    top, end = _limits(profile, bottom)
    fig, axes = basis.panels([1.5, 3.2, 4.8], title=f"Draagvermogen bij sondering {profile.name}",
                             top=top, bottom=end)
    _ground(profile, end, axes)
    basis.cone_resistance(axes[1], profile.z, profile.qc, end)
    ax = axes[2]
    for (pile, rows), color, line in zip(groups.items(), basis.SERIES, basis.STYLES):
        ax.plot([getattr(r, quantity) for r in rows], [r.level for r in rows], color=color,
                linestyle=line, linewidth=2, label=pile, zorder=5,
                marker="o" if len(rows) == 1 else None)
    if min(getattr(r, quantity) for rows in groups.values() for r in rows) >= 0:
        ax.set_xlim(left=0)
    note = ", zonder \u03be en \u03b3" if quantity.endswith("cal_max") else ""
    basis.style_values(ax, f"{_QUANTITIES[quantity]} [kN]{note}")
    ax.legend(loc="upper right", frameon=True, facecolor="white", edgecolor="none",
              framealpha=0.9, fontsize=9, labelcolor=basis.INK).set_zorder(7)
    return fig
