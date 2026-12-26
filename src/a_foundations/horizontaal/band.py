# SPDX-License-Identifier: AGPL-3.0-or-later
"""Symmetrisch stelsel met een bandbreedte van drie naast de diagonaal.

Opslag: band[0] is de diagonaal, band[d][j] het element op rij j + d, kolom j.
"""
from __future__ import annotations

import numpy as np


class SingularMatrix(ArithmeticError):
    """Het stelsel heeft geen eenduidige oplossing."""


def factorise(band: np.ndarray):
    """L D L^T zonder verwisselen van rijen; geeft D en de drie diagonalen van L."""
    n = band.shape[1]
    d, a, b, c = (np.concatenate([row, np.zeros(3)]).tolist() for row in band)
    for j in range(n):
        p = d[j]
        if p == 0.0 or p != p:
            raise SingularMatrix
        x, y, z = a[j], b[j], c[j]
        l1, l2, l3 = x / p, y / p, z / p
        d[j + 1] -= l1 * x
        a[j + 1] -= l2 * x
        b[j + 1] -= l3 * x
        d[j + 2] -= l2 * y
        a[j + 2] -= l3 * y
        d[j + 3] -= l3 * z
        a[j], b[j], c[j] = l1, l2, l3
    return d[:n], a[:n], b[:n], c[:n]


def is_positive_definite(band: np.ndarray) -> bool:
    try:
        return min(factorise(band)[0]) > 0
    except SingularMatrix:
        return False


def _dense(band: np.ndarray) -> np.ndarray:
    n = band.shape[1]
    out = np.diag(band[0])
    for d in (1, 2, 3):
        i = np.arange(n - d)
        out[i + d, i] = out[i, i + d] = band[d, :n - d]
    return out


def solve(band: np.ndarray, rhs: np.ndarray) -> np.ndarray:
    """Los band * x = rhs op.

    Is de matrix niet positief definiet (boven de kniklast), dan is ontbinden zonder verwisselen
    onbetrouwbaar en lost numpy de volle matrix op. Dat is trager, maar komt zelden voor.
    """
    n = len(rhs)
    d, a, b, c = factorise(band)
    if min(d) < 0:
        try:
            return np.linalg.solve(_dense(band), rhs)
        except np.linalg.LinAlgError:
            raise SingularMatrix from None
    x = rhs.tolist() + [0.0, 0.0, 0.0]
    for j in range(n):
        v = x[j]
        x[j + 1] -= a[j] * v
        x[j + 2] -= b[j] * v
        x[j + 3] -= c[j] * v
    x = [v / p for v, p in zip(x, d)] + [0.0, 0.0, 0.0]
    for j in range(n - 1, -1, -1):
        x[j] -= a[j] * x[j + 1] + b[j] * x[j + 2] + c[j] * x[j + 3]
    return np.array(x[:n])
