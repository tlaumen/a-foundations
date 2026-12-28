# Adapters voor d-geolib

    pip install "a-foundations[geolib]"

De adapters lezen een GEOLib-model en rekenen het door zonder D-Foundations of D-Sheet Piling. Voor `bearing`
kan het ook [andersom](#van-bearing-naar-d-foundations). Invoer die de andere kant niet kent geeft een
`UnsupportedModel`, nooit een stil andere som.

## `bearing`: DFoundationsModel

    from pathlib import Path
    from geolib.models import DFoundationsModel
    from a_foundations.bearing import geolib as ga

    model = DFoundationsModel()
    model.parse(Path("berekening.foi"))
    results = ga.calculate(model)            # lijst van bearing.Result
    converted = ga.convert(model)            # alleen omzetten: profielen, palen en opties

Werkt met .foi, .fod en modellen die via de GEOLib-API zijn opgebouwd. Het model wordt niet
gewijzigd en D-Foundations is niet nodig.

| Rekenoptie in het model | Puntniveaus |
|---|---|
| Vaste puntniveaus, volledige verificatie | paalpuntniveau van elk profiel |
| Indicatie draagkracht, verificatie ontwerp | het traject |
| Puntniveau bij netto draagkracht | geef zelf `levels=[...]` op |

Verdere argumenten van `calculate`: `levels`, `beta` (per paalnaam), `group_area`.

- Zonder eigen beta in het model of in `beta` geldt figuur 7.i.
- Het groepseffect gaat nooit vanzelf aan, ook niet als het model een palenplan of een
  overschreven oppervlak bevat. Geef daarvoor `group_area` op.
- Bij een verificatie levert de adapter de draagkracht per sondering, niet de toets van het
  palenplan of de zakkingen. Verschilt de bovenbelasting per paal, dan geldt die van de eerste
  paal en volgt een waarschuwing.
- Niet-ondersteunde invoer geeft `UnsupportedModel`: trekpalen, Almere-regels, interactiemodel,
  "overrule excavation", een eigen qc-maximum per grondsoort, Begemann met een eindige
  ontgraving, en paaltypen of vormen die de kern niet kent. Wateroverspanningen geven een
  waarschuwing en tellen niet mee.
- De adapter geeft geen [paaltypen](druk.md#paaltypen), maar de algemene paal van de kern, met de maten en
  factoren van D-Foundations. Diens "old prefabricated screw pile with grout" (alfa_p 0,56) blijft
  daar bestaan.
- GEOLib noemt de tapsheid `increase_in_diameter`, maar D-Foundations leest dat getal als toename
  van de straal. De adapter doet dat ook.

De tests vergelijken alle gebruikte benchmarks via de adapter met de uitvoer van D-Foundations,
met dezelfde toleranties als de kern. Een deel van bm1-6b (10 paaltypen) is volledig met de
GEOLib-API nagebouwd en geeft dezelfde uitkomsten, ook na wegschrijven en opnieuw inlezen.
Tutorial-4a en 4b zijn getoetst op het puntniveau dat D-Foundations daar vond.

## Van `bearing` naar D-Foundations

    from a_foundations import bearing

    model = bearing.BearingPileModel(profiles=[s1, s2], piles=piles, tip_levels=[-14.0])
    model.to_geolib().serialize(Path("berekening.foi"))

Het resultaat is een gewoon `DFoundationsModel`, dat je met GEOLib verder kunt aanvullen. Zonder
`BearingPileModel` kan het ook, met `ga.to_geolib([s1, s2], piles, tip_level=-14.0)`, of met `top`, `bottom` en
`step`. Die functie neemt ook de algemene palen aan die `ga.convert` geeft.

- **Puntniveaus.** D-Foundations kent een vast niveau of een traject met een vaste stap, zoals
  `bearing.level_range(-13, -16, 0.5)`. Andere reeksen geven `UnsupportedModel`.

- **Paaltypen** houden hun normtype in D-Foundations, zie [Paaltypen in D-Foundations](#paaltypen-in-d-foundations).
- **Afronding.** GEOLib schrijft maten, niveaus en factoren met 2 decimalen in het .foi-bestand. Een
  buis van 508 x 12,5 mm wordt zo 510 x 15 mm. In het model zelf blijven de waarden exact. Wat er in
  het bestand verandert staat als INFO in de logging `a_foundations.bearing`.
- **Beta** gaat bij palen met een bredere punt altijd als eigen waarde mee, omdat D-Foundations hem
  soms anders bepaalt.
- **Stijve constructie.** In het voorontwerp neemt D-Foundations die niet mee in xi. De adapter geeft
  daarom xi3 / 1,1 als eigen waarde mee, met een INFO-melding.
- **Per model** kent GEOLib een ontgravingsniveau en een `order`. Verschillen die per profiel, maak dan
  meer modellen.
- **Palenplan.** Er staat een paal op (0, 0). Dat is genoeg voor het voorontwerp; vul voor een
  verificatie het palenplan zelf in.
- `UnsupportedModel` volgt ook bij `group_area`, `far_edge_distance`, `qc3_reduction` onder 25 %, en
  `qc_reduction` per laag samen met een berekende reductie door ontgraven.

De tests zetten alle paaltypen om en weer terug, met en zonder .foi-bestand, en eisen dezelfde
draagkracht. Of D-Foundations zelf hetzelfde uitrekent is daarmee niet getoetst.

De adapter vult voor de normtypen de interne invoerstructuur van GEOLib, omdat de publieke paalklassen
alleen "user defined" kennen. Een nieuwe versie van GEOLib kan die structuur wijzigen.

### Paaltypen in D-Foundations

GEOLib heeft intern geen aparte klasse per paaltype. Elke paal wordt een `TypesBearingPiles`, met een
paaltype (`pile_type`) en een vorm (`shape`):

| `bearing` | Instelling | Nr. | Paaltype in D-Foundations | Vorm |
|---|---|---|---|---|
| `PrefabHeipaal` |  | 0 | `B1_PREFABRICATED_CONCRETE_PILE` | `RECTANGULAR_PILE` |
| `Vibropaal` | `extraction_method="driven"` | 2 | `B2_DRIVEN_CAST_IN_PLACE_PILE_TUBE_BACK_BY_DRIVING` | `ROUND_PILE_WITH_LOST_TIP` |
| `Vibropaal` | `extraction_method="vibrating"` | 3 | `B3_DRIVEN_CAST_IN_PLACE_PILE_TUBE_BACK_BY_VIBRATION` | `ROUND_PILE_WITH_LOST_TIP` |
| `Avegaarpaal` |  | 11 | `B7_CONTINUOUS_FLIGHT_AUGER_PILE` | `ROUND_PILE` |
| `BoorpaalSteunvloeistof` |  | 12 | `B8_BORED_PILE_DRILLING_MUD_UNCASED_BOREHOLE` | `ROUND_PILE` |
| `BoorpaalMetCasing` |  | 13 | `S7_BORED_PILE_SHELLING_TECH_PERMANENT_CASING` | `ROUND_PILE` |
| `SchroefpaalInGrondGevormd` | met grout (standaard) | 7 | `B4_SCREW_PILE_CAST_IN_PLACE_WITH_GROUT` | `ROUND_PILE_WITH_LOST_TIP` |
| `SchroefpaalInGrondGevormd` | `grout_injection=False` | 6 | `B4_SCREW_PILE_CAST_IN_PLACE_LOST_TIP` | `ROUND_PILE_WITH_LOST_TIP` |
| `SchroefpaalPrefabElementMetGrout` |  | 7 | `B4_SCREW_PILE_CAST_IN_PLACE_WITH_GROUT` (1) | `ROUND_PILE_WITH_LOST_TIP` |
| `SchroefpaalPrefabElementZonderGrout` |  | 9 | `S5_PREFABRICATED_SCREW_PILE_WITHOUT_GROUT` | `ROUND_PILE_WITH_LOST_TIP` |
| `StalenBuispaalMetPunt` |  | 1 | `S1_CLOSED_ENDED_STEEL_PIPE_PILE` | `ROUND_PILE_WITH_LOST_TIP` |
| `OpenStalenBuispaal` |  | 14 | `S3_OPEN_ENDED_STEEL_PIPE_PILE` | `ROUND_OPEN_ENDED_HOLLOW_PILE` |
| `StalenProfiel` |  | 10 | `S2_STEEL_SECTION` | `H_SHAPED_PROFILE` |
| `HoutenPaalRecht` |  | 5 | `H1_STRAIGHT_TIMBER_PILE` | `ROUND_PILE` |
| `HoutenPaalTaps` |  | 4 | `H2_TAPERED_TIMBER_PILE` | `ROUND_TAPERED_PILE` |
| `AnkerpaalTypeA` | `pressure_grouted=True` | 16 | `MA2_MICRO_PILE_DOUBLE_PIPE_EXTORTED` | `ROUND_PILE` |
| `AnkerpaalTypeA` | `pressure_grouted=False` | 17 | `MA1_MICRO_PILE_DOUBLE_PIPE_NOT_EXTORTED` | `ROUND_PILE` |
| `AnkerpaalTypeB` | `pressure_grouted=True` | 18 | `MB2_MICRO_PILE_SINGLE_PIPE_EXTORTED` | `ROUND_PILE` |
| `AnkerpaalTypeB` | `pressure_grouted=False` | 19 | `MB1_MICRO_PILE_SINGLE_PIPE_NOT_EXTORTED` | `ROUND_PILE` |
| `AnkerpaalTypeC` |  | 20 | `MC_MICRO_PILE_ANCHOR_BORED` | `ROUND_PILE` |
| `AnkerpaalTypeD` |  | 21 | `MD_MICRO_PILE_ANCHOR_SCREWED` | `ROUND_PILE` |
| `AnkerpaalTypeE` |  | 22 | `ME_MICRO_PILE_VIBRATED` | `ROUND_PILE` |
| `CustomPile` | `vibrating=True` | 28 | `USER_DEFINED_VIBRATING` | volgens `geometry` |
| `CustomPile` | `vibrating=False` | 29 | `USER_DEFINED_LOW_VIBRATING` | volgens `geometry` |

(1) D-Foundations kent de prefab schroefpaal met grout alleen als "old", met een andere alfa_p. Daarom
wordt het type 7, met de factoren die ook `bearing` gebruikt.

Geef je een normpaal eigen alfa's, dan wordt het type 28 of 29 (user defined), met de vorm die hij had.
Kan dat niet zonder andere rekenregels, zoals bij een open stalen buispaal, dan volgt `UnsupportedModel`.

## `lateral`: DSheetPilingModel

    from a_foundations.lateral import geolib as gh

    r = gh.calculate(model)                              # lateral.Result
    converted = gh.convert(model)                        # alleen omzetten naar LateralPileModel
    converted = gh.read_shi("som.shi")                   # rechtstreeks, zonder GEOLib
    converted = gh.read_shi("som.shi", k_values={"Klei": 5000, "Zand": (20000, 40000)})

`convert` schrijft het model als .shi-tekst weg en leest die. Zo ziet de kern dezelfde afgeronde invoer
als D-Sheet Piling (niveaus en krachten op 2 decimalen). `k_values` vervangt k per grondsoort en is
nodig bij Menard-grond.

**Geeft `UnsupportedModel`:** ander modeltype, belasting door grondverplaatsing, handmatige Ka/K0/Kp,
Menard zonder `k_values`, meer dan 1 veertak, plastische paal, toetsing met partiele factoren,
opgelegde kopverplaatsing, verlopende normaalkracht, schelpfactor, meer bouwfasen, en een maaiveld,
water of profiel dat links en rechts verschilt.

**Geeft een waarschuwing:** bovenbelasting (telt niet mee) en k gelijk aan 5.

Valkuilen in GEOLib 2.9.1:

- `curve_number` staat standaard op 3. Zet `CurveSettings(curve_number=1, ...)`.
- Vul `k_1_top` en `k_1_bottom` in; een vergeten waarde wordt 5 kN/m3.
- `SinglePileModelType(elastic_calculation=False)` komt niet in het model terecht. De adapter kan dat
  niet zien en rekent elastisch.
- `parse()` leest alleen UTF-8 en faalt op bijvoorbeeld een "Ø". `read_shi` leest zulke bestanden wel.
