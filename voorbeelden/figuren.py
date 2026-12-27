"""Voorbeeld: alle figuren en tabellen. Schrijft de afbeeldingen naar docs/img of een andere map.

    python voorbeelden/figuren.py [map]
"""
import sys
from pathlib import Path

from a_foundations import druk, horizontaal

HIER = Path(__file__).parent
MAP = Path(sys.argv[1]) if len(sys.argv) > 1 else HIER.parent / "docs" / "img"

cpt = druk.Cpt.from_file(HIER / "sondering_1.gef")
klei = druk.Layer(top=cpt.ground_level, soil="clay", gamma_dry=15, gamma_sat=15, phi=17.5)
zand = druk.Layer(top=-11.0, soil="sand", gamma_dry=18, gamma_sat=20, phi=32.5)
s1 = druk.Profile.from_cpt(cpt, layers=[klei, zand], phreatic=-5.0, top_positive=-11.0,
                           bottom_negative=-11.0)


def bewaar(fig, naam):
    fig.savefig(MAP / f"{naam}.png", dpi=110, bbox_inches="tight")


# drukpaal
bewaar(druk.plot_profile(s1.replace(excavation_level=-6.5)), "druk_profiel")
palen = [druk.PrefabHeipaal(name="Prefab 290", zijde=0.29),
         druk.PrefabHeipaal(name="Prefab 350", zijde=0.35),
         druk.SchroefpaalInGrondGevormd(name="Schroef 460/560", diameter_schacht=0.46,
                                        diameter_punt=0.56)]
r = druk.PaalDrukModel(profielen=[s1], palen=palen,
                       puntniveaus=druk.traject(-12.0, -21.0, 0.25)).calculate()
bewaar(druk.plot_capacity(s1, r), "druk_draagvermogen")
kort = druk.PaalDrukModel(profielen=[s1], palen=palen[:1],
                          puntniveaus=druk.traject(-12.0, -16.0, 0.5)).calculate()
bewaar(druk.plot_tables(kort)["Prefab 290", "CPT-01"], "druk_tabel")

# horizontaal belaste paal
lagen = horizontaal.layers_from_druk(s1, cohesion=[5, 0], k_top=[3_000, 40_000],
                                     k_bottom=[6_000, None], gamma_phi=1.0, gamma_c=1.0)
sectie = horizontaal.PileSection.from_druk(palen[1], bottom=-15.0,
                                           materiaal=horizontaal.Beton(gescheurd=True))
model = horizontaal.PaalHorizontaalModel(
    top=-3.5, sections=[sectie], layers=lagen, water_level=s1.phreatic,
    forces=[horizontaal.HorizontalForce(level=-3.5, force=30)], normal_force=400,
    rigid_supports=[horizontaal.RigidSupport(level=-3.5, translation=False, rotation=True)])
bewaar(horizontaal.plot_stiffness(model, cpt), "horizontaal_stijfheid")
bewaar(horizontaal.plot_result(model, model.calculate()), "horizontaal_resultaat")
