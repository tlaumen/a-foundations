# SPDX-License-Identifier: AGPL-3.0-or-later
"""Input and output of the laterally loaded pile as Pydantic models.

Units: m, kN, kNm, kPa, kN/m3, degrees. Levels are negative downwards. Horizontal forces and
displacements are positive to the right. A positive moment rotates the pile such that du/ds
(s = distance from the pile head, downwards) increases. The same signs as D-Sheet Piling.
"""
from __future__ import annotations

import csv
import logging
from collections.abc import Sequence
from math import atan, ceil, degrees, radians, tan
from pathlib import Path
from typing import Any, Self

from pydantic import Field, model_validator

from .. import bearing
from ..common import Model
from .materials import BendingAxis, Material, derive

logger = logging.getLogger("a_foundations.lateral")


# -------------------------------------------------------------------------------- pile
class PileSection(Model):
    """Part of the pile with a constant stiffness."""
    bottom: float = Field(description="Bottom of the section [m]")
    EI: float = Field(gt=0, description="Bending stiffness of the pile [kNm2]")
    width: float = Field(gt=0, description="Width or diameter on which the soil acts [m]")
    max_moment: float | None = Field(None, gt=0, description="Allowable moment [kNm]")
    pile: bearing.Pile | None = Field(None, description="Pile of `bearing` from which this is derived")
    notes: list[str] = Field(default=[], description="How EI, width and moment were determined (Dutch text)")

    @classmethod
    def from_bearing(cls, pile: bearing.Pile, *, bottom: float, material: Material | None = None,
                     diagonal: bool = False, bending_axis: BendingAxis | str | None = None,
                     max_moment: float | None = None) -> Self:
        """Derive EI and width from a pile of `bearing`.

        material      Concrete, Steel or Timber
        diagonal      square pile loaded along its diagonal
        bending_axis  strong or weak, required for a StalenProfiel
        max_moment    allowable moment [kNm]; overrides the calculated value for steel

        How the values were determined is stated in `notes` and logged as INFO.
        """
        result = derive(pile, material, diagonal, None if bending_axis is None else BendingAxis(bending_axis))
        notes = [n for n in result.notes
                 if max_moment is None or not n.startswith("toelaatbaar moment")]
        for note in notes:
            logger.info("%s: %s", pile.name, note)
        return cls(bottom=bottom, EI=result.EI, width=result.width, pile=pile, notes=notes,
                   max_moment=result.max_moment if max_moment is None else max_moment)

    def to_bearing(self) -> bearing.Pile:
        """The pile of `bearing` from which this section is derived."""
        if self.pile is None:
            raise ValueError("this section was entered by hand; EI and width do not define a "
                             "pile type")
        return self.pile

    def replace(self, **changes: Any) -> Self:
        """Validated copy; a changed EI, width or moment is added to `notes`."""
        changed = [n for n in ("EI", "width", "max_moment")
                   if n in changes and changes[n] != getattr(self, n)]
        if changed and self.notes and "notes" not in changes:
            changes["notes"] = [*self.notes, "handmatig gewijzigd: "
                                + ", ".join(f"{n} = {changes[n]}" for n in changed)]
        return super().replace(**changes)


# ------------------------------------------------------------------------------- soil
class Layer(Model):
    """Soil layer; continues to the top of the next one, the lowest to the pile tip.

    `phi` and `cohesion` are characteristic; the core uses `phi_d` and `cohesion_d`.
    """
    top: float = Field(description="Top [m]; the first layer defines the ground level")
    gamma_dry: float = Field(ge=0, description="Unit weight above the groundwater level [kN/m3]")
    gamma_sat: float = Field(ge=0, description="Saturated unit weight [kN/m3]")
    cohesion: float = Field(ge=0, description="Characteristic cohesion [kPa]")
    phi: float = Field(ge=0, le=50, description="Characteristic angle of internal friction [deg]")
    k_top: float = Field(ge=0, description="Modulus of subgrade reaction at the top of the layer [kN/m3]")
    k_bottom: float | None = Field(None, ge=0, description="The same at the bottom; None = equal to k_top")
    gamma_phi: float = Field(1.0, gt=0, description="Partial factor on tan(phi)")
    gamma_c: float = Field(1.0, gt=0, description="Partial factor on the cohesion")
    pore_top: float = Field(0.0, description="Additional pore pressure at the top of the layer [kPa]")
    pore_bottom: float = Field(0.0, description="The same at the bottom")
    name: str = ""

    @property
    def phi_d(self) -> float:
        """Design value of phi [deg]."""
        if self.gamma_phi == 1.0:
            return self.phi
        return degrees(atan(tan(radians(self.phi)) / self.gamma_phi))

    @property
    def cohesion_d(self) -> float:
        """Design value of the cohesion [kPa]."""
        return self.cohesion / self.gamma_c

    @classmethod
    def from_bearing(cls, layer: bearing.Layer, *, cohesion: float, k_top: float, gamma_phi: float,
                     gamma_c: float, k_bottom: float | None = None, name: str = "") -> Self:
        """Extend a soil layer of `bearing`. Partial factors are required; 1.0 = none."""
        return cls(top=layer.top, gamma_dry=layer.gamma_dry, gamma_sat=layer.gamma_sat,
                   phi=layer.phi, cohesion=cohesion, k_top=k_top, k_bottom=k_bottom,
                   gamma_phi=gamma_phi, gamma_c=gamma_c, name=name or str(layer.soil))

    def to_bearing(self, soil: bearing.Soil | str, **options: Any) -> bearing.Layer:
        """Soil layer for `bearing`, with the characteristic phi.

        soil     the soil type, which this layer does not know
        options  other fields of bearing.Layer: d50, qc_reduction
        """
        return bearing.Layer(top=self.top, soil=soil, gamma_dry=self.gamma_dry,
                             gamma_sat=self.gamma_sat, phi=self.phi, **options)


def layers_from_bearing(profile: bearing.Profile, *, cohesion: Sequence[float], k_top: Sequence[float],
                        gamma_phi: float, gamma_c: float,
                        k_bottom: Sequence[float | None] | None = None) -> list[Layer]:
    """All layers of a profile of `bearing`, from the ground level after excavation.

    `cohesion`, `k_top` and `k_bottom` have one value per layer of the profile, from top to
    bottom. For a truncated layer `k_top` applies at the excavation level.
    """
    n = len(profile.layers)
    k_bottom = [None] * n if k_bottom is None else k_bottom
    if not len(cohesion) == len(k_top) == len(k_bottom) == n:
        raise ValueError(f"provide cohesion and k per layer; the profile has {n} layers")
    tops = [lay.top for lay in profile.layers]
    out = []
    for i, lay in enumerate(profile.layers):
        if i + 1 < n and tops[i + 1] >= profile.surface:
            continue                                    # fully excavated
        out.append(Layer.from_bearing(
            lay.replace(top=min(lay.top, profile.surface)), cohesion=cohesion[i], k_top=k_top[i],
            k_bottom=k_bottom[i], gamma_phi=gamma_phi, gamma_c=gamma_c))
    return out


def layers_to_bearing(layers: Sequence[Layer], soils: Sequence[bearing.Soil | str]) -> list[bearing.Layer]:
    """Layers for a profile of `bearing`; `soils` gives the soil type per layer."""
    if len(layers) != len(soils):
        raise ValueError(f"provide one soil type per layer ({len(layers)} layers, {len(soils)} "
                         "grondsoorten)")
    return [lay.to_bearing(soil) for lay, soil in zip(layers, soils)]


# ------------------------------------------------------------- loads and supports
class HorizontalForce(Model):
    level: float = Field(description="[m]")
    force: float = Field(description="Positive to the right [kN]")


class Moment(Model):
    level: float = Field(description="[m]")
    moment: float = Field(description="[kNm]")


class RigidSupport(Model):
    """Rigid support, for example a pile head that cannot rotate."""
    level: float = Field(description="[m]")
    translation: bool = Field(True, description="True = displacement prevented")
    rotation: bool = Field(False, description="True = rotation prevented")


class SpringSupport(Model):
    level: float = Field(description="[m]")
    translation: float = Field(0.0, ge=0, description="[kN/m]")
    rotation: float = Field(0.0, ge=0, description="[kNm/rad]")


class LateralPileModel(Model):
    """A laterally loaded pile in layered soil."""
    top: float = Field(description="Level of the pile head [m]")
    sections: list[PileSection] = Field(min_length=1, description="From top to bottom")
    layers: list[Layer] = Field(min_length=1, description="From top to bottom")
    water_level: float = Field(description="Groundwater level [m]")
    forces: list[HorizontalForce] = []
    moments: list[Moment] = []
    normal_force: float = Field(0.0, description="Constant along the pile, compression positive [kN]")
    rigid_supports: list[RigidSupport] = []
    spring_supports: list[SpringSupport] = []
    gamma_water: float = Field(9.81, gt=0, description="Unit weight of water [kN/m3]")

    @model_validator(mode="after")
    def _check(self) -> Self:
        def check(ok, msg):
            if not ok:
                raise ValueError(msg)

        levels = [self.top] + [s.bottom for s in self.sections]
        check(all(a > b for a, b in zip(levels, levels[1:])),
              "pile sections must be ordered from top to bottom, below the pile head")
        tops = [lay.top for lay in self.layers]
        check(all(a > b for a, b in zip(tops, tops[1:])),
              "soil layers must be ordered from top to bottom")
        check(self.surface > self.toe, "the ground level is below the pile tip")
        for x in [*self.forces, *self.moments, *self.rigid_supports, *self.spring_supports]:
            check(self.toe - 1e-9 <= x.level <= self.top + 1e-9,
                  f"level {x.level} is outside the pile")
        return self

    @property
    def toe(self) -> float:
        """Level of the pile tip."""
        return self.sections[-1].bottom

    @property
    def surface(self) -> float:
        """Maaiveld."""
        return self.layers[0].top

    def layer_bottom(self, i: int) -> float:
        """Bottom of layer i, limited by the pile tip (like D-Sheet Piling)."""
        nxt = self.layers[i + 1].top if i + 1 < len(self.layers) else self.toe
        return max(nxt, self.toe)

    def section_at(self, level: float) -> PileSection:
        for s in self.sections:
            if level >= s.bottom - 1e-9:
                return s
        raise ValueError(f"level {level} is below the pile tip")

    def calculate(self, element_size: float = 0.05, max_iterations: int = 200,
                  max_layer_thickness: float | None = None) -> Result:
        """Calculate the model; see `solve`."""
        from .core import solve

        return solve(self, element_size, max_iterations, max_layer_thickness)

    def split_layers(self, max_thickness: float) -> Self:
        """Copy in which layers thicker than `max_thickness` are split into equal parts.

        k and the additional pore pressure keep their course over depth. Only Kq and Kc
        change, because they are determined halfway each (now thinner) layer.
        """
        if not max_thickness > 0:
            raise ValueError("max_layer_thickness must be positive")
        layers = []
        for i, layer in enumerate(self.layers):
            bottom = self.layer_bottom(i)
            n = ceil((layer.top - bottom) / max_thickness - 1e-9)
            if layer.top <= self.toe or n <= 1:
                layers.append(layer)
                continue
            k_bottom = layer.k_top if layer.k_bottom is None else layer.k_bottom

            def at(a, b, j):
                return a + (b - a) * j / n

            layers += [layer.replace(
                top=at(layer.top, bottom, j),
                k_top=at(layer.k_top, k_bottom, j), k_bottom=at(layer.k_top, k_bottom, j + 1),
                pore_top=at(layer.pore_top, layer.pore_bottom, j),
                pore_bottom=at(layer.pore_top, layer.pore_bottom, j + 1),
            ) for j in range(n)]
        return self.replace(layers=layers)


# --------------------------------------------------------------------------- result
class SupportReaction(Model):
    level: float = Field(description="[m]")
    force: float = Field(description="Force of the support on the pile [kN]")
    moment: float = Field(description="Moment of the support on the pile [kNm]")


class Result(Model):
    """Results from top to bottom, two values (above, below) per element boundary."""
    max_displacement: float = Field(description="Largest displacement, with sign [m]")
    max_moment: float = Field(description="Largest moment, with sign [kNm]")
    max_shear: float = Field(description="Largest shear force, with sign [kN]")
    moment_utilisation: float | None = Field(
        description="Moment divided by the allowable moment; None = not given")
    warnings: list[str]
    reactions: list[SupportReaction]
    level: list[float] = Field(description="[m]")
    displacement: list[float] = Field(description="[m]")
    moment: list[float] = Field(description="[kNm]")
    shear: list[float] = Field(description="Horizontal internal force [kN]")
    soil_pressure: list[float] = Field(
        description="Mobilised soil pressure, same sign as the displacement [kPa]")
    max_pressure: list[float] = Field(description="Ultimate soil pressure according to Brinch Hansen [kPa]")
    mobilisation: list[float] = Field(description="Soil pressure divided by the ultimate soil pressure")
    plastic: list[bool] = Field(description="True where the soil yields")
    iterations: int

    def to_csv(self, path: str | Path) -> None:
        """Write the course over depth to a CSV file."""
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["niveau_m", "M_kNm", "V_kN", "u_mm", "p_kPa", "p_max_kPa",
                        "mobilisatie", "plastisch"])
            for z, m, v, u, p, q, r, y in zip(
                    self.level, self.moment, self.shear, self.displacement, self.soil_pressure,
                    self.max_pressure, self.mobilisation, self.plastic):
                w.writerow([f"{x:.6g}" for x in (z, m, v, u * 1e3, p, q, r, int(y))])
