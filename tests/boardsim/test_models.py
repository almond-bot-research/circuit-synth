"""The SPICE models of the parts, each run on a block of a netlist and held against its own data sheet figures.

These tests say what a model does, not that a board is right: the figures
come from the model's parameters (``Param``: data sheet minimum, typical,
maximum) and from the facts the model computes from the netlist.
"""

from __future__ import annotations

import numpy as np
import pytest

from circuit_synth.boardsim import Analysis, Board, load_config
from circuit_synth.boardsim.parts import find
from circuit_synth.boardsim.spice import Corner, Deck, blocks
from circuit_synth.boardsim.spice import measure as m
from circuit_synth.boardsim.spice.runner import run

from . import boards
from . import helpers as h

pytestmark = h.needs_ngspice

TOML = """
[inputs.VIN]
min = 18.0
nom = 24.0
max = 30.0
source = "test"
"""


def setup(tmp_path, parts, toml=TOML):
    config = load_config(h.design(tmp_path, parts, toml))
    board = Board.load(config.netlist)
    return board, Analysis(board, config)


def simulate(deck, *analyses, save=()):
    return run(deck.text(analyses, save)).plot()


# --- blocks and loads ---------------------------------------------------------------------------------------------------


def test_latch_block_sets_holds_and_resets(tmp_path):
    board, _an = setup(tmp_path, h.RC, h.RC_TOML)
    deck = Deck(board, Corner())
    # between the thresholds, above, between, below, between
    deck.add(
        "Vin in 0 PWL(0 0.5 1m 0.5 1.01m 1.2 2m 1.2 2.01m 0.5 3m 0.5 3.01m -0.2 4m -0.2 4.01m 0.5)"
    )
    blocks.latch(deck, "t", "in", "0", "q", 1.0, 0.0, tau=10e-6)
    p = simulate(deck, ".tran 5u 5m", save=["v(q)"])
    at = [
        round(float(m.at(p, "q", t)), 2)
        for t in (0.9e-3, 1.9e-3, 2.9e-3, 3.9e-3, 4.9e-3)
    ]
    assert at == [0.0, 1.0, 1.0, 0.0, 0.0]


def test_latch_block_is_not_set_by_an_input_that_stays_under_its_threshold(tmp_path):
    # An input that rests 1 mV from the set threshold and moves by less than that never sets the latch,
    # with a time step a hundred times the latch's own time constant.
    board, _an = setup(tmp_path, h.RC, h.RC_TOML)
    deck = Deck(board, Corner())
    deck.add(
        "Vin in 0 PWL(0 0.999 1m 0.999 1.000001m 0.9995 2m 0.9995 2.000001m 0.999)"
    )
    blocks.latch(deck, "t", "in", "0", "q", 1.0, 0.8, tau=1e-6, w=0.05e-3)
    p = simulate(deck, ".tran 100u 4m", save=["v(q)"])
    assert m.vmax(p, "q") < 0.01


def test_power_load_never_draws_more_than_at_its_stop_voltage(tmp_path):
    # 5 W behind 10 Ohm from 12 V cannot be delivered (3.6 W at most): the node collapses, and the load lets go of it
    board, _an = setup(tmp_path, h.RC, h.RC_TOML)
    deck = Deck(board, Corner())
    deck.add("Vs src 0 PWL(0 0 1m 12)", "Rs src cam 10", "Cc cam 0 10u")
    deck.power_load("tb_cam", "cam", 5.0, start=7.0, stop=5.5, tau=50e-6)
    p = simulate(deck, ".tran 10u 30m", save=["v(cam)", "i(vs)"])
    assert (
        m.vmin(p, "cam") > -0.01
    )  # a constant-power source would pull the node below ground
    assert m.vmax(p, -p["i(vs)"]) < 5.0 / 5.5 * 1.1
    # and a load that can be supplied draws its power
    deck = Deck(board, Corner())
    deck.add("Vs src 0 PWL(0 0 1m 12)", "Rs src cam 1", "Cc cam 0 10u")
    deck.power_load("tb_cam", "cam", 5.0, start=7.0, stop=5.5, tau=50e-6)
    p = simulate(deck, ".tran 10u 30m", save=["v(cam)", "i(vs)"])
    assert -m.at(p, "i(vs)", 29e-3) * m.at(p, "cam", 29e-3) == pytest.approx(
        5.0, rel=0.02
    )


# --- input protection: LM74800-Q1 ---------------------------------------------------------------------------------------

IP_SAVE = [
    "v(vin)",
    "v(vin_prot)",
    "v(input_protection_hgate)",
    "v(input_protection_dgate)",
    "v(input_protection_mid)",
    "i(vin)",
]


def protection(tmp_path, source, corner=None, load=None):
    board, an = setup(tmp_path, boards.INPUT_PROTECTION)
    deck = Deck(board, corner or Corner())
    deck.include("input_protection.*", "buck_12v.*")
    deck.vsource("in", "VIN", source, rs=0.05)
    if load:
        deck.rload("tb_load", "VIN_PROT", load)
    return board, an, deck


def test_lm74800_soft_start_slew_is_gate_current_over_gate_capacitor(tmp_path):
    board, an, deck = protection(tmp_path, "PWL(0 0 1m 24)")
    p = simulate(deck, ".tran 200u 0.4 uic", save=IP_SAVE)
    facts = an.facts(board.parts["U1"])
    t_lo, t_hi = m.cross(p, "vin_prot", 6.0), m.cross(p, "vin_prot", 18.0)
    slew = 12.0 / (t_hi - t_lo)
    assert facts["slew"].nom == pytest.approx(
        55e-6 / 470e-9, rel=0.01
    )  # SNOSD95C 7.5: HGATE 55 uA; 470 nF on the gate
    assert slew == pytest.approx(facts["slew"].nom, rel=0.08)
    assert m.at(p, "vin_prot", 0.39) == pytest.approx(24.0, abs=0.05)
    # the switch's gate ends 10 V or more above its source (charge pump 13 V typical), inside the FET's 20 V
    assert 10.0 < m.at(p, "input_protection_hgate", 0.39) - 24.0 < 15.0
    # inrush: C dV/dt of the capacitors on the output
    amps = m.vmax(p, -p["i(vin)"], 50e-3)
    assert 0.5 * 230e-6 * slew < amps < 1.5 * 230e-6 * slew


def test_lm74800_regulates_the_forward_drop_at_light_load_and_drives_fully_at_high_load(
    tmp_path,
):
    board, _an, deck = protection(tmp_path, "PWL(0 0 1m 24)")
    deck.iload("tb_load", "VIN_PROT", "PWL(0 0 0.3 0 0.3001 1 0.35 1 0.3501 20)")
    p = simulate(deck, ".tran 200u 0.4 uic", save=IP_SAVE)
    model = find(board.parts["U1"])
    drop = p["vin"] - p["input_protection_mid"]
    drive = p["input_protection_dgate"] - p["vin"]
    reg = model.params["ac_reg"]
    # 1 A through 2.3 mOhm would be 2.3 mV: the gate is held back until the drop is the regulation voltage (SNOSD95C 7.5: 10.5 mV)
    assert m.at(p, drop, 0.345) == pytest.approx(reg.typ, rel=0.15)
    assert m.at(p, drive, 0.345) < 6.0
    # 20 A: more than the regulation voltage even fully on, so the gate goes all the way up
    rds = find(board.parts["Q1"]).ratings
    assert reg.typ < m.at(p, drop, 0.395) < 20 * rds["rds_on_max"]
    assert 10.0 < m.at(p, drive, 0.395) < 15.0


def test_lm74800_over_voltage_window_follows_the_divider(tmp_path):
    board, an, deck = protection(
        tmp_path, "PWL(0 0 1m 24 0.3 24 0.5 36 0.52 36 0.72 26)"
    )
    ov = "u1_ovhi"  # the model's comparator: 1 while tripped
    p = simulate(deck, ".tran 200u 0.75 uic", save=IP_SAVE + [f"v({ov})"])
    facts = an.facts(board.parts["U1"])
    off = m.cross(p, ov, 0.5, rising=True, after=0.3)
    on = m.cross(p, ov, 0.5, rising=False, after=off)
    assert m.at(p, "vin", off) == pytest.approx(facts["ov_trip"].nom, rel=0.01)
    assert m.at(p, "vin", on) == pytest.approx(facts["ov_release"].nom, rel=0.01)
    assert facts["ov_trip"].lo < 32.6 < facts["ov_trip"].hi
    # the switch FET is off while tripped: its gate at its source
    mid = 0.5 * (off + on)
    assert m.at(p, "input_protection_hgate", mid) - m.at(p, "vin_prot", mid) < 1.0


def test_lm74800_blocks_a_reversed_supply(tmp_path):
    _board, _an, deck = protection(tmp_path, "PWL(0 0 1m -24)")
    p = simulate(deck, ".tran 100u 50m uic", save=IP_SAVE)
    assert m.vmin(p, "vin_prot") > -0.05
    assert abs(m.at(p, "i(vin)", 45e-3)) < 1e-3


def test_lm74800_opens_the_ideal_diode_on_reverse_current(tmp_path):
    # the input is shorted with the output capacitors charged: the diode FET turns off within the data sheet's time
    _board, _an, deck = protection(
        tmp_path, "PWL(0 0 1m 24 0.35 24 0.3500002 0)", load=24.0
    )
    p = simulate(deck, ".tran 100u 0.36 uic", "*step 0.35 0.3501 20n", save=IP_SAVE)
    back = np.maximum(p["i(vin)"], 0.0)  # current back into the source
    t0 = 0.35
    flowing = p.x[(p.x > t0) & (back > 0.5)]
    assert flowing.size, "no reverse current seen: the time step missed the event"
    assert (
        flowing[-1] - flowing[0] < 2e-6
    )  # SNOSD95C 7.6: 0.5 us typical turn-off delay, plus the gate's discharge
    assert (
        m.at(p, "vin_prot", 0.3501) > 23.0
    )  # the capacitors keep their charge: 1 A for 0.1 ms from about 230 uF


def test_lm74800_diode_gate_turns_on_once_with_the_reverse_threshold_at_its_limit(
    tmp_path,
):
    # Forward regulation holds A to C at about 7 mV here and the reverse threshold is -1.3 mV, the closest the two get.
    # (With a comparator with fed-back hysteresis in this place, two Monte Carlo draws of a whole board had the gate
    # toggling every 5 us when the solver's steps were long; that case is not reproduced by this small netlist, which
    # passes with either block. The property the latch block is there for is tested on the block itself, above.)
    corner = Corner(
        "rev",
        overrides={
            "input_protection.ctrl:ac_rev": "hi",
            "input_protection.ctrl:ac_reg": "lo",
        },
    )
    _board, _an, deck = protection(tmp_path, "PWL(0 0 1m 24)", corner=corner, load=20.0)
    p = simulate(deck, ".tran 200u 0.4 uic", save=IP_SAVE)
    drive = p["input_protection_dgate"] - p["vin"]
    assert len(m.crossings(p, drive, 2.0, after=1e-3)) <= 1  # turns on once and stays
    assert m.at(p, "vin_prot", 0.39) == pytest.approx(24.0, abs=0.1)


# --- supervisor and flip-flop -------------------------------------------------------------------------------------------


def supervisor(tmp_path, vdd, extra=()):
    board, an = setup(tmp_path, boards.SUPERVISOR)
    deck = Deck(board, Corner())
    deck.include("power_control.*")
    deck.vsource("tb_vdd", "V3V3_AON", vdd)
    deck.add(*extra)
    return board, an, deck


def test_tps3840_releases_after_its_delay_and_asserts_at_once(tmp_path):
    board, an, deck = supervisor(
        tmp_path,
        "PWL(0 0 1m 3.3 1.2 3.3 1.2001 2.8 1.3 2.8 1.3001 3.3)",
        ["Vclk clk 0 0"],
    )
    p = simulate(deck, ".tran 200u 2.2", save=["v(aon_rst_n)", "v(v3v3_aon)", "v(ct)"])
    facts = an.facts(board.parts["U8"])
    ups = m.crossings(p, "aon_rst_n", 1.65, rising=True)
    downs = m.crossings(p, "aon_rst_n", 1.65, rising=False)
    assert facts["delay"].nom == pytest.approx(
        0.619, rel=0.01
    )  # SLVSEA3: 618 ms per uF, 1 uF on CT
    assert ups[0] - 1e-3 == pytest.approx(facts["delay"].nom, rel=0.05)
    assert (
        downs[0] - 1.2001 < 1e-3
    )  # falling threshold 3.0 V: reset within the propagation delay
    assert ups[1] - 1.3001 == pytest.approx(
        facts["delay"].nom, rel=0.05
    )  # the whole delay again
    assert m.at(p, "aon_rst_n", 1.1) == pytest.approx(
        3.3, abs=0.02
    )  # open drain, pulled up


def test_tps3840_manual_reset_restarts_the_delay(tmp_path):
    board, an, deck = supervisor(
        tmp_path,
        "PWL(0 0 1m 3.3)",
        [
            "Vclk clk 0 0",
            "Smr mr 0 tb_s 0 tb_sw",
            ".model tb_sw sw(vt=0.5 ron=10 roff=1e9)",
            "Vs tb_s 0 PULSE(0 1 1 1u 1u 5m 10)",
        ],
    )
    p = simulate(deck, ".tran 200u 1.8", save=["v(aon_rst_n)"])
    delay = an.facts(board.parts["U8"])["delay"].nom
    ups = m.crossings(p, "aon_rst_n", 1.65, rising=True)
    downs = m.crossings(p, "aon_rst_n", 1.65, rising=False)
    assert len(ups) == 2 and len(downs) == 1
    assert downs[0] - 1.0 < 1e-3
    assert ups[1] - 1.005 == pytest.approx(
        delay, rel=0.05
    )  # counted from the release of MR


def test_sn74lvc1g74_preset_and_clock(tmp_path):
    # D at ground, CLR high: preset by the supervisor's reset, cleared by the first rising clock edge
    _board, _an, deck = supervisor(
        tmp_path,
        "PWL(0 0 1m 3.3)",
        ["Vclk clk 0 PWL(0 0 1 0 1.000001 3.3 1.1 3.3 1.100001 0 1.2 0 1.200001 3.3)"],
    )
    p = simulate(deck, ".tran 200u 1.3", save=["v(run)", "v(halt)", "v(aon_rst_n)"])
    assert (
        m.at(p, "run", 0.5) > 3.0 and m.at(p, "halt", 0.5) < 0.3
    )  # preset while the reset is low
    assert m.at(p, "run", 0.9) > 3.0  # and it stays when the reset is released (0.62 s)
    assert (
        m.at(p, "run", 1.05) < 0.3 and m.at(p, "halt", 1.05) > 3.0
    )  # D = 0 clocked in
    assert (
        m.at(p, "run", 1.15) < 0.3 and m.at(p, "run", 1.25) < 0.3
    )  # falling edge and later edges change nothing


# --- regulators ---------------------------------------------------------------------------------------------------------


def test_tps560430_fixed_output_soft_start_and_hiccup_on_a_short(tmp_path):
    board, an = setup(
        tmp_path, boards.BUCK_AON, TOML.replace("inputs.VIN", "inputs.VIN_AON")
    )
    facts = an.facts(board.parts["U2"])
    model = find(board.parts["U2"])
    assert facts["vout"].nom == pytest.approx(3.3) and facts[
        "fsw"
    ].nom == pytest.approx(1.1e6)
    deck = Deck(board, Corner())
    deck.include("buck_aon.*")
    deck.vsource("tb_in", "VIN_AON", "PWL(0 0 0.1m 24)")
    deck.rload("tb_load", "V3V3_AON", 11.0)  # 0.3 A
    deck.add(
        "Stb_short v3v3_aon 0 tb_s 0 tb_sw",
        ".model tb_sw sw(vt=0.5 ron=0.05 roff=1e9)",
        "Vtb_s tb_s 0 PULSE(0 1 10m 1u 1u 3m 1)",
    )
    sense = f"i(v{board.parts['U2'].ref.lower()}_sns)"
    p = simulate(deck, ".tran 2u 160m", save=["v(v3v3_aon)", sense])
    amps = np.abs(p[sense])
    assert m.at(p, "v3v3_aon", 9e-3) == pytest.approx(3.3, rel=0.015)
    assert (
        m.vmax(p, "v3v3_aon", 0, 9e-3) < 3.3 * 1.03
    )  # no overshoot at the end of the soft start
    rise = m.cross(p, "v3v3_aon", 0.9 * 3.3) - m.cross(p, "v3v3_aon", 0.1 * 3.3)
    assert (
        facts["tss"].lo * 0.6 < rise < facts["tss"].hi
    )  # 10 to 90 % of the 1.8 ms soft start
    # shorted at 10 ms: the current limit holds for 256 cycles, then the part stops and tries again 135 ms later (SLVSE22 8.3.6)
    limit = facts["ilim_out"]
    on_time, off_time = model.hiccup
    assert limit.lo * 0.8 < m.vmax(p, amps, 10e-3, 10e-3 + on_time) < limit.hi * 1.3
    assert m.vmax(p, amps, 10e-3 + 2 * on_time, 13e-3) < 0.01
    assert (
        m.vmax(p, "v3v3_aon", 13e-3, 10e-3 + 0.9 * off_time) < 0.1
    )  # still off after the short is gone
    assert m.at(p, "v3v3_aon", 10e-3 + off_time + 10e-3) == pytest.approx(
        3.3, rel=0.02
    )  # and back by itself


def test_lmr51606_starts_at_its_enable_threshold_and_then_holds_down_to_the_uvlo(
    tmp_path,
):
    board, an = setup(
        tmp_path, boards.BUCK_AON_65V, TOML.replace("inputs.VIN", "inputs.VIN_AON")
    )
    part = board.parts["U2"]
    facts = an.facts(part)
    model = find(part)
    # 0.8 V x (1 + 75k / 24k); 887k up, 182k down, 200k to the output (at 0 V before the start)
    assert facts["vout"].nom == pytest.approx(3.3, rel=1e-3)
    assert facts["fsw"].nom == pytest.approx(1.1e6)
    gain = (182e3 * 200e3 / 382e3) / (887e3 + 182e3 * 200e3 / 382e3)
    assert facts["en_start"].nom == pytest.approx(1.227 / gain, rel=1e-3)  # 12.65 V
    assert facts["en_start"].lo < 11.3 and 14.0 < facts["en_start"].hi < 14.5
    # with the output up EN rests above the falling threshold whatever the input is
    assert facts["en"]["floor"].lo > model.params["en_f"].hi
    assert facts["en_stop"].hi < 0
    deck = Deck(board, Corner())
    deck.include("buck_aon.*", "jp_aon_en", "r_aon_en_*")
    # up at 4 V/ms to 24 V, down again from 30 ms at 1 V/ms
    deck.vsource("tb_in", "VIN_AON", "PWL(0 0 6m 24 30m 24 54m 0)")
    deck.rload("tb_load", "V3V3_AON", 11.0)  # 0.3 A
    p = simulate(deck, ".tran 2u 56m", save=["v(v3v3_aon)", "v(vin_aon)", "v(aon_en)"])
    start = m.cross(p, "v3v3_aon", 0.1)
    assert m.at(p, "vin_aon", start) == pytest.approx(facts["en_start"].nom, rel=0.06)
    assert m.at(p, "v3v3_aon", 20e-3) == pytest.approx(3.3, rel=0.015)
    assert m.vmax(p, "v3v3_aon") < 3.3 * 1.03  # no overshoot
    rise = m.cross(p, "v3v3_aon", 0.9 * 3.3) - m.cross(p, "v3v3_aon", 0.1 * 3.3)
    assert facts["tss"].lo * 0.6 < rise < facts["tss"].hi
    # EN never above the input (6.1: VIN + 0.3 V)
    assert float(np.max(p["aon_en"] - p["vin_aon"])) < 0.3
    # on the way down the output is still there at 6 V, far below the start voltage, and gone below the input UVLO
    t6 = m.cross(p, "vin_aon", 6.0, rising=False, after=30e-3)
    assert m.at(p, "v3v3_aon", t6) == pytest.approx(3.3, rel=0.02)
    stop = m.cross(p, "v3v3_aon", 3.0, rising=False, after=30e-3)
    uvlo = model.params["uvlo_f"]
    assert uvlo.lo - 0.1 < m.at(p, "vin_aon", stop) < uvlo.hi + 0.3


def test_lmr51606_hiccup_on_a_short(tmp_path):
    board, an = setup(
        tmp_path, boards.BUCK_AON_65V, TOML.replace("inputs.VIN", "inputs.VIN_AON")
    )
    part = board.parts["U2"]
    facts = an.facts(part)
    model = find(part)
    deck = Deck(board, Corner())
    deck.include("buck_aon.*", "jp_aon_en", "r_aon_en_*")
    deck.vsource("tb_in", "VIN_AON", "PWL(0 0 0.1m 24)")
    deck.rload("tb_load", "V3V3_AON", 11.0)  # 0.3 A
    deck.add(
        "Stb_short v3v3_aon 0 tb_s 0 tb_sw",
        ".model tb_sw sw(vt=0.5 ron=0.05 roff=1e9)",
        "Vtb_s tb_s 0 PULSE(0 1 10m 1u 1u 3m 1)",
    )
    sense = f"i(v{part.ref.lower()}_sns)"
    p = simulate(deck, ".tran 2u 176m", save=["v(v3v3_aon)", sense])
    amps = np.abs(p[sense])
    assert m.at(p, "v3v3_aon", 9e-3) == pytest.approx(3.3, rel=0.015)
    # shorted at 10 ms: the valley limit holds for 256 cycles, then the part stops and tries again 150 ms later (SLUSEY1B 7.3.6)
    limit = facts["ilim_out"]
    on_time, off_time = model.hiccup_for(part, deck, 1.1e6)
    assert (on_time, off_time) == pytest.approx((256 / 1.1e6, 150e-3))
    assert limit.lo * 0.8 < m.vmax(p, amps, 10e-3, 10e-3 + on_time) < limit.hi * 1.3
    assert m.vmax(p, amps, 10e-3 + 2 * on_time, 13e-3) < 0.01
    assert (
        m.vmax(p, "v3v3_aon", 13e-3, 10e-3 + 0.9 * off_time) < 0.1
    )  # still off after the short is gone
    # and back by itself: 24 V is above the start voltage of the enable network
    assert m.at(p, "v3v3_aon", 10e-3 + off_time + 12e-3) == pytest.approx(3.3, rel=0.02)


def test_tps56c215_enable_divider_output_and_power_good(tmp_path):
    board, an = setup(tmp_path, boards.BUCK_5V)
    facts = an.facts(board.parts["U4"])
    assert facts["vout"].nom == pytest.approx(0.6 * (1 + 73.2 / 10), rel=1e-3)
    deck = Deck(board, Corner())
    deck.include("buck_5v.*", "r_v5v_en_*", "power_control.*")
    deck.vsource("tb_in", "V12", "PWL(0 0 12m 12 40m 12 52m 0)")  # 1 V/ms up and down
    deck.rload("tb_load", "V5V", 1.0)  # 5 A
    p = simulate(deck, ".tran 5u 60m", save=["v(v5v)", "v(v12)", "v(pg)", "v(v5v_en)"])
    start = m.cross(p, "v5v", 0.25)
    assert m.at(p, "v12", start) == pytest.approx(
        facts["en_start"].nom, rel=0.08
    )  # 10.2 V on the bus
    assert m.at(p, "v5v", 35e-3) == pytest.approx(facts["vout"].nom, rel=0.015)
    assert m.vmax(p, "v5v") < facts["vout"].nom * 1.03
    rise = m.cross(p, "v5v", 0.9 * 4.99) - m.cross(p, "v5v", 0.1 * 4.99)
    assert facts["tss"].lo * 0.6 < rise < facts["tss"].hi
    good = m.cross(p, "pg", 2.5)
    assert good is not None and good > m.cross(
        p, "v5v", 0.9 * 4.99
    )  # power good after the output is there
    stop = m.cross(p, "pg", 2.5, rising=False, after=40e-3)
    assert (
        facts["en_stop"].lo < m.at(p, "v12", stop) < facts["en_start"].nom
    )  # off on the way down, with hysteresis


def lm5148(tmp_path, source, corner=None):
    board, an = setup(tmp_path, boards.BUCK_12V)
    deck = Deck(board, corner or Corner())
    deck.include("buck_12v.*")
    deck.vsource("tb_in", "VIN_PROT", source, rs=0.01)
    return board, an, deck


def test_lm5148_facts_from_the_netlist(tmp_path):
    board, an = setup(tmp_path, boards.BUCK_12V)
    facts = an.facts(board.parts["U3"])
    assert facts["vout"].nom == pytest.approx(0.8 * (1 + 71.5 / 5.1), rel=1e-3)
    assert facts["fsw"].nom == pytest.approx(299e3, rel=0.02)  # 73.2 kOhm on RT
    assert facts["r_sense"].nom == pytest.approx(1e-3)  # two 2 mOhm shunts
    assert facts["ilim"].nom == pytest.approx(60.0, rel=0.02)  # 60 mV across them
    # the shunts' 1 % widens the range: 49 mV across 1.01 mOhm, 73 mV across 0.99 mOhm
    assert facts["r_sense"].lo < facts["r_sense"].nom < facts["r_sense"].hi
    assert facts["ilim"].lo == pytest.approx(49e-3 / 1.01e-3, rel=1e-3)
    assert facts["ilim"].hi == pytest.approx(73e-3 / 0.99e-3, rel=1e-3)
    assert facts["uvlo_on"].nom == pytest.approx(16.0, rel=0.02) and facts[
        "uvlo_off"
    ].nom == pytest.approx(14.0, rel=0.02)
    assert facts["out_net"] == "V12" and facts["inductor"].ref == "L2"


def test_lm5148_starts_above_its_enable_threshold_and_regulates_a_load_step(tmp_path):
    board, an, deck = lm5148(
        tmp_path, "PWL(0 0 1m 14 41m 18 45m 24)"
    )  # 0.1 V/ms through the threshold
    deck.iload(
        "tb_load", "V12", "PWL(0 0 60m 0 60.01m 5 70m 5 70.02m 20 80m 20 80.02m 5)"
    )
    p = simulate(deck, ".tran 2u 90m", save=["v(v12)", "v(vin_prot)"])
    facts = an.facts(board.parts["U3"])
    start = m.cross(p, "v12", 0.3)
    assert m.at(p, "vin_prot", start) == pytest.approx(facts["uvlo_on"].nom, rel=0.03)
    assert m.at(p, "v12", 68e-3) == pytest.approx(facts["vout"].nom, rel=0.01)
    rise = m.cross(p, "v12", 0.9 * 12) - m.cross(p, "v12", 0.1 * 12)
    assert facts["tss"].lo * 0.6 < rise < facts["tss"].hi
    assert m.vmax(p, "v12") < facts["vout"].nom * 1.03
    dip = m.at(p, "v12", 69.9e-3) - m.vmin(p, "v12", 70e-3, 80e-3)
    assert 0.01 < dip < 0.4  # 15 A step: a visible dip, well inside 5 %
    assert m.at(p, "v12", 79e-3) == pytest.approx(facts["vout"].nom, rel=0.01)


def test_lm5148_loop_gain_crosses_near_the_estimate(tmp_path):
    board, an = setup(tmp_path, boards.BUCK_12V)
    ctrl = board.parts["U3"]
    facts = an.facts(ctrl)
    deck = Deck(board, Corner(), bias={"VIN_PROT": 24.0, "V12": 12.0})
    deck.variants[ctrl.address] = "ac"  # the averaged small-signal model
    deck.rewire(ctrl, "FB", "tb_fb")  # the loop is opened at the feedback pin
    deck.include("buck_12v.*")
    fb = deck.node(ctrl.net("FB"))
    deck.vsource("tb_in", "VIN_PROT", "DC 24", rs=0.01)
    deck.rload("tb_load", "V12", 1.2)  # 10 A
    deck.add(f"Vtb_inj tb_fb {fb} DC 0 AC 1", ".nodeset v(v12)=12")
    result = run(
        deck.text([".op", ".ac dec 40 10 300k"], ["v(tb_fb)", f"v({fb})", "v(v12)"])
    )
    assert float(np.real(result.plot("op")["v12"])[0]) == pytest.approx(
        facts["vout"].nom, rel=0.01
    )
    ac = result.plot("ac")
    got = m.margins(ac.x, -ac[fb] / ac["tb_fb"])
    # the hand estimate: gm of the error amplifier, the compensation network, the current-sense gain, the output capacitors
    assert got["fc"] == pytest.approx(facts["fc_est"], rel=0.25)
    assert 45 < got["pm"] < 90
    assert got["dc_gain_db"] > 40


# --- the module ---------------------------------------------------------------------------------------------------------

MODULE = [
    h.part(
        "J20",
        "203456-0003",
        "som",
        {
            "L52": ("MODULE_SHDN_N", "SHDN_N"),
            "L62": ("CARRIER_POWER_ON", "CARRIER_POWER_ON"),
            "L54": ("MODULE_POWER_ON", "MODULE_POWER_ON"),
            "L58": ("PERIPHERAL_RESET_N", "PERIPHERAL_RESET_N"),
            "A3": ("PRSNT0", "PRSNT0"),
            "L60": ("SYS_RESET_N", "SYS_RESET_N"),
            "L53": ("SYS_VIN_SV", "V3V3_AON"),
            "L22": ("SYS_VIN_MV_10", "V5V"),
            "A10": ("SYS_VIN_HV_01", "V12"),
            "L56": ("VDDIN_PWR_BAD_N", "VDDIN_PWR_BAD_N"),
            # a pin only the Thor module has: the AGX Orin sits on the same connector part number
            "G39": ("FSI_GPIO08/CAN0_DIN", "CAN0_RX"),
        },
        mpn="2034560003",
    ),
    h.resistor("R1", "100kΩ ±1%", "r_cpo_pd", "CARRIER_POWER_ON", "GND"),
]


def test_module_answers_power_on_and_takes_it_back(tmp_path):
    board, _an = setup(tmp_path, MODULE)
    model = find(board.parts["J20"])
    deck = Deck(board, Corner())
    deck.include("som", "r_cpo_pd")
    deck.vsource("tb_sv", "V3V3_AON", "PWL(0 0 1m 3.3)")
    deck.vsource("tb_hv", "V12", "PWL(0 0 5m 0 8m 12)")
    deck.vsource("tb_mv", "V5V", "PWL(0 0 10m 0 12m 5)")
    deck.vsource("tb_bad", "VDDIN_PWR_BAD_N", "PWL(0 0 20m 0 20.01m 3.3)")
    deck.vsource(
        "tb_mpo", "MODULE_POWER_ON", "PWL(0 0 80m 0 80.01m 3.3 200m 3.3 200.01m 0)"
    )
    p = simulate(deck, ".tran 20u 260m", save=["v(carrier_power_on)", "v(sys_reset_n)"])
    cpo = m.cross(p, "carrier_power_on", 1.65)
    rst = m.cross(p, "sys_reset_n", 0.9)
    t_cpo, t_rst = model.params["t_cpo"].typ, model.params["t_rst"].typ
    assert cpo - 80e-3 == pytest.approx(
        t_cpo, rel=0.15
    )  # after MODULE_POWER_ON, not before
    assert rst - cpo == pytest.approx(t_rst, rel=0.15)
    off_rst = m.cross(p, "sys_reset_n", 0.9, rising=False, after=0.2)
    off_cpo = m.cross(p, "carrier_power_on", 1.65, rising=False, after=0.2)
    assert off_rst < off_cpo  # reset first, then the carrier's supplies
    assert off_cpo - 0.2 == pytest.approx(model.params["t_cpo_off"].typ, rel=0.3)


def test_module_stays_off_without_its_supplies(tmp_path):
    board, _an = setup(tmp_path, MODULE)
    deck = Deck(board, Corner())
    deck.include("som", "r_cpo_pd")
    deck.vsource("tb_sv", "V3V3_AON", "PWL(0 0 1m 3.3)")
    deck.vsource("tb_hv", "V12", "PWL(0 0 5m 0 8m 12)")
    deck.vsource("tb_mv", "V5V", "PWL(0 0 10m 0 12m 3.0)")  # under the 4.75 V minimum
    deck.vsource("tb_bad", "VDDIN_PWR_BAD_N", "PWL(0 0 20m 0 20.01m 3.3)")
    deck.vsource("tb_mpo", "MODULE_POWER_ON", "PWL(0 0 40m 0 40.01m 3.3)")
    p = simulate(deck, ".tran 20u 120m", save=["v(carrier_power_on)"])
    assert m.vmax(p, "carrier_power_on") < 0.3


# --- discretes ----------------------------------------------------------------------------------------------------------


def one_part(tmp_path, part):
    board, _an = setup(tmp_path, [part])
    deck = Deck(board, Corner())
    deck.include(part["address"])
    return board, deck


FET_PINS = {"4": ("G", "G"), "5": ("D", "D"), "1": ("S", "GND")}


@pytest.mark.parametrize(
    "mpn,vgs,amps",
    [
        ("BSC028N06NSATMA1", 10.0, 50.0),
        ("NTMFS6H818NLT1G", 4.5, 20.0),
        ("BSS138P,215", 5.0, 0.2),
        ("DMG1012T-7", 2.5, 0.5),
        ("AO3400A", 2.5, 3.0),
    ],
)
def test_mosfet_on_resistance_at_the_data_sheet_point(tmp_path, mpn, vgs, amps):
    board, deck = one_part(
        tmp_path, h.part("Q1", mpn.split(",")[0], "q", FET_PINS, mpn=mpn)
    )
    ratings = find(board.parts["Q1"]).ratings
    deck.add(f"Vg g 0 {vgs}", f"Id 0 d {amps}")
    p = run(deck.text([".op"], ["v(d)"])).plot("op")
    rds = float(p["d"][0]) / amps
    assert rds == pytest.approx(ratings["rds_on"], rel=0.15)
    assert rds < ratings["rds_on_max"]


@pytest.mark.parametrize(
    "mpn",
    ["BSC028N06NSATMA1", "NTMFS6H818NLT1G", "BSS138P,215", "DMG1012T-7", "AO3400A"],
)
def test_mosfet_threshold_at_the_data_sheet_current(tmp_path, mpn):
    # gate tied to drain, the threshold's test current forced through: the gate sits at the typical threshold
    pins = {"4": ("G", "D"), "5": ("D", "D"), "1": ("S", "GND")}
    board, deck = one_part(
        tmp_path, h.part("Q1", mpn.split(",")[0], "q", pins, mpn=mpn)
    )
    ratings = find(board.parts["Q1"]).ratings
    lo, typ, hi = ratings["vgs_th"]
    deck.add(f"Id 0 d {ratings['vgs_th_id']}")
    p = run(deck.text([".op"], ["v(d)"])).plot("op")
    assert float(p["d"][0]) == pytest.approx(typ, abs=0.1)
    assert lo < float(p["d"][0]) < hi


def test_logic_level_fet_discharges_a_rail_from_a_3v3_gate(tmp_path):
    # AO3400A with its gate at 3.2 V: a 300 uF rail at 3.3 V through 0.33 Ohm. The current starts at
    # 3.3 V / (0.33 Ohm + RDS(on)), inside the 30 A pulse rating, and the rail is under 0.5 V after
    # two time constants of the resistor alone (0.2 ms): the FET adds little to the 0.33 Ohm.
    board, deck = one_part(
        tmp_path, h.part("Q1", "AO3400A", "q", FET_PINS, mpn="AO3400A")
    )
    ratings = find(board.parts["Q1"]).ratings
    deck.add(
        "Vg g 0 PWL(0 0 10u 0 11u 3.2)", "Rdis rail d 0.33", "Crail rail 0 300u ic=3.3"
    )
    p = run(deck.text([".tran 1u 400u uic"], ["v(rail)", "v(d)"])).plot()
    amps = (p["rail"] - p["d"]) / 0.33
    assert 8.5 < float(amps.max()) < 3.3 / 0.33
    assert float(amps.max()) < ratings["id_pulse_max"]
    assert float(p["d"].max()) < 3.4
    assert m.at(p, "rail", 5e-6) > 3.25
    assert m.at(p, "rail", 11e-6 + 2 * 0.33 * 300e-6 + 20e-6) < 0.5


def test_mosfet_is_off_below_its_threshold_and_has_a_body_diode(tmp_path):
    board, deck = one_part(
        tmp_path, h.part("Q1", "BSC028N06NS", "q", FET_PINS, mpn="BSC028N06NSATMA1")
    )
    deck.add("Vg g 0 0", "Vd d 0 30")
    p = run(deck.text([".op"], ["i(vd)"])).plot("op")
    assert abs(float(p["i(vd)"][0])) < 1e-4
    board, deck = one_part(
        tmp_path / "rev",
        h.part("Q1", "BSC028N06NS", "q", FET_PINS, mpn="BSC028N06NSATMA1"),
    )
    deck.add("Vg g 0 0", "Id d 0 10")  # 10 A from source to drain
    p = run(deck.text([".op"], ["v(d)"])).plot("op")
    assert -1.2 < float(p["d"][0]) < -0.5


@pytest.mark.parametrize(
    "mpn,pins,amps,lo,hi",
    [
        (
            "BZT52C12Q-13-F",
            {"1": ("K", "K"), "2": ("A", "GND")},
            5e-3,
            11.4,
            12.7,
        ),  # zener voltage at 5 mA
        (
            "B5819W-TP",
            {"1": ("K", "GND"), "2": ("A", "K")},
            1.0,
            0.3,
            0.6,
        ),  # forward voltage at 1 A
        (
            "SMCJ30CA",
            {"1": ("K", "K"), "2": ("A", "GND")},
            31.0,
            40.0,
            48.4,
        ),  # clamps at or below 48.4 V at 31 A
        (
            "SMCJ30CA",
            {"1": ("K", "K"), "2": ("A", "GND")},
            1e-3,
            33.3,
            36.8,
        ),  # breakdown at 1 mA
        (
            "SMCJ36CA",
            {"1": ("K", "K"), "2": ("A", "GND")},
            25.9,
            48.0,
            58.1,
        ),  # clamps at or below 58.1 V at 25.9 A
        (
            "SMCJ36CA",
            {"1": ("K", "K"), "2": ("A", "GND")},
            1e-3,
            40.0,
            44.2,
        ),  # breakdown at 1 mA
        (
            "SMDJ36CA",
            {"1": ("K", "K"), "2": ("A", "GND")},
            51.6,
            48.0,
            58.1,
        ),  # clamps at or below 58.1 V at 51.6 A (10/1000 us)
        (
            "SMDJ36CA",
            {"1": ("K", "K"), "2": ("A", "GND")},
            1e-3,
            40.0,
            44.2,
        ),  # breakdown at 1 mA
        # fitted through the data sheet's maxima (no typical values in its table): within 3 % of them
        ("BAT46W-E3-18", {"1": ("K", "GND"), "2": ("A", "K")}, 0.1e-3, 0.2425, 0.2575),
        ("BAT46W-E3-18", {"1": ("K", "GND"), "2": ("A", "K")}, 10e-3, 0.4365, 0.4635),
        ("BAT46W-E3-18", {"1": ("K", "GND"), "2": ("A", "K")}, 250e-3, 0.97, 1.03),
    ],
)
def test_diode_voltage_at_the_data_sheet_current(tmp_path, mpn, pins, amps, lo, hi):
    _board, deck = one_part(tmp_path, h.part("D1", mpn, "d", pins, mpn=mpn))
    deck.add(f"Id 0 k {amps}")
    p = run(deck.text([".op"], ["v(k)"])).plot("op")
    assert lo <= float(p["k"][0]) <= hi


def test_bidirectional_tvs_clamps_both_ways(tmp_path):
    _board, deck = one_part(
        tmp_path,
        h.part(
            "D1", "SMCJ30CA", "d", {"1": ("K", "K"), "2": ("A", "GND")}, mpn="SMCJ30CA"
        ),
    )
    deck.add("Id k 0 1m")  # pulled below ground
    p = run(deck.text([".op"], ["v(k)"])).plot("op")
    assert -36.8 <= float(p["k"][0]) <= -33.3
    _board, deck = one_part(
        tmp_path / "36",
        h.part(
            "D1", "SMCJ36CA", "d", {"1": ("K", "K"), "2": ("A", "GND")}, mpn="SMCJ36CA"
        ),
    )
    deck.add("Id k 0 1m")
    p = run(deck.text([".op"], ["v(k)"])).plot("op")
    assert -44.2 <= float(p["k"][0]) <= -40.0
    _board, deck = one_part(
        tmp_path / "36d",
        h.part(
            "D1", "SMDJ36CA", "d", {"1": ("K", "K"), "2": ("A", "GND")}, mpn="SMDJ36CA"
        ),
    )
    deck.add("Id k 0 1m")
    p = run(deck.text([".op"], ["v(k)"])).plot("op")
    assert -44.2 <= float(p["k"][0]) <= -40.0


@pytest.mark.parametrize("mpn", ["SMCJ36CA", "SMDJ36CA"])
def test_tvs_breakdown_follows_the_corner_and_leaks_little_at_its_stand_off_voltage(
    tmp_path, mpn
):
    part = h.part("D1", mpn, "d", {"1": ("K", "K"), "2": ("A", "GND")}, mpn=mpn)
    for corner, lo, hi in (("lo", 39.9, 40.4), ("hi", 44.0, 44.5)):
        board, _an = setup(tmp_path / corner, [part])
        deck = Deck(board, Corner(corner, params=corner))
        deck.include("d")
        deck.add("Id 0 k 1m")
        p = run(deck.text([".op"], ["v(k)"])).plot("op")
        assert lo <= float(p["k"][0]) <= hi
    # at the 36 V stand-off voltage even the part with the lowest breakdown passes microamps, not milliamps
    board, _an = setup(tmp_path / "standoff", [part])
    deck = Deck(board, Corner("lo", params="lo"))
    deck.include("d")
    deck.add("Vk k 0 36")
    p = run(deck.text([".op"], ["i(vk)"])).plot("op")
    assert abs(float(p["i(vk)"][0])) < 20e-6


def tvs_part(mpn):
    return h.part("D1", mpn, "d", {"1": ("K", "K"), "2": ("A", "GND")}, mpn=mpn)


def tvs_ratings(tmp_path, mpn):
    board, _an = setup(tmp_path / f"ratings_{mpn}", [tvs_part(mpn)])
    return find(board.parts["D1"]).ratings


def tvs_volts(tmp_path, mpn, amps, corner="typ"):
    board, _an = setup(tmp_path / f"{mpn}_{corner}_{amps:g}", [tvs_part(mpn)])
    deck = Deck(board, Corner(corner, params=corner))
    deck.include("d")
    deck.add(f"Id 0 k {amps}")
    return float(run(deck.text([".op"], ["v(k)"])).plot("op")["k"][0])


def test_smdj36ca_against_both_pulse_columns_of_its_data_sheet_and_the_1500_w_part(
    tmp_path,
):
    """Littelfuse SMDJ36CA: 58.1 V max at 51.6 A (10/1000 us), 75.06 V max at 258 A (8/20 us).

    The model's slope is the 10/1000 us one.  With every figure at its high limit it stands at that
    column's maximum, and above the 8/20 us column's: for a short pulse it reads high, never low.
    """
    r = tvs_ratings(tmp_path, "SMDJ36CA")
    assert (r["vrwm"], r["vz"][0], r["vz"][2]) == (36.0, 40.0, 44.2)
    assert (r["vclamp"], r["ipp"], r["ppp"]) == (58.1, 51.6, 3000.0)
    assert (r["vclamp_8_20"], r["ipp_8_20"]) == (75.06, 258.0)
    # the 10/1000 us pair is the 3 kW rating
    assert abs(r["vclamp"] * r["ipp"] - r["ppp"]) < 0.01 * r["ppp"]
    # the highest part at the 10/1000 us current: the data sheet's maximum, plus the junctions' own drops
    hi = tvs_volts(tmp_path, "SMDJ36CA", r["ipp"], "hi")
    assert r["vclamp"] <= hi <= r["vclamp"] + 1.0
    # at the 8/20 us current every corner of the model is above that column's maximum
    for corner in ("lo", "typ", "hi"):
        assert tvs_volts(tmp_path, "SMDJ36CA", r["ipp_8_20"], corner) > r["vclamp_8_20"]
    # twice the pulse current of the 1500 W part at the same voltages: half the rise above breakdown
    old = tvs_ratings(tmp_path, "SMCJ36CA")
    assert r["vz"] == old["vz"] and r["vclamp"] == old["vclamp"]
    assert abs(r["ipp"] / old["ipp"] - 2.0) < 0.01
    for amps in (old["ipp"], 50.0, 100.0):
        rise_new = tvs_volts(tmp_path, "SMDJ36CA", amps) - r["vz"][1]
        rise_old = tvs_volts(tmp_path, "SMCJ36CA", amps) - old["vz"][1]
        assert 0.45 * rise_old < rise_new < 0.60 * rise_old
    # the same breakdown voltage: at 1 mA the two parts read the same
    at_1ma = [tvs_volts(tmp_path, mpn, 1e-3) for mpn in ("SMDJ36CA", "SMCJ36CA")]
    assert abs(at_1ma[0] - at_1ma[1]) < 0.05


def test_small_schottky_blocks_100_v_with_microamps(tmp_path):
    board, deck = one_part(
        tmp_path,
        h.part(
            "D1",
            "BAT46W",
            "d",
            {"1": ("K", "K"), "2": ("A", "GND")},
            mpn="BAT46W-E3-18",
        ),
    )
    ratings = find(board.parts["D1"]).ratings
    assert ratings["vr_max"] == 100
    deck.add("Vk k 0 50")  # 50 V in reverse
    p = run(deck.text([".op"], ["i(vk)"])).plot("op")
    assert abs(float(p["i(vk)"][0])) <= 2e-6  # 2 uA maximum at 50 V, 25 degC


DUAL = {"3": ("K", "GND"), "1": ("A", "A1"), "2": ("A", "A2")}  # common cathode


@pytest.mark.parametrize(
    "mpn,pins,amps,lo,hi",
    [
        (
            "BAT54C,215",
            DUAL,
            1e-3,
            0.15,
            0.32,
        ),  # 218 mV typical, 320 mV maximum at 1 mA
        ("BAT54C,215", DUAL, 100e-3, 0.45, 0.80),  # 589 mV typical, 800 mV maximum
        # fitted through the data sheet's maxima (no typical values are given): within 3 % of them
        ("BAV70LT1G", {"3": "GND", "1": "A1", "2": "A2"}, 1e-3, 0.69, 0.737),
        ("BAV70LT1G", {"3": "GND", "1": "A1", "2": "A2"}, 10e-3, 0.83, 0.881),
        ("BAV70LT1G", {"3": "GND", "1": "A1", "2": "A2"}, 150e-3, 1.21, 1.29),
    ],
)
def test_dual_diode_forward_voltage_and_the_idle_half(
    tmp_path, mpn, pins, amps, lo, hi
):
    _board, deck = one_part(
        tmp_path, h.part("D1", mpn.split(",")[0], "d", pins, mpn=mpn)
    )
    deck.add(f"I1 0 a1 {amps}", "V2 a2 0 -3.3")  # the other half reverse biased
    p = run(deck.text([".op"], ["v(a1)", "i(v2)"])).plot("op")
    assert lo <= float(p["a1"][0]) <= hi
    assert abs(float(p["i(v2)"][0])) < 2e-6  # leakage of the idle half


def test_npn_saturates_and_cuts_off(tmp_path):
    board, deck = one_part(
        tmp_path,
        h.part(
            "Q1", "MMBT3904", "q", {"1": "B", "2": "GND", "3": "C"}, mpn="MMBT3904LT1G"
        ),
    )
    ratings = find(board.parts["Q1"]).ratings
    deck.add(
        "Ib 0 b 1m", "Ic 0 c 10m"
    )  # the data sheet's saturation point: 10 mA with 1 mA into the base
    p = run(deck.text([".op"], ["v(b)", "v(c)"])).plot("op")
    assert 0.0 < float(p["c"][0]) < ratings["vce_sat"]
    assert ratings["vbe_sat"][0] <= float(p["b"][0]) <= ratings["vbe_sat"][1]
    board, deck = one_part(
        tmp_path / "gain",
        h.part(
            "Q1", "MMBT3904", "q", {"1": "B", "2": "GND", "3": "C"}, mpn="MMBT3904LT1G"
        ),
    )
    deck.add("Ib 0 b 50u", "Vc c 0 1")
    p = run(deck.text([".op"], ["i(vc)"])).plot("op")
    gain = -float(p["i(vc)"][0]) / 50e-6
    assert 100 <= gain <= 300  # hFE at about 10 mA and 1 V
    board, deck = one_part(
        tmp_path / "off",
        h.part(
            "Q1", "MMBT3904", "q", {"1": "B", "2": "GND", "3": "C"}, mpn="MMBT3904LT1G"
        ),
    )
    deck.add(f"Vb b 0 {ratings['vbe_on'] - 0.1}", "Vc c 0 5")
    p = run(deck.text([".op"], ["i(vc)"])).plot("op")
    assert abs(float(p["i(vc)"][0])) < 1e-6
