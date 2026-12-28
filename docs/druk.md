# Drukpalen: invoer

De voorbeelden gaan verder met `s1`, `pile` en de andere objecten uit de tutorial in de
[README](../README.md).

## Het model

Een `BearingPileModel` bevat alle invoer van een berekening:

| Veld | Betekenis |
|---|---|
| `profiles` | sonderingen met bodemopbouw (`Profile`); het aantal bepaalt xi3 |
| `piles` | een of meer [paaltypen](#paaltypen) |
| `tip_levels` | paalpuntniveaus in m; `bearing.level_range(top, bottom, step)` maakt een reeks |
| `options` | factoren en belasting, zie [Opties](#opties); mag je weglaten |

`calculate()` geeft een lijst met een `Result` per paal, per sondering en per puntniveau, in die volgorde.
`to_geolib()` maakt er een [model voor D-Foundations](geolib.md#van-bearing-naar-d-foundations) van. Elke
sondering en elke paal heeft een eigen naam nodig. Reken je maar een deel van de sonderingen door, geef
xi dan zelf op met `Options(xi=...)`.

Voor een enkele uitkomst is er ook de losse functie `bearing_capacity`:

```python
r = bearing.bearing_capacity(s1, pile, -14.0, n_cpts=2)       # n_cpts: aantal sonderingen voor xi3
print(f"Rc;net;d {r.rc_net_d:.0f} kN")
```

```text
Rc;net;d 443 kN
```

## Paaltypen

Maten in m. De factoren alfa_p en alfa_s volgen uit het paaltype.

| Paal | Invoer | Norm |
|---|---|---|
| `PrefabHeipaal` | `side` | B1 |
| `Vibropaal` | `casing_diameter`, `base_plate_diameter`, `extraction_method` | B2 heiend, B3 trillend |
| `SchroefpaalInGrondGevormd` | `shaft_diameter`, `tip_diameter`, `grout_injection` | B4 |
| `SchroefpaalPrefabElementZonderGrout` | `shaft_diameter`, `tip_diameter` | S5 |
| `SchroefpaalPrefabElementMetGrout` | `shaft_diameter`, `tip_diameter` | als B4 |
| `Avegaarpaal` | `diameter` | B7 |
| `BoorpaalSteunvloeistof` | `diameter` | B8 |
| `BoorpaalMetCasing` | `diameter` | S7 |
| `StalenBuispaalMetPunt` | `diameter`, `base_plate_diameter` (leeg = gelijk), `installation` | S1 |
| `OpenStalenBuispaal` | `diameter`, `wall_thickness`, `installation` | S3 |
| `StalenProfiel` | `height`, `width`, `web_thickness`, `flange_thickness`, `installation` | S2 |
| `HoutenPaalRecht` | `diameter`, `installation` | H1 |
| `HoutenPaalTaps` | `tip_diameter`, `taper`, `installation` | H2 |
| `AnkerpaalTypeA` | `diameter`, `pressure_grouted` | MA1 niet, MA2 wel afgeperst |
| `AnkerpaalTypeB` | `diameter`, `pressure_grouted` | MB1 niet, MB2 wel afgeperst |
| `AnkerpaalTypeC` | `diameter` | MC |
| `AnkerpaalTypeD` | `diameter` | MD |
| `AnkerpaalTypeE` | `diameter` | ME |
| `CustomPile` | `geometry`, `alpha_p`, `alpha_s`, `vibrating`, `cast_in_situ` | - |

- `installation` is verplicht bij staal en hout: `bearing.Install.DRIVING` (heien), `VIBRATING` (trillen),
  `PRESSING` (drukken) of `JETTING` (spuiten).
- `taper` is de toename van de diameter per meter boven de punt: 0,01 is 10 mm per meter.
- Elke paal kent verder `adhesion` (kleeflaag) en `qc3_reduction`. Behalve bij `CustomPile` vervang je
  factoren uit de norm met `alpha_p`, `alpha_s` en `alpha_s_clay`, en neem je die van 2017 met
  `use_pre_2025=True`.
- De gebruikte factoren vind je in `pile.pile_class.factors`.

### Paalvoetvormfactor beta

Is de punt breder dan de schacht, dan berekent het pakket `beta`. Bij `Vibropaal`, `StalenBuispaalMetPunt`,
de schroefpalen en `CustomPile` kun je hem ook zelf opgeven; dan geldt jouw waarde.

| Paal | Berekende beta |
|---|---|
| Schroefpaal met grout | 1,0: de ruimte boven de punt is met grout gevuld |
| Vibropaal, en schroefpaal in de grond gevormd zonder grout | 1,0 als (punt/buis)^2 hooguit 1,5 is, anders figuur 7.i |
| Overige palen | figuur 7.i van NEN 9997-1 |

De gebruikte waarde staat in `pile.base_shape_factor` en in het resultaat, in `r.tip.beta`.

```python
tube_pile = bearing.StalenBuispaalMetPunt(
    name="Buis 273/290", diameter=0.273, base_plate_diameter=0.290, installation=bearing.Install.DRIVING)

print(f"berekend {tube_pile.base_shape_factor:.2f}")
print(f"opgegeven {tube_pile.replace(beta=0.95).base_shape_factor:.2f}")
```

```text
berekend 0.88
opgegeven 0.95
```

`bearing.base_shape_factor` geeft de waarde uit de figuur voor een willekeurige verhouding. Hoe die
is bepaald, staat onder [Figuur 7.i](druk-rekenregels.md#figuur-7i).

### Schroefpalen en de groutschil

`shaft_diameter` is altijd de buitendiameter van de **boorbuis of het prefab element**, dus zonder
grout. `tip_diameter` is de diameter van de schroefpunt.

`SchroefpaalInGrondGevormd` rekent standaard met grout; zet dat uit met `grout_injection=False`. Met
grout, dus ook bij `SchroefpaalPrefabElementMetGrout`, gelden deze aannames:

- De groutschil heeft de gemiddelde diameter van schacht en punt: `(diameter_schacht + diameter_punt) / 2`.
  Daarmee rekent het pakket de schachtwrijving en de negatieve kleef.
- De puntweerstand rekent met `tip_diameter`.
- `beta` is 1,0.

```python
screw_pile = bearing.SchroefpaalPrefabElementMetGrout(
    name="Schroef 273/400", shaft_diameter=0.273, tip_diameter=0.40)

print(f"groutschil {1000 * screw_pile.grout_diameter:.0f} mm")
print(f"{bearing.bearing_capacity(s1, screw_pile, -14.0).rc_net_d:.0f} kN")
```

```text
groutschil 336 mm
288 kN
```

### Eigen paal

Voor alles wat hierboven niet past, zoals een diepwandpaneel, is er `CustomPile` met eigen factoren en
een vrije vorm.

```python
panel = bearing.CustomPile(
    name="Paneel 0,6 x 2,0",
    geometry=bearing.Rectangular(width=0.6, length=2.0),
    alpha_p=0.35, alpha_s=0.006,        # voorbeeldwaarden
    vibrating=False,                    # True: installatie met trillingen (OCR-reductie)
    cast_in_situ=True,                  # bepaalt de wandwrijving bij negatieve kleef
)
```

| `geometry` | Maten |
|---|---|
| `Round` | `diameter`; ook voor een buis met gesloten punt |
| `Rectangular` | `width`, `length` |
| `TubularPile` | `diameter`, `wall_thickness` |
| `RoundTapered` | `tip_diameter`, `taper` |
| `RoundWithBase` | `shaft_diameter`, `tip_diameter`, `base_height` (standaard 0) |
| `RectangularWithBase` | `shaft_width`, `shaft_length`, `tip_width`, `tip_length`, `base_height` |
| `HSection` | `height`, `width`, `web_thickness`, `flange_thickness` |

## Opties

Factoren en belasting staan in `Options`. Wat je niet opgeeft, houdt de standaardwaarde.

```python
options = bearing.Options(
    surcharge=10.0,       # bovenbelasting naast de paal [kPa]
    rigid=True,           # stijve constructie: xi gedeeld door 1,1
    group_area=4.0,       # paalgroep, raster 2 x 2 m: invloedsoppervlak per paal [m2]
)
r = bearing.BearingPileModel(profiles=[s1, s2], piles=[pile], tip_levels=[-14.0], options=options).calculate()[0]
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
excavated = s1.replace(excavation_level=-7.0)
near_edge = excavated.replace(excavation_method=bearing.ExcavationMethod.BEGEMANN, edge_distance=2.0)

for name, s in (("geen", s1), ("Safe NEN", excavated), ("Begemann, 2 m uit de rand", near_edge)):
    print(f"{name:26}{bearing.bearing_capacity(s, pile, -14.0).rc_d:5.0f} kN")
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
tip = bearing.tip_resistance(s1, pile, -14.0)
print(f"qb {tip.qb:.2f} MPa, maatgevend op {tip.depth:.1f} D onder de punt")
print(f"schacht {bearing.shaft_resistance(s1, pile, -14.0):.0f} kN")
```

```text
qb 4.74 MPa, maatgevend op 3.3 D onder de punt
schacht 377 kN
```

## Metingen zonder bestand

Heb je de metingen al in Python, dan maak je de `Cpt` zelf. De rest blijft gelijk.

```python
own = bearing.Cpt(name="S3", ground_level=0.0, z=[0.0, -9.9, -10.0, -25.0], qc=[0.6, 0.8, 11.0, 15.0])
```
