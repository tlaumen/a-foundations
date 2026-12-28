"""Voorbeeld: alle figuren en tabellen. Schrijft de afbeeldingen naar docs/img of een andere map.

    python voorbeelden/figuren.py [map]
"""
import sys
from pathlib import Path

from a_foundations import bearing, lateral

HERE = Path(__file__).parent
FOLDER = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE.parent / "docs" / "img"

cpt = bearing.Cpt.from_file(HERE / "sondering_1.gef")
clay = bearing.Layer(top=cpt.ground_level, soil="clay", gamma_dry=15, gamma_sat=15, phi=17.5)
sand = bearing.Layer(top=-11.0, soil="sand", gamma_dry=18, gamma_sat=20, phi=32.5)
s1 = bearing.Profile.from_cpt(cpt, layers=[clay, sand], phreatic=-5.0, top_positive=-11.0,
                              bottom_negative=-11.0)


def save(fig, name):
    fig.savefig(FOLDER / f"{name}.png", dpi=110, bbox_inches="tight")


# drukpaal
save(bearing.plot_profile(s1.replace(excavation_level=-6.5)), "druk_profiel")
piles = [bearing.PrefabHeipaal(name="Prefab 290", side=0.29),
         bearing.PrefabHeipaal(name="Prefab 350", side=0.35),
         bearing.SchroefpaalInGrondGevormd(name="Schroef 460/560", shaft_diameter=0.46,
                                           tip_diameter=0.56)]
r = bearing.BearingPileModel(profiles=[s1], piles=piles,
                             tip_levels=bearing.level_range(-12.0, -21.0, 0.25)).calculate()
save(bearing.plot_capacity(s1, r), "druk_draagvermogen")
short = bearing.BearingPileModel(profiles=[s1], piles=piles[:1],
                                 tip_levels=bearing.level_range(-12.0, -16.0, 0.5)).calculate()
save(bearing.plot_tables(short)["Prefab 290", "CPT-01"], "druk_tabel")

# horizontaal belaste paal
layers = lateral.layers_from_bearing(s1, cohesion=[5, 0], k_top=[3_000, 40_000],
                                     k_bottom=[6_000, None], gamma_phi=1.0, gamma_c=1.0)
section = lateral.PileSection.from_bearing(piles[1], bottom=-15.0,
                                           material=lateral.Concrete(cracked=True))
model = lateral.LateralPileModel(
    top=-3.5, sections=[section], layers=layers, water_level=s1.phreatic,
    forces=[lateral.HorizontalForce(level=-3.5, force=30)], normal_force=400,
    rigid_supports=[lateral.RigidSupport(level=-3.5, translation=False, rotation=True)])
save(lateral.plot_stiffness(model, cpt), "horizontaal_stijfheid")
save(lateral.plot_result(model, model.calculate()), "horizontaal_resultaat")
