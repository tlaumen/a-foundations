"""Minimale lezer van D-Foundations .fod-bestanden met Shallow Foundations, alleen voor de benchmarks."""
import re
from dataclasses import dataclass
from math import cos, radians, sin
from pathlib import Path

from a_foundations import shallow

DATA = Path(__file__).parent / "benchmarks"


@dataclass
class Som:
    naam: str
    model: shallow.ShallowFoundationModel       # belastingen "ugt" en "gunstig" (0,9 V, laagste van UGT en BGT)
    gamma_cu: float
    uit: dict[str, float]


def _sec(text, name):
    m = re.search(rf"^\[{re.escape(name)}\]\s*?\n(.*?)^\[END OF {re.escape(name)}", text, re.S | re.M)
    return m[1] if m else ""


def _values(text, label):
    return [float(x) for x in re.findall(r"([-\d.]+) : " + label, text)]


def lees(naam: str) -> list[Som]:
    text = (DATA / f"{naam}.fod").read_text("latin-1")
    soils = []
    for s in re.findall(r"\[SOIL\]\n(.*?)\[END OF SOIL", _sec(text, "SOIL COLLECTION"), re.S):
        soils.append(dict(x.split("=", 1) for x in s.split("\n")[1:] if "=" in x))
    profiles = []
    for b in re.split(r"(?=^[^\n]*\n\s*\d+ : Matching CPT)", _sec(text, "PROFILES"), flags=re.M)[1:]:
        layers = [shallow.Layer(
            top=float(z), soil=shallow.SoilType(
                name=f"grond {i}", gamma_dry=float((s := soils[int(i)])["SoilGamDry"]),
                gamma_sat=float(s["SoilGamWet"]), phi=float(s["SoilPhi"]), cohesion=float(s["SoilCohesion"]),
                cu=float(s["SoilCu"]) if float(s["SoilCu"]) > 0.01 else None))
            for i, z in re.findall(r"(\d+) : Material.*?\n\s*([-\d.]+) : Top level", b)]
        profiles.append(dict(layers=layers, water_level=_values(b, "Phreatic")[0],
                             foundation_level=_values(b, "Placement")[0]))
    types = []
    for kind, shape, sizes in re.findall(
            r"\d : Foundation type = (.*?)\n\s*(\d) : Shape = .*?\n((?:\s*[\d.]+ : (?:Width|Length|Diameter)[^\n]*\n)+)",
            _sec(text, "TYPES - SHALLOW FOUNDATIONS")):
        size = [float(x) for x in re.findall(r"([\d.]+) :", sizes)]
        types.append((shallow.CircularFooting, shallow.RectangularFooting, shallow.StripFooting)[int(shape)](
            **dict(zip(("diameter",) if shape == "0" else ("width", "length"), size)), cast_in_situ=kind.strip() != "Prefab"))
    t = _sec(text, "LOADS")
    angle = _values(t, "Angle")
    arm, H, V = (_values(t, x) for x in ("Initial eccentricity to", "Design load parallel", "Design load perp"))
    assert not any(_values(t, "Initial eccentricity along"))
    loads = []
    for i, a in enumerate(map(radians, angle)):
        def load(name, v, k):
            return shallow.Load(name=name, V=v, H_b=H[k] * sin(a), H_l=H[k] * cos(a),
                                M_b=H[k] * sin(a) * arm[k], M_l=H[k] * cos(a) * arm[k])
        low = min((2 * i, 2 * i + 1), key=lambda k: V[k])
        loads.append([load("ugt", V[2 * i], 2 * i), load("gunstig", 0.9 * V[low], 2 * i)])
    t = _sec(text, "SLOPES")
    slopes = [shallow.Slope(berm=b, length=l, height=h) for b, l, h in
              zip(*(_values(t, x) for x in ("Berm width", "Slope length", "Slope height")))]
    rows = re.search(r"\[DATA\]\n(.*?)\[END OF DATA", _sec(text, "POSITIONS - SHALLOW FOUNDATIONS"), re.S)[1]
    results = [{k: float(v) for v, k in re.findall(r"([-\d.]+) = (\w+)", e)}
               for e in re.findall(r"\[ELEMENT\]\n(.*?)\[END OF ELEMENT", text, re.S)]
    out = []
    for row, result in zip(rows.strip().split("\n"), results, strict=True):
        nr, *_, kind, load, profile, slope = row.split("'")[0].split()
        f = types[int(kind)]
        combos = loads[int(load)]
        if isinstance(f, shallow.StripFooting):
            combos = [c.replace(M_l=0) for c in combos]
        out.append(Som(f"{naam}#{nr}", shallow.ShallowFoundationModel(
            **profiles[int(profile)], foundation=f, loads=combos,
            slope=slopes[int(slope)] if int(slope) >= 0 else None,
            gap_possible=False),         # D-Foundations kent de 0,4-regel niet
            1.35 if "Is gamma;fundr overruled = TRUE" in text else 1.4, result))
    return out


ALLES = [som for p in sorted(DATA.glob("*.fod")) for som in lees(p.stem)]
