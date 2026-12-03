"""The discrete parts of an 18-60 V input stage, held against their data sheets.

ISC044N15NM6 (150 V transistor), SMDJ64CA (64 V TVS), MMSZ5266B (68 V zener) and
BAV21W (250 V switching diode).  Same form as ``test_models.py``: each model is run
alone on a one-part netlist at the data sheet's test conditions.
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
max = 60.0
source = "test"
"""

FET_PINS = {"4": ("G", "G"), "5": ("D", "D"), "1": ("S", "GND")}
FET = "ISC044N15NM6ATMA1"
K_UP = {"1": ("K", "K"), "2": ("A", "GND")}  # cathode on the node, anode on ground
A_UP = {"1": ("K", "GND"), "2": ("A", "K")}  # anode on the node: forward


def one_part(tmp_path, part, corner=None, temp=27.0):
    config = load_config(h.design(tmp_path, [part], TOML))
    board = Board.load(config.netlist)
    Analysis(board, config)
    deck = Deck(board, corner or Corner(), temp=temp)
    deck.include(part["address"])
    return board, deck


def fet(tmp_path, pins=FET_PINS):
    return one_part(tmp_path, h.part("Q1", FET[:12], "q", pins, mpn=FET))


def op(deck, *save):
    return run(deck.text([".op"], list(save))).plot("op")


def model(name):
    return next(mod for mod in all_models() if mod.name == name)


# --- ISC044N15NM6 -------------------------------------------------------------------------------------------------------


def test_150v_fet_is_found_by_its_ordering_code_and_carries_the_data_sheet_ratings(
    tmp_path,
):
    board, _deck = fet(tmp_path)
    found = find(board.parts["Q1"])
    assert found.name == "ISC044N15NM6"
    r = found.ratings
    assert (r["vds_max"], r["vgs_max"], r["tj_max"]) == (150, 20, 175.0)
    assert r["vgs_th"] == (3.0, 3.5, 4.0) and r["vgs_th_id"] == 140e-6
    assert (r["rds_on"], r["rds_on_max"], r["vgs_drive"]) == (3.8e-3, 4.4e-3, 8.0)
    assert (r["ciss"], r["ciss_max"], r["qg"]) == (3900e-12, 5100e-12, 55e-9)
    assert (r["id_pulse_max"], r["eas_max"], r["rth_jc"]) == (624.0, 1050e-3, 0.59)
    # found by the value alone too (a netlist without a manufacturer part number)
    board, _deck = one_part(
        tmp_path / "value", h.part("Q1", "ISC044N15NM6", "q", FET_PINS)
    )
    assert find(board.parts["Q1"]).name == "ISC044N15NM6"


def test_150v_fet_on_resistance_at_the_data_sheet_point(tmp_path):
    # Table 4: 3.8 mOhm typ, 4.4 mOhm max at VGS = 10 V, ID = 50 A
    board, deck = fet(tmp_path)
    ratings = find(board.parts["Q1"]).ratings
    deck.add("Vg g 0 10", "Id 0 d 50")
    rds = float(op(deck, "v(d)")["d"][0]) / 50
    assert rds == pytest.approx(ratings["rds_on"], rel=0.15)
    assert rds < ratings["rds_on_max"]


def test_150v_fet_threshold_at_the_data_sheet_current(tmp_path):
    # Table 4: 3.0 / 3.5 / 4.0 V at 140 uA with the gate tied to the drain
    pins = {"4": ("G", "D"), "5": ("D", "D"), "1": ("S", "GND")}
    board, deck = fet(tmp_path, pins)
    lo, typ, hi = find(board.parts["Q1"]).ratings["vgs_th"]
    deck.add("Id 0 d 140u")
    v = float(op(deck, "v(d)")["d"][0])
    assert v == pytest.approx(typ, abs=0.1)
    assert lo < v < hi


@pytest.mark.parametrize("level,volts", [("lo", 3.0), ("hi", 4.0)])
def test_150v_fet_threshold_follows_the_corner(tmp_path, level, volts):
    pins = {"4": ("G", "D"), "5": ("D", "D"), "1": ("S", "GND")}
    part = h.part("Q1", FET[:12], "q", pins, mpn=FET)
    _board, deck = one_part(tmp_path, part, Corner(level, params=level))
    deck.add("Id 0 d 140u")
    assert float(op(deck, "v(d)")["d"][0]) == pytest.approx(volts, abs=0.1)


@pytest.mark.parametrize(
    "vgs,amps", [(5.3, 19.9), (5.5, 33.8), (6.0, 85.0), (6.5, 157.0), (7.0, 249.0)]
)
def test_150v_fet_follows_the_typical_transfer_curve(tmp_path, vgs, amps):
    # Diagram 7 at 25 degC, in saturation (|VDS| > 2 |ID| RDS(on)max): where a surge stopper's pass
    # transistor works while it limits a current or clamps a voltage
    _board, deck = fet(tmp_path)
    deck.add(f"Vg g 0 {vgs}", "Vd d 0 5")
    assert -float(op(deck, "i(vd)")["i(vd)"][0]) == pytest.approx(amps, rel=0.15)


@pytest.mark.parametrize("vgs,amps", [(4.5, 0.212), (4.8, 1.66), (5.0, 6.10)])
def test_150v_fet_reads_high_between_its_threshold_and_five_volts(tmp_path, vgs, amps):
    # The same curve below 5 V, where the square law with one sub-threshold slope does not follow it: the
    # model carries more current than the typical part (the class says so), by no more than a factor of 2.5,
    # which is 0.15 V of gate voltage.
    _board, deck = fet(tmp_path)
    deck.add(f"Vg g 0 {vgs}", "Vd d 0 5")
    got = -float(op(deck, "i(vd)")["i(vd)"][0])
    assert amps < got < 2.5 * amps
    _board, deck = fet(tmp_path / "shifted")
    deck.add(f"Vg g 0 {vgs - 0.15}", "Vd d 0 5")
    assert -float(op(deck, "i(vd)")["i(vd)"][0]) < 1.1 * amps


def test_150v_fet_is_off_below_its_threshold_and_has_a_body_diode(tmp_path):
    _board, deck = fet(tmp_path)
    deck.add("Vg g 0 0", "Vd d 0 120")
    assert abs(float(op(deck, "i(vd)")["i(vd)"][0])) < 1e-4
    _board, deck = fet(tmp_path / "rev")
    deck.add("Vg g 0 0", "Id d 0 50")  # 50 A from source to drain
    assert -1.0 < float(op(deck, "v(d)")["d"][0]) < -0.7  # 0.83 V typ, 1.0 V max


def test_150v_fet_gate_charge_to_the_plateau(tmp_path):
    # 1 mA into the gate with 75 V on the drain through 3 Ohm (25 A when on): Table 6's conditions.  The
    # gate reaches the plateau after Qgs (21 nC typ) at 5.3 V typ.  As with the 80 V part, the plateau
    # itself is shorter than the part's (Qgs + Qgd = 33.5 nC): the model's gate-drain capacitance is
    # 160 pF at the most.
    _board, deck = fet(tmp_path)
    deck.add(
        "Ig 0 g PWL(0 0 1u 0 1.01u 1m)",
        "Rgs g 0 100Meg",
        "Vdd vdd 0 75",
        "Rl vdd d 3",
    )
    p = run(deck.text([".tran 0.1u 80u"], ["v(g)", "v(d)"])).plot()
    t, g, d = p.x, p["g"], p["d"]
    q_plateau = (float(t[(d < 74.0).argmax()]) - 1e-6) * 1e-3  # charge = 1 mA x time
    q_on = (float(t[(d < 2.0).argmax()]) - 1e-6) * 1e-3
    assert 14e-9 < q_plateau < 27e-9
    assert q_plateau < q_on < 33.5e-9
    assert 4.9 < float(g[(d < 37.0).argmax()]) < 5.7  # 5.3 V typ at 25 A


def test_150v_fet_soa_points_and_derating():
    r = model("ISC044N15NM6").ratings
    # Diagram 3 at TC = 25 degC: (VDS, pulse) -> A, read from the PDF's vector paths
    table = {
        (20.0, None): 1.96,
        (20.0, 1e-2): 3.14,
        (20.0, 1e-3): 23.2,
        (20.0, 1e-4): 145.0,
        (20.0, 1e-5): 515.0,
        (40.0, None): 0.49,
        (40.0, 1e-2): 0.784,
        (40.0, 1e-3): 5.8,
        (40.0, 1e-4): 62.2,
        (40.0, 1e-5): 258.0,
        (60.0, None): 0.218,
        (60.0, 1e-2): 0.348,
        (60.0, 1e-3): 2.58,
        (60.0, 1e-4): 27.6,
        (60.0, 1e-5): 172.0,
        (100.0, None): 0.0784,
        (100.0, 1e-2): 0.125,
        (100.0, 1e-3): 0.928,
        (100.0, 1e-4): 9.95,
        (100.0, 1e-5): 103.0,
    }
    for (volts, tp), amps in table.items():
        assert soa.limit(r, volts, tp) == pytest.approx(amps, rel=0.02), (volts, tp)
    assert soa.limit(r, 50.0, 1e-6) == pytest.approx(624.0, rel=0.01)  # ID,pulse
    assert soa.limit(r, 150.0, None) == pytest.approx(0.0348, rel=0.02)
    # 175 degC junction limit: at a 60 degC case 0.767 of the diagram, half of it at 100 degC
    assert soa.derating(r, 60.0) == pytest.approx(0.767, abs=0.001)
    assert soa.derating(r, 100.0) == pytest.approx(0.5)
    # the thermal impedance is at its final value from 48 ms on: the DC line applies from there
    assert soa.dc_time(r) == pytest.approx(0.0479)
    assert r["zth_jc"][-1][1] == pytest.approx(r["rth_jc"], abs=0.011)


# --- SMDJ64CA -----------------------------------------------------------------------------------------------------------


def tvs(tmp_path, corner="typ", temp=27.0):
    part = h.part("D1", "SMDJ64CA", "d", K_UP, mpn="SMDJ64CA")
    return one_part(tmp_path, part, Corner(corner, params=corner), temp)


def tvs_volts(tmp_path, amps, corner="typ", temp=27.0):
    _board, deck = tvs(tmp_path / f"{corner}_{amps:g}_{temp:g}", corner, temp)
    deck.add(f"Id 0 k {amps}")
    return float(op(deck, "v(k)")["k"][0])


def test_smdj64ca_carries_its_row_of_the_data_sheet(tmp_path):
    board, _deck = tvs(tmp_path)
    found = find(board.parts["D1"])
    assert found.name == "SMDJ64CA" and found.bidirectional
    r = found.ratings
    assert (r["vrwm"], r["vz"][0], r["vz"][2]) == (64.0, 71.1, 78.6)
    assert (r["vclamp"], r["ipp"], r["ppp"]) == (103.0, 29.1, 3000.0)
    assert (r["vclamp_8_20"], r["ipp_8_20"]) == (133.07, 145.5)
    assert (r["ir_max"], r["vbr_tempco_max"]) == (2e-6, 1.04e-3)
    # the 10/1000 us pair is the 3 kW rating, and the series' rule for the 8/20 us column holds
    assert abs(r["vclamp"] * r["ipp"] - r["ppp"]) < 0.01 * r["ppp"]
    assert r["ipp_8_20"] == pytest.approx(5 * r["ipp"])
    assert r["vclamp_8_20"] == pytest.approx(1.292 * r["vclamp"], rel=0.001)


@pytest.mark.parametrize(
    "corner,lo,hi", [("lo", 71.0, 71.5), ("typ", 74.7, 75.2), ("hi", 78.5, 79.0)]
)
def test_smdj64ca_breakdown_follows_the_corner(tmp_path, corner, lo, hi):
    # VBR 71.1 V min / 78.6 V max at 1 mA; the model's typical part is the middle
    assert lo <= tvs_volts(tmp_path, 1e-3, corner) <= hi


def test_smdj64ca_clamps_both_ways_and_leaks_little_at_its_stand_off_voltage(
    tmp_path,
):
    _board, deck = tvs(tmp_path)
    deck.add("Id k 0 1m")  # pulled below ground
    assert -78.6 <= float(op(deck, "v(k)")["k"][0]) <= -71.1
    # at 64 V even the part with the lowest breakdown passes less than the 2 uA maximum, either way round
    for name, volts in (("pos", 64.0), ("neg", -64.0)):
        _board, deck = tvs(tmp_path / name, "lo")
        deck.add(f"Vk k 0 {volts}")
        assert abs(float(op(deck, "i(vk)")["i(vk)"][0])) < 2e-6


def test_smdj64ca_against_both_pulse_columns_of_its_data_sheet(tmp_path):
    """103.0 V max at 29.1 A (10/1000 us), 133.07 V max at 145.5 A (8/20 us).

    The model's slope is the 10/1000 us one.  With every figure at its high limit it stands at that
    column's maximum, and above the 8/20 us column's: for a short pulse it reads high, never low.
    """
    r = model("SMDJ64CA").ratings
    hi = tvs_volts(tmp_path, r["ipp"], "hi")
    assert r["vclamp"] <= hi <= r["vclamp"] + 1.0
    typ = tvs_volts(tmp_path, r["ipp"])
    assert typ == pytest.approx(r["vz"][1] + 0.838 * r["ipp"], abs=1.0)
    for corner in ("lo", "typ", "hi"):
        assert tvs_volts(tmp_path, r["ipp_8_20"], corner) > r["vclamp_8_20"]


def test_smdj64ca_breakdown_moves_with_the_temperature_by_the_data_sheet_maximum(
    tmp_path,
):
    # 0.104 %/degC from the simulator's 27 degC: the lowest part breaks down at 66.1 V at -40 degC, the
    # highest at 86.6 V at 125 degC
    cold = tvs_volts(tmp_path, 1e-3, "lo", temp=-40.0)
    assert cold == pytest.approx(71.1 * (1 - 1.04e-3 * 67.0), abs=0.4)
    hot = tvs_volts(tmp_path, 1e-3, "hi", temp=125.0)
    assert hot == pytest.approx(78.6 * (1 + 1.04e-3 * 98.0), abs=0.4)
    assert cold > 64.0  # still above the stand-off voltage


# --- MMSZ5266B ----------------------------------------------------------------------------------------------------------


def zener(tmp_path, pins=K_UP, corner="typ", mpn="SZMMSZ5266BT1G"):
    part = h.part("D1", "MMSZ5266B 68V", "d", pins, mpn=mpn)
    return one_part(tmp_path, part, Corner(corner, params=corner))


def zener_volts(tmp_path, amps, corner="typ"):
    _board, deck = zener(tmp_path / f"{corner}_{amps:g}", corner=corner)
    deck.add(f"Id 0 k {amps}")
    return float(op(deck, "v(k)")["k"][0])


def test_68v_zener_is_found_by_ordering_code_and_by_value(tmp_path):
    for name, mpn in (
        ("sz", "SZMMSZ5266BT1G"),
        ("plain", "MMSZ5266BT1G"),
        ("value", ""),
    ):
        board, _deck = zener(tmp_path / name, mpn=mpn)
        found = find(board.parts["D1"])
        assert found.name == "MMSZ5266B"
        assert found.ratings["vz"] == (64.6, 68.0, 71.4)
        assert (found.ratings["izt"], found.ratings["zzt_max"]) == (1.8e-3, 230.0)


@pytest.mark.parametrize("corner,volts", [("lo", 64.6), ("typ", 68.0), ("hi", 71.4)])
def test_68v_zener_voltage_at_the_test_current(tmp_path, corner, volts):
    assert zener_volts(tmp_path, 1.8e-3, corner) == pytest.approx(volts, abs=0.05)


@pytest.mark.parametrize(
    "amps,ohms", [(1e-3, 190.0), (1.8e-3, 132.0), (5e-3, 90.0), (20e-3, 62.0)]
)
def test_68v_zener_impedance_follows_the_typical_curve(tmp_path, amps, ohms):
    # Fig. 5 (typical, read by eye at 68 V): 190 Ohm at 1 mA, 90 Ohm at 5 mA, 60 to 65 Ohm at 20 mA;
    # the table's maximum at the 1.8 mA test current is 230 Ohm
    lo, hi = (zener_volts(tmp_path, amps * k) for k in (0.95, 1.05))
    z = (hi - lo) / (0.1 * amps)
    assert z == pytest.approx(ohms, rel=0.12)
    assert z < 230.0 or amps < 1.8e-3


def test_68v_zener_leaks_little_below_its_knee_and_conducts_forward(tmp_path):
    # 0.1 uA maximum at 52 V; even the lowest part
    _board, deck = zener(tmp_path, corner="lo")
    deck.add("Vk k 0 52")
    assert abs(float(op(deck, "i(vk)")["i(vk)"][0])) < 0.1e-6
    # forward: 0.9 V maximum at 10 mA (Fig. 6, typical: 0.77 V), and no 60 Ohm in that direction
    _board, deck = zener(tmp_path / "fwd", A_UP)
    deck.add("Id 0 k 10m")
    assert 0.7 < float(op(deck, "v(k)")["k"][0]) < 0.9
    _board, deck = zener(tmp_path / "fwd100", A_UP)
    deck.add("Id 0 k 100m")
    assert float(op(deck, "v(k)")["k"][0]) == pytest.approx(0.88, abs=0.05)


def test_68v_zener_as_a_supply_clamp_behind_a_series_resistor(tmp_path):
    # the use it is in the netlist for: 2.2 kOhm from a 103 V surge, the pin stays under 100 V with margin
    for corner, lo, hi in (("lo", 65.0, 66.5), ("typ", 68.5, 70.0), ("hi", 72.0, 73.5)):
        _board, deck = zener(tmp_path / corner, corner=corner)
        deck.add("Vs s 0 103", "Rs s k 2.2k")
        assert lo < float(op(deck, "v(k)")["k"][0]) < hi


# --- BAV21W -------------------------------------------------------------------------------------------------------------


def bav(tmp_path, pins=A_UP, corner="typ"):
    part = h.part("D1", "BAV21W", "d", pins, mpn="BAV21W-TP")
    return one_part(tmp_path, part, Corner(corner, params=corner))


@pytest.mark.parametrize(
    "amps,lo,hi",
    [
        (1e-3, 0.59, 0.65),  # Fig. 1 (typical): 0.62 V
        (10e-3, 0.72, 0.78),  # 0.75 V
        (100e-3, 0.90, 1.0),  # 0.95 V typical, 1.0 V maximum
        (200e-3, 1.0, 1.25),  # 1.25 V maximum
    ],
)
def test_bav21w_forward_voltage(tmp_path, amps, lo, hi):
    board, deck = bav(tmp_path)
    assert find(board.parts["D1"]).name == "BAV21W"
    deck.add(f"Id 0 k {amps}")
    assert lo <= float(op(deck, "v(k)")["k"][0]) <= hi


@pytest.mark.parametrize("corner,amps", [("typ", 7e-9), ("hi", 100e-9)])
def test_bav21w_blocks_200_v_with_nanoamps(tmp_path, corner, amps):
    # 100 nA maximum at 200 V; Fig. 2 has 7 nA typical there.  On top of that figure the deck has the
    # simulator's gmin across the junction (1e-11 S: 2 nA at 200 V), and at the high corner, where the
    # leakage is a resistor beside the junction, the junction's own saturation current (17 nA): the
    # model then reads 119 nA, a fifth above the data sheet's maximum.
    board, deck = bav(tmp_path, K_UP, corner)
    found = find(board.parts["D1"])
    r = found.ratings
    assert (r["vr_max"], r["vrrm"], r["if_max"]) == (200, 250, 0.2)
    deck.add("Vk k 0 200")
    extra = 200 * 1e-11 + (found.diode["is"] if corner == "hi" else 0.0)
    got = abs(float(op(deck, "i(vk)")["i(vk)"][0]))
    assert got == pytest.approx(amps + extra, rel=0.02)
    assert got < 1.2 * r["leak"][2]
    # and it does not break down at its repetitive peak voltage
    _board, deck = bav(tmp_path / "peak", K_UP, corner)
    deck.add("Vk k 0 250")
    assert abs(float(op(deck, "i(vk)")["i(vk)"][0])) < 1e-6
