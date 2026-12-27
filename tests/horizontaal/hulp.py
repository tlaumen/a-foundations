"""Korte schrijfwijze voor de tests: positionele invoer en resultaten als numpy-arrays."""
from types import SimpleNamespace

import numpy as np

from a_foundations import horizontaal as h


def PileSection(bottom, EI, width, max_moment=None):
    return h.PileSection(bottom=bottom, EI=EI, width=width, max_moment=max_moment)


def SoilLayer(top, dry, sat, cohesion, phi, k_top, k_bottom=None, **kw):
    return h.Layer(top=top, gamma_dry=dry, gamma_sat=sat, cohesion=cohesion, phi=phi, k_top=k_top,
                   k_bottom=k_bottom, **kw)


def HorizontalForce(level, force):
    return h.HorizontalForce(level=level, force=force)


def Moment(level, moment):
    return h.Moment(level=level, moment=moment)


def RigidSupport(level, translation=True, rotation=False):
    return h.RigidSupport(level=level, translation=translation, rotation=rotation)


def SpringSupport(level, translation=0.0, rotation=0.0):
    return h.SpringSupport(level=level, translation=translation, rotation=rotation)


def PaalHorizontaalModel(top, sections, layers, water_level, forces=(), moments=(), normal_force=0.0,
              rigid_supports=(), spring_supports=(), gamma_water=9.81):
    return h.PaalHorizontaalModel(
        top=top, sections=list(sections), layers=list(layers), water_level=water_level,
        forces=list(forces), moments=list(moments), normal_force=normal_force,
        rigid_supports=list(rigid_supports), spring_supports=list(spring_supports),
        gamma_water=gamma_water)


def replace(obj, **changes):
    return obj.replace(**changes)


def solve(model, element_size=0.05, **kw):
    """Als horizontaal.solve, met lijsten als arrays."""
    r = h.solve(model, element_size, **kw)
    out = {n: np.array(v) if isinstance(v, list) and n not in ("warnings", "reactions") else v
           for n, v in r}
    return SimpleNamespace(**out, to_csv=r.to_csv)
