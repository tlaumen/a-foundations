# SPDX-License-Identifier: AGPL-3.0-or-later
"""Alle invoer van een drukpaalberekening bij elkaar, om door te rekenen, op te slaan of om te zetten."""
from __future__ import annotations

from typing import TYPE_CHECKING, Self

from pydantic import Field, field_validator, model_validator

from ..basis import Model, UnsupportedModel
from .kern import bearing_capacity
from .modellen import Options, Profile, Result
from .palen import Paal

if TYPE_CHECKING:
    from geolib.models import DFoundationsModel


def traject(top: float, bottom: float, step: float = 0.5) -> list[float]:
    """Puntniveaus van `top` tot en met `bottom`, om de `step` meter."""
    if not step > 0 or bottom > top:
        raise ValueError("bottom moet onder top liggen en step moet positief zijn")
    return [round(top - i * step, 6) for i in range(int((top - bottom) / step + 1e-9) + 1)]


def check_names(profiles, piles) -> None:
    """Resultaten zijn alleen te herkennen als elke sondering en paal een eigen naam heeft."""
    for kind, items in (("sondering", profiles), ("paal", piles)):
        names = [x.name for x in items]
        if len(set(names)) < len(names):
            raise ValueError(f"elke {kind} moet een eigen naam hebben")


class PaalDrukModel(Model):
    """Drukpalen bij een of meer sonderingen, op een of meer puntniveaus."""
    profielen: list[Profile] = Field(
        min_length=1, description="Sonderingen met bodemopbouw; het aantal bepaalt xi")
    palen: list[Paal] = Field(min_length=1)
    puntniveaus: list[float] = Field(min_length=1, description="Paalpuntniveaus [m]")
    opties: Options = Options()

    @field_validator("puntniveaus")
    @classmethod
    def _check_levels(cls, levels: list[float]) -> list[float]:
        if len(set(levels)) < len(levels):
            raise ValueError("elk puntniveau mag maar een keer voorkomen")
        return levels

    @model_validator(mode="after")
    def _check(self) -> Self:
        check_names(self.profielen, self.palen)
        return self

    def calculate(self) -> list[Result]:
        """Draagkracht per paal, per sondering en per puntniveau, in die volgorde."""
        return [bearing_capacity(prof, pile, level, self.opties, n_cpts=len(self.profielen))
                for pile in self.palen for prof in self.profielen for level in self.puntniveaus]

    def to_geolib(self) -> DFoundationsModel:
        """Hetzelfde model voor D-Foundations; nodig: d-geolib. Zie `druk.geolib.to_geolib`.

        D-Foundations kent een vast puntniveau of een traject met een vaste stap. Andere
        puntniveaus geven `UnsupportedModel`.
        """
        from .geolib import to_geolib

        levels = sorted(self.puntniveaus, reverse=True)
        if len(levels) == 1:
            where = dict(tip_level=levels[0])
        else:
            step = round((levels[0] - levels[-1]) / (len(levels) - 1), 6)
            if any(abs(a - b - step) > 1e-5 for a, b in zip(levels, levels[1:])):
                raise UnsupportedModel("D-Foundations kent alleen een vast puntniveau of een "
                                       "traject met een vaste stap")
            where = dict(top=levels[0], bottom=levels[-1], step=step)
        return to_geolib(self.profielen, self.palen, options=self.opties, **where)
