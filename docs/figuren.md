# Tabellen en figuren

De voorbeelden gaan verder met `s1`, `cpt`, `results`, `model` en de andere objecten uit de tutorial in
de [README](../README.md). Figuren vragen `pip install "a-foundations[plot]"`.

Elke functie geeft een matplotlib-`Figure`. Opslaan gaat met `fig.savefig("naam.png")` of `.pdf`, tonen
met `plt.show()`. Maak je er veel achter elkaar, sluit ze dan met `plt.close(fig)`. Alle afbeeldingen
hieronder komen uit `voorbeelden/figuren.py`.

## Drukpalen

### Sondering en grondprofiel

`bearing.plot_profile(s1)` toont qc, het wrijvingsgetal Rf, de grondlagen, de grondwaterstand, de zones met
negatieve en positieve kleef en een ontgraving. Rf komt uit het sondeerbestand en is alleen voor de
figuur; zonder Rf vervalt dat paneel. De schaal van Rf loopt tot 10 %.

![Sondering met kleefzones en ontgraving](img/druk_profiel.png)

### Draagkracht over de diepte

```python
results = bearing.BearingPileModel(
    profiles=[s1, s2], piles=piles, tip_levels=bearing.level_range(-12.0, -20.0, 0.5),
    options=bearing.Options(surcharge=5.0),
).calculate()
print(len(results))
```

```text
68
```

De volgorde is per paal, per sondering en dan van boven naar beneden. Elke paal en sondering heeft een
eigen naam nodig. De functie `bearing.bearing_capacities` doet hetzelfde zonder model.

`bearing.plot_capacity(s1, results)` zet het draagvermogen naast het grondprofiel en qc, met een lijn per
paal. Standaard is dat Rc;cal;max: punt plus schacht, zonder xi en gamma. Met `quantity` kies je
`rb_cal_max`, `rs_cal_max`, `rc_d`, `fnk_d` of `rc_net_d`. Een figuur gaat over een sondering en hooguit
acht palen. Met `bottom` kort je de diepte in.

![Draagvermogen per paal over de diepte](img/druk_draagvermogen.png)

### Tabellen

`bearing.capacity_tables` geeft per (paal, sondering) een polars-tabel met Rb;cal;max, Rs;cal;max, Rc;d,
Fnk;d en Rc;net;d in kN.

```python
table = bearing.capacity_tables(results)["Prefab 290x290", "CPT-01"]
print(table.columns)
print(table["Rc;net;d"].round(0).to_list()[-3:])
```

```text
['Niveau', 'Rb;cal;max', 'Rs;cal;max', 'Rc;d', 'Fnk;d', 'Rc;net;d']
[837.0, 868.0, 902.0]
```

`tabel.write_csv("tabel.csv")` schrijft hem weg. `bearing.plot_tables(results)` geeft dezelfde tabellen
als figuur, bijvoorbeeld voor een rapport.

![Tabel met draagkracht over de diepte](img/druk_tabel.png)

## Funderingen op staal

`shallow.plot_model` en `shallow.plot_result`, zie [ondiep.md](ondiep.md#figuren).

## Horizontaal belaste palen

### Stijfheid van de grond

`lateral.plot_stiffness(model, cpt)` toont het grondprofiel, qc en de beddingsconstante k tot de
paalpunt. Zonder `cpt` vervalt het paneel met qc.

![Beddingsconstante over de diepte](img/horizontaal_stijfheid.png)

### Paal, verplaatsing en moment

`lateral.plot_result(model, r)` toont de paal in de grond met de belasting links en de steunpunten
rechts, en daarnaast de verplaatsing en het moment. De normaalkracht is een pijl op de paalkop: omlaag is
druk, omhoog is trek. De paalbreedte is niet op schaal.

Bij beide lijnen staan het maximum en het minimum. Het kleinste van die twee vervalt als het er niet toe
doet: onder 5 % van het grootste, of onder 0,5 mm of 1 kNm.
 Een toelaatbaar
moment staat er als stippellijn bij zodra het moment er in de buurt komt. Waarschuwingen staan onderaan.

![Paal, verplaatsing en moment over de diepte](img/horizontaal_resultaat.png)

De kleur van een laag volgt uit de naam, die `Layer.from_bearing` invult met de grondsoort. Een eigen naam
geeft een grijze laag met die naam.
