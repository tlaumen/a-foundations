# A-Foundations

Berekeningen voor funderingen in Python, met Pydantic-modellen voor alle invoer en uitvoer.

- `bearing`: draagkracht van drukpalen volgens NEN 9997-1, methode Koppejan. Getoetst aan D-Foundations 25.1.
- `lateral`: verplaatsing en momenten van een horizontaal belaste paal, met Brinch Hansen. Getoetst aan
  D-Sheet Piling.
- `shallow`: draagkracht van funderingen op staal (stroken en poeren) volgens NEN 9997-1, ook naast een talud.
  Getoetst aan D-Foundations.

Wat er nog komt, zoals trekpalen en zakkingen, staat in de [roadmap](https://github.com/tlaumen/a-foundations/blob/main/docs/roadmap.md).

    pip install a-foundations               # rekenen
    pip install "a-foundations[plot]"       # met figuren (matplotlib)

Python 3.11 of hoger. Eenheden: niveaus en maten in m (niveaus omlaag negatief), qc in MPa, spanningen in
kPa, volumieke gewichten in kN/m3, krachten in kN en hoeken in graden.

De code is Engels: namen, velden en foutmeldingen. De paaltypen houden hun Nederlandse naam uit de norm, en
figuren, tabellen en meldingen zijn Nederlands.

## Tutorial `bearing`

Een berekening bestaat uit drie stappen: lees de sondering in en voeg de bodemopbouw toe, beschrijf
de paal, en zet alles bij elkaar in een `BearingPileModel`.

### 1. De sondering

`Cpt.from_file` leest een GEF- of BRO-XML-bestand, uit een pad, bytes of een geopend bestand.

```python
from a_foundations import bearing

cpt = bearing.Cpt.from_file("voorbeelden/sondering_1.gef")
print(f"{cpt.name}: maaiveld {cpt.ground_level} m, {len(cpt.z)} metingen tot {cpt.z[-1]:.2f} m")
```

```text
CPT-01: maaiveld -4.25 m, 2021 metingen tot -24.41 m
```

De bodemopbouw, grondwaterstand en kleefzones geef je zelf op; die leidt het pakket niet uit de
sondering af. Samen met de sondering vormen ze een `Profile`.

```python
clay = bearing.Layer(
    top=cpt.ground_level,               # bovenkant; loopt door tot de volgende laag
    soil=bearing.Soil.CLAY,
    gamma_dry=15, gamma_sat=15,         # volumiek gewicht droog en verzadigd
    phi=17.5,                           # hoek van inwendige wrijving
)
sand = bearing.Layer(top=-11.0, soil=bearing.Soil.SAND, gamma_dry=18, gamma_sat=20, phi=32.5)

s1 = bearing.Profile.from_cpt(
    cpt,
    layers=[clay, sand],                # van boven naar beneden
    phreatic=-5.0,                      # grondwaterstand
    top_positive=-11.0,                 # vanaf hier positieve kleef
    bottom_negative=-11.0,              # tot hier negatieve kleef
)
```

- Laagniveaus zijn ten opzichte van dezelfde referentie als het maaiveld (meestal NAP), geen dieptes.
- De sondering moet minstens tot 0,7 keer de paaldiameter onder de punt reiken, en voor een volledige
  beoordeling tot 4 keer. De kern waarschuwt niet als hij tussen die twee grenzen stopt.
- Staat er een grondwaterstand in het bestand, dan vind je die in `cpt.groundwater_level`. Controleer
  hem: in GEF-bestanden staat vaak 0 onder maaiveld als hij niet is gemeten.
- Boven de eerste meting, bijvoorbeeld na voorboren, rekent de kern met de eerste qc.

### 2. De paal

Elk paaltype heeft een eigen klasse, met alleen de invoer die daarbij hoort. Een overzicht staat
in [docs/druk.md](https://github.com/tlaumen/a-foundations/blob/main/docs/druk.md#paaltypen).

```python
pile = bearing.PrefabHeipaal(name="Prefab 290x290", side=0.29)
```

### 3. De berekening

```python
bearing_model = bearing.BearingPileModel(profiles=[s1], piles=[pile], tip_levels=[-14.0])
r = bearing_model.calculate()[0]            # een Result per paal, sondering en puntniveau

print(f"Rb;cal;max {r.rb_cal_max:6.0f} kN")
print(f"Rs;cal;max {r.rs_cal_max:6.0f} kN")
print(f"Rc;d       {r.rc_d:6.0f} kN")
print(f"Fnk;d      {r.fnk_d:6.0f} kN")
print(f"Rc;net;d   {r.rc_net_d:6.0f} kN")
```

```text
Rb;cal;max    399 kN
Rs;cal;max    377 kN
Rc;d          465 kN
Fnk;d          47 kN
Rc;net;d      418 kN
```

| Veld van `Result` | Betekenis |
|---|---|
| `rb_cal_max`, `rs_cal_max`, `rc_cal_max` | berekende puntweerstand, schachtweerstand en hun som |
| `rc_d` | rekenwaarde van de draagkracht |
| `fnk_k`, `fnk_d` | negatieve kleef, karakteristiek en rekenwaarde |
| `rc_net_d` | `rc_d` min `fnk_d` |
| `cpt`, `pile`, `level` | sondering, paal en puntniveau |
| `tip` | tussenresultaten: `qb`, `qc1`, `qc2`, `qc3` [MPa], `depth` (diepte onder de punt, in D) en `beta` |

### Meer sonderingen en puntniveaus

Modellen zijn onveranderlijk; `replace` maakt een gecontroleerde kopie. Het aantal sonderingen in het
model bepaalt xi3. De berekening blijft per sondering.

```python
cpt2 = bearing.Cpt.from_file("voorbeelden/sondering_2.gef")
s2 = bearing.Profile.from_cpt(
    cpt2,
    layers=[clay.replace(top=cpt2.ground_level), sand],
    phreatic=-5.0, top_positive=-11.0, bottom_negative=-11.0,
)
bearing_model = bearing_model.replace(profiles=[s1, s2], tip_levels=[-13.0, -14.0, -15.0])

for r in bearing_model.calculate():
    print(f"{r.pile}  {r.cpt:6}  {r.level:6.1f} m  {r.rc_net_d:5.0f} kN")
```

```text
Prefab 290x290  CPT-01   -13.0 m    399 kN
Prefab 290x290  CPT-01   -14.0 m    443 kN
Prefab 290x290  CPT-01   -15.0 m    503 kN
Prefab 290x290  108      -13.0 m    183 kN
Prefab 290x290  108      -14.0 m    278 kN
Prefab 290x290  108      -15.0 m    464 kN
```

### Tabellen en figuren

`bearing.level_range` maakt een reeks puntniveaus. Een model kan ook meer palen bevatten.

```python
piles = [pile, bearing.PrefabHeipaal(name="Prefab 350x350", side=0.35)]
bearing_model = bearing_model.replace(piles=piles, tip_levels=bearing.level_range(-12.0, -20.0, 0.5))
results = bearing_model.calculate()

tables = bearing.capacity_tables(results)            # polars-tabel per (paal, sondering)
table = tables["Prefab 350x350", "CPT-01"]
print(*(f"{column:>11}" for column in table.columns))
for row in table.head(3).iter_rows():
    print(*(f"{value:11.1f}" for value in row))

fig = bearing.plot_profile(s1)                            # grond, qc, Rf, kleefzones
fig = bearing.plot_capacity(s1, results)                  # Rc;cal;max per paal
```

```text
     Niveau  Rb;cal;max  Rs;cal;max        Rc;d       Fnk;d    Rc;net;d
      -12.0       448.8        92.7       341.9        56.6       285.3
      -12.5       692.7       158.2       537.2        56.6       480.6
      -13.0       672.3       257.2       586.8        56.6       530.2
```

![Draagvermogen per paal over de diepte](https://raw.githubusercontent.com/tlaumen/a-foundations/main/docs/img/druk_draagvermogen.png)

Alles over [tabellen en figuren](https://github.com/tlaumen/a-foundations/blob/main/docs/figuren.md).

### Opslaan en naar D-Foundations

```python
text = bearing_model.model_dump_json()                    # de hele berekening als JSON
assert bearing.BearingPileModel.model_validate_json(text) == bearing_model
```

Met `pip install "a-foundations[geolib]"` maak je er een bestand voor D-Foundations van:

    from pathlib import Path

    bearing_model.to_geolib().serialize(Path("som.foi"))

Meer daarover in [docs/geolib.md](https://github.com/tlaumen/a-foundations/blob/main/docs/geolib.md#van-bearing-naar-d-foundations).

Hierna: [opties, paalgroep, ontgraving en alle paaltypen](https://github.com/tlaumen/a-foundations/blob/main/docs/druk.md).

## Tutorial `lateral`

Deze tutorial gebruikt dezelfde grond en paal als hierboven.

### 1. De grondlagen

Vul de lagen van `bearing` aan met cohesie, beddingsconstante k en partiele factoren. Die factoren zijn
verplicht; 1,0 betekent geen reductie.

```python
from a_foundations import lateral

layers = [
    lateral.Layer.from_bearing(clay, cohesion=5, k_top=5_600, gamma_phi=1.0, gamma_c=1.0),
    lateral.Layer.from_bearing(sand, cohesion=0, k_top=55_000, gamma_phi=1.0, gamma_c=1.0),
]
```

### 2. De paal

EI en de breedte volgen uit de paal en het materiaal. Bij beton kies je gescheurd of ongescheurd.

```python
section = lateral.PileSection.from_bearing(
    pile, bottom=-14.0, material=lateral.Concrete(cracked=False))
print(*section.notes, sep="\n")          # hoe de waarden zijn bepaald
```

```text
betonklasse niet opgegeven, C45/55 aangenomen (gangbaar voor prefab heipalen)
EI = 21385 kNm2 (Ecm C45/55 = 36.3 GPa, I = 5.894e-04 m4, ongescheurd; zonder kruip en wapening)
breedte = 0.290 m (zijde van de paal)
```

Zelf invullen kan met
`lateral.PileSection(bottom=-14.0, EI=21_000, width=0.29)`.

### 3. De berekening

```python
model = lateral.LateralPileModel(
    top=-4.25,                          # paalkop, hier op maaiveld
    sections=[section],
    layers=layers,
    water_level=-5.0,
    forces=[lateral.HorizontalForce(level=-4.25, force=20)],
    normal_force=300,                   # druk positief, telt mee als tweede-orde-effect
)
r = model.calculate()

print(f"verplaatsing kop {1000 * r.displacement[0]:5.1f} mm")
print(f"grootste moment  {abs(r.max_moment):5.1f} kNm")
print(f"mobilisatie grond {max(r.mobilisation):4.0%}")
```

```text
verplaatsing kop   9.4 mm
grootste moment   18.6 kNm
mobilisatie grond  59%
```

Gescheurd beton geeft meer verplaatsing, ongescheurd meestal meer moment. Reken daarom beide door:

```python
cracked = lateral.PileSection.from_bearing(
    pile, bottom=-14.0, material=lateral.Concrete(cracked=True))
r2 = model.replace(sections=[cracked]).calculate()
print(f"{1000 * r2.displacement[0]:.1f} mm en {abs(r2.max_moment):.1f} kNm")
```

```text
12.9 mm en 14.7 kNm
```

### 4. Figuren

```python
fig = lateral.plot_stiffness(model, cpt)                  # grond, qc en k
fig = lateral.plot_result(model, r)                       # paal, verplaatsing en moment
```

![Paal, verplaatsing en moment over de diepte](https://raw.githubusercontent.com/tlaumen/a-foundations/main/docs/img/horizontaal_resultaat.png)

Hierna: [omzetten van en naar `bearing`, materialen, steunpunten en het rekenmodel](https://github.com/tlaumen/a-foundations/blob/main/docs/horizontaal.md).

## Tutorial `shallow`

Een `ShallowFoundationModel` bevat de grond, de fundering en een of meer belastingcombinaties. Geef V en H op als
rekenwaarde; de kern past geen belastingfactoren toe.

```python
from a_foundations import shallow

sand = shallow.SoilType(name="Zand", gamma_dry=18, gamma_sat=20, phi=32.5)
clay = shallow.SoilType(name="Klei", gamma_dry=16, gamma_sat=16, phi=20, cohesion=5, cu=40)

strip = shallow.ShallowFoundationModel(
    layers=[shallow.Layer(top=0.0, soil=sand), shallow.Layer(top=-1.5, soil=clay)],
    water_level=-1.0,
    foundation_level=-0.8,
    foundation=shallow.StripFooting(width=1.0, cast_in_situ=True),
    loads=[shallow.Load(name="ugt", V=120, H_b=10)],     # kN per meter strook
)
results = strip.calculate()             # een Result per belastingcombinatie
print(shallow.check_table(results))
```

```text
Belasting ugt: voldoet

Toets                     Niveau [m]  Ed [kN]  Rd [kN]  u.c.  Oordeel
-----------------------------------------------------------------------
Draagkracht gedraineerd        -0.80    120.0    180.7  0.66  voldoet
Schuiven gedraineerd           -0.80     10.0     66.5  0.15  voldoet
Doorponsen gedraineerd         -1.50    129.4    149.4  0.87  voldoet *
Doorponsen ongedraineerd       -1.50    129.4    176.8  0.73  voldoet
Schuiven gedraineerd           -1.50     10.0     40.7  0.25  voldoet
Schuiven ongedraineerd         -1.50     10.0     32.2  0.31  voldoet
* maatgevend
```

`shallow.report(strip, results)` geeft daarnaast alle gebruikte waarden als tekst: de gemiddelde phi', de
invloedsdiepte en -breedte, het talud en alle factoren. Figuren van de invoer en het resultaat:

```python
fig = shallow.plot_model(strip)
fig = shallow.plot_result(strip, results[0])
```

![Fundering op staal met invloedsgebied en toetsen](https://raw.githubusercontent.com/tlaumen/a-foundations/main/docs/img/ondiep_resultaat.png)

Zakking en squeezing worden niet getoetst. Hierna: [taluds, poeren, meldingen](https://github.com/tlaumen/a-foundations/blob/main/docs/ondiep.md)
en [wat er nog gevalideerd moet worden](https://github.com/tlaumen/a-foundations/blob/main/docs/ondiep-rekenregels.md#te-valideren).

## Documentatie

| Onderwerp | |
|---|---|
| Drukpalen: paaltypen, opties, paalgroep, ontgraving | [docs/druk.md](https://github.com/tlaumen/a-foundations/blob/main/docs/druk.md) |
| Drukpalen: rekenregels, beperkingen en benchmarks | [docs/druk-rekenregels.md](https://github.com/tlaumen/a-foundations/blob/main/docs/druk-rekenregels.md) |
| Horizontaal belaste palen | [docs/horizontaal.md](https://github.com/tlaumen/a-foundations/blob/main/docs/horizontaal.md) |
| Funderingen op staal | [docs/ondiep.md](https://github.com/tlaumen/a-foundations/blob/main/docs/ondiep.md) |
| Funderingen op staal: rekenregels, aannames en benchmarks | [docs/ondiep-rekenregels.md](https://github.com/tlaumen/a-foundations/blob/main/docs/ondiep-rekenregels.md) |
| Tabellen en figuren | [docs/figuren.md](https://github.com/tlaumen/a-foundations/blob/main/docs/figuren.md) |
| REST API en JSON | [docs/rest-api.md](https://github.com/tlaumen/a-foundations/blob/main/docs/rest-api.md) |
| Van en naar d-geolib (D-Foundations, D-Sheet Piling) | [docs/geolib.md](https://github.com/tlaumen/a-foundations/blob/main/docs/geolib.md) |
| Ontwikkelen en testen | [docs/ontwikkelen.md](https://github.com/tlaumen/a-foundations/blob/main/docs/ontwikkelen.md) |
| Roadmap: wat er nog komt | [docs/roadmap.md](https://github.com/tlaumen/a-foundations/blob/main/docs/roadmap.md) |
| Wijzigingen per versie | [CHANGELOG.md](https://github.com/tlaumen/a-foundations/blob/main/CHANGELOG.md) |

Lees voor een ontwerp in elk geval wat er niet is getoetst: [`bearing`](https://github.com/tlaumen/a-foundations/blob/main/docs/druk-rekenregels.md#let-op),
[`lateral`](https://github.com/tlaumen/a-foundations/blob/main/docs/horizontaal.md#let-op) en
[`shallow`](https://github.com/tlaumen/a-foundations/blob/main/docs/ondiep-rekenregels.md#te-valideren). Losse scripts staan in
[`voorbeelden/`](https://github.com/tlaumen/a-foundations/tree/main/voorbeelden).

## Licentie
(c) 2026 Tom Laumen, [ARI.engineer](https://ari.engineer). AGPL-3.0-or-later, zie `LICENSE`.

De benchmarkbestanden in `tests` zijn (c) Deltares en vallen onder de MIT-licentie, zie
`LICENSE-GEOLib.txt` in die mappen. De voorbeeldsonderingen komen uit pygef (MIT), zie
`LICENSE-pygef.txt` naast die bestanden.
