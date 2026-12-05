"""Analog Devices LTC4364-1 / LTC4364-2 surge stopper with ideal diode controller.

Pin data, configuration arithmetic and a behavioural SPICE model, all from
the data sheet (Rev. A, 02/22).  The two variants differ in one place: after
the cool-down the LTC4364-2 turns the pass FET on again, the LTC4364-1 stays
latched until UV or SHDN resets it.
"""

from __future__ import annotations

import math
from typing import Any

from ..netlist import Board, Part
from ..results import FAIL, INFO, MARGIN, PASS, STOPS, WARN, Result
from ..spice import blocks
from ..values import fmt
from . import _util as u
from .base import Fidelity, Param, PartModel, RailOut, register
from .pindata import ltc4364 as data

DOC = data.DOC
EC = data.EC
APP = f"{DOC}, Applications Information"

# What the data sheet does not state and the model has to assume.  Each is named in the fidelity notes.
VCC_ON, VCC_OFF = (
    3.9,
    3.7,
)  # V: no lock-out threshold is given, only "4 V to 80 V"; just under the minimum
SHDN_HYST = 0.1  # V: the SHDN threshold has no hysteresis figure
VA_HYST = 5e-3  # V at FB: the clamp counts as regulating from FB = VFB until FB is this far below it
IA_HYST = 2e-3  # V at SENSE - OUT: the same for the current limit
VA_STEP = 0.25  # V: FB above VFB at which the table gives IHGATE(DN) (FB = 1.5 V)
IA_STEP = 0.05  # V: SENSE - OUT above its limit at which the table gives IHGATE(DN) (100 mV against 50 mV)
TAPER = 1.0  # V: the gate pull-up current falls to zero over the last volt below the gate drive voltage
R_NEG = 100.0  # Ohm: the switch that shorts the gates to SOURCE while SOURCE is below ground
V_NEG = 0.3  # V: it closes between -0.3 V and -0.6 V on SOURCE
W_PIN = 0.2e-3  # V: width of the transition of the pin comparators (VCC, SHDN, UV, OV)
T_LOGIC = 0.1e-6  # s: time constant of the run and off states; the comparators in front of them carry the table's delays
CLEAR = 0.002  # logic level under which a state counts as cleared (see _sr)
C_PIN = 5e-12  # F: input capacitance of SHDN, UV, OV and FB, so that an open pin has a time constant

# Stated in the text without limits.
T_POR = 100e-6  # s: "the 100us internal power-on-reset" (Input Overvoltage Comparator)
T_SHDN_RESET = 200e-6  # s: "pulse the SHDN pin low for more than 200us" (Cool Down Period and Restart)
T_UV_RESET = 10e-6  # s: "pull the UV pin below 0.6V momentarily (>10us)"
CYCLES = 32  # arrivals at 0.15 V that end the cool-down
FOLD = (
    1.7,
    2.2,
)  # V at OUT: where the curve "Overcurrent Threshold vs OUT Voltage" leaves 25 mV and reaches 50 mV
R_GATE_ZENER = (
    150e3  # Ohm: block diagram, in series with the 12 V zener from each gate to SOURCE
)
# Typical resistance of the pins below ground, from the table's currents at -30 V and -15 V
R_BELOW = {
    "VCC": 3e6,
    "SOURCE": 15e3,
    "SENSE": 7.5e3,
    "OUT": 3.75e3,
    "UV": 100e3,
    "OV": 100e3,
    "SHDN": 30.0
    / (0.12e-3 - 3.3e-6),  # -0.12 mA at -30 V, of which 3.3 uA are the pull-up current
}

PARAMS = {
    # Supply and logic inputs
    "icc": Param.of(370e-6, 370e-6, 750e-6, f"{EC}: ICC 370 uA typ, 750 uA max"),
    "icc_shdn": Param.of(10e-6, 10e-6, 50e-6, f"{EC}: ICC(SHDN) 10 uA typ, 50 uA max"),
    "v_shdn": Param.of(0.5, 1.6, 2.2, f"{EC}: VSHDN"),
    "v_shdn_float": Param.of(2.3, 4.0, 6.5, f"{EC}: VSHDN(FLT)"),
    "i_shdn": Param.of(
        1e-6,
        3.3e-6,
        3.3e-6,
        f"{EC}: ISHDN -1 uA min, -3.3 uA typ at 0.5 V; no maximum, the typical value is the upper end",
    ),
    "uv_f": Param.of(1.22, 1.25, 1.28, f"{EC}: VUV, falling"),
    "uv_hyst": Param.of(25e-3, 50e-3, 80e-3, f"{EC}: VUV(HYST)"),
    "uv_rst": Param.of(0.5, 0.6, 0.7, f"{EC}: VUV(RST), LTC4364-1 only"),
    "ov_r": Param.of(1.22, 1.25, 1.28, f"{EC}: VOV, rising"),
    "ov_hyst": Param.of(
        12e-3, 12e-3, 12e-3, f"{EC}: VOV(HYST) 12 mV typ; no limits are given"
    ),
    # Surge stopper
    "v_fb": Param.of(1.22, 1.25, 1.28, f"{EC}: VFB"),
    "i_fb": Param.of(-1e-6, 0.0, 1e-6, f"{EC}: IFB 0 typ, +/-1 uA max"),
    "dv_sns": Param.of(
        43e-3,
        50e-3,
        57e-3,
        f"{EC}: dVSNS, OUT = 2.5 V to VCC, -40 to 125 degC (45 to 55 mV from 0 degC)",
    ),
    "dv_sns_low": Param.of(18e-3, 25e-3, 32e-3, f"{EC}: dVSNS, OUT = 0 V to 1.5 V"),
    "v_hgate": Param.of(10.0, 12.0, 16.0, f"{EC}: dVHGATE, VCC = 8 V to 80 V"),
    "v_hgate_4v": Param.of(
        5.0, 7.0, 9.0, f"{EC}: dVHGATE, VCC = 4 V", tracks="v_hgate"
    ),
    "i_hgate_up": Param.of(10e-6, 20e-6, 30e-6, f"{EC}: IHGATE(UP)"),
    "i_hgate_dn": Param.of(
        60e-3,
        130e-3,
        130e-3,
        f"{EC}: IHGATE(DN), overvoltage (FB = 1.5 V) and overcurrent (dVSNS = 100 mV): 60 mA min, 130 mA typ",
    ),
    "i_hgate_off": Param.of(
        0.4e-3,
        1e-3,
        1e-3,
        f"{EC}: IHGATE(DN), shutdown / fault turn-off: 0.4 mA min, 1 mA typ",
    ),
    "t_hgate_off_uv": Param.of(
        1.3e-6, 1.3e-6, 4e-6, f"{EC}: tOFF,HGATE(UV) 1.3 us typ, 4 us max"
    ),
    "t_hgate_off_ov": Param.of(
        0.25e-6, 0.25e-6, 1e-6, f"{EC}: tOFF,HGATE(OV) 0.25 us typ, 1 us max"
    ),
    "t_hgate_off_oc": Param.of(
        0.5e-6, 0.5e-6, 2e-6, f"{EC}: tOFF,HGATE(OC) 0.5 us typ, 2 us max"
    ),
    # Fault timer
    "i_tmr_ov_lo": Param.of(
        1.3e-6,
        2.2e-6,
        3e-6,
        f"{EC}: ITMR(UP), overvoltage, VCC - OUT = 0.5 V",
        tracks="i_tmr_ov_hi",
    ),
    "i_tmr_ov_hi": Param.of(
        40e-6, 50e-6, 60e-6, f"{EC}: ITMR(UP), overvoltage, VCC - OUT = 75 V"
    ),
    "i_tmr_oc_lo": Param.of(
        6e-6,
        10e-6,
        14e-6,
        f"{EC}: ITMR(UP), overcurrent, VCC - OUT = 0.5 V",
        tracks="i_tmr_oc_hi",
    ),
    "i_tmr_oc_hi": Param.of(
        210e-6, 260e-6, 310e-6, f"{EC}: ITMR(UP), overcurrent, VCC - OUT = 75 V"
    ),
    "i_tmr_warn": Param.of(3e-6, 5e-6, 7e-6, f"{EC}: ITMR(UP), warning"),
    "i_tmr_retry_up": Param.of(1.3e-6, 2e-6, 3e-6, f"{EC}: ITMR(UP), retry"),
    "i_tmr_retry_dn": Param.of(1.1e-6, 2e-6, 2.7e-6, f"{EC}: ITMR(DN), retry"),
    "i_tmr_shdn": Param.of(0.3e-3, 0.75e-3, 1.5e-3, f"{EC}: ITMR(DN), shutdown"),
    "v_tmr_f": Param.of(1.22, 1.25, 1.28, f"{EC}: VTMR(F)"),
    "v_tmr_g": Param.of(
        1.32, 1.35, 1.38, f"{EC}: VTMR(G); 75 / 100 / 125 mV above VTMR(F)", "v_tmr_f"
    ),
    "v_tmr_r": Param.of(0.125, 0.15, 0.175, f"{EC}: VTMR(R)"),
    # Ideal diode
    "v_dgate": Param.of(10.0, 12.0, 16.0, f"{EC}: dVDGATE, VCC = 8 V to 80 V"),
    "v_dgate_4v": Param.of(
        5.0, 8.5, 12.0, f"{EC}: dVDGATE, VCC = 4 V", tracks="v_dgate"
    ),
    "i_dgate_up": Param.of(5e-6, 10e-6, 15e-6, f"{EC}: IDGATE(UP), dVSD = 0.1 V"),
    "i_dgate_dn": Param.of(
        60e-3,
        130e-3,
        130e-3,
        f"{EC}: IDGATE(DN), dVSD = -0.2 V: 60 mA min, 130 mA typ",
    ),
    "i_dgate_off": Param.of(
        0.4e-3,
        1e-3,
        1e-3,
        f"{EC}: IDGATE(DN), shutdown / fault turn-off: 0.4 mA min, 1 mA typ",
    ),
    "dv_sd": Param.of(10e-3, 30e-3, 45e-3, f"{EC}: dVSD, VCC = SOURCE = 12 V"),
    "dv_sd_4v": Param.of(
        24e-3, 48e-3, 72e-3, f"{EC}: dVSD, VCC = SOURCE = 4 V", tracks="dv_sd"
    ),
    "v_rev": Param.of(
        30e-3,
        30e-3,
        30e-3,
        f'{DOC}, Operation: "If the reverse voltage exceeds -30mV"; block diagram, comparator FD; no limits are given',
    ),
    "t_dgate_off": Param.of(
        0.35e-6, 0.35e-6, 1.5e-6, f"{EC}: tOFF(DGATE) 0.35 us typ, 1.5 us max"
    ),
    # Status outputs and pin currents
    "dv_out_th": Param.of(0.4, 0.7, 1.0, f"{EC}: dVOUT(TH), VCC - OUT"),
    "v_out_rst": Param.of(1.4, 2.2, 3.0, f"{EC}: VOUT(RST)"),
    "r_od": Param.of(
        250.0,
        400.0,
        1200.0,
        f"{EC}: VOL of ENOUT and FLT, 0.1 V typ / 0.3 V max at 0.25 mA (0.5 V typ at 2 mA)",
    ),
    "i_out": Param.of(40e-6, 40e-6, 80e-6, f"{EC}: IOUT 40 uA typ, 80 uA max"),
    "i_sns": Param.of(55e-6, 55e-6, 110e-6, f"{EC}: ISNS 55 uA typ, 110 uA max"),
    "i_src": Param.of(18e-6, 18e-6, 40e-6, f"{EC}: ISRC 18 uA typ, 40 uA max"),
    "i_src_shdn": Param.of(
        32e-6, 32e-6, 90e-6, f"{EC}: ISRC in shutdown 32 uA typ, 90 uA max"
    ),
    "i_out_shdn": Param.of(
        12e-6, 12e-6, 40e-6, f"{EC}: ISNS + IOUT in shutdown 12 uA typ, 40 uA max"
    ),
}

FIDELITY = Fidelity(
    "behavioural",
    captures=(
        "enable: SHDN threshold with the internal pull-up to the 4 V float level, UV comparator with its hysteresis, the 100 us power-on reset, and the rule that OV high at start holds HGATE off while OV high later does not turn it off",
        "HGATE: 20 uA pull-up into the netlist's gate network (soft-start slew = pull-up current / gate capacitor), gate drive voltage 12 V above SOURCE (7 V at VCC = 4 V), 1 mA pull-down to SOURCE in under-voltage, shutdown and after a fault time-out",
        "output clamp: the voltage amplifier pulls HGATE towards SOURCE to hold FB at 1.25 V, with the 130 mA pull-down the table gives at FB = 1.5 V",
        "current limit: the current amplifier holds SENSE - OUT at 50 mV, folding back to 25 mV with OUT under 1.7 V, with the 130 mA pull-down the table gives at 100 mV",
        "fault timer: TMR charged while either amplifier regulates, with the over-voltage and over-current currents as straight lines in VCC - OUT through the table's points at 0.5 V and 75 V; FLT at 1.25 V; 5 uA from there in over-voltage; gate off at 1.35 V",
        "cool-down: 32 cycles of TMR between 0.15 V and 1.35 V at 2 uA, the OV check at the end; the LTC4364-2 retries, the LTC4364-1 stays off until UV has been under 0.6 V for 10 us or SHDN low for 200 us",
        "ideal diode: DGATE regulates SOURCE - SENSE at 30 mV (48 mV at VCC = 4 V) with the 10 uA pull-up, and is connected to SOURCE through the 130 mA pull-down 0.35 us after SENSE is 30 mV above SOURCE; DGATE follows HGATE off in every fault",
        "FLT and ENOUT open-drain outputs; supply and pin currents, their shutdown values and the pins' currents below ground",
        "every threshold, current and delay of the table as a corner parameter with its minimum and maximum",
        "the deck setting <address>.gain (default 1) multiplies the transconductance of the voltage and current amplifiers, to bracket a part with more gain than the least the table allows",
    ),
    omits=(
        "gain and bandwidth of the three amplifiers, which the data sheet does not give: each is a transconductance that reaches its table current at the table's test point (FB 0.25 V over, SENSE - OUT 50 mV over, SOURCE - SENSE at 0.1 V) and is enabled after the propagation delay; a real part with more gain holds its targets more closely while it sinks tens of mA",
        "what the amplifiers do after a fault time-out: the model keeps them working (the block diagram shows no gate between them and HGATE) beside the 1 mA turn-off, so a gate capacitor behind a resistor is discharged through that resistor",
        "how regulation is detected for the timer: the model starts the timer when FB reaches 1.25 V or SENSE - OUT its limit and stops it 5 mV (FB) or 2 mV (sense) below",
        "delays of the fault timer's comparators, which are not stated: FLT and the gate turn-off follow 1.25 V and 1.35 V at TMR by the model's logic alone, about 0.2 us; below 0.5 V of VCC - OUT the timer current is the table's value at 0.5 V",
        "the foldback between OUT = 1.5 V and 2.5 V: a straight line from 25 mV at 1.7 V to 50 mV at 2.2 V, after the typical curve",
        "the pin thresholds (VCC, SHDN, UV, OV, the UV reset of the LTC4364-1) change over 0.2 mV and take the table's delay as a time constant; the states behind them take 0.1 us",
        "fixed delays (100 us power-on reset, 200 us SHDN reset, 10 us UV reset) are resolved no finer than the transient's time step: a deck that turns on one of them needs a step of a tenth of it or less. The fault timer's thresholds do not depend on the step (the model shortens the step near them)",
        "the charge pump: its 620 kHz ripple, its start-up time and its current from VCC beyond ICC; gate current is available as soon as the part is enabled",
        "a supply lock-out: none is specified; the model works from 3.9 V and stops under 3.7 V",
        "hysteresis of SHDN (0.1 V assumed), limits of the OV hysteresis and of the -30 mV reverse threshold (typical values only), the strength of the DGATE regulation sink (the pull-up current is used), the level at which SOURCE below ground shorts the gates (-0.3 to -0.6 V, 100 Ohm assumed)",
        "what TMR does when a fault ends below 1.25 V (discharged with 2 uA, as stated for a fault that ends above 1.25 V)",
        "temperature: thresholds and currents are the 25 degC typical values or the limits over temperature, never a function of the deck's temperature; the part's own dissipation and the pass FET's heating are not simulated (the FET's SOA is assessed from the waveforms by boardsim.soa)",
        "behaviour beyond the absolute maximum ratings (the internal clamps of the pins, break-down)",
    ),
    figures=(
        "Electrical Characteristics",
        "Block Diagram",
        "Operation",
        "Applications Information: Fault Timer (figure 3), Cool Down Period and Restart (figure 4), Input Overvoltage Comparator, Limiting Inrush Current and HGATE Pin Compensation",
        "Typical Performance Characteristics: gate pull-up current vs VCC, gate drive vs gate current, overcurrent threshold vs OUT, ideal diode regulation voltage vs VCC",
    ),
)


def _lim(expr: str) -> str:
    """ngspice expression clipped to 0..1."""
    return f"min(max({expr}, 0), 1)"


def _sr(deck: Any, name: str, set_: str, reset: str, tau: float = 1e-6) -> None:
    """A set-reset state on a capacitor; reset wins.  ``set_`` and ``reset`` are true above 0.5.

    Like :func:`blocks.latch` the state has no feedback to itself: with
    neither input true it stays where it is, so every time step has one
    solution.  An input that depends on the state (a reset that ends once
    the state has changed) must therefore hold until the state is nearly
    there: see ``CLEAR``.
    """
    k = 1e-6 / tau
    deck.add(
        f"B{name} 0 {name} I = (({reset}) > 0.5 ? -v({name}) : ((({set_}) > 0.5) ? 1 - v({name}) : 0))*{k:.6g}",
        f"C{name} {name} 0 1u",
        f"R{name} {name} 0 1e12",
    )


def _watch(
    deck: Any, name: str, node: str, levels: tuple[float, ...], width: float = 20e-3
) -> None:
    """Make the simulator shorten its time step while ``node`` is near one of ``levels``.

    A straight ramp has no truncation error, so ngspice crosses a
    threshold on it with whatever step it has reached, and the event
    happens up to one step late (the fault timer's 1.35 V on a ramp of
    a millisecond, with a step of 100 us).  This capacitor sees a voltage
    that grows by e for every ``width`` the node comes closer to a level:
    its truncation error holds the step at a fraction of the time the ramp
    needs for ``width``.  It is driven by a source and connected to
    nothing else.
    """
    bumps = " + ".join(f"exp(-abs(v({node}) - {v:.6g})/{width:g})" for v in levels)
    deck.add(
        f"B{name} {name}_s 0 V = {bumps}",
        f"R{name} {name}_s {name} 1k",
        f"C{name} {name} 0 1n",
    )


def _gate_fets(board: Board, net: str) -> list[Part]:
    """FETs whose gate is on a net or behind one gate resistor from it."""
    out = list(u.partner(board, net, "G"))
    for _res, val, far in u.resistors(board, net):
        if val.nominal <= 1e3:
            out += [q for q in u.partner(board, far, "G") if q not in out]
    return out


def _zener_to(board: Board, an: Any, net: str, anode: str) -> tuple[Part, Any] | None:
    """A zener with its cathode on ``net`` and its anode on ``anode`` ("GND" for ground)."""
    for part, pin in board.on_net(net):
        model = an.model(part)
        if model is None or "vz" not in getattr(model, "ratings", {}):
            continue
        if getattr(model, "bidirectional", False) or pin.clean_name != "K":
            continue
        a_net = u.pin_net(part, "A")
        if a_net == anode or (anode == "GND" and a_net and Board.is_ground(a_net)):
            return part, model
    return None


def _rectifiers(
    board: Board, an: Any, net: str, pin_name: str
) -> list[tuple[Part, str]]:
    """Diodes with this pin ("A" or "K") on a net, zeners and TVS left out: (part, net on the other pin)."""
    out = []
    for part, other in board.two_terminal(net, ("D",)):
        model = an.model(part)
        ratings = getattr(model, "ratings", {})
        if model is None or "vz" in ratings or "vrwm" in ratings:
            continue
        if getattr(model, "bidirectional", False):
            continue
        if any(
            pin.net == net and pin.clean_name == pin_name for pin in part.pins.values()
        ):
            out.append((part, other))
    return out


class _LTC4364(PartModel):
    """What the two variants share."""

    doc = DOC
    pins = data.PINS
    internal_rails = data.INTERNAL_RAILS
    params = PARAMS
    fidelity = FIDELITY
    conversion = "switch"
    retries = True

    # ------------------------------------------------------------ the data sheet's arithmetic

    def timer_current(self, kind: str, vds: float, how: str = "typ") -> float:
        """TMR pull-up current, A, for ``kind`` "ov" or "oc" at VCC - OUT = ``vds``.

        The straight line through the table's points at 0.5 V and 75 V
        (Fault Timer: 2 uA + 0.644 uA/V and 10 uA + 3.36 uA/V).
        """
        lo = float(getattr(self.params[f"i_tmr_{kind}_lo"], how))
        hi = float(getattr(self.params[f"i_tmr_{kind}_hi"], how))
        return lo + (hi - lo) * max(vds - 0.5, 0.0) / 74.5

    def fault_time(self, kind: str, c: u.Span, vds: float) -> u.Span:
        """Time from the start of regulation to gate off: tOC or tOV of the data sheet."""
        p = self.params
        f, g, w = p["v_tmr_f"], p["v_tmr_g"], p["i_tmr_warn"]
        if kind == "oc":
            return u.Span(
                c.lo * g.lo / self.timer_current("oc", vds, "hi"),
                c.nom * g.typ / self.timer_current("oc", vds),
                c.hi * g.hi / self.timer_current("oc", vds, "lo"),
            )
        return u.Span(
            c.lo * (f.lo / self.timer_current("ov", vds, "hi") + 75e-3 / w.hi),
            c.nom * (f.typ / self.timer_current("ov", vds) + (g.typ - f.typ) / w.typ),
            c.hi * (f.hi / self.timer_current("ov", vds, "lo") + 125e-3 / w.lo),
        )

    def cool_down(self, c: u.Span) -> u.Span:
        """tCOOL = 63 x CTMR x 1.2 V / 2 uA: 32 ramps down and 31 up between 1.35 V and 0.15 V."""
        p = self.params
        g, r = p["v_tmr_g"], p["v_tmr_r"]
        up, dn = p["i_tmr_retry_up"], p["i_tmr_retry_dn"]
        n = CYCLES
        return u.Span(
            c.lo * (g.lo - r.hi) * (n / dn.hi + (n - 1) / up.hi),
            c.nom * (g.typ - r.typ) * (n / dn.typ + (n - 1) / up.typ),
            c.hi * (g.hi - r.lo) * (n / dn.lo + (n - 1) / up.lo),
        )

    # ------------------------------------------------------------ what the netlist configures

    def _path(self, part: Part, an: Any) -> dict[str, Any]:
        """The power path around the part: pass FETs, their drain net, what feeds VCC."""
        board: Board = an.board
        out: dict[str, Any] = {"pass": [], "diode": [], "input": None}
        hg, dg = u.pin_net(part, "HGATE"), u.pin_net(part, "DGATE")
        if hg:
            out["pass"] = _gate_fets(board, hg)
        if dg:
            out["diode"] = _gate_fets(board, dg)
        drains = {u.pin_net(q, "D") for q in out["pass"]} - {None}
        if len(drains) == 1:
            out["input"] = drains.pop()
        vcc = u.pin_net(part, "VCC")
        if vcc:
            feeds = [
                (r, v, o)
                for r, v, o in u.resistors(board, vcc)
                if not Board.is_ground(o)
            ]
            if len(feeds) == 1:
                out["vcc_r"] = feeds[0]
                # A diode in front of the resistor (the supply pin kept up while the input dips or reverses).
                diodes = _rectifiers(board, an, feeds[0][2], "K")
                if len(diodes) == 1 and diodes[0][1] == out["input"]:
                    out["vcc_d"] = diodes[0][0]
            zener = _zener_to(board, an, vcc, "GND")
            if zener:
                out["vcc_zener"] = zener
        return out

    def _clamp(self, part: Part, board: Board) -> tuple[u.Divider, u.Span] | None:
        fb, out_net = u.pin_net(part, "FB"), u.pin_net(part, "OUT")
        if not fb or not out_net or Board.is_ground(fb):
            return None
        div = u.divider(board, fb, out_net)
        if div is None:
            return None
        k, v, i = div.ratio(), self.params["v_fb"], self.params["i_fb"]
        return div, u.Span(
            v.lo * k.lo + i.lo * div.top_val.hi,
            v.typ * k.nom,
            v.hi * k.hi + i.hi * div.top_val.hi,
        )

    def rails(self, part: Part, an: Any) -> list[RailOut]:
        """The nets behind the pass FET, the supply pin behind its series resistor, and the output.

        The output's top end is the lower of the input's maximum and the
        clamp voltage; 0.1 V is allowed for the two channel resistances,
        the ideal diode's 30 mV and the shunt at the low end.  With a
        diode in front of the supply pin's resistor the pin follows the
        rail the diode's model makes of its cathode net.
        """
        board: Board = an.board
        path = self._path(part, an)
        net_in = path["input"]
        if net_in is None:
            return []
        out: list[RailOut] = []
        src = an.rails.get(net_in)
        if src is None:
            # A second FET drain to drain with the pass FET, its source on a rail: the reverse-input FET.
            for q, pin in board.on_net(net_in):
                if q in path["pass"] or q.prefix != "Q" or pin.clean_name != "D":
                    continue
                s_net = u.pin_net(q, "S")
                feed = an.rails.get(s_net) if s_net else None
                if feed is not None:
                    out.append(
                        RailOut(
                            net_in,
                            feed.vmin - 0.05,
                            feed.vnom - 0.01,
                            feed.vmax,
                            s_net,
                            f"{s_net} behind {q.ref} (reverse-input FET in front of {part.ref})",
                        )
                    )
                    break
            if not out:
                return []
            vmin, vnom, vmax = out[0].vmin, out[0].vnom, out[0].vmax
        else:
            vmin, vnom, vmax = src.vmin, src.vnom, src.vmax
        vcc = u.pin_net(part, "VCC")
        feed = None
        if vcc and vcc != net_in and path.get("vcc_r"):
            far = path["vcc_r"][2]
            if far == net_in:
                feed = (vmin, vnom, vmax)
            elif path.get("vcc_d") and an.rails.get(far) is not None:
                behind = an.rails[far]
                feed = (behind.vmin, behind.vnom, behind.vmax)
        if vcc and feed is not None:
            res, val, far = path["vcc_r"]
            icc = self.params["icc"]
            top, clamp = feed[2], ""
            if path.get("vcc_zener"):
                z, zm = path["vcc_zener"]
                top = min(top, zm.ratings["vz"][2])
                clamp = f", clamped by {z.ref} ({zm.ratings['vz'][1]:g} V)"
            out.append(
                RailOut(
                    vcc,
                    feed[0] - icc.hi * val.hi,
                    feed[1] - icc.typ * val.nominal,
                    top,
                    far,
                    f"{far} through {res.ref} ({fmt(val.nominal, 'Ohm')}, ICC {fmt(icc.typ, 'A')} typ / {fmt(icc.hi, 'A')} max){clamp}",
                )
            )
        clamp_v = self._clamp(part, board)
        top = min(vmax, clamp_v[1].hi) if clamp_v else vmax
        what = f"{net_in} behind the pass FET of {part.ref}"
        seen = {net_in, vcc}
        for pin_name, why in (
            ("SOURCE", what),
            ("SENSE", f"{what} and the ideal-diode FET"),
            ("OUT", f"{what}, the ideal-diode FET and the sense resistor"),
        ):
            net = u.pin_net(part, pin_name)
            if net and net not in seen and not Board.is_ground(net):
                seen.add(net)
                out.append(RailOut(net, vmin - 0.1, vnom - 0.03, top, net_in, why))
        return out

    def _gate_top(self, part: Part, an: Any, pin_name: str) -> tuple[float, str]:
        """Highest gate-to-SOURCE voltage of one gate pin: the part's 16 V, or a zener from the gate to SOURCE."""
        key = "v_hgate" if pin_name == "HGATE" else "v_dgate"
        top, why = (
            self.params[key].hi,
            f"{pin_name} up to {self.params[key].hi:g} V above SOURCE ({EC})",
        )
        gate, source = u.pin_net(part, pin_name), u.pin_net(part, "SOURCE")
        zener = _zener_to(an.board, an, gate, source) if gate and source else None
        if zener and zener[1].ratings["vz"][2] < top:
            top = zener[1].ratings["vz"][2]
            why = f"{pin_name} clamped to SOURCE by {zener[0].ref} ({zener[1].ratings['vz'][1]:g} V)"
        return top, why

    def across(self, part: Part, an: Any) -> dict[tuple[str, str], tuple[float, str]]:
        """The gate pins carry the gate drive voltage against SOURCE, not their level against ground."""
        out = {}
        source = u.pin_net(part, "SOURCE")
        for pin_name in ("HGATE", "DGATE"):
            gate = u.pin_net(part, pin_name)
            if gate and source and gate != source:
                out[(gate, source)] = self._gate_top(part, an, pin_name)
        return out

    def facts(self, part: Part, an: Any) -> dict[str, Any]:
        board: Board = an.board
        p = self.params
        out: dict[str, Any] = dict(self._path(part, an))
        out["retries"] = self.retries
        out_net, sense = u.pin_net(part, "OUT"), u.pin_net(part, "SENSE")
        clamp = self._clamp(part, board)
        if clamp:
            out["fb_divider"], out["v_clamp"] = clamp
        ov = u.pin_net(part, "OV")
        if ov and not Board.is_ground(ov):
            div = u.divider(board, ov)
            if div:
                k, r, h = div.ratio(), p["ov_r"], p["ov_hyst"]
                out["ov_divider"] = div
                out["ov_hold"] = u.Span(r.lo * k.lo, r.typ * k.nom, r.hi * k.hi)
                out["ov_release"] = u.Span(
                    (r.lo - h.hi) * k.lo, (r.typ - h.typ) * k.nom, (r.hi - h.lo) * k.hi
                )
        uv = u.pin_net(part, "UV")
        if uv and not Board.is_ground(uv):
            div = u.divider(board, uv)
            if div:
                k, f, h = div.ratio(), p["uv_f"], p["uv_hyst"]
                out["uv_divider"] = div
                out["uv_off"] = u.Span(f.lo * k.lo, f.typ * k.nom, f.hi * k.hi)
                out["uv_on"] = u.Span(
                    (f.lo + h.lo) * k.lo, (f.typ + h.typ) * k.nom, (f.hi + h.hi) * k.hi
                )
        if sense and out_net and sense != out_net:
            shunts = [v for _r, v, o in u.resistors(board, sense) if o == out_net]
            if shunts:
                rs = u.Span(
                    *(
                        1 / sum(1 / getattr(v, k) for v in shunts)
                        for k in ("lo", "nominal", "hi")
                    )
                )
                a, b = p["dv_sns"], p["dv_sns_low"]
                out["r_sense"] = rs
                out["i_limit"] = u.Span(a.lo / rs.hi, a.typ / rs.nom, a.hi / rs.lo)
                out["i_limit_low"] = u.Span(b.lo / rs.hi, b.typ / rs.nom, b.hi / rs.lo)
        tmr = u.pin_net(part, "TMR")
        if tmr and not Board.is_ground(tmr):
            c = u.cap_total(board, tmr)
            if c.nom > 0:
                w = p["i_tmr_warn"]
                out["c_tmr"] = c
                out["t_warning"] = u.Span(
                    c.lo * 75e-3 / w.hi, c.nom * 100e-3 / w.typ, c.hi * 125e-3 / w.lo
                )
                out["t_cool"] = self.cool_down(c)
                out["t_ov_longest"] = self.fault_time("ov", c, 0.5)
        hg = u.pin_net(part, "HGATE")
        if hg:
            ih = p["i_hgate_up"]
            gate_c, gate_r = u.cap_total(board, hg), 0.0
            for _res, val, far in u.resistors(board, hg):
                c = u.cap_total(board, far)
                if c.nom > gate_c.nom:
                    gate_c, gate_r = c, val.nominal
            # A capacitor behind a diode from HGATE sets the slew rate as one on the pin does, and lets HGATE fall
            # without it.
            for diode, far in _rectifiers(board, an, hg, "A"):
                c = u.cap_total(board, far)
                if c.nom > gate_c.nom:
                    gate_c, gate_r = c, 0.0
                    out["d_gate_c"] = diode
            if gate_c.nom > 0:
                out["c_gate"], out["r_gate_c"] = gate_c, gate_r
                out["slew"] = u.Span(
                    ih.lo / gate_c.hi, ih.typ / gate_c.nom, ih.hi / gate_c.lo
                )
        if out_net:
            c_out = u.cap_total(board, out_net)
            out["c_out"] = c_out
            # Ceramic by the dielectric in the value text; a capacitor without one counts as electrolytic.
            out["c_out_ceramic"] = sum(
                v.nominal
                for _p, v, _o in u.caps(board, out_net, "GND")
                if v.dielectric and v.dielectric != "polymer"
            )
            if "slew" in out and c_out.nom > 0:
                s = out["slew"]
                out["inrush"] = u.Span(
                    s.lo * c_out.lo, s.nom * c_out.nom, s.hi * c_out.hi
                )
        return out

    def gate_release(
        self, f: dict[str, Any], volts: float, v_on: float = 5.0
    ) -> float | None:
        """Estimate, s: how long the gate capacitor keeps the pass FET on after a time-out into a short.

        ``volts`` is what the capacitor has to lose (its voltage before the
        short less the gate voltage at which the FET carries the limit
        current, ``v_on``).  The current amplifier holds HGATE and sinks
        what the capacitor delivers, at most IHGATE(DN); the FET turns off
        when that current is under the 1 mA turn-off pull-down.  Typical
        figures.  A capacitor behind a diode from HGATE delivers nothing:
        0 s.
        """
        if "c_gate" not in f:
            return None
        if f.get("d_gate_c") is not None:
            return 0.0
        p = self.params
        c, r = float(f["c_gate"].nom), float(f["r_gate_c"])
        dv = max(volts - v_on, 0.0)
        i_dn, i_off = p["i_hgate_dn"].typ, p["i_hgate_off"].typ
        if r * i_off >= dv or dv <= 0:
            return 0.0
        if r <= 0 or dv / r > i_dn:
            # the amplifier's own limit first, then the resistor
            flat = c * max(dv - i_dn * r, 0.0) / i_dn
            return flat + (r * c * math.log(i_dn / i_off) if r > 0 else c * 1.0 / i_off)
        return r * c * math.log(dv / (i_off * r))

    def checks(self, part: Part, an: Any) -> list[Result]:
        f = an.facts(part)
        p = self.params
        who = f"{part.ref} {part.value}"
        out: list[Result] = []
        net_in = f.get("input")
        rail_in = an.rails.get(net_in) if net_in else None
        vin_max = rail_in.vmax if rail_in is not None else None
        vcc_net = u.pin_net(part, "VCC")
        vcc = an.rails.get(vcc_net) if vcc_net else None
        if "v_clamp" in f:
            clamp, div = f["v_clamp"], f["fb_divider"]
            note = f"{div.describe()} from OUT; VFB 1.22 / 1.25 / 1.28 V and IFB +/-1 uA ({EC}). Resistor tolerances from the values."
            if vin_max is not None:
                ok = clamp.lo > vin_max
                out.append(
                    Result(
                        "",
                        f"{who}: output clamp above the input range",
                        PASS if ok else WARN,
                        f"clamp {clamp.text('V')}",
                        f"> {vin_max:g} V (highest input)",
                        f"{EC}; input range from board.toml",
                        note
                        + " With the clamp inside the input range the part regulates in normal operation: the pass FET dissipates and the fault timer runs.",
                        "" if ok else MARGIN,
                    )
                )
            else:
                out.append(
                    Result(
                        "", f"{who}: output clamp", INFO, clamp.text("V"), "", EC, note
                    )
                )
        if "ov_release" in f:
            hold, rel, div = f["ov_hold"], f["ov_release"], f["ov_divider"]
            note = (
                f"{div.describe()} from {div.top_net}; VOV 1.22 / 1.25 / 1.28 V rising, hysteresis 12 mV typical with no limits ({EC}). "
                "OV does not turn the pass FET off: above the hold-off voltage a start and the retry after a fault wait."
            )
            if vin_max is not None:
                ok = rel.lo > vin_max
                out.append(
                    Result(
                        "",
                        f"{who}: restart after a fault is allowed over the whole input range",
                        PASS if ok else WARN,
                        f"held off above {hold.text('V')}, allowed below {rel.text('V')}",
                        f"> {vin_max:g} V (highest input)",
                        f"{APP}: Input Overvoltage Comparator, Cool Down Period and Restart",
                        note,
                        "" if ok else MARGIN,
                        (
                            ""
                            if ok
                            else "raise the OV divider ratio so that the lowest release voltage is above the highest input"
                        ),
                    )
                )
            else:
                out.append(
                    Result(
                        "",
                        f"{who}: restart hold-off / release",
                        INFO,
                        f"{hold.text('V')} / {rel.text('V')}",
                        "",
                        EC,
                        note,
                    )
                )
        if "i_limit" in f:
            out.append(
                Result(
                    "",
                    f"{who}: current limit",
                    INFO,
                    f"{f['i_limit'].text('A')}; {f['i_limit_low'].text('A')} with OUT under 1.5 V",
                    "",
                    EC,
                    f"dVSNS 43 / 50 / 57 mV (18 / 25 / 32 mV with OUT under 1.5 V) across {f['r_sense'].text('Ohm')}",
                )
            )
        t_short = None
        if "c_tmr" in f:
            c = f["c_tmr"]
            rows = [
                f"cool-down {f['t_cool'].text('s')}",
                f"warning {f['t_warning'].text('s')}",
            ]
            if vcc is not None:
                t_short = self.fault_time("oc", c, vcc.vmax)
                rows.insert(
                    0,
                    f"output short at {vcc.vmax:g} V on VCC: off after {t_short.text('s')}",
                )
                duty = t_short.nom / (t_short.nom + f["t_cool"].nom)
                div = f.get("uv_divider")
                if not self.retries:
                    rows.append("latches off")
                elif div is not None and div.top_net == u.pin_net(part, "OUT"):
                    # UV on the output: a short holds the gate off, cool-down or not.
                    rows.append(
                        f"no retry into a short: UV is on the output, which has to be above {f['uv_on'].text('V')} first"
                    )
                else:
                    rows.append(f"retry duty cycle into a short {duty * 100:.3f} %")
            rows.append(
                f"over-voltage with 0.5 V or less across the pass FET: off after {f['t_ov_longest'].text('s')}"
            )
            out.append(
                Result(
                    "",
                    f"{who}: fault timer",
                    INFO,
                    "; ".join(rows),
                    "",
                    f"{APP}: Fault Timer, Cool Down Period and Restart",
                    f"{c.text('F')} on TMR. tOC = C x 1.35 V / ITMR(OC), tOV = C x 1.25 V / ITMR(OV) + C x 0.1 V / 5 uA, tCOOL = 63 x C x 1.2 V / 2 uA; the timer currents rise with VCC - OUT.",
                )
            )
        elif u.pin_net(part, "TMR"):
            out.append(
                Result(
                    "",
                    f"{who}: fault timer capacitor",
                    WARN,
                    "none found on TMR",
                    "a capacitor to ground",
                    f"{APP}: Fault Timer",
                    "",
                    MARGIN,
                )
            )
        if "slew" in f:
            text = f["slew"].text("V/s")
            if "inrush" in f:
                text += f"; inrush {f['inrush'].text('A')} into {f['c_out'].text('F')}"
            out.append(
                Result(
                    "",
                    f"{who}: output slew rate during soft start",
                    INFO,
                    text,
                    "",
                    f"{APP}: Limiting Inrush Current and HGATE Pin Compensation",
                    f"IHGATE(UP) 10 / 20 / 30 uA into {f['c_gate'].text('F')}"
                    + (f" behind {fmt(f['r_gate_c'], 'Ohm')}" if f["r_gate_c"] else "")
                    + (f" behind {f['d_gate_c'].ref}" if f.get("d_gate_c") else "")
                    + "; nominal capacitance, no DC-bias loss",
                )
            )
            if t_short is not None and vcc is not None:
                top, _why = self._gate_top(part, an, "HGATE")
                fets = [an.model(q) for q in f["pass"]]
                v_on = next(
                    (
                        m.ratings["v_plateau"]
                        for m in fets
                        if m and "v_plateau" in m.ratings
                    ),
                    5.0,
                )
                hold = self.gate_release(f, vcc.vmax + top, v_on)
                behind = f.get("d_gate_c")
                if behind is not None:
                    out.append(
                        Result(
                            "",
                            f"{who}: gate capacitor against the fault turn-off",
                            PASS,
                            f"{f['c_gate'].text('F')} behind {behind.ref}: it does not hold HGATE up",
                            f"<= {fmt(t_short.nom, 's')} (the timer's cut-off time into an output short at {vcc.vmax:g} V)",
                            f"{EC}: IHGATE(DN) 130 mA while an amplifier regulates, 1 mA (0.4 mA min) for the fault turn-off; {APP}: Limiting Inrush Current and HGATE Pin Compensation",
                            f"HGATE charges the capacitor through {behind.ref}; when HGATE falls the diode blocks, and the pull-downs have the pass FET's own gate charge only. "
                            "For the same reason an amplifier that regulates takes the gate down at once: with a load on, the pass FET may be off while the part clamps. "
                            "The capacitor keeps its charge until something else empties it, and until then the next start is not slowed down; that path is not looked for here. "
                            "The simulation shows the waveform.",
                        )
                    )
                elif hold is not None:
                    ok = hold <= t_short.nom
                    i_off = p["i_hgate_off"]
                    out.append(
                        Result(
                            "",
                            f"{who}: gate capacitor against the fault turn-off",
                            PASS if ok else WARN,
                            f"about {fmt(hold, 's')} to release the gate into an output short at {vcc.vmax:g} V",
                            f"<= {fmt(t_short.nom, 's')} (the timer's cut-off time there)",
                            f"{EC}: IHGATE(DN) 130 mA while an amplifier regulates, 1 mA (0.4 mA min) for the fault turn-off; {APP}: Limiting Inrush Current and HGATE Pin Compensation",
                            "An estimate from typical figures. After the timer has run out HGATE is pulled to SOURCE with 1 mA only; the gate capacitor has to be discharged first, "
                            + (
                                f"through {fmt(f['r_gate_c'], 'Ohm')} by the current-limit amplifier, and until its current is under 1 mA the pass FET stays in current limit. "
                                if f["r_gate_c"]
                                else "by the current-limit amplifier at up to 130 mA, during which the current is not limited. "
                            )
                            + f"After an over-voltage time-out the output follows the capacitor down at {fmt(i_off.typ / f['c_gate'].nom, 'V/s')} ({fmt(i_off.lo / f['c_gate'].hi, 'V/s')} at the least) with the load current in the FET. "
                            'The data sheet says the capacitor "slows down the turn-off time during fault conditions" and recommends 6.8 nF. The simulation shows the waveform.',
                            "" if ok else MARGIN,
                            (
                                ""
                                if ok
                                else "check the pass FET's safe operating area over the whole turn-off (cs sim, boardsim.soa), or use a smaller gate capacitor"
                            ),
                        )
                    )
        for pin_name, key in (("HGATE", "pass"), ("DGATE", "diode")):
            top, why = self._gate_top(part, an, pin_name)
            for q in f.get(key, []):
                m = an.model(q)
                vgs = m.ratings.get("vgs_max") if m else None
                if vgs is None:
                    continue
                ok = vgs >= top
                out.append(
                    Result(
                        "",
                        f"{who}: gate rating of {q.ref} {q.value}",
                        PASS if ok else FAIL,
                        f"+/-{vgs:g} V",
                        f">= {top:g} V",
                        f"{APP}: MOSFET Selection",
                        why
                        + ". The data sheet recommends a 15 V zener from gate to source for supplies of 24 V or more.",
                        "" if ok else STOPS,
                    )
                )
        if vcc is not None and f.get("vcc_r"):
            res, val, _far = f["vcc_r"]
            icc = p["icc"]
            ok = vcc.vmin >= 4.0
            out.append(
                Result(
                    "",
                    f"{who}: supply pin behind {res.ref}",
                    PASS if ok else FAIL,
                    f"{vcc.vmin:.2f} V at the lowest input ({fmt(icc.hi * val.hi, 'V')} across {fmt(val.nominal, 'Ohm')} at 750 uA)",
                    ">= 4 V",
                    f"{EC}: VCC 4 V to 80 V, ICC 750 uA max; {APP}: Supply Transient Protection",
                    (
                        f"{f['vcc_d'].ref} in front of {res.ref}: its forward drop is in the rail {_far}. "
                        if f.get("vcc_d")
                        else ""
                    )
                    + (
                        f"{f['vcc_zener'][0].ref} clamps the pin: the timer currents follow VCC - OUT, so with the input above the zener voltage they are those of the clamped VCC, not of the input."
                        if f.get("vcc_zener")
                        else "No zener on VCC: the pin sees the input voltage, 80 V operating and 100 V absolute maximum."
                    ),
                    "" if ok else STOPS,
                )
            )
        if "c_out" in f:
            c = f["c_out"]
            ceramic = f["c_out_ceramic"]
            bulk = c.nom - ceramic
            ok = bulk >= 22e-6 and ceramic <= bulk / 10
            out.append(
                Result(
                    "",
                    f"{who}: output bypass capacitors",
                    PASS if ok else WARN,
                    f"{fmt(bulk, 'F')} electrolytic or polymer, {fmt(ceramic, 'F')} ceramic",
                    ">= 22 uF electrolytic, ceramic up to a tenth of it",
                    f"{APP}: Output Bypassing",
                    '"In all applications the output must be bypassed with at least 22uF low ESR electrolytic (...) to stabilize the voltage and current limiting loops (...). '
                    'Total ceramic bypassing of up to one-tenth the total electrolytic capacitance is permissible without compromising performance." '
                    "Capacitors from the OUT net to ground, nominal values; ceramic by the dielectric in the value text. "
                    "The model's amplifiers are transconductances without the real loops' poles: the simulation does not show this instability.",
                    "" if ok else MARGIN,
                )
            )
        return out

    # ------------------------------------------------------------ SPICE

    def spice(self, part: Part, deck: Any) -> None:
        x = part.ref.lower()
        p = lambda key: deck.p(part, key)  # noqa: E731
        out, sns, dg, src, hg, vcc, shdn, uv, ov, flt, eno, tmr, fb = (
            deck.n(part, name)
            for name in (
                "OUT",
                "SENSE",
                "DGATE",
                "SOURCE",
                "HGATE",
                "VCC",
                "SHDN",
                "UV",
                "OV",
                "FLT",
                "ENOUT",
                "TMR",
                "FB",
            )
        )
        cmp_ = blocks.comparator

        def pin_(
            deck: Any,
            name: str,
            inp: str,
            inn: str,
            out: str,
            vr: float,
            vf: float,
            tau: float,
        ) -> None:
            """A threshold of a pin.  A latch, so that a long time step cannot flip it inside its hysteresis."""
            blocks.latch(deck, name, inp, inn, out, vr, vf, tau, W_PIN)

        s = lambda name: f"{x}_{name}"  # noqa: E731  an internal node or element name
        hi_ = (
            lambda name: f"(v({s(name)}) > 0.5 ? 1 : 0)"
        )  # noqa: E731  a state, as a logic level
        lo_ = lambda name: f"(v({s(name)}) > 0.5 ? 0 : 1)"  # noqa: E731
        # ---- supply, shutdown, under- and over-voltage comparators
        pin_(deck, s("vccok"), vcc, "0", s("vccok"), VCC_ON, VCC_OFF, 2e-6)
        pull = _lim(f"(min({p('v_shdn_float'):.6g}, v({vcc}) - 0.5) - v({shdn}))/0.5")
        i_pull = f"{p('i_shdn'):.6g}*{pull}"
        deck.add(f"B{x}_shdn_up {vcc} {shdn} I = {i_pull}")
        pin_(
            deck,
            s("en"),
            shdn,
            "0",
            s("en"),
            p("v_shdn"),
            p("v_shdn") - SHDN_HYST,
            2e-6,
        )
        blocks.logic(deck, s("on"), s("on"), f"{hi_('vccok')}*{hi_('en')}")
        blocks.delay(deck, s("por"), s("on"), s("por"), T_POR, 1e-6)
        blocks.logic(deck, s("sd"), s("sd"), lo_("en"))
        blocks.delay(deck, s("rst"), s("sd"), s("rst"), T_SHDN_RESET, 1e-6)
        uv_f = p("uv_f")
        pin_(
            deck,
            s("uv"),
            uv,
            "0",
            s("uvok"),
            uv_f + p("uv_hyst"),
            uv_f,
            p("t_hgate_off_uv") / 0.69,
        )
        ov_r = p("ov_r")
        pin_(deck, s("ov"), ov, "0", s("ovhi"), ov_r, ov_r - p("ov_hyst"), 1e-6)
        # ---- the two amplifiers' "regulating" signals, each after its propagation delay
        vfb = p("v_fb")
        cmp_(
            deck,
            s("va"),
            fb,
            "0",
            s("ovreg"),
            vfb,
            vfb - VA_HYST,
            p("t_hgate_off_ov") / 0.69,
        )
        lo, hi = p("dv_sns_low"), p("dv_sns")
        fold = _lim(f"(v({out}) - {FOLD[0]:g})/{FOLD[1] - FOLD[0]:g}")
        deck.add(
            f"B{x}_ierr {s('ierr')} 0 V = v({sns},{out}) - ({lo:.6g} + {hi - lo:.6g}*{fold})"
        )
        cmp_(
            deck,
            s("ia"),
            s("ierr"),
            "0",
            s("ocreg"),
            0.0,
            -IA_HYST,
            p("t_hgate_off_oc") / 0.69,
        )
        # ---- fault timer states: warning, ramp direction, off, the count of the cool-down cycles
        v_f, v_g, v_r = p("v_tmr_f"), p("v_tmr_g"), p("v_tmr_r")
        # No delay is given for the timer's comparators, and with a small capacitor a microsecond is a tenth of the
        # warning time: they are as fast as the logic behind them.
        #
        # These latches hold their state without feedback (see blocks.latch), and the ramp turns round as soon as
        # "dn" passes one half: it comes to rest a little past the middle, not at 0 or 1.  Every use of a state here
        # is therefore a comparison with one half.
        blocks.latch(deck, s("flt"), tmr, "0", s("flt"), v_f, v_r, T_LOGIC, 0.5e-3)
        blocks.latch(deck, s("dn"), tmr, "0", s("dn"), v_g, v_r, T_LOGIC, 0.5e-3)
        # The warning ends with the cool-down as well.  The last ramp turns round at 0.15 V before the warning latch
        # has followed it down, so the end of the count clears it.
        deck.add(
            f"B{x}_fltc {s('flt')} 0 I = v({s('done')}) > 0.5 ? v({s('flt')})*{1e-6 / T_LOGIC:g} : 0"
        )
        _watch(deck, s("tw"), tmr, (v_f, v_g, v_r))
        retry = "1"
        if not self.retries:
            pin_(
                deck,
                s("uvr"),
                uv,
                "0",
                s("uvhi"),
                p("uv_rst") + 0.02,
                p("uv_rst"),
                T_UV_RESET / 0.69,
            )
            _sr(
                deck,
                s("req"),
                f"{hi_('off')}*{lo_('uvhi')}",
                f"v({s('off')}) < {CLEAR:g} ? 1 : 0",
            )
            retry = hi_("req")
        _sr(
            deck,
            s("off"),
            f"{hi_('dn')}*{hi_('on')}",
            f"max(max({hi_('rst')}, {lo_('vccok')}), {hi_('done')}*{lo_('ovhi')}*{retry})",
            T_LOGIC,
        )
        k = 1e-6 / 5e-6
        off, dn = f"v({s('off')}) > 0.5", f"v({s('dn')}) > 0.5"
        # The count is cleared once the off state is nearly gone, not at its half-way point: its end is what resets it.
        count = f"v({s('off')}) > {CLEAR:g}"
        deck.add(
            f"B{x}_ca 0 {s('ca')} I = ({count} ? ({dn} ? v({s('cb')}) + 1 - v({s('ca')}) : 0) : -v({s('ca')}))*{k:.6g}",
            f"C{x}_ca {s('ca')} 0 1u",
            f"R{x}_ca {s('ca')} 0 1e12",
            f"B{x}_cb 0 {s('cb')} I = ({count} ? ({dn} ? 0 : v({s('ca')}) - v({s('cb')})) : -v({s('cb')}))*{k:.6g}",
            f"C{x}_cb {s('cb')} 0 1u",
            f"R{x}_cb {s('cb')} 0 1e12",
            f"B{x}_done {s('done')} 0 V = v({s('cb')}) > {CYCLES - 0.5} ? 1 : 0",
        )
        # ---- run state: set at the end of the power-on reset with UV and OV in order, cleared by shutdown, UV or a fault
        _sr(
            deck,
            s("go"),
            f"{hi_('por')}*{hi_('uvok')}*{lo_('off')}*{lo_('ovhi')}*{lo_('dn')}",
            f"1 - {hi_('on')}*{hi_('uvok')}*{lo_('off')}",
            T_LOGIC,
        )
        go = f"v({s('go')})"
        # ---- HGATE
        below = _lim(
            f"(-v({src}) - {V_NEG:g})/{V_NEG:g}"
        )  # SOURCE under ground: both gates to SOURCE
        ramp = _lim(f"(v({vcc}) - 4)/4")
        weak = f"(0.6 + 0.4*{_lim(f'(v({vcc}) - 4)/2')})"  # gate pull-up current vs VCC: 60 % at 4 V, full from 6 V
        v8, v4 = p("v_hgate"), p("v_hgate_4v")
        room = _lim(f"({v4:.6g} + {v8 - v4:.6g}*{ramp} - v({hg},{src}))/{TAPER:g}")
        above_src = _lim(f"v({hg},{src})/0.5")
        i_dn = p("i_hgate_dn")
        # Transconductance of the two amplifiers: the table's pull-down current at the table's test points
        # (FB = 1.5 V, SENSE - OUT = 100 mV), the lowest gain the table allows.  The setting multiplies it.
        gain = float(deck.setting(f"{part.address}.gain", 1.0))
        sink = (
            f"v({s('ovreg')})*max((v({fb}) - {vfb:.6g})*{gain * i_dn / VA_STEP:.6g}, 0)"
            f" + v({s('ocreg')})*max(v({s('ierr')})*{gain * i_dn / IA_STEP:.6g}, 0)"
        )
        deck.add(
            f"B{x}_hgu {vcc} {hg} I = {go}*{p('i_hgate_up'):.6g}*{weak}*{room}",
            f"B{x}_hgk {hg} {src} I = v({s('on')})*min({sink}, {i_dn:.6g})*{above_src}",
            f"B{x}_hgo {hg} {src} I = (1 - {go})*{p('i_hgate_off'):.6g}*{above_src}",
            f"B{x}_hgz {hg} {src} I = max(v({hg},{src}) - {v8:.6g}, 0)/{R_GATE_ZENER:g}",
            f"B{x}_hgn {hg} {src} I = v({hg},{src})/{R_NEG:g}*{below}",
        )
        # ---- fault timer current
        vds = f"max(v({vcc},{out}) - 0.5, 0)/74.5"
        ov_lo, ov_hi = p("i_tmr_ov_lo"), p("i_tmr_ov_hi")
        oc_lo, oc_hi = p("i_tmr_oc_lo"), p("i_tmr_oc_hi")
        i_ov = f"(v({s('flt')}) > 0.5 ? {p('i_tmr_warn'):.6g} : {ov_lo:.6g} + {ov_hi - ov_lo:.6g}*{vds})"
        i_oc = f"({oc_lo:.6g} + {oc_hi - oc_lo:.6g}*{vds})"
        oc, ovr = f"v({s('ocreg')})", f"v({s('ovreg')})"
        r_up, r_dn = p("i_tmr_retry_up"), p("i_tmr_retry_dn")
        fault = f"v({s('on')})*({oc}*{i_oc} + (1 - {oc})*{ovr}*{i_ov})*{_lim(f'(3 - v({tmr}))/0.5')}"
        idle = f"(1 - max({oc}, {ovr}))*{r_dn:.6g}*{_lim(f'v({tmr})/0.02')}"
        cool = f"(v({s('done')}) > 0.5 ? 0 : ({dn} ? -{r_dn:.6g} : {r_up:.6g}))"
        quick = f"-{p('i_tmr_shdn'):.6g}*{_lim(f'v({tmr})/0.1')}"
        deck.add(
            f"B{x}_tmr 0 {tmr} I = v({s('rst')}) > 0.5 ? {quick} : ({off} ? {cool} : {fault} - {idle})",
            f"R{x}_tmr {tmr} 0 10g",
        )
        # ---- DGATE: ideal diode
        if dg != src:
            vd8, vd4 = p("v_dgate"), p("v_dgate_4v")
            room_d = _lim(
                f"({vd4:.6g} + {vd8 - vd4:.6g}*{ramp} - v({dg},{src}))/{TAPER:g}"
            )
            above_d = _lim(f"v({dg},{src})/0.5")
            sd12, sd4 = p("dv_sd"), p("dv_sd_4v")
            reg = f"({sd12:.6g} + {sd4 - sd12:.6g}*(1 - {_lim(f'(v({vcc}) - 4)/2')}))"
            i_du = p("i_dgate_up")
            gm = i_du / (
                0.1 - sd12
            )  # the pull-up current at the table's test point, SOURCE - SENSE = 0.1 V
            # A latch, not a comparator with fed-back hysteresis, as in the LM74800 model and for the same reason.
            blocks.latch(
                deck,
                s("rev"),
                sns,
                src,
                s("rev"),
                p("v_rev"),
                0.0,
                p("t_dgate_off") / 0.69,
            )
            on_d = f"{go}*(1 - v({s('rev')}))"
            deck.add(
                f"B{x}_dgu {vcc} {dg} I = {on_d}*min(max((v({src},{sns}) - {reg})*{gm:.6g}, 0), {i_du:.6g}*{weak})*{room_d}",
                f"B{x}_dgk {dg} {src} I = {on_d}*min(max(({reg} - v({src},{sns}))*{gm:.6g}, 0), {i_du:.6g})*{above_d}",
                f"B{x}_dgo {dg} {src} I = (1 - {go})*{p('i_dgate_off'):.6g}*{above_d}",
                f"B{x}_dgz {dg} {src} I = max(v({dg},{src}) - {vd8:.6g}, 0)/{R_GATE_ZENER:g}",
                f"B{x}_dgn {dg} {src} I = v({dg},{src})/{R_NEG:g}*{below}",
            )
            deck.model(
                f"{x}_dgm",
                f"sw(vt=0.45 vh=0.05 ron={5.0 / p('i_dgate_dn'):.6g} roff=1g)",
            )
            deck.add(f"S{x}_dgf {dg} {src} {s('rev')} 0 {x}_dgm")
        # ---- FLT and ENOUT
        r_od = p("r_od")
        if flt != "0":
            deck.add(
                f"B{x}_fl {s('fl')} 0 V = max(v({s('flt')}), v({s('off')})) > 0.5 ? 1 : 0"
            )
            blocks.open_drain(deck, s("flt_od"), flt, s("fl"), ron=r_od)
        _sr(
            deck,
            s("eo"),
            f"v({s('on')})*(v({vcc},{out}) < {p('dv_out_th'):.6g} ? 1 : 0)",
            f"v({out}) < {p('v_out_rst'):.6g} ? 1 : 0",
        )
        if eno != "0":
            deck.add(f"B{x}_el {s('el')} 0 V = v({s('eo')}) > 0.5 ? 0 : 1")
            blocks.open_drain(deck, s("eno_od"), eno, s("el"), ron=r_od)
        # ---- supply and pin currents; below ground each pin is a resistance
        on = f"v({s('on')}) > 0.5"
        half = 0.5 * p("i_out_shdn")
        loads = {
            # ICC with SHDN at 0 V is what the VCC pin draws: the pull-up current of the SHDN pin is part of it.
            "VCC": (
                vcc,
                f"({on} ? {p('icc'):.6g} : max({p('icc_shdn'):.6g} - {i_pull}, 0))",
            ),
            "OUT": (out, f"({on} ? {p('i_out'):.6g} : {half:.6g})"),
            "SENSE": (sns, f"({on} ? {p('i_sns'):.6g} : {half:.6g})"),
            "SOURCE": (src, f"({on} ? {p('i_src'):.6g} : {p('i_src_shdn'):.6g})"),
            "UV": (uv, "0"),
            "OV": (ov, "0"),
            "SHDN": (shdn, "0"),
        }
        done: set[str] = set()
        for name, (node, amps) in loads.items():
            if node == "0":
                continue
            # Pins tied together (UV to SHDN, SENSE to OUT) each draw their own current.
            deck.add(
                f"B{x}_pin_{name.lower()} {node} 0 I = {amps}*{_lim(f'v({node})/1')}"
                f" + min(v({node}), 0)/{R_BELOW[name]:g}"
            )
            if node not in done:
                done.add(node)
                deck.add(f"R{x}_lk_{node} {node} 0 1g")
        for node in (hg, dg, fb):
            if node != "0" and node not in done:
                done.add(node)
                deck.add(f"R{x}_lk_{node} {node} 0 1g")
        if fb != "0":
            # IFB: zero typical, +/-1 uA at the corners; positive into the pin, which raises the clamp voltage.
            deck.add(f"B{x}_ifb {fb} 0 I = {p('i_fb'):.6g}*{_lim(f'v({fb})/0.1')}")
        # Input capacitance of the high-impedance pins.  Not a data sheet figure: it gives an open pin a time constant.
        caps: set[str] = set()
        for node in (shdn, uv, ov, fb):
            if node != "0" and node not in caps:
                caps.add(node)
                deck.add(f"C{x}_in_{node} {node} 0 {C_PIN:g}")


@register
class LTC4364_2(_LTC4364):
    name = "LTC4364-2"
    mpn = ("LTC4364*-2*",)
    summary = "surge stopper with ideal diode controller for two N-FETs: output clamp, current limit, fault timer, reverse input; retries after a fault"
    retries = True


@register
class LTC4364_1(_LTC4364):
    name = "LTC4364-1"
    mpn = ("LTC4364*-1*",)
    summary = "surge stopper with ideal diode controller for two N-FETs: output clamp, current limit, fault timer, reverse input; latches off after a fault"
    retries = False


__all__ = ["LTC4364_1", "LTC4364_2"]
