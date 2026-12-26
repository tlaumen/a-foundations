"""Voorbeeld: de berekeningen achter een REST API met FastAPI.

    pip install a-foundations "fastapi[standard]"
    fastapi dev rest_api.py          # documentatie op http://127.0.0.1:8000/docs
"""
from fastapi import FastAPI, HTTPException, UploadFile
from pydantic import BaseModel

from a_foundations import druk, horizontaal

app = FastAPI(title="Funderingspalen")


class Aanvraag(BaseModel):
    sonderingen: list[druk.Profile]
    paal: druk.Paal
    niveau: float
    opties: druk.Options = druk.Options()


@app.post("/sondering")
def sondering(bestand: UploadFile) -> druk.Cpt:
    """Lees een GEF- of BRO-XML-bestand."""
    try:
        return druk.Cpt.from_file(bestand.file)
    except ValueError as fout:
        raise HTTPException(422, str(fout)) from fout


@app.post("/draagkracht")
def draagkracht(aanvraag: Aanvraag) -> list[druk.Result]:
    """Draagkracht op een puntniveau, per sondering."""
    n = len(aanvraag.sonderingen)
    try:
        return [druk.bearing_capacity(s, aanvraag.paal, aanvraag.niveau, aanvraag.opties, n_cpts=n)
                for s in aanvraag.sonderingen]
    except ValueError as fout:
        raise HTTPException(422, str(fout)) from fout


@app.post("/horizontaal")
def horizontaal_belast(model: horizontaal.PileModel) -> horizontaal.Result:
    """Verplaatsing en krachten in een horizontaal belaste paal."""
    try:
        return horizontaal.solve(model)
    except ValueError as fout:
        raise HTTPException(422, str(fout)) from fout
