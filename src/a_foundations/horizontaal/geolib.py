# SPDX-License-Identifier: AGPL-3.0-or-later
"""Adapter: reken een `DSheetPilingModel` uit d-geolib of een .shi-bestand door.

    from a_foundations.horizontaal import geolib as gh

    r = gh.calculate(model)                  # DSheetPilingModel, zelfgebouwd of ingelezen
    invoer = gh.convert(model)               # alleen omzetten naar horizontaal.PaalHorizontaalModel
    invoer = gh.read_shi("som.shi")          # rechtstreeks uit het bestand, zonder GEOLib

Een GEOLib-model wordt eerst als .shi-tekst weggeschreven en daarna gelezen. Zo werkt de
adapter voor zelfgebouwde en voor ingelezen modellen, en ziet de rekenkern precies de
(afgeronde) invoer die D-Sheet Piling zou krijgen.

Wat de rekenkern niet kent geeft UnsupportedModel; er wordt niets stil weggelaten.
"""
from __future__ import annotations

import re
import warnings
from collections.abc import Mapping
from io import BytesIO
from pathlib import Path

from ..basis import UnsupportedModel
from . import kern
from .modellen import (HorizontalForce, Layer, Moment, PaalHorizontaalModel, PileSection, Result,
                       RigidSupport, SpringSupport)

KValues = Mapping[str, "float | tuple[float, float]"]
_GEOLIB_DEFAULT_K = 5.0  # standaardwaarde van k_1_top en k_1_bottom in GEOLib


def convert(model, *, k_values: KValues | None = None) -> PaalHorizontaalModel:
    """Zet een `geolib.models.dsheetpiling.DSheetPilingModel` om.

    `k_values` geeft per grondsoort (naam) een beddingsconstante, als getal of als
    (boven, onder). Dat vervangt de waarde uit het model en is nodig bij Menard-grond.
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
    """Zet een `DSheetPilingModel` om en reken het door."""
    return kern.solve(convert(model, k_values=k_values), element_size=element_size,
                      max_layer_thickness=max_layer_thickness)


def read_shi(path: str | Path, *, k_values: KValues | None = None) -> PaalHorizontaalModel:
    """Lees een .shi-bestand rechtstreeks, zonder GEOLib."""
    return _convert(Path(path).read_text(encoding="cp1252", errors="replace"), k_values)


def _require(ok, message):
    if not ok:
        raise UnsupportedModel(message)


def _block(text, name, required=False):
    m = re.search(rf"^\[{name}\][ \t]*\n(.*?)^\[END OF {name}\]", text, re.S | re.M)
    if m is None and required:
        raise ValueError(f"blok [{name}] ontbreekt in de invoer")
    return [line.strip() for line in m.group(1).splitlines() if line.strip()] if m else []


def _groups(text, name):
    """Herhaalde blokken met een naam op de eerste regel en daarna sleutel=waarde."""
    for body in re.findall(rf"^\[{name}\][ \t]*\n(.*?)^\[END OF {name}\]", text, re.S | re.M):
        first, _, rest = body.partition("\n")
        yield first.strip(), dict(re.findall(r"^\s*(\w+)=(.*?)\s*$", rest, re.M))


def _leading(line, label):
    if label not in line:
        raise ValueError(f"onverwachte regel in de invoer: '{line}', verwacht '{label}'")
    return [float(v) for v in line.split(label)[0].split()]


def _table(text, block, columns):
    """Regels 'nr getal ... naam' -> {naam: [getallen]}."""
    out = {}
    for line in _block(text, block)[1:]:
        parts = line.split(None, columns + 1)
        if not parts[0].isdigit():
            continue  # kopregel
        name = parts[columns + 1] if len(parts) > columns + 1 else ""
        if name in out:
            raise ValueError(f"[{block}]: naam '{name}' komt vaker voor")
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
    """De (enige) bouwfase: niveaus, profiel en namen van actieve belastingen."""
    lines = _block(text, "CONSTRUCTION STAGES", required=True)
    count = int(_leading(lines[0], "Number of Construction stages")[0])
    _require(count == 1, f"een single pile-model heeft 1 bouwfase, dit model heeft er {count}")
    stage = dict(zip(("surface_l", "surface_r", "water_l", "water_r", "profile_l", "profile_r"),
                     lines[3:9]))
    _require(_leading(lines[10], "Use top displacement")[0] == 0,
             "een opgelegde verplaatsing van de paalkop wordt niet ondersteund")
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
        raise ValueError(f"paallengte {length} m past niet bij de onderkant van de laatste "
                         f"sectie ({sections[-1].bottom} m)")
    return top, sections


def _layers(text, rows, k_values):
    soils = dict(_groups(text, "SOIL"))
    unknown = set(k_values) - set(soils)
    if unknown:
        raise ValueError(f"k_values bevat onbekende grondsoorten: {sorted(unknown)}")
    layers = []
    for top, pore_top, pore_bottom, name in rows:
        if name not in soils:
            raise ValueError(f"grondsoort '{name}' ontbreekt")
        d = soils[name]
        _require(d["SoilUseBrinchHansen"] == "1",
                 f"grond '{name}' heeft handmatige Ka/K0/Kp; alleen Brinch Hansen wordt ondersteund")
        _require(float(d["SoilShellFactor"]) == 1,
                 f"grond '{name}' heeft een schelpfactor; die wordt niet ondersteund")
        if name in k_values:
            k = k_values[name]
            k_top, k_bottom = k if isinstance(k, (tuple, list)) else (k, k)
        else:
            _require(d["SoilUseMenard"] == "0",
                     f"grond '{name}' gebruikt Menard; geef k op via k_values={{'{name}': ...}}")
            k_top, k_bottom = float(d["SoilKb1"]), float(d["SoilKo1"])
            if _GEOLIB_DEFAULT_K in (k_top, k_bottom):
                warnings.warn(
                    f"grond '{name}': k = {k_top:g} (boven) / {k_bottom:g} (onder) kN/m3. 5 is de "
                    "standaardwaarde van GEOLib; is k_1_top of k_1_bottom vergeten?", stacklevel=4)
        layers.append(Layer(
            top=top, gamma_dry=float(d["SoilGamDry"]), gamma_sat=float(d["SoilGamWet"]),
            cohesion=float(d["SoilCohesion"]), phi=float(d["SoilPhi"]), k_top=float(k_top),
            k_bottom=float(k_bottom), pore_top=pore_top, pore_bottom=pore_bottom, name=name))
    return layers


def _convert(text, k_values):
    text = text.replace("\r", "")
    model = _block(text, "MODEL", required=True)
    flag = {l.split(":", 1)[1].split("=")[0].strip(): l.split(":")[0].strip() for l in model}
    _require(model[0].startswith("1"), "dit is geen single pile-model")
    _require(model[3].startswith("0"), "alleen palen belast door krachten worden ondersteund, "
                                       "geen grondverplaatsingen")
    _require(flag.get("Elastic calculation", "1") == "1",
             "een plastische paal wordt niet ondersteund")
    calculation = re.search(r"^InputCalculationType=(\d+)", text, re.M | re.I)
    _require(calculation is None or calculation[1] == "0",
             "alleen de standaardberekening wordt ondersteund, zonder partiele factoren")

    curves, profiles = _profiles(text)
    _require(curves == 1, f"het model gebruikt {curves} veertakken, alleen 1 wordt ondersteund. "
             "Let op: GEOLib kiest er standaard 3; gebruik "
             "model.set_curve_settings(CurveSettings(curve_number=1))")

    stage = _stage(text)
    surfaces, waters = _surfaces(text), _water_levels(text)
    levels = {v for side in "lr" for v in surfaces[stage[f"surface_{side}"]]}
    _require(len(levels) == 1, "het maaiveld moet horizontaal en links en rechts gelijk zijn")
    water = {waters[stage[f"water_{side}"]] for side in "lr"}
    _require(len(water) == 1, "de waterstand moet links en rechts gelijk zijn")
    _require(stage["profile_l"] == stage["profile_r"],
             "het grondprofiel moet links en rechts gelijk zijn")
    _require(not stage["Anchors"] and not stage["Struts"],
             "ankers en stempels worden niet ondersteund")
    if stage["Uniform loads"] or stage["Surcharge loads"]:
        warnings.warn("bovenbelasting telt niet mee bij een paal belast door krachten",
                      stacklevel=3)

    layers = _layers(text, profiles[stage["profile_l"]], dict(k_values or {}))
    surface = levels.pop()
    _require(abs(surface - layers[0].top) < 1e-6,
             f"het maaiveld ({surface} m) moet gelijk zijn aan de bovenkant van de eerste laag "
             f"({layers[0].top} m)")

    def active(block, key, columns):
        table = _table(text, block, columns) if stage[key] else {}
        missing = [n for n in stage[key] if n not in table]
        if missing:
            raise ValueError(f"[{block}]: {missing} staat wel in de fase maar niet in de lijst")
        return [table[n] for n in stage[key]]

    normal = 0.0
    for values in active("NORMAL FORCES", "Normal forces", 6):
        _require(max(values[:4]) - min(values[:4]) < 1e-6,
                 "de normaalkracht moet constant zijn over de paal")
        normal += values[0]

    top, sections = _sections(text)
    return PaalHorizontaalModel(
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
