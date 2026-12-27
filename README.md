# A-Foundations

Berekeningen voor funderingspalen in Python, met Pydantic-modellen voor alle invoer en uitvoer.

- `druk`: draagkracht van drukpalen volgens NEN 9997-1, methode Koppejan. Getoetst aan D-Foundations 25.1.
- `horizontaal`: verplaatsing en momenten van een horizontaal belaste paal, met Brinch Hansen. Getoetst aan
  D-Sheet Piling.

Een module voor trekpalen volgt later.

    pip install a-foundations               # rekenen
    pip install "a-foundations[plot]"       # met figuren (matplotlib)

Python 3.11 of hoger. Eenheden: niveaus en maten in m (niveaus omlaag negatief), qc in MPa, spanningen in
kPa, volumieke gewichten in kN/m3, krachten in kN en hoeken in graden.

## Tutorial `druk`

Een berekening bestaat uit drie stappen: lees de sondering in en voeg de bodemopbouw toe, beschrijf
de paal, en zet alles bij elkaar in een `PaalDrukModel`.

### 1. De sondering

`Cpt.from_file` leest een GEF- of BRO-XML-bestand, uit een pad, bytes of een geopend bestand.

```python
from a_foundations import druk

cpt = druk.Cpt.from_file("voorbeelden/sondering_1.gef")
print(f"{cpt.name}: maaiveld {cpt.ground_level} m, {len(cpt.z)} metingen tot {cpt.z[-1]:.2f} m")
```

```text
CPT-01: maaiveld -4.25 m, 2021 metingen tot -24.41 m
```

De bodemopbouw, grondwaterstand en kleefzones geef je zelf op; die leidt het pakket niet uit de
sondering af. Samen met de sondering vormen ze een `Profile`.

```python
klei = druk.Layer(
    top=cpt.ground_level,               # bovenkant; loopt door tot de volgende laag
    soil=druk.Soil.CLAY,
    gamma_dry=15, gamma_sat=15,         # volumiek gewicht droog en verzadigd
    phi=17.5,                           # hoek van inwendige wrijving
)
zand = druk.Layer(top=-11.0, soil=druk.Soil.SAND, gamma_dry=18, gamma_sat=20, phi=32.5)

s1 = druk.Profile.from_cpt(
    cpt,
    layers=[klei, zand],                # van boven naar beneden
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
paal = druk.PrefabHeipaal(name="Prefab 290x290", zijde=0.29)
```

### 3. De berekening

```python
drukmodel = druk.PaalDrukModel(profielen=[s1], palen=[paal], puntniveaus=[-14.0])
r = drukmodel.calculate()[0]            # een Result per paal, sondering en puntniveau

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
cpt2 = druk.Cpt.from_file("voorbeelden/sondering_2.gef")
s2 = druk.Profile.from_cpt(
    cpt2,
    layers=[klei.replace(top=cpt2.ground_level), zand],
    phreatic=-5.0, top_positive=-11.0, bottom_negative=-11.0,
)
drukmodel = drukmodel.replace(profielen=[s1, s2], puntniveaus=[-13.0, -14.0, -15.0])

for r in drukmodel.calculate():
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

`druk.traject` maakt een reeks puntniveaus. Een model kan ook meer palen bevatten.

```python
palen = [paal, druk.PrefabHeipaal(name="Prefab 350x350", zijde=0.35)]
drukmodel = drukmodel.replace(palen=palen, puntniveaus=druk.traject(-12.0, -20.0, 0.5))
resultaten = drukmodel.calculate()

tabellen = druk.capacity_tables(resultaten)            # polars-tabel per (paal, sondering)
tabel = tabellen["Prefab 350x350", "CPT-01"]
print(*(f"{kolom:>11}" for kolom in tabel.columns))
for rij in tabel.head(3).iter_rows():
    print(*(f"{waarde:11.1f}" for waarde in rij))

fig = druk.plot_profile(s1)                            # grond, qc, Rf, kleefzones
fig = druk.plot_capacity(s1, resultaten)               # Rc;cal;max per paal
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
tekst = drukmodel.model_dump_json()                    # de hele berekening als JSON
assert druk.PaalDrukModel.model_validate_json(tekst) == drukmodel
```

Met `pip install "a-foundations[geolib]"` maak je er een bestand voor D-Foundations van:

    from pathlib import Path

    drukmodel.to_geolib().serialize(Path("som.foi"))

Meer daarover in [docs/geolib.md](https://github.com/tlaumen/a-foundations/blob/main/docs/geolib.md#van-druk-naar-d-foundations).

Hierna: [opties, paalgroep, ontgraving en alle paaltypen](https://github.com/tlaumen/a-foundations/blob/main/docs/druk.md).

## Tutorial `horizontaal`

Deze tutorial gebruikt dezelfde grond en paal als hierboven.

### 1. De grondlagen

Vul de lagen van `druk` aan met cohesie, beddingsconstante k en partiele factoren. Die factoren zijn
verplicht; 1,0 betekent geen reductie.

```python
from a_foundations import horizontaal

lagen = [
    horizontaal.Layer.from_druk(klei, cohesion=5, k_top=5_600, gamma_phi=1.0, gamma_c=1.0),
    horizontaal.Layer.from_druk(zand, cohesion=0, k_top=55_000, gamma_phi=1.0, gamma_c=1.0),
]
```

### 2. De paal

EI en de breedte volgen uit de paal en het materiaal. Bij beton kies je gescheurd of ongescheurd.

```python
sectie = horizontaal.PileSection.from_druk(
    paal, bottom=-14.0, materiaal=horizontaal.Beton(gescheurd=False))
print(*sectie.notes, sep="\n")          # hoe de waarden zijn bepaald
```

```text
betonklasse niet opgegeven, C45/55 aangenomen (gangbaar voor prefab heipalen)
EI = 21385 kNm2 (Ecm C45/55 = 36.3 GPa, I = 5.894e-04 m4, ongescheurd; zonder kruip en wapening)
breedte = 0.290 m (zijde van de paal)
```

Zelf invullen kan met
`horizontaal.PileSection(bottom=-14.0, EI=21_000, width=0.29)`.

### 3. De berekening

```python
model = horizontaal.PaalHorizontaalModel(
    top=-4.25,                          # paalkop, hier op maaiveld
    sections=[sectie],
    layers=lagen,
    water_level=-5.0,
    forces=[horizontaal.HorizontalForce(level=-4.25, force=20)],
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
gescheurd = horizontaal.PileSection.from_druk(
    paal, bottom=-14.0, materiaal=horizontaal.Beton(gescheurd=True))
r2 = model.replace(sections=[gescheurd]).calculate()
print(f"{1000 * r2.displacement[0]:.1f} mm en {abs(r2.max_moment):.1f} kNm")
```

```text
12.9 mm en 14.7 kNm
```

### 4. Figuren

```python
fig = horizontaal.plot_stiffness(model, cpt)           # grond, qc en k
fig = horizontaal.plot_result(model, r)                # paal, verplaatsing en moment
```

![Paal, verplaatsing en moment over de diepte](https://raw.githubusercontent.com/tlaumen/a-foundations/main/docs/img/horizontaal_resultaat.png)

Hierna: [omzetten van en naar `druk`, materialen, steunpunten en het rekenmodel](https://github.com/tlaumen/a-foundations/blob/main/docs/horizontaal.md).

## Documentatie

| Onderwerp | |
|---|---|
| Drukpalen: paaltypen, opties, paalgroep, ontgraving | [docs/druk.md](https://github.com/tlaumen/a-foundations/blob/main/docs/druk.md) |
| Drukpalen: rekenregels, beperkingen en benchmarks | [docs/druk-rekenregels.md](https://github.com/tlaumen/a-foundations/blob/main/docs/druk-rekenregels.md) |
| Horizontaal belaste palen | [docs/horizontaal.md](https://github.com/tlaumen/a-foundations/blob/main/docs/horizontaal.md) |
| Tabellen en figuren | [docs/figuren.md](https://github.com/tlaumen/a-foundations/blob/main/docs/figuren.md) |
| REST API en JSON | [docs/rest-api.md](https://github.com/tlaumen/a-foundations/blob/main/docs/rest-api.md) |
| Van en naar d-geolib (D-Foundations, D-Sheet Piling) | [docs/geolib.md](https://github.com/tlaumen/a-foundations/blob/main/docs/geolib.md) |
| Ontwikkelen en testen | [docs/ontwikkelen.md](https://github.com/tlaumen/a-foundations/blob/main/docs/ontwikkelen.md) |
| Wijzigingen per versie | [CHANGELOG.md](https://github.com/tlaumen/a-foundations/blob/main/CHANGELOG.md) |

Lees voor een ontwerp in elk geval wat er niet is getoetst: [`druk`](https://github.com/tlaumen/a-foundations/blob/main/docs/druk-rekenregels.md#let-op) en
[`horizontaal`](https://github.com/tlaumen/a-foundations/blob/main/docs/horizontaal.md#let-op). Losse scripts staan in
[`voorbeelden/`](https://github.com/tlaumen/a-foundations/tree/main/voorbeelden).

## Licentie
(c) 2026 Tom Laumen, [ARI.engineer](https://ari.engineer). AGPL-3.0-or-later, zie `LICENSE`.

De benchmarkbestanden in `tests` zijn (c) Deltares en vallen onder de MIT-licentie, zie
`LICENSE-GEOLib.txt` in die mappen. De voorbeeldsonderingen komen uit pygef (MIT), zie
`LICENSE-pygef.txt` naast die bestanden.
