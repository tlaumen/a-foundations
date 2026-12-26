# SPDX-License-Identifier: AGPL-3.0-or-later
"""De paaltypen: per paal een klasse met alleen de invoer die daarbij hoort.

Alle maten in m. De klassen vertalen hun invoer met `to_generic` naar de algemene paal waarmee
de kern rekent (`modellen.GenericPile`); daar zitten de rekenregels.
"""
from __future__ import annotations

from enum import StrEnum, auto
from typing import Annotated, Any, Literal, Self

from pydantic import Field, model_validator

from .modellen import GenericPile, Install, Model, PileClass, Shape

Maat = Annotated[float, Field(gt=0)]


def _check_punt(schacht: float, punt: float) -> None:
    if punt < schacht:
        raise ValueError(f"de punt ({punt} m) mag niet smaller zijn dan de schacht ({schacht} m)")


# --------------------------------------------------------------------------- basisklassen
class BasisPaal(Model):
    """Wat elke paal heeft."""
    name: str
    adhesion: float | None = Field(
        None, ge=0, description="Adhesie van een kleeflaag, begrenst de negatieve kleef [kPa]")
    qc3_reduction: float | None = Field(
        None, ge=0, le=100, description="Handmatige reductie van qc;III [%]")

    @property
    def pile_class(self) -> PileClass:
        """Paalklasse, met de factoren uit de norm in `.factors`."""
        raise NotImplementedError

    def _geometry(self) -> dict[str, Any]:
        """Vorm, maten en installatie voor `GenericPile`."""
        raise NotImplementedError

    @property
    def paalvoetvormfactor(self) -> float:
        """De beta waarmee gerekend wordt: opgegeven of berekend."""
        return self.to_generic().tip_beta()

    def to_generic(self) -> GenericPile:
        """De algemene paal waarmee de kern rekent."""
        common = {n: getattr(self, n) for n in BasisPaal.model_fields}
        return GenericPile(pile_class=self.pile_class, **common, **self._geometry())


class NormPaal(BasisPaal):
    """Paal met factoren uit de norm; die zijn per stuk te vervangen."""
    use_pre_2025: bool = Field(False, description="Paalklassefactoren van 2017 gebruiken")
    alpha_p: float | None = Field(None, ge=0, description="Vervangt de factor voor de punt")
    alpha_s: float | None = Field(
        None, ge=0, description="Vervangt de factor voor de schacht in zand en grind")
    alpha_s_clay: float | None = Field(
        None, ge=0, description="Vervangt de factor voor de schacht in leem, klei en veen")

    def to_generic(self) -> GenericPile:
        extra = {n: getattr(self, n) for n in ("use_pre_2025", "alpha_p", "alpha_s",
                                               "alpha_s_clay")}
        return super().to_generic().replace(**extra)


class _RondePaal(NormPaal):
    diameter: Maat = Field(description="Diameter van punt en schacht [m]")

    def _geometry(self):
        return dict(shape=Shape.ROUND, d=self.diameter)


def _voet(punt: float, schacht: float, beta: float | None) -> dict[str, Any]:
    return dict(shape=Shape.ROUND_LOST_TIP, d=punt, shaft_d=schacht, beta=beta)


def _beta_teruggewonnen_buis(punt: float, buis: float, beta: float | None) -> float | None:
    """In de grond gevormd met teruggewonnen buis: beta = 1 zolang (punt/buis)^2 <= 1,5."""
    if beta is None and (punt / buis) ** 2 <= 1.5 + 1e-9:
        return 1.0
    return beta


_BETA = "Paalvoetvormfactor; None = berekend uit figuur 7.i"
_BETA_BUIS = _BETA + ", of 1 als (punt/buis)^2 niet groter is dan 1,5"


# --------------------------------------------------------------------------------- beton
class PrefabHeipaal(NormPaal):
    """Vierkante geprefabriceerde betonpaal, geheid."""
    paaltype: Literal["prefab_heipaal"] = "prefab_heipaal"
    zijde: Maat = Field(description="Zijde van de vierkante doorsnede [m]")

    @property
    def pile_class(self) -> PileClass:
        return PileClass.PREFAB_HEIPAAL

    def _geometry(self):
        return dict(shape=Shape.RECTANGULAR, a=self.zijde, b=self.zijde, install=Install.DRIVING)


class Trekmethode(StrEnum):
    """Hoe de buis van een vibropaal wordt getrokken."""
    HEIEND = auto()
    TRILLEND = auto()


class Vibropaal(NormPaal):
    """In de grond gevormde paal met een geheide buis en een voetplaat."""
    paaltype: Literal["vibropaal"] = "vibropaal"
    diameter_buis: Maat = Field(description="Buitendiameter van de buis [m]")
    diameter_voetplaat: Maat = Field(description="Diameter van de voetplaat [m]")
    trekmethode: Trekmethode
    beta: float | None = Field(None, gt=0, description=_BETA_BUIS)

    @model_validator(mode="after")
    def _check(self) -> Self:
        _check_punt(self.diameter_buis, self.diameter_voetplaat)
        return self

    @property
    def pile_class(self) -> PileClass:
        if self.trekmethode is Trekmethode.HEIEND:
            return PileClass.VIBROPAAL_HEIEND_GETROKKEN
        return PileClass.VIBROPAAL_TRILLEND_GETROKKEN

    def _geometry(self):
        beta = _beta_teruggewonnen_buis(self.diameter_voetplaat, self.diameter_buis, self.beta)
        return _voet(self.diameter_voetplaat, self.diameter_buis, beta)


class Avegaarpaal(_RondePaal):
    """Avegaarpaal."""
    paaltype: Literal["avegaarpaal"] = "avegaarpaal"

    @property
    def pile_class(self) -> PileClass:
        return PileClass.AVEGAARPAAL


class BoorpaalSteunvloeistof(_RondePaal):
    """Boorpaal, geboord met steunvloeistof."""
    paaltype: Literal["boorpaal_steunvloeistof"] = "boorpaal_steunvloeistof"

    @property
    def pile_class(self) -> PileClass:
        return PileClass.BOORPAAL_STEUNVLOEISTOF


class BoorpaalMetCasing(_RondePaal):
    """Boorpaal, gepulst, met blijvende casing."""
    paaltype: Literal["boorpaal_met_casing"] = "boorpaal_met_casing"

    @property
    def pile_class(self) -> PileClass:
        return PileClass.BOORPAAL_BLIJVENDE_CASING


# ------------------------------------------------------------------------- schroefpalen
class _Schroefpaal(NormPaal):
    diameter_schacht: Maat = Field(
        description="Buitendiameter van de boorbuis of het prefab element, zonder grout [m]")
    diameter_punt: Maat = Field(description="Diameter van de schroefpunt [m]")

    @property
    def diameter_grout(self) -> float:
        """Aangenomen diameter van de groutschil: gemiddelde van schacht en punt [m]."""
        return (self.diameter_schacht + self.diameter_punt) / 2


class SchroefpaalInGrondGevormd(_Schroefpaal):
    """Schroefpaal waarvan de boorbuis wordt teruggewonnen, met of zonder groutinjectie."""
    paaltype: Literal["schroefpaal_in_grond_gevormd"] = "schroefpaal_in_grond_gevormd"
    groutinjectie: bool = Field(
        True, description="True: schacht rekent met de groutdiameter en beta is standaard 1")
    beta: float | None = Field(None, gt=0, description=_BETA_BUIS + "; bij groutinjectie 1")

    @model_validator(mode="after")
    def _check(self) -> Self:
        _check_punt(self.diameter_schacht, self.diameter_punt)
        return self

    @property
    def pile_class(self) -> PileClass:
        return PileClass.SCHROEFPAAL_IN_GROND_GEVORMD

    def _geometry(self):
        if self.groutinjectie:
            return _voet(self.diameter_punt, self.diameter_grout,
                         1.0 if self.beta is None else self.beta)
        beta = _beta_teruggewonnen_buis(self.diameter_punt, self.diameter_schacht, self.beta)
        return _voet(self.diameter_punt, self.diameter_schacht, beta)


class SchroefpaalPrefabElementZonderGrout(_Schroefpaal):
    """Geschroefd prefab element, zoals een stalen buis met schroefpunt, zonder grout."""
    paaltype: Literal["schroefpaal_prefab_element_zonder_grout"] = \
        "schroefpaal_prefab_element_zonder_grout"
    beta: float | None = Field(None, gt=0, description=_BETA)

    @model_validator(mode="after")
    def _check(self) -> Self:
        _check_punt(self.diameter_schacht, self.diameter_punt)
        return self

    @property
    def pile_class(self) -> PileClass:
        return PileClass.SCHROEFPAAL_PREFAB_ELEMENT_ZONDER_GROUT

    def _geometry(self):
        return _voet(self.diameter_punt, self.diameter_schacht, self.beta)


class SchroefpaalPrefabElementMetGrout(_Schroefpaal):
    """Geschroefd prefab element met een groutschil."""
    paaltype: Literal["schroefpaal_prefab_element_met_grout"] = \
        "schroefpaal_prefab_element_met_grout"
    beta: float = Field(1.0, gt=0, description="Paalvoetvormfactor; 1 omdat de ruimte boven de "
                                               "punt met grout is gevuld")

    @model_validator(mode="after")
    def _check(self) -> Self:
        _check_punt(self.diameter_schacht, self.diameter_punt)
        return self

    @property
    def pile_class(self) -> PileClass:
        return PileClass.SCHROEFPAAL_PREFAB_ELEMENT_MET_GROUT

    def _geometry(self):
        return _voet(self.diameter_punt, self.diameter_grout, self.beta)


# ---------------------------------------------------------------------------- staal, hout
class StalenBuispaalMetPunt(NormPaal):
    """Stalen buispaal met een gesloten punt."""
    paaltype: Literal["stalen_buispaal_met_punt"] = "stalen_buispaal_met_punt"
    diameter: Maat = Field(description="Buitendiameter van de buis [m]")
    diameter_voetplaat: Maat | None = Field(None, description="None = gelijk aan de buis [m]")
    installatie: Install
    beta: float | None = Field(None, gt=0, description=_BETA)

    @model_validator(mode="after")
    def _check(self) -> Self:
        _check_punt(self.diameter, self.diameter_voetplaat or self.diameter)
        return self

    @property
    def pile_class(self) -> PileClass:
        return PileClass.STALEN_BUISPAAL_MET_PUNT

    def _geometry(self):
        return _voet(self.diameter_voetplaat or self.diameter, self.diameter,
                     self.beta) | dict(install=self.installatie)


def _open_buis(diameter: float, wanddikte: float) -> dict[str, Any]:
    if 2 * wanddikte >= diameter:
        raise ValueError("de wanddikte moet kleiner zijn dan de halve diameter")
    return dict(shape=Shape.ROUND_OPEN, d=diameter, d_inner=diameter - 2 * wanddikte)


class OpenStalenBuispaal(NormPaal):
    """Stalen buispaal met open onderkant; de laagste van wel en niet pluggen geldt."""
    paaltype: Literal["open_stalen_buispaal"] = "open_stalen_buispaal"
    diameter: Maat = Field(description="Buitendiameter [m]")
    wanddikte: Maat = Field(description="Wanddikte [m]")
    installatie: Install

    @model_validator(mode="after")
    def _check(self) -> Self:
        _open_buis(self.diameter, self.wanddikte)
        return self

    @property
    def pile_class(self) -> PileClass:
        return PileClass.OPEN_STALEN_BUISPAAL

    def _geometry(self):
        return _open_buis(self.diameter, self.wanddikte) | dict(install=self.installatie)


class HProfiel(Model):
    """H-profiel."""
    vorm: Literal["h_profiel"] = "h_profiel"
    hoogte: Maat = Field(description="Profielhoogte [m]")
    breedte: Maat = Field(description="Flensbreedte [m]")
    lijfdikte: Maat = Field(description="[m]")
    flensdikte: Maat = Field(description="[m]")

    @model_validator(mode="after")
    def _check(self) -> Self:
        if 2 * self.flensdikte >= self.hoogte or self.lijfdikte >= self.breedte:
            raise ValueError("de flenzen of het lijf zijn dikker dan het profiel zelf")
        return self

    def _geometry(self):
        return dict(shape=Shape.H_PROFILE, a=self.hoogte, b=self.breedte, web=self.lijfdikte,
                    flange=self.flensdikte)


class StalenProfiel(NormPaal):
    """Stalen H-profiel."""
    paaltype: Literal["stalen_profiel"] = "stalen_profiel"
    hoogte: Maat = Field(description="Profielhoogte [m]")
    breedte: Maat = Field(description="Flensbreedte [m]")
    lijfdikte: Maat = Field(description="[m]")
    flensdikte: Maat = Field(description="[m]")
    installatie: Install

    def _profiel(self) -> HProfiel:
        return HProfiel(hoogte=self.hoogte, breedte=self.breedte, lijfdikte=self.lijfdikte,
                        flensdikte=self.flensdikte)

    @model_validator(mode="after")
    def _check(self) -> Self:
        self._profiel()
        return self

    @property
    def pile_class(self) -> PileClass:
        return PileClass.STALEN_PROFIEL

    def _geometry(self):
        return self._profiel()._geometry() | dict(install=self.installatie)


class HoutenPaalRecht(_RondePaal):
    """Houten paal met gelijke diameter over de hele lengte."""
    paaltype: Literal["houten_paal_recht"] = "houten_paal_recht"
    installatie: Install

    @property
    def pile_class(self) -> PileClass:
        return PileClass.HOUTEN_PAAL_RECHT

    def _geometry(self):
        return super()._geometry() | dict(install=self.installatie)


_TAPS = "Toename van de diameter per m boven de punt [m/m]; 0,01 is 10 mm per m"


class HoutenPaalTaps(NormPaal):
    """Houten paal die naar boven toe dikker wordt."""
    paaltype: Literal["houten_paal_taps"] = "houten_paal_taps"
    diameter_punt: Maat = Field(description="Diameter van de punt [m]")
    tapsheid: Maat = Field(description=_TAPS)
    installatie: Install

    @property
    def pile_class(self) -> PileClass:
        return PileClass.HOUTEN_PAAL_TAPS

    def _geometry(self):
        return dict(shape=Shape.ROUND_TAPERED, d=self.diameter_punt, taper=self.tapsheid / 2,
                    install=self.installatie)


# --------------------------------------------------------------------------- ankerpalen
class AnkerpaalTypeA(_RondePaal):
    """Ankerpaal type A, dubbele buis."""
    paaltype: Literal["ankerpaal_type_a"] = "ankerpaal_type_a"
    afgeperst: bool

    @property
    def pile_class(self) -> PileClass:
        return (PileClass.ANKERPAAL_TYPE_A_AFGEPERST if self.afgeperst
                else PileClass.ANKERPAAL_TYPE_A_NIET_AFGEPERST)


class AnkerpaalTypeB(_RondePaal):
    """Ankerpaal type B, enkele buis."""
    paaltype: Literal["ankerpaal_type_b"] = "ankerpaal_type_b"
    afgeperst: bool

    @property
    def pile_class(self) -> PileClass:
        return (PileClass.ANKERPAAL_TYPE_B_AFGEPERST if self.afgeperst
                else PileClass.ANKERPAAL_TYPE_B_NIET_AFGEPERST)


class AnkerpaalTypeC(_RondePaal):
    """Ankerpaal type C, geboord."""
    paaltype: Literal["ankerpaal_type_c"] = "ankerpaal_type_c"

    @property
    def pile_class(self) -> PileClass:
        return PileClass.ANKERPAAL_TYPE_C


class AnkerpaalTypeD(_RondePaal):
    """Ankerpaal type D, geschroefd."""
    paaltype: Literal["ankerpaal_type_d"] = "ankerpaal_type_d"

    @property
    def pile_class(self) -> PileClass:
        return PileClass.ANKERPAAL_TYPE_D


class AnkerpaalTypeE(_RondePaal):
    """Ankerpaal type E, getrild."""
    paaltype: Literal["ankerpaal_type_e"] = "ankerpaal_type_e"

    @property
    def pile_class(self) -> PileClass:
        return PileClass.ANKERPAAL_TYPE_E


# ----------------------------------------------------------------------------- eigen paal
class Rond(Model):
    """Ronde paal, ook een buis met gesloten punt."""
    vorm: Literal["rond"] = "rond"
    diameter: Maat

    def _geometry(self):
        return dict(shape=Shape.ROUND, d=self.diameter)


class Rechthoek(Model):
    """Rechthoekige paal, zoals een diepwandpaneel."""
    vorm: Literal["rechthoek"] = "rechthoek"
    breedte: Maat
    lengte: Maat

    def _geometry(self):
        return dict(shape=Shape.RECTANGULAR, a=self.breedte, b=self.lengte)


class OpenBuis(Model):
    """Buis met open onderkant."""
    vorm: Literal["open_buis"] = "open_buis"
    diameter: Maat = Field(description="Buitendiameter [m]")
    wanddikte: Maat

    @model_validator(mode="after")
    def _check(self) -> Self:
        self._geometry()
        return self

    def _geometry(self):
        return _open_buis(self.diameter, self.wanddikte)


class RondTaps(Model):
    """Ronde paal die naar boven toe dikker wordt."""
    vorm: Literal["rond_taps"] = "rond_taps"
    diameter_punt: Maat
    tapsheid: Maat = Field(description=_TAPS)

    def _geometry(self):
        return dict(shape=Shape.ROUND_TAPERED, d=self.diameter_punt, taper=self.tapsheid / 2)


class RondMetVoet(Model):
    """Ronde paal met een bredere punt."""
    vorm: Literal["rond_met_voet"] = "rond_met_voet"
    diameter_schacht: Maat
    diameter_punt: Maat
    voethoogte: float = Field(0.0, ge=0, description="Hoogte van het brede deel [m]")

    @model_validator(mode="after")
    def _check(self) -> Self:
        _check_punt(self.diameter_schacht, self.diameter_punt)
        return self

    def _geometry(self):
        if self.voethoogte:
            return dict(shape=Shape.ROUND_ENLARGED, d=self.diameter_punt,
                        shaft_d=self.diameter_schacht, base_height=self.voethoogte)
        return _voet(self.diameter_punt, self.diameter_schacht, None)


class RechthoekMetVoet(Model):
    """Rechthoekige paal met een verzwaarde voet."""
    vorm: Literal["rechthoek_met_voet"] = "rechthoek_met_voet"
    breedte_schacht: Maat
    lengte_schacht: Maat
    breedte_punt: Maat
    lengte_punt: Maat
    voethoogte: Maat = Field(description="Hoogte van het brede deel [m]")

    @model_validator(mode="after")
    def _check(self) -> Self:
        _check_punt(self.breedte_schacht, self.breedte_punt)
        _check_punt(self.lengte_schacht, self.lengte_punt)
        return self

    def _geometry(self):
        return dict(shape=Shape.RECTANGULAR_ENLARGED, a=self.breedte_punt, b=self.lengte_punt,
                    shaft_a=self.breedte_schacht, shaft_b=self.lengte_schacht,
                    base_height=self.voethoogte)


Vorm = Annotated[
    Rond | Rechthoek | OpenBuis | RondTaps | RondMetVoet | RechthoekMetVoet | HProfiel,
    Field(discriminator="vorm")]


class EigenPaal(BasisPaal):
    """Paal met eigen factoren en een vrije vorm, voor alles wat hierboven niet past."""
    paaltype: Literal["eigen_paal"] = "eigen_paal"
    geometrie: Vorm
    alpha_p: float = Field(ge=0, description="Paalklassefactor voor de punt")
    alpha_s: float = Field(ge=0, description="Factor voor de schacht in zand en grind")
    alpha_s_clay: float | None = Field(
        None, ge=0, description="Factor schacht in leem, klei en veen; None = volgens de norm")
    trillend: bool = Field(description="Installatie met trillingen: OCR-reductie van toepassing")
    in_de_grond_gevormd: bool = Field(description="Bepaalt de wandwrijving bij negatieve kleef")
    installatie: Install | None = Field(None, description="None = geen reductie voor heien")
    beta: float | None = Field(None, gt=0, description=_BETA)
    s: float | None = Field(None, gt=0, description="Vormfactor van de punt; None = automatisch")

    @property
    def pile_class(self) -> PileClass:
        return PileClass.EIGEN_TRILLEND if self.trillend else PileClass.EIGEN_TRILLINGSARM

    def _geometry(self):
        return self.geometrie._geometry() | dict(
            alpha_p=self.alpha_p, alpha_s=self.alpha_s, alpha_s_clay=self.alpha_s_clay,
            ground_formed=self.in_de_grond_gevormd, install=self.installatie, beta=self.beta,
            s=self.s)


# Een willekeurige paal, voor type-aanduidingen; `paaltype` bepaalt in JSON welke het is.
Paal = Annotated[
    PrefabHeipaal | Vibropaal | SchroefpaalInGrondGevormd | SchroefpaalPrefabElementZonderGrout
    | SchroefpaalPrefabElementMetGrout | Avegaarpaal | BoorpaalSteunvloeistof | BoorpaalMetCasing
    | StalenBuispaalMetPunt | OpenStalenBuispaal | StalenProfiel | HoutenPaalRecht
    | HoutenPaalTaps | AnkerpaalTypeA | AnkerpaalTypeB | AnkerpaalTypeC | AnkerpaalTypeD
    | AnkerpaalTypeE | EigenPaal,
    Field(discriminator="paaltype")]
