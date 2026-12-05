"""The LTC4364-2 in a surge stopper for an 18 V to 60 V input (``boards.SURGE_STOPPER``).

Part one: one behaviour of the part in its circuit per deck, against the
data sheet's figure.  These decks have a gate capacitor of 4.7 nF where the
block has 470 nF, so the output is up after 15 ms instead of 1.4 s.

Part two: the block as it is drawn, through four events: a start into
200 uF at 18 V, 48 V and 60 V, a dead short at the output at 60 V, the
input reversed with the output charged, and a step to 100 V behind 0.5 Ohm.
Each number is the model's.  Beside it stands what hand arithmetic with the
data sheet's formulas gives for the same block (the figures a designer
writes next to the schematic); where the two disagree, the test holds the
simulated number and says how far apart they are.
"""

from __future__ import annotations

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
C_TMR = 3.3e-9
C_GATE = 470e-9
C_OUT = 200e-6
R_SENSE = 1e-3
V_CLAMP = 1.25 * (1 + 137 / 2.8)  # 62.41 V
T_COOL = 63 * C_TMR * 1.2 / 2e-6  # 124.7 ms
NETS = {
    "vin": "VIN",
    "mid": "VIN_MID",
    "out": "VIN_PROT",
    "source": "/input_protection/SOURCE",
    "sense": "/input_protection/SENSE",
    "hgate": "/input_protection/HGATE",
    "dgate": "/input_protection/DGATE",
    "slew": "/input_protection/GATE_SLEW",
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
    """The block on a source ``source`` behind ``rs``, with ``cout`` (20 mOhm in series) and ``load`` on its output."""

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
            deck.add(
                f"Ctb_out {self.node['out']} tb_esr {cout:.6g}", "Rtb_esr tb_esr 0 20m"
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
        """Current through the shunt: through the ideal-diode FET and, with the output capacitor idle, the pass FET."""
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
    """A switch from the output to ground that closes at ``t0``."""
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


# --- part one: one behaviour per deck -------------------------------------------------------------------------------------


@h.needs_ngspice
@pytest.mark.parametrize("corner, amps", [(LO, 10e-6), (HI, 30e-6)])
def test_soft_start_slew_follows_the_gate_pull_up_current(tmp_path, corner, amps):
    # dV/dt = IHGATE(UP) / C5: 21.3 V/s at 10 uA, 63.8 V/s at 30 uA (42.6 V/s typical: with the block's start below)
    b = Block(tmp_path, "PWL(0 0 1m 18)", corner=corner).run(
        18 * C_GATE / amps + 0.3, step=500e-6
    )
    t1, t2 = b.cross("out", 4.0), b.cross("out", 14.0)
    assert 10.0 / (t2 - t1) == pytest.approx(amps / C_GATE, rel=0.02)
    # and the current into the output capacitor is that slope times 200 uF
    assert m.average(b.p, b.amps, t1, t2) == pytest.approx(
        C_OUT * amps / C_GATE, rel=0.05
    )


@h.needs_ngspice
@pytest.mark.parametrize(
    "corner, v_fb, i_fb", [(None, 1.25, 0.0), (LO, 1.22, -1e-6), (HI, 1.28, 1e-6)]
)
def test_output_is_held_where_fb_is_at_its_threshold(tmp_path, corner, v_fb, i_fb):
    # VREG = VFB x (1 + 137k / 2.8k) + IFB x 137k: 62.41 V typical, 60.78 V and 64.05 V at the limits of VFB and IFB
    b = Block(
        tmp_path,
        "PWL(0 0 1m 60 40m 60 41m 70)",
        corner=corner,
        c_gate=FAST,
        load=100.0,
        hold_timer=True,
    )
    b.run(60e-3)
    assert b.at("out", 39e-3) == pytest.approx(
        60.0 - 0.6 * 0.05, abs=0.1
    )  # at 60 V the block is a closed switch
    expected = v_fb * (1 + 137 / 2.8) + i_fb * 137e3
    assert (
        b.vmax("out", 41e-3) < expected + 0.5
    )  # no overshoot to speak of on a 10 V/ms edge
    assert b.at("out", 59e-3) == pytest.approx(expected, abs=0.05)
    assert b.at("fb", 59e-3) == pytest.approx(v_fb, abs=1e-3)
    assert b.vmax("out", 50e-3) - b.vmin("out", 50e-3) < 0.02  # and it stands still
    # the pass FET takes the difference, the ideal-diode FET stays on
    assert b.at("mid", 59e-3) - b.at("source", 59e-3) == pytest.approx(
        70.0 - 0.031 - expected, abs=0.2
    )
    assert b.at("source", 59e-3) - b.at("sense", 59e-3) < 0.05


@h.needs_ngspice
@pytest.mark.parametrize("volts", [66.0, 70.0])
def test_clamp_is_cut_off_after_the_time_the_voltage_at_vcc_sets(tmp_path, volts):
    # ITMR = 2.2 uA + 47.8 uA x (VCC - OUT - 0.5 V) / 74.5 V up to 1.25 V, then 5 uA up to 1.35 V.  "VCC - OUT" is
    # not the input's excess over the clamp: VCC is behind 2.2 kOhm (0.8 V at 370 uA), follows a step with
    # 2.2 kOhm x 100 nF = 0.22 ms, and is held by the 68 V zener, which takes its first milliampere at 67.8 V.
    # (The block as it is: with its 470 nF behind 1 kOhm the gate has the charge to follow a step of the input.)
    t0 = 60.0 / 42.5 + 0.4
    b = Block(tmp_path, f"PWL(0 0 1m 60 {t0} 60 {t0 + 1e-4} {volts})", load=100.0).run(
        t0 + 3e-3
    )
    part = find(b.part)
    t_reg = b.cross("ovreg", 0.5, after=t0)
    t_warn = b.cross("fl", 0.5, after=t_reg)
    t_off = b.cross("go", 0.5, rising=False, after=t_reg)
    assert b.vmin("ovreg", t_reg + 20e-6, t_off) > 0.9  # regulating all the while
    # The amplifier has to take (71.7 V - 67.5 V) / 1 kOhm = 4.2 mA out of the gate capacitor to hold the gate.  At
    # the lowest transconductance the table allows (130 mA for 0.25 V at FB) that is 8 mV at FB, 0.4 V at the
    # output, less as the capacitor discharges.  The data sheet gives no gain: see the setting "<address>.gain".
    assert (
        b.vmax("out", t0, t_off) < V_CLAMP + 0.65
    )  # 0.51 V and 0.57 V over, 15 us and 9 us into the edge
    assert b.vmin("out", t_reg + 20e-6, t_off) > V_CLAMP
    assert b.at("out", t_off - 1e-5) < V_CLAMP + 0.15
    # What VCC comes to: the input less 0.83 V at 66 V, the zener's knee at 70 V.
    vcc = b.at("vcc", t_warn)
    assert vcc == pytest.approx(min(volts - 0.03 - 0.83, 67.8), abs=0.15)
    # The time is that of the formula on the voltage the part has: the charge of the formula's current over the
    # simulated VCC - OUT is what takes 3.3 nF to 1.25 V ...
    w = (b.t >= t_reg) & (b.t <= t_warn)
    seen = (b.v("vcc") - b.v("out"))[w]
    charge = float(np.trapezoid([part.timer_current("ov", v) for v in seen], b.t[w]))
    assert charge == pytest.approx(C_TMR * (1.25 - b.at("tmr", t_reg)), rel=0.03)
    # ... and longer than the formula gives for the settled voltage (1.14 ms at 2.7 V, 0.78 ms at 5.3 V), because
    # VCC arrives late: 1.33 ms and 0.94 ms.
    settled = C_TMR * 1.25 / part.timer_current("ov", vcc - b.at("out", t_warn))
    assert settled == pytest.approx({66.0: 1.14e-3, 70.0: 0.78e-3}[volts], rel=0.03)
    assert 1.1 * settled < t_warn - t_reg < 1.3 * settled
    assert t_off - t_warn == pytest.approx(
        C_TMR * 0.1 / 5e-6, rel=0.03
    )  # tWARNING, 66 us


@h.needs_ngspice
@pytest.mark.parametrize(
    "corner, full, folded", [(None, 50.0, 25.0), (LO, 43.0, 18.0), (HI, 57.0, 32.0)]
)
def test_current_limit_and_its_foldback(tmp_path, corner, full, folded):
    # dVSNS = 50 mV (43 mV to 57 mV) across 1 mOhm with OUT above 2.2 V, 25 mV (18 mV to 32 mV) with OUT under 1.7 V
    extra = [*load_switch("a", 30e-3, 0.2), *load_switch("b", 40e-3, 0.02)]
    b = Block(
        tmp_path,
        "PWL(0 0 1m 24)",
        corner=corner,
        c_gate=FAST,
        hold_timer=True,
        extra=extra,
    ).run(50e-3)
    assert b.at(b.amps, 39e-3) == pytest.approx(full, rel=0.01)
    assert b.at("out", 39e-3) == pytest.approx(
        full * 0.2, rel=0.02
    )  # above 2.2 V: 8.6 V to 11.4 V
    assert b.at(b.amps, 49e-3) == pytest.approx(folded, rel=0.01)
    assert b.at("out", 49e-3) < 1.0  # 0.2 Ohm and 20 mOhm in parallel: under 1.7 V
    assert b.at("ocreg", 39e-3) > 0.99 and b.at("ocreg", 29e-3) < 0.01


@h.needs_ngspice
def test_ideal_diode_holds_30mv_at_light_load_and_opens_on_reverse_voltage(tmp_path):
    # 1 A from 20 ms, 20 A from 30 ms; the input falls from 24 V to 20 V in 1 us at 40 ms
    extra = [*load_switch("a", 20e-3, 24.0), *load_switch("b", 30e-3, 1.2)]
    b = Block(
        tmp_path, "PWL(0 0 1m 24 40m 24 40.001m 20)", c_gate=FAST, extra=extra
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
        tmp_path, "PWL(0 0 10u 64.5 10m 64.5 30m 62.5)", c_gate=FAST, load=1000.0
    ).run(40e-3, step=20e-6)
    assert b.vmax("go", 0.0, 10e-3) < 0.01 and b.vmax("out", 0.0, 10e-3) < 0.1
    t_on = b.cross("go", 0.5)
    assert b.at("mid", t_on) == pytest.approx(63.14, abs=0.05)
    assert b.at("ov", t_on) == pytest.approx(1.238, abs=0.001)
    assert b.at("out", 39e-3) > 60.0
    # under the threshold from the start: no hold-off (63.5 V is 1.245 V at the pin)
    b = Block(tmp_path / "under", "PWL(0 0 10u 63.5)", c_gate=FAST, load=1000.0).run(
        3e-3, step=10e-6
    )
    assert b.cross("go", 0.5) == pytest.approx(
        15e-6 + 100e-6, abs=30e-6
    )  # VCC at 3.9 V, then the power-on reset
    # a slow input is past the power-on reset before it reaches the threshold: the part starts, and stays on
    b = Block(tmp_path / "slow", "PWL(0 0 1m 64.5)", c_gate=FAST, load=1000.0).run(
        3e-3, step=10e-6
    )
    assert (
        b.cross("go", 0.5) < 0.5e-3
        and b.at("ovhi", 2.9e-3) > 0.99
        and b.at("go", 2.9e-3) > 0.99
    )


# --- part two: the block as it is drawn, through four events --------------------------------------------------------------

T_EVENT = (
    60.0 / 42.5 + 0.4
)  # s after power-up at 60 V: the output is up and the gates are at rest

# What hand arithmetic with the data sheet's formulas gives for this block: the figures of the design's own notes.
HAND = {
    "slew": 42.5,  # V/s: 20 uA into 470 nF
    "inrush": 9e-3,  # A into 200 uF
    "ramp": {18.0: 0.42, 48.0: 1.1, 60.0: 1.4},  # s
    "gates": 11.0,  # V above SOURCE, both gates
    "soa_start": 0.10,  # of the pass FET's SOA at 60 degC: 60 V, 16 mA, DC
    "t_short": 22e-6,  # s from a dead short at 60 V to the cut-off
    "soa_short": 0.46,  # 60 V, 32 A, 22 us
    "retry": 0.12,  # s between retries
    "q_rev_vds": 60.0,  # V across the reverse-polarity FET with the input swapped at 60 V
    "q_diode_vds": 64.0,  # V across the ideal-diode FET
    "below_ground": -0.9,  # V at VIN_MID, SOURCE and VCC with the input swapped: a diode drop
    "t_diode_off": 0.35e-6,  # s after 30 mV of reverse voltage
    "v_clamp": 62.41,  # V
    "t_clamp": 0.22e-3,  # s the clamp lasts with 40 V across the block (input at the TVS's 103 V)
    "soa_clamp": 0.17,  # 103 V less the clamp, 3.7 A, 0.22 ms
}


def soft_start(path, volts):
    """Power applied in 1 ms to the block with 200 uF on its output and no load."""
    return Block(path, f"PWL(0 0 1m {volts})").run(volts / 42.5 + 0.4, step=500e-6)


def start_numbers(b, volts, t_end=None):
    t_end = b.t[-1] if t_end is None else t_end
    t1, t2 = b.cross("out", 0.2 * volts), b.cross("out", 0.8 * volts)
    stress = b.stress(0.0, t_end)
    return {
        "slew": 0.6 * volts / (t2 - t1),
        "cap_amps": m.average(b.p, b.amps, t1, t2),
        "input_amps": m.average(b.p, b.input_amps, t1, t2),
        "ramp": b.cross("out", 0.98 * volts) - b.cross("out", 0.1),
        "out": b.at("out", t_end),
        "hgate": b.at("hgate", t_end) - b.at("source", t_end),
        "dgate": b.at("dgate", t_end) - b.at("source", t_end),
        "diode_drop": b.at("source", t_end) - b.at("sense", t_end),
        "vcc_drop": b.at("mid", t_end) - b.at("vcc", t_end),
        "rev_gate": b.at("rev_gate", t_end) - b.at("vin", t_end),
        "soa": max(stress.pulse, stress.dc),
        "energy": stress.energy,
    }


def short_60(path, gain=None, after=0.27):
    """The output shorted to ground with 5 mOhm, 0.4 s after the output is up at 60 V."""
    return Block(path, "PWL(0 0 1m 60)", gain=gain, extra=short_switch(T_EVENT)).run(
        T_EVENT + after
    )


def conducting(b, t0, t1, amps=1.0):
    """Start and end of the time the pass FET carries more than ``amps`` between two times."""
    w = np.where((b.t >= t0) & (b.t <= t1) & (b.amps > amps))[0]
    return (float(b.t[w[0]]), float(b.t[w[-1]])) if len(w) else (t0, t0)


def short_numbers(b):
    t0 = T_EVENT
    out = {
        "t_flt": b.cross("fl", 0.5, after=t0) - t0,
        "t_off": b.cross("go", 0.5, rising=False, after=t0) - t0,
        "vcc_out": b.at("vcc", t0 + 20e-6) - b.at("out", t0 + 20e-6),
        "t_open": conducting(b, t0, t0 + 0.05)[1] - t0,
        "amps": {dt: b.at(b.amps, t0 + dt) for dt in (5e-6, 20e-6, 100e-6, 1e-3, 2e-3)},
        "hgate_1ms": b.at("hgate", t0 + 1e-3) - b.at("source", t0 + 1e-3),
        "slew_cap_1ms": b.at("slew", t0 + 1e-3),
        "first": b.stress(t0 - 1e-4, t0 + 0.05),
        "held": b.stress(
            t0 + 30e-6, t0 + 0.05
        ),  # after the timer has run out: what a cut-off at 24 us leaves out
    }
    if b.t[-1] > t0 + 0.2:
        out["restart"] = b.cross("go", 0.5, after=t0 + out["t_off"]) - t0
        again = b.cross("go", 0.5, rising=False, after=t0 + out["restart"])
        out["second_off"] = again - t0
        a, e = conducting(b, t0 + out["restart"], again + 0.01)
        out["second"] = b.stress(a - 1e-3, e + 1e-3)
        out["second_length"] = e - a
        out["second_peak"] = b.vmax(b.amps, a, e)
        out["second_vds"] = b.at("mid", e - 1e-4) - b.at("source", e - 1e-4)
    return out


def reversal_60(path):
    """The input goes from +60 V to -60 V in 10 us with the output charged and 50 mA drawn from it."""
    t0 = T_EVENT
    return Block(path, f"PWL(0 0 1m 60 {t0} 60 {t0 + 10e-6} -60)", load=1200.0).run(
        t0 + 0.15
    )


def reversal_numbers(b, t0=T_EVENT):
    w = b.t >= t0
    gate = b.v("dgate") - b.v("source")
    t_last = b.t[-1]
    t_gate = b.cross(
        gate, 0.5, rising=False, after=t0
    )  # None when the ideal diode was never on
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
        "mid_held": b.at("mid", t0 + 50e-6),
        "t_unpowered": (b.cross("vcc", 3.7, rising=False, after=t0) or t_last) - t0,
        "mid_end": b.at("mid", t_last),
        "source_end": b.at("source", t_last),
        "vcc_end": b.at("vcc", t_last),
        "input_amps_end": b.at(b.input_amps, t_last),
        "rev_gate_end": b.at("rev_gate", t_last) - b.at("vin", t_last),
    }


def surge_100(path, length=50e-3):
    """The input steps from 60 V to 100 V behind 0.5 Ohm for ``length``, with 3.7 A drawn from the output."""
    t0 = T_EVENT
    source = f"PWL(0 0 1m 60 {t0} 60 {t0 + 10e-6} 100 {t0 + length} 100 {t0 + length + 1e-4} 60)"
    return Block(path, source, load=16.2, rs=0.5).run(t0 + 0.2)


def surge_numbers(b, length=50e-3):
    t0 = T_EVENT
    t_reg = b.cross("ovreg", 0.5, after=t0)
    t_flt = b.cross("fl", 0.5, after=t_reg)
    t_off = b.cross("go", 0.5, rising=False, after=t_reg)
    start, end = conducting(b, t0, t0 + length, amps=0.1)
    tvs_amps = (
        b.input_amps - b.amps
    )  # less a milliampere into the dividers and the supply pin
    return {
        "before": b.at("out", t0 - 1e-4),
        "vin_max": b.vmax("vin", t0, t0 + length),
        "vin": b.at("vin", t0 + 0.5e-3),  # while the clamp regulates
        "load_amps": b.at(b.amps, t0 + 0.5e-3),
        "tvs_amps": b.at(tvs_amps, t0 + 0.5e-3),
        "tvs_watts": b.at(tvs_amps * b.v("vin"), t0 + 0.5e-3),
        "tvs_watts_late": b.at(tvs_amps * b.v("vin"), t0 + length - 1e-3),
        "tvs_joules": float(
            m.integral(
                b.p, np.maximum(tvs_amps, 0.0) * b.v("vin"), t0, t0 + length + 1e-3
            )
        ),
        "out_max": b.vmax("out", t0, t0 + length),
        "out_reg": b.at("out", t_reg + 0.5e-3),
        "t_reg": t_reg - t0,
        "vcc_max": b.vmax("vcc", t0, t0 + length),
        "vcc_out": m.average(b.p, b.v("vcc") - b.v("out"), t_reg + 0.3e-3, t_flt),
        "t_flt": t_flt - t0,
        "t_off": t_off - t0,
        "t_clamp": t_off - t_reg,
        "t_open": end - t0,
        "fall": (b.at("out", t_off + 2e-3) - b.at("out", t_off + 12e-3)) / 10e-3,
        "stress": b.stress(t0 - 1e-4, end + 1e-3),
        "restart": b.cross("go", 0.5, after=t_off) - t0,
        "ov_high_until": b.cross("ovhi", 0.5, rising=False, after=t0) - t0,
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
    return short_60(tmp_path_factory.mktemp("short10"), gain=10.0, after=4e-3)


@pytest.fixture(scope="module")
def reversal(tmp_path_factory):
    return reversal_60(tmp_path_factory.mktemp("reversal"))


@pytest.fixture(scope="module")
def surge(tmp_path_factory):
    return surge_100(tmp_path_factory.mktemp("surge"))


@h.needs_ngspice
def test_block_soft_start_at_18v_48v_and_60v(start_18, start_48, short):
    """20 uA into 470 nF: 42.5 V/s, 9 mA into 200 uF, 0.42 s / 1.1 s / 1.4 s.  The simulation agrees."""
    for volts, b, t_end in (
        (18.0, start_18, None),
        (48.0, start_48, None),
        (60.0, short, T_EVENT - 1e-3),
    ):
        n = start_numbers(b, volts, t_end)
        assert n["slew"] == pytest.approx(HAND["slew"], rel=0.01)
        assert n["ramp"] == pytest.approx(volts / HAND["slew"], rel=0.03)
        assert n["ramp"] == pytest.approx(HAND["ramp"][volts], rel=0.05)
        # through the shunt: the capacitor's current and the FB divider's (139.8 kOhm, at half the voltage on average)
        assert n["cap_amps"] == pytest.approx(
            C_OUT * n["slew"] + 0.5 * volts / 139.8e3, rel=0.02
        )
        assert n["input_amps"] == pytest.approx(
            HAND["inrush"], rel=0.08
        )  # with the dividers' and the part's own
        assert n["out"] == pytest.approx(volts - 0.031, abs=0.005)
        assert n["vcc_drop"] == pytest.approx(
            2.2e3 * 375e-6, rel=0.08
        )  # ICC 370 to 400 uA in 2.2 kOhm
        assert n["hgate"] == pytest.approx(
            HAND["gates"], abs=1.0
        )  # 11.7 V: 12 V less what the gate's loads take
        assert (
            10.0 < n["rev_gate"] < 12.5
        )  # the reverse-polarity FET is on, at its 12 V zener or just under it
        assert (
            n["soa"] < HAND["soa_start"]
        )  # 0.004, 0.03 and 0.05 at the typical 20 uA; 0.10 is for 30 uA and 230 uF
        # Differs from the notes ("both gates sit at about 11 V"): without load the ideal diode regulates 30 mV
        # across its FET, and DGATE is where the FET has 30 mV at the current it carries: just above its threshold.
        assert n["diode_drop"] == pytest.approx(0.030, abs=0.002)
        assert 3.0 < n["dgate"] < 4.5


@h.needs_ngspice
def test_block_dead_short_at_60v_runs_the_timer_out_as_the_formula_has_it(short):
    """10 uA + 3.36 uA/V x (VCC - OUT) into 3.3 nF up to 1.35 V: 22 us at 58 V.  The simulation agrees: 24 us."""
    n = short_numbers(short)
    assert n["vcc_out"] == pytest.approx(
        58.4, abs=1.0
    )  # 60 V less 0.8 V in the 2.2 kOhm and what the short leaves
    hand = C_TMR * 1.35 / find(short.part).timer_current("oc", n["vcc_out"])
    assert hand == pytest.approx(HAND["t_short"], rel=0.02)
    # Later than the formula by the time the output capacitor (20 mOhm) takes to let the output down, during which
    # VCC - OUT and with it the timer current are still rising, and by the 0.5 us of the current limit's delay.
    assert hand < n["t_off"] < 1.15 * hand
    assert n["t_flt"] == pytest.approx(
        n["t_off"] - C_TMR * 0.1 / 205e-6, abs=0.5e-6
    )  # FLT at 1.25 V


@h.needs_ngspice
def test_finding_the_gate_capacitor_keeps_the_pass_fet_in_current_limit_for_milliseconds_after_the_cut_off(
    short, short_gain_10
):
    """Differs from the notes ("a dead short at 60 V is cut after 22 us": 60 V, 32 A, 22 us, 0.46 of the SOA).

    The timer does run out after 24 us, but then HGATE is pulled down with 1 mA only (IHGATE(DN), fault
    turn-off), and the 470 nF gate capacitor, charged to 71.7 V, feeds the gate through its 1 kOhm.  The FET goes
    on conducting, at the current the current-limit amplifier allows, until the capacitor's current is under 1 mA:
    1 kOhm x 470 nF x ln(66.7 V / 1 V) = 2.0 ms.  This is the data sheet's warning (Limiting Inrush Current and
    HGATE Pin Compensation: the capacitor "slows down the turn-off time during fault conditions"; Figure 1 has
    6.8 nF behind 100 Ohm).  The model assumes the amplifiers keep working after the time-out, which the data sheet
    does not say; without them the FET would stay fully on while 1 mA discharges 470 nF: longer and unlimited.
    """
    part, facts = find(short.part), short.an.facts(short.part)
    for b, gain in ((short, 1.0), (short_gain_10, 10.0)):
        n = short_numbers(b)
        assert n["t_off"] == pytest.approx(HAND["t_short"], rel=0.12)
        assert n["t_open"] == pytest.approx(
            part.gate_release(facts, 60.0 + 11.7, 5.0), rel=0.3
        )  # 2.0 ms by hand
        assert 2.0e-3 < n["t_open"] < 2.7e-3  # 2.36 ms and 2.35 ms
        assert n["t_open"] > 80 * HAND["t_short"]
        # The amplifier sinks 65 mA at first.  At the lowest gain the table allows that takes 25 mV more than the
        # folded-back limit of 25 mV; at ten times that gain 2.5 mV.  Then the foldback's 25 A, falling at the end.
        assert n["amps"][20e-6] == pytest.approx(
            49.0 if gain == 1.0 else 27.4, rel=0.08
        )
        assert (
            n["amps"][1e-3] == pytest.approx(26.5, abs=2.0)
            and 15.0 < n["amps"][2e-3] < 25.0
        )
        assert (
            n["slew_cap_1ms"] > n["hgate_1ms"] + 5.0
        )  # the capacitor is still above the gate
        held = n["held"]
        assert held.energy == pytest.approx(
            3.6 if gain == 1.0 else 3.1, rel=0.1
        )  # J; 60 V x 32 A x 22 us = 0.04 J
        assert held.energy > 50 * 60.0 * 32.0 * HAND["t_short"]
        assert (
            held.pulse > 10.0 > HAND["soa_short"]
        )  # times the SOA limit at 60 degC, without the first 30 us


@h.needs_ngspice
def test_finding_each_retry_into_the_short_is_a_slow_ramp_to_the_folded_back_limit(
    short,
):
    """Differs from the notes ("then retried every 0.12 s").

    The cool-down is 0.125 s, as computed.  The retry then starts the gate from zero at 42.5 V/s: 0.1 s to the FET's
    threshold, and some 25 ms more in which the current rises with the gate voltage to the folded-back limit of
    25 A, with the whole input voltage across the FET.  The timer starts only when the limit is reached, and runs
    out 24 us later.  So a retry comes every 0.25 s, and each one puts some 12 J into the pass FET.  The model
    has no self-heating: the real FET would not complete this waveform.
    """
    n = short_numbers(short)
    assert n["restart"] - n["t_off"] == pytest.approx(T_COOL, rel=0.01)
    assert n["restart"] == pytest.approx(HAND["retry"], rel=0.05)
    period = n["second_off"] - n["t_off"]
    gate = short.at(
        "hgate", T_EVENT + n["second_off"] - 1e-4
    )  # the gate voltage for 25 A: 5.4 V
    assert period == pytest.approx(T_COOL + gate / HAND["slew"], rel=0.03)
    assert period == pytest.approx(0.253, rel=0.08) and period > 1.9 * HAND["retry"]
    assert n["second_peak"] == pytest.approx(25.0, rel=0.05)  # 25 mV in 1 mOhm
    assert n["second_vds"] == pytest.approx(58.5, abs=1.5)
    assert 10e-3 < n["second_length"] < 40e-3  # above 1 A for 20 ms
    assert n["second"].energy == pytest.approx(12.0, rel=0.25)
    assert n["second"].pulse > 10.0 and n["second"].dc > 10.0


@h.needs_ngspice
def test_block_reversed_input_with_the_output_charged(reversal):
    """The input goes from +60 V to -60 V in 10 us behind 50 mOhm, 50 mA drawn from the charged output."""
    n = reversal_numbers(reversal)
    # As the notes have it: the ideal diode opens within microseconds and the output keeps its charge.
    assert (
        n["t_diode_off"] < 2e-6
    )  # 0.85 us after the edge starts: 30 mV of reverse voltage and 0.35 us
    assert n["charge_back"] < 10e-6  # C taken back out of the output: 4 uC of 12 mC
    assert n["out_1ms"] == pytest.approx(
        60.0 - 0.03 - 0.05 * 1e-3 / C_OUT, abs=0.05
    )  # only the load discharges it
    assert n["q_pass_vds"] < 1.0
    # Settled, the input stage is off and the block draws what its 47 kOhm takes: 60 V / 47 kOhm = 1.3 mA.
    assert n["input_amps_end"] == pytest.approx(-60.0 / 47e3, rel=0.05)
    assert (
        abs(n["rev_gate_end"]) < 0.1
    )  # the NPN holds the gate of the reverse-polarity FET at its source
    # The notes have VIN_MID, SOURCE and VCC a diode drop below ground (-0.9 V).  That is the bound; with the
    # typical leakage of the FET the dividers hold the nodes within millivolts of ground.
    for name in ("mid_end", "source_end", "vcc_end"):
        assert HAND["below_ground"] < n[name] <= 0.0
    assert n["vcc_min"] > -0.3


@h.needs_ngspice
def test_finding_reversal_with_the_output_charged_puts_twice_the_input_across_the_reverse_polarity_fet(
    reversal,
):
    """Differs from the notes (60 V across the reverse-polarity FET, 64 V across the ideal-diode FET).

    Those figures are for a block that is off.  Swapped while it runs, the gate capacitor (470 nF at 71.7 V) holds
    HGATE up, and through the gate clamp SOURCE and VIN_MID, at 57.8 V, with the pass FET on and the part powered
    from VIN_MID for 45 ms.  The reverse-polarity FET then has the input's -60 V on one side and +57.8 V on the
    other.  Before that, the FET is still on while the input passes through zero (the NPN has to discharge its gate)
    and drags VIN_MID and SOURCE below ground for about a microsecond: how far depends on the edge, here 10 us.
    """
    n = reversal_numbers(reversal)
    assert n["mid_held"] == pytest.approx(
        71.7 - 12.0 - 1.9, abs=1.5
    )  # the capacitor less the clamp and 1 kOhm
    assert n["q_rev_vds"] == pytest.approx(60.0 + n["mid_held"], abs=1.0)
    assert n["q_rev_vds"] > 1.9 * HAND["q_rev_vds"]  # 118 V on a 150 V part
    assert 0.03 < n["t_unpowered"] < 0.06  # s until VCC is under 3.7 V
    assert -25.0 < n["mid_min"] < -10.0 and n["source_min"] == pytest.approx(
        n["mid_min"], abs=0.5
    )  # -16.8 V
    assert n["q_diode_vds"] == pytest.approx(
        60.0 - n["source_min"], abs=0.5
    )  # 76.8 V for a microsecond
    assert n["q_diode_vds"] > HAND["q_diode_vds"] + 10.0
    assert n["hgate_min"] > -1.5  # held by the diode from ground


@h.needs_ngspice
def test_block_clamps_a_100v_step_behind_half_an_ohm(surge):
    """60 V to 100 V in 10 us behind 0.5 Ohm for 50 ms, 3.7 A drawn from the output."""
    n = surge_numbers(surge)
    assert n["before"] == pytest.approx(60.0 - 0.5 * 60.0 / 16.2, abs=0.2)
    assert n["t_reg"] < 50e-6
    assert n["out_max"] < V_CLAMP + 0.5  # 62.64 V
    assert n["out_reg"] == pytest.approx(
        HAND["v_clamp"], abs=0.2
    )  # 62.50 V: 0.09 V over, the amplifier's error
    assert 71.1 < n["vin_max"] < 103.0  # the TVS: 90.8 V
    assert n["restart"] - n["t_off"] == pytest.approx(
        T_COOL, rel=0.01
    )  # the input is back at 60 V by then
    assert n["ov_high_until"] == pytest.approx(50e-3, abs=0.5e-3)


@h.needs_ngspice
def test_finding_the_supply_zener_hides_the_surge_from_the_timer_and_the_turn_off_is_a_ramp(
    surge,
):
    """Differs from the notes ("0.22 ms with 40 V (the TVS's clamp)"; clamp at 103 V, 3.7 A, 0.22 ms: 0.17 of the SOA).

    The timer's current follows VCC - OUT, and VCC is behind 2.2 kOhm with the 68 V zener: 68.7 V, not the input.
    The timer sees 6.2 V and runs for 0.8 ms.  Then HGATE is pulled down with 1 mA, which discharges the 470 nF
    gate capacitor at 2.1 V/ms: the output follows it down with the load's current in the FET, for 26 ms.
    """
    n = surge_numbers(surge)
    part = find(surge.part)
    assert n["vcc_max"] == pytest.approx(68.7, abs=1.0)
    assert n["vcc_out"] == pytest.approx(n["vcc_max"] - n["out_reg"], abs=0.2)  # 6.15 V
    hand = C_TMR * (1.25 / part.timer_current("ov", n["vcc_out"]) + 0.1 / 5e-6)
    assert n["t_clamp"] == pytest.approx(
        hand, rel=0.05
    )  # 0.77 ms by the formula at 6.15 V, 0.80 ms simulated
    assert n["t_clamp"] > 3.5 * HAND["t_clamp"]
    assert n["fall"] == pytest.approx(1e-3 / C_GATE, rel=0.03)  # V/s
    assert n["t_open"] == pytest.approx(26e-3, rel=0.15)
    assert n["stress"].energy == pytest.approx(2.1, rel=0.15)  # J
    assert (
        n["stress"].pulse > 3.0 > HAND["soa_clamp"]
    )  # 6.0 times the SOA limit at 60 degC


@h.needs_ngspice
def test_finding_a_100v_source_keeps_the_tvs_in_breakdown_for_as_long_as_it_lasts(
    surge,
):
    """The TVS breaks down at 71.1 to 78.6 V, under the 100 V of the source: it carries (100 V - 90 V) / 0.5 Ohm.

    Its rating is 3 kW for 10/1000 us and about 1 kW for 10 ms (Littelfuse SMDJ series, Fig. 2, read by eye).  The
    model has no self-heating, so the voltage it holds is that of a cold junction.
    """
    n = surge_numbers(surge)
    assert n["vin"] == pytest.approx(
        89.6, abs=1.5
    )  # V at the TVS, 0.5 ms into the step
    assert n["load_amps"] == pytest.approx(
        62.5 / 16.2, rel=0.03
    )  # through the block, which is still on
    assert n["tvs_amps"] == pytest.approx(
        (100.0 - n["vin"]) / 0.5 - n["load_amps"], rel=0.02
    )  # 17 A
    assert n["tvs_watts"] == pytest.approx(1520.0, rel=0.1)
    assert n["tvs_watts_late"] == pytest.approx(
        1670.0, rel=0.1
    )  # with the block off the TVS has the load's share too
    assert n["tvs_joules"] == pytest.approx(
        n["tvs_watts_late"] * 50e-3, rel=0.05
    )  # 82 J
    rated = dict(smdj36ca.RATINGS["p_pp_curve"])  # the curve of the series
    assert (
        n["tvs_watts"] > rated[10e-3]
    )  # more than the curve allows for a fifth of the time
