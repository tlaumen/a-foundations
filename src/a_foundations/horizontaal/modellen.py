# SPDX-License-Identifier: AGPL-3.0-or-later
"""Invoer en uitvoer van de horizontaal belaste paal als Pydantic-modellen.

Eenheden: m, kN, kNm, kPa, kN/m3, graden. Niveaus omlaag negatief. Horizontale krachten en
verplaatsingen zijn positief naar rechts. Een positief moment draait de paal zo dat du/ds
(s = afstand vanaf de paalkop, omlaag) toeneemt. Dezelfde tekens als D-Sheet Piling.
"""
from __future__ import annotations

import csv
import logging
from collections.abc import Sequence
from math import atan, ceil, degrees, radians, tan
from pathlib import Path
from typing import Any, Self

from pydantic import Field, model_validator

from .. import druk
from ..basis import Model
from .materialen import Buigas, Materiaal, derive

logger = logging.getLogger("a_foundations.horizontaal")


# -------------------------------------------------------------------------------- paal
class PileSection(Model):
    """Deel van de paal met constante stijfheid."""
    bottom: float = Field(description="Onderkant van de sectie [m]")
    EI: float = Field(gt=0, description="Buigstijfheid van de paal [kNm2]")
    width: float = Field(gt=0, description="Breedte of diameter waarop de grond drukt [m]")
    max_moment: float | None = Field(None, gt=0, description="Toelaatbaar moment [kNm]")
    paal: druk.Paal | None = Field(None, description="Paal van `druk` waaruit dit is afgeleid")
    notes: list[str] = Field(default=[], description="Hoe EI, breedte en moment zijn bepaald")

    @classmethod
    def from_druk(cls, paal: druk.Paal, *, bottom: float, materiaal: Materiaal | None = None,
                  diagonaal: bool = False, buigas: Buigas | str | None = None,
                  max_moment: float | None = None) -> Self:
        """Leid EI en breedte af uit een paal van `druk`.

        materiaal   Beton, Staal of Hout
        diagonaal   vierkante paal over de diagonaal belast
        buigas      sterk of zwak, verplicht bij een StalenProfiel
        max_moment  toelaatbaar moment [kNm]; vervangt bij staal de berekende waarde

        Hoe de waarden zijn bepaald staat in `notes` en gaat als INFO naar de logging.
        """
        result = derive(paal, materiaal, diagonaal, None if buigas is None else Buigas(buigas))
        notes = [n for n in result.notes
                 if max_moment is None or not n.startswith("toelaatbaar moment")]
        for note in notes:
            logger.info("%s: %s", paal.name, note)
        return cls(bottom=bottom, EI=result.EI, width=result.width, paal=paal, notes=notes,
                   max_moment=result.max_moment if max_moment is None else max_moment)

    def to_druk(self) -> druk.Paal:
        """De paal van `druk` waaruit deze sectie is afgeleid."""
        if self.paal is None:
            raise ValueError("deze sectie is met de hand ingevuld; uit EI en breedte volgt geen "
                             "paaltype")
        return self.paal

    def replace(self, **changes: Any) -> Self:
        """Gecontroleerde kopie; een gewijzigde EI, breedte of moment komt in `notes`."""
        changed = [n for n in ("EI", "width", "max_moment")
                   if n in changes and changes[n] != getattr(self, n)]
        if changed and self.notes and "notes" not in changes:
            changes["notes"] = [*self.notes, "handmatig gewijzigd: "
                                + ", ".join(f"{n} = {changes[n]}" for n in changed)]
        return super().replace(**changes)


# ------------------------------------------------------------------------------- grond
class Layer(Model):
    """Grondlaag; loopt door tot de bovenkant van de volgende, de onderste tot de paalpunt.

    `phi` en `cohesion` zijn karakteristiek; de kern rekent met `phi_d` en `cohesion_d`.
    """
    top: float = Field(description="Bovenkant [m]; de eerste laag bepaalt het maaiveld")
    gamma_dry: float = Field(ge=0, description="Volumiek gewicht boven grondwater [kN/m3]")
    gamma_sat: float = Field(ge=0, description="Volumiek gewicht verzadigd [kN/m3]")
    cohesion: float = Field(ge=0, description="Karakteristieke cohesie [kPa]")
    phi: float = Field(ge=0, le=50, description="Karakteristieke hoek van inwendige wrijving [gr]")
    k_top: float = Field(ge=0, description="Beddingsconstante boven in de laag [kN/m3]")
    k_bottom: float | None = Field(None, ge=0, description="Idem onderin; None = gelijk aan k_top")
    gamma_phi: float = Field(1.0, gt=0, description="Partiele factor op tan(phi)")
    gamma_c: float = Field(1.0, gt=0, description="Partiele factor op de cohesie")
    pore_top: float = Field(0.0, description="Extra waterspanning boven in de laag [kPa]")
    pore_bottom: float = Field(0.0, description="Idem onderin")
    name: str = ""

    @property
    def phi_d(self) -> float:
        """Rekenwaarde van phi [gr]."""
        if self.gamma_phi == 1.0:
            return self.phi
        return degrees(atan(tan(radians(self.phi)) / self.gamma_phi))

    @property
    def cohesion_d(self) -> float:
        """Rekenwaarde van de cohesie [kPa]."""
        return self.cohesion / self.gamma_c

    @classmethod
    def from_druk(cls, layer: druk.Layer, *, cohesion: float, k_top: float, gamma_phi: float,
                  gamma_c: float, k_bottom: float | None = None, name: str = "") -> Self:
        """Vul een grondlaag van `druk` aan. Partiele factoren zijn verplicht; 1,0 = geen."""
        return cls(top=layer.top, gamma_dry=layer.gamma_dry, gamma_sat=layer.gamma_sat,
                   phi=layer.phi, cohesion=cohesion, k_top=k_top, k_bottom=k_bottom,
                   gamma_phi=gamma_phi, gamma_c=gamma_c, name=name or str(layer.soil))

    def to_druk(self, soil: druk.Soil | str, **options: Any) -> druk.Layer:
        """Grondlaag voor `druk`, met de karakteristieke phi.

        soil     de grondsoort; die kent deze laag niet
        options  overige velden van druk.Layer: d50, qc_reduction
        """
        return druk.Layer(top=self.top, soil=soil, gamma_dry=self.gamma_dry,
                          gamma_sat=self.gamma_sat, phi=self.phi, **options)


def layers_from_druk(profile: druk.Profile, *, cohesion: Sequence[float], k_top: Sequence[float],
                     gamma_phi: float, gamma_c: float,
                     k_bottom: Sequence[float | None] | None = None) -> list[Layer]:
    """Alle lagen van een profiel van `druk`, vanaf het maaiveld na ontgraving.

    `cohesion`, `k_top` en `k_bottom` hebben een waarde per laag van het profiel, van boven naar
    beneden. Bij een afgekapte laag geldt `k_top` op het ontgravingsniveau.
    """
    n = len(profile.layers)
    k_bottom = [None] * n if k_bottom is None else k_bottom
    if not len(cohesion) == len(k_top) == len(k_bottom) == n:
        raise ValueError(f"geef cohesion en k per laag op; het profiel heeft {n} lagen")
    tops = [lay.top for lay in profile.layers]
    out = []
    for i, lay in enumerate(profile.layers):
        if i + 1 < n and tops[i + 1] >= profile.surface:
            continue                                    # helemaal ontgraven
        out.append(Layer.from_druk(
            lay.replace(top=min(lay.top, profile.surface)), cohesion=cohesion[i], k_top=k_top[i],
            k_bottom=k_bottom[i], gamma_phi=gamma_phi, gamma_c=gamma_c))
    return out


def layers_to_druk(layers: Sequence[Layer], soils: Sequence[druk.Soil | str]) -> list[druk.Layer]:
    """Lagen voor een profiel van `druk`; `soils` geeft de grondsoort per laag."""
    if len(layers) != len(soils):
        raise ValueError(f"geef per laag een grondsoort op ({len(layers)} lagen, {len(soils)} "
                         "grondsoorten)")
    return [lay.to_druk(soil) for lay, soil in zip(layers, soils)]


# ------------------------------------------------------------- belasting en ondersteuning
class HorizontalForce(Model):
    level: float = Field(description="[m]")
    force: float = Field(description="Positief naar rechts [kN]")


class Moment(Model):
    level: float = Field(description="[m]")
    moment: float = Field(description="[kNm]")


class RigidSupport(Model):
    """Starre steun, bijvoorbeeld een paalkop die niet kan draaien."""
    level: float = Field(description="[m]")
    translation: bool = Field(True, description="True = verplaatsing verhinderd")
    rotation: bool = Field(False, description="True = rotatie verhinderd")


class SpringSupport(Model):
    level: float = Field(description="[m]")
    translation: float = Field(0.0, ge=0, description="[kN/m]")
    rotation: float = Field(0.0, ge=0, description="[kNm/rad]")


class PaalHorizontaalModel(Model):
    """Een horizontaal belaste paal in gelaagde grond."""
    top: float = Field(description="Niveau van de paalkop [m]")
    sections: list[PileSection] = Field(min_length=1, description="Van boven naar beneden")
    layers: list[Layer] = Field(min_length=1, description="Van boven naar beneden")
    water_level: float = Field(description="Grondwaterstand [m]")
    forces: list[HorizontalForce] = []
    moments: list[Moment] = []
    normal_force: float = Field(0.0, description="Constant over de paal, druk positief [kN]")
    rigid_supports: list[RigidSupport] = []
    spring_supports: list[SpringSupport] = []
    gamma_water: float = Field(9.81, gt=0, description="Volumiek gewicht van water [kN/m3]")

    @model_validator(mode="after")
    def _check(self) -> Self:
        def check(ok, msg):
            if not ok:
                raise ValueError(msg)

        levels = [self.top] + [s.bottom for s in self.sections]
        check(all(a > b for a, b in zip(levels, levels[1:])),
              "paalsecties moeten van boven naar beneden lopen, onder de paalkop")
        tops = [lay.top for lay in self.layers]
        check(all(a > b for a, b in zip(tops, tops[1:])),
              "grondlagen moeten van boven naar beneden lopen")
        check(self.surface > self.toe, "het maaiveld ligt onder de paalpunt")
        for x in [*self.forces, *self.moments, *self.rigid_supports, *self.spring_supports]:
            check(self.toe - 1e-9 <= x.level <= self.top + 1e-9,
                  f"niveau {x.level} ligt buiten de paal")
        return self

    @property
    def toe(self) -> float:
        """Niveau van de paalpunt."""
        return self.sections[-1].bottom

    @property
    def surface(self) -> float:
        """Maaiveld."""
        return self.layers[0].top

    def layer_bottom(self, i: int) -> float:
        """Onderkant van laag i, begrensd door de paalpunt (zoals D-Sheet Piling)."""
        nxt = self.layers[i + 1].top if i + 1 < len(self.layers) else self.toe
        return max(nxt, self.toe)

    def section_at(self, level: float) -> PileSection:
        for s in self.sections:
            if level >= s.bottom - 1e-9:
                return s
        raise ValueError(f"niveau {level} ligt onder de paalpunt")

    def calculate(self, element_size: float = 0.05, max_iterations: int = 200,
                  max_layer_thickness: float | None = None) -> Result:
        """Reken het model door; zie `solve`."""
        from .kern import solve

        return solve(self, element_size, max_iterations, max_layer_thickness)

    def split_layers(self, max_thickness: float) -> Self:
        """Kopie waarin lagen dikker dan `max_thickness` in gelijke delen zijn gesplitst.

        k en de extra waterspanning houden hun verloop over de diepte. Alleen Kq en Kc
        veranderen, omdat die halverwege elke (nu dunnere) laag worden bepaald.
        """
        if not max_thickness > 0:
            raise ValueError("max_layer_thickness moet positief zijn")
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


# --------------------------------------------------------------------------- resultaat
class SupportReaction(Model):
    level: float = Field(description="[m]")
    force: float = Field(description="Kracht van het steunpunt op de paal [kN]")
    moment: float = Field(description="Moment van het steunpunt op de paal [kNm]")


class Result(Model):
    """Resultaten van boven naar beneden, twee waarden (boven, onder) per elementgrens."""
    max_displacement: float = Field(description="Grootste verplaatsing, met teken [m]")
    max_moment: float = Field(description="Grootste moment, met teken [kNm]")
    max_shear: float = Field(description="Grootste dwarskracht, met teken [kN]")
    moment_utilisation: float | None = Field(
        description="Moment gedeeld door het toelaatbare moment; None = niet opgegeven")
    warnings: list[str]
    reactions: list[SupportReaction]
    level: list[float] = Field(description="[m]")
    displacement: list[float] = Field(description="[m]")
    moment: list[float] = Field(description="[kNm]")
    shear: list[float] = Field(description="Horizontale snedekracht [kN]")
    soil_pressure: list[float] = Field(
        description="Gemobiliseerde gronddruk, teken als verplaatsing [kPa]")
    max_pressure: list[float] = Field(description="Grensspanning volgens Brinch Hansen [kPa]")
    mobilisation: list[float] = Field(description="Gronddruk gedeeld door de grensspanning")
    plastic: list[bool] = Field(description="True waar de grond bezwijkt")
    iterations: int

    def to_csv(self, path: str | Path) -> None:
        """Schrijf het verloop over de diepte weg."""
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["niveau_m", "M_kNm", "V_kN", "u_mm", "p_kPa", "p_max_kPa",
                        "mobilisatie", "plastisch"])
            for z, m, v, u, p, q, r, y in zip(
                    self.level, self.moment, self.shear, self.displacement, self.soil_pressure,
                    self.max_pressure, self.mobilisation, self.plastic):
                w.writerow([f"{x:.6g}" for x in (z, m, v, u * 1e3, p, q, r, int(y))])
