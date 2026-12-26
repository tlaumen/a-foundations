# SPDX-License-Identifier: AGPL-3.0-or-later
"""Buigstijfheid en breedte van een paal, afgeleid uit een paaltype van `druk`."""
from __future__ import annotations

import math
from enum import StrEnum, auto
from typing import NamedTuple

from pydantic import Field

from ..basis import Model
from ..druk import palen as dp

E_STEEL = 210e6     # kN/m2, voor elke staalklasse gelijk


class Betonklasse(StrEnum):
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
        """Ecm volgens NEN-EN 1992-1-1, tabel 3.1 [kN/m2]."""
        fck = int(self.value[1:3])
        return 22e6 * ((fck + 8) / 10) ** 0.3


class Staalklasse(StrEnum):
    S235 = "S235"
    S275 = "S275"
    S355 = "S355"
    S460 = "S460"

    @property
    def fy(self) -> float:
        """Vloeigrens [kN/m2], voor wanddikten tot 40 mm."""
        return float(self.value[1:]) * 1000


class Beton(Model):
    """Betonpaal; massief."""
    gescheurd: bool = Field(description="True: EI maal factor_gescheurd")
    klasse: Betonklasse | None = Field(
        None, description="None = C45/55 voor prefab, C20/25 voor in de grond gevormd")
    factor_gescheurd: float = Field(
        1 / 3, gt=0, le=1, description="EI gescheurd ten opzichte van ongescheurd")


class Staal(Model):
    """Stalen paal. De klasse bepaalt het toelaatbare moment, niet EI."""
    klasse: Staalklasse
    wanddikte: float | None = Field(
        None, gt=0, description="Wanddikte van een buis [m]; niet nodig bij OpenStalenBuispaal")


class Hout(Model):
    """Houten paal."""
    E: float = Field(gt=0, description="Elasticiteitsmodulus [N/mm2]")


Materiaal = Beton | Staal | Hout


class Buigas(StrEnum):
    """Om welke as een H-profiel buigt."""
    STERK = auto()
    ZWAK = auto()


class Afgeleid(NamedTuple):
    EI: float
    width: float
    max_moment: float | None
    notes: list[str]


_IN_SITU = {     # paaltype -> veld met de diameter van het beton
    dp.Vibropaal: "diameter_buis", dp.SchroefpaalInGrondGevormd: "diameter_schacht",
    dp.Avegaarpaal: "diameter", dp.BoorpaalSteunvloeistof: "diameter",
    dp.BoorpaalMetCasing: "diameter",
}
_TUBES = {       # paaltype -> veld met de buitendiameter van de buis
    dp.StalenBuispaalMetPunt: "diameter", dp.OpenStalenBuispaal: "diameter",
    dp.SchroefpaalPrefabElementZonderGrout: "diameter_schacht",
    dp.SchroefpaalPrefabElementMetGrout: "diameter_schacht",
}


def _round_inertia(d: float) -> float:
    return math.pi / 64 * d ** 4


def _expect(paal: dp.BasisPaal, materiaal: Materiaal | None, *kinds: type) -> None:
    if not isinstance(materiaal, kinds):
        names = " of ".join(k.__name__ for k in kinds)
        raise ValueError(f"{paal.name}: geef materiaal={names}(...) op bij {type(paal).__name__}")


def derive(paal: dp.BasisPaal, materiaal: Materiaal | None, diagonaal: bool,
           buigas: Buigas | None) -> Afgeleid:
    """EI, breedte en toelaatbaar moment, met uitleg."""
    notes: list[str] = []
    kind = type(paal)
    if diagonaal and kind is not dp.PrefabHeipaal:
        raise ValueError(f"{paal.name}: diagonaal belasten kan alleen bij een vierkante paal")
    if (buigas is not None) != (kind is dp.StalenProfiel):
        raise ValueError(f"{paal.name}: geef buigas op bij een StalenProfiel, en alleen daar")

    def concrete(inertia: float, default: Betonklasse, why: str) -> float:
        klasse = materiaal.klasse
        if klasse is None:
            klasse = default
            notes.append(f"betonklasse niet opgegeven, {default} aangenomen ({why})")
        ei = klasse.e_modulus * inertia
        text = f"Ecm {klasse} = {klasse.e_modulus / 1e6:.1f} GPa, I = {inertia:.3e} m4"
        if materiaal.gescheurd:
            ei *= materiaal.factor_gescheurd
            text += f", gescheurd: factor {materiaal.factor_gescheurd:.2f}"
        else:
            text += ", ongescheurd"
        notes.append(f"EI = {ei:.0f} kNm2 ({text}; zonder kruip en wapening)")
        return ei

    def steel(inertia: float, half: float) -> tuple[float, float]:
        ei, moment = E_STEEL * inertia, materiaal.klasse.fy * inertia / half
        notes.append(f"EI = {ei:.0f} kNm2 (staal E = 210 GPa, I = {inertia:.3e} m4)")
        notes.append(f"toelaatbaar moment = {moment:.0f} kNm (elastisch, {materiaal.klasse}; "
                     "zonder normaalkracht, plooi en corrosie)")
        return ei, moment

    if kind is dp.PrefabHeipaal:
        _expect(paal, materiaal, Beton)
        a = paal.zijde
        ei = concrete(a ** 4 / 12, Betonklasse.C45_55, "gangbaar voor prefab heipalen")
        width = a * math.sqrt(2) if diagonaal else a
        notes.append(f"breedte = {width:.3f} m (" + (
            "diagonaal: zijde maal wortel 2; EI is in elke richting gelijk" if diagonaal
            else "zijde van de paal") + ")")
        return Afgeleid(ei, width, None, notes)

    if kind in _IN_SITU:
        _expect(paal, materiaal, Beton)
        field = _IN_SITU[kind]
        d = getattr(paal, field)
        ei = concrete(_round_inertia(d), Betonklasse.C20_25,
                      "lage, voorzichtige keuze voor in de grond gevormde palen")
        without = {"diameter_schacht": ", zonder groutschil", "diameter_buis": ""}.get(field, "")
        if kind is dp.BoorpaalMetCasing:
            without = ", zonder bijdrage van de casing"
        notes.append(f"breedte = {d:.3f} m ({field}{without})")
        return Afgeleid(ei, d, None, notes)

    if kind in _TUBES:
        screwed = kind in (dp.SchroefpaalPrefabElementZonderGrout,
                           dp.SchroefpaalPrefabElementMetGrout)
        _expect(paal, materiaal, *((Staal, Beton) if screwed else (Staal,)))
        d = getattr(paal, _TUBES[kind])
        shell = ", zonder groutschil" if kind is dp.SchroefpaalPrefabElementMetGrout else ""
        width_note = f"breedte = {d:.3f} m ({_TUBES[kind]}{shell})"
        if isinstance(materiaal, Beton):
            ei = concrete(_round_inertia(d), Betonklasse.C45_55, "gangbaar voor prefab beton")
            notes.append("het prefab element is massief aangenomen")
            notes.append(width_note)
            return Afgeleid(ei, d, None, notes)
        t = materiaal.wanddikte
        if kind is dp.OpenStalenBuispaal:
            if t is not None and t != paal.wanddikte:
                raise ValueError(f"{paal.name}: de wanddikte staat al in de paal")
            t = paal.wanddikte
        if t is None or 2 * t >= d:
            raise ValueError(f"{paal.name}: geef in Staal een wanddikte op, kleiner dan de "
                             "halve diameter")
        ei, moment = steel(_round_inertia(d) - _round_inertia(d - 2 * t), d / 2)
        if kind is dp.StalenBuispaalMetPunt:
            notes.append("een betonvulling telt niet mee in EI")
        notes.append(width_note)
        return Afgeleid(ei, d, moment, notes)

    if kind is dp.StalenProfiel:
        _expect(paal, materiaal, Staal)
        h, b, tw, tf = paal.hoogte, paal.breedte, paal.lijfdikte, paal.flensdikte
        if buigas is Buigas.STERK:
            inertia, half, width = (b * h ** 3 - (b - tw) * (h - 2 * tf) ** 3) / 12, h / 2, b
        else:
            inertia, half, width = (2 * tf * b ** 3 + (h - 2 * tf) * tw ** 3) / 12, b / 2, h
        ei, moment = steel(inertia, half)
        notes.append(f"breedte = {width:.3f} m (buiging om de {buigas}ke as; afrondingen in het "
                     "profiel tellen niet mee)")
        return Afgeleid(ei, width, moment, notes)

    if kind in (dp.HoutenPaalRecht, dp.HoutenPaalTaps):
        _expect(paal, materiaal, Hout)
        taper = kind is dp.HoutenPaalTaps
        d = paal.diameter_punt if taper else paal.diameter
        ei = materiaal.E * 1000 * _round_inertia(d)
        notes.append(f"EI = {ei:.0f} kNm2 (E = {materiaal.E:.0f} N/mm2, I = "
                     f"{_round_inertia(d):.3e} m4)")
        notes.append(f"breedte = {d:.3f} m" + (
            " (puntdiameter; de paal is naar boven toe dikker en stijver)" if taper else ""))
        return Afgeleid(ei, d, None, notes)

    raise ValueError(f"{paal.name}: EI volgt niet uit {kind.__name__}; vul EI en width zelf in "
                     "met PileSection(bottom=..., EI=..., width=...)")
