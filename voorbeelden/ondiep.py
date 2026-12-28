"""Voorbeeld: strook naast een talud. Print de toetsen, en schrijft de uitdraai en figuren weg.

    python voorbeelden/ondiep.py [map]
"""
import sys
from pathlib import Path

from a_foundations import shallow

FOLDER = Path(sys.argv[1]) if len(sys.argv) > 1 else Path.cwd()

sand = shallow.SoilType(name="Zand", gamma_dry=18, gamma_sat=20, phi=32.5)
clay = shallow.SoilType(name="Klei", gamma_dry=16, gamma_sat=16, phi=25, cohesion=5, cu=40)
model = shallow.ShallowFoundationModel(
    layers=[shallow.Layer(top=0.0, soil=sand), shallow.Layer(top=-1.5, soil=clay),
            shallow.Layer(top=-3.5, soil=sand)],
    water_level=-1.0, foundation_level=-0.8, foundation=shallow.StripFooting(width=1.0, cast_in_situ=True),
    loads=[shallow.Load(name="V maximaal", V=70, H_b=5, M_b=6),
           shallow.Load(name="V gunstig", V=45, H_b=5, M_b=6)],
    slope=shallow.Slope(berm=1.0, length=5.0, height=1.8))
results = model.calculate()

print(shallow.check_table(results))
(FOLDER / "ondiep_uitdraai.txt").write_text(shallow.report(model, results), "utf-8")
shallow.plot_model(model).savefig(FOLDER / "ondiep_invoer.png", dpi=110, bbox_inches="tight")
shallow.plot_result(model, results[0]).savefig(FOLDER / "ondiep_resultaat.png", dpi=110, bbox_inches="tight")
