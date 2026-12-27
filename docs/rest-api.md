# Achter een REST API

De voorbeelden gaan verder met `s1`, `paal` en de andere objecten uit de tutorial in de
[README](../README.md).

Alle modellen gaan van en naar JSON. Het veld `paaltype` bepaalt welke paal het is; `druk.Paal` is
de type-aanduiding voor een willekeurige paal. Foute invoer geeft een `ValidationError` met het veld
erbij.

```python
from pydantic import TypeAdapter

lezer = TypeAdapter(druk.Paal)
paal2 = lezer.validate_json('{"paaltype": "avegaarpaal", "name": "Avegaar 500", "diameter": 0.5}')
print(type(paal2).__name__, paal2.diameter)

try:
    lezer.validate_json('{"paaltype": "avegaarpaal", "name": "Avegaar 500"}')
except ValueError as fout:
    print("geweigerd:", fout.errors()[0]["loc"], fout.errors()[0]["msg"])
```

```text
Avegaarpaal 0.5
geweigerd: ('avegaarpaal', 'diameter') Field required
```

Een hele berekening past in een `druk.PaalDrukModel` of `horizontaal.PaalHorizontaalModel`. Die kun je dus
rechtstreeks als invoer van een endpoint gebruiken.

Een werkende FastAPI-toepassing voor `druk` en `horizontaal`, met een upload voor sonderingen, staat in
`voorbeelden/rest_api.py`:

    pip install a-foundations "fastapi[standard]"
    fastapi dev voorbeelden/rest_api.py

Kan een berekening niet, zoals bij een te korte sondering of bezwijkende grond, dan komt er een
`ValueError`. Vang die op en geef er een 4xx-antwoord van.

Een `horizontaal.Result` bevat het hele verloop over de diepte en is daardoor ongeveer 100 kB groot. Een
grotere `element_size` in `calculate` maakt het kleiner.
