# SPDX-License-Identifier: AGPL-3.0-or-later
"""Bending stiffness and width of a pile, derived from a pile type of `bearing`.

The explanation in `notes` is output for the user and therefore Dutch.
"""
from __future__ import annotations

import math
from enum import StrEnum, auto
from typing import NamedTuple

from pydantic import Field

from ..bearing import piles as dp
from ..common import Model

E_STEEL = 210e6     # kN/m2, equal for every steel class


class ConcreteClass(StrEnum):
    C20_25 = "C20/25"
    C25_30 = "C25/30"
    C30_37 = "C30/37"
    C35_45 = "C35/45"
    C40_50 = "C40/50"
    C45_55 = "C45/55"
    C50_60 = "C50/60"
    C55_67 = "C55/67"

    @property
    def e_modulus(self) -> float:
        """Ecm according to NEN-EN 1992-1-1, table 3.1 [kN/m2]."""
        fck = int(self.value[1:3])
        return 22e6 * ((fck + 8) / 10) ** 0.3


class SteelClass(StrEnum):
    S235 = "S235"
    S275 = "S275"
    S355 = "S355"
    S460 = "S460"

    @property
    def fy(self) -> float:
        """Yield strength [kN/m2], for wall thicknesses up to 40 mm."""
        return float(self.value[1:]) * 1000


class Concrete(Model):
    """Concrete pile; solid."""
    cracked: bool = Field(description="True: EI times cracked_factor")
    strength_class: ConcreteClass | None = Field(
        None, description="None = C45/55 for precast, C20/25 for cast in situ")
    cracked_factor: float = Field(
        1 / 3, gt=0, le=1, description="Cracked EI relative to uncracked")


class Steel(Model):
    """Steel pile. The class determines the allowable moment, not EI."""
    strength_class: SteelClass
    wall_thickness: float | None = Field(
        None, gt=0, description="Wall thickness of a tube [m]; not needed for OpenStalenBuispaal")


class Timber(Model):
    """Timber pile."""
    E: float = Field(gt=0, description="Modulus of elasticity [N/mm2]")


Material = Concrete | Steel | Timber


class BendingAxis(StrEnum):
    """The axis about which an H-section bends."""
    STRONG = auto()
    WEAK = auto()


class Derived(NamedTuple):
    EI: float
    width: float
    max_moment: float | None
    notes: list[str]


_IN_SITU = {     # pile type -> field with the diameter of the concrete
    dp.Vibropaal: "casing_diameter", dp.SchroefpaalInGrondGevormd: "shaft_diameter",
    dp.Avegaarpaal: "diameter", dp.BoorpaalSteunvloeistof: "diameter",
    dp.BoorpaalMetCasing: "diameter",
}
_TUBES = {       # pile type -> field with the outer diameter of the tube
    dp.StalenBuispaalMetPunt: "diameter", dp.OpenStalenBuispaal: "diameter",
    dp.SchroefpaalPrefabElementZonderGrout: "shaft_diameter",
    dp.SchroefpaalPrefabElementMetGrout: "shaft_diameter",
}


# field and axis names in the Dutch notes
_LABELS = {"casing_diameter": "buisdiameter", "shaft_diameter": "schachtdiameter",
           "diameter": "diameter"}
_AXES = {BendingAxis.STRONG: "sterke", BendingAxis.WEAK: "zwakke"}


def _round_inertia(d: float) -> float:
    return math.pi / 64 * d ** 4


def _expect(pile: dp.BasePile, material: Material | None, *kinds: type) -> None:
    if not isinstance(material, kinds):
        names = " or ".join(k.__name__ for k in kinds)
        raise ValueError(f"{pile.name}: provide material={names}(...) for {type(pile).__name__}")


def derive(pile: dp.BasePile, material: Material | None, diagonal: bool,
           bending_axis: BendingAxis | None) -> Derived:
    """EI, width and allowable moment, with an explanation."""
    notes: list[str] = []
    kind = type(pile)
    if diagonal and kind is not dp.PrefabHeipaal:
        raise ValueError(f"{pile.name}: diagonal loading is only possible for a square pile")
    if (bending_axis is not None) != (kind is dp.StalenProfiel):
        raise ValueError(f"{pile.name}: provide bending_axis for a StalenProfiel, and only there")

    def concrete(inertia: float, default: ConcreteClass, why: str) -> float:
        strength_class = material.strength_class
        if strength_class is None:
            strength_class = default
            notes.append(f"betonklasse niet opgegeven, {default} aangenomen ({why})")
        ei = strength_class.e_modulus * inertia
        text = f"Ecm {strength_class} = {strength_class.e_modulus / 1e6:.1f} GPa, I = {inertia:.3e} m4"
        if material.cracked:
            ei *= material.cracked_factor
            text += f", gescheurd: factor {material.cracked_factor:.2f}"
        else:
            text += ", ongescheurd"
        notes.append(f"EI = {ei:.0f} kNm2 ({text}; zonder kruip en wapening)")
        return ei

    def steel(inertia: float, half: float) -> tuple[float, float]:
        ei, moment = E_STEEL * inertia, material.strength_class.fy * inertia / half
        notes.append(f"EI = {ei:.0f} kNm2 (staal E = 210 GPa, I = {inertia:.3e} m4)")
        notes.append(f"toelaatbaar moment = {moment:.0f} kNm (elastisch, {material.strength_class}; "
                     "zonder normaalkracht, plooi en corrosie)")
        return ei, moment

    if kind is dp.PrefabHeipaal:
        _expect(pile, material, Concrete)
        a = pile.side
        ei = concrete(a ** 4 / 12, ConcreteClass.C45_55, "gangbaar voor prefab heipalen")
        width = a * math.sqrt(2) if diagonal else a
        notes.append(f"breedte = {width:.3f} m (" + (
            "diagonaal: zijde maal wortel 2; EI is in elke richting gelijk" if diagonal
            else "zijde van de paal") + ")")
        return Derived(ei, width, None, notes)

    if kind in _IN_SITU:
        _expect(pile, material, Concrete)
        field = _IN_SITU[kind]
        d = getattr(pile, field)
        ei = concrete(_round_inertia(d), ConcreteClass.C20_25,
                      "lage, voorzichtige keuze voor in de grond gevormde palen")
        without = {"shaft_diameter": ", zonder groutschil", "casing_diameter": ""}.get(field, "")
        if kind is dp.BoorpaalMetCasing:
            without = ", zonder bijdrage van de casing"
        notes.append(f"breedte = {d:.3f} m ({_LABELS[field]}{without})")
        return Derived(ei, d, None, notes)

    if kind in _TUBES:
        screwed = kind in (dp.SchroefpaalPrefabElementZonderGrout,
                           dp.SchroefpaalPrefabElementMetGrout)
        _expect(pile, material, *((Steel, Concrete) if screwed else (Steel,)))
        d = getattr(pile, _TUBES[kind])
        shell = ", zonder groutschil" if kind is dp.SchroefpaalPrefabElementMetGrout else ""
        width_note = f"breedte = {d:.3f} m ({_LABELS[_TUBES[kind]]}{shell})"
        if isinstance(material, Concrete):
            ei = concrete(_round_inertia(d), ConcreteClass.C45_55, "gangbaar voor prefab beton")
            notes.append("het prefab element is massief aangenomen")
            notes.append(width_note)
            return Derived(ei, d, None, notes)
        t = material.wall_thickness
        if kind is dp.OpenStalenBuispaal:
            if t is not None and t != pile.wall_thickness:
                raise ValueError(f"{pile.name}: the wall thickness is already given by the pile")
            t = pile.wall_thickness
        if t is None or 2 * t >= d:
            raise ValueError(f"{pile.name}: provide a wall_thickness in Steel, less than "
                             "half the diameter")
        ei, moment = steel(_round_inertia(d) - _round_inertia(d - 2 * t), d / 2)
        if kind is dp.StalenBuispaalMetPunt:
            notes.append("een betonvulling telt niet mee in EI")
        notes.append(width_note)
        return Derived(ei, d, moment, notes)

    if kind is dp.StalenProfiel:
        _expect(pile, material, Steel)
        h, b, tw, tf = pile.height, pile.width, pile.web_thickness, pile.flange_thickness
        if bending_axis is BendingAxis.STRONG:
            inertia, half, width = (b * h ** 3 - (b - tw) * (h - 2 * tf) ** 3) / 12, h / 2, b
        else:
            inertia, half, width = (2 * tf * b ** 3 + (h - 2 * tf) * tw ** 3) / 12, b / 2, h
        ei, moment = steel(inertia, half)
        notes.append(f"breedte = {width:.3f} m (buiging om de {_AXES[bending_axis]} as; afrondingen in het "
                     "profiel tellen niet mee)")
        return Derived(ei, width, moment, notes)

    if kind in (dp.HoutenPaalRecht, dp.HoutenPaalTaps):
        _expect(pile, material, Timber)
        taper = kind is dp.HoutenPaalTaps
        d = pile.tip_diameter if taper else pile.diameter
        ei = material.E * 1000 * _round_inertia(d)
        notes.append(f"EI = {ei:.0f} kNm2 (E = {material.E:.0f} N/mm2, I = "
                     f"{_round_inertia(d):.3e} m4)")
        notes.append(f"breedte = {d:.3f} m" + (
            " (puntdiameter; de paal is naar boven toe dikker en stijver)" if taper else ""))
        return Derived(ei, d, None, notes)

    raise ValueError(f"{pile.name}: EI does not follow from {kind.__name__}; enter EI and width yourself "
                     "with PileSection(bottom=..., EI=..., width=...)")
