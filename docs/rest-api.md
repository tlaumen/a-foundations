# Achter een REST API

De voorbeelden gaan verder met `s1`, `pile` en de andere objecten uit de tutorial in de
[README](../README.md).

Alle modellen gaan van en naar JSON. Het veld `pile_type` bepaalt welke paal het is; `bearing.Pile` is
de type-aanduiding voor een willekeurige paal. Foute invoer geeft een `ValidationError` met het veld
erbij.

```python
from pydantic import TypeAdapter

reader = TypeAdapter(bearing.Pile)
pile2 = reader.validate_json('{"pile_type": "avegaarpaal", "name": "Avegaar 500", "diameter": 0.5}')
print(type(pile2).__name__, pile2.diameter)

try:
    reader.validate_json('{"pile_type": "avegaarpaal", "name": "Avegaar 500"}')
except ValueError as error:
    print("geweigerd:", error.errors()[0]["loc"], error.errors()[0]["msg"])
```

```text
Avegaarpaal 0.5
geweigerd: ('avegaarpaal', 'diameter') Field required
```

Een hele berekening past in een `bearing.BearingPileModel` of `lateral.LateralPileModel`. Die kun je dus
rechtstreeks als invoer van een endpoint gebruiken.

Een werkende FastAPI-toepassing voor `bearing` en `lateral`, met een upload voor sonderingen, staat in
`voorbeelden/rest_api.py`:

    pip install a-foundations "fastapi[standard]"
    fastapi dev voorbeelden/rest_api.py

Kan een berekening niet, zoals bij een te korte sondering of bezwijkende grond, dan komt er een
`ValueError`. Vang die op en geef er een 4xx-antwoord van.

Een `lateral.Result` bevat het hele verloop over de diepte en is daardoor ongeveer 100 kB groot. Een
grotere `element_size` in `calculate` maakt het kleiner.
