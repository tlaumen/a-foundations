# SPDX-License-Identifier: AGPL-3.0-or-later
"""Wat alle rekenmodules delen."""
from __future__ import annotations

from typing import Any, Self

from pydantic import BaseModel, ConfigDict


class Model(BaseModel):
    """Basis van alle modellen: onveranderlijk; onbekende velden, NaN en oneindig zijn fout."""
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    def replace(self, **changes: Any) -> Self:
        """Gecontroleerde kopie met gewijzigde velden."""
        return type(self).model_validate({**dict(self), **changes})


class UnsupportedModel(ValueError):
    """Een GEOLib-model gebruikt iets dat de rekenkern niet ondersteunt."""
