"""Lezer voor D-Foundations dumpbestanden (.fod): invoer plus berekende resultaten."""
import re
from pathlib import Path

from a_foundations import bearing as dp
from a_foundations.bearing.models import GenericPile, Shape

CODES = {
    0: "PREFAB_HEIPAAL", 1: "STALEN_BUISPAAL_MET_PUNT",
    2: "VIBROPAAL_HEIEND_GETROKKEN", 3: "VIBROPAAL_TRILLEND_GETROKKEN",
    4: "HOUTEN_PAAL_TAPS", 5: "HOUTEN_PAAL_RECHT", 6: "SCHROEFPAAL_IN_GROND_GEVORMD",
    7: "SCHROEFPAAL_IN_GROND_GEVORMD", 8: "OUD",
    9: "SCHROEFPAAL_PREFAB_ELEMENT_ZONDER_GROUT", 10: "STALEN_PROFIEL", 11: "AVEGAARPAAL",
    12: "BOORPAAL_STEUNVLOEISTOF", 13: "BOORPAAL_BLIJVENDE_CASING", 14: "OPEN_STALEN_BUISPAAL",
    16: "ANKERPAAL_TYPE_A_AFGEPERST", 17: "ANKERPAAL_TYPE_A_NIET_AFGEPERST",
    18: "ANKERPAAL_TYPE_B_AFGEPERST", 19: "ANKERPAAL_TYPE_B_NIET_AFGEPERST",
    20: "ANKERPAAL_TYPE_C", 21: "ANKERPAAL_TYPE_D", 22: "ANKERPAAL_TYPE_E"}


def blocks(text, name):
    n = re.escape(name)
    return re.findall(rf"^\[{n}\]\n(.*?)^\[END OF {n}\]", text, re.S | re.M)


def table(block):
    m = re.search(r"\[DATA\]\n(.*?)\[END OF DATA\]", block, re.S)
    return [re.findall(r"'[^']*'|\S+", l) for l in m.group(1).splitlines() if l.strip()] if m else []


def _num(line):
    return float(line.split(" : ")[0])


class Fod:
    def __init__(self, path):
        self.name = Path(path).stem
        t = Path(path).read_text("latin-1")
        self.text = t.replace("\r", "")
        t = self.text
        self.sub = int(blocks(t, "CALCULATIONTYPE")[0].splitlines()[1].split(":")[0])
        self.options = {}
        for l in blocks(t, "CALCULATION OPTIONS")[0].splitlines():
            if " : " in l:
                v, k = l.split(" : ", 1)
                self.options[k.split(" = ")[0].strip()] = float(v)
        self.profiles, self.meta = self._profiles()
        self.piles = self._piles()
        pos = table(blocks(t, "POSITIONS - BEARING PILES")[0])
        self.positions = pos
        self.surcharge = float(pos[0][4]) if pos else 0.0

    # ---------------------------------------------------------------- invoer
    def _profiles(self):
        t = self.text
        soils = []
        for b in blocks(t, "SOIL"):
            name, *rest = b.strip().split("\n")
            soils.append(dict(x.split("=", 1) for x in rest))
        cl = blocks(t, "CPT LIST")[0]
        cpts = [[(float(r[0]), float(r[1])) for r in table(b)] for b in blocks(cl, "MEASURED DATA")]
        orders = [int(b.split()[0]) for b in blocks(cl, "TIMEORDER TYPE")]
        lines = blocks(t, "PROFILES")[0].split("\n")
        profs, meta, i = [], [], 1
        for _ in range(int(lines[0].split("=")[0])):
            name = lines[i].strip()
            v = {}
            i += 1
            while "Number of layers" not in lines[i]:
                val, key = lines[i].split(" : ", 1)
                v[key.split(" = ")[0].split(" [")[0].strip()] = float(val)
                i += 1
            n = int(_num(lines[i]))
            i += 1
            layers = []
            red = int(v["Reduction type of cone resistance"])
            for _ in range(n):
                s = soils[int(_num(lines[i + 1]))]
                layers.append(dp.Layer(
                    top=_num(lines[i + 2]), soil=list(dp.Soil)[int(float(s["SoilSoilType"]))],
                    gamma_dry=float(s["SoilGamDry"]), gamma_sat=float(s["SoilGamWet"]),
                    phi=float(s["SoilPhi"]), d50=float(s["SoilDiameterD50"]),
                    qc_reduction=_num(lines[i + 6]) if red == 2 else 0.0))
                i += 7
            c = cpts[int(v["Matching CPT"])]
            profs.append(dp.Profile(
                name=name, z=[a for a, _ in c], qc=[b for _, b in c], layers=layers,
                phreatic=v["Phreatic level"], top_positive=v["Top of positive skin friction zone"],
                bottom_negative=v["Bottom of negative skin friction zone"],
                ocr=v["Overconsolidation ratio of bearing layer"],
                order=list(dp.Order)[orders[int(v["Matching CPT"])] - 1],
                excavation_level=v["Excavation level"], excavation_reduction=red != 2,
                excavation_method=dp.ExcavationMethod.BEGEMANN if red == 1
                else dp.ExcavationMethod.SAFE,
                edge_distance=v["Distance edge pile to excavation boundary"] if red == 1
                else None))
            if v["Top of positive skin friction zone"] == v["Pile tip level"]:
                profs[-1] = profs[-1].replace(top_positive=-1e9)   # D-Foundations: dan geen positieve kleef
            meta.append({"tip": v["Pile tip level"], "excavation": v["Excavation level"],
                         "order": orders[int(v["Matching CPT"])], "reduction": red})
        return profs, meta

    def _piles(self):
        body = blocks(self.text, "TYPES - BEARING PILES")[0].strip("\n").split("\n")[2:]
        raw = []
        for l in body:
            if " : " not in l:
                raw.append((l.strip(), {}))
            else:
                v, k = l.split(" : ", 1)
                raw[-1][1][re.sub(r"\s*\[.*", "", k.split(" = ")[0]).strip()] = float(v)
        return [self._pile(n, f) for n, f in raw]

    @staticmethod
    def _pile(name, f):
        t = int(f["Pile type"])
        S = Shape
        shape = list(S)[int(f["Shape"])]
        kw = dict(use_pre_2025=bool(f.get("Use pre 2025 alpha factors")),
                  install=[None, *dp.Install][int(f["Installation method"])])
        if t >= 28:
            ref = int(f["Pile type for execution factor sand/gravel"])
            kw["alpha_s"] = (f["Execution factor sand/gravel"] if ref == 30
                             else .009 if ref == 8 else dp.PileClass[CODES[ref]].factors.alpha_s)
            kw["alpha_p"] = f["Pile class factor"]
            if f["Pile type for execution factor clay/silt/peat"] == 1:
                kw["alpha_s_clay"] = f["Execution factor clay/silt/peat"]
            cls = (dp.PileClass.EIGEN_TRILLEND if t == 28 else dp.PileClass.EIGEN_TRILLINGSARM)
            kw["ground_formed"] = not f["User Defined piletype as Overig"]
        elif t == 8:                     # klasse die alleen in D-Foundations bestaat
            cls = dp.PileClass.EIGEN_TRILLINGSARM
            kw.update(alpha_p=.56, alpha_s=.009, ground_formed=False)
        else:
            cls = dp.PileClass[CODES[t]]
        if f.get("Factor beta overruled"):
            kw["beta"] = f["Factor beta user defined"]
        if f.get("Factor s overruled"):
            kw["s"] = f["Factor s user defined"]
        if f.get("Use manual reduction for qc;III"):
            kw["qc3_reduction"] = f["Reduction percentage qc;III"]
        sl = int(f["Slip Layer"])
        if sl:
            kw["adhesion"] = f["Characteristic adhesion"] if sl == 4 else {1: None, 2: 20.0, 3: 10.0}[sl]
        g = f.get
        if shape in (S.ROUND, S.ROUND_TAPERED):
            kw.update(d=f["Diameter"], taper=g("Increase in radius", 0.0))
        elif shape is S.RECTANGULAR or shape is S.SECTION:
            kw.update(a=f["Width"], b=f["Length"])
        elif shape in (S.ROUND_ENLARGED, S.ROUND_LOST_TIP, S.ROUND_DRIVEN_BASE):
            kw.update(d=f["Base diameter"], shaft_d=f["Pile diameter"], base_height=g("Base height", 0.0))
        elif shape is S.RECTANGULAR_ENLARGED:
            kw.update(a=f["Base width"], b=f["Base length"], shaft_a=f["Shaft width"],
                      shaft_b=f["Shaft length"], base_height=f["Base height"])
        elif shape in (S.ROUND_HOLLOW_CLOSED, S.ROUND_OPEN):
            kw.update(d=f["External diameter"], d_inner=f["Internal diameter"])
        elif shape is S.H_PROFILE:
            kw.update(a=f["Height H-shape"], b=f["Width H-shape"], web=f["Thickness web"],
                      flange=f["Thickness flange"])
        return GenericPile(name=name, pile_class=cls, shape=shape, **kw)

    # ---------------------------------------------------------------- resultaten
    def preliminary(self):
        """[(paalindex, sonderingindex, dict)] voor de voorontwerpopties."""
        b = blocks(self.text, "PRELIMINARY DESIGN RESULTS")
        if not b or self.sub not in (2, 3):
            return
        names = [p.name for p in self.piles]
        for p in blocks(b[0], "PILE"):
            name = re.search(r"PileName = (.*)", p).group(1).strip()
            g = lambda k: float(re.search(rf"{k}\s*=\s*(\S+)", p).group(1))
            for r in table(blocks(p, "ITERATION RESULTS")[0]):
                v = [float(x) for x in r[2:10]]
                yield names.index(name), int(r[1]) - 1, dict(
                    level=v[0], rb=v[1], rs=v[2], rc=v[3], rcd=v[4], fk=v[5], fd=v[6], net=v[7],
                    beta=g("BetaFactor"), s=g("SFactor"), xi=g("Ksi3Used"),
                    gb=g("GammaBUsed"), gs=g("GammaSUsed"))

    def verification(self):
        """[(sonderingindex, Rb;cal;max, Rs;cal;max)] uit de BGT-regel (gamma = 1): waarde x xi."""
        b = blocks(self.text, "MAX SHAFT AND POINT")
        if not b:
            return
        used3 = "IsKsi3Used = 1" in self.text
        g = lambda k: float(re.search(rf"{k}\s*=\s*(\S+)", self.text).group(1))
        xi = g("Ksi3Used")
        for r in table(b[0]):
            if r[1] == "GT2":
                yield int(r[0]) - 1, float(r[3]) * xi, float(r[2]) * xi, g_beta(self.text)

    def design(self):
        """[(sonderingindex, niveau, Rb;cal;max, Rs;cal;max)] uit "Verification, Design" (BGT)."""
        body = blocks(self.text, "VERIFICATION DESIGN RESULTS")[0]
        self.design_pile = next(p for p in self.piles if p.name == body.split("\n")[2].strip())
        for b in blocks(body, "ITERATION"):
            level = float(re.search(r"(\S+) = Depth", b).group(1))
            xi = float(re.search(r"Ksi3Used = (\S+)", b).group(1))
            lines = b.split("\n")
            for i, line in enumerate(lines):
                m = re.match(r"\s*(\S+)\s+(\S+)\s+\S+ = shaft; point; shaft\+point for GT2", line)
                if m:
                    yield int(lines[i - 1]) - 1, level, float(m[2]) * xi, float(m[1]) * xi


def g_beta(t):
    return (float(re.search(r"(\S+) = Pile point shape", t).group(1)),
            float(re.search(r"(\S+) = Factor influence", t).group(1)))
