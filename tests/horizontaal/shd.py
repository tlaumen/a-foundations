"""Minimale lezer van D-Sheet Piling .shd-bestanden, alleen voor de benchmarks."""
import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from a_foundations.horizontaal import PaalHorizontaalModel as Model
from hulp import (HorizontalForce, Moment, PaalHorizontaalModel, PileSection, RigidSupport, SoilLayer,
                  SpringSupport)

DATA = Path(__file__).parent / "benchmarks"


@dataclass
class Benchmark:
    model: Model
    level: np.ndarray
    moment: np.ndarray
    shear: np.ndarray
    displacement: np.ndarray   # [m]
    kp: list                   # Kp per laag
    fictive_cohesion: list
    k0: list
    pressure: np.ndarray       # verschil links/rechts van de effectieve spanning


def _section(text, name):
    m = re.search(rf"^\[{name}\]\n(.*?)^\[END OF {name}\]", text, re.S | re.M)
    return m.group(1) if m else ""


def _rows(text):
    m = re.search(r"^\[DATA\]\n(.*?)^\[END OF DATA\]", text, re.S | re.M)
    return m.group(1).strip("\n").splitlines()


def _floats(line):
    return [float(v) for v in line.split("'")[0].split()]


def read(name, k_factor=1.0):
    t = (DATA / f"{name}.shd").read_text(encoding="latin-1").replace("\r", "")
    out = _section(t, "OUTPUT DATA")
    inp = t[: t.index("[OUTPUT DATA]")]
    top = float(re.search(r"([-\d.]+) Level top", inp)[1])
    sections = [
        PileSection(float(re.search(r"ElementLevel=(.*)", b)[1]),
                    float(re.search(r"ElementEI=(.*)", b)[1]),
                    float(re.search(r"ElementWidth=(.*)", b)[1]))
        for b in re.findall(r"^\[SHEET PILING ELEMENT\]\n(.*?)^\[END", inp, re.S | re.M)]

    soils = {}
    for b in re.findall(r"^\[SOIL\]\n(.*?)^\[END OF SOIL\]", inp, re.S | re.M):
        soils[b.splitlines()[0].strip()] = dict(re.findall(r"(\w+)=(.*)", b))
    side, side2 = re.findall(r"^\[SIDE\]\n(.*?)^\[END OF SIDE\]", out, re.S | re.M)
    table = _rows(_section(side, "SOIL PROFILE FOR SINGLE PILE MODEL"))
    ks = [_floats(r) for r in _rows(_section(side, "MODULUS OF SUBGRADE REACTION"))]
    layers = []
    for row, k in zip(table, ks):
        v, soil = _floats(row), re.search(r"'(.*)'", row)[1].strip()
        layers.append(SoilLayer(v[0], v[3], v[4], float(soils[soil]["SoilCohesion"]),
                                float(soils[soil]["SoilPhi"]), k[2] * k_factor,
                                k[3] * k_factor, name=soil))

    def items(name):
        for line in _section(inp, name).splitlines():
            if re.match(r"\s*\d+(\s+-?[\d.]+){2,}", line):
                yield [float(x) for x in re.findall(r"(?<!\S)-?[\d.]+(?!\S)", line)[1:]]

    normal = [v[0] for v in items("NORMAL FORCES")]
    water = float(re.search(r"-?\d+\.\d+", _section(side, "WATER LEVEL"))[0])
    model = PaalHorizontaalModel(
        top, sections, layers, water,
        [HorizontalForce(*v[:2]) for v in items("HORIZONTAL LINE LOADS")],
        [Moment(*v[:2]) for v in items("MOMENTS")], sum(normal),
        [RigidSupport(v[0], v[2] == 1, v[1] == 1) for v in items("RIGID SUPPORTS")],
        [SpringSupport(v[0], v[2], v[1]) for v in items("SPRING SUPPORTS")],
        float(re.search(r"([\d.]+) +Unit weight of water", inp)[1]))

    mvu = np.array([_floats(r) for r in _rows(_section(out, "MOMENTS FORCES DISPLACEMENTS"))])
    level = np.array([_floats(r)[0] for r in _rows(_section(out, "POINTS ON SHEETPILE"))])
    tab = [_floats(r) for r in table]
    p = [np.array([float(r.split()[0]) for r in _rows(_section(s, "PRESSURES"))])
         for s in (side, side2)]
    return Benchmark(model, level, mvu[:, 0], mvu[:, 1], mvu[:, 2] / 1e3,
                     [v[10] for v in tab], [v[5] for v in tab], [v[9] for v in tab], p[0] - p[1])


def at_levels(result, values, bench):
    """Resultaat op de niveaus van D-Sheet, met sprongen (dubbele niveaus) behouden."""
    s, ref = -result.level, -bench.level
    out = np.empty(len(ref))
    for i, x in enumerate(ref):
        same = np.flatnonzero(np.abs(s - x) < 1e-6)
        if len(same):
            second = i > 0 and abs(ref[i - 1] - x) < 1e-6
            out[i] = values[same[-1 if second or i == 0 else 0]]
        else:
            out[i] = np.interp(x, s, values)
    return out
