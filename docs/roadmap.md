# Roadmap

Wat er nog komt, op volgorde van prioriteit. Er zijn geen data aan verbonden. Wat er al is staat in de
[CHANGELOG](../CHANGELOG.md).

## 1. Drukpalen (`bearing`)

### Toets

- [ ] Gemiddelde en laagste draagkracht over de sonderingen bepalen
- [ ] xi4 toepassen op de laagste draagkracht, naast xi3 op het gemiddelde
- [ ] Belasting op de paal als invoer
- [ ] Unity check van de belasting tegen de draagkracht

### Zakking van een enkele paal

- [ ] Last-zakkingslijn van de punt
- [ ] Last-zakkingslijn van de schacht
- [ ] Zakking van de paalpunt bij een gegeven belasting
- [ ] Elastische verkorting van de paal
- [ ] Zakking van de paalkop

### Palenplan

- [ ] Positie per paal
- [ ] Belasting per paal
- [ ] Invloedsoppervlak per paal uit de posities
- [ ] Groepseffect bij negatieve kleef met dat oppervlak

### Zakking van een paalgroep

- [ ] Zakking door samendrukking van de lagen onder de punt
- [ ] Zakkingsverschil en rotatie tussen palen
- [ ] Toets in de uiterste grenstoestand
- [ ] Toets in de bruikbaarheidsgrenstoestand

### Aanvullingen

- [ ] Wateroverspanning per laag
- [ ] Begemann met een eindige ontgraving
- [ ] Almere-regels

## 2. Squeezing bij funderingen op staal (`shallow`)

- [ ] Bepalen wanneer squeezing getoetst moet worden
- [ ] Weerstand tegen squeezing berekenen
- [ ] Squeezing opnemen in de tabel, uitdraai en figuur met toetsen

## 3. Trekpalen (nieuwe module)

- [ ] Factoren op trek per paaltype
- [ ] Schachtwrijving op trek uit de sondering
- [ ] Reductie van qc door ontgraving
- [ ] Trekdraagkracht van een enkele paal
- [ ] Effect van het installeren van de groep op qc
- [ ] Effect van de trekkracht in de groep op qc
- [ ] Kluitgewicht
- [ ] Wisselende belasting
- [ ] Unity check
- [ ] Tabellen en figuren

## 4. Horizontaal belaste palen (`lateral`)

### Belasting door grond

- [ ] Grondverplaatsing over de diepte als invoer
- [ ] Grondveren laten reageren op het verschil tussen paal en grond
- [ ] Grondverplaatsing tonen in de figuren

### Partiele factoren

- [ ] Factoren voor horizontaal belaste palen vaststellen met CUR 228, los van die voor damwanden
- [ ] Deze factoren als keuze aanbieden, naast zelf ingevulde waarden
