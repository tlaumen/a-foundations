"""Pydantic-modellen, paalklassen, inlezen van sonderingen en het API-voorbeeld."""
import io
import json
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

from a_foundations import druk

HERE = Path(__file__).parent
GEF = HERE.parents[1] / "voorbeelden" / "sondering_1.gef"
CPTS = HERE / "sonderingen"

SAND = druk.Layer(top=0, soil=druk.Soil.SAND, gamma_dry=18, gamma_sat=20, phi=30)
PROFILE = druk.Profile(name="S", z=[0, -30], qc=[10, 10], layers=[SAND], phreatic=-1,
                       top_positive=-5, bottom_negative=-5)
PILE = druk.PrefabHeipaal(name="P", zijde=.29)


# ------------------------------------------------------------------------------- JSON
@pytest.mark.parametrize("obj", [
    SAND, PROFILE, PILE, druk.Options(), druk.bearing_capacity(PROFILE, PILE, -12),
    PROFILE.replace(excavation_method="begemann", edge_distance=2, excavation_level=-3),
    druk.PileClass.AVEGAARPAAL.factors,
], ids=lambda o: type(o).__name__)
def test_json_round_trip(obj):
    text = obj.model_dump_json()
    json.loads(text, parse_constant=pytest.fail)         # geen NaN of Infinity
    assert type(obj).model_validate_json(text) == obj
    assert type(obj).model_json_schema()["properties"]


def test_calculation_from_json_is_equal():
    prof = druk.Profile.model_validate_json(PROFILE.model_dump_json())
    pile = druk.PrefabHeipaal.model_validate_json(PILE.model_dump_json())
    assert druk.bearing_capacity(prof, pile, -12) == druk.bearing_capacity(PROFILE, PILE, -12)


# --------------------------------------------------------------------------- controles
@pytest.mark.parametrize("obj, changes, text", [
    (PROFILE, dict(qc=[1]), "qc"),
    (PROFILE, dict(qc=[1, 2, 3]), "even lang"),
    (PROFILE, dict(z=[-30, 0]), "aflopen"),
    (PROFILE, dict(z=[0, 0]), "aflopen"),
    (PROFILE, dict(qc=[1, -1]), "negatief"),
    (PROFILE, dict(qc=[1, float("nan")]), "finite"),
    (PROFILE, dict(layers=[]), "at least 1"),
    (PROFILE, dict(layers=[SAND.replace(top=-5), SAND]), "van boven naar beneden"),
    (PROFILE, dict(excavation_method="begemann"), "edge_distance"),
    (PROFILE, dict(fout=1), "Extra inputs"),
    (SAND, dict(soil="zandd"), "soil"),
    (SAND, dict(gamma_sat=0), "greater than 0"),
    (PILE, dict(zijde=0), "zijde"),
    (PILE, dict(paaltype="avegaarpaal"), "paaltype"),
    (druk.Options(), dict(qcza_low=20), "qcza_low"),
])
def test_invalid_input_is_refused(obj, changes, text):
    with pytest.raises(ValidationError, match=text):
        obj.replace(**changes)


def test_models_are_immutable():
    with pytest.raises(ValidationError, match="frozen"):
        PILE.zijde = .4
    assert PILE.replace(zijde=.4).zijde == .4 and PILE.zijde == .29


# ------------------------------------------------------------------------- paalklassen
def test_every_standard_class_has_factors():
    standard = [k for k in druk.PileClass if not k.custom]
    assert len(standard) == 21
    # de schroefpaal met groutschil heeft de factoren van B4
    assert len({k.factors.code for k in standard}) == 20
    for k in druk.PileClass:
        if k.custom:
            with pytest.raises(ValueError, match="geen factoren"):
                k.factors


# --------------------------------------------------------------------------- sondering
def test_gef_equals_raw_file():
    cpt = druk.Cpt.from_file(GEF)
    rows = [r.split(";") for r in GEF.read_text().split("#EOH")[1].splitlines()[1:] if r]
    assert (cpt.name, cpt.ground_level, cpt.groundwater_level) == ("CPT-01", -4.25, None)
    assert len(cpt.z) == len(rows) == 2021
    assert cpt.qc == pytest.approx([float(r[1]) for r in rows])
    # diepte is gecorrigeerd voor helling: nooit dieper dan de sondeerlengte
    assert cpt.z[0] == -4.25
    assert all(-4.25 - float(r[0]) - 1e-3 <= z for z, r in zip(cpt.z, rows))


def test_bro_xml():
    cpt = druk.Cpt.from_file(CPTS / "CPT000000155283.xml")
    assert (cpt.name, cpt.ground_level, len(cpt.z)) == ("CPT000000155283", 0.09, 305)
    assert (cpt.z[0], cpt.z[-1], max(cpt.qc)) == (-0.41, -6.48, 10.359)


def test_file_can_be_path_bytes_or_stream():
    raw = GEF.read_bytes()
    a, b, c = (druk.Cpt.from_file(f) for f in (str(GEF), raw, io.BytesIO(raw)))
    assert a == b == c
    assert druk.Cpt.from_file(raw, name="eigen").name == "eigen"


def test_predrilled_cpt():
    cpt = druk.Cpt.from_file(CPTS / "voorgeboord.gef")
    assert (cpt.ground_level, cpt.z[0], cpt.groundwater_level) == (-1.63, -3.63, -1.63)


@pytest.mark.parametrize("raw", [b"", b"geen sondering", b"<a/>",
                                 (CPTS / "example_bore.gef").read_bytes()])
def test_other_files_give_value_error(raw):
    with pytest.raises(ValueError, match="GEF- of BRO-XML"):
        druk.Cpt.from_file(raw)


def test_missing_ground_level():
    raw = GEF.read_bytes().replace(b"#ZID = 31000,-4.2500,0.0000", b"#REMARK = -")
    with pytest.raises(ValueError):
        druk.Cpt.from_file(raw)


def test_profile_from_cpt():
    cpt = druk.Cpt.from_file(GEF)
    kw = dict(phreatic=-5, top_positive=-11.5, bottom_negative=-11.5)
    prof = druk.Profile.from_cpt(cpt, layers=[SAND.replace(top=-4.25)], ocr=2, **kw)
    assert (prof.name, prof.z, prof.qc, prof.ocr) == (cpt.name, cpt.z, cpt.qc, 2)
    with pytest.raises(ValueError, match="maaiveld"):
        druk.Profile.from_cpt(cpt, layers=[SAND], **kw)


# -------------------------------------------------------------------------- REST API
def test_api_example(monkeypatch):
    pytest.importorskip("fastapi")
    pytest.importorskip("multipart")
    pytest.importorskip("httpx")
    from fastapi.testclient import TestClient

    monkeypatch.syspath_prepend(str(HERE.parents[1] / "voorbeelden"))
    from rest_api import app

    client = TestClient(app)
    r = client.post("/sondering", files={"bestand": GEF.read_bytes()})
    assert r.status_code == 200 and druk.Cpt.model_validate(r.json()) == druk.Cpt.from_file(GEF)
    assert client.post("/sondering", files={"bestand": b"x"}).status_code == 422

    body = druk.PaalDrukModel(profielen=[PROFILE], palen=[PILE],
                              puntniveaus=[-12]).model_dump(mode="json")
    r = client.post("/draagkracht", json=body)
    assert r.status_code == 200
    assert druk.Result.model_validate(r.json()[0]) == druk.bearing_capacity(PROFILE, PILE, -12)
    assert client.post("/draagkracht", json=body | {"puntniveaus": [-40]}).status_code == 422
    body["palen"][0]["paaltype"] = "heipaal"
    assert client.post("/draagkracht", json=body).status_code == 422

    from a_foundations import horizontaal
    model = horizontaal.PaalHorizontaalModel(
        top=0, water_level=-1, forces=[horizontaal.HorizontalForce(level=0, force=20)],
        layers=[horizontaal.Layer.from_druk(SAND, cohesion=0, k_top=2e4, gamma_phi=1, gamma_c=1)],
        sections=[horizontaal.PileSection.from_druk(
            PILE, bottom=-12, materiaal=horizontaal.Beton(gescheurd=True))])
    r = client.post("/horizontaal", json=model.model_dump(mode="json"))
    assert r.status_code == 200
    assert horizontaal.Result.model_validate(r.json()) == horizontaal.solve(model)
    weak = model.replace(forces=[horizontaal.HorizontalForce(level=0, force=1e5)])
    assert client.post("/horizontaal", json=weak.model_dump(mode="json")).status_code == 422
    assert client.get("/openapi.json").status_code == 200
