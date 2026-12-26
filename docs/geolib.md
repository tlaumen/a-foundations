# Adapters voor d-geolib

    pip install "a-foundations[geolib]"

De adapters lezen een GEOLib-model en rekenen het door zonder D-Foundations of D-Sheet Piling. Invoer
die de kern niet kent geeft een `UnsupportedModel`, nooit een stil andere som.

## `druk`: DFoundationsModel

    from pathlib import Path
    from geolib.models import DFoundationsModel
    from a_foundations.druk import geolib as ga

    model = DFoundationsModel()
    model.parse(Path("berekening.foi"))
    results = ga.calculate(model)            # lijst van druk.Result
    invoer = ga.convert(model)               # alleen omzetten: profielen, palen en opties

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

## `horizontaal`: DSheetPilingModel

    from a_foundations.horizontaal import geolib as gh

    r = gh.calculate(model)                              # horizontaal.Result
    invoer = gh.convert(model)                           # alleen omzetten naar PileModel
    invoer = gh.read_shi("som.shi")                      # rechtstreeks, zonder GEOLib
    invoer = gh.read_shi("som.shi", k_values={"Klei": 5000, "Zand": (20000, 40000)})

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
