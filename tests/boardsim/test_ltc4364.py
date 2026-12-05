"""The LTC4364-1 / LTC4364-2 model against its data sheet (Analog Devices, Rev. A, 02/22).

Three kinds of test:

* the arithmetic the model does on a netlist (clamp voltage, current limit,
  timer periods) against the data sheet's formulas and worked figures;
* the SPICE model alone on sources, at the test conditions of the
  Electrical Characteristics table, one behaviour per deck;
* the model in the surge stopper block of ``boards.SURGE_STOPPER``.

The whole block run through its four scenarios is in
``test_ltc4364_block.py``.
"""

from __future__ import annotations

import numpy as np
import pytest

from circuit_synth.boardsim import Analysis, Board, load_config
from circuit_synth.boardsim.parts import _util as u
from circuit_synth.boardsim.parts import all_models, find
from circuit_synth.boardsim.spice import Corner, Deck
from circuit_synth.boardsim.spice import measure as m
from circuit_synth.boardsim.spice.runner import run

from . import boards
from . import helpers as h

TOML = """
[inputs.VIN]
min = 18.0
nom = 24.0
max = 60.0
source = "test"
"""
CTRL = "input_protection.ctrl"
C_TMR = 3.3e-9  # on TMR of the bench, as the block had it before stage C14b
C_TMR_BLOCK = 330e-12  # C332 of the block
LO, HI = Corner("lo", params="lo"), Corner("hi", params="hi")


def setup(tmp_path, variant="2", toml=TOML, parts=None):
    config = load_config(
        h.design(tmp_path, parts or boards.surge_stopper(variant), toml)
    )
    board = Board.load(config.netlist)
    return board, Analysis(board, config)


def simulate(deck, *analyses, save=()):
    return run(deck.text(analyses, save)).plot()


def model(variant="2"):
    return next(mod for mod in all_models() if mod.name == f"LTC4364-{variant}")


# --- which model, and its pin data --------------------------------------------------------------------------------------


def test_both_variants_are_found_by_ordering_code_and_by_value(tmp_path):
    board, _an = setup(tmp_path, "2")
    assert find(board.parts["U1"]).name == "LTC4364-2"
    board, _an = setup(tmp_path / "one", "1")
    assert find(board.parts["U1"]).name == "LTC4364-1"
    # every ordering code of the data sheet's Order Information: grade, package, variant, tape and reel
    for code, name in (
        ("LTC4364CDE-1#PBF", "LTC4364-1"),
        ("LTC4364IDE-2#TRPBF", "LTC4364-2"),
        ("LTC4364HMS-1#PBF", "LTC4364-1"),
        ("LTC4364IMS-2#TRPBF", "LTC4364-2"),
        ("LTC4364CS-2#PBF", "LTC4364-2"),
        ("LTC4364HS-1#TRPBF", "LTC4364-1"),
    ):
        part = type("P", (), {"mpn": code, "value": "surge stopper"})()
        assert find(part).name == name, code
    assert model("1").retries is False and model("2").retries is True


def test_pin_data_is_the_absolute_maximum_ratings_table(tmp_path):
    board, _an = setup(tmp_path)
    part = board.parts["U1"]
    mod = find(part)
    spec = {pin.clean_name: mod.pin_spec(pin) for pin in part.pins.values()}
    assert all(spec.values()), "every pin of the MSOP-16 has pin data"
    # VCC, SOURCE, OV, UV, SHDN: -40 V to 100 V
    for name in ("VCC", "SOURCE", "OV", "UV", "SHDN"):
        assert (spec[name].abs_min, spec[name].abs_max) == (-40.0, 100.0), name
    # OUT, SENSE: -20 V to 100 V; FB, TMR: -0.3 V to 5.5 V; ENOUT, FLT: -0.3 V to 100 V
    for name in ("OUT", "SENSE"):
        assert (spec[name].abs_min, spec[name].abs_max) == (-20.0, 100.0), name
    for name in ("FB", "TMR"):
        assert (spec[name].abs_min, spec[name].abs_max) == (-0.3, 5.5), name
    for name in ("FLT", "ENOUT"):
        assert (spec[name].abs_min, spec[name].abs_max) == (-0.3, 100.0), name
    # operating supply range 4 V to 80 V
    assert (spec["VCC"].op_min, spec["VCC"].op_max) == (4.0, 80.0)
    # SHDN is pulled up inside the part to 4 V (2.3 V to 6.5 V): an open pin is a valid high
    assert mod.internal_rails["SHDN_FLOAT"] == (2.3, 4.0, 6.5)
    assert spec["SHDN"].supply == "SHDN_FLOAT" and spec["SHDN"].pull.startswith("up")


def test_every_parameter_is_a_row_of_the_table_with_its_limits():
    p = model().params
    row = lambda key: (p[key].lo, p[key].typ, p[key].hi)  # noqa: E731
    assert row("v_fb") == (1.22, 1.25, 1.28)
    assert row("dv_sns") == (43e-3, 50e-3, 57e-3)
    assert row("dv_sns_low") == (18e-3, 25e-3, 32e-3)
    assert row("i_hgate_up") == (10e-6, 20e-6, 30e-6)
    assert row("v_hgate") == (10.0, 12.0, 16.0) and row("v_hgate_4v") == (5.0, 7.0, 9.0)
    assert row("v_dgate") == (10.0, 12.0, 16.0) and row("v_dgate_4v") == (
        5.0,
        8.5,
        12.0,
    )
    assert row("i_tmr_ov_lo") == (1.3e-6, 2.2e-6, 3e-6)
    assert row("i_tmr_ov_hi") == (40e-6, 50e-6, 60e-6)
    assert row("i_tmr_oc_lo") == (6e-6, 10e-6, 14e-6)
    assert row("i_tmr_oc_hi") == (210e-6, 260e-6, 310e-6)
    assert row("i_tmr_warn") == (3e-6, 5e-6, 7e-6)
    assert row("i_tmr_retry_up") == (1.3e-6, 2e-6, 3e-6)
    assert row("i_tmr_retry_dn") == (1.1e-6, 2e-6, 2.7e-6)
    assert row("v_tmr_f") == (1.22, 1.25, 1.28) and row("v_tmr_g") == (1.32, 1.35, 1.38)
    assert row("v_tmr_r") == (0.125, 0.15, 0.175)
    assert row("uv_f") == (1.22, 1.25, 1.28) and row("uv_hyst") == (25e-3, 50e-3, 80e-3)
    assert row("ov_r") == (1.22, 1.25, 1.28)
    assert row("dv_sd") == (10e-3, 30e-3, 45e-3) and row("dv_sd_4v") == (
        24e-3,
        48e-3,
        72e-3,
    )
    assert row("i_dgate_up") == (5e-6, 10e-6, 15e-6)
    # rows with a typical value and one limit: the typical value stands in for the missing limit
    assert row("i_hgate_dn") == (60e-3, 130e-3, 130e-3)
    assert row("i_hgate_off") == (0.4e-3, 1e-3, 1e-3)
    assert row("t_dgate_off") == (0.35e-6, 0.35e-6, 1.5e-6)
    assert row("t_hgate_off_oc") == (0.5e-6, 0.5e-6, 2e-6)
    # typical only in the data sheet: no spread to draw from
    assert row("ov_hyst") == (12e-3, 12e-3, 12e-3) and row("v_rev") == (
        30e-3,
        30e-3,
        30e-3,
    )


# --- the data sheet's arithmetic -----------------------------------------------------------------------------------------


def test_timer_currents_are_the_lines_of_the_fault_timer_section():
    mod = model()
    # ITMR(UP)OV = 2 uA + 0.644 uA/V x (VCC - VOUT - 0.5 V); ITMR(UP)OC = 10 uA + 3.36 uA/V x (VCC - VOUT - 0.5 V).
    # The model's lines go through the table's points (2.2 uA and 50 uA, 10 uA and 260 uA).  The text rounds them to
    # 2 uA and to three digits of slope: 0.2 uA apart in over-voltage, 0.2 % in over-current.
    for vds in (0.5, 10.0, 40.0, 75.0):
        assert mod.timer_current("ov", vds) == pytest.approx(
            2e-6 + 0.644e-6 * (vds - 0.5), abs=0.21e-6
        )
        assert mod.timer_current("oc", vds) == pytest.approx(
            10e-6 + 3.36e-6 * (vds - 0.5), rel=0.002
        )
    # figure 3: 8 uA and 42 uA at VCC - VOUT = 10 V
    assert mod.timer_current("ov", 10.0) == pytest.approx(8e-6, rel=0.05)
    assert mod.timer_current("oc", 10.0) == pytest.approx(42e-6, rel=0.01)
    # under 0.5 V the current does not fall further
    assert mod.timer_current("ov", 0.0) == mod.timer_current("ov", 0.5) == 2.2e-6


def test_fault_times_are_the_figures_of_the_data_sheet():
    mod = model()
    per_uf = u.Span(1e-6, 1e-6, 1e-6)
    # figure 3a, over-voltage: tFLT 25 ms/uF at 75 V and 156 ms/uF at 10 V, then tWARNING 20 ms/uF
    assert mod.fault_time("ov", per_uf, 75.0).nom == pytest.approx(
        25e-3 + 20e-3, rel=0.01
    )
    assert mod.fault_time("ov", per_uf, 10.0).nom == pytest.approx(
        156e-3 + 20e-3, rel=0.04
    )  # the figure rounds 8.3 uA to 8 uA
    # figure 3b, over-current: 4.8 ms/uF + 0.38 ms/uF at 75 V, 29.8 ms/uF + 2.38 ms/uF at 10 V
    assert mod.fault_time("oc", per_uf, 75.0).nom == pytest.approx(5.18e-3, rel=0.01)
    assert mod.fault_time("oc", per_uf, 10.0).nom == pytest.approx(32.18e-3, rel=0.01)
    # tCOOL = 63 x CTMR x 1.2 V / 2 uA
    assert mod.cool_down(per_uf).nom == pytest.approx(63 * 1e-6 * 1.2 / 2e-6, rel=1e-9)
    # Electrical Characteristics, retry duty cycle (LTC4364-2): 0.125 % typical in over-voltage with VCC = 80 V and
    # OUT = 16 V, 0.075 % typical into a short with VCC - OUT = 12 V; maxima 0.2 % and 0.12 %
    t_ov, t_oc, t_cool = (
        mod.fault_time("ov", per_uf, 64.0),
        mod.fault_time("oc", per_uf, 12.0),
        mod.cool_down(per_uf),
    )
    assert t_ov.nom / (t_ov.nom + t_cool.nom) == pytest.approx(0.125e-2, rel=0.05)
    assert t_oc.nom / (t_oc.nom + t_cool.nom) == pytest.approx(0.075e-2, rel=0.03)
    # the limits of the model's parameters, all at their worst together, are wider than the table's maxima
    assert t_ov.hi / (t_ov.hi + t_cool.lo) > 0.2e-2
    assert t_oc.hi / (t_oc.hi + t_cool.lo) > 0.12e-2


def test_facts_of_the_block_are_the_formulas_on_its_parts(tmp_path):
    board, an = setup(tmp_path)
    f = an.facts(board.parts["U1"])
    # clamp: VFB x (1 + 137k / 2.8k), 0.1 % resistors, IFB +/-1 uA in 137k
    assert f["v_clamp"].nom == pytest.approx(1.25 * (1 + 137 / 2.8), rel=1e-6)
    assert f["v_clamp"].nom == pytest.approx(62.41, abs=0.005)
    assert f["v_clamp"].lo == pytest.approx(60.65, abs=0.01)
    assert f["v_clamp"].hi == pytest.approx(64.17, abs=0.01)
    # OV: 1.25 V x (1 + 140k / 2.8k) rising; 12 mV less at the pin to release
    assert f["ov_hold"].nom == pytest.approx(63.75, abs=0.005)
    assert (f["ov_hold"].lo, f["ov_hold"].hi) == pytest.approx((62.10, 65.41), abs=0.01)
    assert f["ov_release"].nom == pytest.approx(63.14, abs=0.005)
    # 50 mV and 25 mV across 1 mOhm +/-1 %
    assert f["i_limit"].nom == pytest.approx(50.0) and f[
        "i_limit_low"
    ].nom == pytest.approx(25.0)
    assert (f["i_limit"].lo, f["i_limit"].hi) == pytest.approx((42.57, 57.58), abs=0.01)
    assert (f["i_limit_low"].lo, f["i_limit_low"].hi) == pytest.approx(
        (17.82, 32.32), abs=0.01
    )
    # timer: 330 pF (3.3 nF before stage C14b: 0.125 s and 66 us)
    assert f["c_tmr"].nom == pytest.approx(C_TMR_BLOCK)
    assert f["t_cool"].nom == pytest.approx(
        63 * C_TMR_BLOCK * 1.2 / 2e-6, rel=1e-6
    )  # 12.5 ms
    assert f["t_warning"].nom == pytest.approx(
        C_TMR_BLOCK * 0.1 / 5e-6, rel=1e-6
    )  # 6.6 us
    # UV on the output through 137k / 100k (it was tied to SHDN): off under 1.25 V x 2.37, on above 1.30 V x 2.37
    assert f["uv_divider"].top_net == "VIN_PROT"
    assert f["uv_off"].nom == pytest.approx(1.25 * 2.37, rel=1e-6)  # 2.96 V
    assert f["uv_on"].nom == pytest.approx(1.30 * 2.37, rel=1e-6)  # 3.08 V
    assert (f["uv_off"].lo, f["uv_off"].hi) == pytest.approx((2.87, 3.05), abs=0.01)
    assert (f["uv_on"].lo, f["uv_on"].hi) == pytest.approx((2.93, 3.24), abs=0.01)
    # soft start: 20 uA into the 470 nF behind D33, not into the gate itself (behind R204, 1 kOhm, before C14b)
    assert f["c_gate"].nom == pytest.approx(470e-9) and f["r_gate_c"] == 0.0
    assert f["d_gate_c"].ref == "D33"
    assert f["slew"].nom == pytest.approx(20e-6 / 470e-9, rel=1e-6)  # 42.6 V/s
    assert (f["slew"].lo, f["slew"].hi) == pytest.approx(
        (10e-6 / 517e-9, 30e-6 / 423e-9)
    )
    # the two FETs behind the gate pins, and what feeds VCC
    assert [q.ref for q in f["pass"]] == ["Q35"] and [q.ref for q in f["diode"]] == [
        "Q36"
    ]
    assert (
        f["input"] == "VIN_MID"
        and f["vcc_r"][0].ref == "R203"
        and f["vcc_zener"][0].ref == "D32"
    )
    assert f["retries"] is True


def test_rails_follow_the_input_through_the_block(tmp_path):
    board, an = setup(tmp_path)
    for net in (
        "VIN_MID",
        "/input_protection/SOURCE",
        "/input_protection/SENSE",
        "VIN_PROT",
    ):
        r = an.rails[net]
        assert (
            17.8 < r.vmin < 18.0
            and r.vnom == pytest.approx(24.0, abs=0.05)
            and r.vmax == 60.0
        )
    # VCC: behind D38 and 2.2 kOhm carrying ICC (370 uA typical, 750 uA at most).  The diode's net is a rail of the
    # diode's model, with the BAV21W's drop at 100 mA (0.95 V typical, 1.0 V at the most): it has no figure at 0.4 mA,
    # where the simulation has 0.57 V.  (Before C14b the resistor was on VIN_MID.)
    feed = an.rails["/input_protection/VCC_A"]
    assert feed.vnom == pytest.approx(23.99 - 0.95, abs=0.01)
    assert feed.vmin == pytest.approx(17.95 - 1.0, abs=0.01)
    vcc = an.rails["/input_protection/VCC"]
    assert vcc.vnom == pytest.approx(23.99 - 0.95 - 370e-6 * 2200, abs=0.01)
    assert vcc.vmin == pytest.approx(17.95 - 1.0 - 750e-6 * 2222, abs=0.01)
    assert vcc.vmax == pytest.approx(59.9) and "R203" in vcc.origin
    assert vcc.source_net == "/input_protection/VCC_A"
    # the gates carry the gate drive voltage against SOURCE, limited by the 12 V zeners (12.7 V at their maximum)
    for gate in ("/input_protection/HGATE", "/input_protection/DGATE"):
        volts, why = an.across[frozenset((gate, "/input_protection/SOURCE"))]
        assert volts == pytest.approx(12.7, abs=0.05) and "clamped to SOURCE" in why


def test_rails_above_the_clamp_are_cut_at_the_clamp_and_at_the_supply_zener(tmp_path):
    board, an = setup(tmp_path, toml=TOML.replace("max = 60.0", "max = 90.0"))
    f = an.facts(board.parts["U1"])
    assert an.rails["VIN_MID"].vmax == 90.0
    assert an.rails["VIN_PROT"].vmax == pytest.approx(f["v_clamp"].hi)  # 64.2 V
    assert an.rails["/input_protection/VCC"].vmax == pytest.approx(
        71.4
    )  # MMSZ5266B, 68 V +5 %


def rows(an, part):
    return {r.name.split(": ", 1)[1]: r for r in find(part).checks(part, an)}


def test_checks_hold_the_configuration_against_the_input_range(tmp_path):
    board, an = setup(tmp_path)
    got = rows(an, board.parts["U1"])
    assert got["output clamp above the input range"].status == "PASS"
    assert (
        got["restart after a fault is allowed over the whole input range"].status
        == "PASS"
    )
    assert got["gate rating of Q35 ISC044N15NM6"].status == "PASS"
    assert got["gate rating of Q36 ISC044N15NM6"].status == "PASS"
    assert got["supply pin behind R203"].status == "PASS"
    assert (
        "15.28 V" in got["supply pin behind R203"].value
    )  # 17.95 V less 1.0 V in D38 and 750 uA x 2.2 kOhm (16.28 V before C14b, without the diode)
    # an output short at the highest input: 330 pF x 1.35 V / (10 uA + 250 uA x 59.4 / 74.5); 21.2 us with 3.3 nF
    assert "off after 2.13 µs" in got["fault timer"].value
    assert "cool-down 12.5 ms" in got["fault timer"].value  # 125 ms with 3.3 nF
    # UV is on the output since C14b: a short holds UV low, and the retries' duty cycle is not what the block does
    assert "no retry into a short: UV is on the output" in got["fault timer"].value
    assert (
        "3.08 V" in got["fault timer"].value and "duty" not in got["fault timer"].value
    )
    slew = got["output slew rate during soft start"]
    assert "42.6 V/s" in slew.value and "behind D33" in slew.note
    # the 470 nF are charged through D33: HGATE falls without them
    hold = got["gate capacitor against the fault turn-off"]
    assert hold.status == "PASS" and "D33" in hold.value
    # an input range that reaches the clamp and the OV release voltage
    board, an = setup(tmp_path / "high", toml=TOML.replace("max = 60.0", "max = 62.0"))
    got = rows(an, board.parts["U1"])
    assert (
        got["output clamp above the input range"].status == "WARN"
    )  # 60.65 V at the least
    assert (
        got["restart after a fault is allowed over the whole input range"].status
        == "WARN"
    )


def test_fault_timer_row_has_the_retry_duty_cycle_with_uv_on_the_input(tmp_path):
    # The same divider from VIN_MID: UV does not see the output, and the part retries into a short after every
    # cool-down, 2.13 us in 12.47 ms.  The LTC4364-1 does not retry.
    parts = boards.surge_stopper()
    for p in parts:
        if p["ref"] == "R212":
            p["pins"] = {"1": ("", "VIN_MID"), "2": ("", "/input_protection/UV")}
    board, an = setup(tmp_path, parts=parts)
    assert an.facts(board.parts["U1"])["uv_divider"].top_net == "VIN_MID"
    assert (
        "retry duty cycle into a short 0.017 %"
        in rows(an, board.parts["U1"])["fault timer"].value
    )


def test_fault_timer_row_of_the_variant_that_latches_off(tmp_path):
    board, an = setup(tmp_path, parts=boards.surge_stopper("1"))
    value = rows(an, board.parts["U1"])["fault timer"].value
    assert "latches off" in value and "retry" not in value


def gate_network_before_c14b():
    """The block with the 470 nF behind 1 kOhm on HGATE (R204 across D33) and without the follower."""
    parts = [
        p for p in boards.surge_stopper() if p["ref"] not in ("Q37", "R211", "R216")
    ]
    nets = {"1": "/input_protection/HGATE", "2": "/input_protection/GATE_SLEW"}
    return parts + [h.part("R204", "1kΩ ±1% 100mW", "input_protection.r_slew", nets)]


def test_check_names_the_gate_capacitor_that_outlasts_the_fault_timer(tmp_path):
    # 470 nF behind 1 kOhm at 72 V: the current amplifier has to sink (72 V - 5 V) / 1 kOhm, and the pass FET is
    # released when that is under the 1 mA turn-off current: 0.47 ms x ln(66 mA / 1 mA) = 2 ms after a 2 us timer.
    # This is the gate network the block had before stage C14b (and a 21 us timer, with 3.3 nF).
    board, an = setup(tmp_path, parts=gate_network_before_c14b())
    part = board.parts["U1"]
    f = an.facts(part)
    assert f["r_gate_c"] == pytest.approx(1e3) and "d_gate_c" not in f
    row = rows(an, part)["gate capacitor against the fault turn-off"]
    assert row.status == "WARN" and "1.98 ms" in row.value and "2.13 µs" in row.limit
    assert find(part).gate_release(f, 72.7, 5.3) == pytest.approx(
        1e3 * 470e-9 * np.log((72.7 - 5.3) / 1.0), rel=1e-6
    )
    # the data sheet's own figure 1 on a 12 V supply: 0.1 uF behind 100 Ohm, 24 V on the capacitor.  The amplifier's
    # 130 mA discharge it to 13 V above the gate in 4 us, the resistor does the rest: 10 us x ln(130): 53 us.
    f = dict(f, c_gate=u.Span(90e-9, 100e-9, 110e-9), r_gate_c=100.0)
    assert find(part).gate_release(f, 24.0, 5.0) == pytest.approx(
        100e-9 * (19.0 - 13.0) / 0.13 + 1e-5 * np.log(130.0), rel=1e-6
    )


def test_check_wants_an_electrolytic_on_the_output(tmp_path):
    def with_caps(path, caps):
        parts = boards.surge_stopper() + [
            h.part(f"C{900 + i}", value, f"bulk.c{i}", {"1": "VIN_PROT", "2": "GND"})
            for i, value in enumerate(caps)
        ]
        board, an = setup(path, parts=parts)
        return rows(an, board.parts["U1"])["output bypass capacitors"]

    # "at least 22uF low ESR electrolytic", ceramic "up to one-tenth the total electrolytic capacitance"
    assert (
        with_caps(tmp_path / "a", ["100uF 20% 80V", "4.7uF ±10% 100V X7R"]).status
        == "PASS"
    )
    assert with_caps(tmp_path / "b", ["10uF 20% 80V"]).status == "WARN"
    only_ceramic = with_caps(tmp_path / "c", ["4.7uF ±10% 100V X7R"] * 10)
    assert only_ceramic.status == "WARN" and "47 µF ceramic" in only_ceramic.value
    too_much_ceramic = with_caps(
        tmp_path / "d", ["100uF 20% 80V"] + ["4.7uF ±10% 100V X7R"] * 4
    )
    assert too_much_ceramic.status == "WARN"


# --- the part alone on sources: the test conditions of the Electrical Characteristics ------------------------------------


class Bench:
    """The LTC4364 of the block with a source on every pin.

    ``hg`` and ``dg`` are gate-to-SOURCE voltages held by the sources
    ``vhg`` and ``vdg``, whose currents are what the pins deliver (positive:
    out of the pin); None leaves the gate on 10 nF to SOURCE.  ``en`` drives
    the SHDN pin; None leaves it open, as the block has it.  ``uv`` is the
    source on UV, which the block has on a divider from the output: 1.5 V
    (above the threshold) unless given.  ``tmr`` holds TMR at a voltage;
    None leaves it on 3.3 nF (the block has 330 pF).  Every value may be a
    SPICE source specification, such as ``PWL(...)``.  ``gain`` is the deck
    setting ``<address>.gain``.
    """

    def __init__(
        self,
        tmp_path,
        variant="2",
        corner=None,
        vcc=12.0,
        out=None,
        dvs=0.0,
        src=None,
        fb=1.0,
        ov=0.0,
        en=None,
        uv=None,
        hg=5.0,
        dg=5.0,
        tmr=None,
        pull="100k",
        gain=None,
    ):
        self.board, self.an = setup(tmp_path, variant)
        self.part = self.board.parts["U1"]
        deck = self.deck = Deck(self.board, corner or Corner())
        if gain is not None:
            deck.settings[f"{CTRL}.gain"] = gain
        deck.include(CTRL, passives_on_nets=False)
        n = self.n = lambda pin: deck.n(self.part, pin)  # noqa: E731
        out = vcc if out is None else out
        src = vcc if src is None else src
        sources = {
            "vcc": (n("VCC"), "0", vcc),
            "out": (n("OUT"), "0", out),
            "sns": (n("SENSE"), n("OUT"), dvs),
            "src": (n("SOURCE"), "0", src),
            "fb": (n("FB"), "0", fb),
            "ov": (n("OV"), "0", ov),
            "en": (n("SHDN"), "0", en),
            "uv": (n("UV"), "0", 1.5 if uv is None else uv),
            "hg": (n("HGATE"), n("SOURCE"), hg),
            "dg": (n("DGATE"), n("SOURCE"), dg),
            "tmr": (n("TMR"), "0", tmr),
        }
        self.sources = [
            name for name, (_a, _b, spec) in sources.items() if spec is not None
        ]
        deck.add(
            *(
                f"V{name} {sources[name][0]} {sources[name][1]} {sources[name][2]}"
                for name in self.sources
            )
        )
        deck.add(
            "Vpull tb_pull 0 5",
            f"Rflt {n('FLT')} tb_pull {pull}",
            f"Reno {n('ENOUT')} tb_pull {pull}",
        )
        if tmr is None:
            deck.add(f"Ctmr {n('TMR')} 0 {C_TMR:g}")
        for name, pin in (("hg", "HGATE"), ("dg", "DGATE")):
            if name not in self.sources:
                deck.add(f"C{name} {n(pin)} {n('SOURCE')} 10n")

    def run(self, t_end=2e-3, step=None, save=()):
        names = [
            f"v({self.n(pin)})"
            for pin in ("TMR", "HGATE", "DGATE", "FLT", "ENOUT", "SHDN")
        ]
        names += [f"v(u1_{state})" for state in ("go", "off", "flt")]
        names += [f"i(v{name})" for name in self.sources]
        step = t_end / 100 if step is None else step
        return run(
            self.deck.text([f".tran {step:g} {t_end:g} uic"], [*names, *save])
        ).plot()


def settled(tmp_path, t=1.9e-3, **kw):
    """A bench at rest, ``t`` after power is applied: the bench, its run and a function reading a vector at ``t``."""
    b = Bench(tmp_path, **kw)
    p = b.run()
    return b, p, lambda name: float(m.at(p, name, t))


def pulse(low, t0, width, high=1.5, edge=1e-6):
    return f"PWL(0 {high} {t0:.9g} {high} {t0 + edge:.9g} {low} {t0 + width:.9g} {low} {t0 + width + edge:.9g} {high})"


@h.needs_ngspice
@pytest.mark.parametrize("corner, amps", [(None, 20e-6), (LO, 10e-6), (HI, 30e-6)])
def test_hgate_pull_up_current(tmp_path, corner, amps):
    # IHGATE(UP), VCC = SOURCE = 12 V, HGATE 5 V above SOURCE: -10 / -20 / -30 uA
    _b, _p, at = settled(tmp_path, corner=corner)
    assert at("i(vhg)") == pytest.approx(amps, rel=0.01)


@h.needs_ngspice
def test_gate_pull_up_current_is_lower_at_4v_supply(tmp_path):
    # Typical Performance Characteristics, "GATE Pull-Up Current vs VCC": about 12 uA at 4 V, the full current from 6 V
    for vcc, amps in ((4.0, 12e-6), (6.0, 20e-6), (80.0, 20e-6)):
        _b, _p, at = settled(tmp_path / f"{vcc:g}", vcc=vcc, hg=3.0)
        assert at("i(vhg)") == pytest.approx(amps, rel=0.02), vcc


@h.needs_ngspice
@pytest.mark.parametrize("corner, amps", [(None, 10e-6), (LO, 5e-6), (HI, 15e-6)])
def test_dgate_pull_up_current(tmp_path, corner, amps):
    # IDGATE(UP), SOURCE 0.1 V above SENSE, DGATE 5 V above SOURCE: -5 / -10 / -15 uA
    _b, _p, at = settled(tmp_path, corner=corner, out=11.9)
    assert at("i(vdg)") == pytest.approx(amps, rel=0.01)


@h.needs_ngspice
@pytest.mark.parametrize(
    "vcc, corner, hgate, dgate",
    [
        (
            12.0,
            None,
            12.0,
            12.0,
        ),  # dVHGATE and dVDGATE, VCC = 8 V to 80 V: 10 / 12 / 16 V
        (8.0, None, 12.0, 12.0),
        (80.0, None, 12.0, 12.0),
        (12.0, LO, 10.0, 10.0),
        (12.0, HI, 16.0, 16.0),
        (
            4.0,
            None,
            7.0,
            8.5,
        ),  # VCC = 4 V: 5 / 7 / 9 V on HGATE, 5 / 8.5 / 12 V on DGATE
        (4.0, LO, 5.0, 5.0),
        (4.0, HI, 9.0, 12.0),
    ],
)
def test_gate_drive_voltage(tmp_path, vcc, corner, hgate, dgate):
    b = Bench(tmp_path, corner=corner, vcc=vcc, out=vcc - 0.1, hg=None, dg=None)
    p = b.run(t_end=40e-3)
    assert m.at(p, b.n("HGATE"), 39e-3) - vcc == pytest.approx(hgate, abs=0.05)
    assert m.at(p, b.n("DGATE"), 39e-3) - vcc == pytest.approx(dgate, abs=0.05)


@h.needs_ngspice
@pytest.mark.parametrize(
    "corner, fast, slow", [(None, 130e-3, 1e-3), (LO, 60e-3, 0.4e-3)]
)
def test_hgate_pull_down_currents(tmp_path, corner, fast, slow):
    # IHGATE(DN), HGATE 5 V above SOURCE.  Over-voltage, FB = 1.5 V: 60 mA min, 130 mA typ
    _b, _p, at = settled(tmp_path / "ov", corner=corner, fb=1.5, tmr=0.5)
    assert -at("i(vhg)") == pytest.approx(fast, rel=0.01)
    assert at("i(vdg)") > -20e-6  # the ideal diode is not turned off by the clamp
    # over-current, SENSE - OUT = 100 mV: the same
    _b, _p, at = settled(tmp_path / "oc", corner=corner, dvs=0.1, src=12.3, tmr=0.5)
    assert -at("i(vhg)") == pytest.approx(fast, rel=0.01)
    # shutdown: 0.4 mA min, 1 mA typ; DGATE the same
    _b, _p, at = settled(tmp_path / "shdn", corner=corner, en=0.0)
    assert -at("i(vhg)") == pytest.approx(slow, rel=0.01)
    assert -at("i(vdg)") == pytest.approx(slow, rel=0.01)
    # "When the UV pin falls below its 1.25V threshold, the HGATE pin is pulled down with a 1mA current."
    _b, _p, at = settled(tmp_path / "uv", corner=corner, uv=1.0)
    assert -at("i(vhg)") == pytest.approx(slow, rel=0.01)
    assert -at("i(vdg)") == pytest.approx(slow, rel=0.01)


@h.needs_ngspice
@pytest.mark.parametrize(
    "corner, low, high, i_dn",
    [(None, 25e-3, 50e-3, 0.13), (LO, 18e-3, 43e-3, 0.06), (HI, 32e-3, 57e-3, 0.13)],
)
def test_current_limit_threshold_folds_back_with_out_low(
    tmp_path, corner, low, high, i_dn
):
    # dVSNS: 43 / 50 / 57 mV with OUT from 2.5 V to VCC, 18 / 25 / 32 mV with OUT from 0 V to 1.5 V.  Between them
    # the curve "Overcurrent Threshold vs OUT Voltage" (typical, read by eye) leaves 25 mV at 1.7 V and reaches
    # 50 mV at 2.2 V; the model joins the two with a straight line, which is checked at its middle only.
    points = [(1.5, low), (2.5, high)]
    if corner is None:
        points += [(0.0, low), (1.95, (low + high) / 2), (11.0, high)]
    for i, (out, limit) in enumerate(points):
        pins = dict(corner=corner, out=out, src=out + 0.4, tmr=0.5)
        # 2 mV under the limit the gate is still pulled up (10 / 20 / 30 uA) ...
        _b, _p, at = settled(tmp_path / f"under{i}", dvs=limit - 2e-3, **pins)
        assert 9e-6 < at("i(vhg)") < 31e-6
        # ... and 5 mV over it the amplifier sinks a tenth of what the table has at 50 mV over
        _b, _p, at = settled(tmp_path / f"over{i}", dvs=limit + 5e-3, **pins)
        assert -at("i(vhg)") == pytest.approx(i_dn * 5e-3 / 50e-3, rel=0.03)


@h.needs_ngspice
def test_gain_setting_multiplies_the_transconductance_of_both_amplifiers(tmp_path):
    # The data sheet has the amplifiers' pull-down current at one point each (FB = 1.5 V, dVSNS = 100 mV: 130 mA)
    # and no gain.  The model takes the straight line from the threshold to that point, the least gain the table
    # allows.  The deck setting "<address>.gain" multiplies the slope, to bracket a part with more; the current
    # stays within IHGATE(DN).
    for gain, clamp, limit in (
        (None, 5.2e-3, 13e-3),
        (10.0, 52e-3, 130e-3),
        (100.0, 130e-3, 130e-3),
    ):
        _b, _p, at = settled(
            tmp_path / f"fb{gain}", fb=1.26, tmr=0.5, gain=gain
        )  # 10 mV over: 1/25 of the step
        assert -at("i(vhg)") == pytest.approx(clamp, rel=0.02)
        _b, _p, at = settled(
            tmp_path / f"oc{gain}", dvs=55e-3, src=12.3, tmr=0.5, gain=gain
        )  # 5 mV over: 1/10
        assert -at("i(vhg)") == pytest.approx(limit, rel=0.02)


@h.needs_ngspice
@pytest.mark.parametrize(
    "corner, ov, oc, warn",
    [
        (None, (2.2e-6, 50e-6), (10e-6, 260e-6), 5e-6),
        (LO, (1.3e-6, 40e-6), (6e-6, 210e-6), 3e-6),
        (HI, (3e-6, 60e-6), (14e-6, 310e-6), 7e-6),
    ],
)
def test_timer_pull_up_currents_at_the_table_points(tmp_path, corner, ov, oc, warn):
    # ITMR(UP) at VCC - OUT = 0.5 V and 75 V, TMR = 1 V; in over-voltage 5 uA once TMR has passed 1.25 V
    for i, vds in enumerate((0.5, 75.0)):
        pins = dict(corner=corner, vcc=80.0, out=80.0 - vds)
        _b, _p, at = settled(tmp_path / f"ov{i}", src=80.0, fb=1.5, tmr=1.0, **pins)
        assert at("i(vtmr)") == pytest.approx(ov[i], rel=0.01)
        _b, _p, at = settled(tmp_path / f"oc{i}", src=80.3, dvs=0.1, tmr=1.0, **pins)
        assert at("i(vtmr)") == pytest.approx(oc[i], rel=0.01)
        _b, _p, at = settled(tmp_path / f"warn{i}", src=80.0, fb=1.5, tmr=1.31, **pins)
        assert at("i(vtmr)") == pytest.approx(warn, rel=0.01)
        # "during an overcurrent event, the timer current is not reduced to 5uA after VTMR has reached 1.25V"
        _b, _p, at = settled(tmp_path / f"ocw{i}", src=80.3, dvs=0.1, tmr=1.31, **pins)
        assert at("i(vtmr)") == pytest.approx(oc[i], rel=0.01)


@h.needs_ngspice
def test_timer_current_rises_with_the_voltage_across_the_pass_fet(tmp_path):
    # figure 3: 8 uA (over-voltage) and 42 uA (over-current) at VCC - VOUT = 10 V
    _b, _p, at = settled(tmp_path / "ov", vcc=80.0, out=70.0, src=80.0, fb=1.5, tmr=1.0)
    assert at("i(vtmr)") == pytest.approx(8e-6, rel=0.05)
    _b, _p, at = settled(
        tmp_path / "oc", vcc=80.0, out=70.0, src=80.3, dvs=0.1, tmr=1.0
    )
    assert at("i(vtmr)") == pytest.approx(42e-6, rel=0.01)
    # both at once: the over-current current, "5 times of that in overvoltage to accelerate turn-off"
    _b, _p, at = settled(
        tmp_path / "both", vcc=80.0, out=70.0, src=80.3, dvs=0.1, fb=1.5, tmr=1.0
    )
    assert at("i(vtmr)") == pytest.approx(42e-6, rel=0.01)
    # no fault: nothing into TMR, and FLT stays high
    b, _p, at = settled(tmp_path / "none", vcc=80.0, out=70.0, src=80.0, tmr=0.0)
    assert abs(at("i(vtmr)")) < 1e-9 and at(b.n("FLT")) > 4.9


def fault(
    tmp_path,
    kind,
    vds,
    variant="2",
    t_fault=1e-3,
    t_clear=3e-3,
    t_end=4e-3,
    corner=None,
    step=None,
    **kw,
):
    """A fault from ``t_fault`` to ``t_clear`` with ``vds`` between VCC and OUT; returns the bench and its run."""
    wave = f"PWL(0 {{a}} {t_fault:.9g} {{a}} {t_fault + 1e-6:.9g} {{b}} {t_clear:.9g} {{b}} {t_clear + 1e-6:.9g} {{a}})"
    pins = dict(vcc=80.0, out=80.0 - vds, src=80.3)
    if kind == "ov":
        pins["fb"] = wave.format(a=1.0, b=1.5)
    else:
        pins["dvs"] = wave.format(a=0.0, b=0.1)
    b = Bench(tmp_path, variant=variant, corner=corner, **{**pins, **kw})
    return b, b.run(t_end=t_end, step=step)


@h.needs_ngspice
@pytest.mark.parametrize(
    "kind, vds", [("ov", 10.0), ("ov", 75.0), ("oc", 10.0), ("oc", 59.5)]
)
def test_fault_timer_warns_at_1v25_and_turns_off_at_1v35(tmp_path, kind, vds):
    b, p = fault(tmp_path, kind, vds)
    amps = find(b.part).timer_current(kind, vds)
    tmr = b.n("TMR")
    # the ramp, timed from 0.25 V so that the amplifier's own delay (0.25 us and 0.5 us in the table) is not in it
    t_start = m.cross(p, tmr, 0.25, rising=True)
    t_flt = m.cross(p, b.n("FLT"), 2.5, rising=False)
    t_off = m.cross(p, "u1_go", 0.5, rising=False)
    assert t_start - 1e-3 == pytest.approx(C_TMR * 0.25 / amps, rel=0.02, abs=1.5e-6)
    # tFLT = CTMR x 1.25 V / ITMR
    assert t_flt - t_start == pytest.approx(C_TMR * 1.0 / amps, rel=0.01)
    # then 5 uA in over-voltage (tWARNING = CTMR x 100 mV / 5 uA), the same current in over-current, up to 1.35 V
    # (after 1.35 V the model takes three steps of logic, 0.07 us each: no figure is given for that)
    logic = 0.21e-6
    assert t_off - t_flt - logic == pytest.approx(
        C_TMR * 0.1 / (5e-6 if kind == "ov" else amps), rel=0.02, abs=0.1e-6
    )
    assert m.at(p, tmr, t_flt) == pytest.approx(1.25, abs=0.005)
    assert m.at(p, tmr, t_off - logic) == pytest.approx(1.35, abs=0.006)
    # HGATE: the pull-up before the fault, 130 mA while the amplifier regulates, and after the time-out
    # "pulled down to the SOURCE pin by a 1mA current" once the fault has gone (at 3 ms)
    assert m.at(p, "i(vhg)", 0.9e-3) == pytest.approx(20e-6, rel=0.02)
    assert m.at(p, "i(vhg)", 0.5 * (1e-3 + t_flt)) == pytest.approx(-130e-3, rel=0.01)
    assert m.at(p, "i(vhg)", 3.5e-3) == pytest.approx(-1e-3, rel=0.01)
    assert m.at(p, "i(vdg)", 3.5e-3) == pytest.approx(
        -1e-3, rel=0.01
    )  # "the DGATE pin also pulls low"
    # The model keeps the amplifier working after the time-out (an assumption): the fault is there until 3 ms.
    assert m.at(p, "i(vhg)", 2.9e-3) == pytest.approx(-131e-3, rel=0.01)


@h.needs_ngspice
def test_fault_timer_at_the_limits_of_its_parameters(tmp_path):
    # all parameters low: 1.3 uA + (40 - 1.3) uA x 9.5 / 74.5 up to 1.22 V, then 3 uA up to 1.32 V; all high likewise
    for corner, i_ov, v_f, v_g, i_warn in (
        (LO, 6.235e-6, 1.22, 1.32, 3e-6),
        (HI, 10.27e-6, 1.28, 1.38, 7e-6),
    ):
        b, p = fault(tmp_path / corner.name, "ov", 10.0, corner=corner)
        t_start = m.cross(p, b.n("TMR"), 0.25, rising=True)
        t_flt = m.cross(p, b.n("FLT"), 2.5, rising=False)
        t_off = m.cross(p, "u1_go", 0.5, rising=False)
        assert t_flt - t_start == pytest.approx(C_TMR * (v_f - 0.25) / i_ov, rel=0.01)
        assert t_off - t_flt == pytest.approx(C_TMR * (v_g - v_f) / i_warn, rel=0.02)


@h.needs_ngspice
def test_fault_that_ends_before_the_time_out_discharges_the_timer_with_2ua(tmp_path):
    # "If the fault condition disappears after TMR reaches 1.25V but is lower than 1.35V, the TMR pin is discharged
    # by 2uA. When TMR drops to 0.15V, the FLT pin resets to a high impedance state."
    b, p = fault(tmp_path, "ov", 10.0, t_clear=1.55e-3, t_end=6e-3)
    assert m.cross(p, b.n("FLT"), 2.5, rising=False) == pytest.approx(
        1.5e-3, abs=0.02e-3
    )
    peak = m.vmax(p, b.n("TMR"))
    assert (
        1.25 < peak < 1.35 and m.vmin(p, "u1_go", 0.5e-3) > 0.99
    )  # warned, never turned off
    back = m.cross(p, b.n("FLT"), 2.5, rising=True, after=1.6e-3)
    assert back - 1.551e-3 == pytest.approx(C_TMR * (peak - 0.15) / 2e-6, rel=0.02)
    assert m.at(p, "i(vhg)", 5.9e-3) == pytest.approx(20e-6, rel=0.02)


T_COOL = 63 * C_TMR * 1.2 / 2e-6  # 124.7 ms


def cool_down(tmp_path, variant, t_end, **kw):
    """An over-voltage fault of 1 ms that times out; returns the bench, its run and the time HGATE is turned off."""
    b, p = fault(tmp_path, "ov", 10.0, variant=variant, t_clear=2e-3, t_end=t_end, **kw)
    return b, p, m.cross(p, "u1_go", 0.5, rising=False)


def restart(p, t_off):
    return m.cross(p, "u1_go", 0.5, rising=True, after=t_off)


@h.needs_ngspice
def test_ltc4364_2_retries_after_32_timer_cycles(tmp_path):
    # "A UV reset pulse has no effect on the operation of the LTC4364-2": there is one in the cool-down, at 50 ms
    b, p, t_off = cool_down(tmp_path, "2", 0.14, uv=pulse(0.3, 0.05, 30e-6))
    tmr = b.n("TMR")
    # "When the TMR pin voltage drops to 0.15V, TMR charges with 2uA. When TMR reaches 1.35V, it starts discharging
    # again (...). This pattern repeats 32 times": 32 ramps down and 31 up after the time-out
    downs = [t for t in m.crossings(p, tmr, 0.75, rising=False) if t > t_off]
    ups = [t for t in m.crossings(p, tmr, 0.75, rising=True) if t > t_off]
    assert (len(downs), len(ups)) == (32, 31)
    assert m.vmin(p, tmr, t_off, downs[-1]) == pytest.approx(0.15, abs=0.01)
    assert m.vmax(p, tmr, t_off + 1e-3, downs[-1]) == pytest.approx(1.35, abs=0.01)
    assert downs[1] - downs[0] == pytest.approx(
        2 * C_TMR * 1.2 / 2e-6, rel=0.01
    )  # one cycle: 3.96 ms
    # tCOOL = 63 x CTMR x 1.2 V / 2 uA, then HGATE pulls up again and FLT goes high
    t_on = restart(p, t_off)
    assert t_on - t_off == pytest.approx(T_COOL, rel=0.01)
    assert (
        m.at(p, b.n("FLT"), t_on - 1e-3) < 0.1
        and m.at(p, b.n("FLT"), t_on + 1e-3) > 4.9
    )
    assert m.at(p, "i(vhg)", t_on - 1e-3) == pytest.approx(-1e-3, rel=0.01)
    assert m.at(p, "i(vhg)", t_on + 1e-3) == pytest.approx(20e-6, rel=0.02)


@h.needs_ngspice
def test_ltc4364_1_latches_off_until_uv_is_pulled_under_0v6_for_more_than_10us(
    tmp_path,
):
    # "The latch-off version, LTC4364-1, latches the HGATE and FLT pins low after a fault timeout. It also generates
    # the cool down TMR pulses (...) but does not retry after the cool down period."  To restart it, "pull the UV pin
    # below 0.6V momentarily (>10us) after the cool down timer period".  After the cool-down here: 5 us at 0.3 V (too
    # short), 30 us at 0.9 V (under the 1.25 V threshold, not under 0.6 V), then 30 us at 0.3 V.
    uv = (
        "PWL(0 1.5 0.130 1.5 0.130001 0.3 0.130005 0.3 0.130006 1.5 0.134 1.5 0.134001 0.9 0.13403 0.9 0.134031 1.5"
        " 0.140 1.5 0.140001 0.3 0.14003 0.3 0.140031 1.5)"
    )
    b, p, t_off = cool_down(tmp_path / "a", "1", 0.15, uv=uv)
    downs = [t for t in m.crossings(p, b.n("TMR"), 0.75, rising=False) if t > t_off]
    assert len(downs) == 32 and downs[-1] - t_off < T_COOL < 0.13 - t_off
    assert (
        m.vmax(p, "u1_go", t_off + 1e-3, 0.14) < 0.01
        and m.vmax(p, b.n("FLT"), t_off + 1e-3, 0.14) < 0.1
    )
    assert m.at(p, "i(vhg)", 0.1399) == pytest.approx(-1e-3, rel=0.01)
    # HGATE pulls up again when UV is back above its threshold (plus 1.3 us)
    assert restart(p, t_off) == pytest.approx(0.140031, abs=5e-6)
    assert m.at(p, b.n("FLT"), 0.149) > 4.9
    # "If the UV reset pulse is asserted during the cool down period, the TMR pulses are unaffected and the part
    # restarts after the cool down period ends."
    _b, p, t_off = cool_down(tmp_path / "c", "1", 0.14, uv=pulse(0.3, 0.05, 30e-6))
    assert restart(p, t_off) - t_off == pytest.approx(T_COOL, rel=0.01)
    # "If OV is higher than 1.25V while UV reset pulse is applied, the part will not restart until OV drops below
    # 1.25V": OV at 1.4 V from 131 ms, down a ramp from 150 ms that passes 1.25 V - 12 mV at 150.405 ms
    _b, p, t_off = cool_down(
        tmp_path / "d",
        "1",
        0.16,
        uv=pulse(0.3, 0.14, 30e-6),
        ov="PWL(0 0 0.13 0 0.131 1.4 0.15 1.4 0.151 1.0)",
    )
    assert restart(p, t_off) == pytest.approx(0.150405, abs=10e-6)


@h.needs_ngspice
@pytest.mark.parametrize("variant", ["1", "2"])
def test_shdn_low_for_200us_ends_the_cool_down(tmp_path, variant):
    # "pulse the SHDN pin low for more than 200us. If this is applied during the cool down period, the cool down
    # timer is reset with 1mA quickly discharging the TMR pin, and the part will restart when TMR drops below 0.15V."
    # First 100 us at 10 ms (too short: the cool-down runs on), then 300 us at 20 ms.
    en = "PWL(0 3 0.01 3 0.010001 0 0.0101 0 0.010101 3 0.02 3 0.020001 0 0.0203 0 0.020301 3)"
    b, p, t_off = cool_down(tmp_path, variant, 0.03, en=en, uv=1.5, step=10e-6)
    tmr = b.n("TMR")
    assert (
        m.vmax(p, "u1_go", t_off + 1e-3, 0.02) < 0.01
        and m.at(p, b.n("FLT"), 0.0199) < 0.1
    )
    assert m.vmax(p, tmr, 0.011, 0.02) == pytest.approx(1.35, abs=0.01)
    t_on = restart(p, t_off)
    assert t_on == pytest.approx(
        0.020301 + 100e-6, abs=10e-6
    )  # the pulse, then the power-on reset
    # ITMR(DN) in shutdown: 0.75 mA takes 3.3 nF from 1.35 V down in 6 us, 200 us after SHDN went low
    assert m.vmax(p, tmr, 0.02021, 0.0203) < 0.15
    assert m.at(p, b.n("FLT"), 0.029) > 4.9 and m.at(
        p, "i(vhg)", 0.029
    ) == pytest.approx(20e-6, rel=0.02)


@h.needs_ngspice
def test_ov_holds_off_a_start_and_a_retry_but_not_a_running_gate(tmp_path):
    # "At power-up, if the OV pin voltage is higher than its 1.25V threshold before the 100us internal power-on-reset
    # expires (...) the HGATE pin will be held low until the OV pin voltage drops below its threshold."
    # Released 12 mV under the threshold (VOV(HYST), typical): not at 1.245 V, at 1.230 V.
    b = Bench(
        tmp_path / "a",
        ov="PWL(0 1.3 1m 1.3 1.001m 1.245 2m 1.245 2.001m 1.23 3m 1.23 3.001m 1.5)",
    )
    p = b.run(t_end=4e-3)
    assert m.vmax(p, "u1_go", 0.0, 2e-3) < 0.01
    assert m.at(p, "i(vhg)", 1.9e-3) == pytest.approx(-1e-3, rel=0.01)
    assert m.cross(p, "u1_go", 0.5, rising=True) == pytest.approx(2.001e-3, abs=5e-6)
    # "Once the HGATE pin begins pulling high, an input overvoltage condition detected by OV will not turn off the
    # pass device."
    assert m.at(p, "u1_go", 3.9e-3) > 0.99 and m.at(
        p, "i(vhg)", 3.9e-3
    ) == pytest.approx(20e-6, rel=0.02)
    assert m.vmin(p, b.n("FLT")) > 4.9  # and it is no fault
    # the retry of the LTC4364-2 waits for OV: high at the end of the cool-down (126 ms), low at 135 ms
    b, p, t_off = cool_down(
        tmp_path / "b", "2", 0.14, ov="PWL(0 0 0.1 0 0.101 1.3 0.135 1.3 0.135001 1.0)"
    )
    assert t_off + T_COOL < 0.13 and m.vmax(p, "u1_go", t_off + 1e-3, 0.135) < 0.01
    assert restart(p, t_off) == pytest.approx(0.135001, abs=5e-6)


@h.needs_ngspice
@pytest.mark.parametrize("corner, rising", [(None, 1.25), (LO, 1.22), (HI, 1.28)])
def test_ov_threshold(tmp_path, corner, rising):
    for volts, starts in ((rising - 0.005, True), (rising + 0.005, False)):
        b = Bench(tmp_path / f"{volts:.3f}", corner=corner, ov=volts)
        p = b.run(t_end=1e-3)
        assert (m.at(p, "u1_go", 0.9e-3) > 0.5) is starts, volts


@h.needs_ngspice
def test_uv_turns_the_gates_off_without_a_fault(tmp_path):
    # VUV 1.25 V falling, 50 mV hysteresis: off under 1.25 V, on again above 1.30 V
    uv = "PWL(0 1.5 1m 1.5 1.001m 1.26 1.5m 1.26 1.501m 1.24 2m 1.24 2.001m 1.29 2.5m 1.29 2.501m 1.31)"
    b = Bench(tmp_path / "a", uv=uv)
    p = b.run(t_end=3e-3)
    at = lambda name, t: float(m.at(p, name, t))  # noqa: E731
    assert at("u1_go", 1.4e-3) > 0.99 and at("u1_go", 1.9e-3) < 0.01
    assert at("u1_go", 2.4e-3) < 0.01 and at("u1_go", 2.9e-3) > 0.99
    assert at("i(vhg)", 1.9e-3) == pytest.approx(-1e-3, rel=0.01)
    assert at("i(vdg)", 1.9e-3) == pytest.approx(-1e-3, rel=0.01)
    # "An undervoltage condition does not produce an output at the FLT pin", and no timer cycle
    assert m.vmin(p, b.n("FLT")) > 4.9 and m.vmax(p, b.n("TMR")) < 0.01


@h.needs_ngspice
@pytest.mark.parametrize("corner, delay", [(None, 1.3e-6), (HI, 4e-6)])
def test_uv_turn_off_delay(tmp_path, corner, delay):
    # tOFF,HGATE(UV): UV steps from 1.5 V to 1 V; 1.3 us typ, 4 us max
    b = Bench(tmp_path, corner=corner, uv=pulse(1.0, 0.15e-3, 1.0, edge=10e-9))
    p = b.run(t_end=0.16e-3, step=0.1e-6)
    t = m.cross(
        p,
        "i(vhg)",
        -0.5 * find(b.part).params["i_hgate_off"].typ,
        rising=False,
        after=0.15e-3,
    )
    assert t - 0.15e-3 == pytest.approx(delay, rel=0.1)


@h.needs_ngspice
def test_ideal_diode_regulates_30mv_and_opens_30mv_in_reverse(tmp_path):
    # "When the load current creates more than 30mV of drop across the MOSFET, the DGATE pin is pulled high (...).
    # When the load current is small, the DGATE pin is actively driven to maintain 30mV across the MOSFET."
    def dgate(sd, vcc=12.0, dg=5.0):
        return settled(tmp_path / f"{sd:g}_{vcc:g}", vcc=vcc, out=vcc - sd, dg=dg)[2](
            "i(vdg)"
        )

    assert dgate(0.1) == pytest.approx(10e-6, rel=0.01)
    assert 0 < dgate(0.04) < 10e-6  # just above 30 mV: part of the pull-up current
    assert -15e-6 < dgate(0.02) < 0  # below it: DGATE is discharged, slowly
    # dVSD at VCC = SOURCE = 4 V: 48 mV; 40 mV is then below the regulation voltage
    assert dgate(0.04, vcc=4.0, dg=3.0) < 0 < dgate(0.06, vcc=4.0, dg=3.0)
    # "If the reverse voltage exceeds -30mV, the LTC4364 pulls the DGATE pin low strongly": IDGATE(DN) 130 mA
    assert -1e-3 < dgate(-0.02) < 0
    assert dgate(-0.04) == pytest.approx(-130e-3, rel=0.01)
    assert dgate(-0.2) == pytest.approx(-130e-3, rel=0.01)  # the table's test condition
    _b, _p, at = settled(tmp_path / "lo", corner=LO, out=12.2)
    assert at("i(vdg)") == pytest.approx(-60e-3, rel=0.01)
    assert at("i(vhg)") == pytest.approx(10e-6, rel=0.01)  # HGATE is not part of it


@h.needs_ngspice
@pytest.mark.parametrize("corner, delay", [(None, 0.35e-6), (HI, 1.5e-6)])
def test_ideal_diode_turn_off_delay(tmp_path, corner, delay):
    # tOFF(DGATE): dVSD steps from 0.1 V to -1 V; 0.35 us typ, 1.5 us max
    b = Bench(tmp_path, corner=corner, out="PWL(0 11.9 0.15m 11.9 0.15001m 13)")
    p = b.run(t_end=0.155e-3, step=0.05e-6)
    par = find(b.part).params
    up = par["i_dgate_up"].hi if corner else par["i_dgate_up"].typ
    assert m.at(p, "i(vdg)", 0.149e-3) == pytest.approx(up, rel=0.02)
    t = m.cross(p, "i(vdg)", -0.5 * par["i_dgate_dn"].typ, rising=False, after=0.15e-3)
    assert t - 0.15001e-3 == pytest.approx(delay, rel=0.1)


@h.needs_ngspice
def test_gates_are_tied_to_source_when_source_is_below_ground(tmp_path):
    # "If the input or output (and so the SOURCE pin, through the MOSFET body diode) drops below GND, both DGATE and
    # HGATE pins are pulled to the SOURCE pin voltage".  The strength is not given: 100 Ohm in the model.
    _b, _p, at = settled(tmp_path, src=-5.0, out=12.0)
    assert -at("i(vhg)") > 10e-3 and -at("i(vdg)") > 10e-3


@h.needs_ngspice
def test_pin_currents_in_operation_in_shutdown_and_below_ground(tmp_path):
    # ICC 370 uA, IOUT 40 uA, ISNS 55 uA (typical); the gates at rest on their capacitors
    b = Bench(tmp_path / "on", hg=None, dg=None, out=11.9)
    p = b.run(t_end=40e-3)
    amps = lambda name: -float(m.at(p, f"i({name})", 39e-3))  # noqa: E731  into the pin
    assert amps("vvcc") == pytest.approx(370e-6, rel=0.02)
    assert amps("vout") - amps("vsns") == pytest.approx(40e-6, rel=0.02)
    assert amps("vsns") == pytest.approx(55e-6, rel=0.02)

    def into(path, **kw):
        _b, _p, at = settled(path, **kw)
        return lambda name: -at(f"i({name})")

    # shutdown, SHDN at 0 V: ICC 10 uA, ISNS + IOUT 12 uA, ISRC 32 uA
    amps = into(tmp_path / "off", en=0.0, hg=None, dg=None)
    assert amps("vvcc") == pytest.approx(10e-6, rel=0.02)
    assert amps("vout") == pytest.approx(12e-6, rel=0.02)
    assert amps("vsrc") == pytest.approx(32e-6, rel=0.02)
    # ISHDN -3.3 uA at 0.5 V (out of the pin)
    amps = into(tmp_path / "shdn", en=0.5, uv=1.5)
    assert amps("ven") == pytest.approx(-3.3e-6, rel=0.02)
    # below ground: ISRC -2 mA at -30 V, IOUT -4 mA and ISNS -2 mA at -15 V, IIN(UV) -0.3 mA and ISHDN -0.12 mA at -30 V
    amps = into(
        tmp_path / "neg", src=-30.0, out=-15.0, en=-30.0, uv=-30.0, hg=None, dg=None
    )
    assert amps("vsrc") == pytest.approx(-2e-3, rel=0.02)
    assert amps("vsns") == pytest.approx(-2e-3, rel=0.02)
    assert amps("vout") - amps("vsns") == pytest.approx(-4e-3, rel=0.02)
    assert amps("vuv") == pytest.approx(-0.3e-3, rel=0.02)
    assert amps("ven") == pytest.approx(-0.12e-3, rel=0.02)


@h.needs_ngspice
def test_shdn_floats_high_and_shuts_the_part_down_under_its_threshold(tmp_path):
    # open: 4 V (2.3 V to 6.5 V), and the part runs
    for corner, volts in ((None, 4.0), (LO, 2.3), (HI, 6.5)):
        b, _p, at = settled(
            tmp_path / (corner.name if corner else "typ"), corner=corner
        )
        assert at(b.n("SHDN")) == pytest.approx(volts, abs=0.02) and at("u1_go") > 0.99
    # VSHDN 1.6 V typical (0.5 V to 2.2 V)
    for corner, volts, runs in (
        (None, 1.4, False),
        (None, 1.8, True),
        (LO, 0.7, True),
        (HI, 2.0, False),
    ):
        _b, _p, at = settled(tmp_path / f"{volts}", corner=corner, en=volts, uv=1.5)
        assert (at("u1_go") > 0.5) is runs, volts


@h.needs_ngspice
def test_supply_range_and_power_on_reset(tmp_path):
    # "4 V to 80 V"; the gate starts 100 us after power is there ("the 100us internal power-on-reset")
    for vcc in (4.0, 80.0):
        b = Bench(
            tmp_path / f"{vcc:g}",
            vcc=f"PWL(0 0 10u {vcc})",
            out=0.0,
            src=0.0,
            hg=2.0,
            dg=2.0,
        )
        p = b.run(t_end=1e-3)
        assert m.cross(p, "u1_go", 0.5, rising=True) == pytest.approx(110e-6, abs=15e-6)
    # No lock-out voltage is given.  The model's: off under 3.7 V.
    _b, _p, at = settled(tmp_path / "low", vcc=3.5, out=0.0, src=0.0, hg=2.0, dg=2.0)
    assert at("u1_go") < 0.01


@h.needs_ngspice
def test_enout_and_flt_outputs(tmp_path):
    # "when the OUT pin voltage reaches within 0.7V of VCC, the open drain ENOUT pin goes high impedance (...). The
    # state of the pin is latched until the OUT pin voltage drops below 2.2V"
    out = "PWL(0 0 1m 0 2m 11 3m 11 4m 11.6 5m 11.6 6m 5 7m 5 8m 2 9m 2)"
    b = Bench(tmp_path / "a", out=out, src=0.0, hg=2.0, dg=2.0, pull="20k")
    p = b.run(t_end=9e-3)
    en = b.n("ENOUT")
    assert m.at(p, en, 2.9e-3) < 0.2  # 1 V short of VCC
    assert m.cross(p, en, 2.5, rising=True) == pytest.approx(
        3e-3 + (11.3 - 11.0) / 0.6 * 1e-3, abs=0.02e-3
    )
    assert m.at(p, en, 6.9e-3) > 4.9  # latched at 5 V
    assert m.cross(p, en, 2.5, rising=False) == pytest.approx(
        7e-3 + (5 - 2.2) / 3 * 1e-3, abs=0.02e-3
    )
    # VOL: 0.1 V typical at 0.25 mA (5 V through 20 kOhm), 0.3 V at the most
    assert m.at(p, en, 8.9e-3) == pytest.approx(0.1, abs=0.01)
    b, _p, at = settled(
        tmp_path / "b", corner=HI, out=0.0, src=0.0, hg=2.0, dg=2.0, pull="20k"
    )
    assert at(b.n("ENOUT")) == pytest.approx(0.3, abs=0.03)
    # FLT has the same output: low during the warning and the cool-down (tested with the timer), high otherwise
    assert at(b.n("FLT")) > 4.9
