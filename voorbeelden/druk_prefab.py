"""Voorbeeld: twee sonderingen uit GEF-bestanden, een prefab paal 290x290, vaste puntniveaus."""
from pathlib import Path

from a_foundations import druk

MAP = Path(__file__).parent


def sondering(bestand, bovenkant_zand):
    """De laagopbouw is hier sterk vereenvoudigd: klei op zand."""
    cpt = druk.Cpt.from_file(MAP / bestand)
    klei = druk.Layer(top=cpt.ground_level, soil=druk.Soil.CLAY, gamma_dry=15, gamma_sat=15, phi=17.5)
    zand = druk.Layer(top=bovenkant_zand, soil=druk.Soil.SAND, gamma_dry=18, gamma_sat=20, phi=32.5)
    return druk.Profile.from_cpt(cpt, layers=[klei, zand], phreatic=-5.0,
                                 top_positive=bovenkant_zand, bottom_negative=bovenkant_zand)


sonderingen = [sondering("sondering_1.gef", -11.0), sondering("sondering_2.gef", -11.0)]
paal = druk.PrefabHeipaal(name="Prefab 290x290", zijde=0.29)
opties = druk.Options(rigid=False, surcharge=5.0)

print(f"{'sond.':8}{'niveau':>8}{'Rb':>8}{'Rs':>8}{'Rc;d':>8}{'Fnk;d':>8}{'Rc;net;d':>10}")
for s in sonderingen:
    for niveau in (-13.0, -14.0, -15.0):
        r = druk.bearing_capacity(s, paal, niveau, opties, n_cpts=len(sonderingen))
        print(f"{s.name:8}{niveau:8.2f}{r.rb_cal_max:8.0f}{r.rs_cal_max:8.0f}"
              f"{r.rc_d:8.0f}{r.fnk_d:8.0f}{r.rc_net_d:10.0f}")
