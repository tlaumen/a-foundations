# Horizontaal belaste palen

De voorbeelden gaan verder met `s1`, `pile`, `layers`, `section` en de andere objecten uit de tutorial in de
[README](../README.md).

## Grondlagen

`lateral` heeft een eigen `Layer`, omdat er andere gegevens nodig zijn dan voor een drukpaal.
Omzetten kan in twee richtingen.

| Functie | Geeft |
|---|---|
| `Layer.from_bearing(layer, ...)` | een laag voor `lateral` |
| `layer.to_bearing(soil)` | een laag voor `bearing`, met de karakteristieke phi |
| `layers_from_bearing(profile, ...)` | alle lagen van een `bearing.Profile`, vanaf het ontgravingsniveau |
| `layers_to_bearing(layers, soils)` | alle lagen voor een `bearing.Profile` |

Terug naar `bearing` geef je de grondsoort zelf op, want die kent `lateral.Layer` niet. Cohesie en k
vallen dan weg.

```python
excavated = s1.replace(excavation_level=-7.0)
below_excavation = lateral.layers_from_bearing(
    excavated, cohesion=[5, 0], k_top=[5_600, 55_000], gamma_phi=1.2, gamma_c=1.5)
print([layer.top for layer in below_excavation])

back = lateral.layers_to_bearing(below_excavation, ["clay", "sand"])
print(back[0].soil, back[0].phi)
```

```text
[-7.0, -11.0]
clay 17.5
```

**Partiele factoren.** `phi` en `cohesion` zijn karakteristiek. De kern rekent met
`tan(phi) / gamma_phi` en `cohesion / gamma_c`; zie `layer.phi_d` en `layer.cohesion_d`. Bij `from_bearing`
zijn de factoren verplicht. Maak je een `Layer` direct, dan zijn ze 1,0. Op k en op de belasting past
het pakket geen factor toe. De waarden 1,2 en 1,5 hierboven zijn voorbeelden.

**Beddingsconstante.** k geef je zelf op in kN/m3, eventueel met een verloop (`k_bottom`). Het pakket
leidt k niet af uit de sondering en kent Menard niet.

## De paal

`PileSection.from_bearing` leidt EI en de breedte af. Hoe dat is gedaan staat in `section.notes` en gaat als
INFO naar de logging van Python. Die laatste zie je pas na `logging.basicConfig(level=logging.INFO)`. Een
`max_moment` die je opgeeft, vervangt de berekende waarde.

| Paal | `material` | EI van |
|---|---|---|
| `PrefabHeipaal` | `Concrete` | vierkante doorsnede |
| `Vibropaal`, avegaar- en boorpalen, `SchroefpaalInGrondGevormd` | `Concrete` | massieve cirkel, zonder grout en casing |
| `SchroefpaalPrefabElement...` | `Steel` of `Concrete` | buis of massief element, zonder grout |
| `StalenBuispaalMetPunt`, `OpenStalenBuispaal` | `Steel` | buis, zonder betonvulling |
| `StalenProfiel` | `Steel`, met `bending_axis="strong"` of `"weak"` | profiel zonder afrondingen (enkele procenten lager) |
| `HoutenPaalRecht`, `HoutenPaalTaps` | `Timber(E=...)` | cirkel; bij taps de punt |
| Ankerpalen, `CustomPile` | - | vul `EI` en `width` zelf in |

- **Beton:** `cracked` is verplicht. Gescheurd rekent met 1/3 van EI (`cracked_factor`), een
  vuistregel die ook in een presentatie over CUR 228 staat. Kruip, wapening en normaalkracht tellen niet
  mee. Zonder `strength_class` geldt C45/55 voor prefab en C20/25 voor in de grond gevormde palen.
- **Staal:** E is 210 GPa voor elke klasse. De klasse bepaalt het toelaatbare moment: elastisch, zonder
  normaalkracht, plooi en corrosie.
- **Breedte:** de zijde of diameter van de schacht. Bij een vierkante paal die over de diagonaal wordt
  belast maakt `diagonal=True` er zijde maal wortel 2 van. EI blijft gelijk.

```python
tube_pile = bearing.OpenStalenBuispaal(
    name="Buis 508", diameter=0.508, wall_thickness=0.0125, installation=bearing.Install.VIBRATING)
steel_section = lateral.PileSection.from_bearing(
    tube_pile, bottom=-14.0, material=lateral.Steel(strength_class="S355"))
print(f"EI {steel_section.EI:.0f} kNm2, toelaatbaar moment {steel_section.max_moment:.0f} kNm")
print(steel_section.to_bearing() == tube_pile)
```

```text
EI 125486 kNm2, toelaatbaar moment 835 kNm
True
```

Zelf invullen kan ook. Uit zo'n sectie volgt geen paaltype, dus `to_bearing` geeft dan een fout.

```python
own = lateral.PileSection(bottom=-14.0, EI=61_360, width=0.5, max_moment=150)
```

Verandert de paal over de diepte, geef dan meer secties op, van boven naar beneden.

## Belasting en steunpunten

| Onderdeel | Velden |
|---|---|
| `HorizontalForce` | `level`, `force` |
| `Moment` | `level`, `moment` |
| `RigidSupport` | `level`, `translation` (standaard vast), `rotation` (standaard vrij) |
| `SpringSupport` | `level`, `translation` [kN/m], `rotation` [kNm/rad] |

`normal_force` is constant over de paal en telt mee als tweede-orde-effect. Een paalkop die wel
verschuift maar niet draait, maak je met een starre steun op rotatie:

```python
clamped = model.replace(rigid_supports=[
    lateral.RigidSupport(level=model.top, translation=False, rotation=True)])
print(f"{1000 * clamped.calculate().displacement[0]:.1f} mm")
```

```text
4.6 mm
```

## Resultaat

`max_displacement`, `max_moment` en `max_shear` hebben een teken. `moment_utilisation` is het moment
gedeeld door `max_moment` van de sectie. Het verloop over de diepte staat in lijsten: `level`,
`displacement`, `moment`, `shear`, `soil_pressure`, `max_pressure`, `mobilisation` en `plastic`, met twee
waarden per elementgrens. `r.to_csv("uit.csv")` schrijft ze weg.

Bezwijkt de grond, dan volgt `PileFailure`, een `ValueError`. Boven de kniklast staat er `KNIK` in
`r.warnings`.

## Rekenmodel

- Elastische ligger, tweede orde, op elasto-plastische veren. Nagebouwd naar het gedrag van D-Sheet
  Piling, model *Single pile, loaded by forces*. Geen product van Deltares.
- Grensspanning `p_max = Kq * sigma_v' + Kc * c` (Brinch Hansen), met Kq en Kc halverwege elke laag. De
  onderste laag loopt tot de paalpunt.
- Tot `p_max` is de gronddruk `k * u`, daarna constant. De grond werkt aan een kant: Ka en K0 zijn nul,
  zoals in D-Sheet Piling bij Brinch Hansen.
- Water weegt hier standaard 9,81 kN/m3, zoals in D-Sheet Piling. `bearing` rekent met 10, zoals
  D-Foundations.

## Dikke lagen opsplitsen

Omdat Kq en Kc halverwege de laag worden bepaald, krijgt een dikke toplaag vlak onder maaiveld te veel
weerstand. Met `max_layer_thickness` splitst de kern lagen op; k en extra waterspanning houden hun
verloop. Standaard staat dat uit, zoals D-Sheet Piling rekent.

    r = model.calculate(max_layer_thickness=0.5)

| 10 m slappe klei, D = 0,5 m, H = 100 kN | u kop | M max |
|---|---|---|
| uit | 27,4 mm | 116,7 kNm |
| 1 m | 42,8 mm | 164,6 kNm |
| 0,5 m | 43,6 mm | 167,7 kNm |
| 0,25 m | 43,8 mm | 168,6 kNm |

## Verschillen met D-Sheet Piling

Vergeleken over de hele diepte met de uitvoer in de testsuite van GEOLib.

| Som | Grootste verschil in u | Oorzaak |
|---|---|---|
| Tutorial-13 | 0,003 mm van 88,9 | verwaarloosbaar |
| bm5-5 | 0,06 mm van 99,4 | grover elementennet van D-Sheet; nagebootst: 0,02 mm |
| bm1-12 | 0,04 mm van 1000 | verwaarloosbaar |
| Complex 09 | paal 0,001 mm; hulpstuk 11,6 mm | hulpstuk boven de kniklast; op D-Sheet-net 0,001 mm |
| bm1-11 (2k) | 0,59 mm van 118 | tweezijdige grond met actieve ondergrens, wordt niet ondersteund |
| bm1-10 (2k) | 0,23 mm van 54,6 | idem |

bm1-10 en bm1-11 gebruiken handmatige Ka/K0/Kp. Daar werkt de grond aan twee kanten; met een dubbele k
testen ze alleen de oplosser.

## Let op

- Niet door een benchmark gedekt: extra waterspanning, k die binnen een laag verloopt, phi = 0,
  grondlagen dieper dan de paalpunt, een paalsectie die midden in een laag wisselt, en alles wat uit een
  paal van `bearing` wordt afgeleid. Hiervoor zijn er alleen handberekeningen in de tests.
- Niet ondersteund: Menard, handmatige Ka/K0/Kp, opgelegde grondverplaatsingen, De Leeuw, plastische
  paal, meer dan een veertak, een verlopende normaalkracht en groepswerking.
