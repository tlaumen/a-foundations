# SPDX-License-Identifier: AGPL-3.0-or-later
"""Adapter: reken een `DFoundationsModel` uit d-geolib door met `a_foundations.druk`.

    from geolib.models import DFoundationsModel
    from a_foundations.druk import geolib as ga

    model = DFoundationsModel()
    model.parse(Path("berekening.foi"))      # of zelf opgebouwd via de GEOLib-API
    for r in ga.calculate(model):
        print(r.pile, r.cpt, r.level, r.rc_net_d)

De adapter leest het model alleen; hij verandert niets en start D-Foundations niet. Hij werkt
met modellen uit een .foi- of .fod-bestand en met modellen die via de API zijn opgebouwd.
Invoer die de kern niet kent, geeft een `UnsupportedModel`-fout en wordt nooit stil genegeerd.
"""
from __future__ import annotations

import re
import warnings
from typing import TYPE_CHECKING, Iterable, Mapping

from ..basis import UnsupportedModel
from . import kern, modellen as dp

if TYPE_CHECKING:
    from geolib.models import DFoundationsModel


# PileType van GEOLib -> paalklasse van de kern
PILE_TYPES = {
    0: dp.PileClass.PREFAB_HEIPAAL,
    1: dp.PileClass.STALEN_BUISPAAL_MET_PUNT,
    2: dp.PileClass.VIBROPAAL_HEIEND_GETROKKEN,
    3: dp.PileClass.VIBROPAAL_TRILLEND_GETROKKEN,
    4: dp.PileClass.HOUTEN_PAAL_TAPS,
    5: dp.PileClass.HOUTEN_PAAL_RECHT,
    6: dp.PileClass.SCHROEFPAAL_IN_GROND_GEVORMD,     # verloren punt
    7: dp.PileClass.SCHROEFPAAL_IN_GROND_GEVORMD,     # met grout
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
# "Old prefabricated screw pile with grout": bestaat alleen in D-Foundations. De paal
# SchroefpaalPrefabElementMetGrout rekent met de factoren van B4.
OLD_SCREW_GROUT = 8
OLD_SCREW_GROUT_FACTORS = dp.PileFactors(
    code="oud", alpha_p=0.56, alpha_s=0.009, alpha_p_2017=0.56, alpha_s_2017=0.009,
    ground_formed=False, vibrating=False)
USER_VIBRATING, USER_LOW_VIBRATING, USER_DEFINED = 28, 29, 30
SLIP_ADHESION = {0: None, 1: dp.SLIP_LAYERS["synthetic"], 2: dp.SLIP_LAYERS["bentonite"],
                 3: dp.SLIP_LAYERS["bitumen"]}
VERIFICATION_DESIGN, VERIFICATION_COMPLETE, INDICATION, FIXED_LEVELS, NET_CAPACITY = range(5)
# nummering van D-Foundations -> keuzes van de kern
SOILS = {0: dp.Soil.GRAVEL, 1: dp.Soil.SAND, 2: dp.Soil.LOAM, 3: dp.Soil.CLAY, 4: dp.Soil.PEAT}
SHAPES = dict(enumerate(dp.Shape))
INSTALLS = dict(enumerate([None, *dp.Install]))
ORDERS = dict(enumerate(dp.Order, start=1))
VOID = 9e5      # GEF-waarden voor "niet gemeten" (987654321 e.d.)

# Teksten in het bestand -> veldnamen van GEOLib (kleine letters, zonder eenheid)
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
    """Invoer voor de kern, met de keuzes uit het D-Foundations-model."""
    profiles: list[dp.Profile]           # alle profielen
    piles: list[dp.GenericPile]                 # alle paaltypen
    options: dp.Options
    tip_levels: list[float]              # paalpuntniveau per profiel
    trajectory: list[float]              # puntniveaus uit het voorontwerptraject
    selected_profiles: list[int]
    selected_piles: list[int]
    calculation: int                     # SubCalculationType van GEOLib
    n_positions: int                     # aantal palen in het palenplan

    def levels(self, profile: int) -> list[float]:
        """Puntniveaus die bij de gekozen rekenoptie horen."""
        if self.calculation in (INDICATION, VERIFICATION_DESIGN):
            return self.trajectory
        if self.calculation in (FIXED_LEVELS, VERIFICATION_COMPLETE):
            return [self.tip_levels[profile]]
        raise UnsupportedModel("de rekenoptie zoekt puntniveaus bij een netto draagkracht; "
                               "geef zelf `levels` op")


# ------------------------------------------------------------------------ hulpfuncties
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
    """Velden als getallen, uit ruwe tekstregels of uit een GEOLib-object."""
    if isinstance(source, str):
        source = source.splitlines()
    if isinstance(source, list):
        found = filter(None, map(_line, source))
        return {labels[k]: v for k, v in found if k in labels}
    names = set(labels.values())
    return {n: float(v) for n in names if (v := getattr(source, n, None)) is not None}


def _input_data(model):
    ds = model.datastructure
    if hasattr(ds, "input_data"):            # .foi of via de API
        return ds.input_data
    return ds.dumpfile.input_data            # .fod


# --------------------------------------------------------------------------- conversie
def _soil(soil) -> dp.Soil:
    number = int(soil.soilsoiltype)
    if number not in SOILS:
        raise UnsupportedModel(f"grondsoort {soil.soilsoiltype!r} van '{soil.name}'")
    return SOILS[number]


def _profile(p, cpts, soils) -> dp.Profile:
    cpt = cpts[p.matching_cpt]
    rows = [(float(r["z"]), float(r["qc"])) for r in cpt.measured_data.data]
    rows = sorted(((z, q) for z, q in rows if abs(z) < VOID and abs(q) < VOID),
                  key=lambda r: -r[0])
    if len(rows) < 2:
        raise UnsupportedModel(f"{p.name}: sondering heeft te weinig metingen")
    reduction = int(p.reduction_of_cone_resistance)
    layers = []
    for lay in p.layers:
        s = soils[lay.material]
        if int(s.soilmaxconeresisttype or 0):
            raise UnsupportedModel(f"'{s.name}': eigen maximum voor de conusweerstand")
        if lay.excess_pore_pressure_top or lay.excess_pore_pressure_bottom:
            warnings.warn(f"{p.name}: wateroverspanningen worden niet meegenomen", stacklevel=4)
        layers.append(dp.Layer(
            top=lay.top_level, soil=_soil(s), gamma_dry=s.soilgamdry, gamma_sat=s.soilgamwet,
            phi=s.soilphi, d50=s.soildiameterd50,
            qc_reduction=lay.reduction_cone_resistance if reduction == 2 else 0.0))
    if reduction == 1 and not (p.excavation_width_infinite and p.excavation_length_infinite):
        raise UnsupportedModel(f"{p.name}: Begemann met eindige ontgraving")
    top_positive = p.top_of_positive_skin_friction
    if top_positive == p.pile_tip_level:     # D-Foundations: dan geen positieve kleef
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
    """(naam, bron) per paaltype; bron is een GEOLib-object of een lijst tekstregels."""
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
        raise UnsupportedModel(f"{name}: paaltype {number} zit niet in de kern")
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
        raise UnsupportedModel(f"{name}: paalvorm {get('shape')} zit niet in de kern")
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
        # GEOLib noemt dit veld increase_in_diameter, D-Foundations leest het als straal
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
            raise UnsupportedModel(f"{name}: standaardmethode voor een open buispaal")
        kw.update(d=f["external_diameter"], d_inner=f["internal_diameter"])
    elif shape is S.H_PROFILE:
        kw.update(a=f["height_h_shape"], b=f["width_h_shape"], web=f["thickness_web"],
                  flange=f["thickness_flange"])
    return dp.GenericPile(name=name, pile_class=cls, shape=shape, **kw)


def _options(source, surcharge: float, calculation: int) -> dp.Options:
    f = _fields(source, OPTION_LABELS)
    for key, text in (("use_almere_rules", "Almere-regels"),
                      ("use_extra_almere_rules", "extra Almere-regels"),
                      ("use_interaction_model", "interactiemodel"),
                      ("is_overrule_excavation", "overrule excavation")):
        if f.get(key):
            raise UnsupportedModel(f"de optie '{text}' zit niet in de kern")
    own = lambda flag, key, default: f[key] if f.get(flag) else default
    base = dp.Options()
    # in het voorontwerp past D-Foundations de deling van xi door 1,1 niet toe (Tutorial-4a, 4b)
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
    """Bovenbelasting naast elke paal uit het palenplan."""
    if not isinstance(source, str):
        return [float(p.surcharge) for p in source.positions]
    m = re.search(r"\[DATA\]\n(.*?)\[END OF DATA\]", source, re.S)
    return [float(line.split()[4]) for line in m[1].splitlines() if line.strip()] if m else []


def _selection(source, n_profiles: int, n_piles: int):
    """(traject, profielen, paaltypen) uit het blok PRELIMINARY DESIGN."""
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
    """Zet een `DFoundationsModel` om naar de invoer van de kern."""
    data = _input_data(model)
    if int(data.model.model) != 0:
        raise UnsupportedModel("alleen het model Bearing Piles (EC7-NL) wordt ondersteund")
    profiles = data.profiles.profiles
    if not profiles:
        raise UnsupportedModel("het model bevat geen profielen")
    piles = [_pile(name, source) for name, source in _split_piles(data.types___bearing_piles)]
    if not piles:
        raise UnsupportedModel("het model bevat geen drukpalen")
    loads = _surcharges(data.positions___bearing_piles)
    if len(set(loads)) > 1:
        warnings.warn("bovenbelasting verschilt per paal; die van de eerste paal is gebruikt",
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


# -------------------------------------------------------------------------- berekening
def calculate(model: DFoundationsModel, *, levels: Iterable[float] | None = None,
              beta: Mapping[str, float] | None = None, group_area: float | None = None,
              depth_rule: dp.DepthRule = dp.DepthRule.DFOUNDATIONS) -> list[dp.Result]:
    """Draagkracht per paaltype, puntniveau en sondering, in die volgorde.

    levels      puntniveaus; standaard die van de rekenoptie in het model: het traject, of het
                paalpuntniveau van elk profiel bij vaste puntniveaus en volledige verificatie
    beta        paalvoetvormfactor per paalnaam; vervangt die uit het model of figuur 7.i
    group_area  invloedsoppervlak per paal [m2] voor het groepseffect op negatieve kleef
    """
    c = convert(model)
    beta = dict(beta or {})
    unknown = set(beta) - {p.name for p in c.piles}
    if unknown:
        raise ValueError(f"beta opgegeven voor onbekende paal: {', '.join(sorted(unknown))}")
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
                results.append(kern.bearing_capacity(c.profiles[i], pile, level, options,
                                                   n_cpts=len(c.selected_profiles)))
    return results
