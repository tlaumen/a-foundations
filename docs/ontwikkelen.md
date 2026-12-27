# Ontwikkelen

    pip install -e ".[test,geolib]"
    pytest

Zonder d-geolib of FastAPI worden de bijbehorende tests overgeslagen. De codeblokken in de README en in
`docs/` worden meegetest, inclusief de getoonde uitvoer.

| Map | Inhoud |
|---|---|
| `src/a_foundations/basis.py` | basismodel en gedeelde fout |
| `src/a_foundations/druk` | `modellen` (invoer, uitvoer), `palen` (paaltypen), `model` (`PaalDrukModel`), `kern` (rekenregels), `geolib` (beide richtingen) |
| `src/a_foundations/horizontaal` | `modellen`, `materialen` (EI uit een paal), `grond` (veren), `kern` en `band` (oplosser), `geolib` |
| `voorbeelden` | losse scripts en voorbeeldsonderingen |

Regels met [BM] in de code zijn uit benchmarks afgeleid, niet uit de normtekst.

## Publiceren

Publiceren gaat alleen vanaf de eigen computer, met git en uv:

    python publish.py --dry-run     # bouwen en testen, niets uploaden
    python publish.py --test        # naar TestPyPI
    python publish.py               # naar PyPI

Pas eerst het versienummer in `src/a_foundations/__init__.py` en `CHANGELOG.md` aan en leg alles vast in
git.
