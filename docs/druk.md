# Drukpalen: invoer

De voorbeelden gaan verder met `s1`, `paal` en de andere objecten uit de tutorial in de
[README](../README.md).

## Het model

Een `PaalDrukModel` bevat alle invoer van een berekening:

| Veld | Betekenis |
|---|---|
| `profielen` | sonderingen met bodemopbouw (`Profile`); het aantal bepaalt xi3 |
| `palen` | een of meer [paaltypen](#paaltypen) |
| `puntniveaus` | paalpuntniveaus in m; `druk.traject(top, bottom, step)` maakt een reeks |
| `opties` | factoren en belasting, zie [Opties](#opties); mag je weglaten |

`calculate()` geeft een lijst met een `Result` per paal, per sondering en per puntniveau, in die volgorde.
`to_geolib()` maakt er een [model voor D-Foundations](geolib.md#van-druk-naar-d-foundations) van. Elke
sondering en elke paal heeft een eigen naam nodig. Reken je maar een deel van de sonderingen door, geef
xi dan zelf op met `Options(xi=...)`.

Voor een enkele uitkomst is er ook de losse functie `bearing_capacity`:

```python
r = druk.bearing_capacity(s1, paal, -14.0, n_cpts=2)       # n_cpts: aantal sonderingen voor xi3
print(f"Rc;net;d {r.rc_net_d:.0f} kN")
```

```text
Rc;net;d 443 kN
```

## Paaltypen

Maten in m. De factoren alfa_p en alfa_s volgen uit het paaltype.

| Paal | Invoer | Norm |
|---|---|---|
| `PrefabHeipaal` | `zijde` | B1 |
| `Vibropaal` | `diameter_buis`, `diameter_voetplaat`, `trekmethode` | B2 heiend, B3 trillend |
| `SchroefpaalInGrondGevormd` | `diameter_schacht`, `diameter_punt`, `groutinjectie` | B4 |
| `SchroefpaalPrefabElementZonderGrout` | `diameter_schacht`, `diameter_punt` | S5 |
| `SchroefpaalPrefabElementMetGrout` | `diameter_schacht`, `diameter_punt` | als B4 |
| `Avegaarpaal` | `diameter` | B7 |
| `BoorpaalSteunvloeistof` | `diameter` | B8 |
| `BoorpaalMetCasing` | `diameter` | S7 |
| `StalenBuispaalMetPunt` | `diameter`, `diameter_voetplaat` (leeg = gelijk), `installatie` | S1 |
| `OpenStalenBuispaal` | `diameter`, `wanddikte`, `installatie` | S3 |
| `StalenProfiel` | `hoogte`, `breedte`, `lijfdikte`, `flensdikte`, `installatie` | S2 |
| `HoutenPaalRecht` | `diameter`, `installatie` | H1 |
| `HoutenPaalTaps` | `diameter_punt`, `tapsheid`, `installatie` | H2 |
| `AnkerpaalTypeA` | `diameter`, `afgeperst` | MA1 niet, MA2 wel afgeperst |
| `AnkerpaalTypeB` | `diameter`, `afgeperst` | MB1 niet, MB2 wel afgeperst |
| `AnkerpaalTypeC` | `diameter` | MC |
| `AnkerpaalTypeD` | `diameter` | MD |
| `AnkerpaalTypeE` | `diameter` | ME |
| `EigenPaal` | `geometrie`, `alpha_p`, `alpha_s`, `trillend`, `in_de_grond_gevormd` | - |

- `installatie` is verplicht bij staal en hout: `druk.Install.DRIVING` (heien), `VIBRATING` (trillen),
  `PRESSING` (drukken) of `JETTING` (spuiten).
- `tapsheid` is de toename van de diameter per meter boven de punt: 0,01 is 10 mm per meter.
- Elke paal kent verder `adhesion` (kleeflaag) en `qc3_reduction`. Behalve bij `EigenPaal` vervang je
  factoren uit de norm met `alpha_p`, `alpha_s` en `alpha_s_clay`, en neem je die van 2017 met
  `use_pre_2025=True`.
- De gebruikte factoren vind je in `paal.pile_class.factors`.

### Paalvoetvormfactor beta

Is de punt breder dan de schacht, dan berekent het pakket `beta`. Bij `Vibropaal`, `StalenBuispaalMetPunt`,
de schroefpalen en `EigenPaal` kun je hem ook zelf opgeven; dan geldt jouw waarde.

| Paal | Berekende beta |
|---|---|
| Schroefpaal met grout | 1,0: de ruimte boven de punt is met grout gevuld |
| Vibropaal, en schroefpaal in de grond gevormd zonder grout | 1,0 als (punt/buis)^2 hooguit 1,5 is, anders figuur 7.i |
| Overige palen | figuur 7.i van NEN 9997-1 |

De gebruikte waarde staat in `paal.paalvoetvormfactor` en in het resultaat, in `r.tip.beta`.

```python
buispaal = druk.StalenBuispaalMetPunt(
    name="Buis 273/290", diameter=0.273, diameter_voetplaat=0.290, installatie=druk.Install.DRIVING)

print(f"berekend {buispaal.paalvoetvormfactor:.2f}")
print(f"opgegeven {buispaal.replace(beta=0.95).paalvoetvormfactor:.2f}")
```

```text
berekend 0.88
opgegeven 0.95
```

`druk.base_shape_factor` geeft de waarde uit de figuur voor een willekeurige verhouding. Hoe die
is bepaald, staat onder [Figuur 7.i](druk-rekenregels.md#figuur-7i).

### Schroefpalen en de groutschil

`diameter_schacht` is altijd de buitendiameter van de **boorbuis of het prefab element**, dus zonder
grout. `diameter_punt` is de diameter van de schroefpunt.

`SchroefpaalInGrondGevormd` rekent standaard met grout; zet dat uit met `groutinjectie=False`. Met
grout, dus ook bij `SchroefpaalPrefabElementMetGrout`, gelden deze aannames:

- De groutschil heeft de gemiddelde diameter van schacht en punt: `(diameter_schacht + diameter_punt) / 2`.
  Daarmee rekent het pakket de schachtwrijving en de negatieve kleef.
- De puntweerstand rekent met `diameter_punt`.
- `beta` is 1,0.

```python
schroefpaal = druk.SchroefpaalPrefabElementMetGrout(
    name="Schroef 273/400", diameter_schacht=0.273, diameter_punt=0.40)

print(f"groutschil {1000 * schroefpaal.diameter_grout:.0f} mm")
print(f"{druk.bearing_capacity(s1, schroefpaal, -14.0).rc_net_d:.0f} kN")
```

```text
groutschil 336 mm
288 kN
```

### Eigen paal

Voor alles wat hierboven niet past, zoals een diepwandpaneel, is er `EigenPaal` met eigen factoren en
een vrije vorm.

```python
paneel = druk.EigenPaal(
    name="Paneel 0,6 x 2,0",
    geometrie=druk.Rechthoek(breedte=0.6, lengte=2.0),
    alpha_p=0.35, alpha_s=0.006,        # voorbeeldwaarden
    trillend=False,                     # True: installatie met trillingen (OCR-reductie)
    in_de_grond_gevormd=True,           # bepaalt de wandwrijving bij negatieve kleef
)
```

| `geometrie` | Maten |
|---|---|
| `Rond` | `diameter`; ook voor een buis met gesloten punt |
| `Rechthoek` | `breedte`, `lengte` |
| `OpenBuis` | `diameter`, `wanddikte` |
| `RondTaps` | `diameter_punt`, `tapsheid` |
| `RondMetVoet` | `diameter_schacht`, `diameter_punt`, `voethoogte` (standaard 0) |
| `RechthoekMetVoet` | `breedte_schacht`, `lengte_schacht`, `breedte_punt`, `lengte_punt`, `voethoogte` |
| `HProfiel` | `hoogte`, `breedte`, `lijfdikte`, `flensdikte` |

## Opties

Factoren en belasting staan in `Options`. Wat je niet opgeeft, houdt de standaardwaarde.

```python
opties = druk.Options(
    surcharge=10.0,       # bovenbelasting naast de paal [kPa]
    rigid=True,           # stijve constructie: xi gedeeld door 1,1
    group_area=4.0,       # paalgroep, raster 2 x 2 m: invloedsoppervlak per paal [m2]
)
r = druk.PaalDrukModel(profielen=[s1, s2], palen=[paal], puntniveaus=[-14.0], opties=opties).calculate()[0]
print(f"Rc;d {r.rc_d:.0f} kN, Fnk;d {r.fnk_d:.0f} kN, Rc;net;d {r.rc_net_d:.0f} kN")
```

```text
Rc;d 539 kN, Fnk;d 66 kN, Rc;net;d 473 kN
```

Verder in te stellen: `xi`, `gamma_b`, `gamma_s`, `gamma_fnk`, `qb_max`, `qcza_low` en `qcza_high`.

## Ontgraving

Is er na het sonderen ontgraven, geef dan het ontgravingsniveau op. De qc in zand en grind wordt
gereduceerd en de kleef begint pas onder dat niveau.

```python
bouwput = s1.replace(excavation_level=-7.0)
rand = bouwput.replace(excavation_method=druk.ExcavationMethod.BEGEMANN, edge_distance=2.0)

for naam, s in (("geen", s1), ("Safe NEN", bouwput), ("Begemann, 2 m uit de rand", rand)):
    print(f"{naam:26}{druk.bearing_capacity(s, paal, -14.0).rc_d:5.0f} kN")
```

```text
geen                        465 kN
Safe NEN                    388 kN
Begemann, 2 m uit de rand   411 kN
```

De volgorde van sonderen, ontgraven en installeren stel je in met `order`. Voor
overgeconsolideerd zand is er `ocr`.

## Losse onderdelen

`tip_resistance`, `shaft_resistance`, `negative_friction`, `group_negative_friction`,
`effective_stress` en `xi_factors` zijn ook afzonderlijk aan te roepen.

```python
punt = druk.tip_resistance(s1, paal, -14.0)
print(f"qb {punt.qb:.2f} MPa, maatgevend op {punt.depth:.1f} D onder de punt")
print(f"schacht {druk.shaft_resistance(s1, paal, -14.0):.0f} kN")
```

```text
qb 4.74 MPa, maatgevend op 3.3 D onder de punt
schacht 377 kN
```

## Metingen zonder bestand

Heb je de metingen al in Python, dan maak je de `Cpt` zelf. De rest blijft gelijk.

```python
eigen = druk.Cpt(name="S3", ground_level=0.0, z=[0.0, -9.9, -10.0, -25.0], qc=[0.6, 0.8, 11.0, 15.0])
```
