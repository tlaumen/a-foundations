"""De code in de README en in docs/ moet werken en de getoonde uitvoer geven."""
import re
import sys
from pathlib import Path
from typing import get_args

import pytest

from a_foundations import bearing, lateral, shallow

ROOT = Path(__file__).parents[1]
README = ROOT / "README.md"
REPOSITORY = (r"https://(github|raw\.githubusercontent)\.com/tlaumen/a-foundations/"
              r"((blob|tree)/)?main/")
PAGES = [README, *sorted((ROOT / "docs").glob("*.md"))]


def run(path: Path, namespace: dict, capsys) -> int:
    """Voer de codeblokken uit en vergelijk de uitvoer."""
    text = path.read_text("utf-8")
    parts = re.findall(r"```python\n(.*?)```\n(?:\n```text\n(.*?)```)?", text, re.S)
    for code, expected in parts:
        exec(code, namespace)
        assert capsys.readouterr().out == expected, code
    return len(parts)


@pytest.fixture
def tutorial(capsys, monkeypatch):
    monkeypatch.chdir(ROOT)                   # de tutorial leest de GEF-bestanden in voorbeelden/
    pytest.importorskip("matplotlib").use("Agg")
    namespace: dict = {}
    assert run(README, namespace, capsys) >= 10
    yield namespace
    import matplotlib.pyplot as plt

    plt.close("all")


def test_readme(tutorial):
    pass


@pytest.mark.parametrize("path", PAGES[1:], ids=lambda p: p.stem)
def test_docs(path, tutorial, capsys):
    run(path, tutorial, capsys)


def test_links_exist():
    for path in [*PAGES, ROOT / "CHANGELOG.md"]:
        # de README gebruikt volledige adressen, zodat de links ook op PyPI werken
        text = re.sub(REPOSITORY, "", path.read_text("utf-8"))
        if path == README:
            assert "](docs/" not in path.read_text("utf-8")
        for target, anchor in re.findall(r"\]\((?!http)([^)#]*)(?:#([^)]*))?\)", text):
            page = (path.parent / target) if target else path
            assert page.exists(), (path.name, target)
            if anchor:
                heads = re.findall(r"^#+ (.*)$", page.read_text("utf-8"), re.M)
                slugs = [re.sub(r"[^\w\- ]", "", h.lower()).replace(" ", "-") for h in heads]
                assert anchor in slugs, (path.name, target, anchor)


def test_changelog_has_the_current_version():
    from a_foundations import __version__

    text = (ROOT / "CHANGELOG.md").read_text("utf-8")
    assert re.search(r"^## \[(.+?)\]", text, re.M)[1] == __version__


def test_table_of_pile_types_is_complete():
    """Elke paal staat in de tabel, met al zijn verplichte velden en alleen bestaande velden."""
    text = (ROOT / "docs" / "druk.md").read_text("utf-8")
    rows = dict(re.findall(r"^\| `(\w+)` \| (`.*?) \|", text, re.M))
    shapes = get_args(bearing.CustomPile.model_fields["geometry"].annotation)
    for strength_class in (*get_args(get_args(bearing.Pile)[0]), *shapes):
        shown = set(re.findall(r"`(\w+)`", rows[strength_class.__name__]))
        fields = strength_class.model_fields
        assert {n for n, f in fields.items() if f.is_required()} - {"name"} <= shown
        assert shown <= set(fields), strength_class


@pytest.mark.parametrize("module", [bearing, lateral, shallow], ids=lambda m: m.__name__)
def test_public_api_is_complete(module):
    assert all(hasattr(module, name) for name in module.__all__)
    short = module.__name__.split(".")[-1]
    used = {name for path in PAGES
            for name in re.findall(rf"\b{short}\.([A-Za-z_]+)", path.read_text("utf-8"))}
    assert used - {"geolib", "md"} <= set(module.__all__)


def test_core_stays_light():
    import subprocess

    code = ("import sys; from a_foundations import bearing, lateral, shallow; "
            "print([m for m in ('geolib', 'scipy', 'matplotlib') if m in sys.modules])")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert out.stdout.strip() == "[]"
