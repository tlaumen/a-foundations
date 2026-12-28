# Ontwikkelen

    pip install -e ".[test,geolib]"
    pytest

Zonder d-geolib of FastAPI worden de bijbehorende tests overgeslagen. De codeblokken in de README en in
`docs/` worden meegetest, inclusief de getoonde uitvoer.

| Map | Inhoud |
|---|---|
| `src/a_foundations/common.py` | basismodel en gedeelde fout |
| `src/a_foundations/bearing` | `models` (invoer, uitvoer), `piles` (paaltypen), `model` (`BearingPileModel`), `core` (rekenregels), `geolib` (beide richtingen) |
| `src/a_foundations/lateral` | `models`, `materials` (EI uit een paal), `soil` (veren), `core` en `band` (oplosser), `geolib` |
| `src/a_foundations/shallow` | `models` (invoer, uitvoer), `core` (rekenregels), `output` (tekst), `figures` |
| `voorbeelden` | losse scripts en voorbeeldsonderingen |

Namen, foutmeldingen, logging, commentaar en docstrings in `src` zijn Engels. Nederlands zijn de paaltypen, en
alles wat de gebruiker als uitvoer ziet: figuren, tabellen, uitdraai, `messages`, `warnings` en `notes`.

Regels met [BM] in de code zijn uit benchmarks afgeleid, niet uit de normtekst.

## Publiceren

Publiceren gaat alleen vanaf de eigen computer, met git en uv:

    python publish.py --dry-run     # bouwen en testen, niets uploaden
    python publish.py --test        # naar TestPyPI
    python publish.py               # naar PyPI

Pas eerst het versienummer in `src/a_foundations/__init__.py` en `CHANGELOG.md` aan en leg alles vast in
git.
