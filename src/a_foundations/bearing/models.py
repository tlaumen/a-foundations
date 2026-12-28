# SPDX-License-Identifier: AGPL-3.0-or-later
"""Input and output of the bearing pile calculation as Pydantic models.

Units: levels and sizes in m (levels relative to the reference, negative downwards),
qc in MPa, stresses in kPa, forces in kN.

Rules marked [BM] are derived from the benchmarks of GEOLib, not from the text of the standard.
"""
from __future__ import annotations

import io
import math
from enum import StrEnum, auto
from pathlib import Path
from typing import Any, BinaryIO, Self

from pydantic import Field, model_validator

from ..common import Model

QB_MAX = 15.0       # MPa, upper limit of the tip stress
QCZA_LOW = 12.0     # MPa, cut-off of qc;z;a for layers thinner than 1 m
QCZA_HIGH = 15.0    # MPa, cut-off of qc;z;a if qc >= 12 over at least 1 m


# ----------------------------------------------------------------------------- choices
class Soil(StrEnum):
    GRAVEL = auto()
    SAND = auto()
    LOAM = auto()
    CLAY = auto()
    PEAT = auto()


class Install(StrEnum):
    DRIVING = auto()
    VIBRATING = auto()
    PRESSING = auto()
    JETTING = auto()


class Order(StrEnum):
    """Order of CPT, excavation and installation."""
    CPT_EXCAVATION_INSTALL = auto()
    INSTALL_CPT_EXCAVATION = auto()
    EXCAVATION_CPT_INSTALL = auto()
    EXCAVATION_INSTALL_CPT = auto()
    INSTALL_EXCAVATION_CPT = auto()
    CPT_INSTALL_EXCAVATION = auto()
    CPT_BEFORE_AND_AFTER_INSTALL = auto()


class ExcavationMethod(StrEnum):
    """How the stress relief by excavation develops over depth."""
    SAFE = auto()          # the full excavated weight is removed at every depth
    BEGEMANN = auto()      # relief spreads with depth, depending on the distance to the edge


class Shape(StrEnum):
    ROUND = auto()
    RECTANGULAR = auto()
    ROUND_ENLARGED = auto()
    RECTANGULAR_ENLARGED = auto()
    ROUND_TAPERED = auto()
    ROUND_HOLLOW_CLOSED = auto()
    ROUND_LOST_TIP = auto()
    ROUND_DRIVEN_BASE = auto()
    SECTION = auto()
    ROUND_OPEN = auto()
    H_PROFILE = auto()


class DepthRule(StrEnum):
    """How the governing depth below the tip (0.7D-4D) is chosen."""
    DFOUNDATIONS = auto()    # depth with the lowest mean of qc;I and qc;II
    TRUE_MINIMUM = auto()    # depth with the lowest qb itself (never higher)


# Characteristic adhesion [kPa] of standard slip layers; for `adhesion` of a pile [BM].
# The option "synthetic" gives no reduction in D-Foundations; None = no slip layer.
SLIP_LAYERS = {"synthetic": None, "bentonite": 20.0, "bitumen": 10.0}


# ------------------------------------------------------------------------- pile classes
class PileFactors(Model):
    """Properties of a pile class."""

    code: str = Field(description="Code in table 7.c of NEN 9997-1")
    alpha_p: float
    alpha_s: float = Field(description="In sand and gravel")
    alpha_p_2017: float
    alpha_s_2017: float
    ground_formed: bool = Field(description="Cast in situ (delta = phi, otherwise 0.75 phi)")
    vibrating: bool = Field(description="Installed with vibrations: the OCR reduction applies")


class PileClass(StrEnum):
    """Pile class, with the Dutch names of the standard. The factors are in `.factors`."""
    PREFAB_HEIPAAL = auto()
    VIBROPAAL_HEIEND_GETROKKEN = auto()
    VIBROPAAL_TRILLEND_GETROKKEN = auto()
    SCHROEFPAAL_IN_GROND_GEVORMD = auto()
    SCHROEFPAAL_PREFAB_ELEMENT_MET_GROUT = auto()
    SCHROEFPAAL_PREFAB_ELEMENT_ZONDER_GROUT = auto()
    AVEGAARPAAL = auto()
    BOORPAAL_STEUNVLOEISTOF = auto()
    BOORPAAL_BLIJVENDE_CASING = auto()
    STALEN_BUISPAAL_MET_PUNT = auto()
    OPEN_STALEN_BUISPAAL = auto()
    STALEN_PROFIEL = auto()
    HOUTEN_PAAL_RECHT = auto()
    HOUTEN_PAAL_TAPS = auto()
    ANKERPAAL_TYPE_A_NIET_AFGEPERST = auto()
    ANKERPAAL_TYPE_A_AFGEPERST = auto()
    ANKERPAAL_TYPE_B_NIET_AFGEPERST = auto()
    ANKERPAAL_TYPE_B_AFGEPERST = auto()
    ANKERPAAL_TYPE_C = auto()
    ANKERPAAL_TYPE_D = auto()
    ANKERPAAL_TYPE_E = auto()
    EIGEN_TRILLEND = auto()          # custom alphas, installed with vibrations
    EIGEN_TRILLINGSARM = auto()      # custom alphas, low-vibration installation

    @property
    def custom(self) -> bool:
        return self in (PileClass.EIGEN_TRILLEND, PileClass.EIGEN_TRILLINGSARM)

    @property
    def factors(self) -> PileFactors:
        """Factors of the standard; not available for the two custom classes."""
        if self.custom:
            raise ValueError(f"{self.name} has no factors; they are in the pile itself")
        return _FACTORS[self]


def _factors(code, *, alpha_p, alpha_s, ground_formed, vibrating, alpha_p_2017=None,
             alpha_s_2017=None) -> PileFactors:
    """Without a value for 2017 the one of 2025 applies."""
    return PileFactors(
        code=code, alpha_p=alpha_p, alpha_s=alpha_s, ground_formed=ground_formed,
        vibrating=vibrating, alpha_p_2017=alpha_p if alpha_p_2017 is None else alpha_p_2017,
        alpha_s_2017=alpha_s if alpha_s_2017 is None else alpha_s_2017)


# Alphas of 2025 and 2017 as used by D-Foundations 25.1 in the benchmarks [BM].
_FACTORS: dict[PileClass, PileFactors] = {
    PileClass.PREFAB_HEIPAAL: _factors(
        "B1", alpha_p=0.70, alpha_s=0.010, ground_formed=False, vibrating=True),
    PileClass.VIBROPAAL_HEIEND_GETROKKEN: _factors(
        "B2", alpha_p=0.70, alpha_s=0.014, ground_formed=True, vibrating=True),
    PileClass.VIBROPAAL_TRILLEND_GETROKKEN: _factors(
        "B3", alpha_p=0.70, alpha_s=0.012, ground_formed=True, vibrating=True),
    PileClass.SCHROEFPAAL_IN_GROND_GEVORMD: _factors(
        "B4", alpha_p=0.30, alpha_p_2017=0.63, alpha_s=0.009, ground_formed=True,
        vibrating=False),
    PileClass.SCHROEFPAAL_PREFAB_ELEMENT_MET_GROUT: _factors(
        "B4", alpha_p=0.30, alpha_p_2017=0.63, alpha_s=0.009, ground_formed=True,
        vibrating=False),
    PileClass.SCHROEFPAAL_PREFAB_ELEMENT_ZONDER_GROUT: _factors(
        "S5", alpha_p=0.30, alpha_p_2017=0.56, alpha_s=0.006, ground_formed=False,
        vibrating=False),
    PileClass.AVEGAARPAAL: _factors(
        "B7", alpha_p=0.30, alpha_p_2017=0.56, alpha_s=0.006, ground_formed=True,
        vibrating=False),
    PileClass.BOORPAAL_STEUNVLOEISTOF: _factors(
        "B8", alpha_p=0.35, alpha_s=0.006, ground_formed=True, vibrating=False),
    PileClass.BOORPAAL_BLIJVENDE_CASING: _factors(
        "S7", alpha_p=0.30, alpha_p_2017=0.35, alpha_s=0.005, ground_formed=True,
        vibrating=False),
    PileClass.STALEN_BUISPAAL_MET_PUNT: _factors(
        "S1", alpha_p=0.70, alpha_s=0.008, alpha_s_2017=0.010, ground_formed=False,
        vibrating=True),
    PileClass.OPEN_STALEN_BUISPAAL: _factors(
        "S3", alpha_p=0.70, alpha_s=0.006, ground_formed=False, vibrating=True),
    PileClass.STALEN_PROFIEL: _factors(
        "S2", alpha_p=0.70, alpha_s=0.006, ground_formed=False, vibrating=True),
    PileClass.HOUTEN_PAAL_RECHT: _factors(
        "H1", alpha_p=0.70, alpha_s=0.010, ground_formed=False, vibrating=True),
    PileClass.HOUTEN_PAAL_TAPS: _factors(
        "H2", alpha_p=0.70, alpha_s=0.012, ground_formed=False, vibrating=True),
    PileClass.ANKERPAAL_TYPE_A_NIET_AFGEPERST: _factors(
        "MA1", alpha_p=0.30, alpha_p_2017=0.35, alpha_s=0.008, ground_formed=True,
        vibrating=False),
    PileClass.ANKERPAAL_TYPE_A_AFGEPERST: _factors(
        "MA2", alpha_p=0.30, alpha_p_2017=0.35, alpha_s=0.011, ground_formed=True,
        vibrating=False),
    PileClass.ANKERPAAL_TYPE_B_NIET_AFGEPERST: _factors(
        "MB1", alpha_p=0.30, alpha_p_2017=0.35, alpha_s=0.008, ground_formed=True,
        vibrating=False),
    PileClass.ANKERPAAL_TYPE_B_AFGEPERST: _factors(
        "MB2", alpha_p=0.30, alpha_p_2017=0.35, alpha_s=0.011, ground_formed=True,
        vibrating=False),
    PileClass.ANKERPAAL_TYPE_C: _factors(
        "MC", alpha_p=0.30, alpha_p_2017=0.35, alpha_s=0.008, ground_formed=True,
        vibrating=False),
    PileClass.ANKERPAAL_TYPE_D: _factors(
        "MD", alpha_p=0.30, alpha_p_2017=0.35, alpha_s=0.008, ground_formed=True,
        vibrating=False),
    PileClass.ANKERPAAL_TYPE_E: _factors(
        "ME", alpha_p=0.30, alpha_p_2017=0.35, alpha_s=0.010, alpha_s_2017=0.006,
        ground_formed=True, vibrating=True),
}


# --------------------------------------------------------------------------- CPT
def _check_measurements(z: list[float], qc: list[float], rf: list[float | None] | None) -> None:
    if len(z) != len(qc):
        raise ValueError(f"z and qc must have equal lengths ({len(z)} and {len(qc)})")
    if any(b >= a for a, b in zip(z, z[1:])):
        raise ValueError("the levels z must strictly decrease from top to bottom")
    if rf is not None and len(rf) != len(z):
        raise ValueError(f"z and rf must have equal lengths ({len(z)} and {len(rf)})")
    if min(qc) < 0:
        raise ValueError("qc must not be negative")


class Cpt(Model):
    """CPT: only the measurements, without soil layers."""
    name: str
    ground_level: float = Field(description="Ground level [m relative to the reference, usually NAP]")
    z: list[float] = Field(min_length=2, description="Levels of the measurements, decreasing [m]")
    qc: list[float] = Field(min_length=2, description="Cone resistance per level [MPa]")
    rf: list[float | None] | None = Field(
        None, description="Friction ratio per level [%]; only for figures")
    groundwater_level: float | None = Field(
        None, description="Groundwater level from the file, relative to the reference [m]. Check "
                          "it: GEF files often state 0 below ground level when it is missing")

    @model_validator(mode="after")
    def _check(self) -> Self:
        _check_measurements(self.z, self.qc, self.rf)
        return self

    @classmethod
    def from_file(cls, file: str | Path | bytes | BinaryIO, *, name: str | None = None,
                  index: int = 0) -> Self:
        """Read a CPT from a GEF or BRO-XML file, with pygef.

        file    path, contents as bytes, or an open binary file (such as an upload)
        name    name; defaults to the BRO ID or the CPT number in the file
        index   which CPT, if an XML file contains more than one

        Rows without a value and rows that are not deeper than the previous one are dropped;
        negative cone resistances become 0.
        """
        import pygef

        stem = None
        if isinstance(file, (str, Path)):
            path = Path(file)
            stem = path.stem
            file = path.read_bytes()
        elif not isinstance(file, (bytes, bytearray)):
            file = file.read()
        try:
            data = pygef.read_cpt(io.BytesIO(file), index=index)
        except Exception as error:
            raise ValueError(f"not a readable GEF or BRO-XML CPT: {error}") from error

        ground = data.delivered_vertical_position_offset
        if ground is None:
            raise ValueError("the file contains no ground level")
        missing = {"depthOffset", "coneResistance"} - set(data.data.columns)
        if missing:
            raise ValueError(f"the file lacks the column {', '.join(sorted(missing))}")
        friction = next((c for c in ("frictionRatio", "frictionRatioComputed")
                         if c in data.data.columns), None)
        columns = ["depthOffset", "coneResistance"] + ([friction] if friction else [])
        z, qc, rf = [], [], []
        for level, q, *ratio in data.data.select(columns).iter_rows():
            if level is None or q is None or not (math.isfinite(level) and math.isfinite(q)):
                continue
            level = round(level, 4)
            if not z or level < z[-1]:
                z.append(level)
                qc.append(max(0.0, q))
                value = ratio[0] if ratio else None
                rf.append(value if value is not None and math.isfinite(value) and value >= 0
                          else None)
        if len(z) < 2:
            raise ValueError("the file contains too few usable measurements")
        water = data.groundwater_level
        return cls(name=name or data.bro_id or data.alias or stem or "CPT",
                   ground_level=ground, z=z, qc=qc, rf=rf if friction else None,
                   groundwater_level=None if water is None else round(ground - water, 4))


class Layer(Model):
    """Soil layer; continues to the top of the next one."""
    top: float = Field(description="Top [m]")
    soil: Soil
    gamma_dry: float = Field(gt=0, description="Unit weight above the groundwater level [kN/m3]")
    gamma_sat: float = Field(gt=0, description="Saturated unit weight [kN/m3]")
    phi: float = Field(ge=0, lt=90, description="Characteristic angle of internal friction [deg]")
    d50: float = Field(0.2, ge=0, description="Median grain size [mm]")
    qc_reduction: float = Field(0.0, ge=0, le=100, description="Manual reduction of qc [%]")


class Profile(Model):
    """CPT with soil layers and skin friction zones."""
    name: str
    z: list[float] = Field(min_length=2, description="Levels of the measurements, decreasing [m]")
    qc: list[float] = Field(min_length=2, description="Cone resistance per level [MPa]")
    layers: list[Layer] = Field(min_length=1, description="From top to bottom")
    phreatic: float = Field(description="Groundwater level [m]")
    top_positive: float = Field(description="Top of the zone with positive skin friction [m]")
    bottom_negative: float = Field(description="Bottom of the zone with negative skin friction [m]")
    ocr: float = Field(1.0, gt=0, description="Overconsolidation ratio of the bearing layer")
    order: Order = Order.CPT_EXCAVATION_INSTALL
    excavation_level: float | None = Field(None, description="Excavation level [m]")
    excavation_reduction: bool = Field(
        True, description="False: give the qc reduction yourself in the layers")
    excavation_method: ExcavationMethod = ExcavationMethod.SAFE
    edge_distance: float | None = Field(
        None, ge=0, description="Distance from pile to edge of excavation [m], for Begemann")
    far_edge_distance: float | None = Field(
        None, ge=0, description="Distance from pile to opposite edge [m], for Begemann")
    rf: list[float | None] | None = Field(
        None, description="Friction ratio per level [%]; only for figures")

    @model_validator(mode="after")
    def _check(self) -> Self:
        _check_measurements(self.z, self.qc, self.rf)
        if any(b.top >= a.top for a, b in zip(self.layers, self.layers[1:])):
            raise ValueError("the layers must be ordered from top to bottom")
        if self.excavation_method is ExcavationMethod.BEGEMANN and self.edge_distance is None:
            raise ValueError("the Begemann method requires edge_distance")
        return self

    @classmethod
    def from_cpt(cls, cpt: Cpt, *, layers: list[Layer], phreatic: float, top_positive: float,
                 bottom_negative: float, **options: Any) -> Self:
        """Add soil layers and skin friction zones to a CPT.

        The first layer must start at ground level. `options` are the other fields of Profile.
        """
        if layers and abs(layers[0].top - cpt.ground_level) > 0.1:
            raise ValueError(f"{cpt.name}: the first layer starts at {layers[0].top} m, but the "
                             f"ground level is {cpt.ground_level} m; give levels, not depths")
        return cls(name=cpt.name, z=cpt.z, qc=cpt.qc, rf=cpt.rf, layers=layers, phreatic=phreatic,
                   top_positive=top_positive, bottom_negative=bottom_negative, **options)

    @property
    def surface(self) -> float:
        """Ground level after excavation."""
        g = self.layers[0].top
        return g if self.excavation_level is None else min(g, self.excavation_level)

    def layer_at(self, z: float) -> Layer:
        """Layer at level z."""
        found = self.layers[0]
        for lay in self.layers:
            if lay.top >= z - 1e-9:
                found = lay
        return found


# -------------------------------------------------------------------------------- pile
_ROUND = (Shape.ROUND, Shape.ROUND_ENLARGED, Shape.ROUND_TAPERED, Shape.ROUND_HOLLOW_CLOSED,
          Shape.ROUND_LOST_TIP, Shape.ROUND_DRIVEN_BASE, Shape.ROUND_OPEN)

# sizes required per shape
_DIMENSIONS = {
    Shape.ROUND: ("d",),
    Shape.RECTANGULAR: ("a", "b"),
    Shape.ROUND_ENLARGED: ("d", "shaft_d", "base_height"),
    Shape.RECTANGULAR_ENLARGED: ("a", "b", "shaft_a", "shaft_b", "base_height"),
    Shape.ROUND_TAPERED: ("d",),
    Shape.ROUND_HOLLOW_CLOSED: ("d",),
    Shape.ROUND_LOST_TIP: ("d", "shaft_d"),
    Shape.ROUND_DRIVEN_BASE: ("d", "shaft_d", "base_height"),
    Shape.SECTION: ("a", "b"),
    Shape.ROUND_OPEN: ("d", "d_inner"),
    Shape.H_PROFILE: ("a", "b", "web", "flange"),
}


def _equivalent_diameter(a: float, b: float) -> float:
    """1.13 a sqrt(b/a), with b <= 1.5 a."""
    a, b = sorted((a, b))
    return 1.13 * a * math.sqrt(min(b / a, 1.5))


# Paalvoetvormfactor, figure 7.i. Rough shape read from the similar figure of NEN 6743 and then
# calibrated on results of D-Foundations and on values from foundation design reports [BM].
# (D_eq/d_eq)^2 -> beta at base height 0
_BETA_NO_HEIGHT = ((1.0, 1.0), (1.0627, 0.92), (1.0934, 0.90), (1.1255, 0.885), (1.454, 0.82),
                   (1.636, 0.77), (2.147, 0.60))
# (D_eq/d_eq)^2 -> H/D_eq where beta is 0.9
_HEIGHT_FOR_09 = ((1.0934, 0.0), (1.17, 0.36), (1.25, 0.59), (1.31, 0.72), (1.5, 0.94),
                  (1.71, 1.10), (2.0, 1.297), (2.5, 1.44), (3.0, 1.48))


def _interpolate(table: tuple[tuple[float, float], ...], x: float) -> float:
    """Linear; outside the table the outer value applies."""
    if x <= table[0][0]:
        return table[0][1]
    for (x1, y1), (x2, y2) in zip(table, table[1:]):
        if x <= x2:
            return y1 + (y2 - y1) * (x - x1) / (x2 - x1)
    return table[-1][1]


def base_shape_factor(area_ratio: float, height_ratio: float = 0.0) -> float:
    """Paalvoetvormfactor beta according to figure 7.i of NEN 9997-1, by interpolation.

    area_ratio    (D_eq / d_eq)^2: tip relative to shaft
    height_ratio  H / D_eq: height of the wide part relative to the tip
    """
    if area_ratio <= 1.0 + 1e-9 or height_ratio >= 2.0:
        return 1.0
    base = _interpolate(_BETA_NO_HEIGHT, area_ratio)
    if base > 0.9:
        return base + (1.0 - base) * height_ratio / 2.0
    limit = _interpolate(_HEIGHT_FOR_09, area_ratio)
    if height_ratio < limit:
        return base + (0.9 - base) * height_ratio / limit
    return 0.9 + 0.1 * (height_ratio - limit) / (2.0 - limit)


class GenericPile(Model):
    """Generic pile used by the core; the pile types in `piles` translate to this.

    The sizes needed depend on the shape.
    """
    name: str
    pile_class: PileClass
    shape: Shape
    d: float = Field(0.0, ge=0, description="Tip diameter of a round pile [m]")
    shaft_d: float = Field(0.0, ge=0, description="Shaft diameter [m]")
    a: float = Field(0.0, ge=0, description="Width of the tip [m]")
    b: float = Field(0.0, ge=0, description="Length of the tip [m]")
    shaft_a: float = Field(0.0, ge=0, description="Width of the shaft [m]")
    shaft_b: float = Field(0.0, ge=0, description="Length of the shaft [m]")
    base_height: float = Field(0.0, ge=0, description="Height of an enlarged base [m]")
    taper: float = Field(0.0, ge=0, description="Increase of the radius per m [m/m]")
    d_inner: float = Field(0.0, ge=0, description="Inner diameter of a tube [m]")
    web: float = Field(0.0, ge=0, description="Web thickness of an H-section [m]")
    flange: float = Field(0.0, ge=0, description="Flange thickness of an H-section [m]")
    install: Install | None = Field(
        None, description="None = no grain size reduction for driving or vibrating [BM]")
    adhesion: float | None = Field(
        None, ge=0, description="Adhesion of a slip layer, limits the negative skin friction [kPa]")
    beta: float | None = Field(None, gt=0, description="Paalvoetvormfactor; None = automatic")
    s: float | None = Field(None, gt=0, description="Shape factor of the tip; None = automatic")
    alpha_p: float | None = Field(None, ge=0, description="Custom pile class factor for the tip")
    alpha_s: float | None = Field(None, ge=0, description="Custom shaft factor, sand and gravel")
    alpha_s_clay: float | None = Field(
        None, ge=0, description="Custom shaft factor, loam, clay and peat")
    ground_formed: bool | None = Field(
        None, description="Cast in situ; None = according to the pile class")
    use_pre_2025: bool = Field(False, description="Use the pile class factors of 2017")
    qc3_reduction: float | None = Field(
        None, ge=0, le=100, description="Manual reduction of qc;III [%]")

    @model_validator(mode="after")
    def _check(self) -> Self:
        missing = [n for n in _DIMENSIONS[self.shape] if getattr(self, n) <= 0]
        if self.pile_class.custom:
            missing += [n for n in ("alpha_p", "alpha_s", "ground_formed")
                        if getattr(self, n) is None]
        if missing:
            raise ValueError(f"{self.name}: {', '.join(missing)} missing")
        if self.d_inner and self.d_inner >= self.d:
            raise ValueError(f"{self.name}: d_inner must be less than d")
        return self

    # ---- geometry
    @property
    def round(self) -> bool:
        return self.shape in _ROUND

    @property
    def tip_area(self) -> float:
        if self.shape is Shape.H_PROFILE:   # only the steel area
            return 2 * self.b * self.flange + (self.a - 2 * self.flange) * self.web
        if self.round:
            return math.pi / 4 * self.d ** 2
        return self.a * self.b

    @property
    def d_eq(self) -> float:
        """Equivalent tip diameter (7.6.2.3): 1.13 a sqrt(b/a), with b <= 1.5 a."""
        if self.round:
            return self.d
        return _equivalent_diameter(self.a, self.b)

    @property
    def annulus_area(self) -> float:
        return math.pi / 4 * (self.d ** 2 - self.d_inner ** 2)

    def shaft_perimeter(self, height_above_tip: float) -> float:
        """Perimeter at the given height above the tip."""
        h, s = height_above_tip, self.shape
        in_base = h < self.base_height
        if s is Shape.ROUND_TAPERED:
            return math.pi * (self.d + 2 * self.taper * h)
        if self.round:
            d = self.d if (in_base or not self.shaft_d) else self.shaft_d
            return math.pi * d
        if s is Shape.H_PROFILE:
            return 4 * self.b + 2 * self.a - 2 * self.web
        if s is Shape.RECTANGULAR_ENLARGED and not in_base:
            return 2 * (self.shaft_a + self.shaft_b)
        return 2 * (self.a + self.b)

    def tip_shape_factor(self) -> float:
        """Factor s for a rectangular tip; D-Foundations uses phi = 40 degrees [BM]."""
        if self.s is not None:
            return self.s
        if self.round:
            return 1.0
        a, b = sorted((self.a, self.b))
        sin = math.sin(math.radians(40.0))
        return (1 + a / b * sin) / (1 + sin)

    def tip_beta(self) -> float:
        """Paalvoetvormfactor: the given value, otherwise according to figure 7.i."""
        if self.beta is not None:
            return self.beta
        if self.round:
            shaft = self.shaft_d or self.d
        elif self.shape is Shape.RECTANGULAR_ENLARGED:
            shaft = _equivalent_diameter(self.shaft_a, self.shaft_b)
        else:
            return 1.0
        return base_shape_factor((self.d_eq / shaft) ** 2, self.base_height / self.d_eq)

    # ---- pile class factors
    @property
    def alpha_tip(self) -> float:
        if self.alpha_p is not None:
            return self.alpha_p
        f = self.pile_class.factors
        return f.alpha_p_2017 if self.use_pre_2025 else f.alpha_p

    @property
    def alpha_shaft(self) -> float:
        if self.alpha_s is not None:
            return self.alpha_s
        f = self.pile_class.factors
        return f.alpha_s_2017 if self.use_pre_2025 else f.alpha_s

    @property
    def is_ground_formed(self) -> bool:
        if self.ground_formed is not None:
            return self.ground_formed
        return self.pile_class.factors.ground_formed

    @property
    def vibrating(self) -> bool:
        if self.install in (Install.PRESSING, Install.JETTING):
            return False
        if self.pile_class.custom:
            return self.pile_class is PileClass.EIGEN_TRILLEND
        return self.pile_class.factors.vibrating


# --------------------------------------------------------------------- options and result
class Options(Model):
    """Factors, surcharge and calculation choices."""
    gamma_b: float = Field(1.2, gt=0)
    gamma_s: float = Field(1.2, gt=0)
    # no lower limit: D-Foundations also accepts a negative value (bm1-15a) [BM]
    gamma_fnk: float | None = Field(
        None, description="None = 1.0 for a single pile, 1.2 if the group effect governs")
    group_area: float | None = Field(
        None, gt=0, description="Tributary area per pile [m2]; None = single pile")
    xi: float | None = Field(
        None, gt=0, description="None = xi3 from the table, based on the number of CPTs")
    rigid: bool = Field(False, description="Rigid structure: xi divided by 1.1")
    surcharge: float = Field(0.0, ge=0, description="Permanent surcharge [kPa]")
    qb_max: float = Field(QB_MAX, gt=0, description="Upper limit of the tip stress [MPa]")
    qcza_low: float = Field(QCZA_LOW, gt=0, description="Lower cut-off of qc;z;a [MPa]")
    qcza_high: float = Field(QCZA_HIGH, gt=0, description="Upper cut-off of qc;z;a [MPa]")
    depth_rule: DepthRule = DepthRule.DFOUNDATIONS

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.qcza_low > self.qcza_high:
            raise ValueError("qcza_low must not exceed qcza_high")
        return self


class TipResult(Model):
    """Tip resistance according to Koppejan."""
    qb: float = Field(description="Maximum tip stress [MPa]")
    qc1: float = Field(description="qc;I;gem [MPa]")
    qc2: float = Field(description="qc;II;gem [MPa]")
    qc3: float = Field(description="qc;III;gem [MPa]")
    depth: float = Field(description="Governing depth below the tip, in D_eq")
    beta: float = Field(description="Paalvoetvormfactor in use")


class Result(Model):
    """Capacity of a pile at one tip level, for one CPT. Forces in kN."""
    cpt: str
    pile: str
    level: float = Field(description="Pile tip level [m]")
    rb_cal_max: float = Field(description="Calculated tip resistance")
    rs_cal_max: float = Field(description="Calculated shaft resistance")
    rc_cal_max: float = Field(description="Sum of tip and shaft resistance")
    rc_d: float = Field(description="Design value of the capacity")
    fnk_k: float = Field(description="Negative skin friction, characteristic")
    fnk_d: float = Field(description="Negative skin friction, design value")
    rc_net_d: float = Field(description="Rc;d minus Fnk;d")
    tip: TipResult
