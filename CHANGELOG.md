# Changelog

Alle noemenswaardige wijzigingen staan in dit bestand. De opzet volgt
[Keep a Changelog](https://keepachangelog.com/nl/1.1.0/) en de versienummers volgen
[Semantic Versioning](https://semver.org/lang/nl/). Zolang de versie met 0 begint, kan de publieke API
nog veranderen; dat staat dan hier onder "Gewijzigd".

## [0.3.0] - 2026-12-28

### Gewijzigd

**De hele API is nu Engels.** Dat geldt voor modules, klassen, velden, keuzewaarden, foutmeldingen en logging. De
oude namen bestaan niet meer, en JSON van 0.1.0 en 0.2.0 is niet meer in te lezen. De rekenregels en uitkomsten zijn
gelijk gebleven. De paaltypen (`PrefabHeipaal`, `Avegaarpaal` enzovoort) houden hun Nederlandse naam, en figuren,
tabellen en meldingen zijn Nederlands.

| Oud | Nieuw |
|---|---|
| `druk`, `horizontaal` | `bearing`, `lateral` |
| `PaalDrukModel(profielen, palen, puntniveaus, opties)` | `BearingPileModel(profiles, piles, tip_levels, options)` |
| `PaalHorizontaalModel` | `LateralPileModel` |
| `traject`, `Paal` | `level_range`, `Pile` |
| `paaltype` (in JSON) | `pile_type` |
| `zijde`, `breedte`, `lengte`, `hoogte` | `side`, `width`, `length`, `height` |
| `diameter_schacht`, `diameter_punt`, `diameter_buis`, `diameter_voetplaat` | `shaft_diameter`, `tip_diameter`, `casing_diameter`, `base_plate_diameter` |
| `wanddikte`, `lijfdikte`, `flensdikte`, `tapsheid` | `wall_thickness`, `web_thickness`, `flange_thickness`, `taper` |
| `installatie`, `groutinjectie`, `afgeperst` | `installation`, `grout_injection`, `pressure_grouted` |
| `Trekmethode` (`HEIEND`, `TRILLEND`), `trekmethode` | `ExtractionMethod` (`DRIVEN`, `VIBRATING`), `extraction_method` |
| `paalvoetvormfactor`, `diameter_grout` | `base_shape_factor`, `grout_diameter` |
| `EigenPaal(geometrie, trillend, in_de_grond_gevormd)` | `CustomPile(geometry, vibrating, cast_in_situ)` |
| `Rond`, `RondTaps`, `RondMetVoet` | `Round`, `RoundTapered`, `RoundWithBase` |
| `Rechthoek`, `RechthoekMetVoet`, `OpenBuis`, `HProfiel` | `Rectangular`, `RectangularWithBase`, `TubularPile`, `HSection` |
| `breedte_schacht`, `lengte_schacht`, `breedte_punt`, `lengte_punt`, `voethoogte` | `shaft_width`, `shaft_length`, `tip_width`, `tip_length`, `base_height` |
| `Beton(gescheurd, klasse, factor_gescheurd)`, `Staal`, `Hout` | `Concrete(cracked, strength_class, cracked_factor)`, `Steel`, `Timber` |
| `Betonklasse`, `Staalklasse` | `ConcreteClass`, `SteelClass` |
| `Buigas` (`STERK`, `ZWAK`) | `BendingAxis` (`STRONG`, `WEAK`) |
| `materiaal`, `diagonaal`, `buigas`, `PileSection.paal` | `material`, `diagonal`, `bending_axis`, `PileSection.pile` |
| `from_druk`, `to_druk`, `layers_from_druk`, `layers_to_druk` | `from_bearing`, `to_bearing`, `layers_from_bearing`, `layers_to_bearing` |

### Toegevoegd

- Module `a_foundations.shallow` voor funderingen op staal, met `ShallowFoundationModel`: stroken, rechthoekige en
  ronde poeren in gelaagde grond, met excentrische en horizontale belasting en meer belastingcombinaties.
- Toetsen op draagkracht (gedraineerd en ongedraineerd), doorponsen en schuiven. Zakking en squeezing
  worden niet getoetst; bij kans op squeezing volgt een melding.
- Grondsoorten (`SoilType`) los van de lagen, zodat je ze in meer lagen kunt gebruiken.
- `check_table` met alle toetsen per belastingcombinatie, `report` met alle gebruikte waarden, en de figuren
  `plot_model` en `plot_result`.
- Bij een excentriciteit groter dan 1/3 van de maat ook een glijvlak onder de fundering door, zonder dekking. De
  aannames daarbij zijn nog te valideren.
- Ongedraineerd schuiven is standaard begrensd op 0,4 Vd (`gap_possible`); ook dit is nog te valideren.
- Talud naast de fundering, met een of twee manieren om de taludhoek te bepalen.
- Getoetst aan 58 funderingselementen uit D-Foundations. De afwijkingen en de aannames die nog
  gevalideerd moeten worden staan in `docs/ondiep-rekenregels.md`.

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
