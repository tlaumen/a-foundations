# Funderingen op staal: rekenregels en toetsing

De regels volgen NEN 9997-1, artikel 6.5.2, zoals beschreven in openbare bronnen: hoofdstuk 6 "Ontwerpen van
funderen op staal" (KIVI NIRIA) en deel A 3300 van het Handboek Funderingen (CROW). De normtekst zelf is niet
geraadpleegd. Wat daardoor onzeker is staat onder [Te valideren](#te-valideren).

## Wat erin zit

- **Partiele factoren:** tan phi' 1,15, c' 1,6, cu 1,35, volumiek gewicht 1,1 (niet op het water).
- **Effectieve maten:** b' = B - 2e en l' = L - 2e. De kleinste maat is altijd b'. Een ronde poer rekent als
  vierkant met gelijk oppervlak.
- **Invloedsdiepte en -breedte** ze en ae uit figuur 6.b, met de gemiddelde phi' en H/V, lineair
  geinterpoleerd. Boven H/V = 1 gelden de waarden van 1. Alleen H in de richting van b' telt mee.
- **Gelaagde grond, gedraineerd:** gemiddelden over ze, gewogen met laagdikte en afstand tot ze.
- **Ongedraineerd:** de laagste cu binnen ze.
- **Horizontale last:** in de richting van b' en van l' met de eigen formule. Tussen l'/b' = 1 en 2, en bij een
  schuine last, wordt lineair geinterpoleerd.
- **Doorponsen:** op elke laaggrens binnen de gedraineerde ze waar phi' meer dan 6 graden lager is dan in een
  laag erboven, en ongedraineerd waar een niet-cohesieve laag op een cohesieve ligt. De last spreidt onder 8
  graden, plus het gewicht van de grond ertussen.
- **Schuiven:** V tan(delta) en b' l' cu, ook op de lagen waar doorponsen speelt. Het gewicht van de grond boven
  zo'n laag telt mee met 0,9, omdat het gunstig werkt. Passieve gronddruk telt niet mee.
- **Spleet onder de fundering:** ongedraineerd schuiven op aanlegniveau is hooguit 0,4 Vd (NEN-EN 1997-1, artikel
  6.5.3 (12)), tenzij `gap_possible=False`. V is daarbij de V van de belastingcombinatie.
- **Grote excentriciteit:** is e groter dan 1/3 van de maat (ronde poer: 0,6 keer de straal), dan telt ook het
  glijvlak onder de fundering door, zonder dekking en met i-factoren 1. De laagste draagkracht geldt.
- **Talud:** reductie als de berm smaller is dan ae en het talud steiler is dan phi'd/2 (gedraineerd). Ligt het
  aanlegniveau op of onder de teen, dan geldt geen reductie maar een maaiveld op teenniveau. Is de rekenhoek
  groter dan phi'd, dan volgt een WARNING in de logging `a_foundations.shallow`; de uitkomst is dan indicatief.

## Wat er niet in zit

- Zakking, zakkingsverschil en rotatie, en squeezing. Ligt er een cohesieve laag op een stijvere laag, dan
  volgt een melding; in benchmark bm4-14 is squeezing maatgevend.
- Totale stabiliteit, een schuin funderingsvlak, wateroverspanning en de sterkte van het beton.
- Een begrenzing van de dekking tot 2B: de volle dekking telt mee, met een melding.

## Te valideren

Controleer deze punten met de norm voordat je er een ontwerp op baseert:

| Punt | Nu gebruikt | Reden |
|---|---|---|
| Factor op cu | 1,35, niet instelbaar | uit twee openbare bronnen; D-Foundations gebruikt standaard 1,40 |
| Invloedsbreedte ongedraineerd | 1,00 b' bij H/V = 0 en 0,56 b' bij H/V = 1 | lijn van figuur 6.b doorgetrokken naar phi' = 0 |
| Spreiding bij doorponsen | 8 graden | uit de benchmarks; het CROW-handboek noemt 6 graden voor ongedraineerd |
| Taludmethode `foundation_edge` | rand op aanlegniveau naar teen, zonder dekking | niet in de bronnen of benchmarks gevonden |
| Taludmethode `ground_level` | maaiveld naar teen, met dekking | past bij de benchmarks, niet bij de norm nagelezen |
| Grondgewicht en dekking bij doorponsen | zonder partiele factor | uit de benchmarks |
| Grondgewicht bij schuiven op een diepere laag | 0,9 | factor voor blijvend gunstig in RC2, bevestigd in twee openbare bronnen. Een ervan geeft 1,00 voor RC1 en 0,82 voor RC3 |
| Begrenzing 0,4 Vd bij schuiven | standaard aan, alleen op aanlegniveau, met de opgegeven V | uit NEN-EN 1997-1; niet nagelezen in NEN 9997-1 |
| Glijvlak bij e groter dan 1/3 | vormfactoren, b' en gemiddelde sterkte van het gewone glijvlak, geen talud | de bron zegt hier niets over |

## Bewuste afwijkingen van D-Foundations

| Punt | Hier | D-Foundations | Gevolg |
|---|---|---|---|
| l' kleiner dan b' | maten gewisseld | niet gewisseld | bm4-8, ronde poer: 2504 tegen 2005 kN. Voor dezelfde poer met H in de andere richting geeft D-Foundations wel 2504 kN |
| Ongedraineerd schuiven | standaard hooguit 0,4 Vd | geen begrenzing | bij een lichte last veel lager |
| Glijvlak bij e groter dan 1/3 | getoetst | niet gevonden | lagere draagkracht |
| Strook met H langs de strook | reductie | geen reductie | bm4-8: 86 tegen 145 kN/m |
| Factor op cu | 1,35 | standaard 1,40 | ongedraineerd tot 4 % hoger |
| V bij schuiven | zoals opgegeven; alleen 0,9 op het grondgewicht | 0,9 op alles | geef zelf een gunstige combinatie op |
| H/V in de invloedsgrafiek bij doorponsen | V met het gewicht van de grond | V zonder dat gewicht, een bekende fout | tot 1,6 % |
| Welke laag op doorponsen | elke laag met meer dan 6 graden verschil | een laag, ook bij gelijke phi' | soms meer, soms minder toetsen |

## Benchmarks

Alle 58 elementen van de 17 bestanden met Shallow Foundations uit de testsuite van GEOLib, met de factor op cu
uit elk bestand. De afwijkingen hierboven zijn apart getoetst.

| Onderdeel | Grootste verschil |
|---|---|
| Draagkracht gedraineerd, ook gelaagd en met talud | 0,35 % |
| Draagkracht ongedraineerd, ook op een diepere laag | 0,35 %, bm4-13 (derde element) 1,7 % |
| Doorponsen gedraineerd | 2,7 % (1) |
| Schuiven | gelijk, ronde poer 0,2 % |

(1) Twee oorzaken, allebei bewust zo gelaten. D-Foundations maakt van een ronde poer eerst een vierkant en spreidt dat; hier spreidt de
cirkel zelf, wat tot 2,6 % minder draagkracht geeft. En voor H/V in de invloedsgrafiek gebruikt D-Foundations V
zonder het gewicht van de grond tot aan de diepere laag; hier telt dat gewicht mee, tot 1,6 % verschil. Met
beide keuzes van D-Foundations blijft er hooguit 0,3 % over (op de bewuste afwijkingen in bm4-8 na).

Niet vergeleken: bm4-2b ongedraineerd (cu uit de sondering), en bm4-4 en bm4-5 gedraineerd, waar door een extreem
scheve last minder dan 3 kN overblijft.
