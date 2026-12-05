"""The model of the 150 V PNP (MMBT5401), held against onsemi MMBT5401LT1/D Rev. 16.

Same form as the BC856B's tests in ``test_models_80v_fet_pnp.py``: the model
alone on a small netlist, at the data sheet's test conditions.  The table
(page 2) has limits only; the typical values are the curves of Figures 1 to
12, read into ``pindata/mmbt5401.py``.  Each test names the figure it holds
the model against and how close the fit is; the figures the model is not
fitted to are here as well, with how far off it is.

Benches: emitters on ``E`` at a positive supply.  Where a figure fixes the
collector current and the collector voltage, a controlled source moves the
base until the collector, loaded with that current, sits at 0 V.
"""

from __future__ import annotations

import math

import pytest

from circuit_synth.boardsim import Analysis, Board, load_config
from circuit_synth.boardsim.parts import find
from circuit_synth.boardsim.parts.pindata import mmbt5401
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

CURVES, TABLE = mmbt5401.CURVES, mmbt5401.RATINGS
GMIN = 1e-11  # S, the deck's: across a junction it adds 1.2 nA at 120 V


def bank(tmp_path, n=1, corner=None, mpn="MMBT5401LT1G"):
    """``n`` transistors Q1..Qn, emitters on E, bases on B1.., collectors on C1.."""
    parts = [
        h.part(
            f"Q{i}",
            "MMBT5401",
            f"q{i}",
            {"1": ("B", f"B{i}"), "2": ("E", "E"), "3": ("C", f"C{i}")},
            mpn=mpn,
        )
        for i in range(1, n + 1)
    ]
    config = load_config(h.design(tmp_path, parts, TOML))
    board = Board.load(config.netlist)
    Analysis(board, config)
    deck = Deck(board, corner or Corner())
    deck.include("q*")
    return board, deck


def active(tmp_path, points, vce, corner=None):
    """(hFE, VBE) of the model at each collector current of ``points`` with ``vce`` from emitter to collector."""
    _board, deck = bank(tmp_path, len(points), corner)
    deck.add(f"Ve e 0 {vce}")
    save = []
    for i, ic in enumerate(points, start=1):
        deck.add(
            f"Ic{i} c{i} 0 {ic}",
            f"Vm{i} b{i} bx{i} 0",
            f"Vr{i} br{i} 0 {vce - 0.65}",
            f"Eb{i} bx{i} br{i} c{i} 0 1000",
        )
        save += [f"i(vm{i})", f"v(b{i})", f"v(c{i})"]
    p = run(deck.text([".op"], save)).plot("op")
    out = []
    for i, ic in enumerate(points, start=1):
        assert abs(float(p[f"c{i}"][0])) < 1e-3  # the collector is held at 0 V
        out.append((ic / float(p[f"i(vm{i})"][0]), vce - float(p[f"b{i}"][0])))
    return out


def saturated(tmp_path, points, corner=None):
    """(VCE(sat), VBE(sat)) at each (IC, IB) of ``points``."""
    _board, deck = bank(tmp_path, len(points), corner)
    deck.add("Ve e 0 5")
    save = []
    for i, (ic, ib) in enumerate(points, start=1):
        deck.add(f"Ib{i} b{i} 0 {ib}", f"Ic{i} c{i} 0 {ic}")
        save += [f"v(b{i})", f"v(c{i})"]
    p = run(deck.text([".op"], save)).plot("op")
    return [
        (5.0 - float(p[f"c{i}"][0]), 5.0 - float(p[f"b{i}"][0]))
        for i in range(1, len(points) + 1)
    ]


# --- the part and its ratings -----------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "mpn", ["MMBT5401LT1G", "MMBT5401LT3G", "SMMBT5401LT1G", "NSVMMBT5401LT3G", ""]
)
def test_mmbt5401_is_found_by_its_ordering_codes_and_by_its_value(tmp_path, mpn):
    board, _deck = bank(tmp_path, mpn=mpn)
    model = find(board.parts["Q1"])
    assert (
        model.name == "MMBT5401"
        and model.kind == "pnp"
        and "MMBT5401LT1/D" in model.doc
    )
    assert model.pinout == {"B": "1", "E": "2", "C": "3"}  # page 1: SOT-23 style 6


def test_mmbt5401_carries_the_data_sheet_ratings(tmp_path):
    board, _deck = bank(tmp_path)
    r = find(board.parts["Q1"]).ratings
    # Maximum Ratings, page 1
    assert (r["vceo"], r["vcbo"], r["vebo"], r["ic_max"]) == (150, 160, 5.0, 0.5)
    assert (
        TABLE["vceo_max"],
        TABLE["vcbo_max"],
        TABLE["vebo_max"],
        TABLE["ic_max"],
    ) == (150, 160, 5.0, 0.5)
    # Electrical Characteristics, page 2: hFE at VCE = 5 V; the typical value is Figure 1 at 10 mA
    assert (TABLE["hfe_1ma"][0], TABLE["hfe_10ma"], TABLE["hfe_50ma"][0]) == (
        50,
        (60, None, 240),
        50,
    )
    assert r["hfe"] == (60.0, 101.0, 240.0) and dict(CURVES["hfe_5v"])[0.01] == 101.0
    # saturation: 0.2 V at 10 mA / 1 mA, 0.5 V at 50 mA / 5 mA; VBE(sat) 1.0 V at both
    assert (TABLE["vce_sat_10ma"][2], TABLE["vce_sat_50ma"][2]) == (0.2, 0.5)
    assert (TABLE["vbe_sat_10ma"][2], TABLE["vbe_sat_50ma"][2]) == (1.0, 1.0)
    assert (r["vce_sat"], r["vce_sat_ic"], r["vce_sat_gain"], r["vbe_max"]) == (
        0.5,
        0.050,
        10.0,
        1.0,
    )
    # cut-off: 50 nA at VCB = 120 V, 50 uA at 100 degC; Figure 3 for the typical 4.8 nA
    assert (TABLE["icbo"][2], TABLE["icbo_100c"][2]) == (50e-9, 50e-6)
    assert (r["icbo_max"], r["icbo_max_hot"], r["icbo"]) == (
        50e-9,
        (100.0, 50e-6),
        (0.0, 4.8e-9, 50e-9),
    )
    assert CURVES["ices"][0] == (25.0, 4.8e-9)
    assert (TABLE["cobo"][2], TABLE["ft"]) == (6.0e-12, (100e6, None, 300e6))
    assert (r["ptot_max"], r["tj_max"]) == (0.225, 150.0)


# --- gain: the table's points and Figure 1 ------------------------------------------------------------------------------


@pytest.mark.parametrize("level,hfe", [("lo", 60.0), ("nom", 101.0), ("hi", 240.0)])
def test_mmbt5401_gain_at_the_table_points(tmp_path, level, hfe):
    # hFE at VCE = 5 V: 50 min at 1 mA, 60 to 240 at 10 mA, 50 min at 50 mA.  The corner parameter is the gain at
    # 10 mA; the gain at the other two currents follows with the shape of Figure 1.
    (g1, _v1), (g10, vbe), (g50, _v50) = active(
        tmp_path, [1e-3, 10e-3, 50e-3], 5.0, Corner(level, level, level)
    )
    assert g10 == pytest.approx(hfe, rel=0.02)
    assert g1 >= TABLE["hfe_1ma"][0] and g50 >= TABLE["hfe_50ma"][0]
    assert 0.66 < vbe < 0.73  # Figure 6 has 0.695 V at 10 mA (at 10 V)
    if level == "lo":
        # the low corner sits just above the table's two other minima
        assert g1 == pytest.approx(52.0, abs=1.5) and g50 == pytest.approx(
            60.0, abs=1.5
        )


def test_mmbt5401_gain_follows_figure_1(tmp_path):
    # Fitted.  VCE = 5 V from 0.2 mA to 100 mA: within 2 %.
    at_5v = active(tmp_path / "5", [ic for ic, _g in CURVES["hfe_5v"]], 5.0)
    for (ic, want), (got, _vbe) in zip(CURVES["hfe_5v"], at_5v):
        assert got == pytest.approx(want, rel=0.02), ic
    # VCE = 1 V up to 10 mA: within 2.5 %.
    at_1v = dict(
        zip(
            (ic for ic, _g in CURVES["hfe_1v"]),
            active(tmp_path / "1", [ic for ic, _g in CURVES["hfe_1v"]], 1.0),
        )
    )
    for ic, want in CURVES["hfe_1v"]:
        if ic <= 10e-3:
            assert at_1v[ic][0] == pytest.approx(want, rel=0.025), ic
    # Not fitted: above 10 mA at 1 V the figure's gain falls (75 at 50 mA) and the model's does not (96).
    assert at_1v[20e-3][0] / dict(CURVES["hfe_1v"])[20e-3] == pytest.approx(
        1.05, abs=0.02
    )
    assert at_1v[50e-3][0] / dict(CURVES["hfe_1v"])[50e-3] == pytest.approx(
        1.27, abs=0.03
    )


def test_mmbt5401_gain_over_collector_voltage(tmp_path):
    # The data sheet's curves at 1, 5, 10 and 30 V give an Early voltage of 29 V.  Figure 3 (30 V) carries 1.9 x
    # the current of Figure 6 (10 V) at one base-emitter voltage; the model 1.5 x.  Above 30 V there is no figure:
    # at 60 V the model's gain is 2.4 x that at 5 V (244 against 101 at 10 mA).
    gains = {
        v: active(tmp_path / f"{v:g}", [10e-3], v)[0][0]
        for v in (5.0, 10.0, 30.0, 60.0)
    }
    assert gains[5.0] == pytest.approx(101.0, rel=0.02)
    assert gains[30.0] / gains[10.0] == pytest.approx(1.47, abs=0.03)
    assert gains[60.0] / gains[5.0] == pytest.approx(2.42, abs=0.05)


# --- base-emitter voltage and saturation: Figures 6, 4, 5, and the table's limits --------------------------------------


def test_mmbt5401_base_emitter_voltage_follows_figure_6(tmp_path):
    # Fitted.  VBE(on) at VCE = 10 V, 0.1 mA to 100 mA: within 7 mV, within 4.5 mV from 0.2 mA up.
    points = CURVES["vbe_on"]
    for (ic, want), (_gain, got) in zip(
        points, active(tmp_path, [ic for ic, _v in points], 10.0)
    ):
        assert got == pytest.approx(want, abs=0.007 if ic < 0.2e-3 else 0.0045), ic


def test_mmbt5401_saturation_follows_figures_4_and_5(tmp_path):
    # Fitted.  IC/IB = 10 from 0.1 mA to 100 mA: VCE(sat) within 5 mV, VBE(sat) within 9 mV.
    got = saturated(tmp_path, [(ic, ic / 10) for ic, _v in CURVES["vce_sat"]])
    for (ic, vce), (_ic, vbe), (got_vce, got_vbe) in zip(
        CURVES["vce_sat"], CURVES["vbe_sat"], got
    ):
        assert got_vce == pytest.approx(vce, abs=0.005), ic
        assert got_vbe == pytest.approx(vbe, abs=0.009), ic


@pytest.mark.parametrize("level", ["lo", "nom", "hi"])
def test_mmbt5401_saturation_is_inside_the_table_limits(tmp_path, level):
    # VCE(sat) 0.2 V max at 10 mA / 1 mA, 0.5 V max at 50 mA / 5 mA; VBE(sat) 1.0 V max at both.
    (vce10, vbe10), (vce50, vbe50) = saturated(
        tmp_path, [(10e-3, 1e-3), (50e-3, 5e-3)], Corner(level, level, level)
    )
    assert (
        0.04 < vce10 < TABLE["vce_sat_10ma"][2]
        and 0.06 < vce50 < TABLE["vce_sat_50ma"][2]
    )
    assert (
        0.6 < vbe10 < TABLE["vbe_sat_10ma"][2]
        and 0.7 < vbe50 < TABLE["vbe_sat_50ma"][2]
    )
    # typical: Figure 4 has 0.057 V and 0.087 V; the gain spread moves them by 3 mV
    assert vce10 == pytest.approx(0.058, abs=0.004) and vce50 == pytest.approx(
        0.088, abs=0.004
    )


def test_mmbt5401_against_figure_2_which_it_is_not_fitted_to(tmp_path):
    # Figure 2 (VCE over IB) is an older drawing than Figure 4 and reads about twice its voltage at IC/IB = 10:
    # 0.13 V where Figure 4 has 0.057 V.  The model follows Figure 4: 0.45 to 0.66 x Figure 2.
    points = CURVES["sat_region"]
    for (ic, ib, want), (got, _vbe) in zip(
        points, saturated(tmp_path, [(ic, ib) for ic, ib, _v in points])
    ):
        assert 0.45 < got / want < 0.66, (ic, ib)


# --- cut-off -----------------------------------------------------------------------------------------------------------


def test_mmbt5401_is_off_below_its_base_emitter_threshold(tmp_path):
    # Figure 3 at 25 degC: 45 nA at 0.35 V of forward base-emitter voltage, 1 uA at 0.43 V.
    ratings = find(bank(tmp_path)[0].parts["Q1"]).ratings
    assert ratings["vbe_on"] == 0.35
    _board, deck = bank(tmp_path / "off")
    deck.add("Ve e 0 120", f"Vb b1 0 {120 - ratings['vbe_on']}", "Vc c1 0 0")
    assert float(run(deck.text([".op"], ["i(vc)"])).plot("op")["i(vc)"][0]) < 0.2e-6


def test_mmbt5401_against_figure_3_which_it_is_not_fitted_to(tmp_path):
    # IC over VBE at VCE = 30 V.  The model, fitted to Figure 6 at 10 V, carries 0.85 to 0.91 x Figure 3's current
    # from 0.4 V to 0.6 V (4 mV of base-emitter voltage).
    points = [(v, i) for v, i in CURVES["cutoff"] if v >= 0.4]
    _board, deck = bank(tmp_path, len(points), Corner(overrides={"*:icbo": 0.0}))
    deck.add("Ve e 0 30")
    for i, (vbe, _ic) in enumerate(points, start=1):
        deck.add(f"Vb{i} b{i} 0 {30 - vbe}", f"Vc{i} c{i} 0 0")
    p = run(deck.text([".op"], [f"i(vc{i})" for i in range(1, len(points) + 1)])).plot(
        "op"
    )
    for i, (vbe, want) in enumerate(points, start=1):
        assert 0.8 < float(p[f"i(vc{i})"][0]) / want < 0.95, vbe


@pytest.mark.parametrize(
    "corner,amps",
    [
        (
            Corner(),
            4.8e-9,
        ),  # typical: Figure 3, the level with the base on the emitter (30 V)
        (Corner("hi", "hi", "hi"), 50e-9),  # table: ICBO at VCB = 120 V
        (Corner("lo", "lo", "lo"), 0.0),
        (
            Corner(overrides={"q1:icbo": 50e-6}),
            50e-6,
        ),  # table: at TA = 100 degC, set as a number
    ],
)
def test_mmbt5401_cut_off_current(tmp_path, corner, amps):
    # VCB = 120 V, emitter open: the cut-off current is the corner parameter icbo (plus the deck's gmin).
    _board, deck = bank(tmp_path, corner=corner)
    deck.add("Vb b1 0 120", "Vc c1 0 0")
    got = float(run(deck.text([".op"], ["i(vc)"])).plot("op")["i(vc)"][0])
    assert got == pytest.approx(amps + 120 * GMIN, rel=0.03, abs=0.1e-9)
    # with the base on the emitter (ICES) it is the same current, and it does not depend on the voltage
    _board, deck = bank(tmp_path / "ces", corner=corner)
    deck.add("Ve e 0 30", "Vb b1 0 30", "Vc c1 0 0")
    got = float(run(deck.text([".op"], ["i(vc)"])).plot("op")["i(vc)"][0])
    assert got == pytest.approx(amps + 30 * GMIN, rel=0.03, abs=0.1e-9)


def test_mmbt5401_cut_off_current_is_amplified_with_the_base_open(tmp_path):
    # Base open: the cut-off current is base current.  50 nA at the high corner: 2 to 3 uA from emitter to collector
    # at 60 V (the gain at 2 uA is under the 64 of Figure 1's lowest point; times the collector voltage's effect).
    _board, deck = bank(tmp_path, corner=Corner("hi", "nom", "nom", {"*:icbo": "hi"}))
    deck.add("Ve e 0 60", "Vc c1 0 0")
    amps = float(run(deck.text([".op"], ["i(vc)"])).plot("op")["i(vc)"][0])
    assert 20 * 50e-9 < amps < 80 * 50e-9
    # and nothing flows with no voltage across the transistor
    _board, deck = bank(tmp_path / "zero", corner=Corner("hi", "hi", "hi"))
    deck.add("Ve e 0 0", "Rb b1 0 1Meg", "Rc c1 0 1Meg")
    p = run(deck.text([".op"], ["v(b1)", "v(c1)"])).plot("op")
    assert abs(float(p["b1"][0])) < 1e-6 and abs(float(p["c1"][0])) < 1e-6


# --- capacitances and speed: Figure 9, Figure 12, Figure 11 ---------------------------------------------------------------


def capacitance(tmp_path, volts, between):
    """Junction capacitance at 1 MHz with ``volts`` of reverse bias: "cb" with the emitter open, "eb" with the collector open."""
    _board, deck = bank(tmp_path)
    if between == "cb":
        deck.add(f"Vb b1 0 dc {volts} ac 1", "Vm c1 0 0")
    else:
        deck.add(f"Vb b1 0 dc {volts} ac 1", "Vm e 0 0")
    p = run(deck.text([".ac lin 1 1e6 1e6"], ["i(vm)"])).plot("ac")
    return abs(complex(p["i(vm)"][0]).imag) / (2 * math.pi * 1e6)


def test_mmbt5401_output_capacitance_follows_figure_9_under_the_table_limit(tmp_path):
    # Fitted.  Figure 9 reads 7.07 pF at 10 V where the table's maximum is 6.0 pF: the curve is taken times
    # 6.0 / 7.07 = 0.85, so that it ends on the table's limit.  Within 7 % of that from 0.2 V to 20 V.
    scale = 6.0e-12 / dict(CURVES["cobo"])[10.0]
    assert scale == pytest.approx(0.85, abs=0.005)
    for i, (volts, farads) in enumerate(CURVES["cobo"]):
        assert capacitance(tmp_path / f"{i}", volts, "cb") == pytest.approx(
            scale * farads, rel=0.07
        ), volts
    at_10v = capacitance(tmp_path / "t", 10.0, "cb")
    assert 5.5e-12 < at_10v <= TABLE["cobo"][2]


def test_mmbt5401_input_capacitance_follows_figure_9(tmp_path):
    # Fitted.  Cibo from 0.2 V to 5 V: within 2 %.
    for i, (volts, farads) in enumerate(CURVES["cibo"]):
        assert capacitance(tmp_path / f"{i}", volts, "eb") == pytest.approx(
            farads, rel=0.02
        ), volts


def transition_frequency(tmp_path, ic, vce):
    """fT: the short-circuit current gain at 20 MHz times 20 MHz, at the base current that gives ``ic``."""
    ((gain, _vbe),) = active(tmp_path / "dc", [ic], vce)
    _board, deck = bank(tmp_path / "ac")
    deck.add(f"Ve e 0 {vce}", "Vc c1 0 0", f"Ib b1 0 dc {ic / gain} ac 1")
    p = run(deck.text([".ac lin 1 20e6 20e6"], ["i(vc)"])).plot("ac")
    return abs(complex(p["i(vc)"][0])) * 20e6


def test_mmbt5401_transition_frequency(tmp_path):
    # Table: 100 to 300 MHz at 10 mA, 10 V.
    lo, _typ, hi = TABLE["ft"]
    assert lo < transition_frequency(tmp_path / "t", 10e-3, 10.0) < hi
    # Figure 12 (VCE = 1 V), fitted from 1 mA to 9 mA: within 16 %.
    for ic, want in CURVES["ft"]:
        if ic <= 9e-3:
            assert transition_frequency(tmp_path / f"{ic}", ic, 1.0) == pytest.approx(
                want, rel=0.16
            ), ic
    # Not fitted: above 10 mA at 1 V the figure falls to 42 MHz at 20 mA; the model's keeps rising (130 MHz).
    assert transition_frequency(tmp_path / "20", 20e-3, 1.0) / dict(CURVES["ft"])[
        0.02
    ] == pytest.approx(3.1, abs=0.2)


def test_mmbt5401_storage_time(tmp_path):
    # Figure 11: ts = 210 ns at IC/IB = 10, VCC = 120 V.  10 mA through 12 kOhm, 1 mA out of the base and then
    # 1 mA into it (held at 3 V of reverse base-emitter voltage): the time until the collector current has fallen 10 %.
    _board, deck = bank(tmp_path)
    deck.add(
        "Ve e 0 120",
        "Rc c1 0 12k",
        "Ib b1 0 PWL(0 1m 1u 1m 1.001u -1m)",
        "Dcl b1 cl dcl",
        "Vcl cl 0 123",
        ".model dcl d(is=1e-15)",
    )
    p = run(deck.text([".tran 1n 3u 0 2n"], ["v(c1)"])).plot()
    t, amps = p.x, p["c1"] / 12e3
    on = float(amps[t < 1e-6][-1])
    assert on == pytest.approx(10e-3, rel=0.01)
    t_off = float(t[(t > 1.001e-6) & (amps < 0.9 * on)][0]) - 1.001e-6
    assert t_off == pytest.approx(CURVES["ts"], rel=0.1)


# --- the way the surge stopper's gate network uses it ---------------------------------------------------------------------


@pytest.mark.parametrize(
    "level,v_cap,v_gate,ib_max",
    [
        (
            "nom",
            60.0,
            40.0,
            14e-6,
        ),  # 1.93 mA through 10 kOhm; gain 162 at 2 mA and 40 V: 12 uA
        (
            "lo",
            60.0,
            40.0,
            24e-6,
        ),  # gain 106 (55 at 5 V, times the collector voltage's effect): 18 uA
        (
            "lo",
            72.0,
            1.0,
            0.14e-3,
        ),  # the gate pulled to 1 V from 72 V: 7 mA at 1.7 V, gain 54: 0.13 mA
    ],
)
def test_mmbt5401_as_the_emitter_follower_that_empties_a_gate_capacitor(
    tmp_path, level, v_cap, v_gate, ib_max
):
    # Emitter through 10 kOhm on a capacitor at v_cap, base through 1 kOhm on a gate node at v_gate, collector on
    # ground.  The emitter sits one base-emitter voltage above the base; the base current into the gate node is
    # the emitter current over the gain + 1.  No data sheet figure for the gain above 30 V (see the model's notes).
    _board, deck = bank(tmp_path, corner=Corner(level, level, level))
    deck.add(
        f"Vcap cap 0 {v_cap}",
        "Re cap e 10k",
        f"Vg g 0 {v_gate}",
        "Rb b1 g 1k",
        "Vc c1 0 0",
    )
    p = run(deck.text([".op"], ["v(e)", "v(b1)", "i(vg)", "i(vc)"])).plot("op")
    e, b = float(p["e"][0]), float(p["b1"][0])
    i_e = (v_cap - e) / 10e3
    assert 0.6 < e - b < 0.72
    assert i_e == pytest.approx((v_cap - v_gate - 0.66) / 10e3, rel=0.02)
    i_b = float(p["i(vg)"][0])  # into the gate node's source
    assert 0.3 * ib_max < i_b < ib_max
    # off while the gate node is a diode drop above the capacitor (it charges it through a diode): only the cut-off current flows
    _board, deck = bank(tmp_path / "off", corner=Corner(level, level, level))
    deck.add("Vcap cap 0 60", "Re cap e 10k", "Vg g 0 60.6", "Rb b1 g 1k", "Vc c1 0 0")
    p = run(deck.text([".op"], ["i(vg)"])).plot("op")
    assert abs(float(p["i(vg)"][0])) < 60e-9
