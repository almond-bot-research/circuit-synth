"""Reverse inductor current of the averaged step-down models.

Two things are held here against the data sheets:

* the LM5148 (TI SNVSC01) started with charge on its output.  8.4.2: "diode
  emulation is automatically engaged to prevent reverse current flow during
  a prebias start-up.  A gradual change from DCM to CCM operation provides
  monotonic start-up performance."  Table 7.5: zero-cross threshold VZC-SW
  -5.5 mV, and VZC-DIS 100 mV with PFM/SYNC = 0 V "1000 SW cycles after
  first HO pulse".  Figure 9-25 shows a 12 V output started from 5 V: flat
  until the soft start arrives, then a monotonic rise.
* the reverse-current limit of every forced-PWM model: the inductor current
  itself, not only the command of the loop, stays within it.

The LM5148 block is ``boards.BUCK_12V``.  Its figures, by hand:

* output 0.8 V x (1 + 71.5 / 5.1) = 12.016 V;
* switching frequency 1e9 / (45 x 73.2 + 53) = 298.8 kHz (equation 4), so
  1000 cycles are 3.347 ms;
* soft start 3 ms (tSS-INT typ);
* low-side FET Q4 NTMFS6H818NL, 3.3 mOhm typ at 4.5 V gate drive: the
  100 mV zero-cross threshold of forced PWM is reached at
  100 mV / 3.3 mOhm = 30.3 A of reverse current;
* two 2 mOhm shunts, current-sense gain 10: 1 / (10 x 1 mOhm) = 100 A per
  volt on COMP.

A simulation of an averaged model says what the model does; it does not
prove what the part does on a board.
"""

from __future__ import annotations

import pytest

from circuit_synth.boardsim import Analysis, Board, load_config
from circuit_synth.boardsim.parts import find
from circuit_synth.boardsim.spice import Corner, Deck
from circuit_synth.boardsim.spice import measure as m
from circuit_synth.boardsim.spice.runner import run

from . import boards
from . import helpers as h

pytestmark = h.needs_ngspice

TOML = """
[inputs.{net}]
min = 18.0
nom = 24.0
max = 30.0
source = "test"
"""

VOUT = 0.8 * (1 + 71.5 / 5.1)  # 12.016 V
FSW = 1e9 / (45 * 73.2 + 53)  # 298.8 kHz
TSS = 3e-3  # tSS-INT typ
RDS_LS = 3.3e-3  # Q4 NTMFS6H818NL, typ at 4.5 V
VZC_SW, VZC_DIS, ZC_CYCLES = -5.5e-3, 100e-3, 1000  # table 7.5
A_PER_V = 1 / (10 * 1e-3)  # 100 A per volt on COMP
SENSE = "i(vu3_sns)"
SAVE = [
    "v(v12)",
    "v(vin_prot)",
    SENSE,
    "i(vtb_in)",
    "v(u3_run)",
    "v(u3_th)",
    "v(v12_nflt)",
]


def setup(tmp_path, parts, net="VIN"):
    config = load_config(h.design(tmp_path, parts, TOML.format(net=net)))
    board = Board.load(config.netlist)
    return board, Analysis(board, config)


def lm5148(tmp_path, vin, prebias=0.0, strap=None):
    """The 12 V block on a supply that is already there, its output charged to ``prebias`` volts.

    ``strap`` moves PFM/SYNC from ground to another net of the block.
    """
    parts = boards.BUCK_12V
    if strap is not None:
        parts = [dict(p, pins=dict(p["pins"])) for p in parts]
        ctrl = next(p for p in parts if p["ref"] == "U3")
        ctrl["pins"]["18"] = ("PFM/SYNC", strap)
    board, an = setup(tmp_path, parts)
    deck = Deck(board, Corner())
    deck.include("buck_12v.*")
    deck.vsource("tb_in", "VIN_PROT", f"DC {vin}", rs=0.01)
    deck.rload("tb_pg", "V12_NFLT", 10e3, to="V12")  # pull-up of the power-good output
    # The supply is there from the start, and the output capacitors carry the pre-bias.  EN comes up through its
    # divider and 100 nF: the controller runs after 0.44 ms at 60 V and after 1.43 ms at 24 V.
    deck.add(f".ic v(vin_prot)={vin} v(buck_12v_vin_ctrl)={vin - 0.3} v(v12)={prebias}")
    return board, an, deck


def pull_up(deck, net, volts, at, ohms=0.02):
    """A source behind ``ohms`` that takes a rail to ``volts`` from the time ``at`` on (an output held up from outside)."""
    node = deck.node(net)
    deck.add(
        f"Vtb_up tb_up 0 DC {volts:.6g}",
        f"Stb_up tb_up {node} tb_s 0 tb_sw",
        f".model tb_sw sw(vt=0.5 ron={ohms:g} roff=1e9)",
        f"Vtb_s tb_s 0 PULSE(0 1 {at:.6g} 1u 1u 1 2)",
    )


def test_lm5148_figures_of_the_zero_cross_comparator(tmp_path):
    board, an = setup(tmp_path, boards.BUCK_12V)
    part = board.parts["U3"]
    model = find(part)
    facts = an.facts(part)
    assert facts["vout"].nom == pytest.approx(VOUT, rel=1e-3)
    assert facts["fsw"].nom == pytest.approx(FSW, rel=1e-3)
    # table 7.5 gives typical values only: no spread in the model
    for key, value in (
        ("vzc_sw", VZC_SW),
        ("vzc_dis", VZC_DIS),
        ("zc_cycles", ZC_CYCLES),
    ):
        param = model.params[key]
        assert (param.lo, param.typ, param.hi) == (value, value, value)
    assert model.forced_pwm(part, board)  # PFM/SYNC on ground
    assert model.zero_cross_ohms(part, board, facts["stage"]) == pytest.approx(RDS_LS)
    # 100 mV / 3.3 mOhm
    assert facts["i_reverse"] == pytest.approx(30.3, rel=0.005)
    text = " ".join(model.fidelity.omits)
    assert "pre-biased start-up" not in text
    assert any("pre-biased" in line for line in model.fidelity.captures)
    assert any("8.4.2" in line for line in model.fidelity.figures)
    assert any("9-25" in line for line in model.fidelity.figures)


@pytest.mark.parametrize(
    "vin, prebias",
    [(60, 3.0), (60, 6.0), (60, 9.0), (60, 11.0), (60, 11.9), (24, 9.0)],
)
def test_lm5148_start_into_a_prebiased_output_takes_no_current_back(
    tmp_path, vin, prebias
):
    _board, _an, deck = lm5148(tmp_path, vin, prebias)
    p = run(deck.text([".tran 1u 9m uic"], SAVE)).plot()
    amps = p[SENSE]
    t0 = m.cross(p, "u3_run", 0.5)  # the soft start begins
    # the reference reaches the feedback voltage after prebias / 12.016 V of the 3 ms: 0.75 ms at 3 V, 2.25 ms at 9 V
    t_meet = t0 + TSS * prebias / VOUT
    t_end = t0 + TSS
    # no reverse inductor current while the soft start runs (8.4.2) ...
    assert m.vmin(p, amps, t0, t_end) > -0.05
    # ... and nothing goes back to the input: the stage's own averaged input current, and the supply's
    back = p["u3_th"] / p["vin_prot"] * amps
    assert m.vmin(p, back, t0, t_end) > -0.01
    assert m.vmax(p, "i(vtb_in)", t0, t_end) < 0.01  # positive: into the supply
    assert m.vmax(p, "vin_prot", t0, t_end) < vin + 0.001
    # After the soft start the part is in, or on its way to, forced PWM, and the block has no load.  The 4.7 A that
    # charged the output (1.17 mF x 12.016 V / 3 ms) has to stop when the ramp ends: the loop takes back a few
    # hundred mA for a moment.  That is forced PWM at no load, not the start-up, and it is bounded here.
    assert m.vmin(p, amps, t_end) > -0.5
    assert m.vmax(p, "i(vtb_in)", t_end) < 0.5 * VOUT / vin
    # the output keeps its charge until the reference arrives (figure 9-25: flat), then rises to the set point
    # without a step back, and ends the ramp as a start from 0 V does: 0.3 % above, and back
    assert m.at(p, "v12", t_meet - 0.1e-3) == pytest.approx(prebias, abs=0.02)
    # At the set point when the ramp ends, within 0.2 ms.  From 11.9 V it takes 0.5 ms longer: the error left is
    # 0.116 V x 5.1 / 76.6 = 7.7 mV, which lifts COMP from its ground clamp through the 10 nF only (1.2 mS x 7.7 mV
    # / 10 nF = 0.9 V/ms, against the 0.3 V offset), not through the 13.3 kOhm (0.12 V).
    there = m.cross(p, "v12", 0.998 * VOUT, after=t0)
    assert -0.2e-3 < there - t_end < (0.2e-3 if prebias < 11.5 else 0.7e-3)
    assert m.monotonic(p, "v12", t0, there, slack=0.005) == 0.0
    assert m.vmax(p, "v12") < VOUT * 1.005
    assert m.at(p, "v12", t_end + 2e-3) == pytest.approx(VOUT, rel=0.002)


def test_lm5148_prebiased_start_against_figure_9_25(tmp_path):
    """Figure 9-25 (VIN 48 V, 12 V output pre-biased to 5 V; 1 ms per division, read off the page).

    There VOUT stays at 5 V for about 1.3 ms after EN, then rises to 12 V
    by about 3.5 ms without a dip, and PG goes high about 3.1 ms after EN.
    The figure's board is the data sheet's Design 2 (400 kHz, 6.8 uH), not
    this block; what the two share is the part's 3 ms soft start, which
    sets all three times: 5 / 12 x 3 ms = 1.25 ms, 3 ms, and power good
    when the output passes 95.6 % of its set point (92 % falling threshold
    plus 3.6 % hysteresis), 0.956 x 3 ms = 2.87 ms.
    """
    _board, _an, deck = lm5148(tmp_path, 48, 5.0)
    p = run(deck.text([".tran 1u 9m uic"], SAVE)).plot()
    t0 = m.cross(p, "u3_run", 0.5)
    assert m.vmin(p, "v12", t0) > 5.0 - 0.02  # no dip
    # the reference is at 5 V after 1.25 ms and at 5.1 V 25 us later; the output follows once COMP has come up from
    # its ground clamp and the inductor current is at the 4.7 A the ramp takes
    leaves = m.cross(p, "v12", 5.1, after=t0) - t0
    assert 1.275e-3 < leaves < 1.275e-3 + 0.15e-3
    there = m.cross(p, "v12", 0.99 * VOUT, after=t0) - t0
    assert there == pytest.approx(0.99 * TSS, rel=0.05)  # 2.97 ms
    good = m.cross(p, "v12_nflt", 6.0, after=t0) - t0
    assert 0.956 * TSS * 0.95 < good < TSS * 1.1  # figure: 3.1 ms after EN
    assert m.monotonic(p, "v12", t0, t0 + there, slack=0.005) == 0.0


def test_lm5148_forced_pwm_sinks_no_more_than_the_zero_cross_threshold_allows(
    tmp_path,
):
    """After the soft start, forced PWM: an output held above its set point is pulled on with a limited current.

    COMP goes to its ground clamp, which asks for a peak of (0 - 0.3 V)
    x 100 A/V = -30 A; the average current of that peak lies lower by the
    slope ramp and half the ripple (about -47 A at 24 V in).  The part's
    low-side FET is switched off when the switch node passes 100 mV
    (VZC-DIS, table 7.5), that is at 100 mV / 3.3 mOhm = 30.3 A.
    """
    _board, _an, deck = lm5148(tmp_path, 24)
    # 12.62 V behind 5 mOhm: it could feed 120 A into an output at its set point, four times the limit
    pull_up(deck, "V12", 1.05 * VOUT, 20e-3, ohms=0.005)
    p = run(deck.text([".tran 2u 30m uic"], SAVE + ["v(u3_ic)"])).plot()
    limit = VZC_DIS / RDS_LS  # 30.3 A
    assert m.at(p, "v12", 19e-3) == pytest.approx(VOUT, rel=0.01)
    assert m.vmin(p, "u3_ic") == pytest.approx(-0.3 * A_PER_V, rel=0.02)  # -30 A
    assert m.vmin(p, SENSE) > -limit * 1.02
    assert m.at(p, SENSE, 28e-3) == pytest.approx(-limit, rel=0.01)
    assert m.at(p, "v12", 28e-3) == pytest.approx(1.05 * VOUT - limit * 0.005, abs=0.02)
    # Forced PWM returns that energy: the input takes the output's power less what the shunts, the winding and
    # the switches keep (a few percent).
    power = limit * m.at(p, "v12", 28e-3)
    assert 0.93 * power < 24 * m.at(p, "i(vtb_in)", 28e-3) < power


def test_lm5148_changes_from_diode_emulation_to_forced_pwm_over_1000_cycles(tmp_path):
    """The zero-cross threshold goes from -5.5 mV to 100 mV in the 1000 cycles after the first HO pulse.

    A start from 0 V: the first HO pulse comes with the soft start, 1.5 ms
    into the run.  From 2.5 ms on (about 300 cycles later) the output is
    held above the set point, so the loop asks for all the reverse current
    it can get, and what it gets is the threshold of that moment over the
    3.3 mOhm of the low-side FET.
    The straight line between the two figures of table 7.5 is the model's
    assumption (8.4.2 says "gradual" and no more):

    * 500 cycles (1.673 ms) after the first pulse: (-5.5 + 105.5 x 0.5) mV = 47.25 mV, 14.3 A;
    * 750 cycles (2.510 ms): 73.6 mV, 22.3 A;
    * from 1000 cycles (3.347 ms) on: 100 mV, 30.3 A.
    """
    _board, _an, deck = lm5148(tmp_path, 24)
    pull_up(deck, "V12", 1.05 * VOUT, 2.5e-3, ohms=0.005)
    p = run(deck.text([".tran 1u 10m uic"], SAVE + ["v(u3_dr)"])).plot()
    first = m.cross(p, "u3_dr", 0.002)  # the first HO pulse
    assert first is not None and first - m.cross(p, "u3_run", 0.5) < 0.1e-3
    assert 2.5e-3 - first < 400 / FSW
    for cycles, amps in ((500, 14.3), (750, 22.3), (1000, 30.3), (2000, 30.3)):
        volts = VZC_SW + (VZC_DIS - VZC_SW) * min(cycles / ZC_CYCLES, 1.0)
        assert volts / RDS_LS == pytest.approx(amps, rel=0.005)
        assert m.at(p, SENSE, first + cycles / FSW) == pytest.approx(-amps, rel=0.03)
    assert m.vmin(p, SENSE) > -30.3 * 1.02


def test_lm5148_stays_in_diode_emulation_with_pfm_sync_on_vdda(tmp_path):
    """PFM/SYNC on VDDA selects diode emulation (8.4.2): no reverse current at any time."""
    board, _an, deck = lm5148(tmp_path, 24, strap="/buck_12v/VDDA_CTRL")
    assert not find(board.parts["U3"]).forced_pwm(board.parts["U3"], board)
    pull_up(deck, "V12", 1.05 * VOUT, 20e-3, ohms=0.005)
    p = run(deck.text([".tran 2u 30m uic"], SAVE)).plot()
    assert m.at(p, "v12", 19e-3) == pytest.approx(VOUT, rel=0.01)
    assert m.vmin(p, SENSE) > -0.05
    assert m.vmax(p, "i(vtb_in)", 21e-3) < 0.01


# --- the models on the generic loop ---------------------------------------------------------------------------------------

GENERIC = {
    # name: (parts, input rail of board.toml, controller, patterns, supply net, supply V)
    "TPS560430": (boards.BUCK_AON, "VIN_AON", "U2", ["buck_aon.*"], "VIN_AON", 24),
    "LMR51606": (
        boards.BUCK_AON_65V,
        "VIN_AON",
        "U2",
        ["buck_aon.*", "jp_aon_en", "r_aon_en_*"],
        "VIN_AON",
        24,
    ),
    "TPS56C215": (
        boards.BUCK_5V,
        "VIN",
        "U4",
        ["buck_5v.*", "r_v5v_en_*", "power_control.*"],
        "V12",
        12,
    ),
}


# The limits are the models' own ``negative_limit`` (the models give no data sheet reference for them, and none is
# claimed here): what is tested is that the inductor current keeps to the figure the model states.
@pytest.mark.parametrize(
    "name, limit", [("TPS560430", 0.5), ("LMR51606", 0.36), ("TPS56C215", 4.0)]
)
def test_forced_pwm_buck_keeps_the_inductor_current_within_its_negative_limit(
    tmp_path, name, limit
):
    """The other models share ``BuckModel``'s loop: its command is the average current, held at ``negative_limit``.

    An output pulled 10 % above its set point: the inductor current goes
    to the limit and stays there (2.5 % allowed for the first swing).
    """
    parts, rail, ref, patterns, supply, volts = GENERIC[name]
    board, an = setup(tmp_path, parts, rail)
    part = board.parts[ref]
    model = find(part)
    assert model.forced_pwm(part, board) and model.negative_limit == limit
    facts = an.facts(part)
    deck = Deck(board, Corner())
    deck.include(*patterns)
    deck.vsource("tb_in", supply, f"PWL(0 0 0.1m {volts})", rs=0.01)
    pull_up(deck, facts["out_net"], 1.1 * facts["vout"].nom, 20e-3)
    sense = f"i(v{ref.lower()}_sns)"
    out = deck.node(facts["out_net"])
    p = run(deck.text([".tran 2u 30m"], [f"v({out})", sense])).plot()
    assert m.at(p, out, 19e-3) == pytest.approx(facts["vout"].nom, rel=0.015)
    assert m.vmin(p, sense) > -limit * 1.025
    assert m.at(p, sense, 28e-3) == pytest.approx(-limit, rel=0.01)
