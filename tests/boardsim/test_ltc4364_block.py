"""The LTC4364-2 in a surge stopper for an 18 V to 60 V input (``boards.SURGE_STOPPER``).

The block is the one merged in circuits-py (``input_protection_60v_surge_stopper``,
stage C14b): the soft-start capacitor behind a diode with a PNP follower
(MMBT5401) to empty it, UV on the output behind a precharge path of 15 kOhm,
330 pF on TMR, 1 nF on VCC behind a diode.

Part one: one behaviour of the part in its circuit per deck, against the
data sheet's figure.  These decks have a gate capacitor of 4.7 nF where the
block has 470 nF and an output capacitor that starts at 5 V (above the UV
threshold, as the precharge leaves it), so the output is up after 15 ms
instead of 1.6 s.

Part two: the block as it is drawn, through four events: a start into
200 uF at 18 V, 48 V and 60 V, a dead short at the output at 60 V, the
input reversed with the output charged, and a step to 100 V behind 0.5 Ohm.
Each number is the model's.  Beside it stands what hand arithmetic with the
data sheet's formulas gives for the same block (the figures a designer
writes next to the schematic); where the two disagree, the test holds the
simulated number and says how far apart they are.

Where a number is not the one this file held for the block before stage
C14b (1 kOhm from HGATE to the 470 nF, UV tied to SHDN, 3.3 nF on TMR,
100 nF on VCC without a diode), the old number stands beside it with the
reason.  Four behaviours that the file asserted then do not exist any more;
their tests now assert what the block does instead and are marked "Was:".
"""

from __future__ import annotations

import math

import numpy as np
import pytest

from circuit_synth.boardsim import Analysis, Board, load_config, soa
from circuit_synth.boardsim.parts import find
from circuit_synth.boardsim.parts.pindata import smdj36ca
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
LO, HI = Corner("lo", params="lo"), Corner("hi", params="hi")
FAST = "4.7nF ±10% 100V X7R"  # in place of C5, 470 nF
C_TMR = 330e-12  # C332; 3.3 nF before stage C14b: every timer figure is a tenth of what it was
C_GATE = 470e-9
C_OUT = 200e-6
R_SENSE = 1e-3
R_PRE = 15e3  # R214 + R215 behind D37, from VIN_MID to the output
R_OUT = 1 / (1 / 139.8e3 + 1 / 237e3)  # the FB and UV dividers on the output: 87.9 kOhm
V_CLAMP = 1.25 * (1 + 137 / 2.8)  # 62.41 V
V_UV_ON = 1.30 * (
    1 + 137 / 100
)  # 3.08 V at the output: VUV 1.25 V falling, 50 mV more rising
V_UV_OFF = 1.25 * (1 + 137 / 100)  # 2.96 V
T_COOL = 63 * C_TMR * 1.2 / 2e-6  # 12.5 ms; 124.7 ms with 3.3 nF
I_PINS = 95e-6  # A the OUT and SENSE pins take from the output with the part powered: IOUT 40 uA, ISNS 55 uA
V_GS = 3.7  # V from gate to source of the pass FET at the soft start's 9 mA
# s after power-up at 60 V: the output is up after 1.64 s and HGATE is at rest after 1.83 s.  It was 60 / 42.5 + 0.4
# = 1.81 s before stage C14b: the 15 kOhm come first now, and then the gate's way to the threshold.
T_EVENT = 2.1
NETS = {
    "vin": "VIN",
    "mid": "VIN_MID",
    "out": "VIN_PROT",
    "source": "/input_protection/SOURCE",
    "sense": "/input_protection/SENSE",
    "hgate": "/input_protection/HGATE",
    "dgate": "/input_protection/DGATE",
    "slew": "/input_protection/GATE_SLEW",
    "slew_b": "/input_protection/SLEW_B",
    "uv": "/input_protection/UV",
    "vcc": "/input_protection/VCC",
    "tmr": "/input_protection/TMR",
    "fb": "/input_protection/FB",
    "ov": "/input_protection/OV",
    "rev_gate": "/input_protection/REV_GATE",
}
STATES = (
    "go",
    "off",
    "fl",
    "ovreg",
    "ocreg",
    "ovhi",
    "rev",
)  # of the model: u1_go is 1 while HGATE is released


class Block:
    """The block on a source ``source`` behind ``rs``, with ``cout`` (20 mOhm in series) and ``load`` on its output.

    ``precharged`` starts the output capacitor at that voltage: the decks
    of part one do not wait for the 15 kOhm.  A load that is there from the
    start has to leave the output above the UV threshold on 15 kOhm, or the
    block never starts: the loads of these decks are switched on later
    (``load_switch``), as a caller's interlock does.
    """

    def __init__(
        self,
        tmp_path,
        source,
        *,
        variant="2",
        corner=None,
        c_gate=None,
        cout=C_OUT,
        load=None,
        rs=0.05,
        gain=None,
        hold_timer=False,
        precharged=None,
        extra=(),
    ):
        parts = boards.surge_stopper(variant)
        if c_gate:
            next(p for p in parts if p["ref"] == "C5")["value"] = c_gate
        config = load_config(h.design(tmp_path, parts, TOML))
        self.board = Board.load(config.netlist)
        self.an = Analysis(self.board, config)
        self.part = self.board.parts["U1"]
        deck = self.deck = Deck(self.board, corner or Corner())
        if gain is not None:
            deck.settings[f"{CTRL}.gain"] = gain
        deck.include("input_protection.*")
        deck.vsource("in", "VIN", source, rs=rs)
        self.node = {name: deck.node(net) for name, net in NETS.items()}
        if cout:
            ic = f" ic={precharged:g}" if precharged else ""
            deck.add(
                f"Ctb_out {self.node['out']} tb_esr {cout:.6g}{ic}",
                "Rtb_esr tb_esr 0 20m",
            )
        if load:
            deck.rload("tb_load", "VIN_PROT", load)
        if (
            hold_timer
        ):  # the fault timer never runs out: what the amplifiers do, for as long as it takes to read it
            deck.add(f"Vtb_tmr {self.node['tmr']} 0 0")
        deck.add(*extra)
        self.p = None

    def run(self, t_end, step=100e-6):
        save = (
            [f"v({node})" for node in self.node.values()]
            + [f"v(u1_{s})" for s in STATES]
            + ["i(vin)"]
        )
        self.p = run(self.deck.text([f".tran {step:g} {t_end:.6g} uic"], save)).plot()
        self.t = self.p.x
        return self

    def v(self, name):
        """A net of NETS, a state of STATES or an array."""
        if not isinstance(name, str):
            return name
        return self.p[self.node[name]] if name in self.node else self.p[f"u1_{name}"]

    def at(self, name, t):
        return float(m.at(self.p, self.v(name), t))

    def cross(self, name, level, rising=True, after=0.0):
        return m.cross(self.p, self.v(name), level, rising=rising, after=after)

    def vmax(self, name, t0=0.0, t1=None):
        return float(m.vmax(self.p, self.v(name), t0, t1))

    def vmin(self, name, t0=0.0, t1=None):
        return float(m.vmin(self.p, self.v(name), t0, t1))

    @property
    def amps(self):
        """Current through the shunt: through the ideal-diode FET and, with the output capacitor idle, the pass FET.

        The precharge resistors end behind the shunt: their current is not in it.
        """
        return (self.v("sense") - self.v("out")) / R_SENSE

    @property
    def input_amps(self):
        return -self.p["i(vin)"]

    def stress(self, t0, t1, ref="Q35", tc=60.0):
        """The pass FET (or another) against its SOA diagram between two times, case at ``tc``."""
        across = {
            "Q35": self.v("mid") - self.v("source"),
            "Q36": self.v("sense") - self.v("source"),
            "Q33": self.v("mid") - self.v("vin"),
        }[ref]
        w = (self.t >= t0) & (self.t <= t1)
        amps = np.maximum(self.amps[w], 0.0)
        return soa.assess(
            self.t[w],
            np.maximum(across[w], 0.0),
            amps,
            find(self.board.parts[ref]).ratings,
            tc=tc,
        )


def short_switch(t0, ohms=5e-3):
    """A switch from the output to ground that closes at ``t0`` (0.6 us into the microsecond its control takes)."""
    return (
        "Stb_short vin_prot 0 tb_sc 0 tb_sw",
        f".model tb_sw sw(vt=0.5 vh=0.1 ron={ohms:g} roff=1g)",
        f"Vtb_sc tb_sc 0 PWL(0 0 {t0:.9g} 0 {t0 + 1e-6:.9g} 1)",
    )


def load_switch(name, t0, ohms):
    """A load from the output to ground from ``t0`` on."""
    return (
        f"Stb_{name} vin_prot 0 tb_{name} 0 tb_sw_{name}",
        f".model tb_sw_{name} sw(vt=0.5 vh=0.1 ron={ohms:g} roff=1g)",
        f"Vtb_{name} tb_{name} 0 PWL(0 0 {t0:.9g} 0 {t0 + 10e-6:.9g} 1)",
    )


def precharge_time(volts, cout=C_OUT, load=None):
    """By hand: the time the 15 kOhm take to bring the output capacitor to the UV threshold; None if they never do.

    Two diode drops off the input (Q33's body diode, D37); on the output the two dividers (87.9 kOhm), the part's
    OUT and SENSE pins (95 uA) and ``load``.
    """
    r_out = R_OUT if load is None else 1 / (1 / R_OUT + 1 / load)
    r = R_PRE * r_out / (R_PRE + r_out)
    v_end = (volts - 1.0) * r_out / (R_PRE + r_out) - I_PINS * r
    return None if v_end <= V_UV_ON else -r * cout * math.log(1 - V_UV_ON / v_end)


# --- part one: one behaviour per deck -------------------------------------------------------------------------------------


@h.needs_ngspice
@pytest.mark.parametrize("corner, amps", [(LO, 10e-6), (HI, 30e-6)])
def test_soft_start_slew_follows_the_gate_pull_up_current(tmp_path, corner, amps):
    # dV/dt = IHGATE(UP) / C5: 21.3 V/s at 10 uA, 63.8 V/s at 30 uA (42.6 V/s typical: with the block's start below).
    # Since C14b the 15 kOhm come first: the gate is released 0.64 s and 0.78 s after power-up, and the output is
    # at 4.3 V and 3.6 V when the FET takes over.  So the slope is read from 9 V to 16 V; it was read from 4 V to 14 V.
    b = Block(tmp_path, "PWL(0 0 1m 18)", corner=corner).run(
        1.4 * precharge_time(18.0) + 18 * C_GATE / amps + 0.3, step=500e-6
    )
    t1, t2 = b.cross("out", 9.0), b.cross("out", 16.0)
    assert 7.0 / (t2 - t1) == pytest.approx(
        amps / C_GATE, rel=0.02
    )  # 21.13 and 63.33 V/s
    # and the current into the output capacitor is that slope times 200 uF.  Through the shunt: 4.11 mA and 12.60 mA,
    # 3 % and 1 % less.  The 15 kOhm still carry (17.5 V - 0.5 V - 12.5 V) / 15 kOhm = 0.30 mA past the shunt; the
    # dividers and the OUT pin take 12.5 V / 87.9 kOhm + 40 uA = 0.18 mA through it.
    assert m.average(b.p, b.amps, t1, t2) == pytest.approx(
        C_OUT * amps / C_GATE, rel=0.05
    )


@h.needs_ngspice
@pytest.mark.parametrize(
    "corner, v_fb, i_fb", [(None, 1.25, 0.0), (LO, 1.22, -1e-6), (HI, 1.28, 1e-6)]
)
def test_output_is_held_where_fb_is_at_its_threshold(tmp_path, corner, v_fb, i_fb):
    # VREG = VFB x (1 + 137k / 2.8k) + IFB x 137k: 62.41 V typical, 60.78 V and 64.05 V at the limits of VFB and IFB
    # The 100 Ohm are switched on at 35 ms, with the output up (they were there from the start before C14b).
    b = Block(
        tmp_path,
        "PWL(0 0 1m 60 40m 60 41m 70)",
        corner=corner,
        c_gate=FAST,
        precharged=5.0,
        hold_timer=True,
        extra=load_switch("load", 35e-3, 100.0),
    )
    b.run(60e-3)
    assert b.at("out", 39e-3) == pytest.approx(
        60.0 - 0.6 * 0.05, abs=0.1
    )  # at 60 V the block is a closed switch
    expected = v_fb * (1 + 137 / 2.8) + i_fb * 137e3
    assert (
        b.vmax("out", 41e-3) < expected + 0.5
    )  # no overshoot to speak of on a 10 V/ms edge: 7 mV to 10 mV
    assert b.at("out", 59e-3) == pytest.approx(expected, abs=0.05)
    assert b.at("fb", 59e-3) == pytest.approx(v_fb, abs=1e-3)
    assert b.vmax("out", 50e-3) - b.vmin("out", 50e-3) < 0.02  # and it stands still
    # the pass FET takes the difference, the ideal-diode FET stays on
    assert b.at("mid", 59e-3) - b.at("source", 59e-3) == pytest.approx(
        70.0 - 0.031 - expected, abs=0.2
    )
    assert b.at("source", 59e-3) - b.at("sense", 59e-3) < 0.05


def clamp_step(path, volts):
    """The block as it is, up at 60 V with 0.6 A drawn from it; then the input rises to ``volts`` in 0.1 ms."""
    t0 = T_EVENT
    source = f"PWL(0 0 1m 60 {t0} 60 {t0 + 1e-4} {volts})"
    b = Block(path, source, extra=load_switch("load", t0 - 0.1, 100.0))
    return b.run(t0 + 3e-3), t0


@h.needs_ngspice
def test_clamp_at_70v_is_cut_off_after_the_time_the_voltage_at_vcc_sets(tmp_path):
    # ITMR = 2.2 uA + 47.8 uA x (VCC - OUT - 0.5 V) / 74.5 V up to 1.25 V, then 5 uA up to 1.35 V.  "VCC - OUT" is
    # not the input's excess over the clamp: VCC is behind a diode and 2.2 kOhm (0.57 V and 0.82 V at 370 uA) and
    # is held by the 68 V zener, which takes its first milliampere at 67.8 V.
    b, t0 = clamp_step(tmp_path, 70.0)
    part = find(b.part)
    t_reg = b.cross("ovreg", 0.5, after=t0)
    t_warn = b.cross("fl", 0.5, after=t_reg)
    t_off = b.cross("go", 0.5, rising=False, after=t_reg)
    assert (
        b.vmin("ovreg", t_reg + 20e-6, t_off) > 0.9
    )  # FB over its threshold all the while
    # 0.48 V over, 45 us into the edge: 0.36 V of it are the 18 A of the edge in the capacitor's 20 mOhm.
    # (0.57 V, 9 us into the edge, before C14b.)
    assert b.vmax("out", t0, t_off) < V_CLAMP + 0.65
    # Was: "vmin(out) > V_CLAMP": the output stood above the clamp until the cut-off, with the load's current in the
    # pass FET.  The gate had the 470 nF behind 1 kOhm then, and the amplifier took 4 mA out of them to hold it.
    # Now the amplifier has the gate's own nanofarads to empty and nothing puts them back but the 20 uA pull-up: 20 us
    # after the clamp starts the gate is at SOURCE and the FET is off.  What holds the output is its capacitor, which
    # the load discharges: 0.6 A / 200 uF = 3 V/ms, 0.11 V under the clamp when the timer runs out.
    assert b.vmax(b.amps, t_reg + 20e-6, t_off) < 1e-3
    assert b.vmax(b.v("hgate") - b.v("source"), t_reg + 30e-6, t_off) < 0.5
    sag = (
        0.6 / C_OUT * (t_off - t_reg)
    )  # 0.31 V if the capacitor had no more than the clamp voltage at the start
    assert V_CLAMP - sag < b.vmin("out", t_reg + 20e-6, t_off) < V_CLAMP - 0.05
    assert b.at("out", t_off - 1e-5) < V_CLAMP + 0.15
    # What VCC comes to: the zener's knee.  (Under it, the input less 1.39 V: with the 66 V of the test below.)
    vcc = b.at("vcc", t_warn)
    assert vcc == pytest.approx(min(70.0 - 0.03 - 1.39, 67.8), abs=0.15)
    # The time is that of the formula on the voltage the part has: the charge of the formula's current over the
    # simulated VCC - OUT is what takes 330 pF to 1.25 V ...
    w = (b.t >= t_reg) & (b.t <= t_warn)
    seen = (b.v("vcc") - b.v("out"))[w]
    charge = float(np.trapezoid([part.timer_current("ov", v) for v in seen], b.t[w]))
    assert charge == pytest.approx(C_TMR * (1.25 - b.at("tmr", t_reg)), rel=0.03)
    # ... and longer than the formula gives for the settled voltage (77 us at 5.4 V; 0.78 ms with 3.3 nF), as it
    # was: 97 us (0.94 ms).  The reason is another one.  Then VCC came late, behind 2.2 kOhm x 100 nF = 0.22 ms.
    # Now VCC follows within 2.2 kOhm x 1 nF = 2.2 us, but the edge of 0.1 ms is as long as the timer, and the clamp
    # starts 39 us into it.
    settled = C_TMR * 1.25 / part.timer_current("ov", vcc - b.at("out", t_warn))
    assert settled == pytest.approx(77e-6, rel=0.03)
    assert 1.1 * settled < t_warn - t_reg < 1.3 * settled
    # tWARNING, 6.6 us (66 us with 3.3 nF), read on TMR itself; HGATE is released 0.2 us after TMR is at 1.35 V (two
    # states of the model at 0.1 us), which was within the 3 % of 66 us and is not within the 3 % of 6.6 us.
    t_1v25, t_1v35 = b.cross("tmr", 1.25, after=t_reg), b.cross(
        "tmr", 1.35, after=t_reg
    )
    assert t_1v35 - t_1v25 == pytest.approx(C_TMR * 0.1 / 5e-6, rel=0.03)
    assert abs(t_warn - t_1v25) < 0.1e-6 and 0.0 < t_off - t_1v35 < 0.3e-6


@h.needs_ngspice
def test_clamp_at_66v_lets_the_output_go_once_before_it_is_cut_off(tmp_path):
    """Was: one case of the test above ("regulating all the while"; the warning after 1.33 ms, the formula's 1.14 ms).

    With C14b's gate network that does not hold at 66 V with a load on the output.  The amplifier takes the gate to
    SOURCE as at 70 V, and the output capacitor coasts down on the load.  At 70 V the timer runs out meanwhile.  At
    66 V it needs 127 us and more, and the output is back under the clamp after 118 us: the amplifier lets go, the
    timer is discharged, and the gate has to come up from SOURCE on the 20 uA pull-up, 4.5 V in 0.75 ms.  The
    output sags 2.1 V under the clamp in that time.  Then the block regulates, with the load's current in the pass
    FET, and the timer runs out as the formula has it.  The design's notes have this case as the caller's: "a load
    that stays on through that time ... a caller has to take the load off when the block clamps".
    """
    b, t0 = clamp_step(tmp_path, 66.0)
    part = find(b.part)
    ups = [t for t in m.crossings(b.p, b.v("ovreg"), 0.5, rising=True) if t > t0]
    downs = [t for t in m.crossings(b.p, b.v("ovreg"), 0.5, rising=False) if t > t0]
    t_warn = b.cross("fl", 0.5, after=t0)
    t_off = b.cross("go", 0.5, rising=False, after=t0)
    assert len(ups) == 2 and ups[0] < downs[0] < ups[1] < t_warn < t_off < downs[1]
    assert b.vmax("out", t0, t_off) < V_CLAMP + 0.65  # 0.36 V over, 64 us into the edge
    # The first time: 118 us with FB over its threshold, the FET off for all but the first 13 us of it.
    assert downs[0] - ups[0] == pytest.approx(118e-6, rel=0.1)
    assert b.vmax(b.amps, ups[0] + 20e-6, downs[0]) < 1e-3
    w = (b.t >= ups[0]) & (b.t <= downs[0])
    seen = (b.v("vcc") - b.v("out"))[w]
    charge = float(np.trapezoid([part.timer_current("ov", v) for v in seen], b.t[w]))
    peak = b.vmax("tmr", ups[0], ups[1])
    assert charge == pytest.approx(C_TMR * (peak - b.at("tmr", ups[0])), rel=0.03)
    assert (
        peak == pytest.approx(1.07, abs=0.05) and peak < 1.25
    )  # V: no warning, no cut-off
    assert b.vmax("fl", t0, ups[1]) < 0.01
    # 2 uA take the timer back to zero: 330 pF x 1.07 V / 2 uA = 0.18 ms
    assert b.cross("tmr", 0.02, rising=False, after=downs[0]) - downs[
        0
    ] == pytest.approx(C_TMR * peak / 2e-6, rel=0.05)
    # The output meanwhile: on its capacitor from the time it passes the clamp voltage until the FET is back.
    t_free = b.cross("out", V_CLAMP, rising=False, after=ups[0])
    t_back = b.cross(b.amps, 0.6, after=downs[0])
    assert t_back - t_free == pytest.approx(0.75e-3, rel=0.1)
    low = b.vmin("out", downs[0], ups[1])
    assert low == pytest.approx(V_CLAMP - 0.6 / C_OUT * (t_back - t_free), abs=0.15)
    assert low == pytest.approx(V_CLAMP - 2.1, abs=0.15)
    # The second time the block regulates as it did before C14b: the output at the clamp, 0.6 A in the pass FET.
    assert b.vmin("ovreg", ups[1] + 20e-6, t_off) > 0.9
    assert b.at("out", t_warn) == pytest.approx(V_CLAMP, abs=0.02)
    assert b.at(b.amps, t_warn) == pytest.approx(V_CLAMP / 100.0, rel=0.02)
    # VCC is the input less the diode and the 2.2 kOhm: 64.54 V, 2.12 V over the output (2.7 V without the diode)
    vcc = b.at("vcc", t_warn)
    assert vcc == pytest.approx(66.0 - 0.03 - 1.39, abs=0.15)
    # The input has settled by now, so the time is the formula's for the settled voltage: 127 us (1.14 ms with 3.3 nF
    # at 2.7 V), 128 us simulated.  Before C14b the simulated time was 1.1 to 1.3 times the formula's.
    settled = C_TMR * 1.25 / part.timer_current("ov", vcc - b.at("out", t_warn))
    assert settled == pytest.approx(127e-6, rel=0.03)
    assert t_warn - ups[1] == pytest.approx(settled, rel=0.03)
    t_1v25, t_1v35 = b.cross("tmr", 1.25, after=ups[1]), b.cross(
        "tmr", 1.35, after=ups[1]
    )
    assert t_1v35 - t_1v25 == pytest.approx(C_TMR * 0.1 / 5e-6, rel=0.03)  # tWARNING
    # Off 1.12 ms after the edge began, in two pieces.  (Before C14b: 1.33 ms of clamp and 66 us of warning in one.)
    assert t_off - t0 == pytest.approx(1.12e-3, rel=0.1)


@h.needs_ngspice
@pytest.mark.parametrize(
    "corner, full, v_uv, delay, icc",
    [
        (None, 50.0, 1.25, 1.3e-6, 0.37e-3),
        (LO, 43.0, 1.22, 1.3e-6, 0.37e-3),
        (HI, 57.0, 1.28, 4e-6, 0.75e-3),
    ],
)
def test_current_limit_and_the_end_of_it_with_the_output_low(
    tmp_path, corner, full, v_uv, delay, icc
):
    """Was: test_current_limit_and_its_foldback, which read 25 A (18 A to 32 A) with the output under 1.7 V.

    The block does not get there any more.  UV watches the output, and an output under 2.96 V takes the gate away
    after tOFF,HGATE(UV): the folded-back limit (which test_ltc4364.py has on the part) is no state of this block.
    """
    # dVSNS = 50 mV (43 mV to 57 mV) across 1 mOhm with OUT above 2.2 V
    extra = [*load_switch("a", 30e-3, 0.2), *load_switch("b", 40e-3, 0.02)]
    b = Block(
        tmp_path,
        "PWL(0 0 1m 24)",
        corner=corner,
        c_gate=FAST,
        precharged=5.0,
        hold_timer=True,
        extra=extra,
    ).run(50e-3)
    assert b.at(b.amps, 39e-3) == pytest.approx(full, rel=0.01)
    assert b.at("out", 39e-3) == pytest.approx(
        full * 0.2, rel=0.02
    )  # above 2.2 V: 8.6 V to 11.4 V
    assert b.at("ocreg", 39e-3) > 0.99 and b.at("ocreg", 29e-3) < 0.01
    # 0.2 Ohm and 20 mOhm in parallel want the output under 1 V.  The switch takes 10 us to close; the UV pin is at
    # its threshold when the output is at 2.96 V, and HGATE is released 1.5, 1.7 and 3.8 us later (the table: 1.3 us
    # typical, 4 us at the most; the model has the delay as a time constant on a pin that is still falling).
    t_uv = b.cross("uv", v_uv, rising=False, after=40e-3)
    t_off = b.cross("go", 0.5, rising=False, after=40e-3)
    lag = (
        57.8e3 * 5e-12
    )  # the divider and the 5 pF the model has on the pin: 0.3 us, on an output at 0.27 V/us
    assert b.at("out", t_uv - lag) == pytest.approx(v_uv * 2.37, rel=0.01)
    assert 0.9 * delay < t_off - t_uv < 1.5 * delay
    assert (
        b.vmax(b.amps, 40e-3) < 1.1 * full
    )  # the limit holds until then: 3 % to 9 % over while the switch closes
    assert b.vmax(b.amps, t_off + 20e-6) < 1e-3 and b.vmax("out", t_off + 1e-3) < 0.01
    # Off, and no fault: the timer is held in this deck and FLT stays high.  The 15 kOhm go on feeding the load:
    # (24 V - 1 V) / 15 kOhm = 1.5 mA; with ICC (0.37 mA, 0.75 mA at the most) and the OV divider's 0.17 mA the
    # input carries 2.1 mA (2.5 mA).
    assert b.vmax("go", t_off + 20e-6) < 0.01 and b.vmax("fl", 40e-3) < 0.01
    assert b.at(b.input_amps, 49e-3) == pytest.approx(
        23.0 / R_PRE + icc + 24.0 / 142.8e3, rel=0.03
    )


@h.needs_ngspice
def test_block_does_not_start_into_a_load_that_holds_the_output_under_the_uv_threshold(
    tmp_path,
):
    """New with C14b: the gate is released when the 15 kOhm have the output at 3.08 V, and not before.

    The notes: what hangs on the output "may draw (VIN - 3.7V) / 15k less the dividers at the most while v_out is
    under 3V: 0.9mA at 18V".  By hand the limit is a load of 3.86 kOhm: 0.80 mA at 3.08 V, and the part's own OUT
    and SENSE pins take 0.095 mA.  (2 uF on the output in this deck, for the time it takes.)
    """
    assert precharge_time(18.0, load=3.8e3) is None
    assert precharge_time(18.0, load=3.9e3) is not None
    assert V_UV_ON / 3.86e3 + I_PINS == pytest.approx(0.9e-3, rel=0.02)
    # 3.0 kOhm, 1.0 mA at 3.08 V: the output comes to rest at 2.51 V, 1.06 V at UV, and the gate is never released
    b = Block(tmp_path, "PWL(0 0 1m 18)", c_gate=FAST, cout=2e-6, load=3.0e3).run(0.3)
    r = 1 / (1 / R_OUT + 1 / 3.0e3)
    rest = 17.0 * r / (R_PRE + r) - I_PINS * R_PRE * r / (R_PRE + r)
    assert b.at("out", 0.29) == pytest.approx(rest, abs=0.05)
    assert b.at("uv", 0.29) == pytest.approx(rest / 2.37, abs=0.02)
    assert b.vmax("go") < 0.01 and b.vmax(b.amps, 5e-3) < 1e-4
    assert b.at(b.input_amps, 0.29) == pytest.approx(
        (17.0 - rest) / R_PRE + 0.37e-3 + 18.0 / 142.8e3, rel=0.03
    )  # 1.45 mA, for as long as it lasts
    # 5.6 kOhm, 0.55 mA at 3.08 V: released after 11 ms, as by hand, and the output goes to the input
    b = Block(tmp_path / "starts", "PWL(0 0 1m 18)", c_gate=FAST, cout=2e-6, load=5.6e3)
    b.run(0.1)
    t_go = b.cross("go", 0.5)
    assert t_go == pytest.approx(precharge_time(18.0, cout=2e-6, load=5.6e3), rel=0.1)
    assert b.at("out", t_go) == pytest.approx(V_UV_ON, abs=0.03)
    assert b.at("out", 0.09) == pytest.approx(18.0 - 0.03, abs=0.02)


@h.needs_ngspice
def test_ideal_diode_holds_30mv_at_light_load_and_opens_on_reverse_voltage(tmp_path):
    # 1 A from 20 ms, 20 A from 30 ms; the input falls from 24 V to 20 V in 1 us at 40 ms
    extra = [*load_switch("a", 20e-3, 24.0), *load_switch("b", 30e-3, 1.2)]
    b = Block(
        tmp_path,
        "PWL(0 0 1m 24 40m 24 40.001m 20)",
        c_gate=FAST,
        precharged=5.0,
        extra=extra,
    ).run(42e-3, step=20e-6)
    drop = b.v("source") - b.v("sense")
    gate = b.v("dgate") - b.v("source")
    # dVSD: "the DGATE pin is actively driven to maintain 30mV across the MOSFET" while I x RDS(on) is less
    assert (
        b.at(drop, 29e-3) == pytest.approx(0.030, abs=0.002)
        and 3.0 < b.at(gate, 29e-3) < 6.0
    )
    # with more than 30 mV at full enhancement the gate is at its clamp: 20 A in RDS(on), 4.4 mOhm at the most
    assert 0.030 < b.at(drop, 39e-3) <= 20.0 * 4.4e-3 and b.at(gate, 39e-3) > 10.0
    # reverse: DGATE at SOURCE within 2 us of the edge (tOFF(DGATE) 0.35 us after -30 mV, then 130 mA into the gate)
    t0 = 40e-3
    assert b.at(gate, t0 + 2e-6) < 0.5
    w = (b.t >= t0) & (b.t <= t0 + 20e-6)
    back = np.minimum(b.amps[w], 0.0)
    assert -float(np.trapezoid(back, b.t[w])) < 30e-6  # C taken back out of the 200 uF
    assert (
        b.vmax(b.amps, t0 + 2e-6, t0 + 15e-6) < 0.01
    )  # open: the load has the output capacitor to itself,
    assert b.at("out", t0 + 12e-6) == pytest.approx(
        b.at("out", t0 + 2e-6) - 19.5 * 10e-6 / C_OUT, abs=0.1
    )  # 1 V
    # until the output is down at the input, where the FET's body diode takes over and the gate comes up again
    assert b.at(b.amps, t0 + 1e-3) == pytest.approx(
        b.at("out", t0 + 1e-3) / 1.143, rel=0.02
    )
    assert 0.3 < b.at(drop, t0 + 1e-3) < 1.0 and b.at("rev", t0 + 1e-3) < 0.01


@h.needs_ngspice
def test_ov_holds_the_start_off_until_the_input_is_under_its_release_voltage(tmp_path):
    # OV: 1.25 V x (1 + 140k / 2.8k) = 63.75 V rising, 12 mV less at the pin to release: 63.14 V
    # "if the OV pin voltage is higher than its 1.25V threshold before the 100us internal power-on-reset expires":
    # the input is there within 10 us, as on a plug
    b = Block(
        tmp_path,
        "PWL(0 0 10u 64.5 10m 64.5 30m 62.5)",
        c_gate=FAST,
        load=1000.0,
        precharged=5.0,
    ).run(40e-3, step=20e-6)
    assert b.vmax("go", 0.0, 10e-3) < 0.01
    # Was: "vmax(out) < 0.1": a block that was off had nothing on its output.  Now the 15 kOhm feed the output
    # whatever the part does.  In this deck the capacitor starts at 5 V and the 1 kOhm take it toward
    # 63.5 V x 989 / 15989 - 95 uA x 928 Ohm = 3.84 V with 928 Ohm x 200 uF = 0.19 s: 4.94 V after 10 ms.  With
    # nothing on the output it would rise toward 85 % of the input (87.9k / 102.9k) with 2.6 s.
    assert b.vmax("out", 0.0, 10e-3) < 5.01
    r = 1 / (1 / R_PRE + 1 / R_OUT + 1 / 1000.0)
    rest = 63.5 * r / R_PRE - I_PINS * r
    assert b.at("out", 10e-3) == pytest.approx(
        rest + (5.0 - rest) * math.exp(-10e-3 / (r * C_OUT)), abs=0.02
    )
    t_on = b.cross("go", 0.5)
    assert b.at("mid", t_on) == pytest.approx(63.14, abs=0.05)
    assert b.at("ov", t_on) == pytest.approx(1.238, abs=0.001)
    assert b.at("out", 39e-3) > 60.0
    # under the threshold from the start: no hold-off (63.5 V is 1.245 V at the pin)
    b = Block(
        tmp_path / "under",
        "PWL(0 0 10u 63.5)",
        c_gate=FAST,
        load=1000.0,
        precharged=5.0,
    ).run(3e-3, step=10e-6)
    # VCC at 3.9 V after 2 us (1 nF behind the diode and 2.2 kOhm; 15 us with 100 nF), then the power-on reset:
    # 97 us with this step of 10 us, 103 us with a step of 1 us
    assert b.cross("vcc", 3.9) == pytest.approx(2e-6, abs=1e-6)
    assert b.cross("go", 0.5) == pytest.approx(2e-6 + 100e-6, abs=30e-6)
    # a slow input is past the power-on reset before it reaches the threshold: the part starts, and stays on
    b = Block(
        tmp_path / "slow",
        "PWL(0 0 1m 64.5)",
        c_gate=FAST,
        load=1000.0,
        precharged=5.0,
    ).run(3e-3, step=10e-6)
    assert (
        b.cross("go", 0.5) < 0.5e-3
        and b.at("ovhi", 2.9e-3) > 0.99
        and b.at("go", 2.9e-3) > 0.99
    )


# --- part two: the block as it is drawn, through four events --------------------------------------------------------------

# What hand arithmetic with the data sheet's formulas gives for this block: the figures of the design's own notes
# (the docstring of input_protection_60v_surge_stopper in circuits-py, stage C14b; the figures of its simulations
# are for 261 uF and the worst corner, these are for 200 uF and typical parts unless the test says otherwise).
HAND = {
    "v_uv_on": 3.08,  # V at the output: the gate is released above it
    "slew": 42.5,  # V/s: 20 uA into 470 nF
    "inrush": 8.5e-3,  # A into 200 uF (the notes: 11 mA into 261 uF)
    "to_threshold": 0.1,  # s the gate takes to the transistor's threshold
    "ramp": {18.0: 0.42, 48.0: 1.1, 60.0: 1.4},  # s after that
    "gates": 11.0,  # V above SOURCE, the gates with a load
    "soa_start": 0.07,  # of the pass FET's SOA at 60 degC, the worst corner
    "t_short": 2e-6,  # s the current-limit timer takes with 60 V across the block
    "t_open": (5e-6, 16e-6),  # s from a dead short to less than 1 A
    "soa_short": 0.58,  # the worst corner
    "i_short": (1.6e-3, 5e-3),  # A from the supply while the short lasts
    "t_follower": 4.7e-3,  # s: 10 kOhm x 470 nF
    "q_rev_vds": 60.0,  # V across the reverse-polarity FET with the input swapped at 60 V
    "q_diode_vds": 64.0,  # V across the ideal-diode FET; 78 V for a microsecond
    "dip": -18.0,  # V at VIN_MID and SOURCE for the microsecond the reverse-polarity FET's gate needs
    "charge_back": 0.6e-6,  # C taken back out of the output, at the most
    "t_diode_off": 0.35e-6,  # s after 30 mV of reverse voltage
    "v_clamp": 62.41,  # V
    "t_clamp": 0.08e-3,  # s the clamp lasts with the input at 70 V or more
    "t_cool": 12.5e-3,  # s
    "soa_clamp": 0.16,  # a step to the TVS's 103 V from 60 V, nothing on the output
}


def timer_charge(b, t_a, t_b, how="typ"):
    """Charge the fault timer's formulas put into TMR between two times, for the simulated VCC - OUT.

    The current limit's line weighted with the model's "current amplifier regulates", the clamp's line with its
    "voltage amplifier regulates" where the current amplifier does not: the current limit has the timer when both do.
    """
    part = find(b.part)
    w = (b.t >= t_a) & (b.t <= t_b)
    across = (b.v("vcc") - b.v("out"))[w]
    oc, ov = b.v("ocreg")[w], b.v("ovreg")[w]
    i_oc = np.array([part.timer_current("oc", v, how) for v in across])
    i_ov = np.array([part.timer_current("ov", v, how) for v in across])
    return float(np.trapezoid(oc * i_oc + (1 - oc) * ov * i_ov, b.t[w]))


def soft_start(path, volts):
    """Power applied in 1 ms to the block with 200 uF on its output and no load."""
    t_end = precharge_time(volts) + (volts + 12.0) / HAND["slew"] + 0.4
    return Block(path, f"PWL(0 0 1m {volts})").run(t_end, step=500e-6)


def start_numbers(b, volts, t_end=None):
    t_end = b.t[-1] if t_end is None else t_end
    t_go = b.cross("go", 0.5)
    t_fet = b.cross(b.amps, 1e-3)  # the pass FET takes over from the 15 kOhm
    t1, t2 = b.cross("out", 0.5 * volts), b.cross("out", 0.9 * volts)
    stress = b.stress(0.0, t_end)
    return {
        "t_go": t_go,
        "out_go": b.at("out", t_go),
        "uv_go": b.at("uv", t_go),
        "pre_input_amps": b.at(b.input_amps, 0.5 * t_go),
        "pre_out": b.at("out", 0.5 * t_go),
        "pre_shunt_amps": b.vmax(b.amps, 5e-3, t_go),
        "to_fet": t_fet - t_go,
        "out_fet": b.at("out", t_fet),
        "gate_fet": b.at("hgate", t_fet) - b.at("out", t_fet),
        "slew": 0.4 * volts / (t2 - t1),
        "ramp_out": m.average(b.p, b.v("out"), t1, t2),
        "ramp_mid": m.average(b.p, b.v("mid"), t1, t2),
        "shunt_amps": m.average(b.p, b.amps, t1, t2),
        "input_amps": m.average(b.p, b.input_amps, t1, t2),
        "ramp": b.cross("out", 0.98 * volts) - t_go,
        "t_up": b.cross("out", 0.98 * volts),
        "out": b.at("out", t_end),
        "hgate": b.at("hgate", t_end) - b.at("source", t_end),
        "dgate": b.at("dgate", t_end) - b.at("source", t_end),
        "diode_drop": b.at("source", t_end) - b.at("sense", t_end),
        "vcc_drop": b.at("mid", t_end) - b.at("vcc", t_end),
        "rev_gate": b.at("rev_gate", t_end) - b.at("vin", t_end),
        "slew_cap": b.at("slew", t_end) - b.at("hgate", t_end),
        "input_end": b.at(b.input_amps, t_end),
        "soa": max(stress.pulse, stress.dc),
        "energy": stress.energy,
    }


def short_60(path, gain=None, corner=None, after=0.27):
    """The output shorted to ground with 5 mOhm, with the output up at 60 V and the gates at rest."""
    extra = short_switch(T_EVENT)
    b = Block(path, "PWL(0 0 1m 60)", gain=gain, corner=corner, extra=extra)
    return b.run(T_EVENT + after)


def conducting(b, t0, t1, amps=1.0):
    """Start and end of the time the pass FET carries more than ``amps`` between two times."""
    w = np.where((b.t >= t0) & (b.t <= t1) & (b.amps > amps))[0]
    return (float(b.t[w[0]]), float(b.t[w[-1]])) if len(w) else (t0, t0)


def short_numbers(b):
    t0 = T_EVENT
    part = find(b.part)
    how = {"nom": "typ"}.get(b.deck.corner.params, b.deck.corner.params)
    t_1v25 = b.cross("tmr", 1.25, after=t0)
    t_lim = b.cross(
        "ocreg", 0.5, after=t0
    )  # the current amplifier regulates: the timer runs
    t_flt = b.cross("fl", 0.5, after=t0)
    t_off = b.cross("go", 0.5, rising=False, after=t0)
    t_uv = b.cross("out", V_UV_OFF, rising=False, after=t0)
    gate = b.v("hgate") - b.v("source")
    slew_0 = b.at("slew", t0 - 1e-4)
    t_last = min(t0 + 0.05, float(b.t[-1]))
    out = {
        "t_closed": conducting(b, t0, t0 + 1e-4, amps=5.0)[0] - t0,
        "t_lim": t_lim - t0,
        "t_flt": t_flt - t0,
        "t_off": t_off - t0,
        "t_uv": t_uv - t0,
        "tmr_lim": b.at("tmr", t_lim),
        "vcc_out": m.average(b.p, b.v("vcc") - b.v("out"), t_lim, t_flt),
        "out_lim": (b.vmin("out", t_lim, t_flt), b.vmax("out", t_lim, t_flt)),
        "charge": timer_charge(b, t0, t_1v25, how),
        "t_warning": b.cross("tmr", 1.35, after=t0) - t_1v25,
        "i_warning": part.timer_current(
            "oc", b.at("vcc", t_flt) - b.at("out", t_flt), how
        ),
        "t_open": conducting(b, t0, t_last)[1] - t0,
        "amps": {dt: b.at(b.amps, t0 + dt) for dt in (3e-6, 20e-6, 100e-6, 1e-3)},
        "peak": b.vmax(b.amps, t0, t_last),
        "gate_20us": b.at(gate, t0 + 20e-6),
        "gate_max": b.vmax(gate, t0, t_last),
        "vds_max": b.vmax(b.v("mid") - b.v("source"), t0, t_last),
        "slew_cap": {dt: b.at("slew", t0 + dt) for dt in (0.0, 1e-3, 3e-3)},
        "t_follower": b.cross("slew", slew_0 / math.e, rising=False, after=t0) - t0,
        "first": b.stress(t0 - 1e-4, t_last),
        "held": b.stress(t0 + 30e-6, t_last),
    }
    if b.t[-1] > t0 + 0.2:
        t_end = float(b.t[-1])
        downs = m.crossings(b.p, b.v("tmr"), 0.2, rising=False)
        out["retries"] = [
            t - t0 for t in m.crossings(b.p, b.v("go"), 0.5, rising=True) if t > t0
        ]
        out["cycles"] = len([t for t in downs if t > t_off])
        out["flt_released"] = b.cross("fl", 0.5, rising=False, after=t_flt) - t0
        out["out_max_after"] = b.vmax("out", t0 + 1e-3, t_end)
        out["input_amps"] = m.average(b.p, b.input_amps, t0 + 0.05, t_end)
        out["shunt_amps_max"] = b.vmax(b.amps, t0 + 1e-3, t_end)
        out["mid"] = b.at("mid", t_end)
    return out


def reversal_60(path):
    """The input goes from +60 V to -60 V in 10 us with the output charged and 50 mA drawn from it."""
    t0 = T_EVENT
    source = f"PWL(0 0 1m 60 {t0} 60 {t0 + 10e-6} -60)"
    extra = load_switch("load", t0 - 0.1, 1200.0)
    return Block(path, source, extra=extra).run(t0 + 0.15)


def reversal_numbers(b, t0=T_EVENT):
    w = b.t >= t0
    gate = b.v("dgate") - b.v("source")
    t_last = b.t[-1]
    t_gate = b.cross(
        gate, 0.5, rising=False, after=t0
    )  # None when the ideal diode was never on
    under = np.where(w & (b.v("mid") < -1.0))[0]
    return {
        "t_diode_off": None if t_gate is None else t_gate - t0,
        "charge_back": -float(np.trapezoid(np.minimum(b.amps[w], 0.0), b.t[w])),
        "out_1ms": b.at("out", t0 + 1e-3),
        "q_rev_vds": float((b.v("mid") - b.v("vin"))[w].max()),
        "q_diode_vds": float((b.v("sense") - b.v("source"))[w].max()),
        "q_pass_vds": float(np.abs(b.v("mid") - b.v("source"))[w].max()),
        "mid_min": b.vmin("mid", t0),
        "source_min": b.vmin("source", t0),
        "vcc_min": b.vmin("vcc", t0),
        "hgate_min": b.vmin("hgate", t0),
        "t_dip": float(b.t[under[-1]] - b.t[under[0]]) if len(under) else 0.0,
        "mid_held": b.at("mid", t0 + 50e-6),
        "t_unpowered": (b.cross("vcc", 3.7, rising=False, after=t0) or t_last) - t0,
        "vcc_before": b.at("vcc", t0 - 1e-4),
        "slew_cap": {dt: b.at("slew", t0 + dt) for dt in (0.0, 5e-3, 20e-3)},
        "mid_end": b.at("mid", t_last),
        "source_end": b.at("source", t_last),
        "vcc_end": b.at("vcc", t_last),
        "input_amps_end": b.at(b.input_amps, t_last),
        "rev_gate_end": b.at("rev_gate", t_last) - b.at("vin", t_last),
    }


def surge_100(path, load=16.2, length=50e-3, after=0.2):
    """The input steps from 60 V to 100 V behind 0.5 Ohm for ``length``; 3.7 A drawn from the output, or nothing."""
    t0 = T_EVENT
    source = f"PWL(0 0 1m 60 {t0} 60 {t0 + 10e-6} 100 {t0 + length} 100 {t0 + length + 1e-4} 60)"
    extra = load_switch("load", t0 - 0.1, load) if load else ()
    return Block(path, source, rs=0.5, extra=extra).run(t0 + after)


def surge_numbers(b, length=50e-3):
    t0 = T_EVENT
    t_lim = b.cross("ocreg", 0.5, after=t0)
    t_reg = b.cross("ovreg", 0.5, after=t0)
    t_flt = b.cross("fl", 0.5, after=t_reg)
    t_off = b.cross("go", 0.5, rising=False, after=t_reg)
    t_mid = 0.5 * (t_reg + t_flt)
    t_end = float(b.t[-1])
    start, end = conducting(b, t0, t0 + length, amps=0.1)
    tvs_amps = (
        b.input_amps - b.amps
    )  # less a milliampere into the dividers and the supply pin, and what the 15 kOhm carry
    restart = b.cross("go", 0.5, after=t_off)
    t_uv = b.cross("out", V_UV_OFF, rising=False, after=t_off)
    across = b.v("vcc") - b.v("out")
    ups = [t - t0 for t in m.crossings(b.p, b.v("go"), 0.5, rising=True) if t > t_off]
    downs = [
        t - t0
        for t in m.crossings(b.p, b.v("go"), 0.5, rising=False)
        if t > t_off + 1e-6
    ]
    return {
        "before": b.at("out", t0 - 1e-4),
        "amps_before": b.at(b.amps, t0 - 1e-4),
        "vin_max": b.vmax("vin", t0, t0 + length),
        "vin": b.at("vin", t0 + 0.5e-3),
        "vin_reg": b.at("vin", t_mid),  # while the clamp regulates
        "amps_reg": b.at(b.amps, t_mid),
        "amps_late": b.at(b.amps, t0 + 0.5e-3),
        "tvs_amps_reg": b.at(tvs_amps, t_mid),
        "tvs_amps": b.at(tvs_amps, t0 + 0.5e-3),
        "tvs_watts_reg": b.at(tvs_amps * b.v("vin"), t_mid),
        "tvs_watts": b.at(tvs_amps * b.v("vin"), t0 + 0.5e-3),
        "tvs_watts_late": b.at(tvs_amps * b.v("vin"), t0 + length - 1e-3),
        "tvs_joules": float(
            m.integral(
                b.p, np.maximum(tvs_amps, 0.0) * b.v("vin"), t0, t0 + length + 1e-3
            )
        ),
        "out_max": b.vmax("out", t0, t0 + 1e-3),
        "out_reg": b.at("out", t_mid),
        "t_lim": t_lim - t0,
        "t_reg": t_reg - t0,
        "peak_amps": b.vmax(b.amps, t0 + 3e-6, t_reg),
        "tmr_reg": b.at("tmr", t_reg),
        "charge": timer_charge(b, t0, b.cross("tmr", 1.25, after=t0)),
        "vcc_max": b.vmax("vcc", t0, t0 + length),
        "vcc_out": m.average(b.p, across, max(t_reg, t0 + 15e-6), t_flt),
        "t_flt": t_flt - t0,
        "t_off": t_off - t0,
        "t_clamp": t_off - t_reg,
        "t_open": end - t0,
        "out_off": b.at("out", t_off),
        "out_tau": b.at("out", t_off + 16.2 * C_OUT),
        "out_surge_end": b.at("out", t0 + length - 1e-3),
        "stress": b.stress(t0 - 1e-4, end + 1e-3),
        "vds_max": b.vmax(b.v("mid") - b.v("source"), t0, t0 + length),
        "restart": None if restart is None else restart - t0,
        "tmr_restart": None if restart is None else b.at("tmr", restart),
        "go_ups": ups,
        "go_downs": downs,
        "amps_after": b.vmax(b.amps, t_off + 1e-3, t_end),
        "t_uv": None if t_uv is None else t_uv - t0,
        "ov_high_until": b.cross("ovhi", 0.5, rising=False, after=t0) - t0,
        "flt_released": b.cross("fl", 0.5, rising=False, after=t_flt) - t0,
        "out_end": b.at("out", t_end),
        "input_end": b.at(b.input_amps, t_end),
        "go_end": b.at("go", t_end),
    }


@pytest.fixture(scope="module")
def start_18(tmp_path_factory):
    return soft_start(tmp_path_factory.mktemp("start18"), 18.0)


@pytest.fixture(scope="module")
def start_48(tmp_path_factory):
    return soft_start(tmp_path_factory.mktemp("start48"), 48.0)


@pytest.fixture(scope="module")
def short(tmp_path_factory):
    return short_60(tmp_path_factory.mktemp("short"))


@pytest.fixture(scope="module")
def short_gain_10(tmp_path_factory):
    return short_60(tmp_path_factory.mktemp("short10"), gain=10.0, after=6e-3)


@pytest.fixture(scope="module")
def short_hi(tmp_path_factory):
    return short_60(tmp_path_factory.mktemp("shorthi"), corner=HI, after=6e-3)


@pytest.fixture(scope="module")
def reversal(tmp_path_factory):
    return reversal_60(tmp_path_factory.mktemp("reversal"))


@pytest.fixture(scope="module")
def surge(tmp_path_factory):
    return surge_100(tmp_path_factory.mktemp("surge"))


@pytest.fixture(scope="module")
def surge_unloaded(tmp_path_factory):
    return surge_100(tmp_path_factory.mktemp("surge0"), load=None, after=0.07)


STARTS = ((18.0, "start_18"), (48.0, "start_48"), (60.0, "short"))


def starts(request):
    """The three starts: at 60 V the one before the short."""
    for volts, name in STARTS:
        b = request.getfixturevalue(name)
        yield volts, start_numbers(
            b, volts, T_EVENT - 1e-3 if name == "short" else None
        )


@h.needs_ngspice
def test_block_charges_the_output_through_15k_before_it_releases_the_gate(request):
    """New with C14b.  UV is on the output (137k / 100k), and D37 with 2 x 7.5 kOhm charges the output from VIN_MID.

    The notes: the gate is released with the output above 3.08 V; "0.9s at 18V, 0.2s at 60V into 261uF".
    """
    for volts, n in starts(request):
        assert n["out_go"] == pytest.approx(HAND["v_uv_on"], abs=0.01)
        assert n["uv_go"] == pytest.approx(1.30, abs=0.001)
        # 0.671 s, 0.212 s and 0.166 s after power-up; by hand 0.675 s, 0.211 s and 0.166 s
        assert n["t_go"] == pytest.approx(precharge_time(volts), rel=0.02)
        if volts in (
            18.0,
            60.0,
        ):  # the notes' figures, for their 261 uF: 0.88 s and 0.22 s
            notes = {18.0: 0.9, 60.0: 0.2}[volts]
            assert n["t_go"] * 261 / 200 == pytest.approx(notes, rel=0.1)
        # until then the pass FET is off and the input carries the 15 kOhm's current, ICC and the OV divider's:
        # 1.5 mA, 3.7 mA and 4.6 mA half-way
        assert n["pre_shunt_amps"] < 1e-4
        assert n["pre_input_amps"] == pytest.approx(
            (volts - 1.0 - n["pre_out"]) / R_PRE + 0.37e-3 + volts / 142.8e3, rel=0.03
        )


@h.needs_ngspice
def test_block_soft_start_at_18v_48v_and_60v(request):
    """20 uA into 470 nF: 42.5 V/s, 8.5 mA into 200 uF.  The simulation agrees; the ramp starts at the precharge."""
    for volts, n in starts(request):
        assert n["slew"] == pytest.approx(HAND["slew"], rel=0.01)
        assert C_OUT * n["slew"] == pytest.approx(HAND["inrush"], rel=0.01)
        # The gate starts from zero when it is released, and the output is at 3.08 V by then and still rising on the
        # 15 kOhm: the FET takes over at 3.7 V, 6.1 V and 7.4 V, 0.17 s, 0.22 s and 0.25 s after the release.  The
        # notes have 0.1 s here, the gate's way to the threshold alone.  (0.5 V: D33, between HGATE and the 470 nF.)
        assert n["gate_fet"] == pytest.approx(V_GS, abs=0.1)
        assert n["to_fet"] == pytest.approx(
            (n["out_fet"] + V_GS - 0.5) / HAND["slew"], rel=0.05
        )
        assert n["to_fet"] > 1.5 * HAND["to_threshold"]
        # Was: "ramp", from 0.1 V to 98 %, within 3 % of volts / 42.5 V/s and within 5 % of the notes' 0.42 s, 1.1 s
        # and 1.4 s.  The output does not start at zero any more.  From the release of the gate to 98 % it takes the
        # gate's way to the output's end value and the FET's 3.7 V: 0.51 s, 1.19 s and 1.47 s.  That is the notes' ramp
        # and their 0.1 s together: the output is where it would be had the ramp begun at zero.
        assert n["ramp"] == pytest.approx(
            (0.98 * volts + V_GS) / HAND["slew"], rel=0.03
        )
        assert n["ramp"] == pytest.approx(
            HAND["to_threshold"] + HAND["ramp"][volts], rel=0.05
        )
        # after power-up: 1.18 s, 1.41 s and 1.64 s
        assert n["t_up"] == pytest.approx(
            precharge_time(volts) + (0.98 * volts + V_GS) / HAND["slew"], rel=0.03
        )
        # Through the shunt: the capacitor's current, the two dividers' (87.9 kOhm) and the OUT pin's, less what the
        # 15 kOhm still carry past it (VIN_MID is a diode drop under the input until HGATE is above the input and
        # charges the gate of the reverse-polarity FET; 0.55 V in D37): 8.35 mA, 8.01 mA and 7.86 mA.
        # (Was: the capacitor's current and the FB divider's, 139.8 kOhm.)
        past = (n["ramp_mid"] - 0.55 - n["ramp_out"]) / R_PRE
        assert n["ramp_mid"] == pytest.approx(volts - 0.53, abs=0.05)
        assert n["shunt_amps"] == pytest.approx(
            C_OUT * n["slew"] + n["ramp_out"] / R_OUT + 40e-6 - past, rel=0.02
        )
        # From the input: that, the 15 kOhm's, the SENSE and SOURCE pins' 73 uA, ICC and the OV divider's: 9.23 mA,
        # 9.69 mA and 9.87 mA.  (Was: within 8 % of 9 mA, read from 20 % to 80 % of the ramp.  It is read from 50 % to
        # 90 % now, above where the FET takes over, and the output has the UV divider on it: 0.2 mA more at 45 V.)
        assert n["input_amps"] == pytest.approx(
            n["shunt_amps"] + past + 73e-6 + 0.37e-3 + n["ramp_mid"] / 142.8e3, rel=0.02
        )
        assert n["out"] == pytest.approx(volts - 0.031, abs=0.005)
        # ICC 370 to 400 uA in 2.2 kOhm and, since C14b, in D38 before it: 0.82 V + 0.57 V = 1.39 V (was 0.82 V)
        assert n["vcc_drop"] == pytest.approx(2.2e3 * 375e-6 + 0.57, rel=0.05)
        assert n["hgate"] == pytest.approx(
            HAND["gates"], abs=1.0
        )  # 11.7 V: 12 V less what the gate's loads take
        assert (
            10.0 < n["rev_gate"] < 12.5
        )  # the reverse-polarity FET is on, at its 12 V zener or just under it
        assert (
            -0.2 < n["slew_cap"] < 0.0
        )  # the 470 nF rest 0.1 V under HGATE: D33 at its leakage
        # 0.002, 0.016 and 0.023 at the typical 20 uA; the notes' 0.07 is for the worst corner and 261 uF.
        # (0.004, 0.03 and 0.05 before C14b, when the FET had the first volts of the output too.)
        assert n["soa"] < HAND["soa_start"]
        # Differs from the notes ("the gates then sit at about 11V"): without load the ideal diode regulates 30 mV
        # across its FET, and DGATE is where the FET has 30 mV at the current it carries: just above its threshold.
        # (The notes have it since C14b: "the ideal diode's gate rests near its threshold only without a load".)
        assert n["diode_drop"] == pytest.approx(0.030, abs=0.002)
        assert 3.0 < n["dgate"] < 4.5


@h.needs_ngspice
def test_block_dead_short_at_60v_runs_the_timer_out_as_the_formula_has_it(
    short, short_gain_10
):
    """10 uA + 3.36 uA/V x (VCC - OUT) into 330 pF up to 1.35 V: 2.2 us at 58 V (22 us with 3.3 nF).

    Simulated: the gate is released 4.1 us after the switch begins to close (24 us before C14b).  The timer is as
    the formula has it; what is not the timer was 2 us of 24 and is 1.5 us of 4.
    """
    part = find(short.part)
    assert C_TMR * 1.35 / part.timer_current("oc", 58.4) == pytest.approx(
        HAND["t_short"], rel=0.1
    )  # 2.17 us; the notes: "2us at 60V"
    for b in (short, short_gain_10):
        n = short_numbers(b)
        # Was: VCC - OUT 58.4 V, read 20 us after the short.  This timer is over before the short has the output
        # down: 200 uF behind 20 mOhm on a switch of 5 mOhm are 60 V x 5 / 25 = 12 V, falling with 25 mOhm x 200 uF
        # = 5 us, and the limit's 50 A in the two in parallel 0.2 V more: 11.0 V when the current amplifier takes
        # over and 6.6 V when the timer warns.  VCC is at 58.6 V.
        fall = 12.0 * math.exp(-(n["t_lim"] - n["t_closed"]) / 5e-6) + 0.2
        assert n["out_lim"][1] == pytest.approx(fall, abs=0.5)
        fall = 12.0 * math.exp(-(n["t_flt"] - n["t_closed"]) / 5e-6) + 0.2
        assert n["out_lim"][0] == pytest.approx(fall, abs=0.5)
        assert n["vcc_out"] == pytest.approx(49.2, abs=1.0)
        hand = C_TMR * 1.35 / part.timer_current("oc", n["vcc_out"])
        assert hand == pytest.approx(2.57e-6, rel=0.02)
        # The charge of the formula's current over the simulated VCC - OUT, while the model has the current amplifier
        # regulating, is what takes 330 pF to 1.25 V ...
        assert n["charge"] == pytest.approx(C_TMR * 1.25, rel=0.03)
        # ... and from there to 1.35 V it takes 0.19 us (1.6 us with 3.3 nF)
        assert n["t_warning"] == pytest.approx(C_TMR * 0.1 / n["i_warning"], rel=0.05)
        # Was: "hand < t_off < 1.15 x hand", from the closing of the switch: 24 us against 22 us.  From where the
        # current amplifier regulates to the release of the gate it is 3.0 us and 2.9 us against the formula's 2.6 us:
        # the amplifier's signal has a time constant of 0.7 us (tOFF,HGATE(OC), 0.5 us) and the timer's current comes
        # with it, and the two states behind the timer take 0.1 us each.  Those were 2 % of 22 us.
        assert hand < n["t_off"] - n["t_lim"] < 1.2 * hand
        assert 0.0 < n["t_off"] - n["t_flt"] - n["t_warning"] < 0.25e-6
        assert n["t_off"] == pytest.approx(4.2e-6, rel=0.05)  # 4.10 us and 4.28 us
    # the switch carries the limit's 50 A after 0.6 us, and the amplifier answers 0.5 us later (tOFF,HGATE(OC))
    n = short_numbers(short)
    assert n["t_closed"] == pytest.approx(0.6e-6, abs=0.05e-6)
    assert n["t_lim"] - n["t_closed"] == pytest.approx(0.5e-6, abs=0.05e-6)
    # Differs from the notes ("the output is under 2.96V at once, and UV takes the gate away"): with this output
    # capacitor the output is under 2.96 V after 7.7 us, when the timer has had the gate for 3.5 us.
    assert n["t_off"] < n["t_uv"] == pytest.approx(7.7e-6, rel=0.05)


@h.needs_ngspice
@pytest.mark.parametrize(
    "run, limit, t_open, joules, of_soa",
    [
        ("short", 50.0, 8.2e-6, 12.8e-3, 0.59),
        ("short_gain_10", 50.0, 8.4e-6, 13.1e-3, 0.54),
        ("short_hi", 57.0, 9.5e-6, 18.5e-3, 0.75),
    ],
)
def test_block_dead_short_is_over_within_microseconds(
    request, run, limit, t_open, joules, of_soa
):
    """Was: test_finding_the_gate_capacitor_keeps_the_pass_fet_in_current_limit_for_milliseconds_after_the_cut_off.

    That finding is what stage C14b removed.  The 470 nF sat on HGATE behind 1 kOhm then, charged to 71.7 V, and fed
    the gate against the 1 mA of the fault turn-off for 2.36 ms after the timer had run out: 50 A, then the
    folded-back 25 A, at 60 V; 3.6 J; more than ten times the SOA.  Now the capacitor is behind D33 and cannot feed
    the gate.  When the timer runs out the amplifier has the gate's own nanofarads at the threshold, and the FET
    carries less than 1 A 8 us after the short (the notes: 5 to 16 us).  Q37 empties the capacitor into ground,
    through 10 kOhm.  Typical parts, ten times the amplifiers' gain, and all of the part's parameters at their upper
    limits.
    """
    n = short_numbers(request.getfixturevalue(run))
    assert n["t_open"] == pytest.approx(t_open, rel=0.05)
    assert HAND["t_open"][0] < n["t_open"] < HAND["t_open"][1]
    assert n["amps"][3e-6] == pytest.approx(
        limit, rel=0.01
    )  # the limit while the timer runs
    assert n["amps"][20e-6] < 1e-3 and n["amps"][1e-3] < 1e-3
    assert n["gate_20us"] < 3.0 < V_GS  # V from gate to source: under the threshold
    # The capacitor: 71.6 V before, 58.2 V after 1 ms and 38.4 V after 3 ms, 1/e after 4.83 ms; by hand 10 kOhm x
    # 470 nF = 4.7 ms.  (Before C14b it was "still above the gate" after 1 ms, by 5 V, and that fed the gate.)
    for dt in (1e-3, 3e-3):
        left = n["slew_cap"][0.0] * math.exp(-dt / HAND["t_follower"])
        assert n["slew_cap"][dt] == pytest.approx(left, rel=0.03)
    assert n["t_follower"] == pytest.approx(HAND["t_follower"], rel=0.05)
    # The pass FET: 12.8 mJ, 13.1 mJ and 18.5 mJ.  The bound by hand is the limit at 60 V until the FET is open:
    # 60 V x 50 A x 8.2 us = 25 mJ; the output capacitor holds up 6 V to 11 V of it while the timer runs, and the
    # current falls for the last 4 us.
    first = n["first"]
    assert first.energy == pytest.approx(joules, rel=0.05)
    assert 0.4 * 60.0 * limit * n["t_open"] < first.energy < 60.0 * limit * n["t_open"]
    assert n["held"].energy < 1e-4  # J after the first 30 us: 3.6 J before C14b
    assert first.pulse == pytest.approx(of_soa, rel=0.05)  # of the SOA limit at 60 degC
    assert n["vds_max"] < 61.0 and n["gate_max"] < 20.0  # V; 150 V and 20 V parts
    # The notes have 0.58 as the worst of their runs.  Differs: this deck reads that with typical parts (0.59) and
    # 0.75 with the part at its upper limits (57 A, and 2 us until the amplifier answers).  It is not the notes'
    # testbench: 200 uF behind 20 mOhm here, 261 uF of cans and ceramics there.
    if run == "short":
        assert first.pulse == pytest.approx(HAND["soa_short"], rel=0.05)
    if run == "short_hi":
        assert 1.2 * HAND["soa_short"] < first.pulse < 0.8


@h.needs_ngspice
def test_block_does_not_retry_into_the_short(short):
    """Was: test_finding_each_retry_into_the_short_is_a_slow_ramp_to_the_folded_back_limit.

    Then the block tried again every 0.25 s (0.125 s of cool-down and the gate's way up from zero), and each try put
    12 J into the pass FET at the folded-back 25 A.  Now UV is on the output: an output under 2.96 V keeps the gate
    off, cool-down or not.  The notes: "No retry while the short lasts: the output stays under 3V, the gate stays
    off, the supply delivers 1.6 to 5mA".
    """
    n = short_numbers(short)
    assert (
        n["retries"] == []
    )  # in the 0.27 s after the short: twenty times the cool-down
    # the cool-down itself: 32 cycles of the timer, 63 x 330 pF x 1.2 V / 2 uA = 12.5 ms (125 ms with 3.3 nF)
    assert T_COOL == pytest.approx(HAND["t_cool"], rel=0.01)
    assert n["cycles"] == 32
    assert n["flt_released"] - n["t_off"] == pytest.approx(T_COOL, rel=0.01)
    assert n["out_max_after"] < 0.01 and n["shunt_amps_max"] < 1e-3
    # what the supply delivers: 59 V in the 15 kOhm (0.12 W in each half), ICC and the OV divider's: 4.7 mA
    hand = 59.0 / R_PRE + 0.37e-3 + 60.0 / 142.8e3
    assert n["input_amps"] == pytest.approx(hand, rel=0.02)
    assert HAND["i_short"][0] < n["input_amps"] < HAND["i_short"][1]
    assert n["mid"] == pytest.approx(
        60.0, abs=0.01
    )  # the reverse-polarity FET stays on: its gate keeps its charge


@h.needs_ngspice
def test_block_reversed_input_with_the_output_charged(reversal):
    """The input goes from +60 V to -60 V in 10 us behind 50 mOhm, 50 mA drawn from the charged output."""
    n = reversal_numbers(reversal)
    # As the notes have it: the ideal diode opens within microseconds and the output keeps its charge.
    assert (
        n["t_diode_off"] < 2e-6
    )  # 0.67 us after the edge starts: 30 mV of reverse voltage and 0.35 us
    # C taken back out of the output: 1.0 uC of 12 mC (4 uC before C14b; the notes: 0.1 to 0.6 uC in their runs)
    assert HAND["charge_back"] < n["charge_back"] < 2e-6
    assert n["out_1ms"] == pytest.approx(
        60.0 - 0.03 - 0.05 * 1e-3 / C_OUT, abs=0.05
    )  # only the load discharges it
    assert n["q_pass_vds"] < 1.0
    # Settled, the input stage is off and the block draws what its 47 kOhm takes: 60 V / 47 kOhm = 1.3 mA.
    assert n["input_amps_end"] == pytest.approx(-60.0 / 47e3, rel=0.05)
    assert (
        abs(n["rev_gate_end"]) < 0.1
    )  # the NPN holds the gate of the reverse-polarity FET at its source
    # Was: VIN_MID, SOURCE and VCC between -0.9 V (a diode drop, the bound of the notes then) and 0 V.  They are
    # within 10 mV of ground, as they were, but VIN_MID and VCC on the other side of it now: +0.9 mV and +0.03 mV.
    # The output is still charged, and D37 leaks 6 nA of it into VIN_MID, which has the OV divider's 142.8 kOhm to
    # ground.  SOURCE is at -5 mV.
    for name in ("mid_end", "source_end", "vcc_end"):
        assert abs(n[name]) < 0.01
    assert 0.0 < n["mid_end"] < 2e-3 and n["source_end"] < 0.0
    assert n["vcc_min"] > -0.3


@h.needs_ngspice
def test_block_reversal_leaves_the_reverse_polarity_fet_the_reversed_input_and_no_more(
    reversal,
):
    """Was: test_finding_reversal_with_the_output_charged_puts_twice_the_input_across_the_reverse_polarity_fet.

    That finding is gone with C14b.  Then the gate capacitor held HGATE up, and through the gate clamp SOURCE and
    VIN_MID, at 57.8 V, with the pass FET on and the part powered from its 100 nF for 45 ms: 118 V across the
    reverse-polarity FET.  Now the capacitor is behind D33, VCC has 1 nF behind D38 and the precharge path has D37.
    The notes: "`mid` follows the input down, and q_rev stands the reversed input alone".
    """
    n = reversal_numbers(reversal)
    assert (
        abs(n["mid_held"]) < 0.5
    )  # V at VIN_MID 50 us after the edge: -0.16 V (57.8 V)
    assert n["q_rev_vds"] == pytest.approx(HAND["q_rev_vds"], abs=1.0)  # 60.5 V (118 V)
    # the part is without supply once ICC has emptied the 1 nF: 1 nF x (58.6 V - 3.7 V) / 0.37 mA = 0.15 ms (45 ms)
    assert n["t_unpowered"] == pytest.approx(
        1e-9 * (n["vcc_before"] - 3.7) / 0.37e-3, rel=0.1
    )
    # While the input passes through zero the reverse-polarity FET is still on (the NPN has to discharge its gate)
    # and takes VIN_MID and SOURCE below ground with it: -6.5 V, under -1 V for 7 us.  It was -16.8 V before C14b:
    # the NPN has 1 nF across its 47 kOhm now (C335) and gets its base current from the edge.  The notes have -18 V
    # as the worst of their runs.
    assert -10.0 < n["mid_min"] < -3.0
    assert n["source_min"] == pytest.approx(n["mid_min"], abs=0.5)
    assert n["mid_min"] > HAND["dip"] and n["t_dip"] < 10e-6
    # the ideal-diode FET has the output on one side and that on the other: 66.4 V (76.8 V); the notes: 64 V
    assert n["q_diode_vds"] == pytest.approx(60.0 - n["source_min"], abs=0.5)
    assert n["q_diode_vds"] == pytest.approx(HAND["q_diode_vds"], abs=3.0)
    assert n["hgate_min"] > -1.5  # held by the diode from ground
    # and the 470 nF are emptied through Q37 into HGATE's diode to ground, with 4.7 ms: 25 V left after 5 ms
    left = n["slew_cap"][0.0] * math.exp(-5e-3 / HAND["t_follower"])
    assert n["slew_cap"][5e-3] == pytest.approx(left, rel=0.05)
    assert n["slew_cap"][20e-3] < 2.0


@h.needs_ngspice
def test_block_clamps_a_100v_step_behind_half_an_ohm(surge, surge_unloaded):
    """60 V to 100 V in 10 us behind 0.5 Ohm for 50 ms: with 3.7 A drawn from the output, and with nothing on it."""
    for b, drop in ((surge, 0.5 * 60.0 / 16.2), (surge_unloaded, 0.03)):
        n = surge_numbers(b)
        assert n["before"] == pytest.approx(60.0 - drop, abs=0.2)
        assert n["t_reg"] < 50e-6  # 17 us and 9 us
        assert n["out_max"] < V_CLAMP + 0.5  # 62.48 V and 62.50 V (62.64 V before C14b)
        assert n["out_reg"] == pytest.approx(
            HAND["v_clamp"], abs=0.2
        )  # 62.42 V and 62.43 V (62.50 V)
        assert 71.1 < n["vin_max"] < 103.0  # the TVS: 90.8 V
        assert n["ov_high_until"] == pytest.approx(50e-3, abs=0.5e-3)
        # Was: "restart - t_off == T_COOL", 125 ms, "the input is back at 60 V by then".  The cool-down is 12.5 ms
        # now and is over while the input is still above the OV threshold: FLT stays low and the gate stays off
        # until OV lets go, 50.09 ms after the step.
        assert n["t_off"] + T_COOL < 20e-3
        assert n["flt_released"] == pytest.approx(n["ov_high_until"], abs=0.1e-3)
    # With nothing on the output the clamp lasts as long as the formula has it for the 6.2 V the timer sees (the
    # next test): 77 us from an empty timer, 75 us from the 0.03 V the current limit left in it, 73 us simulated.
    # The notes: 0.08 ms.
    n = surge_numbers(surge_unloaded)
    part = find(surge_unloaded.part)
    i_tmr = part.timer_current("ov", n["vcc_out"])
    hand = C_TMR * ((1.25 - n["tmr_reg"]) / i_tmr + 0.1 / 5e-6)
    assert n["t_clamp"] == pytest.approx(hand, rel=0.05)
    assert n["t_clamp"] == pytest.approx(HAND["t_clamp"], rel=0.1)
    assert n["charge"] == pytest.approx(C_TMR * 1.25, rel=0.03)
    # The pass FET is off 31 us into the step, before the timer has run out: the output capacitor is at the clamp and
    # nothing draws from it.  3.9 mJ, 0.12 of the SOA (the notes: 0.16 for a step to 103 V).
    assert n["t_open"] < n["t_flt"]
    assert n["stress"].pulse == pytest.approx(0.12, rel=0.1)
    assert n["stress"].pulse < HAND["soa_clamp"]
    # The gate is released when OV lets go.  The output capacitor is still above the clamp then (below), so the
    # voltage amplifier holds the gate at SOURCE and the timer runs, with 2.2 uA (VCC is under the output) from the
    # 0.17 V the cool-down left: 0.17 ms.  Then the next cool-down, 12.5 ms.  The notes have that cycle for an
    # input above the clamp: "times out after 0.1 to 0.35ms, waits 12.5ms and tries again".
    ups, downs = n["go_ups"], n["go_downs"]
    assert n["restart"] == ups[0] == pytest.approx(n["ov_high_until"], abs=0.1e-3)
    hand = C_TMR * ((1.25 - n["tmr_restart"]) / 2.2e-6 + 0.1 / 5e-6)
    assert n["tmr_restart"] == pytest.approx(0.17, abs=0.03)
    assert downs[0] - ups[0] == pytest.approx(hand, rel=0.03)
    assert ups[1] - downs[0] == pytest.approx(T_COOL, rel=0.01)
    assert n["amps_after"] < 1e-3  # the pass FET carries nothing in all of this
    # Why the capacitor is above the clamp: the 15 kOhm charge the output whatever the part does.  With the input at
    # 90.8 V they carry 1.8 mA, the dividers and the pins take 0.8 mA: 5 V/s into 200 uF, 0.25 V in the 49 ms the
    # surge has left.  The clamp voltage does not bound the output of a block that is off while the input is more
    # than a sixth above it (87.9k / 102.9k: 74 V with nothing on the output).
    rate = ((n["vin"] - 1.05 - 62.55) / R_PRE - 62.55 / R_OUT - I_PINS) / C_OUT
    assert n["out_surge_end"] - n["out_off"] == pytest.approx(
        rate * (49e-3 - n["t_off"]), rel=0.1
    )
    assert n["out_surge_end"] > V_CLAMP + 0.25


@h.needs_ngspice
def test_block_is_off_50us_into_the_surge_and_stays_off_while_the_load_is_on(surge):
    """Was: test_finding_the_supply_zener_hides_the_surge_from_the_timer_and_the_turn_off_is_a_ramp.

    The first half of that finding stands: the timer's current follows VCC - OUT, and VCC is behind 2.2 kOhm with
    the 68 V zener: 68.7 V, not the input's 90.8 V.  The timer sees 6.1 V.  With 330 pF that is 78 us where it was
    0.77 ms.  The second half is gone: the 1 mA of the fault turn-off has the gate's own nanofarads to empty, where
    it had the 470 nF (2.1 V/ms; the load's current in the FET for 26 ms, 2.1 J, six times the SOA).

    Two things are new.  The clamp is shorter than the formula's time, because the current limit has used the timer
    before it.  And the block does not come back while the load is on.
    """
    n = surge_numbers(surge)
    part = find(surge.part)
    assert n["vcc_max"] == pytest.approx(68.7, abs=1.0)
    assert n["vcc_out"] == pytest.approx(n["vcc_max"] - n["out_reg"], abs=0.2)  # 6.1 V
    hand = C_TMR * (1.25 / part.timer_current("ov", n["vcc_out"]) + 0.1 / 5e-6)
    assert hand == pytest.approx(HAND["t_clamp"], rel=0.05)  # 78 us; the notes: 0.08 ms
    # Was: "t_clamp == hand" within 5 %, 0.80 ms against 0.77 ms.  With the load on, the output is at 58.1 V before
    # the step (3.6 A in the source's 0.5 Ohm), and the step charges 200 uF to the clamp at the current limit: 50 A,
    # 60 A at the peak, from 7 us to 17 us.  The timer runs at the current limit's rate meanwhile and is at 0.77 V
    # of its 1.25 V when the clamp takes over.  The clamp then lasts 30 us.  The formulas hold: the charge of their
    # currents, each while its amplifier regulates, is what takes 330 pF to 1.25 V.
    assert n["t_lim"] < n["t_reg"] and n["peak_amps"] == pytest.approx(60.0, rel=0.05)
    assert n["tmr_reg"] == pytest.approx(0.77, abs=0.05)
    assert n["charge"] == pytest.approx(C_TMR * 1.25, rel=0.03)
    assert n["t_clamp"] == pytest.approx(30e-6, rel=0.1)
    assert n["t_clamp"] < 0.45 * hand
    assert n["t_off"] == pytest.approx(48e-6, rel=0.1)
    # The turn-off: under 0.1 A 2 us after the gate is released (26 ms).  The output then falls with the load on its
    # capacitor, 16.2 Ohm x 200 uF = 3.2 ms (it followed the gate capacitor down with 2.1 V/ms).
    assert 0.0 < n["t_open"] - n["t_off"] < 5e-6
    assert n["out_tau"] == pytest.approx(n["out_off"] / math.e, rel=0.03)
    # The pass FET: 12 mJ (2.1 J), 0.12 of the SOA at 60 degC (6.0).  By hand it is less than the current limit at
    # the whole difference for the 50 us: 50 A x 28.4 V x 50 us = 71 mJ.  Then it has the surge across it: 90.8 V.
    assert n["stress"].energy == pytest.approx(12e-3, rel=0.15)
    assert n["stress"].energy < 50.0 * (n["vin_max"] - V_CLAMP) * n["t_open"]
    assert n["stress"].pulse == pytest.approx(0.12, rel=0.15)
    assert n["vds_max"] == pytest.approx(n["vin_max"], abs=0.5)
    # The notes have a load that stays on through a clamp as NOT inside the SOA "from 18V upward ... up to five
    # times", and leave it to the caller's interlock.  This deck is one mild point of that: 3.7 A, from 60 V.
    #
    # No restart.  Was: back after the cool-down.  The load discharges the output under 2.96 V in 16.2 Ohm x 200 uF
    # x ln(62.4 / 2.96) = 9.9 ms, and on 15 kOhm it holds the output at 59 V x 16.2 / 15016 = 0.064 V: the gate is
    # not released, for the 0.15 s after the surge that the deck has and for as long as the load is there.  The
    # caller's interlock has to take the load off for the block to start again.
    assert n["restart"] is None and n["go_ups"] == [] and n["go_end"] < 0.01
    assert n["t_uv"] - n["t_off"] == pytest.approx(
        16.2 * C_OUT * math.log(n["out_off"] / V_UV_OFF), rel=0.03
    )
    assert n["out_end"] == pytest.approx(59.0 * 16.2 / (R_PRE + 16.2), abs=0.005)
    assert n["input_end"] == pytest.approx(
        59.0 / R_PRE + 0.37e-3 + 60.0 / 142.8e3, rel=0.02
    )  # 4.7 mA, as into a short


@h.needs_ngspice
def test_finding_a_100v_source_keeps_the_tvs_in_breakdown_for_as_long_as_it_lasts(
    surge,
):
    """The TVS breaks down at 71.1 to 78.6 V, under the 100 V of the source: it carries (100 V - 90 V) / 0.5 Ohm.

    Its rating is 3 kW for 10/1000 us and about 1 kW for 10 ms (Littelfuse SMDJ series, Fig. 2, read by eye).  The
    model has no self-heating, so the voltage it holds is that of a cold junction.
    """
    n = surge_numbers(surge)
    # Was: 89.6 V at the TVS 0.5 ms into the step, with the block still on (it was, for 0.8 ms) and 3.9 A through
    # it: 17 A and 1520 W in the TVS, 1670 W after the block had gone.  The block is on for 48 us now.  While it
    # clamps: 89.0 V, 5.7 A through the block (the load's 3.9 A and what the output capacitor still takes behind
    # its 20 mOhm), 16 A and 1450 W in the TVS.
    assert n["vin_reg"] == pytest.approx(89.0, abs=1.5)
    assert n["amps_reg"] > n["out_reg"] / 16.2
    assert n["tvs_amps_reg"] == pytest.approx(
        (100.0 - n["vin_reg"]) / 0.5 - n["amps_reg"], rel=0.02
    )
    assert n["tvs_watts_reg"] == pytest.approx(1450.0, rel=0.1)
    # 0.5 ms into the step the block is off and the TVS has the load's share too: 90.8 V, 18.4 A, 1670 W, to the end
    assert n["vin"] == pytest.approx(90.8, abs=1.5) and abs(n["amps_late"]) < 1e-3
    assert n["tvs_amps"] == pytest.approx((100.0 - n["vin"]) / 0.5, rel=0.02)
    assert n["tvs_watts"] == pytest.approx(1670.0, rel=0.1)
    assert n["tvs_watts_late"] == pytest.approx(1670.0, rel=0.1)
    assert n["tvs_joules"] == pytest.approx(
        n["tvs_watts_late"] * 50e-3, rel=0.05
    )  # 84 J (82 J)
    rated = dict(smdj36ca.RATINGS["p_pp_curve"])  # the curve of the series
    assert (
        n["tvs_watts"] > rated[10e-3]
    )  # more than the curve allows for a fifth of the time
