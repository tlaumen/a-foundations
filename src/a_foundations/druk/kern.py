# SPDX-License-Identifier: AGPL-3.0-or-later
"""Draagkracht van drukpalen op een vast puntniveau (NEN 9997-1, methode Koppejan).

Onafhankelijke nabouw van de basis van het model "Bearing Piles (EC7-NL)" van
D-Foundations, optie "Bearing capacity at fixed pile tip levels".
Eenheden: niveaus en maten in m (niveaus t.o.v. referentie, omlaag negatief),
qc in MPa, spanningen in kPa, krachten in kN.

Regels die niet rechtstreeks uit de norm zijn overgenomen maar uit de benchmarks
van GEOLib zijn afgeleid, zijn gemarkeerd met [BM].
"""
from __future__ import annotations

import bisect
import math
from collections import deque

from .modellen import (
    QB_MAX,
    QCZA_HIGH,
    QCZA_LOW,
    DepthRule,
    ExcavationMethod,
    GenericPile,
    Install,
    Layer,
    Options,
    Order,
    PileClass,
    Profile,
    Result,
    Shape,
    Soil,
    TipResult,
)
from .palen import BasisPaal

GAMMA_W = 10.0      # kN/m3; benchmarks sluiten met 10, niet met 9,81 [BM]
OPEN_PIPE_WALL_FACTOR = 0.61   # reductie puntspanning buiswand, niet-pluggend [BM]

# groepen paalklassen met een eigen rekenregel
_BORED = (PileClass.AVEGAARPAAL, PileClass.BOORPAAL_STEUNVLOEISTOF,
          PileClass.BOORPAAL_BLIJVENDE_CASING)
_TIMBER = (PileClass.HOUTEN_PAAL_RECHT, PileClass.HOUTEN_PAAL_TAPS)
_PREFAB_OR_STEEL = (PileClass.PREFAB_HEIPAAL, PileClass.STALEN_BUISPAAL_MET_PUNT,
                    PileClass.OPEN_STALEN_BUISPAAL, PileClass.STALEN_PROFIEL)


def _generic(pile: BasisPaal | GenericPile) -> GenericPile:
    return pile if isinstance(pile, GenericPile) else pile.to_generic()


def alpha_s_cohesive(soil: Soil, qc: float) -> float:
    """alfa_s voor klei, leem en veen (tabel 7.d). Klei loopt van 0,02 naar 0,03."""
    if soil is Soil.PEAT:
        return 0.0
    if soil is Soil.LOAM:
        return 0.025
    return min(0.03, max(0.02, 0.02 * (qc - 1.0)))


# ------------------------------------------------------------------------- hulpfuncties
def _nodes(prof: Profile, top: float, bottom: float, extra=()) -> list[float]:
    """Niveaus tussen top en bottom (aflopend) inclusief laaggrenzen en meetpunten."""
    pts = {top, bottom}
    for z in (*prof.z, *(l.top for l in prof.layers), *extra):
        if bottom < z < top:
            pts.add(z)
    return sorted(pts, reverse=True)


def qc_raw(prof: Profile, z: float) -> float:
    zs, q = prof.z, prof.qc
    if z >= zs[0]:
        return q[0]
    if z < zs[-1]:
        raise ValueError(f"{prof.name}: sondering stopt op {zs[-1]} m, waarde nodig op {z:.2f} m")
    i = bisect.bisect_left(zs, -z, key=lambda v: -v)
    t = (zs[i - 1] - z) / (zs[i - 1] - zs[i])
    return q[i - 1] + t * (q[i] - q[i - 1])


def _edge_share(distance: float | None, depth: float) -> float:
    """Aandeel van een halfoneindige ontlasting op `distance` binnen de rand (Boussinesq)."""
    if distance is None:
        return 1.0
    a = math.atan2(distance, depth)
    return 0.5 + (a + math.sin(a) * math.cos(a)) / math.pi


def excavated_stress(prof: Profile, z: float) -> float:
    """Verticale effectieve spanning na ontgraven, voor de reductie van qc [kPa]."""
    before = effective_stress(prof, z, before_excavation=True)
    if prof.excavation_method is ExcavationMethod.SAFE:
        return effective_stress(prof, z)
    depth = prof.surface - z
    share = 1.0 if depth <= 0 else (_edge_share(prof.edge_distance, depth)
                                    + _edge_share(prof.far_edge_distance, depth) - 1)
    return before - share * effective_stress(prof, prof.surface, before_excavation=True)


def excavation_exponent(prof: Profile, pile: GenericPile) -> float:
    """Exponent n in qc;exc = qc (sigma'v;na / sigma'v;voor)^n voor zand en grind [BM].

    0,5 bij trillende installatie na ontgraven, 0,25 als de paal trillingsarm is of al
    voor het ontgraven stond, 0 als de sondering pas na het ontgraven is gemaakt.
    """
    if prof.excavation_level is None or not prof.excavation_reduction or \
            prof.excavation_level >= prof.layers[0].top:
        return 0.0
    if prof.order is Order.CPT_EXCAVATION_INSTALL:
        return 0.5 if pile.vibrating else 0.25
    if prof.order in (Order.INSTALL_CPT_EXCAVATION, Order.CPT_INSTALL_EXCAVATION):
        return 0.25
    return 0.0


def _segments(prof: Profile, pile: GenericPile, top: float, bottom: float, extra=()):
    """Lineaire stukken (z1, z2, qc1, qc2, laag) na laag-, OCR- en ontgravingsreductie."""
    n = excavation_exponent(prof, pile)
    ocr_f = ocr_factor(prof, pile)
    if n:
        step = 0.1
        extra = [*extra, *(prof.surface - i * step
                           for i in range(1, int((prof.surface - bottom) / step) + 1))]
    ratio = {}

    def f_exc(z):
        if z not in ratio:
            before = effective_stress(prof, z, before_excavation=True)
            after = excavated_stress(prof, z)
            ratio[z] = min(1.0, max(0.0, after / before)) ** n if before > 0 else 0.0
        return ratio[z]

    nodes = _nodes(prof, top, bottom, extra)
    i = 0
    for z1, z2 in zip(nodes, nodes[1:]):
        while i + 1 < len(prof.layers) and prof.layers[i + 1].top >= (z1 + z2) / 2:
            i += 1
        lay = prof.layers[i]
        f1 = f2 = 1 - lay.qc_reduction / 100
        if lay.soil in (Soil.SAND, Soil.GRAVEL):
            f1, f2 = f1 * ocr_f, f2 * ocr_f
            if n:
                f1, f2 = f1 * f_exc(z1), f2 * f_exc(z2)
        yield z1, z2, f1 * qc_raw(prof, z1), f2 * qc_raw(prof, z2), lay


def effective_stress(prof: Profile, z: float, surcharge: float = 0.0,
                     before_excavation: bool = False) -> float:
    """Verticale effectieve spanning [kPa] bij hydrostatische waterspanning."""
    surface = prof.layers[0].top if before_excavation else prof.surface
    s, tops = surcharge, [min(l.top, surface) for l in prof.layers]
    for i, lay in enumerate(prof.layers):
        hi, lo = tops[i], max(z, tops[i + 1] if i + 1 < len(tops) else -1e9)
        if hi <= lo:
            continue
        dry = max(0.0, hi - max(lo, prof.phreatic))
        s += dry * lay.gamma_dry + (hi - lo - dry) * (lay.gamma_sat - GAMMA_W)
    return s


# ---------------------------------------------------------------------------- Koppejan
def _running_min(segs, start: float):
    """Oppervlak onder de (voortschrijdende) minimumlijn en de eindwaarde."""
    area, m = 0.0, start
    for h, qa, qb in segs:
        if min(qa, qb) >= m:
            area += m * h
        elif qa >= m:                       # lijn duikt onder het minimum
            t = (qa - m) / (qa - qb)
            area += m * t * h + (m + qb) / 2 * (1 - t) * h
            m = qb
        else:                               # sprong omlaag aan het begin
            m = qa
            if qb < m:
                area += (qa + qb) / 2 * h
                m = qb
            else:
                area += m * h
    return area, m


GRID = 0.02     # m; hulpraster van D-Foundations vanaf maaiveld [BM]


def _candidate_depths(prof: Profile, tip: float, d: float) -> list[float]:
    """Dieptes onder de punt die D-Foundations beoordeelt [BM].

    Alle meetpunten en 2 cm-rasterpunten dieper dan 0,7D en ondieper dan 4D, plus 4D zelf.
    """
    lo, hi, ground = 0.7 * d, 4 * d, prof.layers[0].top
    k = math.floor((ground - tip) / GRID)
    grid = (round(ground - GRID * i, 6) for i in range(k, k + int(hi / GRID) + 3))
    depths = {round(tip - z, 6) for z in (*prof.z, *grid) if lo + 1e-6 < tip - z < hi - 1e-6}
    return [h for h in sorted(depths | {hi}) if tip - h >= prof.z[-1] - 1e-9]


def tip_resistance(prof: Profile, pile: BasisPaal | GenericPile, tip: float, qb_max: float = QB_MAX,
                   rule: DepthRule = DepthRule.DFOUNDATIONS) -> TipResult:
    """Maximale puntspanning volgens Koppejan (0,7D-4D onder, 8D boven de punt)."""
    pile = _generic(pile)
    d = pile.d_eq
    beta, s, ap = pile.tip_beta(), pile.tip_shape_factor(), pile.alpha_tip
    if prof.order is Order.CPT_BEFORE_AND_AFTER_INSTALL and pile.alpha_p is None and \
            pile.pile_class in _BORED:
        ap = 1.0
    depths = _candidate_depths(prof, tip, d)
    if not depths:
        raise ValueError(f"{prof.name}: sondering reikt niet tot 0,7 D onder {tip} m")
    up = [(z1 - z2, q2, q1) for z1, z2, q1, q2, _ in
          _segments(prof, pile, min(tip + 8 * d, prof.surface), tip)][::-1]
    down = [(z1 - z2, a, b) for z1, z2, a, b, _ in
            _segments(prof, pile, tip, tip - depths[-1], [tip - h for h in depths])]

    def result(h, q1, q2, last):
        q3 = _running_min(up, last)[0] / (8 * d)
        if pile.qc3_reduction is not None:
            q3 *= 1 - pile.qc3_reduction / 100
        qb = min(0.5 * ap * beta * s * ((q1 + q2) / 2 + q3), qb_max)
        return TipResult(qb=qb, qc1=q1, qc2=q2, qc3=q3, depth=h / d, beta=beta)

    best, best_key = None, math.inf
    i = 0
    depth = area1 = 0.0
    for h in depths:
        while i < len(down) and depth < h - 1e-9:
            hh, a, b = down[i]
            area1 += hh * (a + b) / 2
            depth += hh
            i += 1
        back = [(hh, b, a) for hh, a, b in reversed(down[:i])]
        area2, last = _running_min(back, back[0][1])
        q1, q2 = area1 / h, area2 / h
        if rule is DepthRule.TRUE_MINIMUM:
            r = result(h, q1, q2, last)
            if r.qb < best_key:
                best, best_key = r, r.qb
        elif q1 + q2 < best_key:
            best, best_key = (h, q1, q2, last), q1 + q2
    return best if rule is DepthRule.TRUE_MINIMUM else result(*best)


def ocr_factor(prof: Profile, pile: GenericPile) -> float:
    """Reductie van qc in overgeconsolideerd zand/grind bij trillende installatie: sqrt(1/OCR)."""
    if pile.vibrating and prof.ocr > 1:
        return math.sqrt(1 / prof.ocr)
    return 1.0


# ----------------------------------------------------------------------- schachtwrijving
def grain_factor(pile: GenericPile, layer: Layer) -> float:
    """Reductie op qc;z;a in zand/grind naar korrelgrootte en installatiewijze [BM]."""
    gravel = layer.soil is Soil.GRAVEL
    if pile.pile_class in _TIMBER and pile.install is Install.VIBRATING:
        return 0.75 if gravel else 0.85
    if pile.pile_class in _PREFAB_OR_STEEL and pile.install is Install.VIBRATING:
        return 0.50 if gravel else 0.70
    if pile.install is Install.DRIVING:
        return 0.85 if gravel else (0.9 if layer.d50 > 0.6 else 1.0)
    return 1.0


def _qcza(prof, pile, top, bottom, low, high, extra=()):
    """Stukken (z1, z2, qc1, qc2, grens1, grens2, laag) voor qc;z;a, na korrelfactor.

    Bovengrens per niveau: `low` (12 MPa), of de hoogste waarde c <= `high` (15 MPa) waarvoor
    qc >= c geldt over minstens 1 m aaneengesloten rond dat niveau. Dat meter-traject mag
    buiten het kleeftraject doorlopen [BM].
    """
    hi, lo = min(prof.surface, top + 1.0), max(prof.z[-1], bottom - 1.0)
    own = _nodes(prof, hi, lo, extra)
    k = int((hi - lo) / 0.01)
    base = {round(z, 6) for z in (*own, top, bottom, *(hi - 0.01 * i for i in range(k + 1)))}
    more = {round(z + s, 6) for z in base for s in (1.0, -1.0)}
    segs = []
    for z1, z2, q1, q2, lay in _segments(prof, pile, hi, lo, sorted(base | more)):
        f = grain_factor(pile, lay) if lay.soil in (Soil.SAND, Soil.GRAVEL) else 1.0
        segs.append((z1, z2, q1 * f, q2 * f, lay))
    n = len(segs)
    seg_min = [min(q1, q2) for _, _, q1, q2, _ in segs]
    # minimum over elk venster van 1 m dat op stuk i begint
    window, stop, dq, j = [-math.inf] * n, [0] * n, deque(), 0
    for i in range(n):
        while j < n and segs[i][0] - (segs[j - 1][1] if j > i else segs[i][0]) < 1.0 - 1e-6:
            while dq and seg_min[dq[-1]] >= seg_min[j]:
                dq.pop()
            dq.append(j)
            j += 1
        while dq and dq[0] < i:
            dq.popleft()
        if segs[i][0] - segs[j - 1][1] >= 1.0 - 1e-6:
            window[i], stop[i] = seg_min[dq[0]], j
    # beste venster dat stuk i bevat
    dq, caps = deque(), []
    for i in range(n):
        while dq and window[dq[-1]] <= window[i]:
            dq.pop()
        dq.append(i)
        while dq and stop[dq[0]] <= i:
            dq.popleft()
        caps.append(max(low, min(high, window[dq[0]])) if dq else low)
    # op de knopen geldt de hoogste grens van beide aangrenzende stukken; daartussen lineair
    at = [caps[0], *(max(a, b) for a, b in zip(caps, caps[1:])), caps[-1]]
    for i, (z1, z2, q1, q2, lay) in enumerate(segs):
        if z1 <= top + 1e-9 and z2 >= bottom - 1e-9:
            yield z1, z2, q1, q2, at[i], at[i + 1], lay


def _capped_integral(q1, q2, h, cap1, cap2):
    """Integraal over h van het minimum van twee lineaire functies."""
    d1, d2 = q1 - cap1, q2 - cap2
    if d1 <= 0 and d2 <= 0:
        return (q1 + q2) / 2 * h
    if d1 >= 0 and d2 >= 0:
        return (cap1 + cap2) / 2 * h
    t = d1 / (d1 - d2)
    mid = q1 + t * (q2 - q1)
    return ((min(q1, cap1) + mid) * t + (mid + min(q2, cap2)) * (1 - t)) / 2 * h


def shaft_resistance(prof: Profile, pile: BasisPaal | GenericPile, tip: float, low: float = QCZA_LOW,
                     high: float = QCZA_HIGH) -> float:
    pile = _generic(pile)
    top = min(prof.top_positive, prof.surface)
    if top <= tip:
        return 0.0
    # verbrede prefab voet: alleen wrijving over de voethoogte
    if pile.pile_class is PileClass.PREFAB_HEIPAAL and \
            pile.shape in (Shape.ROUND_ENLARGED, Shape.RECTANGULAR_ENLARGED):
        top = min(top, tip + pile.base_height)
    extra = [tip + pile.base_height] if pile.base_height else []
    segs = list(_qcza(prof, pile, top, tip, low, high, extra))
    # klei: alfa_s volgt uit de gemiddelde qc van het laagdeel binnen het kleeftraject [BM]
    area, length = {}, {}
    for z1, z2, q1, q2, _, _, lay in segs:
        area[id(lay)] = area.get(id(lay), 0.0) + (z1 - z2) * (q1 + q2) / 2
        length[id(lay)] = length.get(id(lay), 0.0) + z1 - z2
    total = 0.0
    for z1, z2, q1, q2, cap1, cap2, lay in segs:
        h = z1 - z2
        if lay.soil in (Soil.SAND, Soil.GRAVEL):
            alpha = pile.alpha_shaft
        elif pile.alpha_s_clay is not None:
            alpha = pile.alpha_s_clay
        else:
            alpha = alpha_s_cohesive(lay.soil, area[id(lay)] / length[id(lay)])
        total += (pile.shaft_perimeter((z1 + z2) / 2 - tip) * alpha
                  * _capped_integral(q1, q2, h, cap1, cap2))
    return 1000 * total


# ---------------------------------------------------------------------- negatieve kleef
def _k0_tan_delta(prof: Profile, pile: GenericPile, layer: Layer) -> float:
    phi = math.radians(layer.phi)
    delta = phi if pile.is_ground_formed else 0.75 * phi
    return max(0.25, (1 - math.sin(phi)) * math.sqrt(max(prof.ocr, 1.0)) * math.tan(delta))


def negative_friction(prof: Profile, pile: BasisPaal | GenericPile, tip: float, surcharge: float = 0.0) -> float:
    """Karakteristieke negatieve kleef op een alleenstaande paal (7.3.2.2)."""
    pile = _generic(pile)
    top, bottom = prof.surface, max(prof.bottom_negative, tip)
    if bottom >= top:
        return 0.0
    extra = [prof.phreatic] + ([tip + pile.base_height] if pile.base_height else [])
    nodes = _nodes(prof, top, bottom, extra)
    length = top - bottom
    perimeter = friction = 0.0
    for z1, z2 in zip(nodes, nodes[1:]):
        zm, h = (z1 + z2) / 2, z1 - z2
        perimeter += pile.shaft_perimeter(zm - tip) * h / length
        lay = prof.layer_at(zm)
        friction += h * _k0_tan_delta(prof, pile, lay) * effective_stress(prof, zm, surcharge)
    if pile.adhesion is not None:       # kleeflaag: laagste van adhesie en grondwrijving [BM]
        friction = min(friction, pile.adhesion * length)
    # gemiddelde omtrek over de zone, ook bij tapse paal of verbrede voet [BM]
    return perimeter * friction


def group_negative_friction(prof: Profile, pile: BasisPaal | GenericPile, tip: float, area: float,
                            surcharge: float = 0.0) -> float:
    """Karakteristieke negatieve kleef per paal in een groep [kN].

    De kleef op een paal vermindert de spanning in de grond eromheen, en kan daardoor nooit
    groter worden dan het gewicht van de grond plus bovenbelasting op het invloedsoppervlak
    `area` [m2] per paal. Per laag exact opgelost.
    """
    pile = _generic(pile)
    if area <= 0:
        raise ValueError("invloedsoppervlak per paal moet groter zijn dan 0")
    top, bottom = prof.surface, max(prof.bottom_negative, tip)
    if bottom >= top:
        return 0.0
    extra = [prof.phreatic] + ([tip + pile.base_height] if pile.base_height else [])
    nodes = _nodes(prof, top, bottom, extra)
    perimeter = sum(pile.shaft_perimeter((a + b) / 2 - tip) * (a - b)
                    for a, b in zip(nodes, nodes[1:])) / (top - bottom)
    stress = surcharge
    for z1, z2 in zip(nodes, nodes[1:]):
        h, lay = z1 - z2, prof.layer_at((z1 + z2) / 2)
        gamma = (effective_stress(prof, z2) - effective_stress(prof, z1)) / h
        m = perimeter * _k0_tan_delta(prof, pile, lay) / area
        decay = math.exp(-m * h)
        stress = gamma / m * (1 - decay) + stress * decay
    return area * (effective_stress(prof, bottom, surcharge) - stress)


# ------------------------------------------------------------------------- rekenwaarden
XI_TABLE = {1: (1.39, 1.39), 2: (1.32, 1.32), 3: (1.30, 1.30), 4: (1.28, 1.03),
            5: (1.28, 1.03), 7: (1.27, 1.01), 10: (1.25, 1.00)}


def xi_factors(n: int, rigid: bool = False) -> tuple[float, float]:
    key = max(k for k in XI_TABLE if k <= n)
    x3, x4 = XI_TABLE[key]
    return (x3 / 1.1, x4 / 1.1) if rigid else (x3, x4)


def bearing_capacity(prof: Profile, pile: BasisPaal | GenericPile, tip: float, opt: Options = Options(),
                     n_cpts: int = 1) -> Result:
    pile = _generic(pile)
    t = tip_resistance(prof, pile, tip, opt.qb_max, opt.depth_rule)
    rb = 1000 * t.qb * pile.tip_area
    rs = shaft_resistance(prof, pile, tip, opt.qcza_low, opt.qcza_high)
    if pile.shape is Shape.ROUND_OPEN:
        # maatgevend is de laagste van pluggend en niet-pluggend (wand + binnenwrijving) [BM]
        rb_wall = rb * pile.annulus_area / pile.tip_area
        if pile.alpha_p is None:
            rb_wall *= OPEN_PIPE_WALL_FACTOR
        rs_wall = rs * (1 + pile.d_inner / pile.d)
        if rb_wall + rs_wall < rb + rs:
            rb, rs = rb_wall, rs_wall
    xi = opt.xi if opt.xi is not None else xi_factors(n_cpts, opt.rigid)[0]
    rcd = rb / (xi * opt.gamma_b) + rs / (xi * opt.gamma_s)
    fk = negative_friction(prof, pile, tip, opt.surcharge)
    group = False
    if opt.group_area is not None:
        fg = group_negative_friction(prof, pile, tip, opt.group_area, opt.surcharge)
        if fg < fk:
            fk, group = fg, True
    fd = fk * (opt.gamma_fnk if opt.gamma_fnk is not None else 1.2 if group else 1.0)
    return Result(cpt=prof.name, pile=pile.name, level=tip, rb_cal_max=rb, rs_cal_max=rs,
                  rc_cal_max=rb + rs, rc_d=rcd, fnk_k=fk, fnk_d=fd, rc_net_d=rcd - fd, tip=t)
