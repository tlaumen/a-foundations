# Drukpalen: rekenregels en toetsing

## Wat erin zit
- Inlezen van sonderingen uit GEF en BRO-XML
- Puntweerstand volgens Koppejan (0,7D-4D / 8D), s-factor, beta uit figuur 7.i, grens 15 MPa
- Schachtweerstand met afsnuiting 12/15 MPa, alfa_s voor zand, grind, klei, leem en veen
- 18 paaltypen (alfa's 2025 en 2017) en een eigen paal met 7 vormen; open buis met plugcontrole
- Negatieve kleef, alleenstaand of in een paalgroep, met bovenbelasting en kleeflaag
- OCR-reductie, en qc-reductie door ontgraving: "Safe NEN", Begemann of handmatig per laag
- xi en partiele factoren, ook zelf op te geven

## Wat er niet in zit
Sondeerinterpretatie (bodemopbouw uit de sondering), Almere-regels, interactiemodel,
zakkingen, verificatie van een palenplan (ook niet het bepalen van het invloedsoppervlak uit
paalposities), optimaliseren van puntniveaus.

## Keuze van de diepte onder de punt (0,7D-4D)
De kern neemt de diepte waarop het gemiddelde van qc;I en qc;II het laagst is en rekent pas
daarna qc;III uit. Beoordeeld worden alle meetpunten en een raster van 2 cm vanaf maaiveld,
strikt dieper dan 0,7D, plus 4D zelf.

Dit criterium is afgeleid uit de resultaten: het verklaart 248 van de 248 waarden van
Tutorial-1, 4c en 4f. Het is niet bevestigd door Deltares en niet naast de normtekst gelegd.

## Figuur 7.i
De norm geeft beta alleen als grafiek. Het pakket interpoleert in een tabel die daarvan is afgeleid:
de vorm komt uit de gelijksoortige figuur van de oude NEN 6743, daarna geijkt op bekende uitkomsten.

| (punt/schacht)^2 | Voethoogte H/D | Bekende beta | Bron |
|---|---|---|---|
| 1,06 / 1,07 / 1,09 / 1,12 | 0 | 0,92 / 0,91 / 0,90 / 0,89 | stalen buispalen in een funderingsadvies |
| 1,64 | 0 | 0,77 | D-Foundations, bm1-6b |
| 1,64 | 1,09 | 0,90 | D-Foundations, bm1-6b |
| 2,09 | 1,23 | 0,88 | D-Foundations, bm1-4 |

De tabel geeft al deze waarden op 0,005 na terug. Tussen de punten, en vooral boven een verhouding
van 1,64, is hij minder zeker. Vanaf 2,15 geldt zonder voethoogte 0,60, een waarde uit een
funderingsadvies die niet te controleren was. Vergelijk beta in dat gebied met de norm.

De grens van 1,5 voor een teruggewonnen buis komt uit het Handboek Funderingen. D-Foundations past
die niet toe en geeft dan een lagere beta; de adapter volgt D-Foundations.

## Ontgraving: Safe NEN of Begemann
"Safe NEN" trekt het hele gewicht van de ontgraven grond af, op elke diepte. Begemann laat die
afname naar beneden toe kleiner worden als de paal dicht bij de rand van de ontgraving staat.

Een overliggende rand geef je op met `far_edge_distance`. De spreiding volgt Boussinesq voor een
halfoneindige ontgraving [BM]. Bij een grote randafstand is het resultaat gelijk aan Safe NEN.
Alleen de qc-reductie verandert; de negatieve kleef rekent met de volledige ontgraving, ook dicht
bij de rand. Daar is die spanning in werkelijkheid hoger, dus controleer negatieve kleef onder het
ontgravingsniveau in dat geval apart.

## Negatieve kleef in een paalgroep
Geef `Options(group_area=...)` op: het invloedsoppervlak per paal in m2, bij een raster van
2 x 2 m dus 4,0. De kern rekent dan met de laagste van de groepswaarde en de waarde voor een
alleenstaande paal. Is de groepswaarde maatgevend, dan is gamma_f;nk 1,2 in plaats van 1,0.
Daardoor kan Fnk;d in een ruime groep iets hoger uitvallen dan voor een alleenstaande paal; in
bm1-2 doet D-Foundations dat ook. Laat `group_area` weg voor alleenstaande palen.

## Benchmarks (D-Foundations 25.1, uit de testsuite van GEOLib)
De testset bevat geen drukpaalberekening met letterlijk de optie "fixed pile tip levels".
Gebruikt zijn de resultaten per puntniveau uit voorontwerp en verificatie.

| Set | Resultaat |
|---|---|
| bm1-6a, 6b, 7, 10, 11c-e, 11g, 16, 17, 21 | Rb, Rs en Fnk: elk 1656/1656 binnen afronding (0,5 kN) |
| Tutorial-1 (echte sonderingen) | Rb, Rs en Fnk: elk 124 regels, hooguit 0,07 kN buiten de afronding |
| Tutorial-4c en 4f (echte sonderingen, 3 decimalen) | 124 regels: Rb binnen 0,02 %, Rs binnen 0,04 % |
| bm1-1a, 1b, 2, 3, 4, 5a, 5b, 8, 9, 15a, 18, Tutorial-3a, 3b, 4d | Rb en Rs binnen 0,05 % |
| bm1-2, bm1-8, Tutorial-3a (groepseffect, A = 11,4 / 12 / 4 m2) | Fnk;d binnen 0,002 kN |
| bm1-11a, 11b, 11f, 14a (ontgraving, Safe NEN) | Rb gelijk, Rs tot 1 % lager |
| bm1-13, 14b (Begemann, verificatie) | Rb gelijk, Rs 0,01 en 0,07 % lager |
| bm1-12a, 12b (Begemann, voorontwerp) | Rb gelijk, Rs tot 1,3 % lager |

Belangrijkste resterende afwijking: Rs bij ontgraving na de sondering. Deze kern berekent de
spanningsreductie van qc per niveau. De resultaten van D-Foundations wijzen eerder op een vaste
reductiefactor per bodemlaag; hoe die factor wordt bepaald is niet achterhaald. Bij Begemann komt
daar iets bij: bm1-12a en bm1-13 hebben dezelfde randafstand, maar D-Foundations geeft in het
voorontwerp een hogere Rs dan in de verificatie. Met een tweede rand op 5 m zakt het verschil in
bm1-12 naar 0,9 %, maar dat D-Foundations zo rekent is niet aangetoond.

Niet gebruikt: bm1-12d-g (gelijk aan andere varianten), bm1-19 en 20 (Almere-regels: Rs begrensd
op 75 % van Rb), Tutorial-4a, 4b (andere rekenoptie, wel bij de [adapter](geolib.md) getoetst), 4e en de
varianten van bm1-15/18 (dubbel).

## Let op
- De Begemann-benchmarks gebruiken een grondprofiel, een diepte (5 m) en alleen randafstanden van
  2 en 1000 m. Andere situaties zijn niet getoetst.
- Regels met [BM] in de code zijn uit de benchmarks afgeleid, niet uit de normtekst. Ook de
  overige normregels zijn uit vakkennis opgeschreven en niet naast NEN 9997-1 gelegd.
- `SchroefpaalPrefabElementMetGrout` en de groutschil zijn niet door een benchmark gedekt. De
  factoren van B4, de gemiddelde groutdiameter en beta = 1 zijn aannames. Zonder groutschil rekent
  D-Foundations voor punt 0,55 en schacht 0,43 m met beta = 0,77.
- xi3 is getoetst voor 1, 2 en 3 sonderingen; de waarden vanaf 4 komen uit het geheugen. De kern
  gebruikt altijd xi3 per sondering. De toets met xi4 op het minimum doet hij niet.
- De correctie 0,9 voor zand met D50 > 0,6 mm rust op een enkel totaal in bm1-10.
- De ontgravingsreductie op de puntweerstand in zand is niet door een benchmark gedekt.
