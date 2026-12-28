# SPDX-License-Identifier: AGPL-3.0-or-later
"""All input of a bearing pile calculation in one object, to calculate, store or convert."""
from __future__ import annotations

from typing import TYPE_CHECKING, Self

from pydantic import Field, field_validator, model_validator

from ..common import Model, UnsupportedModel
from .core import bearing_capacity
from .models import Options, Profile, Result
from .piles import Pile

if TYPE_CHECKING:
    from geolib.models import DFoundationsModel


def level_range(top: float, bottom: float, step: float = 0.5) -> list[float]:
    """Pile tip levels from `top` down to and including `bottom`, every `step` metres."""
    if not step > 0 or bottom > top:
        raise ValueError("bottom must be below top and step must be positive")
    return [round(top - i * step, 6) for i in range(int((top - bottom) / step + 1e-9) + 1)]


def check_names(profiles, piles) -> None:
    """Results can only be told apart if every CPT and pile has its own name."""
    for kind, items in (("profile", profiles), ("pile", piles)):
        names = [x.name for x in items]
        if len(set(names)) < len(names):
            raise ValueError(f"every {kind} needs a unique name")


class BearingPileModel(Model):
    """Bearing piles at one or more CPTs, at one or more pile tip levels."""
    profiles: list[Profile] = Field(
        min_length=1, description="CPTs with soil layers; their number determines xi")
    piles: list[Pile] = Field(min_length=1)
    tip_levels: list[float] = Field(min_length=1, description="Pile tip levels [m]")
    options: Options = Options()

    @field_validator("tip_levels")
    @classmethod
    def _check_levels(cls, levels: list[float]) -> list[float]:
        if len(set(levels)) < len(levels):
            raise ValueError("tip_levels must not contain duplicates")
        return levels

    @model_validator(mode="after")
    def _check(self) -> Self:
        check_names(self.profiles, self.piles)
        return self

    def calculate(self) -> list[Result]:
        """Capacity per pile, per CPT and per tip level, in that order."""
        return [bearing_capacity(prof, pile, level, self.options, n_cpts=len(self.profiles))
                for pile in self.piles for prof in self.profiles for level in self.tip_levels]

    def to_geolib(self) -> DFoundationsModel:
        """The same model for D-Foundations; requires d-geolib. See `bearing.geolib.to_geolib`.

        D-Foundations knows a fixed tip level or a trajectory with a constant step. Other
        levels raise `UnsupportedModel`.
        """
        from .geolib import to_geolib

        levels = sorted(self.tip_levels, reverse=True)
        if len(levels) == 1:
            where = dict(tip_level=levels[0])
        else:
            step = round((levels[0] - levels[-1]) / (len(levels) - 1), 6)
            if any(abs(a - b - step) > 1e-5 for a, b in zip(levels, levels[1:])):
                raise UnsupportedModel("D-Foundations only knows a fixed tip level or a "
                                       "trajectory with a constant step")
            where = dict(top=levels[0], bottom=levels[-1], step=step)
        return to_geolib(self.profiles, self.piles, options=self.options, **where)
