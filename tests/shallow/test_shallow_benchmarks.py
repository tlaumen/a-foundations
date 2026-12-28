"""Vergelijking met D-Foundations (bm4 en Tutorial-6 uit de testsuite van GEOLib)."""
import pytest
from fod_shallow import ALLES

from a_foundations.shallow import CircularFooting, core

PER_NAAM = {s.naam: s for s in ALLES}
# vrijwel geen draagkracht door een extreem scheve last: verschil in kN zonder betekenis
SCHEEF = {"bm4-4#1", "bm4-4#2", "bm4-5#1"}
WISSEL = {"bm4-4#1", "bm4-8#7", "bm4-8#8"}      # l' < b': D-Foundations wisselt de maten niet
LANGS = {"bm4-8#11"}                            # strook met H langs: D-Foundations reduceert niet


@pytest.fixture(params=ALLES, ids=lambda s: s.naam)
def som(request, monkeypatch):
    monkeypatch.setattr(core, "GAMMA_CU", request.param.gamma_cu)
    return request.param


def basis(som, last=0):
    return core.foundation_plane(som.model, som.model.loads[last])


def ponsvlak(som):
    """Het vlak dat D-Foundations koos, te herkennen aan de last."""
    base = basis(som)
    for lay in som.model.layers:
        if base.level - 5 < lay.top < base.level:
            plane = core.fictitious_plane(som.model, base, lay.top)
            if abs(plane.V - som.uit["dpFs_v_d"]) < 0.2:
                return plane
    return None


def test_all_files_are_read():
    assert len(ALLES) == 58


def test_drained(som):
    if som.naam in SCHEEF | WISSEL | LANGS:
        pytest.skip("bekende afwijking, zie test_known_deviations")
    assert core.bearing_capacity_drained(som.model, basis(som)).resistance == pytest.approx(
        som.uit["dFr_v_d"], rel=0.0035)


def test_undrained(som):
    base, plane = basis(som), ponsvlak(som)
    if not som.uit["uFr_v_d"] or som.naam.startswith("bm4-2b"):
        pytest.skip("niet cohesief, of cu uit de sondering")
    if som.naam in WISSEL | LANGS:
        pytest.skip("bekende afwijking")
    on_layer = plane is not None and som.uit["uFs_v_d"] != base.V
    r = core.bearing_capacity_undrained(som.model, plane if on_layer else base).resistance
    rel = 0.018 if som.naam == "bm4-13#3" else 0.0035 if isinstance(som.model.foundation, CircularFooting) else 1e-6
    assert r == pytest.approx(som.uit["uFr_v_d"], rel=rel)


def test_drained_punching(som):
    plane = ponsvlak(som)
    if not som.uit["dpFr_v_d"] or plane is None or som.naam in WISSEL | LANGS:
        pytest.skip("geen doorponsen of bekende afwijking")
    assert core.bearing_capacity_drained(som.model, plane).resistance == pytest.approx(
        som.uit["dpFr_v_d"], rel=0.027)


def test_sliding(som):
    if not som.uit["Fs_h_d"]:
        pytest.skip("geen horizontale last")
    r = core.check(som.model, som.model.loads[1])     # 0,9 V, zoals D-Foundations
    for kind, key in (("sliding_drained", "dSh_d"), ("sliding_undrained", "uSh_d")):
        found = [t.resistance for t in r.checks if t.kind == kind]
        if found and som.uit[key]:
            rel = 0.0035 if isinstance(som.model.foundation, CircularFooting) else 1e-5
            assert min(found) == pytest.approx(som.uit[key], rel=rel)


def test_known_deviations():
    """Bewust anders dan D-Foundations; vastgelegd in docs/ondiep-rekenregels.md."""
    def drained(naam):
        s = PER_NAAM[naam]
        return core.bearing_capacity_drained(s.model, basis(s)).resistance, s.uit["dFr_v_d"]

    # ronde poer: de richting van H mag niet uitmaken
    ours, theirs = drained("bm4-8#7")
    assert ours == pytest.approx(drained("bm4-8#5")[0]) == pytest.approx(2504.2, abs=0.1)
    assert theirs == pytest.approx(2004.9, abs=0.1)
    # strook met H langs de strook: wel reductie
    ours, theirs = drained("bm4-8#11")
    assert (ours, theirs) == (pytest.approx(85.8, abs=0.1), pytest.approx(145.2, abs=0.1))
    for naam in SCHEEF:
        ours, theirs = drained(naam)
        assert abs(ours - theirs) < 3               # kN
