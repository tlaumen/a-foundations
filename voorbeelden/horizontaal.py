"""Voorbeeld: horizontaal belaste prefab paal, gescheurd en ongescheurd, vrij en ingeklemd."""
from a_foundations import bearing, lateral

clay = bearing.Layer(top=0.0, soil=bearing.Soil.CLAY, gamma_dry=15, gamma_sat=15, phi=17.5)
sand = bearing.Layer(top=-10.0, soil=bearing.Soil.SAND, gamma_dry=18, gamma_sat=20, phi=32.5)
pile = bearing.PrefabHeipaal(name="Prefab 400", side=0.40)
factors = dict(gamma_phi=1.0, gamma_c=1.0)          # karakteristiek, zonder partiele factoren
layers = [lateral.Layer.from_bearing(clay, cohesion=5, k_top=5_600, **factors),
          lateral.Layer.from_bearing(sand, cohesion=0, k_top=55_000, **factors)]

print(f"{'paal':14}{'kop':12}{'u kop [mm]':>12}{'M max [kNm]':>13}")
for cracked in (False, True):
    section = lateral.PileSection.from_bearing(
        pile, bottom=-15.0, material=lateral.Concrete(cracked=cracked))
    for kop, supports in (("vrij", []),
                          ("ingeklemd", [lateral.RigidSupport(level=0.0, translation=False,
                                                              rotation=True)])):
        model = lateral.LateralPileModel(
            top=0.0, sections=[section], layers=layers, water_level=-1.0,
            forces=[lateral.HorizontalForce(level=0.0, force=50)], rigid_supports=supports)
        r = model.calculate()
        print(f"{'gescheurd' if cracked else 'ongescheurd':14}{kop:12}"
              f"{1000 * r.displacement[0]:12.1f}{abs(r.max_moment):13.1f}")
