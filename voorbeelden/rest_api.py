"""Voorbeeld: de berekeningen achter een REST API met FastAPI.

    pip install a-foundations "fastapi[standard]"
    fastapi dev rest_api.py          # documentatie op http://127.0.0.1:8000/docs
"""
from fastapi import FastAPI, HTTPException, UploadFile

from a_foundations import bearing, lateral

app = FastAPI(title="Funderingspalen")


@app.post("/sondering")
def sondering(file: UploadFile) -> bearing.Cpt:
    """Lees een GEF- of BRO-XML-bestand."""
    try:
        return bearing.Cpt.from_file(file.file)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


@app.post("/draagkracht")
def bearing_capacity(model: bearing.BearingPileModel) -> list[bearing.Result]:
    """Draagkracht per paal, sondering en puntniveau."""
    try:
        return model.calculate()
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


@app.post("/horizontaal")
def horizontaal_belast(model: lateral.LateralPileModel) -> lateral.Result:
    """Verplaatsing en krachten in een horizontaal belaste paal."""
    try:
        return model.calculate()
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
