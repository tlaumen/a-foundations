# SPDX-License-Identifier: AGPL-3.0-or-later
"""Shared by all calculation modules."""
from __future__ import annotations

from typing import Any, Self

from pydantic import BaseModel, ConfigDict


class Model(BaseModel):
    """Base of all models: immutable; unknown fields, NaN and infinity are errors."""
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    def replace(self, **changes: Any) -> Self:
        """Validated copy with changed fields."""
        return type(self).model_validate({**dict(self), **changes})


class UnsupportedModel(ValueError):
    """A model uses something that the core, GEOLib or D-Foundations does not support."""
