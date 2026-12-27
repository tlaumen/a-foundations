# SPDX-License-Identifier: AGPL-3.0-or-later
"""Eindige-elementenoplossing van een ligger op elasto-plastische veren."""
from __future__ import annotations

import numpy as np

from . import band as banded
from .grond import spring_properties
from .modellen import PaalHorizontaalModel, Result, SupportReaction


class PileFailure(ValueError):
    """Geen evenwicht mogelijk: de grond bezwijkt of de paal is niet ondersteund."""


class NumericalError(ValueError):
    """De uitkomst voldoet niet aan evenwicht door afrondfouten."""


def _mesh(model: PaalHorizontaalModel, size: float) -> np.ndarray:
    fixed = [model.top, model.toe, model.water_level]
    fixed += [s.bottom for s in model.sections] + [lay.top for lay in model.layers]
    fixed += [x.level for x in [*model.forces, *model.moments, *model.rigid_supports,
                                *model.spring_supports]]
    pts = np.unique(np.round([min(max(p, model.toe), model.top) for p in fixed], 6))
    parts = [np.linspace(a, b, int(np.ceil((b - a) / size - 1e-9)) + 1)[:-1]
             for a, b in zip(pts, pts[1:])]
    return np.concatenate([*parts, pts[-1:]])[::-1]


def _element_matrices(ei, h, n):
    one = np.ones_like(h)
    bend = np.array([[12 * one, 6 * h, -12 * one, 6 * h],
                     [6 * h, 4 * h * h, -6 * h, 2 * h * h],
                     [-12 * one, -6 * h, 12 * one, -6 * h],
                     [6 * h, 2 * h * h, -6 * h, 4 * h * h]]) * (ei / h**3)
    geo = np.array([[36 * one, 3 * h, -36 * one, 3 * h],
                    [3 * h, 4 * h * h, -3 * h, -h * h],
                    [-36 * one, -3 * h, 36 * one, -3 * h],
                    [3 * h, -h * h, -3 * h, 4 * h * h]]) * (n / (30 * h))
    return (bend - geo).transpose(2, 0, 1)


def _extreme(a: np.ndarray) -> float:
    return float(a.flat[np.abs(a).argmax()])


def solve(model: PaalHorizontaalModel, element_size: float = 0.05, max_iterations: int = 200,
          max_layer_thickness: float | None = None) -> Result:
    """Los het model op.

    `element_size` is de maximale elementlengte [m]. Met `max_layer_thickness` [m]
    worden dikkere grondlagen opgesplitst voor de bepaling van Kq en Kc. Standaard staat
    dat uit, zodat de uitkomst overeenkomt met D-Sheet Piling.
    """
    if max_layer_thickness is not None:
        model = model.split_layers(max_layer_thickness)
    if element_size <= 0:
        raise ValueError("element_size moet positief zijn")
    z = _mesh(model, element_size)
    h = z[:-1] - z[1:]
    n = len(h)
    mid = (z[:-1] + z[1:]) / 2
    sections = [model.section_at(m) for m in mid]
    ei = np.array([s.EI for s in sections])
    width = np.array([s.width for s in sections])

    # Grondveren: twee per element, zodat laagovergangen exact zijn.
    tops = np.array([l.top for l in model.layers])
    layer = np.array([np.count_nonzero(tops > m) - 1 for m in mid])
    ends = np.column_stack([z[:-1], z[1:]])
    k, p_max = spring_properties(model, ends, np.column_stack([layer, layer]))
    area = (width * h / 2)[:, None]
    ks, cap = k * area, p_max * area

    # Paal, opgeslagen als band: band[i - j, j] voor i >= j.
    ke = _element_matrices(ei, h, model.normal_force)
    ndof = 2 * (n + 1)
    first = 2 * np.arange(n)
    band = np.zeros((4, ndof))
    for i in range(4):
        for j in range(i + 1):
            np.add.at(band[i - j], first + j, ke[:, i, j])

    def dof(level):
        return 2 * int(np.abs(z - level).argmin())

    load = np.zeros(ndof)
    for f in model.forces:
        load[dof(f.level)] += f.force
    for m in model.moments:
        load[dof(m.level) + 1] += m.moment
    for s in model.spring_supports:
        band[0, dof(s.level)] += s.translation
        band[0, dof(s.level) + 1] += s.rotation
    fixed = sorted({dof(s.level) + r for s in model.rigid_supports
                    for r, on in ((0, s.translation), (1, s.rotation)) if on})

    def nodal(values):  # (n, 2) per elementeinde -> per knoop
        out = np.zeros(n + 1)
        out[:-1] += values[:, 0]
        out[1:] += values[:, 1]
        return out

    def at_ends(u):
        return np.column_stack([u[:-1], u[1:]])

    def multiply(x):
        y = band[0] * x
        for d in (1, 2, 3):
            y[d:] += band[d, :-d] * x[:-d]
            y[:-d] += band[d, :-d] * x[d:]
        return y

    def tangent(is_plastic):
        a = band.copy()
        a[0, ::2] += nodal(np.where(is_plastic, 0.0, ks))
        for d in fixed:
            a[:, d] = 0.0                   # kolom d
            for o in range(1, min(3, d) + 1):
                a[o, d - o] = 0.0           # rij d
            a[0, d] = 1.0
        return a

    def energy(x):
        u = np.abs(at_ends(x[::2]))
        yield_u = np.divide(cap, ks, out=np.zeros_like(cap), where=ks > 0)
        soil = np.where(ks * u <= cap, ks * u * u / 2, cap * (u - yield_u / 2))
        return x @ multiply(x) / 2 + soil.sum() - load @ x

    failure = PileFailure(
        "Geen evenwicht gevonden: de grond bezwijkt over de hele paal, de paal is "
        "niet voldoende ondersteund, of de paal knikt.")

    # Newton: veren zijn elastisch of plastisch tot de verdeling niet meer verandert.
    x = np.zeros(ndof)
    plastic = np.zeros((n, 2), bool)
    sign = np.ones((n, 2))
    for iteration in range(1, max_iterations + 1):
        rhs = load.copy()
        rhs[::2] -= nodal(np.where(plastic, sign * cap, 0.0))
        rhs[fixed] = 0.0
        a = tangent(plastic)
        try:
            x_new = banded.solve(a, rhs)
        except banded.SingularMatrix:
            raise failure from None
        if not np.isfinite(x_new).all() or np.abs(x_new[::2]).max() > model.top - model.toe:
            raise failure
        u = at_ends(x_new[::2])
        new_plastic = ks * np.abs(u) > cap
        new_sign = np.where(u < 0, -1.0, 1.0)
        if (new_plastic == plastic).all() and (new_sign == sign)[plastic].all():
            x = x_new
            break
        # Demping: halveer de stap als de potentiele energie toeneemt.
        if iteration > 1:
            e0, step = energy(x), x_new - x
            for factor in 0.5 ** np.arange(12):
                if energy(x + factor * step) <= e0 + 1e-12 * abs(e0):
                    x_new = x + factor * step
                    break
            u = at_ends(x_new[::2])
            new_plastic = ks * np.abs(u) > cap
            new_sign = np.where(u < 0, -1.0, 1.0)
        x, plastic, sign = x_new, new_plastic, new_sign
    else:
        raise failure

    warnings = []
    if model.normal_force > 0 and not banded.is_positive_definite(a):
        warnings.append(
            "KNIK: de normaalkracht is groter dan de kniklast van (een deel van) de paal. "
            "De berekende verplaatsingen en momenten hebben daar geen fysische betekenis.")

    u = at_ends(x[::2])
    soil = np.clip(ks * u, -cap, cap)
    q = np.einsum("eij,ej->ei", ke, np.column_stack([x[first + i] for i in range(4)]))

    # Steunpuntreacties en controle van het horizontale evenwicht.
    residual = multiply(x) - load
    residual[::2] += nodal(soil)
    reactions, support_sum = [], 0.0
    for s in model.rigid_supports:
        d = dof(s.level)
        reactions.append(SupportReaction(
            level=s.level, force=float(residual[d]) if s.translation else 0.0,
            moment=float(residual[d + 1]) if s.rotation else 0.0))
    for s in model.spring_supports:
        d = dof(s.level)
        reactions.append(SupportReaction(level=s.level, force=float(-s.translation * x[d]),
                                         moment=float(-s.rotation * x[d + 1])))
    free = np.setdiff1d(np.arange(0, ndof, 2), fixed)
    scale = np.abs(load[::2]).sum() + np.abs(soil).sum()
    if abs(residual[free].sum()) > 1e-3 * scale + 1e-9:
        raise NumericalError(
            "Horizontaal evenwicht klopt niet door afrondfouten (zeer stijve paal met "
            "kleine elementen). Kies een grotere element_size.")

    shear = -q[:, 0]
    moment = np.column_stack([q[:, 1], -q[:, 3]])
    utilisation = [np.abs(moment[e]).max() / s.max_moment
                   for e, s in enumerate(sections) if s.max_moment]
    if utilisation and max(utilisation) > 1:
        warnings.append("Het toelaatbare moment van de paal wordt overschreden.")

    displacement, pressure = u.ravel(), np.clip(k * u, -p_max, p_max)
    mobilisation = np.divide(np.abs(pressure), p_max, out=np.zeros_like(p_max), where=p_max > 0)
    shear = np.column_stack([shear - soil[:, 0], shear + soil[:, 1]])
    return Result(
        max_displacement=_extreme(displacement),
        max_moment=_extreme(moment),
        max_shear=_extreme(shear),
        moment_utilisation=float(max(utilisation)) if utilisation else None,
        warnings=warnings,
        reactions=reactions,
        level=ends.ravel().tolist(),
        displacement=displacement.tolist(),
        moment=moment.ravel().tolist(),
        shear=shear.ravel().tolist(),
        soil_pressure=pressure.ravel().tolist(),
        max_pressure=p_max.ravel().tolist(),
        mobilisation=mobilisation.ravel().tolist(),
        plastic=(plastic & (layer >= 0)[:, None]).ravel().tolist(),
        iterations=iteration,
    )
