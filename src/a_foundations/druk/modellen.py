# SPDX-License-Identifier: AGPL-3.0-or-later
"""Invoer en uitvoer van de drukpaalberekening als Pydantic-modellen.

Eenheden: niveaus en maten in m (niveaus t.o.v. referentie, omlaag negatief),
qc in MPa, spanningen in kPa, krachten in kN.

Regels met [BM] zijn afgeleid uit de benchmarks van GEOLib, niet uit de normtekst.
"""
from __future__ import annotations

import io
import math
from enum import StrEnum, auto
from pathlib import Path
from typing import Any, BinaryIO, Self

from pydantic import Field, model_validator

from ..basis import Model

QB_MAX = 15.0       # MPa, bovengrens puntspanning
QCZA_LOW = 12.0     # MPa, afsnuiting qc;z;a voor lagen dunner dan 1 m
QCZA_HIGH = 15.0    # MPa, afsnuiting qc;z;a als qc >= 12 over minstens 1 m


# ----------------------------------------------------------------------------- keuzes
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
    """Volgorde van sonderen, ontgraven en installeren."""
    CPT_EXCAVATION_INSTALL = auto()
    INSTALL_CPT_EXCAVATION = auto()
    EXCAVATION_CPT_INSTALL = auto()
    EXCAVATION_INSTALL_CPT = auto()
    INSTALL_EXCAVATION_CPT = auto()
    CPT_INSTALL_EXCAVATION = auto()
    CPT_BEFORE_AND_AFTER_INSTALL = auto()


class ExcavationMethod(StrEnum):
    """Hoe de spanningsafname door ontgraven over de diepte verloopt."""
    SAFE = auto()          # overal het volledige ontgraven gewicht eraf
    BEGEMANN = auto()      # afname spreidt met de diepte, afhankelijk van de afstand tot de rand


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
    """Hoe de maatgevende diepte onder de punt (0,7D-4D) wordt gekozen."""
    DFOUNDATIONS = auto()    # diepte met het laagste gemiddelde van qc;I en qc;II
    TRUE_MINIMUM = auto()    # diepte met de laagste qb zelf (nooit hoger)


# Karakteristieke adhesie [kPa] van standaard kleeflagen; voor `adhesion` van een paal [BM].
# De optie "synthetic" geeft in D-Foundations geen reductie; None = geen kleeflaag.
SLIP_LAYERS = {"synthetic": None, "bentonite": 20.0, "bitumen": 10.0}


# ------------------------------------------------------------------------- paalklassen
class PileFactors(Model):
    """Eigenschappen van een paalklasse."""

    code: str = Field(description="Aanduiding in tabel 7.c van NEN 9997-1")
    alpha_p: float
    alpha_s: float = Field(description="In zand en grind")
    alpha_p_2017: float
    alpha_s_2017: float
    ground_formed: bool = Field(description="In de grond gevormd (delta = phi, anders 0,75 phi)")
    vibrating: bool = Field(description="Installatie met trillingen: OCR-reductie van toepassing")


class PileClass(StrEnum):
    """Paalklasse. De factoren staan in `.factors`."""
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
    EIGEN_TRILLEND = auto()          # eigen alfa's, installatie met trillingen
    EIGEN_TRILLINGSARM = auto()      # eigen alfa's, trillingsarme installatie

    @property
    def custom(self) -> bool:
        return self in (PileClass.EIGEN_TRILLEND, PileClass.EIGEN_TRILLINGSARM)

    @property
    def factors(self) -> PileFactors:
        """Factoren uit de norm; bestaat niet voor de twee eigen klassen."""
        if self.custom:
            raise ValueError(f"{self.name} heeft geen factoren; die staan in de paal zelf")
        return _FACTORS[self]


def _factors(code, *, alpha_p, alpha_s, ground_formed, vibrating, alpha_p_2017=None,
             alpha_s_2017=None) -> PileFactors:
    """Zonder waarde voor 2017 geldt die van 2025."""
    return PileFactors(
        code=code, alpha_p=alpha_p, alpha_s=alpha_s, ground_formed=ground_formed,
        vibrating=vibrating, alpha_p_2017=alpha_p if alpha_p_2017 is None else alpha_p_2017,
        alpha_s_2017=alpha_s if alpha_s_2017 is None else alpha_s_2017)


# Alfa's 2025 en 2017 zoals D-Foundations 25.1 ze in de benchmarks gebruikt [BM].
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


# --------------------------------------------------------------------------- sondering
def _check_measurements(z: list[float], qc: list[float], rf: list[float | None] | None) -> None:
    if len(z) != len(qc):
        raise ValueError(f"z en qc moeten even lang zijn ({len(z)} en {len(qc)})")
    if any(b >= a for a, b in zip(z, z[1:])):
        raise ValueError("de niveaus z moeten van boven naar beneden aflopen, zonder dubbele")
    if rf is not None and len(rf) != len(z):
        raise ValueError(f"z en rf moeten even lang zijn ({len(z)} en {len(rf)})")
    if min(qc) < 0:
        raise ValueError("qc mag niet negatief zijn")


class Cpt(Model):
    """Sondering: alleen de metingen, nog zonder bodemopbouw."""
    name: str
    ground_level: float = Field(description="Maaiveld [m t.o.v. referentie, meestal NAP]")
    z: list[float] = Field(min_length=2, description="Niveaus van de metingen, aflopend [m]")
    qc: list[float] = Field(min_length=2, description="Conusweerstand per niveau [MPa]")
    rf: list[float | None] | None = Field(
        None, description="Wrijvingsgetal per niveau [%]; alleen voor figuren")
    groundwater_level: float | None = Field(
        None, description="Grondwaterstand uit het bestand, t.o.v. referentie [m]. Controleer "
                          "deze: in GEF-bestanden staat vaak 0 onder maaiveld als hij ontbreekt")

    @model_validator(mode="after")
    def _check(self) -> Self:
        _check_measurements(self.z, self.qc, self.rf)
        return self

    @classmethod
    def from_file(cls, file: str | Path | bytes | BinaryIO, *, name: str | None = None,
                  index: int = 0) -> Self:
        """Lees een sondering uit een GEF- of BRO-XML-bestand, met pygef.

        file    pad, inhoud als bytes, of een geopend binair bestand (zoals een upload)
        name    naam; standaard de BRO-ID of het sondeernummer uit het bestand
        index   welke sondering, als een XML-bestand er meer bevat

        Regels zonder waarde en regels die niet dieper liggen dan de vorige vallen weg;
        negatieve conusweerstanden worden 0.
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
            raise ValueError(f"geen leesbare GEF- of BRO-XML-sondering: {error}") from error

        ground = data.delivered_vertical_position_offset
        if ground is None:
            raise ValueError("het bestand bevat geen maaiveldniveau")
        missing = {"depthOffset", "coneResistance"} - set(data.data.columns)
        if missing:
            raise ValueError(f"het bestand mist de kolom {', '.join(sorted(missing))}")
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
            raise ValueError("het bestand bevat te weinig bruikbare metingen")
        water = data.groundwater_level
        return cls(name=name or data.bro_id or data.alias or stem or "sondering",
                   ground_level=ground, z=z, qc=qc, rf=rf if friction else None,
                   groundwater_level=None if water is None else round(ground - water, 4))


class Layer(Model):
    """Bodemlaag; loopt door tot de bovenkant van de volgende."""
    top: float = Field(description="Bovenkant [m]")
    soil: Soil
    gamma_dry: float = Field(gt=0, description="Volumiek gewicht boven de grondwaterstand [kN/m3]")
    gamma_sat: float = Field(gt=0, description="Volumiek gewicht verzadigd [kN/m3]")
    phi: float = Field(ge=0, lt=90, description="Karakteristieke hoek van inwendige wrijving [gr]")
    d50: float = Field(0.2, ge=0, description="Mediane korrelgrootte [mm]")
    qc_reduction: float = Field(0.0, ge=0, le=100, description="Handmatige reductie van qc [%]")


class Profile(Model):
    """Sondering met bodemopbouw en kleefzones."""
    name: str
    z: list[float] = Field(min_length=2, description="Niveaus van de metingen, aflopend [m]")
    qc: list[float] = Field(min_length=2, description="Conusweerstand per niveau [MPa]")
    layers: list[Layer] = Field(min_length=1, description="Van boven naar beneden")
    phreatic: float = Field(description="Grondwaterstand [m]")
    top_positive: float = Field(description="Bovenkant zone met positieve kleef [m]")
    bottom_negative: float = Field(description="Onderkant zone met negatieve kleef [m]")
    ocr: float = Field(1.0, gt=0, description="Overconsolidatieratio van de draagkrachtige laag")
    order: Order = Order.CPT_EXCAVATION_INSTALL
    excavation_level: float | None = Field(None, description="Ontgravingsniveau [m]")
    excavation_reduction: bool = Field(
        True, description="False: qc-reductie zelf opgeven via de lagen")
    excavation_method: ExcavationMethod = ExcavationMethod.SAFE
    edge_distance: float | None = Field(
        None, ge=0, description="Afstand paal tot rand ontgraving [m], voor Begemann")
    far_edge_distance: float | None = Field(
        None, ge=0, description="Afstand paal tot overliggende rand [m], voor Begemann")
    rf: list[float | None] | None = Field(
        None, description="Wrijvingsgetal per niveau [%]; alleen voor figuren")

    @model_validator(mode="after")
    def _check(self) -> Self:
        _check_measurements(self.z, self.qc, self.rf)
        if any(b.top >= a.top for a, b in zip(self.layers, self.layers[1:])):
            raise ValueError("de lagen moeten van boven naar beneden staan")
        if self.excavation_method is ExcavationMethod.BEGEMANN and self.edge_distance is None:
            raise ValueError("geef edge_distance op bij de methode Begemann")
        return self

    @classmethod
    def from_cpt(cls, cpt: Cpt, *, layers: list[Layer], phreatic: float, top_positive: float,
                 bottom_negative: float, **options: Any) -> Self:
        """Vul een ingelezen sondering aan met bodemopbouw en kleefzones.

        De eerste laag moet op maaiveld beginnen. `options` zijn de overige velden van Profile.
        """
        if layers and abs(layers[0].top - cpt.ground_level) > 0.1:
            raise ValueError(f"{cpt.name}: de eerste laag begint op {layers[0].top} m, maar het "
                             f"maaiveld ligt op {cpt.ground_level} m; geef niveaus, geen dieptes")
        return cls(name=cpt.name, z=cpt.z, qc=cpt.qc, rf=cpt.rf, layers=layers, phreatic=phreatic,
                   top_positive=top_positive, bottom_negative=bottom_negative, **options)

    @property
    def surface(self) -> float:
        """Maaiveld na ontgraving."""
        g = self.layers[0].top
        return g if self.excavation_level is None else min(g, self.excavation_level)

    def layer_at(self, z: float) -> Layer:
        """Laag op niveau z."""
        found = self.layers[0]
        for lay in self.layers:
            if lay.top >= z - 1e-9:
                found = lay
        return found


# -------------------------------------------------------------------------------- paal
_ROUND = (Shape.ROUND, Shape.ROUND_ENLARGED, Shape.ROUND_TAPERED, Shape.ROUND_HOLLOW_CLOSED,
          Shape.ROUND_LOST_TIP, Shape.ROUND_DRIVEN_BASE, Shape.ROUND_OPEN)

# maten die per vorm verplicht zijn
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
    """1,13 a sqrt(b/a), met b <= 1,5 a."""
    a, b = sorted((a, b))
    return 1.13 * a * math.sqrt(min(b / a, 1.5))


# Paalvoetvormfactor, figuur 7.i. Ruwe vorm afgelezen uit de gelijksoortige figuur van NEN 6743 en
# daarna geijkt op uitkomsten van D-Foundations en op waarden uit funderingsadviezen [BM].
# (D_eq/d_eq)^2 -> beta bij voethoogte 0
_BETA_NO_HEIGHT = ((1.0, 1.0), (1.0627, 0.92), (1.0934, 0.90), (1.1255, 0.885), (1.454, 0.82),
                   (1.636, 0.77), (2.147, 0.60))
# (D_eq/d_eq)^2 -> H/D_eq waarbij beta 0,9 is
_HEIGHT_FOR_09 = ((1.0934, 0.0), (1.17, 0.36), (1.25, 0.59), (1.31, 0.72), (1.5, 0.94),
                  (1.71, 1.10), (2.0, 1.297), (2.5, 1.44), (3.0, 1.48))


def _interpolate(table: tuple[tuple[float, float], ...], x: float) -> float:
    """Lineair; buiten de tabel geldt de uiterste waarde."""
    if x <= table[0][0]:
        return table[0][1]
    for (x1, y1), (x2, y2) in zip(table, table[1:]):
        if x <= x2:
            return y1 + (y2 - y1) * (x - x1) / (x2 - x1)
    return table[-1][1]


def base_shape_factor(area_ratio: float, height_ratio: float = 0.0) -> float:
    """Paalvoetvormfactor beta volgens figuur 7.i van NEN 9997-1, door interpolatie.

    area_ratio    (D_eq / d_eq)^2: punt ten opzichte van schacht
    height_ratio  H / D_eq: hoogte van het brede deel ten opzichte van de punt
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
    """Algemene paal waarmee de kern rekent; de paaltypen in `palen` vertalen zich hiernaar.

    Welke maten nodig zijn hangt af van de vorm.
    """
    name: str
    pile_class: PileClass
    shape: Shape
    d: float = Field(0.0, ge=0, description="Puntdiameter van een ronde paal [m]")
    shaft_d: float = Field(0.0, ge=0, description="Schachtdiameter [m]")
    a: float = Field(0.0, ge=0, description="Breedte van de punt [m]")
    b: float = Field(0.0, ge=0, description="Lengte van de punt [m]")
    shaft_a: float = Field(0.0, ge=0, description="Breedte van de schacht [m]")
    shaft_b: float = Field(0.0, ge=0, description="Lengte van de schacht [m]")
    base_height: float = Field(0.0, ge=0, description="Hoogte van een verbrede voet [m]")
    taper: float = Field(0.0, ge=0, description="Toename van de straal per m [m/m]")
    d_inner: float = Field(0.0, ge=0, description="Binnendiameter van een buis [m]")
    web: float = Field(0.0, ge=0, description="Lijfdikte van een H-profiel [m]")
    flange: float = Field(0.0, ge=0, description="Flensdikte van een H-profiel [m]")
    install: Install | None = Field(
        None, description="None = geen korrelgroottereductie voor heien of trillen [BM]")
    adhesion: float | None = Field(
        None, ge=0, description="Adhesie van een kleeflaag, begrenst de negatieve kleef [kPa]")
    beta: float | None = Field(None, gt=0, description="Paalvoetvormfactor; None = automatisch")
    s: float | None = Field(None, gt=0, description="Vormfactor punt; None = automatisch")
    alpha_p: float | None = Field(None, ge=0, description="Eigen paalklassefactor voor de punt")
    alpha_s: float | None = Field(None, ge=0, description="Eigen factor schacht, zand en grind")
    alpha_s_clay: float | None = Field(
        None, ge=0, description="Eigen factor schacht, leem, klei en veen")
    ground_formed: bool | None = Field(
        None, description="In de grond gevormd; None = volgens de paalklasse")
    use_pre_2025: bool = Field(False, description="Paalklassefactoren van 2017 gebruiken")
    qc3_reduction: float | None = Field(
        None, ge=0, le=100, description="Handmatige reductie van qc;III [%]")

    @model_validator(mode="after")
    def _check(self) -> Self:
        missing = [n for n in _DIMENSIONS[self.shape] if getattr(self, n) <= 0]
        if self.pile_class.custom:
            missing += [n for n in ("alpha_p", "alpha_s", "ground_formed")
                        if getattr(self, n) is None]
        if missing:
            raise ValueError(f"{self.name}: geef ook {', '.join(missing)} op")
        if self.d_inner and self.d_inner >= self.d:
            raise ValueError(f"{self.name}: d_inner moet kleiner zijn dan d")
        return self

    # ---- geometrie
    @property
    def round(self) -> bool:
        return self.shape in _ROUND

    @property
    def tip_area(self) -> float:
        if self.shape is Shape.H_PROFILE:   # alleen het staaloppervlak
            return 2 * self.b * self.flange + (self.a - 2 * self.flange) * self.web
        if self.round:
            return math.pi / 4 * self.d ** 2
        return self.a * self.b

    @property
    def d_eq(self) -> float:
        """Equivalente puntdiameter (7.6.2.3): 1,13 a sqrt(b/a), met b <= 1,5 a."""
        if self.round:
            return self.d
        return _equivalent_diameter(self.a, self.b)

    @property
    def annulus_area(self) -> float:
        return math.pi / 4 * (self.d ** 2 - self.d_inner ** 2)

    def shaft_perimeter(self, height_above_tip: float) -> float:
        """Omtrek op gegeven hoogte boven de punt."""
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
        """s-factor voor een rechthoekige punt; D-Foundations rekent met phi = 40 graden [BM]."""
        if self.s is not None:
            return self.s
        if self.round:
            return 1.0
        a, b = sorted((self.a, self.b))
        sin = math.sin(math.radians(40.0))
        return (1 + a / b * sin) / (1 + sin)

    def tip_beta(self) -> float:
        """Paalvoetvormfactor: de opgegeven waarde, anders volgens figuur 7.i."""
        if self.beta is not None:
            return self.beta
        if self.round:
            shaft = self.shaft_d or self.d
        elif self.shape is Shape.RECTANGULAR_ENLARGED:
            shaft = _equivalent_diameter(self.shaft_a, self.shaft_b)
        else:
            return 1.0
        return base_shape_factor((self.d_eq / shaft) ** 2, self.base_height / self.d_eq)

    # ---- paalklassefactoren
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


# --------------------------------------------------------------------- opties en resultaat
class Options(Model):
    """Factoren, belasting en rekenkeuzes."""
    gamma_b: float = Field(1.2, gt=0)
    gamma_s: float = Field(1.2, gt=0)
    # geen ondergrens: D-Foundations rekent ook met een negatieve waarde (bm1-15a) [BM]
    gamma_fnk: float | None = Field(
        None, description="None = 1,0 alleenstaand, 1,2 als het groepseffect maatgeeft")
    group_area: float | None = Field(
        None, gt=0, description="Invloedsoppervlak per paal [m2]; None = alleenstaand")
    xi: float | None = Field(
        None, gt=0, description="None = xi3 uit de tabel, op basis van het aantal sonderingen")
    rigid: bool = Field(False, description="Stijve constructie: xi gedeeld door 1,1")
    surcharge: float = Field(0.0, ge=0, description="Blijvende bovenbelasting [kPa]")
    qb_max: float = Field(QB_MAX, gt=0, description="Bovengrens puntspanning [MPa]")
    qcza_low: float = Field(QCZA_LOW, gt=0, description="Onderste afsnuiting van qc;z;a [MPa]")
    qcza_high: float = Field(QCZA_HIGH, gt=0, description="Bovenste afsnuiting van qc;z;a [MPa]")
    depth_rule: DepthRule = DepthRule.DFOUNDATIONS

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.qcza_low > self.qcza_high:
            raise ValueError("qcza_low mag niet hoger zijn dan qcza_high")
        return self


class TipResult(Model):
    """Puntweerstand volgens Koppejan."""
    qb: float = Field(description="Maximale puntspanning [MPa]")
    qc1: float = Field(description="qc;I;gem [MPa]")
    qc2: float = Field(description="qc;II;gem [MPa]")
    qc3: float = Field(description="qc;III;gem [MPa]")
    depth: float = Field(description="Maatgevende diepte onder de punt, in D_eq")
    beta: float = Field(description="Gebruikte paalvoetvormfactor")


class Result(Model):
    """Draagkracht van een paal op een puntniveau, voor een sondering. Krachten in kN."""
    cpt: str
    pile: str
    level: float = Field(description="Paalpuntniveau [m]")
    rb_cal_max: float = Field(description="Berekende puntweerstand")
    rs_cal_max: float = Field(description="Berekende schachtweerstand")
    rc_cal_max: float = Field(description="Som van punt- en schachtweerstand")
    rc_d: float = Field(description="Rekenwaarde van de draagkracht")
    fnk_k: float = Field(description="Negatieve kleef, karakteristiek")
    fnk_d: float = Field(description="Negatieve kleef, rekenwaarde")
    rc_net_d: float = Field(description="Rc;d min Fnk;d")
    tip: TipResult
