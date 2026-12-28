"""Bouw een single pile-model met de GEOLib-API, voor de tests van de adapter."""
from geolib.geometry.one import Point
from geolib.models.dsheetpiling import DSheetPilingModel
from geolib.models.dsheetpiling.constructions import Pile, PileProperties
from geolib.models.dsheetpiling.dsheetpiling_model import SinglePileModelType
from geolib.models.dsheetpiling.loads import HorizontalLineLoad, Moment, NormalForce
from geolib.models.dsheetpiling.profiles import SoilLayer, SoilProfile
from geolib.models.dsheetpiling.settings import (CurveSettings, LateralEarthPressureMethodStage,
                                                 ModulusReactionType, PassiveSide, Side,
                                                 SinglePileLoadOptions)
from geolib.models.dsheetpiling.supports import RigidSupport, SpringSupport, SupportType
from geolib.models.dsheetpiling.surface import Surface
from geolib.models.dsheetpiling.water_level import WaterLevel
from geolib.soils import Soil


def soil(name, gamma_dry, gamma_wet, cohesion, phi, k):
    s = Soil(name=name)
    s.soil_weight_parameters.unsaturated_weight = gamma_dry
    s.soil_weight_parameters.saturated_weight = gamma_wet
    s.mohr_coulomb_parameters.cohesion = cohesion
    s.mohr_coulomb_parameters.friction_angle = phi
    s.subgrade_reaction_parameters.k_1_top = k      # beide opgeven: GEOLib vult anders 5 in
    s.subgrade_reaction_parameters.k_1_bottom = k
    return s


def build(top, sections, layers, water_level, forces=(), moments=(), normal=None, rigid=(),
          springs=()):
    """sections: (onderkant, EI, diameter); layers: (bovenkant, Soil)."""
    m = DSheetPilingModel()
    m.set_model(SinglePileModelType(pile_load_option=SinglePileLoadOptions.LOADED_BY_FORCES))
    m.set_curve_settings(CurveSettings(curve_number=1,
                                       modulus_reaction_type=ModulusReactionType.TANGENT))
    m.set_construction(top_level=top, elements=[
        Pile(name=f"sectie {i}", pile_properties=PileProperties(
            section_bottom_level=bottom, elastic_stiffness_ei=ei, diameter=d))
        for i, (bottom, ei, d) in enumerate(sections, 1)])
    for _, s in layers:
        m.add_soil(s)
    stage = m.add_stage(name="fase 1", passive_side=PassiveSide.DSHEETPILING_DETERMINED,
                        method_left=LateralEarthPressureMethodStage.KA_KO_KP,
                        method_right=LateralEarthPressureMethodStage.KA_KO_KP)
    m.add_profile(SoilProfile(name="profiel", layers=[
        SoilLayer(top_of_layer=z, soil=s.name) for z, s in layers]), Side.BOTH, stage)
    m.add_surface(Surface(name="ground_level", points=[Point(x=0, z=layers[0][0])]), Side.BOTH, stage)
    m.add_head_line(WaterLevel(name="water", level=water_level), Side.BOTH, stage)
    for i, (z, h) in enumerate(forces, 1):
        m.add_load(HorizontalLineLoad(name=f"H{i}", level=z, load=h), stage)
    for i, (z, mom) in enumerate(moments, 1):
        m.add_load(Moment(name=f"M{i}", level=z, load=mom), stage)
    if normal:
        m.add_load(NormalForce(name="N", force_at_sheet_pile_top=normal,
                               force_at_surface_level_left_side=normal,
                               force_at_surface_level_right_side=normal,
                               force_at_sheet_pile_toe=normal), stage)
    for i, (z, kind) in enumerate(rigid, 1):
        m.add_support(RigidSupport(name=f"R{i}", level=z, support_type=SupportType[kind]), stage)
    for i, (z, kt, kr) in enumerate(springs, 1):
        m.add_support(SpringSupport(name=f"V{i}", level=z, translational_stiffness=kt,
                                    rotational_stiffness=kr), stage)
    return m

