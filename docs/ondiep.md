# Funderingen op staal

De voorbeelden gaan verder met `strip` uit de tutorial `shallow` in de [README](../README.md).
Rekenregels en aannames staan in [ondiep-rekenregels.md](ondiep-rekenregels.md).

## Het model

| Veld van `ShallowFoundationModel` | Betekenis |
|---|---|
| `layers` | `Layer(top, soil)` van boven naar beneden; de bovenste begint op maaiveld |
| `water_level` | hoogste grondwaterstand |
| `foundation_level` | onderkant van de fundering |
| `foundation` | `StripFooting(width)`, `RectangularFooting(width, length)` of `CircularFooting(diameter)` |
| `loads` | een `Load` per belastingcombinatie |
| `slope` | mag je weglaten |
| `gap_possible` | standaard aan: ongedraineerd schuiven is dan hooguit 0,4 Vd (nog te valideren) |

- Een `SoilType` heeft een `name` en de representatieve `gamma_dry`, `gamma_sat`, `phi`, `cohesion` en `cu`. Je
  kunt hem in meer lagen gebruiken. Met een `cu` geldt de grond als cohesief en volgt ook een ongedraineerde
  toets. `SoilType.from_bearing(layer, name="Klei", cohesion=5, cu=40)` neemt een laag uit `bearing` over.
- `cast_in_situ` op de fundering: aan is wrijving phi' onder de fundering, uit (standaard) is prefab met 2/3 van
  phi'. Dat telt alleen bij schuiven.
- Ligt het maaiveld naast de fundering niet overal even hoog, reken dan met het laagste blijvende niveau.

- Zet `gap_possible` alleen uit als er geen water of lucht tussen de fundering en de klei kan komen.

## Belasting

Alle waarden zijn rekenwaarden op het aanlegniveau. De kern past geen belastingfactoren toe, ook niet bij
schuiven, waar V gunstig werkt. Geef daarvoor een eigen combinatie op.

| Veld | Betekenis |
|---|---|
| `V` | verticaal, inclusief het eigen gewicht van de fundering |
| `H_b`, `H_l` | horizontaal in de richting van de breedte en de lengte |
| `M_b`, `M_l` | moment dat een excentriciteit in de breedte en de lengte geeft |

Bij een strook zijn het waarden per meter. H die op een hoogte boven het aanlegniveau aangrijpt, geeft ook een
moment; tel dat zelf mee in M. Hebben `H_b` en `M_b` hetzelfde teken, dan versterken ze elkaar.

```python
pad = strip.replace(
    foundation=shallow.RectangularFooting(width=1.5, length=2.0, cast_in_situ=False),
    loads=[
        shallow.Load(name="V maximaal", V=350, H_b=20, M_b=30),
        shallow.Load(name="V gunstig", V=180, H_b=20, M_b=30),
    ],
)
for r in pad.calculate():
    print(f"{r.load:11} {r.governing.kind} {r.governing.unity_check:.2f}")
```

```text
V maximaal  punching_drained 0.68
V gunstig   punching_drained 0.50
```

## Talud

Het talud loopt evenwijdig aan de lengte van de fundering.

```python
slope = shallow.Slope(berm=0.5, length=3.0, height=1.5)     # berm: van fundering tot kruin
both = slope.replace(methods=["ground_level", "foundation_edge"])

for name, t in (("geen talud", None), ("maaiveld", slope), ("beide", both)):
    check = strip.replace(slope=t).calculate()[0].checks[0]
    print(f"{name:11}{check.resistance:5.0f} kN")
```

```text
geen talud   181 kN
maaiveld      63 kN
beide         63 kN
```

| `methods` | Lijn voor de taludhoek | Dekking |
|---|---|---|
| `ground_level` (standaard, zoals D-Foundations) | van maaiveld boven de funderingsrand naar de teen | telt mee |
| `foundation_edge` | van de funderingsrand op aanlegniveau naar de teen | telt niet mee |

Staan ze allebei aan, dan geldt de hoogste draagkracht. Welke dat was, staat in
`check.bearing_capacity.slope_method`.

## Resultaat

### Tabel

`shallow.check_table(results)` geeft per belastingcombinatie een tabel met alle uitgevoerde toetsen en de
meldingen.

```python
print(shallow.check_table(pad.calculate()))
```

```text
Belasting V maximaal: voldoet

Toets                     Niveau [m]  Ed [kN]  Rd [kN]  u.c.  Oordeel
-----------------------------------------------------------------------
Draagkracht gedraineerd        -0.80    350.0    553.8  0.63  voldoet
Schuiven gedraineerd           -0.80     20.0    122.7  0.16  voldoet
Doorponsen gedraineerd         -1.50    378.9    557.1  0.68  voldoet *
Doorponsen ongedraineerd       -1.50    378.9    592.4  0.64  voldoet
Schuiven gedraineerd           -1.50     20.0     77.9  0.26  voldoet
Schuiven ongedraineerd         -1.50     20.0     94.4  0.21  voldoet
* maatgevend


Belasting V gunstig: voldoet

Toets                     Niveau [m]  Ed [kN]  Rd [kN]  u.c.  Oordeel
-----------------------------------------------------------------------
Draagkracht gedraineerd        -0.80    180.0    444.2  0.41  voldoet
Schuiven gedraineerd           -0.80     20.0     63.1  0.32  voldoet
Doorponsen gedraineerd         -1.50    208.9    419.8  0.50  voldoet *
Doorponsen ongedraineerd       -1.50    208.9    488.9  0.43  voldoet
Schuiven gedraineerd           -1.50     20.0     42.7  0.47  voldoet
Schuiven ongedraineerd         -1.50     20.0     79.9  0.25  voldoet
* maatgevend
```

### Uitdraai

`shallow.report(model, results)` geeft de hele berekening als tekst: de invoer, de partiele factoren en per toets
alle gebruikte waarden. Dat zijn onder meer de representatieve en rekenwaarde van phi', c' en cu, ze en ae met de
H/V waarmee ze zijn bepaald, het aandeel van elke laag, de dekking, wat er met het talud is gedaan, en de factoren N,
s, i en lambda per term. Schrijf hem weg met `Path("uitdraai.txt").write_text(...)`. Een deel ervan:

```python
text = shallow.report(strip, strip.calculate())
start = text.index("  1. Draagkracht")
print(text[start:text.index("  2. Schuiven")])
```

```text
  1. Draagkracht gedraineerd op -0.80 m: u.c. = 0.66
    maten van het vlak         B = 1.000 m, L = 1.000 m
    last                       V = 120.00 kN, H_b = 10.00 kN, H_l = 0.00 kN
    excentriciteit             e_b = 0.000 m, e_l = 0.000 m
    effectieve maten           b' = 1.000 m, l' = 1.000 m
    H/V voor invloedsgrafiek   0.083
    invloedsdiepte ze          1.466 m = 1.47 b'
    invloedsbreedte ae         3.893 m = 3.89 b'
    phi' gewogen               rep. 29.09, reken 25.87 graden
    c' gewogen                 rep. 1.36, reken 0.85 kPa
    effectief gewicht gewogen  reken 9.27 kN/m3
    dekking                    13.09 kPa
    talud                      geen talud

    Laag binnen ze  van [m]  tot [m]  gewicht
    -----------------------------------------
    Zand              -0.80    -1.00   25.4 %
    Zand              -1.00    -1.50   47.3 %
    Klei              -1.50    -2.27   27.3 %

    Term            N  vorm s  helling i  talud l  sigma [kPa]
    ----------------------------------------------------------
    c' of cu   22.043   1.000      0.822    1.000         15.5
    dekking q  11.688   1.000      0.837    1.000        128.1
    gamma      10.365   1.000      0.773    1.000         37.1

    Rd = b' l' sigma'max;d = 1.000 x 1.000 x 180.7 = 180.7 kN


```

### Figuren

`shallow.plot_model(model)` tekent de invoer op schaal, met de grondsoorten en belastingen in een tabel. De hoogte van
de voet is schematisch. Bij meer belastingen tonen de pijlen de positieve richtingen.

![Invoer van een fundering naast een talud](img/ondiep_invoer.png)

`shallow.plot_result(model, result)` tekent de effectieve breedte, het invloedsgebied met ze en ae van de
gedraineerde draagkracht, de vlakken voor doorponsen en een tabel met alle toetsen. De vorm van het invloedsgebied
is schematisch. Het talud staat altijd rechts; de kern houdt geen rekening met de kant waar de last naartoe wijst.

![Resultaat met invloedsgebied en toetsen](img/ondiep_resultaat.png)

### Waarden in Python

`calculate()` geeft per belastingcombinatie een `Result`:

- `checks`: per toets `kind`, `level`, `load`, `resistance`, `unity_check` en `passes`. De gebruikte waarden
  staan in `bearing_capacity` (draagkracht en doorponsen) of `sliding_capacity`, bijvoorbeeld `check.bearing_capacity.phi_rep`.
- `governing` en `passes`: over alle toetsen.
- `large_eccentricity`: waar als e groter is dan 1/3 van de maat. De kern toetst dan ook een glijvlak onder de
  fundering door, zonder dekking; de laagste draagkracht telt. De aannames daarbij zijn nog te valideren.
- `messages`: wat de kern niet toetst, maar wel speelt.

`passes` zegt niets over zakking, squeezing, totale stabiliteit of de sterkte van het beton.
