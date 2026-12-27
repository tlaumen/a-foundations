# SPDX-License-Identifier: AGPL-3.0-or-later
"""Grensspanning en beddingsconstante over de diepte."""
from __future__ import annotations

import numpy as np

from .brinch_hansen import brinch_hansen
from .modellen import PaalHorizontaalModel


def layer_coefficients(model: PaalHorizontaalModel) -> list[tuple[float, float]]:
    """(Kq, Kc) per laag, bepaald halverwege de laag (zoals D-Sheet Piling)."""
    out = []
    for i, layer in enumerate(model.layers):
        if layer.top <= model.toe:
            out.append((0.0, 0.0))  # onder de paal, doet niet mee
            continue
        mid = (layer.top + model.layer_bottom(i)) / 2
        width = model.section_at(mid).width
        out.append(brinch_hansen(layer.phi_d, model.surface - mid, width))
    return out


def effective_stress(model: PaalHorizontaalModel, i: int, z: np.ndarray) -> np.ndarray:
    """Verticale effectieve spanning op niveaus z in laag i (nooit negatief)."""
    gw, w = model.gamma_water, model.water_level
    total = np.full_like(z, max(0.0, w - model.surface) * gw)
    for j, layer in enumerate(model.layers[: i + 1]):
        bottom = model.layers[j + 1].top if j < i else -np.inf
        low = np.maximum(bottom, z)
        dry = np.clip(layer.top - np.maximum(low, w), 0, None)
        wet = np.clip(np.minimum(layer.top, w) - low, 0, None)
        total = total + dry * layer.gamma_dry + wet * layer.gamma_sat
    layer = model.layers[i]
    f = (layer.top - z) / (layer.top - model.layer_bottom(i))
    extra = layer.pore_top + f * (layer.pore_bottom - layer.pore_top)
    return np.clip(total - np.clip(w - z, 0, None) * gw - extra, 0, None)


def spring_properties(model: PaalHorizontaalModel, z: np.ndarray, layer_index: np.ndarray):
    """k [kN/m3] en grensspanning p_max [kN/m2]; layer_index -1 = geen grond."""
    k = np.zeros_like(z)
    p_max = np.zeros_like(z)
    for i, (layer, (kq, kc)) in enumerate(zip(model.layers, layer_coefficients(model))):
        m = layer_index == i
        if not m.any():
            continue
        f = (layer.top - z[m]) / (layer.top - model.layer_bottom(i))
        k_bottom = layer.k_top if layer.k_bottom is None else layer.k_bottom
        k[m] = layer.k_top + f * (k_bottom - layer.k_top)
        p_max[m] = kq * effective_stress(model, i, z[m]) + kc * layer.cohesion_d
    return k, p_max
