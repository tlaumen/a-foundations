# SPDX-License-Identifier: AGPL-3.0-or-later
"""Adapter: calculate a `DSheetPilingModel` of d-geolib or a .shi file.

    from a_foundations.lateral import geolib as gh

    r = gh.calculate(model)                  # DSheetPilingModel, built or parsed
    pile = gh.convert(model)                 # only convert to lateral.LateralPileModel
    pile = gh.read_shi("pile.shi")           # directly from the file, without GEOLib

A GEOLib model is first written as .shi text and then read. This way the adapter works for
built and for parsed models, and the core sees exactly the (rounded) input that
D-Sheet Piling would get.

What the core does not know raises UnsupportedModel; nothing is silently omitted.
"""
from __future__ import annotations

import re
import warnings
from collections.abc import Mapping
from io import BytesIO
from pathlib import Path

from ..common import UnsupportedModel
from . import core
from .models import (
    HorizontalForce,
    LateralPileModel,
    Layer,
    Moment,
    PileSection,
    Result,
    RigidSupport,
    SpringSupport,
)

KValues = Mapping[str, "float | tuple[float, float]"]
_GEOLIB_DEFAULT_K = 5.0  # default value of k_1_top and k_1_bottom in GEOLib


def convert(model, *, k_values: KValues | None = None) -> LateralPileModel:
    """Convert a `geolib.models.dsheetpiling.DSheetPilingModel`.

    `k_values` gives a modulus of subgrade reaction per soil (name), as a number or as
    (top, bottom). It overrides the value of the model and is required for Menard soils.
    """
    buffer = BytesIO()
    model.serialize(buffer)
    raw = buffer.getvalue()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        text = raw.decode("cp1252")
    return _convert(text, k_values)


def calculate(model, *, k_values: KValues | None = None, element_size: float = 0.05,
              max_layer_thickness: float | None = None) -> Result:
    """Convert a `DSheetPilingModel` and calculate it."""
    return core.solve(convert(model, k_values=k_values), element_size=element_size,
                      max_layer_thickness=max_layer_thickness)


def read_shi(path: str | Path, *, k_values: KValues | None = None) -> LateralPileModel:
    """Read a .shi file directly, without GEOLib."""
    return _convert(Path(path).read_text(encoding="cp1252", errors="replace"), k_values)


def _require(ok, message):
    if not ok:
        raise UnsupportedModel(message)


def _block(text, name, required=False):
    m = re.search(rf"^\[{name}\][ \t]*\n(.*?)^\[END OF {name}\]", text, re.S | re.M)
    if m is None and required:
        raise ValueError(f"block [{name}] is missing in the input")
    return [line.strip() for line in m.group(1).splitlines() if line.strip()] if m else []


def _groups(text, name):
    """Repeated blocks with a name on the first line, followed by key=value."""
    for body in re.findall(rf"^\[{name}\][ \t]*\n(.*?)^\[END OF {name}\]", text, re.S | re.M):
        first, _, rest = body.partition("\n")
        yield first.strip(), dict(re.findall(r"^\s*(\w+)=(.*?)\s*$", rest, re.M))


def _leading(line, label):
    if label not in line:
        raise ValueError(f"unexpected line in the input: '{line}', expected '{label}'")
    return [float(v) for v in line.split(label)[0].split()]


def _table(text, block, columns):
    """Lines 'nr number ... name' -> {name: [numbers]}."""
    out = {}
    for line in _block(text, block)[1:]:
        parts = line.split(None, columns + 1)
        if not parts[0].isdigit():
            continue  # header
        name = parts[columns + 1] if len(parts) > columns + 1 else ""
        if name in out:
            raise ValueError(f"[{block}]: name '{name}' occurs more than once")
        out[name] = [float(v) for v in parts[1:columns + 1]]
    return out


def _profiles(text):
    lines = _block(text, "SOIL PROFILES", required=True)
    curves = int(_leading(lines[0], "Number of spring")[0])
    i = next(j for j, l in enumerate(lines) if "Number of soil profiles" in l) + 1
    profiles = {}
    while i < len(lines):
        count = int(_leading(lines[i + 3], "Number of soil layers")[0])
        rows = [l.split(None, 4) for l in lines[i + 5:i + 5 + count]]
        profiles[lines[i]] = [(*map(float, r[1:4]), r[4]) for r in rows]
        i += 5 + count
    return curves, profiles


def _surfaces(text):
    lines, i, out = _block(text, "SURFACES", required=True), 1, {}
    while i < len(lines):
        _, count, name = lines[i].split(None, 2)
        rows = lines[i + 4:i + 4 + int(count)]
        out[name] = [float(r.split()[2]) for r in rows]
        i += 4 + int(count)
    return out


def _water_levels(text):
    lines = _block(text, "WATERLEVELS", required=True)
    size = 1 + int(_leading(lines[1], "Number of Data")[0])
    return {lines[i]: float(lines[i + 1]) for i in range(2, len(lines), size)}


def _stage(text):
    """The (only) construction stage: levels, profile and names of active loads."""
    lines = _block(text, "CONSTRUCTION STAGES", required=True)
    count = int(_leading(lines[0], "Number of Construction stages")[0])
    _require(count == 1, f"a single pile model has 1 construction stage, this model has {count}")
    stage = dict(zip(("surface_l", "surface_r", "water_l", "water_r", "profile_l", "profile_r"),
                     lines[3:9]))
    _require(_leading(lines[10], "Use top displacement")[0] == 0,
             "a prescribed displacement of the pile head is not supported")
    i = 11
    for key in ("Anchors", "Struts", "Spring supports", "Rigid supports", "Uniform loads",
                "Surcharge loads", "Horizontal line loads", "Moments", "Normal forces"):
        n = int(sum(_leading(lines[i], key)))
        stage[key] = [l.split(None, 1)[1] if " " in l else "" for l in lines[i + 1:i + 1 + n]]
        i += 1 + n
    return stage


def _sections(text):
    lines = _block(text, "SHEET PILING", required=True)
    top = _leading(lines[1], "Level top")[0]
    length = _leading(lines[2], "Length")[0]
    sections = []
    for name, d in _groups(text, "SHEET PILING ELEMENT"):
        def value(key):
            return float(d[f"SheetPilingElement{key}"])

        moment = (value("MaxCharacteristicMoment") * value("KMod") / value("MaterialFactor")
                  * float(d["sSheetPilingElementReductionFactorMaxMoment"]))
        sections.append(PileSection(
            bottom=value("Level"), EI=value("EI") * value("ReductionFactorEI"),
            width=value("Width"), max_moment=moment or None))
    sections.sort(key=lambda s: -s.bottom)
    if abs(top - length - sections[-1].bottom) > 0.0101:
        raise ValueError(f"pile length {length} m does not match the bottom of the last "
                         f"section ({sections[-1].bottom} m)")
    return top, sections


def _layers(text, rows, k_values):
    soils = dict(_groups(text, "SOIL"))
    unknown = set(k_values) - set(soils)
    if unknown:
        raise ValueError(f"k_values contains unknown soils: {sorted(unknown)}")
    layers = []
    for top, pore_top, pore_bottom, name in rows:
        if name not in soils:
            raise ValueError(f"soil '{name}' is missing")
        d = soils[name]
        _require(d["SoilUseBrinchHansen"] == "1",
                 f"soil '{name}' has manual Ka/K0/Kp; only Brinch Hansen is supported")
        _require(float(d["SoilShellFactor"]) == 1,
                 f"soil '{name}' has a shell factor, which is not supported")
        if name in k_values:
            k = k_values[name]
            k_top, k_bottom = k if isinstance(k, (tuple, list)) else (k, k)
        else:
            _require(d["SoilUseMenard"] == "0",
                     f"soil '{name}' uses Menard; provide k with k_values={{'{name}': ...}}")
            k_top, k_bottom = float(d["SoilKb1"]), float(d["SoilKo1"])
            if _GEOLIB_DEFAULT_K in (k_top, k_bottom):
                warnings.warn(
                    f"soil '{name}': k = {k_top:g} (top) / {k_bottom:g} (bottom) kN/m3. 5 is the "
                    "default of GEOLib; were k_1_top or k_1_bottom forgotten?", stacklevel=4)
        layers.append(Layer(
            top=top, gamma_dry=float(d["SoilGamDry"]), gamma_sat=float(d["SoilGamWet"]),
            cohesion=float(d["SoilCohesion"]), phi=float(d["SoilPhi"]), k_top=float(k_top),
            k_bottom=float(k_bottom), pore_top=pore_top, pore_bottom=pore_bottom, name=name))
    return layers


def _convert(text, k_values):
    text = text.replace("\r", "")
    model = _block(text, "MODEL", required=True)
    flag = {l.split(":", 1)[1].split("=")[0].strip(): l.split(":")[0].strip() for l in model}
    _require(model[0].startswith("1"), "this is not a single pile model")
    _require(model[3].startswith("0"), "only piles loaded by forces are supported, "
                                       "not by soil displacements")
    _require(flag.get("Elastic calculation", "1") == "1",
             "a plastic pile is not supported")
    calculation = re.search(r"^InputCalculationType=(\d+)", text, re.M | re.I)
    _require(calculation is None or calculation[1] == "0",
             "only the standard calculation is supported, without partial factors")

    curves, profiles = _profiles(text)
    _require(curves == 1, f"the model uses {curves} spring branches, only 1 is supported. "
             "Note: the default of GEOLib is 3; use "
             "model.set_curve_settings(CurveSettings(curve_number=1))")

    stage = _stage(text)
    surfaces, waters = _surfaces(text), _water_levels(text)
    levels = {v for side in "lr" for v in surfaces[stage[f"surface_{side}"]]}
    _require(len(levels) == 1, "the ground level must be horizontal and equal on both sides")
    water = {waters[stage[f"water_{side}"]] for side in "lr"}
    _require(len(water) == 1, "the water level must be equal on both sides")
    _require(stage["profile_l"] == stage["profile_r"],
             "the soil profile must be equal on both sides")
    _require(not stage["Anchors"] and not stage["Struts"],
             "anchors and struts are not supported")
    if stage["Uniform loads"] or stage["Surcharge loads"]:
        warnings.warn("surcharge loads have no effect on a pile loaded by forces",
                      stacklevel=3)

    layers = _layers(text, profiles[stage["profile_l"]], dict(k_values or {}))
    surface = levels.pop()
    _require(abs(surface - layers[0].top) < 1e-6,
             f"the ground level ({surface} m) must be equal to the top of the first layer "
             f"({layers[0].top} m)")

    def active(block, key, columns):
        table = _table(text, block, columns) if stage[key] else {}
        missing = [n for n in stage[key] if n not in table]
        if missing:
            raise ValueError(f"[{block}]: {missing} is in the stage but not in the list")
        return [table[n] for n in stage[key]]

    normal = 0.0
    for values in active("NORMAL FORCES", "Normal forces", 6):
        _require(max(values[:4]) - min(values[:4]) < 1e-6,
                 "the normal force must be constant along the pile")
        normal += values[0]

    top, sections = _sections(text)
    return LateralPileModel(
        top=top, sections=sections, layers=layers, water_level=water.pop(),
        forces=[HorizontalForce(level=v[0], force=v[1])
                for v in active("HORIZONTAL LINE LOADS", "Horizontal line loads", 4)],
        moments=[Moment(level=v[0], moment=v[1]) for v in active("MOMENTS", "Moments", 4)],
        normal_force=normal,
        rigid_supports=[RigidSupport(level=v[0], translation=v[2] == 1, rotation=v[1] == 1)
                        for v in active("RIGID SUPPORTS", "Rigid supports", 3)],
        spring_supports=[SpringSupport(level=v[0], translation=v[2], rotation=v[1])
                         for v in active("SPRING SUPPORTS", "Spring supports", 3)],
        gamma_water=_leading(_block(text, "WATER", required=True)[0], "Unit weight")[0],
    )
