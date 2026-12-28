"""Pydantic-modellen, paalklassen, inlezen van sonderingen en het API-voorbeeld."""
import io
import json
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

from a_foundations import bearing

HERE = Path(__file__).parent
GEF = HERE.parents[1] / "voorbeelden" / "sondering_1.gef"
CPTS = HERE / "sonderingen"

SAND = bearing.Layer(top=0, soil=bearing.Soil.SAND, gamma_dry=18, gamma_sat=20, phi=30)
PROFILE = bearing.Profile(name="S", z=[0, -30], qc=[10, 10], layers=[SAND], phreatic=-1,
                          top_positive=-5, bottom_negative=-5)
PILE = bearing.PrefabHeipaal(name="P", side=.29)


# ------------------------------------------------------------------------------- JSON
@pytest.mark.parametrize("obj", [
    SAND, PROFILE, PILE, bearing.Options(), bearing.bearing_capacity(PROFILE, PILE, -12),
    PROFILE.replace(excavation_method="begemann", edge_distance=2, excavation_level=-3),
    bearing.PileClass.AVEGAARPAAL.factors,
], ids=lambda o: type(o).__name__)
def test_json_round_trip(obj):
    text = obj.model_dump_json()
    json.loads(text, parse_constant=pytest.fail)         # geen NaN of Infinity
    assert type(obj).model_validate_json(text) == obj
    assert type(obj).model_json_schema()["properties"]


def test_calculation_from_json_is_equal():
    prof = bearing.Profile.model_validate_json(PROFILE.model_dump_json())
    pile = bearing.PrefabHeipaal.model_validate_json(PILE.model_dump_json())
    assert bearing.bearing_capacity(prof, pile, -12) == bearing.bearing_capacity(PROFILE, PILE, -12)


# --------------------------------------------------------------------------- controles
@pytest.mark.parametrize("obj, changes, text", [
    (PROFILE, dict(qc=[1]), "qc"),
    (PROFILE, dict(qc=[1, 2, 3]), "equal lengths"),
    (PROFILE, dict(z=[-30, 0]), "decrease"),
    (PROFILE, dict(z=[0, 0]), "decrease"),
    (PROFILE, dict(qc=[1, -1]), "negative"),
    (PROFILE, dict(qc=[1, float("nan")]), "finite"),
    (PROFILE, dict(layers=[]), "at least 1"),
    (PROFILE, dict(layers=[SAND.replace(top=-5), SAND]), "from top to bottom"),
    (PROFILE, dict(excavation_method="begemann"), "edge_distance"),
    (PROFILE, dict(fout=1), "Extra inputs"),
    (SAND, dict(soil="zandd"), "soil"),
    (SAND, dict(gamma_sat=0), "greater than 0"),
    (PILE, dict(side=0), "side"),
    (PILE, dict(pile_type="avegaarpaal"), "pile_type"),
    (bearing.Options(), dict(qcza_low=20), "qcza_low"),
])
def test_invalid_input_is_refused(obj, changes, text):
    with pytest.raises(ValidationError, match=text):
        obj.replace(**changes)


def test_models_are_immutable():
    with pytest.raises(ValidationError, match="frozen"):
        PILE.side = .4
    assert PILE.replace(side=.4).side == .4 and PILE.side == .29


# ------------------------------------------------------------------------- paalklassen
def test_every_standard_class_has_factors():
    standard = [k for k in bearing.PileClass if not k.custom]
    assert len(standard) == 21
    # de schroefpaal met groutschil heeft de factoren van B4
    assert len({k.factors.code for k in standard}) == 20
    for k in bearing.PileClass:
        if k.custom:
            with pytest.raises(ValueError, match="no factors"):
                k.factors


# --------------------------------------------------------------------------- sondering
def test_gef_equals_raw_file():
    cpt = bearing.Cpt.from_file(GEF)
    rows = [r.split(";") for r in GEF.read_text().split("#EOH")[1].splitlines()[1:] if r]
    assert (cpt.name, cpt.ground_level, cpt.groundwater_level) == ("CPT-01", -4.25, None)
    assert len(cpt.z) == len(rows) == 2021
    assert cpt.qc == pytest.approx([float(r[1]) for r in rows])
    # diepte is gecorrigeerd voor helling: nooit dieper dan de sondeerlengte
    assert cpt.z[0] == -4.25
    assert all(-4.25 - float(r[0]) - 1e-3 <= z for z, r in zip(cpt.z, rows))


def test_bro_xml():
    cpt = bearing.Cpt.from_file(CPTS / "CPT000000155283.xml")
    assert (cpt.name, cpt.ground_level, len(cpt.z)) == ("CPT000000155283", 0.09, 305)
    assert (cpt.z[0], cpt.z[-1], max(cpt.qc)) == (-0.41, -6.48, 10.359)


def test_file_can_be_path_bytes_or_stream():
    raw = GEF.read_bytes()
    a, b, c = (bearing.Cpt.from_file(f) for f in (str(GEF), raw, io.BytesIO(raw)))
    assert a == b == c
    assert bearing.Cpt.from_file(raw, name="eigen").name == "eigen"


def test_predrilled_cpt():
    cpt = bearing.Cpt.from_file(CPTS / "voorgeboord.gef")
    assert (cpt.ground_level, cpt.z[0], cpt.groundwater_level) == (-1.63, -3.63, -1.63)


@pytest.mark.parametrize("raw", [b"", b"geen sondering", b"<a/>",
                                 (CPTS / "example_bore.gef").read_bytes()])
def test_other_files_give_value_error(raw):
    with pytest.raises(ValueError, match="GEF or BRO-XML"):
        bearing.Cpt.from_file(raw)


def test_missing_ground_level():
    raw = GEF.read_bytes().replace(b"#ZID = 31000,-4.2500,0.0000", b"#REMARK = -")
    with pytest.raises(ValueError):
        bearing.Cpt.from_file(raw)


def test_profile_from_cpt():
    cpt = bearing.Cpt.from_file(GEF)
    kw = dict(phreatic=-5, top_positive=-11.5, bottom_negative=-11.5)
    prof = bearing.Profile.from_cpt(cpt, layers=[SAND.replace(top=-4.25)], ocr=2, **kw)
    assert (prof.name, prof.z, prof.qc, prof.ocr) == (cpt.name, cpt.z, cpt.qc, 2)
    with pytest.raises(ValueError, match="ground level"):
        bearing.Profile.from_cpt(cpt, layers=[SAND], **kw)


# -------------------------------------------------------------------------- REST API
def test_api_example(monkeypatch):
    pytest.importorskip("fastapi")
    pytest.importorskip("multipart")
    pytest.importorskip("httpx")
    from fastapi.testclient import TestClient

    monkeypatch.syspath_prepend(str(HERE.parents[1] / "voorbeelden"))
    from rest_api import app

    client = TestClient(app)
    r = client.post("/sondering", files={"file": GEF.read_bytes()})
    assert r.status_code == 200 and bearing.Cpt.model_validate(r.json()) == bearing.Cpt.from_file(GEF)
    assert client.post("/sondering", files={"file": b"x"}).status_code == 422

    body = bearing.BearingPileModel(profiles=[PROFILE], piles=[PILE],
                                    tip_levels=[-12]).model_dump(mode="json")
    r = client.post("/draagkracht", json=body)
    assert r.status_code == 200
    assert bearing.Result.model_validate(r.json()[0]) == bearing.bearing_capacity(PROFILE, PILE, -12)
    assert client.post("/draagkracht", json=body | {"tip_levels": [-40]}).status_code == 422
    body["piles"][0]["pile_type"] = "heipaal"
    assert client.post("/draagkracht", json=body).status_code == 422

    from a_foundations import lateral
    model = lateral.LateralPileModel(
        top=0, water_level=-1, forces=[lateral.HorizontalForce(level=0, force=20)],
        layers=[lateral.Layer.from_bearing(SAND, cohesion=0, k_top=2e4, gamma_phi=1, gamma_c=1)],
        sections=[lateral.PileSection.from_bearing(
            PILE, bottom=-12, material=lateral.Concrete(cracked=True))])
    r = client.post("/horizontaal", json=model.model_dump(mode="json"))
    assert r.status_code == 200
    assert lateral.Result.model_validate(r.json()) == lateral.solve(model)
    weak = model.replace(forces=[lateral.HorizontalForce(level=0, force=1e5)])
    assert client.post("/horizontaal", json=weak.model_dump(mode="json")).status_code == 422
    assert client.get("/openapi.json").status_code == 200
