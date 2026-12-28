"""Voorbeeld: twee sonderingen uit GEF-bestanden, een prefab paal 290x290, vaste puntniveaus."""
from pathlib import Path

from a_foundations import bearing

FOLDER = Path(__file__).parent


def sondering(file, top_sand):
    """De laagopbouw is hier sterk vereenvoudigd: klei op zand."""
    cpt = bearing.Cpt.from_file(FOLDER / file)
    clay = bearing.Layer(top=cpt.ground_level, soil=bearing.Soil.CLAY, gamma_dry=15, gamma_sat=15, phi=17.5)
    sand = bearing.Layer(top=top_sand, soil=bearing.Soil.SAND, gamma_dry=18, gamma_sat=20, phi=32.5)
    return bearing.Profile.from_cpt(cpt, layers=[clay, sand], phreatic=-5.0,
                                    top_positive=top_sand, bottom_negative=top_sand)


model = bearing.BearingPileModel(
    profiles=[sondering("sondering_1.gef", -11.0), sondering("sondering_2.gef", -11.0)],
    piles=[bearing.PrefabHeipaal(name="Prefab 290x290", side=0.29)],
    tip_levels=[-13.0, -14.0, -15.0],
    options=bearing.Options(surcharge=5.0),
)

print(f"{'sond.':8}{'niveau':>8}{'Rb':>8}{'Rs':>8}{'Rc;d':>8}{'Fnk;d':>8}{'Rc;net;d':>10}")
for r in model.calculate():
    print(f"{r.cpt:8}{r.level:8.2f}{r.rb_cal_max:8.0f}{r.rs_cal_max:8.0f}"
          f"{r.rc_d:8.0f}{r.fnk_d:8.0f}{r.rc_net_d:10.0f}")
