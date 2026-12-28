# SPDX-License-Identifier: AGPL-3.0-or-later
"""Adapter between `a_foundations.bearing` and a `DFoundationsModel` of d-geolib, in both directions.

Calculate a model with the core:

    from geolib.models import DFoundationsModel
    from a_foundations.bearing import geolib as ga

    model = DFoundationsModel()
    model.parse(Path("calculation.foi"))      # or built with the GEOLib API
    for r in ga.calculate(model):
        print(r.pile, r.cpt, r.level, r.rc_net_d)

Create a model from profiles and piles of `bearing`, to open in D-Foundations:

    model = bearing.BearingPileModel(...).to_geolib()      # or: ga.to_geolib([s1, s2], piles, tip_level=-14.0)
    model.serialize(Path("calculation.foi"))

When calculating, the adapter only reads the model; it changes nothing and does not start D-Foundations.
It works with models from a .foi or .fod file and with models built with the API.
Input that the core does not know raises `UnsupportedModel` and is never silently ignored.
"""
from __future__ import annotations

import logging
import re
import warnings
from collections.abc import Sequence
from typing import TYPE_CHECKING, Any, Iterable, Mapping

from ..common import UnsupportedModel
from . import core
from . import models as dp
from .piles import BasePile, SchroefpaalInGrondGevormd

if TYPE_CHECKING:
    from geolib.models import DFoundationsModel


logger = logging.getLogger("a_foundations.bearing")

# PileType of GEOLib -> pile class of the core
PILE_TYPES = {
    0: dp.PileClass.PREFAB_HEIPAAL,
    1: dp.PileClass.STALEN_BUISPAAL_MET_PUNT,
    2: dp.PileClass.VIBROPAAL_HEIEND_GETROKKEN,
    3: dp.PileClass.VIBROPAAL_TRILLEND_GETROKKEN,
    4: dp.PileClass.HOUTEN_PAAL_TAPS,
    5: dp.PileClass.HOUTEN_PAAL_RECHT,
    6: dp.PileClass.SCHROEFPAAL_IN_GROND_GEVORMD,     # lost tip
    7: dp.PileClass.SCHROEFPAAL_IN_GROND_GEVORMD,     # with grout
    9: dp.PileClass.SCHROEFPAAL_PREFAB_ELEMENT_ZONDER_GROUT,
    10: dp.PileClass.STALEN_PROFIEL,
    11: dp.PileClass.AVEGAARPAAL,
    12: dp.PileClass.BOORPAAL_STEUNVLOEISTOF,
    13: dp.PileClass.BOORPAAL_BLIJVENDE_CASING,
    14: dp.PileClass.OPEN_STALEN_BUISPAAL,
    16: dp.PileClass.ANKERPAAL_TYPE_A_AFGEPERST,
    17: dp.PileClass.ANKERPAAL_TYPE_A_NIET_AFGEPERST,
    18: dp.PileClass.ANKERPAAL_TYPE_B_AFGEPERST,
    19: dp.PileClass.ANKERPAAL_TYPE_B_NIET_AFGEPERST,
    20: dp.PileClass.ANKERPAAL_TYPE_C,
    21: dp.PileClass.ANKERPAAL_TYPE_D,
    22: dp.PileClass.ANKERPAAL_TYPE_E,
}
# "Old prefabricated screw pile with grout": exists only in D-Foundations. The pile
# SchroefpaalPrefabElementMetGrout uses the factors of B4.
OLD_SCREW_GROUT = 8
OLD_SCREW_GROUT_FACTORS = dp.PileFactors(
    code="old", alpha_p=0.56, alpha_s=0.009, alpha_p_2017=0.56, alpha_s_2017=0.009,
    ground_formed=False, vibrating=False)
USER_VIBRATING, USER_LOW_VIBRATING, USER_DEFINED = 28, 29, 30
SLIP_ADHESION = {0: None, 1: dp.SLIP_LAYERS["synthetic"], 2: dp.SLIP_LAYERS["bentonite"],
                 3: dp.SLIP_LAYERS["bitumen"]}
VERIFICATION_DESIGN, VERIFICATION_COMPLETE, INDICATION, FIXED_LEVELS, NET_CAPACITY = range(5)
# numbering of D-Foundations -> choices of the core
SOILS = {0: dp.Soil.GRAVEL, 1: dp.Soil.SAND, 2: dp.Soil.LOAM, 3: dp.Soil.CLAY, 4: dp.Soil.PEAT}
SHAPES = dict(enumerate(dp.Shape))
INSTALLS = dict(enumerate([None, *dp.Install]))
ORDERS = dict(enumerate(dp.Order, start=1))
VOID = 9e5      # GEF values for "not measured" (987654321 etc.)

# Texts in the file -> field names of GEOLib (lower case, without unit)
PILE_LABELS = {
    "pile type": "pile_type",
    "pile type for execution factor sand/gravel": "pile_type_for_execution_factor_sand_gravel",
    "execution factor sand/gravel": "execution_factor_sand_gravel",
    "pile type for execution factor clay/silt/peat":
        "pile_type_for_execution_factor_clay_silt_peat",
    "execution factor clay/silt/peat": "execution_factor_clay_silt_peat",
    "pile type for pile class factor": "pile_type_for_pile_class_factor",
    "pile class factor": "pile_class_factor",
    "installation method": "installation_method",
    "slip layer": "slip_layer",
    "characteristic adhesion": "characteristic_adhesion",
    "shape": "shape",
    "diameter": "diameter",
    "increase in radius": "increase_in_diameter",
    "increase in diameter": "increase_in_diameter",
    "base diameter": "base_diameter",
    "pile diameter": "pile_diameter",
    "base height": "base_height",
    "width": "base_width",
    "length": "base_length",
    "base width": "base_width_v",
    "base length": "base_length_v",
    "shaft width": "shaft_width",
    "shaft length": "shaft_length",
    "external diameter": "external_diameter",
    "internal diameter": "internal_diameter",
    "height h-shape": "height_h_shape",
    "width h-shape": "width_h_shape",
    "thickness web": "thickness_web",
    "thickness flange": "thickness_flange",
    "open pipe pile calculation method": "open_pipe_pile_calculation_method",
    "factor beta overruled": "overrule_pile_tip_shape_factor",
    "factor beta user defined": "pile_tip_shape_factor",
    "factor s overruled": "overrule_pile_tip_cross_section_factors",
    "factor s user defined": "pile_tip_cross_section_factor",
    "use pre 2025 alpha factors": "use_pre_2025",
    "user defined piletype as overig": "user_defined_pile_type_as_prefab",
    "use manual reduction for qc;iii": "use_manual_reduction_for_qc",
    "reduction percentage qc;iii": "reduction_percentage_qc",
}
OPTION_LABELS = {
    "superstructure rigidity": "is_rigid",
    "factor xi3 nen overruled": "is_xi3_overruled",
    "factor xi3 user defined": "factor_xi3",
    "gamma b nen overruled": "is_gamma_b_overruled",
    "factor gamma b user defined": "factor_gamma_b",
    "gamma s for nen overruled": "is_gamma_s_overruled",
    "factor gamma s for nen user defined": "factor_gamma_s",
    "gamma fnk nen overruled": "is_gamma_fnk_overruled",
    "factor gamma fnk user defined": "factor_gamma_fnk",
    "qb;max overruled": "is_qbmax_overruled",
    "qb;max user defined": "qbmax",
    "qc;z;a low overruled": "is_qcza_low_overruled",
    "qc;z;a low user defined": "qcza_low",
    "qc;z;a high overruled": "is_qcza_high_overruled",
    "qc;z;a high user defined": "qcza_high",
    "overrule excavation": "is_overrule_excavation",
    "use pile group": "use_pile_group",
    "use interaction model": "use_interaction_model",
    "use almere rules": "use_almere_rules",
    "use extra almere rules": "use_extra_almere_rules",
}


class ConvertedModel(dp.Model):
    """Input for the core, with the choices of the D-Foundations model."""
    profiles: list[dp.Profile]           # all profiles
    piles: list[dp.GenericPile]                 # all pile types
    options: dp.Options
    tip_levels: list[float]              # pile tip level per profile
    trajectory: list[float]              # tip levels of the preliminary design trajectory
    selected_profiles: list[int]
    selected_piles: list[int]
    calculation: int                     # SubCalculationType of GEOLib
    n_positions: int                     # number of piles in the pile plan

    def levels(self, profile: int) -> list[float]:
        """Tip levels that belong to the chosen calculation option."""
        if self.calculation in (INDICATION, VERIFICATION_DESIGN):
            return self.trajectory
        if self.calculation in (FIXED_LEVELS, VERIFICATION_COMPLETE):
            return [self.tip_levels[profile]]
        raise UnsupportedModel("the calculation option searches tip levels for a net capacity; "
                               "provide `levels`")


# ------------------------------------------------------------------------ helpers
def _label(text: str) -> str:
    """'"Length [m) = x' -> 'length'."""
    return re.sub(r"\s*\[[^\[]*$", "", text.split(" = ")[0]).strip(' "').lower()


def _line(line: str) -> tuple[str, float] | None:
    value, sep, rest = line.partition(" : ")
    if not sep:
        return None
    try:
        return _label(rest), float(value.strip())
    except ValueError:
        return None


def _fields(source, labels: Mapping[str, str]) -> dict[str, float]:
    """Fields as numbers, from raw lines of text or from a GEOLib object."""
    if isinstance(source, str):
        source = source.splitlines()
    if isinstance(source, list):
        found = filter(None, map(_line, source))
        return {labels[k]: v for k, v in found if k in labels}
    names = set(labels.values())
    return {n: float(v) for n in names if (v := getattr(source, n, None)) is not None}


def _input_data(model):
    ds = model.datastructure
    if hasattr(ds, "input_data"):            # .foi or built with the API
        return ds.input_data
    return ds.dumpfile.input_data            # .fod


# --------------------------------------------------------------------------- conversion
def _soil(soil) -> dp.Soil:
    number = int(soil.soilsoiltype)
    if number not in SOILS:
        raise UnsupportedModel(f"soil type {soil.soilsoiltype!r} of '{soil.name}'")
    return SOILS[number]


def _profile(p, cpts, soils) -> dp.Profile:
    cpt = cpts[p.matching_cpt]
    rows = [(float(r["z"]), float(r["qc"])) for r in cpt.measured_data.data]
    rows = sorted(((z, q) for z, q in rows if abs(z) < VOID and abs(q) < VOID),
                  key=lambda r: -r[0])
    if len(rows) < 2:
        raise UnsupportedModel(f"{p.name}: the CPT has too few measurements")
    reduction = int(p.reduction_of_cone_resistance)
    layers = []
    for lay in p.layers:
        s = soils[lay.material]
        if int(s.soilmaxconeresisttype or 0):
            raise UnsupportedModel(f"'{s.name}': custom maximum of the cone resistance")
        if lay.excess_pore_pressure_top or lay.excess_pore_pressure_bottom:
            warnings.warn(f"{p.name}: excess pore pressures are not taken into account", stacklevel=4)
        layers.append(dp.Layer(
            top=lay.top_level, soil=_soil(s), gamma_dry=s.soilgamdry, gamma_sat=s.soilgamwet,
            phi=s.soilphi, d50=s.soildiameterd50,
            qc_reduction=lay.reduction_cone_resistance if reduction == 2 else 0.0))
    if reduction == 1 and not (p.excavation_width_infinite and p.excavation_length_infinite):
        raise UnsupportedModel(f"{p.name}: Begemann with a finite excavation")
    top_positive = p.top_of_positive_skin_friction
    if top_positive == p.pile_tip_level:     # D-Foundations: then no positive skin friction
        top_positive = -1e9
    return dp.Profile(
        name=p.name, z=[z for z, _ in rows], qc=[q for _, q in rows], layers=layers,
        phreatic=p.phreatic_level, top_positive=top_positive,
        bottom_negative=p.bottom_of_negative_skin_friction, ocr=p.overconsolidation_ratio,
        order=ORDERS[int(cpt.timeorder_type)], excavation_level=p.excavation_level,
        excavation_reduction=reduction != 2,
        excavation_method=(dp.ExcavationMethod.BEGEMANN if reduction == 1
                           else dp.ExcavationMethod.SAFE),
        edge_distance=(p.distance_edge_pile_to_excavation_boundary if reduction == 1
                       else None))


def _split_piles(source) -> list[tuple[str, object]]:
    """(name, source) per pile type; source is a GEOLib object or a list of lines."""
    if not isinstance(source, str):
        return [(p.pile_name, p) for p in source]
    piles, block = [], []
    for line in source.splitlines()[2:]:
        if not block and not line.strip():
            continue
        block.append(line)
        if re.search(r" : (User|Program) defined name\s*$", line):
            piles.append((block[0].strip(), block[1:]))
            block = []
    return piles


def _pile_class(name: str, number: int) -> dp.PileClass:
    if number not in PILE_TYPES:
        raise UnsupportedModel(f"{name}: pile type {number} is not supported by the core")
    return PILE_TYPES[number]


def _factors(name: str, number: int) -> dp.PileFactors:
    if number == OLD_SCREW_GROUT:
        return OLD_SCREW_GROUT_FACTORS
    return _pile_class(name, number).factors


def _pile(name: str, source) -> dp.GenericPile:
    f = _fields(source, PILE_LABELS)
    get = lambda key: int(f.get(key, 0))
    number = get("pile_type")
    pre = bool(get("use_pre_2025"))
    if get("shape") not in SHAPES:
        raise UnsupportedModel(f"{name}: pile shape {get('shape')} is not supported by the core")
    shape = SHAPES[get("shape")]
    kw: dict = dict(use_pre_2025=pre, install=INSTALLS[get("installation_method")])

    if number in (USER_VIBRATING, USER_LOW_VIBRATING):
        cls = (dp.PileClass.EIGEN_TRILLEND if number == USER_VIBRATING
               else dp.PileClass.EIGEN_TRILLINGSARM)
        kw["ground_formed"] = not get("user_defined_pile_type_as_prefab")

        def alpha(ref_key, value_key, attr):
            ref = int(f.get(ref_key, USER_DEFINED))
            if ref == USER_DEFINED:
                return f[value_key]
            return getattr(_factors(name, ref), attr + "_2017" if pre else attr)

        kw["alpha_s"] = alpha("pile_type_for_execution_factor_sand_gravel",
                              "execution_factor_sand_gravel", "alpha_s")
        kw["alpha_p"] = alpha("pile_type_for_pile_class_factor", "pile_class_factor", "alpha_p")
        if get("pile_type_for_execution_factor_clay_silt_peat") == 1:
            kw["alpha_s_clay"] = f["execution_factor_clay_silt_peat"]
    elif number == OLD_SCREW_GROUT:
        old = OLD_SCREW_GROUT_FACTORS
        cls = dp.PileClass.EIGEN_TRILLINGSARM
        kw.update(alpha_p=old.alpha_p, alpha_s=old.alpha_s, ground_formed=old.ground_formed)
    else:
        cls = _pile_class(name, number)

    if get("overrule_pile_tip_shape_factor"):
        kw["beta"] = f["pile_tip_shape_factor"]
    if get("overrule_pile_tip_cross_section_factors"):
        kw["s"] = f["pile_tip_cross_section_factor"]
    if get("use_manual_reduction_for_qc"):
        kw["qc3_reduction"] = f["reduction_percentage_qc"]
    slip = get("slip_layer")
    kw["adhesion"] = f["characteristic_adhesion"] if slip == 4 else SLIP_ADHESION[slip]

    S = dp.Shape
    if shape in (S.ROUND, S.ROUND_TAPERED):
        # GEOLib calls this field increase_in_diameter, D-Foundations reads it as a radius
        kw.update(d=f["diameter"], taper=f.get("increase_in_diameter", 0.0)
                  if shape is S.ROUND_TAPERED else 0.0)
    elif shape in (S.RECTANGULAR, S.SECTION):
        kw.update(a=f["base_width"], b=f["base_length"])
    elif shape in (S.ROUND_ENLARGED, S.ROUND_LOST_TIP, S.ROUND_DRIVEN_BASE):
        kw.update(d=f["base_diameter"], shaft_d=f["pile_diameter"],
                  base_height=0.0 if shape is S.ROUND_LOST_TIP else f["base_height"])
    elif shape is S.RECTANGULAR_ENLARGED:
        kw.update(a=f["base_width_v"], b=f["base_length_v"], base_height=f["base_height"],
                  shaft_a=f["shaft_width"], shaft_b=f["shaft_length"])
    elif shape in (S.ROUND_HOLLOW_CLOSED, S.ROUND_OPEN):
        if shape is S.ROUND_OPEN and get("open_pipe_pile_calculation_method"):
            raise UnsupportedModel(f"{name}: default method for an open-ended tubular pile")
        kw.update(d=f["external_diameter"], d_inner=f["internal_diameter"])
    elif shape is S.H_PROFILE:
        kw.update(a=f["height_h_shape"], b=f["width_h_shape"], web=f["thickness_web"],
                  flange=f["thickness_flange"])
    return dp.GenericPile(name=name, pile_class=cls, shape=shape, **kw)


def _options(source, surcharge: float, calculation: int) -> dp.Options:
    f = _fields(source, OPTION_LABELS)
    for key, text in (("use_almere_rules", "Almere rules"),
                      ("use_extra_almere_rules", "extra Almere rules"),
                      ("use_interaction_model", "interaction model"),
                      ("is_overrule_excavation", "overrule excavation")):
        if f.get(key):
            raise UnsupportedModel(f"the option '{text}' is not supported by the core")
    own = lambda flag, key, default: f[key] if f.get(flag) else default
    base = dp.Options()
    # in the preliminary design D-Foundations does not divide xi by 1.1 (Tutorial-4a, 4b)
    rigid = bool(f.get("is_rigid")) and calculation in (VERIFICATION_DESIGN,
                                                        VERIFICATION_COMPLETE)
    return dp.Options(
        rigid=rigid, surcharge=surcharge,
        xi=own("is_xi3_overruled", "factor_xi3", None),
        gamma_b=own("is_gamma_b_overruled", "factor_gamma_b", base.gamma_b),
        gamma_s=own("is_gamma_s_overruled", "factor_gamma_s", base.gamma_s),
        gamma_fnk=own("is_gamma_fnk_overruled", "factor_gamma_fnk", None),
        qb_max=own("is_qbmax_overruled", "qbmax", base.qb_max),
        qcza_low=own("is_qcza_low_overruled", "qcza_low", base.qcza_low),
        qcza_high=own("is_qcza_high_overruled", "qcza_high", base.qcza_high))


def _surcharges(source) -> list[float]:
    """Surcharge next to each pile of the pile plan."""
    if not isinstance(source, str):
        return [float(p.surcharge) for p in source.positions]
    m = re.search(r"\[DATA\]\n(.*?)\[END OF DATA\]", source, re.S)
    return [float(line.split()[4]) for line in m[1].splitlines() if line.strip()] if m else []


def _selection(source, n_profiles: int, n_piles: int):
    """(trajectory, profiles, pile types) from the block PRELIMINARY DESIGN."""
    if not isinstance(source, str):
        begin, end, step = (source.trajectory_begin, source.trajectory_end,
                            source.trajectory_interval)
        profiles, piles = list(source.profiles), list(source.pile_types)
    else:
        lines = source.splitlines()
        begin, end, step = (float(lines[i].split(":")[0]) for i in range(3))
        profiles, piles, target = [], [], None
        for line in lines[3:]:
            value, _, rest = line.partition(" : ")
            if rest.startswith("Number of Profiles"):
                target = profiles
            elif rest.startswith("Number of PileTypes"):
                target = piles
            elif rest.startswith("Pile type ="):
                piles, target = [int(value)], None
            elif rest and target is not None:
                target.append(int(value))
    n = round(abs(end - begin) / abs(step)) if step else 0
    sign = 1 if end > begin else -1
    trajectory = [round(begin + sign * abs(step) * i, 6) for i in range(n + 1)
                  if abs(step) * i <= abs(end - begin) + 1e-6]
    return trajectory, profiles or list(range(n_profiles)), piles or list(range(n_piles))


def convert(model: DFoundationsModel) -> ConvertedModel:
    """Convert a `DFoundationsModel` to the input of the core."""
    data = _input_data(model)
    if int(data.model.model) != 0:
        raise UnsupportedModel("only the model Bearing Piles (EC7-NL) is supported")
    profiles = data.profiles.profiles
    if not profiles:
        raise UnsupportedModel("the model contains no profiles")
    piles = [_pile(name, source) for name, source in _split_piles(data.types___bearing_piles)]
    if not piles:
        raise UnsupportedModel("the model contains no bearing piles")
    loads = _surcharges(data.positions___bearing_piles)
    if len(set(loads)) > 1:
        warnings.warn("the surcharge differs per pile; the one of the first pile is used",
                      stacklevel=2)
    calculation = int(data.calculationtype.sub_calculationtype)
    trajectory, use_profiles, use_piles = _selection(
        data.preliminary_design, len(profiles), len(piles))
    return ConvertedModel(
        profiles=[_profile(p, data.cpt_list.cpt_collection, data.soil_collection.soil)
                  for p in profiles],
        piles=piles,
        options=_options(data.calculation_options, loads[0] if loads else 0.0,
                         calculation),
        tip_levels=[p.pile_tip_level for p in profiles],
        trajectory=trajectory, selected_profiles=use_profiles, selected_piles=use_piles,
        calculation=calculation, n_positions=len(loads))


# -------------------------------------------------------------------------- calculation
def calculate(model: DFoundationsModel, *, levels: Iterable[float] | None = None,
              beta: Mapping[str, float] | None = None, group_area: float | None = None,
              depth_rule: dp.DepthRule = dp.DepthRule.DFOUNDATIONS) -> list[dp.Result]:
    """Capacity per pile type, tip level and CPT, in that order.

    levels      tip levels; default those of the calculation option in the model: the trajectory, or the
                pile tip level of each profile for fixed tip levels and complete verification
    beta        paalvoetvormfactor per pile name; overrides the one of the model or figure 7.i
    group_area  tributary area per pile [m2] for the group effect on negative skin friction
    """
    c = convert(model)
    beta = dict(beta or {})
    unknown = set(beta) - {p.name for p in c.piles}
    if unknown:
        raise ValueError(f"beta given for unknown pile: {', '.join(sorted(unknown))}")
    fixed = list(levels) if levels is not None else None
    options = c.options.replace(group_area=group_area, depth_rule=depth_rule)
    results = []
    for ip in c.selected_piles:
        pile = c.piles[ip]
        if pile.name in beta:
            pile = pile.replace(beta=beta[pile.name])
        per_profile = [fixed if fixed is not None else c.levels(i) for i in c.selected_profiles]
        for row in zip(*per_profile):
            for i, level in zip(c.selected_profiles, row):
                results.append(core.bearing_capacity(c.profiles[i], pile, level, options,
                                                     n_cpts=len(c.selected_profiles)))
    return results


# ----------------------------------------------------------------- from `bearing` to GEOLib
# pile class of the core -> PileType of GEOLib
PILE_NUMBERS = {cls: number for number, cls in PILE_TYPES.items()} | {
    dp.PileClass.SCHROEFPAAL_IN_GROND_GEVORMD: 6,
    # does not exist in D-Foundations with the factors of B4; type 7 does use them
    dp.PileClass.SCHROEFPAAL_PREFAB_ELEMENT_MET_GROUT: 7,
    dp.PileClass.EIGEN_TRILLEND: USER_VIBRATING,
    dp.PileClass.EIGEN_TRILLINGSARM: USER_LOW_VIBRATING,
}
# names shown in D-Foundations, therefore Dutch
SOIL_NAMES = {dp.Soil.GRAVEL: "grind", dp.Soil.SAND: "zand", dp.Soil.LOAM: "leem",
              dp.Soil.CLAY: "klei", dp.Soil.PEAT: "veen"}
_STEEL = (dp.PileClass.STALEN_BUISPAAL_MET_PUNT, dp.PileClass.OPEN_STALEN_BUISPAAL,
          dp.PileClass.STALEN_PROFIEL)
_TIMBER = (dp.PileClass.HOUTEN_PAAL_RECHT, dp.PileClass.HOUTEN_PAAL_TAPS)
_BORED = (dp.PileClass.BOORPAAL_STEUNVLOEISTOF, dp.PileClass.BOORPAAL_BLIJVENDE_CASING)
_FILE_DECIMALS = 2      # GEOLib writes almost all sizes, levels and factors like this


def _log_rounding(name: str, values: Mapping[str, float | None]) -> None:
    """Log which values are rounded in a .foi file."""
    changed = [f"{key} {value:.4g} becomes {round(value, _FILE_DECIMALS):.{_FILE_DECIMALS}f}"
               for key, value in values.items()
               if value is not None and abs(value - round(value, _FILE_DECIMALS)) > 1e-9]
    if changed:
        logger.info("%s: GEOLib rounds in the .foi file: %s", name, ", ".join(changed))


def _as_user_defined(g: dp.GenericPile, order: dp.Order) -> dp.GenericPile:
    """Pile with a custom alpha: D-Foundations only allows that for a user defined pile type."""
    if g.pile_class.custom or (g.alpha_p is None and g.alpha_s is None and g.alpha_s_clay is None):
        return g
    prefab = g.pile_class in (*_STEEL, *_TIMBER, dp.PileClass.PREFAB_HEIPAAL)
    if g.shape is dp.Shape.ROUND_OPEN or (prefab and g.install is dp.Install.VIBRATING) or \
            order is dp.Order.CPT_BEFORE_AND_AFTER_INSTALL:
        raise UnsupportedModel(
            f"{g.name}: with custom alphas D-Foundations applies other rules to this pile type; "
            "use CustomPile or omit the alphas")
    logger.info("%s: custom alphas, therefore a user defined pile type in D-Foundations", g.name)
    return g.replace(
        pile_class=(dp.PileClass.EIGEN_TRILLEND if g.pile_class.factors.vibrating
                    else dp.PileClass.EIGEN_TRILLINGSARM),
        alpha_p=g.alpha_tip, alpha_s=g.alpha_shaft, ground_formed=g.is_ground_formed,
        use_pre_2025=False)


def _to_pile(pile: BasePile | dp.GenericPile, order: dp.Order):
    from geolib.models.dfoundations.internal import TypesBearingPiles

    original = pile if isinstance(pile, dp.GenericPile) else pile.to_generic()
    if not original.pile_class.custom and original.ground_formed is not None:
        raise UnsupportedModel(f"{pile.name}: ground_formed is only possible for a custom pile class")
    g = _as_user_defined(original, order)
    own = g.pile_class.custom
    number = PILE_NUMBERS[g.pile_class]
    if isinstance(pile, SchroefpaalInGrondGevormd) and pile.grout_injection and not own:
        number = 7

    S, size = dp.Shape, {}
    if g.shape in (S.ROUND, S.ROUND_TAPERED):
        # increase_in_diameter: D-Foundations reads this as the increase of the radius
        size = dict(diameter=g.d, increase_in_diameter=g.taper)
    elif g.shape in (S.RECTANGULAR, S.SECTION):
        size = dict(base_width=g.a, base_length=g.b)
    elif g.shape in (S.ROUND_ENLARGED, S.ROUND_LOST_TIP, S.ROUND_DRIVEN_BASE):
        size = dict(base_diameter=g.d, pile_diameter=g.shaft_d, base_height=g.base_height)
    elif g.shape is S.RECTANGULAR_ENLARGED:
        size = dict(base_width_v=g.a, base_length_v=g.b, shaft_width=g.shaft_a,
                    shaft_length=g.shaft_b, base_height=g.base_height)
    elif g.shape in (S.ROUND_HOLLOW_CLOSED, S.ROUND_OPEN):
        size = dict(external_diameter=g.d, internal_diameter=g.d_inner)
    elif g.shape is S.H_PROFILE:
        size = dict(height_h_shape=g.a, width_h_shape=g.b, thickness_web=g.web,
                    thickness_flange=g.flange)

    # always pass beta for a wider tip: D-Foundations partly determines it differently
    beta = g.tip_beta() if g.beta is not None or g.shaft_d or g.shaft_a else None
    if g.qc3_reduction is not None and g.qc3_reduction < 25:
        raise UnsupportedModel(f"{g.name}: D-Foundations requires a qc3_reduction of at least 25 %")
    _log_rounding(g.name, size | dict(beta=beta, s=g.s, adhesion=g.adhesion))
    return TypesBearingPiles(
        pile_name=g.name, pile_type=number, shape=_number(SHAPES, g.shape), **size,
        pile_type_for_execution_factor_sand_gravel=USER_DEFINED if own else number,
        execution_factor_sand_gravel=g.alpha_shaft,
        pile_type_for_pile_class_factor=USER_DEFINED if own else number,
        pile_class_factor=g.alpha_tip,
        pile_type_for_execution_factor_clay_silt_peat=int(g.alpha_s_clay is not None),
        execution_factor_clay_silt_peat=g.alpha_s_clay or 0.0,
        # only for settlements: line 1 displacement, 2 CFA, 3 bored; material according to the standard
        pile_type_for_load_settlement_curve=(
            1 if g.pile_class is dp.PileClass.AVEGAARPAAL else 2 if g.pile_class in _BORED else 0),
        material=1 if g.pile_class in _STEEL else 2 if g.pile_class in _TIMBER else 0,
        elasticity_modulus=2e7,
        installation_method=_number(INSTALLS, g.install),
        slip_layer=4 if g.adhesion is not None else 0, characteristic_adhesion=g.adhesion or 0.0,
        overrule_pile_tip_shape_factor=beta is not None, pile_tip_shape_factor=beta,
        overrule_pile_tip_cross_section_factors=g.s is not None, pile_tip_cross_section_factor=g.s,
        use_pre_2025=g.use_pre_2025,
        user_defined_pile_type_as_prefab=own and not g.is_ground_formed,
        use_manual_reduction_for_qc=g.qc3_reduction is not None,
        reduction_percentage_qc=g.qc3_reduction or 25, is_user_defined=True)


def _number(table: Mapping[int, Any], value: Any) -> int:
    return next(number for number, item in table.items() if item is value)


def _excavation_level(profiles: Sequence[dp.Profile]) -> float:
    """The one excavation level that a GEOLib model has for all profiles."""
    levels = {p.excavation_level for p in profiles if p.surface < p.layers[0].top}
    level = levels.pop() if levels else max(p.layers[0].top for p in profiles)
    if levels or any(p.surface != min(p.layers[0].top, level) for p in profiles):
        raise UnsupportedModel("GEOLib has one excavation level per model; create a model per "
                               "excavation level")
    return level


def _to_profile(prof: dp.Profile, tip: float, excavation: float, soils: dict[tuple, str]):
    from geolib.geometry.one import Point
    from geolib.models.dfoundations import profiles as gp

    if prof.far_edge_distance is not None:
        raise UnsupportedModel(f"{prof.name}: far_edge_distance does not exist in GEOLib")
    excavated = prof.surface < prof.layers[0].top
    manual = any(lay.qc_reduction for lay in prof.layers)
    if manual and excavated and prof.excavation_reduction:
        raise UnsupportedModel(f"{prof.name}: D-Foundations cannot combine qc_reduction per layer with "
                               "a calculated reduction for excavation")
    if manual or (excavated and not prof.excavation_reduction):
        reduction = 2
    else:
        reduction = int(excavated and prof.excavation_method is dp.ExcavationMethod.BEGEMANN)
    # -1e9 means "no positive skin friction"; D-Foundations uses the tip level for that
    top_positive = prof.top_positive if prof.top_positive > -1e8 else tip
    _log_rounding(prof.name, dict(phreatic=prof.phreatic, top_positive=top_positive, ocr=prof.ocr,
                                  bottom_negative=prof.bottom_negative, tip_level=tip,
                                  edge_distance=prof.edge_distance if reduction == 1 else None,
                                  excavation_level=excavation if excavated else None))
    return gp.Profile(
        name=prof.name, location=Point(x=0.0, y=0.0), phreatic_level=prof.phreatic,
        pile_tip_level=tip, overconsolidation_ratio=prof.ocr,
        top_of_positive_skin_friction=top_positive,
        bottom_of_negative_skin_friction=prof.bottom_negative,
        excavation=gp.Excavation(
            excavation_level=excavation, reduction_of_cone_resistance=reduction,
            distance_edge_pile_to_excavation_boundary=(
                prof.edge_distance if reduction == 1 else 0.0)),
        cpt=gp.CPT(cptname=prof.name, groundlevel=prof.layers[0].top,
                   measured_data=[dict(z=z, qc=qc) for z, qc in zip(prof.z, prof.qc)],
                   timeorder_type=_number(ORDERS, prof.order)),
        layers=[dict(name=f"laag {i}", material=soils[_soil_key(lay)], top_level=lay.top,
                     reduction_cone_resistance=lay.qc_reduction)
                for i, lay in enumerate(prof.layers, start=1)])


def _soil_key(layer: dp.Layer) -> tuple:
    return layer.soil, layer.gamma_dry, layer.gamma_sat, layer.phi, layer.d50


def to_geolib(profiles: dp.Profile | Sequence[dp.Profile],
              piles: BasePile | dp.GenericPile | Sequence[BasePile | dp.GenericPile], *,
              tip_level: float | None = None, top: float | None = None,
              bottom: float | None = None, step: float = 0.5,
              options: dp.Options = dp.Options()) -> DFoundationsModel:
    """Create a `DFoundationsModel` (Bearing Piles, preliminary design) from profiles and piles of `bearing`.

    tip_level           one fixed pile tip level for all profiles, or:
    top, bottom, step   a range of tip levels, as in `bearing_capacities`

    What GEOLib or D-Foundations does not know raises `UnsupportedModel`. Values that GEOLib rounds in
    a .foi file are logged as INFO. The pile plan contains one pile at (0, 0); complete it yourself
    for a verification.
    """
    try:
        from geolib.models import DFoundationsModel
        from geolib.models.dfoundations import internal
        from geolib.models.dfoundations.dfoundations_model import (
            BearingPilesModel,
            CalculationOptions,
        )
        from geolib.models.dfoundations.internal_soil import Soil
    except ImportError as error:
        raise ImportError('this requires d-geolib: pip install "a-foundations[geolib]"') \
            from error

    profiles = [profiles] if isinstance(profiles, dp.Profile) else list(profiles)
    piles = [piles] if isinstance(piles, (BasePile, dp.GenericPile)) else list(piles)
    if not profiles or not piles:
        raise ValueError("provide at least one profile and one pile")
    for kind, items in (("profile", profiles), ("pile", piles)):
        names = [x.name for x in items]
        if len(set(names)) < len(names) or not all(n.strip() for n in names):
            raise ValueError(f"every {kind} needs a unique name")
    fixed = tip_level is not None
    if fixed == (top is not None and bottom is not None) or (top is None) != (bottom is None):
        raise ValueError("provide tip_level, or top and bottom")
    if not fixed and (bottom > top or not step > 0):
        raise ValueError("bottom must be below top and step must be positive")
    orders = {p.order for p in profiles}
    if len(orders) > 1:
        raise UnsupportedModel("GEOLib has one order of installation (order) per model")
    if options.group_area is not None:
        raise UnsupportedModel("group_area: in D-Foundations the group effect follows from the "
                               "pile plan")
    if options.depth_rule is not dp.DepthRule.DFOUNDATIONS:
        raise UnsupportedModel("D-Foundations only knows its own depth_rule")

    xi = options.xi
    if options.rigid:
        # in the preliminary design D-Foundations does not divide xi by 1.1; therefore pass the value
        xi = (xi or core.xi_factors(len(profiles))[0]) / 1.1
        logger.info("xi3 = %.3f passed on, because D-Foundations ignores the rigid structure in "
                    "the preliminary design", xi)
    factors = dict(factor_xi3=xi, factor_gamma_b=options.gamma_b, factor_gamma_s=options.gamma_s,
                   factor_gamma_fnk=options.gamma_fnk)
    limits = dict(qbmax=options.qb_max, qcza_low=options.qcza_low, qcza_high=options.qcza_high)
    _log_rounding("options", factors | limits)
    if not fixed:
        _log_rounding("trajectory", dict(top=top, bottom=bottom, step=step))

    model = DFoundationsModel()
    calculation = CalculationOptions(calculationtype=FIXED_LEVELS) if fixed else \
        CalculationOptions(calculationtype=INDICATION, trajectory_begin=top, trajectory_end=bottom,
                           trajectory_interval=step)
    model.set_model(BearingPilesModel(is_rigid=options.rigid, use_pile_group=False), calculation)
    data = model.input
    standard = dp.Options()
    # only deviating values, so that D-Foundations shows the rest as "according to NEN"
    data.calculation_options = internal.CalculationOptions(
        is_rigid=options.rigid, use_pile_group=False,
        **{k: v for k, v in (factors | limits).items()
           if v is not None and v != {"factor_gamma_b": standard.gamma_b,
                                      "factor_gamma_s": standard.gamma_s, "qbmax": standard.qb_max,
                                      "qcza_low": standard.qcza_low,
                                      "qcza_high": standard.qcza_high}.get(k)})

    taken, soils, count = {s.name.lower() for s in data.soil_collection.soil}, {}, {}
    for lay in (lay for p in profiles for lay in p.layers):
        key = _soil_key(lay)
        if key in soils:
            continue
        while True:
            count[lay.soil] = count.get(lay.soil, 0) + 1
            name = f"{SOIL_NAMES[lay.soil]} {count[lay.soil]}"
            if name not in taken:
                break
        soils[key] = name
        data.soil_collection.soil.append(Soil(
            name=name, soilsoiltype=_number(SOILS, lay.soil), soilgamdry=lay.gamma_dry,
            soilgamwet=lay.gamma_sat, soilphi=lay.phi, soildiameterd50=lay.d50, soilcohesion=0.0))

    level, excavation = tip_level if fixed else bottom, _excavation_level(profiles)
    for prof in profiles:
        model.add_profile(_to_profile(prof, level, excavation, soils))
    for pile in piles:
        model.bearing_piles.append(_to_pile(pile, profiles[0].order))
    data.preliminary_design.pile_types = list(range(len(piles)))
    model.bearing_pile_locations.append(internal.PositionBearingPile(
        index=1, pile_name="'1'", x_coordinate=0.0, y_coordinate=0.0,
        pile_head_level=max(p.surface for p in profiles), surcharge=options.surcharge,
        limit_state_str=0.0, limit_state_service=0.0))
    return model
