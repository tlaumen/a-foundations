# SPDX-License-Identifier: AGPL-3.0-or-later
"""The pile types: one class per type, with only the input that belongs to it.

All sizes in m. The class names are the Dutch pile type names of NEN 9997-1. The classes translate
their input with `to_generic` to the generic pile used by the core (`models.GenericPile`), which
holds the calculation rules.
"""
from __future__ import annotations

from enum import StrEnum, auto
from typing import Annotated, Any, Literal, Self

from pydantic import Field, model_validator

from .models import GenericPile, Install, Model, PileClass, Shape

Size = Annotated[float, Field(gt=0)]


def _check_tip(shaft: float, tip: float) -> None:
    if tip < shaft:
        raise ValueError(f"the tip ({tip} m) must not be narrower than the shaft ({shaft} m)")


# --------------------------------------------------------------------------- base classes
class BasePile(Model):
    """What every pile has."""
    name: str
    adhesion: float | None = Field(
        None, ge=0, description="Adhesion of a slip layer, limits the negative skin friction [kPa]")
    qc3_reduction: float | None = Field(
        None, ge=0, le=100, description="Manual reduction of qc;III [%]")

    @property
    def pile_class(self) -> PileClass:
        """Pile class, with the factors of the standard in `.factors`."""
        raise NotImplementedError

    def _geometry(self) -> dict[str, Any]:
        """Shape, sizes and installation for `GenericPile`."""
        raise NotImplementedError

    @property
    def base_shape_factor(self) -> float:
        """The beta (paalvoetvormfactor) in use: given or calculated."""
        return self.to_generic().tip_beta()

    def to_generic(self) -> GenericPile:
        """The generic pile used by the core."""
        common = {n: getattr(self, n) for n in BasePile.model_fields}
        return GenericPile(pile_class=self.pile_class, **common, **self._geometry())


class StandardPile(BasePile):
    """Pile with the factors of the standard; each can be overridden."""
    use_pre_2025: bool = Field(False, description="Use the pile class factors of 2017")
    alpha_p: float | None = Field(None, ge=0, description="Overrides the factor for the tip")
    alpha_s: float | None = Field(
        None, ge=0, description="Overrides the shaft factor in sand and gravel")
    alpha_s_clay: float | None = Field(
        None, ge=0, description="Overrides the shaft factor in loam, clay and peat")

    def to_generic(self) -> GenericPile:
        extra = {n: getattr(self, n) for n in ("use_pre_2025", "alpha_p", "alpha_s",
                                               "alpha_s_clay")}
        return super().to_generic().replace(**extra)


class _RoundPile(StandardPile):
    diameter: Size = Field(description="Diameter of tip and shaft [m]")

    def _geometry(self):
        return dict(shape=Shape.ROUND, d=self.diameter)


def _with_base(tip: float, shaft: float, beta: float | None) -> dict[str, Any]:
    return dict(shape=Shape.ROUND_LOST_TIP, d=tip, shaft_d=shaft, beta=beta)


def _beta_recovered_tube(tip: float, tube: float, beta: float | None) -> float | None:
    """Cast in situ with a recovered tube: beta = 1 as long as (tip/tube)^2 <= 1.5."""
    if beta is None and (tip / tube) ** 2 <= 1.5 + 1e-9:
        return 1.0
    return beta


_BETA = "Paalvoetvormfactor beta; None = calculated from figure 7.i"
_BETA_TUBE = _BETA + ", or 1 if (tip/tube)^2 does not exceed 1.5"


# --------------------------------------------------------------------------------- concrete
class PrefabHeipaal(StandardPile):
    """Square precast concrete pile, driven."""
    pile_type: Literal["prefab_heipaal"] = "prefab_heipaal"
    side: Size = Field(description="Side of the square cross section [m]")

    @property
    def pile_class(self) -> PileClass:
        return PileClass.PREFAB_HEIPAAL

    def _geometry(self):
        return dict(shape=Shape.RECTANGULAR, a=self.side, b=self.side, install=Install.DRIVING)


class ExtractionMethod(StrEnum):
    """How the casing of a vibropaal is extracted."""
    DRIVEN = auto()
    VIBRATING = auto()


class Vibropaal(StandardPile):
    """Cast in situ pile with a driven casing and a base plate."""
    pile_type: Literal["vibropaal"] = "vibropaal"
    casing_diameter: Size = Field(description="Outer diameter of the tube [m]")
    base_plate_diameter: Size = Field(description="Diameter of the base plate [m]")
    extraction_method: ExtractionMethod
    beta: float | None = Field(None, gt=0, description=_BETA_TUBE)

    @model_validator(mode="after")
    def _check(self) -> Self:
        _check_tip(self.casing_diameter, self.base_plate_diameter)
        return self

    @property
    def pile_class(self) -> PileClass:
        if self.extraction_method is ExtractionMethod.DRIVEN:
            return PileClass.VIBROPAAL_HEIEND_GETROKKEN
        return PileClass.VIBROPAAL_TRILLEND_GETROKKEN

    def _geometry(self):
        beta = _beta_recovered_tube(self.base_plate_diameter, self.casing_diameter, self.beta)
        return _with_base(self.base_plate_diameter, self.casing_diameter, beta)


class Avegaarpaal(_RoundPile):
    """Continuous flight auger (CFA) pile."""
    pile_type: Literal["avegaarpaal"] = "avegaarpaal"

    @property
    def pile_class(self) -> PileClass:
        return PileClass.AVEGAARPAAL


class BoorpaalSteunvloeistof(_RoundPile):
    """Bored pile, drilled with support fluid."""
    pile_type: Literal["boorpaal_steunvloeistof"] = "boorpaal_steunvloeistof"

    @property
    def pile_class(self) -> PileClass:
        return PileClass.BOORPAAL_STEUNVLOEISTOF


class BoorpaalMetCasing(_RoundPile):
    """Bored pile, shelled, with a permanent casing."""
    pile_type: Literal["boorpaal_met_casing"] = "boorpaal_met_casing"

    @property
    def pile_class(self) -> PileClass:
        return PileClass.BOORPAAL_BLIJVENDE_CASING


# ------------------------------------------------------------------------- screw piles
class _ScrewPile(StandardPile):
    shaft_diameter: Size = Field(
        description="Outer diameter of the drill tube or prefab element, without grout [m]")
    tip_diameter: Size = Field(description="Diameter of the screw tip [m]")

    @property
    def grout_diameter(self) -> float:
        """Assumed diameter of the grout shell: mean of shaft and tip [m]."""
        return (self.shaft_diameter + self.tip_diameter) / 2


class SchroefpaalInGrondGevormd(_ScrewPile):
    """Screw pile with a recovered drill tube, with or without grout injection."""
    pile_type: Literal["schroefpaal_in_grond_gevormd"] = "schroefpaal_in_grond_gevormd"
    grout_injection: bool = Field(
        True, description="True: the shaft uses the grout diameter and beta defaults to 1")
    beta: float | None = Field(None, gt=0, description=_BETA_TUBE + "; 1 with grout injection")

    @model_validator(mode="after")
    def _check(self) -> Self:
        _check_tip(self.shaft_diameter, self.tip_diameter)
        return self

    @property
    def pile_class(self) -> PileClass:
        return PileClass.SCHROEFPAAL_IN_GROND_GEVORMD

    def _geometry(self):
        if self.grout_injection:
            return _with_base(self.tip_diameter, self.grout_diameter,
                              1.0 if self.beta is None else self.beta)
        beta = _beta_recovered_tube(self.tip_diameter, self.shaft_diameter, self.beta)
        return _with_base(self.tip_diameter, self.shaft_diameter, beta)


class SchroefpaalPrefabElementZonderGrout(_ScrewPile):
    """Screwed prefab element, such as a steel tube with a screw tip, without grout."""
    pile_type: Literal["schroefpaal_prefab_element_zonder_grout"] = \
        "schroefpaal_prefab_element_zonder_grout"
    beta: float | None = Field(None, gt=0, description=_BETA)

    @model_validator(mode="after")
    def _check(self) -> Self:
        _check_tip(self.shaft_diameter, self.tip_diameter)
        return self

    @property
    def pile_class(self) -> PileClass:
        return PileClass.SCHROEFPAAL_PREFAB_ELEMENT_ZONDER_GROUT

    def _geometry(self):
        return _with_base(self.tip_diameter, self.shaft_diameter, self.beta)


class SchroefpaalPrefabElementMetGrout(_ScrewPile):
    """Screwed prefab element with a grout shell."""
    pile_type: Literal["schroefpaal_prefab_element_met_grout"] = \
        "schroefpaal_prefab_element_met_grout"
    beta: float = Field(1.0, gt=0, description="Paalvoetvormfactor beta; 1 because the space above "
                                               "the tip is filled with grout")

    @model_validator(mode="after")
    def _check(self) -> Self:
        _check_tip(self.shaft_diameter, self.tip_diameter)
        return self

    @property
    def pile_class(self) -> PileClass:
        return PileClass.SCHROEFPAAL_PREFAB_ELEMENT_MET_GROUT

    def _geometry(self):
        return _with_base(self.tip_diameter, self.grout_diameter, self.beta)


# ---------------------------------------------------------------------------- steel, timber
class StalenBuispaalMetPunt(StandardPile):
    """Steel tubular pile with a closed tip."""
    pile_type: Literal["stalen_buispaal_met_punt"] = "stalen_buispaal_met_punt"
    diameter: Size = Field(description="Outer diameter of the tube [m]")
    base_plate_diameter: Size | None = Field(None, description="None = equal to the tube [m]")
    installation: Install
    beta: float | None = Field(None, gt=0, description=_BETA)

    @model_validator(mode="after")
    def _check(self) -> Self:
        _check_tip(self.diameter, self.base_plate_diameter or self.diameter)
        return self

    @property
    def pile_class(self) -> PileClass:
        return PileClass.STALEN_BUISPAAL_MET_PUNT

    def _geometry(self):
        return _with_base(self.base_plate_diameter or self.diameter, self.diameter,
                          self.beta) | dict(install=self.installation)


def _open_tube(diameter: float, wall_thickness: float) -> dict[str, Any]:
    if 2 * wall_thickness >= diameter:
        raise ValueError("the wall thickness must be less than half the diameter")
    return dict(shape=Shape.ROUND_OPEN, d=diameter, d_inner=diameter - 2 * wall_thickness)


class OpenStalenBuispaal(StandardPile):
    """Open-ended steel tubular pile; the lower of plugged and unplugged governs."""
    pile_type: Literal["open_stalen_buispaal"] = "open_stalen_buispaal"
    diameter: Size = Field(description="Outer diameter [m]")
    wall_thickness: Size = Field(description="Wall thickness [m]")
    installation: Install

    @model_validator(mode="after")
    def _check(self) -> Self:
        _open_tube(self.diameter, self.wall_thickness)
        return self

    @property
    def pile_class(self) -> PileClass:
        return PileClass.OPEN_STALEN_BUISPAAL

    def _geometry(self):
        return _open_tube(self.diameter, self.wall_thickness) | dict(install=self.installation)


class HSection(Model):
    """H-section."""
    shape: Literal["h_section"] = "h_section"
    height: Size = Field(description="Height of the section [m]")
    width: Size = Field(description="Width of the flanges [m]")
    web_thickness: Size = Field(description="[m]")
    flange_thickness: Size = Field(description="[m]")

    @model_validator(mode="after")
    def _check(self) -> Self:
        if 2 * self.flange_thickness >= self.height or self.web_thickness >= self.width:
            raise ValueError("the flanges or the web are thicker than the section itself")
        return self

    def _geometry(self):
        return dict(shape=Shape.H_PROFILE, a=self.height, b=self.width, web=self.web_thickness,
                    flange=self.flange_thickness)


class StalenProfiel(StandardPile):
    """Steel H-section."""
    pile_type: Literal["stalen_profiel"] = "stalen_profiel"
    height: Size = Field(description="Height of the section [m]")
    width: Size = Field(description="Width of the flanges [m]")
    web_thickness: Size = Field(description="[m]")
    flange_thickness: Size = Field(description="[m]")
    installation: Install

    def _section(self) -> HSection:
        return HSection(height=self.height, width=self.width, web_thickness=self.web_thickness,
                        flange_thickness=self.flange_thickness)

    @model_validator(mode="after")
    def _check(self) -> Self:
        self._section()
        return self

    @property
    def pile_class(self) -> PileClass:
        return PileClass.STALEN_PROFIEL

    def _geometry(self):
        return self._section()._geometry() | dict(install=self.installation)


class HoutenPaalRecht(_RoundPile):
    """Timber pile with a constant diameter."""
    pile_type: Literal["houten_paal_recht"] = "houten_paal_recht"
    installation: Install

    @property
    def pile_class(self) -> PileClass:
        return PileClass.HOUTEN_PAAL_RECHT

    def _geometry(self):
        return super()._geometry() | dict(install=self.installation)


_TAPER = "Increase of the diameter per m above the tip [m/m]; 0.01 is 10 mm per m"


class HoutenPaalTaps(StandardPile):
    """Timber pile that gets thicker towards the top."""
    pile_type: Literal["houten_paal_taps"] = "houten_paal_taps"
    tip_diameter: Size = Field(description="Diameter of the tip [m]")
    taper: Size = Field(description=_TAPER)
    installation: Install

    @property
    def pile_class(self) -> PileClass:
        return PileClass.HOUTEN_PAAL_TAPS

    def _geometry(self):
        return dict(shape=Shape.ROUND_TAPERED, d=self.tip_diameter, taper=self.taper / 2,
                    install=self.installation)


# --------------------------------------------------------------------------- micropiles
class AnkerpaalTypeA(_RoundPile):
    """Micropile type A, double tube."""
    pile_type: Literal["ankerpaal_type_a"] = "ankerpaal_type_a"
    pressure_grouted: bool

    @property
    def pile_class(self) -> PileClass:
        return (PileClass.ANKERPAAL_TYPE_A_AFGEPERST if self.pressure_grouted
                else PileClass.ANKERPAAL_TYPE_A_NIET_AFGEPERST)


class AnkerpaalTypeB(_RoundPile):
    """Micropile type B, single tube."""
    pile_type: Literal["ankerpaal_type_b"] = "ankerpaal_type_b"
    pressure_grouted: bool

    @property
    def pile_class(self) -> PileClass:
        return (PileClass.ANKERPAAL_TYPE_B_AFGEPERST if self.pressure_grouted
                else PileClass.ANKERPAAL_TYPE_B_NIET_AFGEPERST)


class AnkerpaalTypeC(_RoundPile):
    """Micropile type C, bored."""
    pile_type: Literal["ankerpaal_type_c"] = "ankerpaal_type_c"

    @property
    def pile_class(self) -> PileClass:
        return PileClass.ANKERPAAL_TYPE_C


class AnkerpaalTypeD(_RoundPile):
    """Micropile type D, screwed."""
    pile_type: Literal["ankerpaal_type_d"] = "ankerpaal_type_d"

    @property
    def pile_class(self) -> PileClass:
        return PileClass.ANKERPAAL_TYPE_D


class AnkerpaalTypeE(_RoundPile):
    """Micropile type E, vibrated."""
    pile_type: Literal["ankerpaal_type_e"] = "ankerpaal_type_e"

    @property
    def pile_class(self) -> PileClass:
        return PileClass.ANKERPAAL_TYPE_E


# ----------------------------------------------------------------------------- custom pile
class Round(Model):
    """Round pile, also a tube with a closed tip."""
    shape: Literal["round"] = "round"
    diameter: Size

    def _geometry(self):
        return dict(shape=Shape.ROUND, d=self.diameter)


class Rectangular(Model):
    """Rectangular pile, such as a diaphragm wall panel."""
    shape: Literal["rectangular"] = "rectangular"
    width: Size
    length: Size

    def _geometry(self):
        return dict(shape=Shape.RECTANGULAR, a=self.width, b=self.length)


class TubularPile(Model):
    """Tube with an open end."""
    shape: Literal["tubular"] = "tubular"
    diameter: Size = Field(description="Outer diameter [m]")
    wall_thickness: Size

    @model_validator(mode="after")
    def _check(self) -> Self:
        self._geometry()
        return self

    def _geometry(self):
        return _open_tube(self.diameter, self.wall_thickness)


class RoundTapered(Model):
    """Round pile that gets thicker towards the top."""
    shape: Literal["round_tapered"] = "round_tapered"
    tip_diameter: Size
    taper: Size = Field(description=_TAPER)

    def _geometry(self):
        return dict(shape=Shape.ROUND_TAPERED, d=self.tip_diameter, taper=self.taper / 2)


class RoundWithBase(Model):
    """Round pile with a wider tip."""
    shape: Literal["round_with_base"] = "round_with_base"
    shaft_diameter: Size
    tip_diameter: Size
    base_height: float = Field(0.0, ge=0, description="Height of the wide part [m]")

    @model_validator(mode="after")
    def _check(self) -> Self:
        _check_tip(self.shaft_diameter, self.tip_diameter)
        return self

    def _geometry(self):
        if self.base_height:
            return dict(shape=Shape.ROUND_ENLARGED, d=self.tip_diameter,
                        shaft_d=self.shaft_diameter, base_height=self.base_height)
        return _with_base(self.tip_diameter, self.shaft_diameter, None)


class RectangularWithBase(Model):
    """Rectangular pile with an enlarged base."""
    shape: Literal["rectangular_with_base"] = "rectangular_with_base"
    shaft_width: Size
    shaft_length: Size
    tip_width: Size
    tip_length: Size
    base_height: Size = Field(description="Height of the wide part [m]")

    @model_validator(mode="after")
    def _check(self) -> Self:
        _check_tip(self.shaft_width, self.tip_width)
        _check_tip(self.shaft_length, self.tip_length)
        return self

    def _geometry(self):
        return dict(shape=Shape.RECTANGULAR_ENLARGED, a=self.tip_width, b=self.tip_length,
                    shaft_a=self.shaft_width, shaft_b=self.shaft_length,
                    base_height=self.base_height)


Geometry = Annotated[
    Round | Rectangular | TubularPile | RoundTapered | RoundWithBase | RectangularWithBase | HSection,
    Field(discriminator="shape")]


class CustomPile(BasePile):
    """Pile with custom factors and a free shape, for anything that does not fit above."""
    pile_type: Literal["custom_pile"] = "custom_pile"
    geometry: Geometry
    alpha_p: float = Field(ge=0, description="Pile class factor for the tip")
    alpha_s: float = Field(ge=0, description="Shaft factor in sand and gravel")
    alpha_s_clay: float | None = Field(
        None, ge=0, description="Shaft factor in loam, clay and peat; None = according to the standard")
    vibrating: bool = Field(description="Installed with vibrations: the OCR reduction applies")
    cast_in_situ: bool = Field(description="Determines the wall friction for negative skin friction")
    installation: Install | None = Field(None, description="None = no reduction for driving")
    beta: float | None = Field(None, gt=0, description=_BETA)
    s: float | None = Field(None, gt=0, description="Shape factor of the tip; None = automatic")

    @property
    def pile_class(self) -> PileClass:
        return PileClass.EIGEN_TRILLEND if self.vibrating else PileClass.EIGEN_TRILLINGSARM

    def _geometry(self):
        return self.geometry._geometry() | dict(
            alpha_p=self.alpha_p, alpha_s=self.alpha_s, alpha_s_clay=self.alpha_s_clay,
            ground_formed=self.cast_in_situ, install=self.installation, beta=self.beta,
            s=self.s)


# Any pile, for type hints; `pile_type` tells which one it is in JSON.
Pile = Annotated[
    PrefabHeipaal | Vibropaal | SchroefpaalInGrondGevormd | SchroefpaalPrefabElementZonderGrout
    | SchroefpaalPrefabElementMetGrout | Avegaarpaal | BoorpaalSteunvloeistof | BoorpaalMetCasing
    | StalenBuispaalMetPunt | OpenStalenBuispaal | StalenProfiel | HoutenPaalRecht
    | HoutenPaalTaps | AnkerpaalTypeA | AnkerpaalTypeB | AnkerpaalTypeC | AnkerpaalTypeD
    | AnkerpaalTypeE | CustomPile,
    Field(discriminator="pile_type")]
