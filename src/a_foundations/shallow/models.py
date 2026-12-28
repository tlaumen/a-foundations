# SPDX-License-Identifier: AGPL-3.0-or-later
"""Input and output for shallow foundations. Levels and sizes in m, forces in kN, stresses in kPa."""
from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from .. import bearing
from ..common import Model

Size = Annotated[float, Field(gt=0)]


class SoilType(Model):
    """Properties of a soil, representative values. Can be used in several layers."""
    name: str = Field(min_length=1)
    gamma_dry: float = Field(gt=0, description="Unit weight above water [kN/m3]")
    gamma_sat: float = Field(gt=0, description="Saturated unit weight [kN/m3]")
    phi: float = Field(gt=0, le=45, description="Effective angle of internal friction [degrees]")
    cohesion: float = Field(0.0, ge=0, description="Effective cohesion [kPa]")
    cu: float | None = Field(
        None, gt=0, description="Undrained shear strength [kPa]; None = non-cohesive")

    @classmethod
    def from_bearing(cls, layer: bearing.Layer, *, name: str, cohesion: float = 0.0,
                     cu: float | None = None) -> Self:
        """Soil of a layer of `bearing`, extended with the strength that is missing there."""
        return cls(name=name, gamma_dry=layer.gamma_dry, gamma_sat=layer.gamma_sat, phi=layer.phi,
                   cohesion=cohesion, cu=cu)


class Layer(Model):
    """Soil layer, from `top` to the next layer."""
    top: float = Field(description="Top [m]")
    soil: SoilType


# --------------------------------------------------------------------------- foundation
_CAST_IN_SITU = Field(False, description="Cast in situ: friction phi' below the foundation; otherwise "
                      "precast with 2/3 phi'")


class StripFooting(Model):
    """Continuous strip. Forces are per metre."""
    shape: Literal["strip"] = "strip"
    width: Size
    cast_in_situ: bool = _CAST_IN_SITU


class RectangularFooting(Model):
    shape: Literal["rectangular_footing"] = "rectangular_footing"
    width: Size
    length: Size
    cast_in_situ: bool = _CAST_IN_SITU


class CircularFooting(Model):
    shape: Literal["circular_footing"] = "circular_footing"
    diameter: Size
    cast_in_situ: bool = _CAST_IN_SITU


Foundation = Annotated[StripFooting | RectangularFooting | CircularFooting, Field(discriminator="shape")]


class Load(Model):
    """Design values at the foundation level, per load combination. The core applies no load factors.

    Index b is the direction of the width, l that of the length. H_b and M_b with the same sign
    move the resultant to the same side.
    """
    name: str
    V: float = Field(gt=0, description="Vertical, including the weight of the foundation [kN]")
    H_b: float = Field(0.0, description="Horizontal in the direction of the width [kN]")
    H_l: float = Field(0.0, description="Horizontal in the direction of the length [kN]")
    M_b: float = Field(0.0, description="Moment that gives an eccentricity in the width [kNm]")
    M_l: float = Field(0.0, description="Moment that gives an eccentricity in the length [kNm]")


class SlopeMethod(StrEnum):
    """Line that determines the design angle of a slope with a berm."""
    GROUND_LEVEL = "ground_level"            # A: ground level to toe, with overburden
    FOUNDATION_EDGE = "foundation_edge"      # B: edge at foundation level to toe, without overburden


class Slope(Model):
    """Descending slope next to the foundation, parallel to the length."""
    berm: float = Field(ge=0, description="Distance from the foundation to the crest [m]")
    length: Size = Field(description="Horizontal length of the slope [m]")
    height: Size = Field(description="From crest (ground level) to toe [m]")
    methods: list[SlopeMethod] = Field(
        [SlopeMethod.GROUND_LEVEL], min_length=1, description="With two methods the highest capacity applies")


class ShallowFoundationModel(Model):
    """A shallow foundation in layered soil, with one or more load combinations."""
    layers: list[Layer] = Field(min_length=1, description="From top to bottom; the first starts at ground level")
    water_level: float = Field(description="Highest groundwater level [m]")
    foundation_level: float = Field(description="Bottom of the foundation [m]")
    foundation: Foundation
    loads: list[Load] = Field(min_length=1)
    slope: Slope | None = None
    gap_possible: bool = Field(
        True, description="Water or air can enter between foundation and clay: undrained sliding "
                          "at most 0.4 Vd (NEN-EN 1997-1, 6.5.3 (12))")

    @model_validator(mode="after")
    def _check(self) -> Self:
        tops = [lay.top for lay in self.layers]
        if any(a <= b for a, b in zip(tops, tops[1:])):
            raise ValueError("soil layers must be ordered from top to bottom")
        soils: dict[str, SoilType] = {}
        for lay in self.layers:
            if soils.setdefault(lay.soil.name, lay.soil) != lay.soil:
                raise ValueError(f"soil type {lay.soil.name} has conflicting properties")
        if self.foundation_level > self.ground_level:
            raise ValueError("the foundation level is above ground level")
        names = [b.name for b in self.loads]
        if len(set(names)) < len(names):
            raise ValueError("every load needs a unique name")
        if isinstance(self.foundation, StripFooting) and any(b.M_l for b in self.loads):
            raise ValueError("M_l does not exist for a strip footing")
        return self

    @property
    def soil_types(self) -> list[SoilType]:
        """The soil types in use, in order of appearance."""
        return list({lay.soil.name: lay.soil for lay in self.layers}.values())

    @property
    def ground_level(self) -> float:
        return self.layers[0].top

    def calculate(self) -> list[Result]:
        """All checks, per load combination."""
        from .core import check

        return [check(self, load) for load in self.loads]


# --------------------------------------------------------------------------- result
class CheckType(StrEnum):
    BEARING_DRAINED = "bearing_drained"
    BEARING_UNDRAINED = "bearing_undrained"
    PUNCHING_DRAINED = "punching_drained"
    PUNCHING_UNDRAINED = "punching_undrained"
    SLIDING_DRAINED = "sliding_drained"
    SLIDING_UNDRAINED = "sliding_undrained"


class SlopeStatus(StrEnum):
    """How the slope affects the capacity."""
    NO_SLOPE = "no_slope"
    OUTSIDE_INFLUENCE = "outside_influence"   # berm wider than the influence width: no reduction
    GENTLE = "gentle"   # slope not steeper than phi'd/2: no reduction
    BELOW_TOE = "below_toe"   # plane at or below the toe: ground level at the toe
    REDUCTION = "reduction"
    TOO_STEEP = "too_steep"   # too steep for the formulas: result is indicative


class LayerShare(Model):
    """Part of a layer within the influence depth."""
    soil: str
    top: float
    bottom: float
    weight: float = Field(description="Share in the weighted average, 0 to 1")


Triple = tuple[float, float, float]        # terms c, q and gamma


class BearingCapacity(Model):
    """Bearing capacity at one level, with all values used.

    Strength and weight are design values unless marked `_rep` (representative).
    """
    resistance: float = Field(ge=0, description="Rv;d [kN], per metre for a strip")
    # sizes and load at this level
    B: float = Field(description="Width of the plane [m]; circular footing: equivalent square")
    L: float = Field(description="Length of the plane [m]; 1 for a strip")
    V: float = Field(description="[kN], for punching including the weight of the soil above")
    H_b: float
    H_l: float
    e_b: float = Field(description="Eccentricity in the width [m]")
    e_l: float = Field(description="Eccentricity in the length [m]")
    b_eff: float = Field(description="Smallest effective size b' [m]")
    l_eff: float = Field(description="Largest effective size l' [m]; 1 for a strip")
    # influence zone
    h_over_v: float = Field(description="H in the direction of b' divided by V, for the influence graph")
    influence_depth: float = Field(description="ze [m]")
    influence_width: float = Field(description="ae [m]")
    layers: list[LayerShare] = Field(description="Layers within ze")
    # soil
    phi_rep: float | None = Field(None, description="Weighted average [degrees]")
    phi: float | None = Field(None, description="Weighted average [degrees]")
    cohesion_rep: float | None = Field(None, description="Weighted average [kPa]")
    cohesion: float | None = Field(None, description="Weighted average [kPa]")
    gamma: float | None = Field(None, description="Weighted average effective unit weight [kN/m3]")
    cu_rep: float | None = Field(None, description="Lowest value within ze [kPa]")
    cu: float | None = Field(None, description="Lowest value within ze [kPa]")
    overburden: float = Field(description="Effective stress next to the foundation in use [kPa]")
    # factors
    bearing_factors: Triple = Field(description="Nc, Nq, Ngamma")
    shape_factors: Triple = Field(description="sc, sq, sgamma")
    inclination_factors: Triple = Field(description="ic, iq, igamma")
    slope_factors: Triple = Field(description="lambda c, q, gamma")
    slope_status: SlopeStatus
    slope_method: SlopeMethod | None = None
    slope_angle: float | None = Field(None, description="Design angle [degrees]; None = no reduction")
    slip_below_foundation: bool = Field(
        False, description="The slip surface without overburden governs, for a large eccentricity")
    stress_terms: Triple = Field(description="Contribution of c, q and gamma to sigma'max;d [kPa]")


class SlidingCapacity(Model):
    """Resistance to sliding, with all values used."""
    soil: str
    V: float = Field(description="[kN]; on a deeper layer with 0.9 times the weight of the soil")
    H_b: float
    H_l: float
    phi_rep: float | None = None
    phi: float | None = None
    delta: float | None = Field(None, description="Design value of the friction angle [degrees]")
    cu_rep: float | None = None
    cu: float | None = None
    b_eff: float
    l_eff: float
    limited: bool = Field(False, description="0.4 Vd governs")


class Check(Model):
    kind: CheckType
    level: float = Field(description="Level of the checked plane [m]")
    load: float = Field(description="Vd or Hd [kN]")
    resistance: float = Field(description="Rd [kN]")
    unity_check: float | None = Field(description="Load divided by resistance; None = no resistance")
    bearing_capacity: BearingCapacity | None = Field(None, description="Values used for bearing and punching")
    sliding_capacity: SlidingCapacity | None = Field(None, description="Values used for sliding")

    @property
    def passes(self) -> bool:
        return self.unity_check is not None and self.unity_check <= 1


class Result(Model):
    """Checks for one load combination. Settlement and squeezing are not checked."""
    load: str
    checks: list[Check]
    large_eccentricity: bool = Field(
        description="e > 1/3 of the size (circular footing: 0.6 times the radius): extra slip surface checked")
    messages: list[str] = Field(description="Remarks for the user (Dutch text)")

    @property
    def governing(self) -> Check:
        return max(self.checks, key=lambda t: float("inf") if t.unity_check is None else t.unity_check)

    @property
    def passes(self) -> bool:
        """All checks pass. Also read `messages`."""
        return all(t.passes for t in self.checks)
