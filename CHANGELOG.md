# Changelog

Alle noemenswaardige wijzigingen staan in dit bestand. De opzet volgt
[Keep a Changelog](https://keepachangelog.com/nl/1.1.0/) en de versienummers volgen
[Semantic Versioning](https://semver.org/lang/nl/). Zolang de versie met 0 begint, kan de publieke API
nog veranderen; dat staat dan hier onder "Gewijzigd".

## [0.2.0] - 2026-12-27

### Toegevoegd

- `druk.PaalDrukModel`: alle invoer van een drukpaalberekening bij elkaar, met `calculate()` en
  `to_geolib()`. De losse functies zoals `bearing_capacity` blijven bestaan.
- `druk.traject`: een reeks puntniveaus met een vaste stap.
- `horizontaal.PaalHorizontaalModel.calculate()`, met dezelfde uitkomst als `solve`.
- `druk.geolib.to_geolib`, en `PaalDrukModel.to_geolib()`: maak een `DFoundationsModel` van d-geolib, om als
  `.foi` te openen in D-Foundations. Waarden die GEOLib in dat bestand afrondt, meestal op hele
  centimeters, komen als INFO in de logging.

### Gewijzigd

- `horizontaal.PileModel` heet nu `horizontaal.PaalHorizontaalModel`. De oude naam bestaat niet meer; de
  velden zijn gelijk gebleven.
- Het voorbeeld `rest_api.py` neemt voor `/draagkracht` nu een `PaalDrukModel` aan.

## [0.1.0] - 2026-12-26

Eerste uitgave.

### Toegevoegd

**Drukpalen (`a_foundations.druk`)**

- Draagkracht op een vast puntniveau volgens NEN 9997-1, methode Koppejan: puntweerstand,
  schachtweerstand en negatieve kleef, met `bearing_capacity` en voor een reeks niveaus
  `bearing_capacities`.
- Sonderingen inlezen uit GEF en BRO-XML met `Cpt.from_file`, via pygef.
- 18 paaltypen met elk hun eigen invoer, van `PrefabHeipaal` tot `AnkerpaalTypeE`, en `EigenPaal` voor
  eigen factoren en vormen. Paalklassefactoren van 2025 en 2017.
- Paalvoetvormfactor beta berekend uit figuur 7.i, of zelf op te geven.
- Schroefpalen met groutschil, met de gemiddelde diameter van schacht en punt.
- Ontgraving volgens Safe NEN of Begemann, OCR-reductie, bovenbelasting, kleeflagen en paalgroepen.
- Getoetst aan D-Foundations 25.1.

**Horizontaal belaste palen (`a_foundations.horizontaal`)**

- Elastische ligger, tweede orde, op elasto-plastische grondveren met de grensspanning van Brinch Hansen,
  met `solve`.
- Buigstijfheid en breedte afgeleid uit een paal van `druk` en het materiaal: beton (gescheurd of
  ongescheurd), staal of hout. Aannames staan in `notes` en gaan als INFO naar de logging.
- Grondlagen omzetten van en naar `druk`, met partiele factoren op phi en cohesie.
- Starre en verende steunpunten, meerdere paalsecties en het opsplitsen van dikke lagen.
- Getoetst aan D-Sheet Piling.

**Algemeen**

- Alle invoer en uitvoer als Pydantic-modellen, van en naar JSON, met een voorbeeld voor FastAPI.
- Tabellen (polars) en figuren (matplotlib, extra `plot`) voor beide modules.
- Adapters voor modellen uit d-geolib (extra `geolib`) en voor .shi-bestanden.

### Bekende beperkingen

- Figuur 7.i is afgelezen en geijkt, niet overgenomen uit de norm. Bij een veel bredere punt dan schacht
  is beta minder zeker.
- De waarden van xi vanaf 4 sonderingen zijn niet getoetst.
- Rs bij ontgraving wijkt tot 1,3 % af van D-Foundations.
- De groutschil en de afgeleide buigstijfheid zijn niet door een benchmark gedekt.

Meer hierover onder "Let op" in [docs/druk-rekenregels.md](docs/druk-rekenregels.md#let-op) en
[docs/horizontaal.md](docs/horizontaal.md#let-op).
