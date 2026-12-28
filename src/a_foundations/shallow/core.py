# SPDX-License-Identifier: AGPL-3.0-or-later
"""Bearing capacity of shallow foundations according to NEN 9997-1, 6.5.

[BM] = derived from the benchmarks of D-Foundations, [VAL] = still to be validated with the standard.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, replace
from math import atan, atan2, degrees, exp, hypot, pi, radians, sin, sqrt, tan
from typing import NamedTuple

from .models import (
    BearingCapacity,
    Check,
    CheckType,
    CircularFooting,
    Layer,
    LayerShare,
    Load,
    Result,
    ShallowFoundationModel,
    SlidingCapacity,
    SlopeMethod,
    SlopeStatus,
    StripFooting,
)

logger = logging.getLogger("a_foundations.shallow")

GAMMA_PHI, GAMMA_C, GAMMA_GAMMA = 1.15, 1.6, 1.1
GAMMA_CU = 1.35                 # [VAL] table A.4a; the default of D-Foundations is 1.40
GAMMA_WATER = 10.0
LOAD_SPREAD = tan(radians(8))   # punching [BM] [VAL]; CROW mentions 6 degrees for undrained
PUNCHING_DIFFERENCE = 6.0       # degrees
GAP_FACTOR = 0.4                # undrained sliding, NEN-EN 1997-1 6.5.3 (12) [VAL]
GAMMA_FAVOURABLE = 0.9          # on the soil weight for sliding (table A.3, permanent favourable)

# phi'k, ae/b' at H/V = 0 and 1, ze/b' at H/V = 0 and 1 (figure 6.b)
INFLUENCE = ((5, 1.25, 0.65, 0.77, 0.41), (10, 1.57, 0.77, 0.88, 0.44), (15, 1.99, 0.92, 1.00, 0.47),
             (20, 2.53, 1.10, 1.16, 0.50), (25, 3.27, 1.33, 1.35, 0.54), (30, 4.29, 1.62, 1.59, 0.59),
             (35, 5.77, 2.01, 1.90, 0.65), (40, 8.01, 2.53, 2.33, 0.73), (45, 11.61, 3.27, 2.95, 0.84))
# undrained; the width is the line of ae extrapolated to phi' = 0 [VAL]
INFLUENCE_UNDRAINED = (1.00, 0.56, 0.70, 0.40)


@dataclass(frozen=True)
class Plane:
    """A plane to check: the bottom of the foundation or the fictitious plane on a deeper layer."""
    level: float
    B: float                    # sizes; a circle as a square with equal area
    L: float
    strip: bool
    V: float
    H_b: float
    H_l: float
    e_b: float
    e_l: float
    overburden_factor: float       # on the weight next to the plane
    berm: float
    large_eccentricity: bool = False   # also a slip surface below the foundation

    @property
    def H(self) -> float:
        return hypot(self.H_b, self.H_l)

    @property
    def effective(self) -> tuple[float, float, float, float]:
        """b', l', H in the direction of b' and of l', with b' <= l'."""
        b = self.B - 2 * abs(self.e_b)
        l = 1.0 if self.strip else self.L - 2 * abs(self.e_l)
        if b <= 0 or l <= 0:
            raise ValueError("the resultant of the load is outside the foundation")
        if l < b and not self.strip:       # D-Foundations does not swap here
            return l, b, abs(self.H_l), abs(self.H_b)
        return b, l, abs(self.H_b), abs(self.H_l)


class Part(NamedTuple):
    top: float
    bottom: float
    layer: Layer
    wet: bool

    def gamma(self, factor: float = 1.0) -> float:
        """Effective unit weight; the factor applies to the soil only, not to the water."""
        return self.layer.soil.gamma_sat / factor - GAMMA_WATER if self.wet else self.layer.soil.gamma_dry / factor


def _parts(model: ShallowFoundationModel, top: float, bottom: float) -> list[Part]:
    """Layers between two levels, split at the groundwater level."""
    parts = []
    tops = [lay.top for lay in model.layers] + [float("-inf")]
    for lay, a, b in zip(model.layers, tops, tops[1:]):
        for hi, lo, wet in ((a, max(b, model.water_level), False), (min(a, model.water_level), b, True)):
            hi, lo = min(hi, top), max(lo, bottom)
            if hi - lo > 1e-9:
                parts.append(Part(hi, lo, lay, wet))
    return parts


def _phi_d(phi: float) -> float:
    return degrees(atan(tan(radians(phi)) / GAMMA_PHI))


# ------------------------------------------------------------------- influence depth and width
def _influence(phi: float, ratio: float) -> tuple[float, float]:
    """(ae/b', ze/b') at phi'k and H/V, linearly interpolated."""
    phi = max(phi, INFLUENCE[0][0])
    i = next(i for i, row in enumerate(INFLUENCE[1:]) if phi <= row[0])
    lo, hi = INFLUENCE[i], INFLUENCE[i + 1]
    f = (phi - lo[0]) / (hi[0] - lo[0])
    return _hv([a + f * (b - a) for a, b in zip(lo[1:], hi[1:])], ratio)


def _hv(row, ratio: float) -> tuple[float, float]:
    r = min(ratio, 1.0)
    return row[0] + r * (row[1] - row[0]), row[2] + r * (row[3] - row[2])


def _average(parts: list[Part], lower_edge: float, value) -> float:
    """Average, weighted with layer thickness and distance to the influence depth."""
    weights = [(d.top - d.bottom) * ((d.top + d.bottom) / 2 - lower_edge) for d in parts]
    return sum(w * value(d) for w, d in zip(weights, parts)) / sum(weights)


def influence_drained(model: ShallowFoundationModel, plane: Plane) -> tuple[float, float]:
    """(ae, ze) in m. H/V only counts H in the direction of b' [BM]."""
    b, _, h_b, _ = plane.effective
    ze = 1.5 * b
    for i in range(200):
        bottom = plane.level - ze
        phi = _average(_parts(model, plane.level, bottom), bottom, lambda d: d.layer.soil.phi)
        ae, new = (x * b for x in _influence(phi, h_b / plane.V))
        if abs(new - ze) < 1e-9:
            break
        ze = new if i < 50 else (new + ze) / 2      # damping if layers make the step oscillate
    return ae, ze


# ------------------------------------------------------------------------------- bearing capacity
def _slope_cases(model: ShallowFoundationModel, plane: Plane, ae: float, overburden: float, phi_d: float | None):
    """[(tan beta, overburden, method, status)]; tan beta = 0 is no reduction."""
    slope = model.slope
    if slope is None:
        return [(0.0, overburden, None, SlopeStatus.NO_SLOPE)]
    if plane.berm >= ae:
        return [(0.0, overburden, None, SlopeStatus.OUTSIDE_INFLUENCE)]
    toe = model.ground_level - slope.height
    if plane.level <= toe + 1e-9:                  # below the toe: no reduction, lower ground level
        return [(0.0, _overburden(model, plane, toe), None, SlopeStatus.BELOW_TOE)]
    if phi_d is not None and degrees(atan(slope.height / slope.length)) <= phi_d / 2:
        return [(0.0, overburden, None, SlopeStatus.GENTLE)]
    horizontal = max(plane.berm, 0.0) + slope.length
    limit = 45.0 if phi_d is None else phi_d
    valid, steep = [], []
    for method in dict.fromkeys(slope.methods):
        if method is SlopeMethod.GROUND_LEVEL:
            t, q = slope.height / horizontal, overburden
        else:                                       # [VAL]
            t, q = (plane.level - toe) / horizontal, 0.0
        if degrees(atan(t)) < limit:
            valid.append((t, q, method, SlopeStatus.REDUCTION))
        else:
            steep.append((t, q, method, SlopeStatus.TOO_STEEP))
    if valid:
        return valid
    logger.warning(
        "slope too steep for the soil at %.2f m: design angle %.1f degrees, at most phi'd = %.1f degrees. The "
        "slope factors do not apply; the bearing capacity is only indicative and the overall stability "
        "probably governs", plane.level, degrees(atan(min(t for t, *_ in steep))), limit)
    return steep


def _overburden(model: ShallowFoundationModel, plane: Plane, ground_level: float) -> float:
    return sum((d.top - d.bottom) * d.gamma(plane.overburden_factor)
               for d in _parts(model, ground_level, plane.level))


def bearing_capacity_drained(model: ShallowFoundationModel, plane: Plane) -> BearingCapacity:
    b, l, h_b, h_l = plane.effective
    area = b * l
    ae, ze = influence_drained(model, plane)
    bottom = plane.level - ze
    parts = _parts(model, plane.level, bottom)
    phi_rep = _average(parts, bottom, lambda d: d.layer.soil.phi)
    c_rep = _average(parts, bottom, lambda d: d.layer.soil.cohesion)
    phi = _average(parts, bottom, lambda d: _phi_d(d.layer.soil.phi))
    c = _average(parts, bottom, lambda d: d.layer.soil.cohesion / GAMMA_C)
    gamma = _average(parts, bottom, lambda d: d.gamma(GAMMA_GAMMA))

    t = tan(radians(phi))
    nq = exp(pi * t) * tan(pi / 4 + radians(phi) / 2) ** 2
    nc, ng = (nq - 1) / t, 2 * (nq - 1) * t
    shape = 0.0 if plane.strip else b / l
    sq, sg = 1 + shape * sin(radians(phi)), 1 - 0.3 * shape
    sc = (sq * nq - 1) / (nq - 1)

    # inclination of the load: parallel to b', to l' and by angle in between [BM]
    x = plane.H / (plane.V + area * c / t)
    i_l = max(0.0, 1 - x)
    iq_b, ig_b = max(0.0, 1 - 0.7 * x) ** 3, i_l ** 3
    # parallel to l': fully from l'/b' = 2; a strip counts as long (D-Foundations: 1)
    f = 1.0 if plane.strip else min(l / b - 1, 1.0)
    iq_l, ig_l = iq_b + f * (i_l - iq_b), ig_b + f * (i_l - ig_b)
    angle = degrees(atan2(h_b, h_l)) / 90
    iq, ig = iq_l + angle * (iq_b - iq_l), ig_l + angle * (ig_b - ig_l)
    ic = max(0.0, (iq * nq - 1) / (nq - 1))

    best = None
    for tb, q, method, situation in _slope_cases(
            model, plane, ae, _overburden(model, plane, model.ground_level), phi):
        slope = (max(0.0, (nq * exp(-0.0349 * degrees(atan(tb)) * t) - 1) / (nq - 1)),
                 max(0.0, 1 - tb) ** 1.9, max(0.0, 1 - 0.5 * tb) ** 6)
        terms = (c * nc * sc * ic * slope[0], q * nq * sq * iq * slope[1],
                 0.5 * gamma * b * ng * sg * ig * slope[2])
        if best is None or sum(terms) > sum(best[0]):
            best = terms, q, method, situation, slope, tb
    stresses, q, method, situation, slope, tb = best
    r = BearingCapacity(
        resistance=max(0.0, area * sum(stresses)), **_plane_values(plane), h_over_v=h_b / plane.V, influence_depth=ze,
        influence_width=ae, layers=_shares(parts, bottom), phi_rep=phi_rep, phi=phi, cohesion_rep=c_rep,
        cohesion=c, gamma=gamma, overburden=q, bearing_factors=(nc, nq, ng), shape_factors=(sc, sq, sg),
        inclination_factors=(ic, iq, ig), slope_factors=slope, slope_status=situation, slope_method=method,
        slope_angle=degrees(atan(tb)) if tb else None, stress_terms=stresses)
    return _lowest_slip_surface(plane, r, (c * nc * sc, 0.0, 0.5 * gamma * b * ng * sg))


def _plane_values(plane: Plane) -> dict[str, float]:
    """Sizes and load of a plane, for the output."""
    b, l, *_ = plane.effective
    return dict(B=plane.B, L=plane.L, V=plane.V, H_b=plane.H_b, H_l=plane.H_l, e_b=plane.e_b, e_l=plane.e_l,
                b_eff=b, l_eff=l)


def _shares(parts: list[Part], lower_edge: float) -> list[LayerShare]:
    weights = [(d.top - d.bottom) * ((d.top + d.bottom) / 2 - lower_edge) for d in parts]
    return [LayerShare(soil=d.layer.soil.name, top=d.top, bottom=d.bottom, weight=w / sum(weights))
            for d, w in zip(parts, weights)]


def _lowest_slip_surface(plane: Plane, r: BearingCapacity, stress_terms: tuple[float, float, float]) -> BearingCapacity:
    """If e > 1/3 B the slip surface below the foundation also counts: without overburden and with i = 1.

    Shape factors and average strength are those of the normal slip surface, the slope is ignored [VAL].
    """
    below = r.b_eff * r.l_eff * sum(stress_terms)
    if not plane.large_eccentricity or below >= r.resistance:
        return r
    return r.replace(resistance=below, overburden=0.0, slope_factors=(1.0, 1.0, 1.0), slope_method=None,
                     slope_angle=None, inclination_factors=(1.0, 1.0, 1.0), stress_terms=stress_terms,
                     slip_below_foundation=True)


def bearing_capacity_undrained(model: ShallowFoundationModel, plane: Plane) -> BearingCapacity:
    """With the lowest cu within the influence depth; layers without cu are ignored."""
    b, l, h_b, _ = plane.effective
    area = b * l
    ae, ze = (x * b for x in _hv(INFLUENCE_UNDRAINED, h_b / plane.V))
    parts = _parts(model, plane.level, plane.level - ze)
    values = [d.layer.soil.cu for d in parts if d.layer.soil.cu]
    if not values:
        raise ValueError("no layer with cu within the influence depth")
    cu = min(values) / GAMMA_CU
    sc = 1.0 if plane.strip else 1 + 0.2 * b / l
    ic = 0.5 * (1 + sqrt(max(0.0, 1 - plane.H / (area * cu))))
    best = None
    for tb, q, method, situation in _slope_cases(
            model, plane, ae, _overburden(model, plane, model.ground_level), None):
        slope = max(0.0, 1 - 0.4 * tb), max(0.0, 1 - tb) ** 1.9, 1.0
        stresses = (pi + 2) * cu * sc * ic * slope[0], q * slope[1], 0.0
        if best is None or sum(stresses) > sum(best[0]):
            best = stresses, q, method, situation, slope, tb
    stresses, q, method, situation, slope, tb = best
    r = BearingCapacity(
        resistance=area * sum(stresses), **_plane_values(plane), h_over_v=h_b / plane.V, influence_depth=ze,
        influence_width=ae, layers=_shares(parts, plane.level - ze), cu_rep=min(values), cu=cu, overburden=q,
        bearing_factors=(pi + 2, 1.0, 0.0), shape_factors=(sc, 1.0, 1.0),
        inclination_factors=(ic, 1.0, 1.0), slope_factors=slope, slope_status=situation, slope_method=method,
        slope_angle=degrees(atan(tb)) if tb else None, stress_terms=stresses)
    return _lowest_slip_surface(plane, r, ((pi + 2) * cu * sc, 0.0, 0.0))


# --------------------------------------------------------------------------------- planes
def foundation_plane(model: ShallowFoundationModel, load: Load) -> Plane:
    f = model.foundation
    if isinstance(f, StripFooting):
        B, L = f.width, 1.0
    elif isinstance(f, CircularFooting):
        B = L = sqrt(pi) / 2 * f.diameter
    else:
        B, L = f.width, f.length
    e_b, e_l = load.M_b / load.V, load.M_l / load.V
    if isinstance(f, CircularFooting):
        large = hypot(e_b, e_l) > 0.3 * f.diameter          # 0.6 times the radius
    else:
        large = abs(e_b) > B / 3 or abs(e_l) > L / 3
    return Plane(level=model.foundation_level, B=B, L=L, strip=isinstance(f, StripFooting), V=load.V,
                 H_b=load.H_b, H_l=load.H_l, e_b=e_b, e_l=e_l, large_eccentricity=large,
                 overburden_factor=GAMMA_GAMMA, berm=model.slope.berm if model.slope else 0.0)


def fictitious_plane(model: ShallowFoundationModel, plane: Plane, level: float, soil_factor: float = 1.0) -> Plane:
    """Plane on a deeper layer, with load spread and `soil_factor` times the weight of the soil in between [BM]."""
    h = plane.level - level
    spread = 2 * h * LOAD_SPREAD
    if isinstance(model.foundation, CircularFooting):
        B = L = sqrt(pi) / 2 * (model.foundation.diameter + spread)
    else:
        B, L = plane.B + spread, 1.0 if plane.strip else plane.L + spread
    a1, a2 = plane.B * plane.L, B * L
    weight = soil_factor * (a1 + a2 + sqrt(a1 * a2)) / 3 * sum(
        (d.top - d.bottom) * d.gamma() for d in _parts(model, plane.level, level))
    V = plane.V + weight
    return replace(plane, level=level, B=B, L=L, V=V, e_b=plane.e_b + plane.H_b * h / V,
                   e_l=0.0 if plane.strip else plane.e_l + plane.H_l * h / V, overburden_factor=1.0,
                   large_eccentricity=False,
                   berm=plane.berm - h * LOAD_SPREAD)


def _punching_levels(model: ShallowFoundationModel, plane: Plane, ze: float) -> tuple[list[float], list[float]]:
    """Layer boundaries within the influence depth where punching matters: drained, undrained."""
    drained, undrained = [], []
    layers = [d.layer for d in _parts(model, plane.level, plane.level - ze) if d.top == d.layer.top
              or d.top == plane.level]
    for i, lower in enumerate(layers[1:], start=1):
        if max(lay.soil.phi for lay in layers[:i]) - lower.soil.phi > PUNCHING_DIFFERENCE:
            drained.append(lower.top)
        if lower.soil.cu and not layers[i - 1].soil.cu:
            undrained.append(lower.top)
    return drained, undrained


# ---------------------------------------------------------------------------------- checks
def _check(kind: CheckType, level: float, load: float, resistance: float,
           bearing_capacity: BearingCapacity | None = None, sliding_capacity: SlidingCapacity | None = None) -> Check:
    return Check(kind=kind, level=level, load=load, resistance=resistance,
                 bearing_capacity=bearing_capacity, sliding_capacity=sliding_capacity,
                 unity_check=load / resistance if resistance > 0 else None)


def _gap(model: ShallowFoundationModel, plane: Plane) -> bool:
    """The 0.4 rule only applies between foundation and soil, not on a deeper layer."""
    return model.gap_possible and plane.level == model.foundation_level


def _sliding(model: ShallowFoundationModel, plane: Plane, drained: bool, undrained: bool) -> list[Check]:
    if not plane.H:
        return []
    soil = _parts(model, plane.level, plane.level - 1e-3)[0].layer.soil
    b, l, *_ = plane.effective
    shared = dict(soil=soil.name, V=plane.V, H_b=plane.H_b, H_l=plane.H_l, b_eff=b, l_eff=l)
    checks = []
    if drained:
        phi = _phi_d(soil.phi)
        delta = phi if model.foundation.cast_in_situ else 2 / 3 * phi
        checks.append(_check(
            CheckType.SLIDING_DRAINED, plane.level, plane.H, plane.V * tan(radians(delta)),
            sliding_capacity=SlidingCapacity(**shared, phi_rep=soil.phi, phi=phi, delta=delta)))
    if undrained and soil.cu:
        cu = soil.cu / GAMMA_CU
        resistance, limit = b * l * cu, GAP_FACTOR * plane.V
        limited = _gap(model, plane) and limit < resistance
        checks.append(_check(
            CheckType.SLIDING_UNDRAINED, plane.level, plane.H, limit if limited else resistance,
            sliding_capacity=SlidingCapacity(**shared, cu_rep=soil.cu, cu=cu, limited=limited)))
    return checks


def check(model: ShallowFoundationModel, load: Load) -> Result:
    """All checks for one load combination."""
    S = CheckType
    base = foundation_plane(model, load)
    r = bearing_capacity_drained(model, base)
    checks = [_check(S.BEARING_DRAINED, base.level, base.V, r.resistance, r)]
    cohesive = bool(_parts(model, base.level, base.level - 1e-3)[0].layer.soil.cu)
    if cohesive:
        u = bearing_capacity_undrained(model, base)
        checks.append(_check(S.BEARING_UNDRAINED, base.level, base.V, u.resistance, u))
    checks += _sliding(model, base, True, cohesive)

    drained, undrained = _punching_levels(model, base, r.influence_depth)
    for level in sorted({*drained, *undrained}, reverse=True):
        plane = fictitious_plane(model, base, level)
        for kind, levels, capacity in (
                (S.PUNCHING_DRAINED, drained, bearing_capacity_drained),
                (S.PUNCHING_UNDRAINED, undrained, bearing_capacity_undrained)):
            if level in levels:
                p = capacity(model, plane)
                checks.append(_check(kind, level, plane.V, p.resistance, p))
        light = fictitious_plane(model, base, level, GAMMA_FAVOURABLE)
        checks += _sliding(model, light, level in drained, level in undrained)

    messages = _messages(model, base, r)
    for level in sorted({t.level for t in checks if t.bearing_capacity and
                         t.bearing_capacity.slope_status is SlopeStatus.TOO_STEEP}, reverse=True):
        messages.append(f"het talud is te steil voor de grond op {level:.2f} m: draagkracht is indicatief")
    return Result(load=load.name, checks=checks, large_eccentricity=base.large_eccentricity,
                  messages=messages)


def _messages(model: ShallowFoundationModel, base: Plane, r: BearingCapacity) -> list[str]:
    """Remarks shown to the user, therefore in Dutch."""
    out = []
    if base.large_eccentricity:
        out.append("de excentriciteit is groter dan 1/3 van de maat: controleer de belastingen en de "
                   "uitvoeringstoleranties van de rand. De aannames voor het glijvlak onder de fundering "
                   "zijn nog niet gevalideerd met de norm")
    layer = _parts(model, base.level, base.level - 1e-3)[0].layer
    if base.H and layer.soil.cu and _gap(model, base):
        b, l, *_ = base.effective
        if GAP_FACTOR * base.V < b * l * layer.soil.cu / GAMMA_CU:
            out.append("ongedraineerd schuiven is begrensd op 0,4 Vd, omdat er een spleet kan ontstaan "
                       "(gap_possible). De toepassing hiervan is nog niet gevalideerd met de norm")
    layers = list(dict.fromkeys(
        d.layer for d in _parts(model, base.level, base.level - r.influence_depth)))
    for upper in layers:
        i = model.layers.index(upper)
        if upper.soil.cu and i + 1 < len(model.layers) and not model.layers[i + 1].soil.cu:
            out.append(f"cohesieve laag vanaf {upper.top:.2f} m op een stijvere laag: "
                       "squeezing is mogelijk en wordt niet getoetst")
    if model.ground_level - model.foundation_level > 2 * min(base.B, base.L if not base.strip else base.B):
        out.append("de dekking is dikker dan 2 keer de breedte en telt hier volledig mee")
    if model.slope and degrees(atan(model.slope.height / model.slope.length)) > (r.phi or 0) / 2:
        out.append("het talud is steiler dan phi'd/2: toets de totale stabiliteit apart")
    return out
