# SPDX-License-Identifier: AGPL-3.0-or-later
"""Results as Dutch text: a table with all checks and a report with all values used."""
from __future__ import annotations

from collections.abc import Sequence
from math import atan, degrees
from textwrap import wrap

from . import core
from .models import (
    BearingCapacity,
    Check,
    CheckType,
    CircularFooting,
    RectangularFooting,
    Result,
    ShallowFoundationModel,
    SlidingCapacity,
    SlopeMethod,
    SlopeStatus,
    StripFooting,
)

CHECKS = {
    CheckType.BEARING_DRAINED: "Draagkracht gedraineerd",
    CheckType.BEARING_UNDRAINED: "Draagkracht ongedraineerd",
    CheckType.PUNCHING_DRAINED: "Doorponsen gedraineerd",
    CheckType.PUNCHING_UNDRAINED: "Doorponsen ongedraineerd",
    CheckType.SLIDING_DRAINED: "Schuiven gedraineerd",
    CheckType.SLIDING_UNDRAINED: "Schuiven ongedraineerd",
}
SLOPE_METHODS = {SlopeMethod.GROUND_LEVEL: "maaiveld", SlopeMethod.FOUNDATION_EDGE: "funderingsrand"}
SLOPE_STATUS = {
    SlopeStatus.NO_SLOPE: "geen talud",
    SlopeStatus.OUTSIDE_INFLUENCE: "berm breder dan de invloedsbreedte: geen reductie",
    SlopeStatus.GENTLE: "talud flauwer dan phi'd/2: geen reductie",
    SlopeStatus.BELOW_TOE: "vlak op of onder de teen: maaiveld op teenniveau",
    SlopeStatus.REDUCTION: "reductie",
    SlopeStatus.TOO_STEEP: "te steil voor de formules: uitkomst indicatief",
}


def check_name(check: Check) -> str:
    """Dutch name of a check."""
    return CHECKS[check.kind]


def _n(value: float | None, decimals: int = 2) -> str:
    return "-" if value is None else f"{value:.{decimals}f}"


def _table(head: Sequence[str], rows: Sequence[Sequence[str]], indent: str = "") -> list[str]:
    """Table with the first column aligned left and the rest right."""
    widths = [max(len(r[i]) for r in (head, *rows)) for i in range(len(head))]

    def line(cells):
        return (indent + "  ".join(c.ljust(w) if i == 0 else c.rjust(w)
                                   for i, (c, w) in enumerate(zip(cells, widths)))).rstrip()
    return [line(head), indent + "-" * (sum(widths) + 2 * (len(widths) - 1)), *map(line, rows)]


def _fields(rows: Sequence[tuple[str, str]], indent: str = "  ") -> list[str]:
    width = max(len(name) for name, _ in rows)
    return [f"{indent}{name.ljust(width)}  {value}" for name, value in rows]


# ------------------------------------------------------------------------------------ table
def _checks(result: Result) -> list[str]:
    governing = result.governing
    rows = [(check_name(t), _n(t.level), _n(t.load, 1), _n(t.resistance, 1), _n(t.unity_check),
             ("voldoet" if t.passes else "voldoet niet") + (" *" if t is governing else "  "))
            for t in result.checks]
    lines = _table(("Toets", "Niveau [m]", "Ed [kN]", "Rd [kN]", "u.c.", "Oordeel  "), rows)
    return [*lines, "* maatgevend"]


def _messages(result: Result) -> list[str]:
    return [line for m in result.messages for line in wrap(m, 78, initial_indent="! ", subsequent_indent="  ")]


def check_table(results: Result | Sequence[Result]) -> str:
    """One table per load combination with all checks, to print."""
    results = [results] if isinstance(results, Result) else list(results)
    blocks = []
    for r in results:
        verdict = "voldoet" if r.passes else "VOLDOET NIET"
        lines = [f"Belasting {r.load}: {verdict}", "", *_checks(r)]
        lines += _messages(r)
        blocks.append("\n".join(lines))
    return "\n\n\n".join(blocks)


# --------------------------------------------------------------------------------- report
def _heading(text: str, char: str = "=") -> list[str]:
    return ["", text, char * len(text)]


def _input(model: ShallowFoundationModel) -> list[str]:
    f = model.foundation
    if isinstance(f, StripFooting):
        size = f"strook, breedte {f.width:.2f} m (krachten per meter)"
    elif isinstance(f, CircularFooting):
        size = f"ronde poer, diameter {f.diameter:.2f} m"
    else:
        assert isinstance(f, RectangularFooting)
        size = f"rechthoekige poer, breedte {f.width:.2f} m, lengte {f.length:.2f} m"
    rows = [("fundering", size),
            ("uitvoering", "in het werk gestort: delta = phi'" if f.cast_in_situ
             else "prefab: delta = 2/3 phi'"),
            ("maaiveld", f"{model.ground_level:.2f} m"),
            ("aanlegniveau", f"{model.foundation_level:.2f} m"),
            ("grondwater", f"{model.water_level:.2f} m"),
            ("spleet mogelijk", "ja: ongedraineerd schuiven hooguit 0,4 Vd" if model.gap_possible
             else "nee")]
    if t := model.slope:
        rows += [("talud", f"berm {t.berm:.2f} m, lengte {t.length:.2f} m, hoogte {t.height:.2f} m, "
                           f"helling {degrees(atan(t.height / t.length)):.1f} graden"),
                 ("taludmethode", " en ".join(SLOPE_METHODS[m] for m in t.methods))]
    else:
        rows.append(("talud", "geen"))
    out = [*_heading("Invoer"), *_fields(rows), ""]
    out += _table(("Grondsoort (rep.)", "gamma [kN/m3]", "gamma;sat", "phi' [gr]", "c' [kPa]", "cu [kPa]"),
                  [(g.name, _n(g.gamma_dry), _n(g.gamma_sat), _n(g.phi, 1), _n(g.cohesion, 1), _n(g.cu, 1))
                   for g in model.soil_types], "  ")
    tops = [lay.top for lay in model.layers]
    out += ["", *_table(("Laag", "bovenkant [m]", "onderkant [m]"),
                        [(lay.soil.name, _n(lay.top), _n(low)) for lay, low in
                         zip(model.layers, [*tops[1:], None])], "  ")]
    out += ["", *_table(("Belasting (d)", "V [kN]", "H_b [kN]", "H_l [kN]", "M_b [kNm]", "M_l [kNm]"),
                        [(b.name, *(_n(x, 1) for x in (b.V, b.H_b, b.H_l, b.M_b, b.M_l)))
                         for b in model.loads], "  ")]
    return [*out, "", "  Partiele factoren (vast)", *_fields([
        ("tan phi'", _n(core.GAMMA_PHI)), ("c'", _n(core.GAMMA_C)), ("cu", _n(core.GAMMA_CU) + " (te valideren)"),
        ("volumiek gewicht", _n(core.GAMMA_GAMMA)),
        ("grondgewicht bij schuiven", _n(core.GAMMA_FAVOURABLE) + " (gunstig, te valideren)")], "    ")]


def _sizes(r: BearingCapacity | SlidingCapacity) -> tuple[str, str]:
    return "effectieve maten", f"b' = {r.b_eff:.3f} m, l' = {r.l_eff:.3f} m"


def _bearing_capacity(r: BearingCapacity) -> list[str]:
    drained = r.phi is not None
    rows = [("maten van het vlak", f"B = {r.B:.3f} m, L = {r.L:.3f} m"),
            ("last", f"V = {r.V:.2f} kN, H_b = {r.H_b:.2f} kN, H_l = {r.H_l:.2f} kN"),
            ("excentriciteit", f"e_b = {r.e_b:.3f} m, e_l = {r.e_l:.3f} m"),
            _sizes(r),
            ("H/V voor invloedsgrafiek", _n(r.h_over_v, 3)),
            ("invloedsdiepte ze", f"{r.influence_depth:.3f} m = {r.influence_depth / r.b_eff:.2f} b'"),
            ("invloedsbreedte ae", f"{r.influence_width:.3f} m = {r.influence_width / r.b_eff:.2f} b'")]
    if drained:
        rows += [("phi' gewogen", f"rep. {r.phi_rep:.2f}, reken {r.phi:.2f} graden"),
                 ("c' gewogen", f"rep. {r.cohesion_rep:.2f}, reken {r.cohesion:.2f} kPa"),
                 ("effectief gewicht gewogen", f"reken {r.gamma:.2f} kN/m3")]
    else:
        rows.append(("cu laagste binnen ze", f"rep. {r.cu_rep:.2f}, reken {r.cu:.2f} kPa"))
    rows.append(("dekking", f"{r.overburden:.2f} kPa"))
    slope = SLOPE_STATUS[r.slope_status]
    if r.slope_angle is not None:
        slope += f", methode {SLOPE_METHODS[r.slope_method]}, rekenhoek {r.slope_angle:.1f} graden"
    rows.append(("talud", slope))
    if r.slip_below_foundation:
        rows.append(("glijvlak", "onder de fundering door: zonder dekking, i = 1 (te valideren)"))
    out = _fields(rows, "    ")
    layers = [(p.soil, _n(p.top), _n(p.bottom), f"{100 * p.weight:.1f} %") for p in r.layers]
    n = 4 if drained else 3                     # undrained uses the lowest cu, not the average
    out += ["", *_table(("Laag binnen ze", "van [m]", "tot [m]", "gewicht")[:n], [x[:n] for x in layers], "    ")]
    names = ("c' of cu", "dekking q", "gamma")
    factors = zip(names, r.bearing_factors, r.shape_factors, r.inclination_factors, r.slope_factors, r.stress_terms)
    terms = [(name, _n(n, 3), _n(s, 3), _n(i, 3), _n(lam, 3), _n(sigma, 1))
             for name, n, s, i, lam, sigma in factors if drained or name != "gamma"]
    out += ["", *_table(("Term", "N", "vorm s", "helling i", "talud l", "sigma [kPa]"), terms, "    ")]
    total = sum(r.stress_terms)
    return [*out, "", f"    Rd = b' l' sigma'max;d = {r.b_eff:.3f} x {r.l_eff:.3f} x {total:.1f} = "
                      f"{r.resistance:.1f} kN"]


def _sliding(r: SlidingCapacity, resistance: float) -> list[str]:
    rows = [("grond", r.soil), ("last", f"V = {r.V:.2f} kN, H_b = {r.H_b:.2f} kN, H_l = {r.H_l:.2f} kN")]
    if r.delta is not None:
        rows += [("phi'", f"rep. {r.phi_rep:.2f}, reken {r.phi:.2f} graden"),
                 ("delta", f"reken {r.delta:.2f} graden")]
        formula = f"V tan(delta) = {resistance:.1f} kN"
    else:
        rows += [_sizes(r), ("cu", f"rep. {r.cu_rep:.2f}, reken {r.cu:.2f} kPa")]
        formula = (f"0,4 V = {resistance:.1f} kN (spleet mogelijk, te valideren)" if r.limited
                   else f"b' l' cu = {resistance:.1f} kN")
    return [*_fields(rows, "    "), "", f"    Rd = {formula}"]


def report(model: ShallowFoundationModel, results: Result | Sequence[Result] | None = None) -> str:
    """Input, checks and all values used, as text.

    results   results of `model.calculate()`; None = calculate here
    """
    if results is None:
        results = model.calculate()
    results = [results] if isinstance(results, Result) else list(results)
    out = ["Fundering op staal", "Draagkracht volgens NEN 9997-1; niveaus in m, krachten in kN",
           *_input(model)]
    for r in results:
        out += [*_heading(f"Belasting {r.load}"), ""]
        out += [("  " + line).rstrip() for line in _checks(r)]
        for i, t in enumerate(r.checks, start=1):
            out += ["", f"  {i}. {check_name(t)} op {t.level:.2f} m: u.c. = {_n(t.unity_check)}"]
            out += _bearing_capacity(t.bearing_capacity) if t.bearing_capacity else _sliding(t.sliding_capacity, t.resistance)
        if r.messages:
            out += ["", "  Meldingen", *("    " + line for line in _messages(r))]
    return "\n".join([*out, "", "Niet getoetst: zakking, squeezing, totale stabiliteit en de sterkte van het beton.",
                      "Zie docs/ondiep-rekenregels.md voor de aannames die nog gevalideerd moeten worden."])
