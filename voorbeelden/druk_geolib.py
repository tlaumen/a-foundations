"""Voorbeeld: een D-Foundations-bestand via GEOLib inlezen en met a_foundations.druk doorrekenen.

    python druk_geolib.py [bestand.foi]
"""
import sys
from pathlib import Path

from geolib.models import DFoundationsModel

from a_foundations.druk import geolib as ga

standaard = Path(__file__).parents[1] / "tests" / "druk" / "benchmarks" / "Tutorial-4c.foi"
model = DFoundationsModel()
model.parse(Path(sys.argv[1]) if len(sys.argv) > 1 else standaard)

print(f"{'paal':18}{'sond.':10}{'niveau':>8}{'Rb':>8}{'Rs':>8}{'Rc;d':>8}{'Fnk;d':>8}{'Rc;net;d':>10}")
for r in ga.calculate(model):
    print(f"{r.pile:18}{r.cpt:10}{r.level:8.2f}{r.rb_cal_max:8.0f}{r.rs_cal_max:8.0f}"
          f"{r.rc_d:8.0f}{r.fnk_d:8.0f}{r.rc_net_d:10.0f}")
