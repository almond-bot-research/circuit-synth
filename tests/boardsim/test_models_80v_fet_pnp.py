"""The models of the 80 V input transistor (BSC030N08NS5) and of the PNP (BC856B), held against their data sheets.

Same form as ``test_models.py``: each model is run alone on a one-part
netlist at the data sheet's test conditions. The last tests run the PNP the
way an interlock uses it: emitter and base across a switch, collector into a
divider.
"""

from __future__ import annotations

import pytest

from circuit_synth.boardsim import Analysis, Board, load_config, soa
from circuit_synth.boardsim.parts import all_models, find
from circuit_synth.boardsim.spice import Corner, Deck
from circuit_synth.boardsim.spice.runner import run

from . import helpers as h

pytestmark = h.needs_ngspice

TOML = """
[inputs.VIN]
min = 18.0
nom = 24.0
max = 30.0
source = "test"
"""

FET_PINS = {"4": ("G", "G"), "5": ("D", "D"), "1": ("S", "GND")}
NEW, OLD = "BSC030N08NS5ATMA1", "BSC028N06NSATMA1"


def one_part(tmp_path, part, corner=None):
    config = load_config(h.design(tmp_path, [part], TOML))
    board = Board.load(config.netlist)
    Analysis(board, config)
    deck = Deck(board, corner or Corner())
    deck.include(part["address"])
    return board, deck


def fet(tmp_path, pins=FET_PINS, mpn=NEW):
    return one_part(tmp_path, h.part("Q1", mpn[:11], "q", pins, mpn=mpn))


def op(deck, *save):
    return run(deck.text([".op"], list(save))).plot("op")


# --- BSC030N08NS5 -------------------------------------------------------------------------------------------------------


def test_80v_fet_is_found_by_its_ordering_code_and_carries_the_data_sheet_ratings(
    tmp_path,
):
    board, _deck = fet(tmp_path)
    model = find(board.parts["Q1"])
    assert model.name == "BSC030N08NS5"
    r = model.ratings
    assert (r["vds_max"], r["vgs_max"], r["tj_max"]) == (80, 20, 150.0)
    assert r["vgs_th"] == (2.2, 3.0, 3.8) and r["vgs_th_id"] == 95e-6
    assert (r["rds_on"], r["rds_on_max"]) == (2.6e-3, 3.0e-3)
    assert (r["ciss"], r["ciss_max"], r["qg"]) == (4300e-12, 5600e-12, 61e-9)
    assert (r["id_pulse_max"], r["eas_max"], r["rth_jc"]) == (644.0, 250e-3, 0.9)
    # the 60 V part it replaces is still its own model
    board, _deck = fet(tmp_path / "old", mpn=OLD)
    assert find(board.parts["Q1"]).name == "BSC028N06NS"


def test_80v_fet_on_resistance_at_the_data_sheet_point(tmp_path):
    board, deck = fet(tmp_path)
    ratings = find(board.parts["Q1"]).ratings
    deck.add("Vg g 0 10", "Id 0 d 50")
    rds = float(op(deck, "v(d)")["d"][0]) / 50
    assert rds == pytest.approx(ratings["rds_on"], rel=0.15)
    assert rds < ratings["rds_on_max"]


def test_80v_fet_threshold_at_the_data_sheet_current(tmp_path):
    # gate tied to drain, the threshold's test current forced through: the gate sits at the typical threshold
    pins = {"4": ("G", "D"), "5": ("D", "D"), "1": ("S", "GND")}
    board, deck = fet(tmp_path, pins)
    lo, typ, hi = find(board.parts["Q1"]).ratings["vgs_th"]
    deck.add("Id 0 d 95u")
    v = float(op(deck, "v(d)")["d"][0])
    assert v == pytest.approx(typ, abs=0.1)
    assert lo < v < hi


@pytest.mark.parametrize(
    "vgs,amps", [(4.2, 13.6), (4.6, 44.8), (5.0, 93.2), (5.4, 158.0)]
)
def test_80v_fet_follows_the_typical_transfer_curve(tmp_path, vgs, amps):
    # Diagram 7 at 25 degC, in saturation (|VDS| > 2 |ID| RDS(on)max): the linear region of an inrush or of a
    # switch closing under load is on this curve
    _board, deck = fet(tmp_path)
    deck.add(f"Vg g 0 {vgs}", "Vd d 0 3")
    assert -float(op(deck, "i(vd)")["i(vd)"][0]) == pytest.approx(amps, rel=0.15)


def test_80v_fet_is_off_below_its_threshold_and_has_a_body_diode(tmp_path):
    _board, deck = fet(tmp_path)
    deck.add("Vg g 0 0", "Vd d 0 58")
    assert abs(float(op(deck, "i(vd)")["i(vd)"][0])) < 1e-4
    _board, deck = fet(tmp_path / "rev")
    deck.add("Vg g 0 0", "Id d 0 50")  # 50 A from source to drain
    assert -1.1 < float(op(deck, "v(d)")["d"][0]) < -0.7  # 0.9 V typ, 1.1 V max


def test_80v_fet_gate_charge_to_the_plateau(tmp_path):
    # 1 mA into the gate with 40 V on the drain through 0.8 Ohm (50 A when on). The gate reaches the plateau
    # after Qgs (20 nC typ) at 4.6 V typ. The plateau itself is shorter than the part's: the data sheet has
    # Qgs + Qgd = 33 nC, the model's gate-drain capacitance (fit_vdmos: 10 x Crss at the most) holds less.
    # Good for a gate driven slowly through a large external capacitor; not for switching-loss figures.
    _board, deck = fet(tmp_path)
    deck.add(
        "Ig 0 g PWL(0 0 1u 0 1.01u 1m)",
        "Rgs g 0 100Meg",
        "Vdd vdd 0 40",
        "Rl vdd d 0.8",
    )
    p = run(deck.text([".tran 0.1u 80u"], ["v(g)", "v(d)"])).plot()
    t, g, d = p.x, p["g"], p["d"]
    q_plateau = (float(t[(d < 39.0).argmax()]) - 1e-6) * 1e-3  # charge = 1 mA x time
    q_on = (float(t[(d < 2.0).argmax()]) - 1e-6) * 1e-3
    assert 12e-9 < q_plateau < 24e-9
    assert q_plateau < q_on < 33e-9
    assert 4.0 < float(g[(d < 20.0).argmax()]) < 5.2  # 4.6 V typ at 50 A


def test_80v_fet_soa_points_and_derating():
    r_new, r_old = (
        next(mod for mod in all_models() if mod.name == name).ratings
        for name in ("BSC030N08NS5", "BSC028N06NS")
    )
    # points of Diagram 3 at TC = 25 degC
    assert soa.limit(r_new, 10.0, None) == pytest.approx(1.645, rel=0.02)
    assert soa.limit(r_new, 30.0, None) == pytest.approx(0.183, rel=0.02)
    assert soa.limit(r_new, 30.0, 1e-2) == pytest.approx(0.442, rel=0.02)
    assert soa.limit(r_new, 30.0, 1e-3) == pytest.approx(1.575, rel=0.02)
    assert soa.limit(r_new, 30.0, 1e-4) == pytest.approx(16.8, rel=0.02)
    assert soa.limit(r_new, 20.0, 1e-6) == pytest.approx(644.0, rel=0.01)
    assert soa.limit(r_new, 80.0, None) == pytest.approx(0.0257, rel=0.02)
    # 150 degC junction limit: half the current at a case of 87.5 degC, and the DC line from 0.1 s on
    assert soa.derating(r_new, 87.5) == pytest.approx(0.5)
    assert soa.dc_time(r_new) == pytest.approx(0.1)
    # what the part was chosen on: at a 60 degC case its DC and 10 ms lines are not below the 60 V part's
    # from 5 V to 60 V. (Its 100 us line is: 13 % lower at 30 V.)
    for volts in (5.0, 10.0, 13.6, 20.0, 24.0, 30.0, 40.0, 58.0, 60.0):
        for tp in (None, 1e-2):
            assert soa.limit(r_new, volts, tp, tc=60.0) >= soa.limit(
                r_old, volts, tp, tc=60.0
            )
    assert soa.limit(r_new, 30.0, 1e-4, tc=60.0) == pytest.approx(
        0.87 * soa.limit(r_old, 30.0, 1e-4, tc=60.0), rel=0.02
    )


# --- BC856B ---------------------------------------------------------------------------------------------------------------

PNP_PINS = {"1": "B", "2": "E", "3": "C"}


def pnp(tmp_path, corner=None):
    return one_part(
        tmp_path, h.part("Q1", "BC856B", "q", PNP_PINS, mpn="SBC856BLT1G"), corner
    )


def test_pnp_is_found_by_both_ordering_codes(tmp_path):
    board, _deck = pnp(tmp_path)
    model = find(board.parts["Q1"])
    assert model.name == "BC856B" and model.kind == "pnp"
    assert (model.ratings["vceo"], model.ratings["vcbo"], model.ratings["vebo"]) == (
        65,
        80,
        5.0,
    )
    board, _deck = one_part(
        tmp_path / "plain", h.part("Q1", "BC856B", "q", PNP_PINS, mpn="BC856BLT1G")
    )
    assert find(board.parts["Q1"]).name == "BC856B"


def test_pnp_saturates_and_cuts_off(tmp_path):
    board, deck = pnp(tmp_path)
    ratings = find(board.parts["Q1"]).ratings
    # the data sheet's saturation point: 10 mA with 0.5 mA out of the base
    deck.add("Ve e 0 5", "Ib b 0 0.5m", "Ic c 0 10m")
    p = op(deck, "v(b)", "v(c)")
    assert 0.0 < 5.0 - float(p["c"][0]) < ratings["vce_sat"]
    assert ratings["vbe_sat"][0] <= 5.0 - float(p["b"][0]) <= ratings["vbe_sat"][1]
    # off: 0.1 V under the level the model is taken as off at, 60 V from emitter to collector
    _board, deck = pnp(tmp_path / "off")
    deck.add("Ve e 0 60", f"Vb b 0 {60 - (ratings['vbe_on'] - 0.1)}", "Vc c 0 0")
    assert abs(float(op(deck, "i(vc)")["i(vc)"][0])) < 1e-6


@pytest.mark.parametrize("level,hfe", [("lo", 220), ("nom", 290), ("hi", 475)])
def test_pnp_gain_and_base_emitter_voltage_at_the_data_sheet_point(
    tmp_path, level, hfe
):
    # hFE group B at IC = 2 mA, VCE = 5 V: 220 / 290 / 475; VBE(on) 0.6 to 0.75 V there
    board, deck = pnp(tmp_path, Corner(level, level, level))
    ratings = find(board.parts["Q1"]).ratings
    base = 2e-3 / hfe
    deck.add("Ve e 0 5", "Vc c 0 0", f"Ib b 0 {base}")
    p = op(deck, "i(vc)", "v(b)")
    assert float(p["i(vc)"][0]) / base == pytest.approx(hfe, rel=0.2)
    assert ratings["vbe_on_2ma"][0] <= 5.0 - float(p["b"][0]) <= ratings["vbe_on_2ma"][1]


@pytest.mark.parametrize(
    "v_in,v_across,lo,hi",
    [
        (30.0, 0.03, 0.0, 0.005),  # switch closed, 10 A through 3 mOhm: nothing
        (30.0, 0.30, 0.0, 0.005),  # 100 A through it for a moment: still nothing
        (30.0, 13.5, 2.95, 3.06),  # switch ramping: 0.1013 x the input less the saturation voltage
        (18.0, 2.0, 1.75, 1.83),  # the lowest input
        (58.1, 58.1, 5.7, 5.9),  # switch open at the clamp voltage of a surge
    ],
)
def test_pnp_senses_the_voltage_across_a_switch(tmp_path, v_in, v_across, lo, hi):
    # emitter on the switch's input side, base through 100k to its output side, collector through 887k into
    # 100k to ground: the divider's node follows the input while more than a diode drop stands across the switch
    _board, deck = pnp(tmp_path)
    deck.add(
        f"Vin e 0 {v_in}",
        f"Vout out 0 {v_in - v_across}",
        "Rb b out 100k",
        "Rc c edge 887k",
        "Redge edge 0 100k",
    )
    p = op(deck, "v(edge)", "v(b)")
    assert lo <= float(p["edge"][0]) <= hi
    assert v_in - float(p["b"][0]) < 0.75  # the base never leaves the emitter by more than a diode drop
