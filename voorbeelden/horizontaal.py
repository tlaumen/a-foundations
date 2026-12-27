"""Voorbeeld: horizontaal belaste prefab paal, gescheurd en ongescheurd, vrij en ingeklemd."""
from a_foundations import druk, horizontaal

klei = druk.Layer(top=0.0, soil=druk.Soil.CLAY, gamma_dry=15, gamma_sat=15, phi=17.5)
zand = druk.Layer(top=-10.0, soil=druk.Soil.SAND, gamma_dry=18, gamma_sat=20, phi=32.5)
paal = druk.PrefabHeipaal(name="Prefab 400", zijde=0.40)
factoren = dict(gamma_phi=1.0, gamma_c=1.0)          # karakteristiek, zonder partiele factoren
lagen = [horizontaal.Layer.from_druk(klei, cohesion=5, k_top=5_600, **factoren),
         horizontaal.Layer.from_druk(zand, cohesion=0, k_top=55_000, **factoren)]

print(f"{'paal':14}{'kop':12}{'u kop [mm]':>12}{'M max [kNm]':>13}")
for gescheurd in (False, True):
    sectie = horizontaal.PileSection.from_druk(
        paal, bottom=-15.0, materiaal=horizontaal.Beton(gescheurd=gescheurd))
    for kop, steunen in (("vrij", []),
                         ("ingeklemd", [horizontaal.RigidSupport(level=0.0, translation=False,
                                                                 rotation=True)])):
        model = horizontaal.PaalHorizontaalModel(
            top=0.0, sections=[sectie], layers=lagen, water_level=-1.0,
            forces=[horizontaal.HorizontalForce(level=0.0, force=50)], rigid_supports=steunen)
        r = model.calculate()
        print(f"{'gescheurd' if gescheurd else 'ongescheurd':14}{kop:12}"
              f"{1000 * r.displacement[0]:12.1f}{abs(r.max_moment):13.1f}")
