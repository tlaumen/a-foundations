"""Voorbeeld: de berekeningen achter een REST API met FastAPI.

    pip install a-foundations "fastapi[standard]"
    fastapi dev rest_api.py          # documentatie op http://127.0.0.1:8000/docs
"""
from fastapi import FastAPI, HTTPException, UploadFile

from a_foundations import druk, horizontaal

app = FastAPI(title="Funderingspalen")


@app.post("/sondering")
def sondering(bestand: UploadFile) -> druk.Cpt:
    """Lees een GEF- of BRO-XML-bestand."""
    try:
        return druk.Cpt.from_file(bestand.file)
    except ValueError as fout:
        raise HTTPException(422, str(fout)) from fout


@app.post("/draagkracht")
def draagkracht(model: druk.PaalDrukModel) -> list[druk.Result]:
    """Draagkracht per paal, sondering en puntniveau."""
    try:
        return model.calculate()
    except ValueError as fout:
        raise HTTPException(422, str(fout)) from fout


@app.post("/horizontaal")
def horizontaal_belast(model: horizontaal.PaalHorizontaalModel) -> horizontaal.Result:
    """Verplaatsing en krachten in een horizontaal belaste paal."""
    try:
        return model.calculate()
    except ValueError as fout:
        raise HTTPException(422, str(fout)) from fout
