"""BearingPileModel: dezelfde uitkomst als de losse functies."""
import pytest
from pydantic import ValidationError

from a_foundations import bearing
from test_piles import VOORBEELDEN

ZAND = bearing.Layer(top=0, soil="sand", gamma_dry=18, gamma_sat=20, phi=32.5)
S1 = bearing.Profile(name="S1", z=[0, -10, -30], qc=[2, 10, 14], layers=[ZAND], phreatic=-1,
                     top_positive=-2, bottom_negative=-2)
S2 = S1.replace(name="S2", qc=[2, 8, 12])
P1, P2 = (bearing.PrefabHeipaal(name=f"P{z}", side=z) for z in (.29, .4))


def model(**kw):
    return bearing.BearingPileModel(**dict(profiles=[S1, S2], piles=[P1, P2],
                                           tip_levels=bearing.level_range(-12, -14, 1)) | kw)


def test_same_as_the_functions():
    options = bearing.Options(surcharge=5)
    r = model(options=options).calculate()
    assert r == bearing.bearing_capacities([S1, S2], [P1, P2], top=-12, bottom=-14, step=1,
                                           options=options)
    assert r[4] == bearing.bearing_capacity(S2, P1, -13, options, n_cpts=2)


def test_json_round_trip_with_all_pile_types():
    m = model(piles=[p.replace(name=p.pile_type) for p in VOORBEELDEN])
    assert bearing.BearingPileModel.model_validate_json(m.model_dump_json()) == m
    assert bearing.BearingPileModel.model_json_schema()


def test_traject():
    assert bearing.level_range(-12, -13) == [-12, -12.5, -13]
    assert bearing.level_range(-12, -12.95, .3) == [-12, -12.3, -12.6, -12.9]
    for wrong in ((-13, -12, .5), (-12, -13, 0)):
        with pytest.raises(ValueError, match="bottom"):
            bearing.level_range(*wrong)


@pytest.mark.parametrize("change, match", [
    (dict(profiles=[S1, S1]), "profile"), (dict(piles=[P1, P1]), "pile"),
    (dict(tip_levels=[-12, -12]), "duplicates"), (dict(tip_levels=[]), "tip_levels"),
    (dict(piles=[]), "piles"), (dict(profiles=[]), "profiles"),
])
def test_wrong_input(change, match):
    with pytest.raises(ValidationError, match=match):
        model(**change)


@pytest.mark.parametrize("levels", [[-14], [-12, -13, -14], [-14, -12, -13], bearing.level_range(-12, -14, .3)],
                         ids=str)
def test_to_geolib(levels, tmp_path):
    ga = pytest.importorskip("a_foundations.bearing.geolib")
    geolib = pytest.importorskip("geolib.models")
    m = model(tip_levels=levels, options=bearing.Options(surcharge=5))
    path = tmp_path / "m.foi"
    m.to_geolib().serialize(path)
    back = geolib.DFoundationsModel()
    back.parse(path)
    got = {(r.pile, r.cpt, r.level): r.rc_net_d for r in ga.calculate(back)}
    assert got == pytest.approx({(r.pile, r.cpt, r.level): r.rc_net_d for r in m.calculate()})


def test_to_geolib_needs_a_fixed_step():
    pytest.importorskip("geolib")
    from a_foundations.bearing.geolib import UnsupportedModel
    with pytest.raises(UnsupportedModel, match="constant step"):
        model(tip_levels=[-12, -13, -15]).to_geolib()
