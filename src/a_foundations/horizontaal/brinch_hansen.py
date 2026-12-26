# SPDX-License-Identifier: AGPL-3.0-or-later
"""Passieve gronddruk op een smalle paal volgens Brinch Hansen (1961)."""
from math import cos, exp, pi, radians, sin, tan


def brinch_hansen(phi: float, depth: float, width: float) -> tuple[float, float]:
    """Geef (Kq, Kc) op ``depth`` m onder maaiveld voor een paal met ``width`` m breedte.

    De grensspanning is  p = Kq * sigma_v' + Kc * c.   ``phi`` in graden.
    """
    if not 0 <= phi <= 50:
        raise ValueError(f"phi moet tussen 0 en 50 graden liggen, niet {phi}")
    if depth < 0 or width <= 0:
        raise ValueError("diepte moet >= 0 zijn en breedte > 0")
    p = radians(phi)
    s = pi / 4 + p / 2
    r = depth / width
    k0 = 1 - sin(p)

    if phi < 1e-6:  # limiet phi -> 0
        kq0 = kq_inf = 0.0
        kc0, nc = 1 + pi / 2, 2 + pi
    else:
        t = tan(p)
        a = exp((pi / 2 + p) * t) * cos(p) * tan(s)
        kq0 = a - exp(-(pi / 2 - p) * t) * cos(p) * tan(pi / 4 - p / 2)
        kc0 = (a - 1) / t
        nc = (exp(pi * t) * tan(s) ** 2 - 1) / t
    kc_inf = nc * (1.58 + 4.09 * tan(p) ** 4)

    ac = kc0 / (kc_inf - kc0) * 2 * sin(s)
    kc = (kc0 + kc_inf * ac * r) / (1 + ac * r)
    if phi < 1e-6:
        return 0.0, kc
    kq_inf = kc_inf * k0 * tan(p)
    aq = kq0 / (kq_inf - kq0) * k0 * sin(p) / sin(s)
    kq = (kq0 + kq_inf * aq * r) / (1 + aq * r)
    return kq, kc
