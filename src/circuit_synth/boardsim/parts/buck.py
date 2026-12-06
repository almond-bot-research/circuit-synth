"""What all step-down converter models share: the power stage in the netlist, and the averaged SPICE model.

A converter model (:class:`BuckModel`) finds its power stage in the netlist
(the inductor on the switch node, the capacitors on the output, the feedback
divider) and works out from the data sheet's formulas what those parts
configure.  Its SPICE model is an **averaged** one: the switch node carries
the duty cycle times the input voltage, not the switching waveform, so a
whole power-on sequence simulates in seconds.

What the averaged model has, for every converter:

* enable and input UVLO comparators with their hysteresis, soft start,
  power-good with its thresholds and delay, output discharge, and the
  behaviour while off (high-impedance switch node with the body diodes, so
  that an output held up from elsewhere feeds back into the input);
* the real inductor and the real output capacitors from the netlist
  (capacitors at their DC-bias-derated value), so start-up current, rail
  ramp and the response to load steps have the right order of magnitude;
* a current-mode inner loop with a cycle-averaged duty-cycle law, the
  current limit, and hiccup where the part has it;
* the input current that follows from the output power.

What it has not: the switching ripple (worked out separately, see
:func:`ripple_pp`), sub-harmonic behaviour, pulse skipping at light load,
losses other than the conduction resistances, temperature.  For converters
whose control scheme is proprietary (constant on-time with ripple
injection, DCS-Control) the outer loop is a generic one tuned to the output
capacitance: it is good for sequencing and for the size of a load-step dip
bounded by the inductor, and it says nothing about the real loop's
stability.  Each model's ``fidelity`` says which kind it is.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from .. import capdata
from ..netlist import Board, Part
from ..results import FAIL, INFO, MARGIN, PASS, STOPS, WARN, Result
from ..spice import blocks
from ..values import Value, fmt, try_of
from . import _util as u
from ._util import Span
from .base import PartModel, RailOut

LINK_OHMS = 1.0
ESL = capdata.ESL


@dataclass
class BankCap:
    part: Part
    val: Value
    factor: float  # fraction of the capacitance left at the rail's DC voltage
    esr: float
    tol: float
    how: str  # where the DC-bias figure comes from


@dataclass
class Bank:
    """The capacitors on a rail."""

    net: str
    vdc: float
    caps: list[BankCap] = field(default_factory=list)

    @property
    def nominal(self) -> float:
        return sum(c.val.nominal for c in self.caps)

    @property
    def effective(self) -> Span:
        nom = sum(c.val.nominal * c.factor for c in self.caps)
        lo = sum(c.val.nominal * c.factor * (1 - c.tol) for c in self.caps)
        hi = sum(c.val.nominal * c.factor * (1 + c.tol) for c in self.caps)
        return Span(lo, nom, hi)

    def impedance(self, f: np.ndarray, scale: float = 1.0) -> np.ndarray:
        """Impedance of the bank at frequencies ``f``; ``scale`` multiplies every capacitance."""
        w = 2 * np.pi * np.asarray(f, dtype=float)
        y = np.zeros_like(w, dtype=complex)
        for c in self.caps:
            y += 1.0 / (
                c.esr
                + 1.0 / (1j * w * c.val.nominal * c.factor * scale)
                + 1j * w * capdata.esl(c.val)
            )
        return 1.0 / y

    def describe(self) -> str:
        groups: dict[tuple[str, str], list[BankCap]] = {}
        for c in self.caps:
            groups.setdefault((c.part.value, c.part.mpn), []).append(c)
        parts = []
        for (value, _mpn), items in sorted(
            groups.items(), key=lambda kv: -kv[1][0].val.nominal
        ):
            c = items[0]
            left = (
                f", {c.factor * 100:.0f} % left at {self.vdc:.1f} V"
                if c.factor < 0.995
                else ""
            )
            parts.append(f"{len(items)} x {value}{left}")
        return "; ".join(parts)

    def estimated(self) -> list[str]:
        """Part numbers whose DC-bias loss is a generic estimate."""
        return sorted(
            {c.part.mpn or c.part.value for c in self.caps if "generic" in c.how}
        )


def bank(board: Board, net: str, vdc: float) -> Bank:
    """Capacitors from a rail to ground, including those behind links of up to 1 Ohm and solder jumpers."""
    out = Bank(net, vdc)
    seen_nets, stack, seen_parts = {net}, [net], set()
    while stack:
        cur = stack.pop()
        for part, val, _other in u.caps(board, cur, "GND"):
            if part.ref in seen_parts:
                continue
            seen_parts.add(part.ref)
            factor, how = capdata.bias_factor(part, val, vdc)
            out.caps.append(
                BankCap(
                    part,
                    val,
                    factor,
                    capdata.esr(part, val),
                    capdata.tolerance(part, val),
                    how,
                )
            )
        for part, other in board.two_terminal(cur, ("R", "JP")):
            if Board.is_ground(other) or other in seen_nets:
                continue
            val = try_of(part)
            if part.prefix == "JP" or (
                val is not None and val.unit == "ohm" and val.nominal <= LINK_OHMS
            ):
                seen_nets.add(other)
                stack.append(other)
    return out


def ripple_pp(
    delta_i: float,
    duty: float,
    fsw: float,
    caps: Bank,
    scale: float = 1.0,
    harmonics: int = 60,
) -> float:
    """Peak-to-peak output ripple voltage for a triangular inductor current into a capacitor bank.

    The inductor ripple current (``delta_i`` peak to peak, rising for
    ``duty`` of the period) is expanded into harmonics and each multiplied
    by the bank's impedance (capacitance at DC bias, ESR, assumed ESL).
    Linear and exact for that network; the load is taken as a current sink.
    """
    if not caps.caps or delta_i <= 0 or not 0 < duty < 1:
        return 0.0
    n = np.arange(1, harmonics + 1)
    w = 2 * np.pi * fsw * n
    # di/dt is a rectangular wave: +delta_i/(D T) for D T, then -delta_i/((1-D) T).
    s = delta_i * fsw * (1 / duty + 1 / (1 - duty))
    d_n = s * (1 - np.exp(-2j * np.pi * n * duty)) / (2j * np.pi * n)
    v_n = d_n / (1j * w) * caps.impedance(fsw * n, scale)
    t = np.linspace(0, 1 / fsw, 400, endpoint=False)
    v = 2 * np.real(np.exp(1j * np.outer(t, w)) @ v_n)
    return float(v.max() - v.min())


@dataclass
class Stage:
    """The power stage of a converter as found in the netlist."""

    sw: str
    out: str
    inductor: Part
    ind: Value
    mid: str  # net between the inductor and the output (the output itself without sense resistors)
    sense: list[Part] = field(default_factory=list)
    r_sense: Span | None = None
    fets: list[Part] = field(default_factory=list)
    vin: str = (
        ""  # net the power stage draws from: the high-side switch's drain (a controller's own VIN pin may sit behind a diode)
    )
    rds: tuple[float, float] | None = (
        None  # (high-side, low-side) on-resistance of external FETs, from their models
    )


class BuckModel(PartModel):
    """A step-down converter.  Subclasses give the data sheet constants and what the straps select."""

    conversion = "switching"
    kind = "buck"
    sw_pin, vin_pin, en_pin, fb_pin = "SW", "VIN", "EN", "FB"
    out_pin: str | None = (
        None  # a pin on the output where the part has one (remote sense)
    )
    pg_pin: str | None = None
    fixed_vout: tuple[float, float, float] | None = None
    iout_rated: float | None = (
        None  # A, the data sheet's continuous rating (None: set by external parts)
    )
    cout_range: tuple[float, float] | None = (
        None  # effective F the data sheet recommends
    )
    cout_source = ""
    ripple_ratio: tuple[float, float] | None = (
        None  # recommended inductor ripple / rated current
    )
    limit_kind = (
        "valley"  # which inductor current the limit acts on: "valley" or "peak"
    )
    loop_model = "generic"  # "generic": outer loop tuned to the output capacitance; "ea": the part's own error amplifier
    fpwm = True
    rds = (0.01, 0.01)  # high-side, low-side on-resistance, Ohm
    discharge: float | None = None  # Ohm to ground on the output while disabled
    pg_valid_vin = (
        1.5  # V on the supply below which the power-good output cannot pull low
    )
    t_start = 100e-6  # delay from enable to the start of soft start, s
    pg_delay = (50e-6, 20e-6)  # (rising, falling), s
    hiccup: tuple[float, float] | None = (
        None  # (time in current limit before shutdown, off time), s
    )
    negative_limit = 4.0  # A the low-side switch sinks at most (forced-PWM parts)
    boot: tuple[str, float] | None = (
        None  # (bootstrap pin, highest voltage between it and the switch node)
    )

    def across(self, part: Part, an: Any) -> dict[tuple[str, str], tuple[float, str]]:
        """The bootstrap capacitor carries the gate-drive supply, not the input voltage."""
        if self.boot is None:
            return {}
        pin, volts = self.boot
        boot, sw = u.pin_net(part, pin), u.pin_net(part, self.sw_pin)
        if not boot or not sw:
            return {}
        out = {
            (boot, sw): (
                volts,
                f"bootstrap supply, up to {volts:g} V between {pin} and {self.sw_pin}",
            )
        }
        # A series resistor between the pin and the capacitor leaves the capacitor on another net.
        for res, _val, far in u.resistors(an.board, boot):
            out[(far, sw)] = out[(boot, sw)]
        return out

    # ------------------------------------------------------------ what the netlist configures

    def stage(self, part: Part, board: Board) -> Stage | None:
        sw = u.pin_net(part, self.sw_pin)
        if sw is None:
            return None
        inductors = []
        for cand, other in board.two_terminal(sw, ("L",)):
            val = try_of(cand)
            if val is not None and val.unit == "H":
                inductors.append((cand, val, other))
        if len(inductors) != 1:
            return None
        ind, val, mid = inductors[0]
        out = mid
        sense: list[Part] = []
        r_sense = None
        out_pin_net = u.pin_net(part, self.out_pin) if self.out_pin else None
        if out_pin_net and out_pin_net != mid:
            items = [
                (p, v)
                for p, v, o in u.resistors(board, mid)
                if o == out_pin_net and v.nominal <= LINK_OHMS
            ]
            if items:
                sense = [p for p, _v in items]
                r_sense = Span(
                    1 / sum(1 / v.lo for _p, v in items),
                    1 / sum(1 / v.nominal for _p, v in items),
                    1 / sum(1 / v.hi for _p, v in items),
                )
                out = out_pin_net
        st = Stage(
            sw,
            out,
            ind,
            val,
            mid,
            sense,
            r_sense,
            self.external_fets(part, board),
            u.pin_net(part, self.vin_pin) or "",
        )
        self._external_stage(st)
        return st

    @staticmethod
    def _external_stage(st: Stage) -> None:
        """With external FETs the stage's input is the drain of the FET whose source is the switch node."""
        from . import find

        r_hs = r_ls = None
        for q in st.fets:
            nets = {pin.clean_name: pin.net for pin in q.pins.values()}
            model = find(q)
            rds = model.ratings.get("rds_on") if model is not None else None
            if nets.get("S") == st.sw and nets.get("D"):
                st.vin, r_hs = nets["D"], rds
            elif nets.get("D") == st.sw:
                r_ls = rds
        if r_hs is not None and r_ls is not None:
            st.rds = (r_hs, r_ls)

    def stage_rds(self, st: Stage) -> tuple[float, float]:
        """(high-side, low-side) on-resistance of the switches."""
        return st.rds or self.rds

    def external_fets(self, part: Part, board: Board) -> list[Part]:
        return []

    def vref(self) -> Span:
        p = self.params["vref"]
        return Span(p.lo, p.typ, p.hi)

    def feedback(self, part: Part, board: Board, st: Stage) -> u.Divider | None:
        fb = u.pin_net(part, self.fb_pin)
        return u.divider(board, fb, st.out) if fb and fb != st.out else None

    def vout(self, part: Part, board: Board, st: Stage) -> tuple[Span, str] | None:
        if self.fixed_vout is not None:
            lo, nom, hi = self.fixed_vout
            return Span(lo, nom, hi), "fixed-output version"
        div = self.feedback(part, board, st)
        if div is None:
            return None
        r, ref = div.ratio(), self.vref()
        return (
            Span(ref.lo * r.lo, ref.nom * r.nom, ref.hi * r.hi),
            f"{ref.nom:g} V x (1 + {div.describe()})",
        )

    def fsw(self, part: Part, board: Board) -> Span:
        p = self.params["fsw"]
        return Span(p.lo, p.typ, p.hi)

    def limit(self, part: Part, board: Board, st: Stage) -> Span:
        """The inductor current (valley or peak, see ``limit_kind``) at which the limit acts."""
        p = self.params["ilim"]
        return Span(p.lo, p.typ, p.hi)

    def soft_start(self, part: Part, board: Board) -> Span:
        p = self.params["tss"]
        return Span(p.lo, p.typ, p.hi)

    def ripple(self, vin: float, vout: float, ind: float, fsw: float) -> float:
        """Peak-to-peak inductor ripple current."""
        if vin <= vout or ind <= 0 or fsw <= 0:
            return 0.0
        return (vin - vout) * vout / (vin * ind * fsw)

    def out_limit(self, lim: float, ripple: float) -> float:
        """Output current at which the limit acts."""
        return lim + ripple / 2 if self.limit_kind == "valley" else lim - ripple / 2

    # ------------------------------------------------------------ rails and facts

    def rails(self, part: Part, an: Any) -> list[RailOut]:
        st = self.stage(part, an.board)
        if st is None:
            return []
        got = self.vout(part, an.board, st)
        vin_net = st.vin or u.pin_net(part, self.vin_pin)
        if got is None or vin_net is None:
            return []
        v, why = got
        vin = an.rail(vin_net)
        lim = self.limit(part, an.board, st)
        fsw = self.fsw(part, an.board)
        vin_nom = vin.vnom if vin else 2 * v.nom
        rip = self.ripple(vin_nom, v.nom, st.ind.nominal, fsw.nom)
        cur = (
            self.out_limit(lim.lo, rip),
            self.out_limit(lim.nom, rip),
            self.out_limit(lim.hi, rip),
        )
        return [
            RailOut(
                st.out,
                v.lo,
                v.nom,
                v.hi,
                vin_net,
                f"{part.ref} {part.value}: {why}",
                u.pin_net(part, self.en_pin),
                cur,
            )
        ]

    def facts(self, part: Part, an: Any) -> dict[str, Any]:
        board = an.board
        st = self.stage(part, board)
        if st is None:
            return {}
        got = self.vout(part, board, st)
        if got is None:
            return {}
        v, why = got
        f: dict[str, Any] = {
            "vout": v,
            "vout_why": why,
            "out_net": st.out,
            "l": u.span(st.ind),
            "inductor": st.inductor,
            "stage": st,
        }
        fsw = self.fsw(part, board)
        f["fsw"] = fsw
        vin_net = st.vin or u.pin_net(part, self.vin_pin)
        vin = an.rail(vin_net) if vin_net else None
        if vin is not None:
            f["vin"] = Span(vin.vmin, vin.vnom, vin.vmax)
            f["ripple_i"] = Span(
                *(
                    self.ripple(x, v.nom, st.ind.nominal, fsw.nom)
                    for x in (vin.vmin, vin.vnom, vin.vmax)
                )
            )
            f["ripple_i_worst"] = self.ripple(vin.vmax, v.hi, st.ind.lo, fsw.lo)
            f["duty"] = Span(v.nom / vin.vmax, v.nom / vin.vnom, v.nom / vin.vmin)
        caps = bank(board, st.out, v.nom)
        f["bank"] = caps
        f["c_out"] = caps.nominal
        f["c_out_eff"] = caps.effective
        lim = self.limit(part, board, st)
        f["ilim"] = lim
        f["ilim_kind"] = self.limit_kind
        if vin is not None:
            rip = f["ripple_i"]
            f["ilim_out"] = Span(
                self.out_limit(lim.lo, rip.lo),
                self.out_limit(lim.nom, rip.nom),
                self.out_limit(lim.hi, rip.hi),
            )
            rated = self.iout_rated
            f["iout_max"] = min(rated, f["ilim_out"].lo) if rated else f["ilim_out"].lo
            if caps.caps:
                f["ripple_v"] = Span(
                    *(
                        ripple_pp(
                            self.ripple(x, v.nom, st.ind.nominal, fsw.nom),
                            v.nom / x,
                            fsw.nom,
                            caps,
                        )
                        for x in (vin.vmin, vin.vnom, vin.vmax)
                    )
                )
        f["tss"] = self.soft_start(part, board)
        if st.r_sense is not None:
            f["r_sense"] = st.r_sense
        return f

    # ------------------------------------------------------------ checks

    def checks(self, part: Part, an: Any) -> list[Result]:
        out: list[Result] = []
        f = an.facts(part)
        who = f"{part.ref} {part.value} ({part.address})"
        if not f:
            out.append(
                Result(
                    "",
                    f"{who}: power stage",
                    WARN,
                    "no single inductor on the switch node, or no feedback divider: nothing computed",
                    "",
                    self.doc,
                    "",
                    MARGIN,
                )
            )
            return out
        v = f["vout"]
        out.append(
            Result(
                "",
                f"{who}: output voltage on {f['out_net']}",
                INFO,
                v.text("V"),
                "",
                self.doc,
                f"{f['vout_why']}; reference and resistor tolerances stacked worst case. The loads' limits are checked in group rails.",
            )
        )
        fsw = f["fsw"]
        out.append(
            Result(
                "",
                f"{who}: switching frequency",
                INFO,
                fsw.text("Hz"),
                "",
                self.doc,
                self.fsw_note(part, an.board),
            )
        )
        if "vin" not in f:
            out.append(
                Result(
                    "",
                    f"{who}: input",
                    WARN,
                    "input net is not a known rail: ripple, duty cycle and current limit not computed",
                    "",
                    self.doc,
                    "",
                    MARGIN,
                )
            )
            return out
        vin, rip = f["vin"], f["ripple_i"]
        ind: Part = f["inductor"]
        data = capdata.inductor(ind)
        out.append(
            Result(
                "",
                f"{who}: inductor ripple current",
                INFO,
                f"{rip.lo:.2f} / {rip.nom:.2f} / {rip.hi:.2f} A peak to peak at {vin.lo:g} / {vin.nom:g} / {vin.hi:g} V in",
                "",
                self.doc,
                f"(VIN - VOUT) x VOUT / (VIN x L x f), {ind.ref} {ind.value}; {f['ripple_i_worst']:.2f} A with the inductor and frequency at their low limits and the highest input",
            )
        )
        if self.ripple_ratio and self.iout_rated:
            lo, hi = self.ripple_ratio
            ratio = rip.nom / self.iout_rated
            ok = lo * 0.8 <= ratio <= hi * 1.25
            out.append(
                Result(
                    "",
                    f"{who}: inductor ripple against the data sheet's guidance",
                    PASS if ok else WARN,
                    f"{ratio * 100:.0f} % of the rated {self.iout_rated:g} A at {vin.nom:g} V in",
                    f"{lo * 100:.0f} % to {hi * 100:.0f} % (guidance, +/-25 % allowed here)",
                    self.doc,
                    "A design guideline, not a limit: lower ripple slows the response, higher ripple raises the output ripple and the peak current.",
                    "" if ok else MARGIN,
                )
            )
        lim = f["ilim_out"]
        peak = self.out_limit(f["ilim"].hi, 0) + (
            f["ripple_i_worst"] if self.limit_kind == "valley" else 0
        )
        if data is not None and data.isat:
            ok = peak <= data.isat
            out.append(
                Result(
                    "",
                    f"{who}: inductor saturation at the current limit",
                    PASS if ok else WARN,
                    f"peak {peak:.1f} A at the highest limit",
                    f"<= {data.isat:g} A saturation current of {ind.ref}",
                    f"{self.doc}; {data.source}",
                    "Peak inductor current when the output is overloaded up to the highest current limit. Above the saturation current the inductance falls and the current rises faster than the limit can act.",
                    "" if ok else MARGIN,
                    (
                        ""
                        if ok
                        else "use an inductor with a saturation current above the highest current limit, or accept that an overload runs the inductor into saturation"
                    ),
                )
            )
        else:
            out.append(
                Result(
                    "",
                    f"{who}: inductor saturation at the current limit",
                    INFO,
                    f"peak {peak:.1f} A at the highest limit",
                    "",
                    self.doc,
                    f"No saturation current on file for {ind.ref} {ind.mpn}: not compared.",
                )
            )
        load = an.load(f["out_net"])
        if data is not None and data.irms and load[0] > 0:
            ok = load[0] <= data.irms
            out.append(
                Result(
                    "",
                    f"{who}: inductor current rating at the sustained load",
                    PASS if ok else WARN,
                    f"{load[0]:.2f} A sustained ({load[1]:.2f} A peak)",
                    f"<= {data.irms:g} A rated current of {ind.ref}",
                    data.source,
                    "Loads from board.toml.",
                    "" if ok else MARGIN,
                )
            )
        out.append(
            Result(
                "",
                f"{who}: output current at the current limit",
                INFO,
                f"{lim.lo:.1f} / {lim.nom:.1f} / {lim.hi:.1f} A",
                "",
                self.doc,
                f"{self.limit_kind} current limit {f['ilim'].lo:g} / {f['ilim'].nom:g} / {f['ilim'].hi:g} A {'plus' if self.limit_kind == 'valley' else 'minus'} half the ripple. The load on the rail is compared in group budget.",
            )
        )
        # Duty cycle limits
        ton_min = self.params.get("ton_min")
        if ton_min is not None:
            ton = v.lo / vin.hi / fsw.hi
            ok = ton >= ton_min.hi
            out.append(
                Result(
                    "",
                    f"{who}: on-time at the highest input",
                    PASS if ok else WARN,
                    fmt(ton, "s"),
                    f">= {fmt(ton_min.hi, 's')} minimum on-time",
                    self.doc,
                    "Below the minimum on-time the converter skips pulses and the ripple rises.",
                    "" if ok else MARGIN,
                )
            )
        toff_min = self.params.get("toff_min")
        if toff_min is not None:
            toff = (1 - v.hi / vin.lo) / fsw.hi
            ok = toff >= toff_min.hi
            out.append(
                Result(
                    "",
                    f"{who}: off-time at the lowest input",
                    PASS if ok else WARN,
                    fmt(toff, "s"),
                    f">= {fmt(toff_min.hi, 's')} minimum off-time",
                    self.doc,
                    f"At {vin.lo:g} V in. Below the minimum off-time the output drops out of regulation.",
                    "" if ok else MARGIN,
                )
            )
        # Output capacitors
        caps: Bank = f["bank"]
        eff = f["c_out_eff"]
        est = caps.estimated()
        note = (
            f"{caps.describe()}. Nominal total {fmt(caps.nominal, 'F')}; with tolerance {fmt(eff.lo, 'F')} to {fmt(eff.hi, 'F')}."
            + (
                f" DC-bias loss of {', '.join(est)} is a generic estimate (no manufacturer data)."
                if est
                else ""
            )
        )
        if self.cout_range:
            lo, hi = self.cout_range
            ok = lo <= eff.lo and eff.hi <= hi
            out.append(
                Result(
                    "",
                    f"{who}: effective output capacitance",
                    PASS if ok else WARN,
                    fmt(eff.nom, "F"),
                    f"{fmt(lo, 'F')} to {fmt(hi, 'F')}",
                    self.cout_source or self.doc,
                    note,
                    "" if ok else MARGIN,
                )
            )
        else:
            out.append(
                Result(
                    "",
                    f"{who}: effective output capacitance",
                    INFO,
                    fmt(eff.nom, "F"),
                    "",
                    self.doc,
                    note,
                )
            )
        if "ripple_v" in f:
            rv = f["ripple_v"]
            out.append(
                Result(
                    "",
                    f"{who}: output ripple voltage (computed)",
                    INFO,
                    f"{rv.lo * 1e3:.1f} / {rv.nom * 1e3:.1f} / {rv.hi * 1e3:.1f} mV peak to peak at {vin.lo:g} / {vin.nom:g} / {vin.hi:g} V in",
                    "",
                    "inductor ripple current through the impedance of the output capacitors (DC-bias-derated capacitance, ESR from the manufacturers' data, assumed ESL 0.5 nH ceramic / 5.7 nH polymer)",
                    "Fundamental and harmonics of the triangular inductor current; no switching spikes, no layout inductance.",
                )
            )
        # Soft start
        tss = f["tss"]
        inrush = eff.hi * v.nom / tss.lo
        out.append(
            Result(
                "",
                f"{who}: soft start",
                INFO,
                tss.text("s"),
                "",
                self.doc,
                f"Charging current of the output capacitors at the fastest ramp: {inrush:.2f} A",
            )
        )
        out.extend(self.own_checks(part, an, f))
        return out

    def fsw_note(self, part: Part, board: Board) -> str:
        return ""

    def own_checks(self, part: Part, an: Any, f: dict[str, Any]) -> list[Result]:
        return []

    # ------------------------------------------------------------ SPICE

    def absorbs(self, part: Part, deck: Any) -> list[Part]:
        st = self.stage(part, deck.board)
        if st is None:
            return []
        if deck.variant(part, "avg") == "sw":
            return list(
                st.fets
            )  # the switch node is a source; the inductor stays, as its own model
        return [st.inductor, *st.fets]

    def spice(self, part: Part, deck: Any) -> None:
        st = self.stage(part, deck.board)
        if st is None:
            raise NotImplementedError(
                f"{part.ref}: no power stage found in the netlist"
            )
        if deck.variant(part, "avg") == "sw":
            self.spice_switching(part, deck, st)
        else:
            self.spice_averaged(part, deck, st)

    @staticmethod
    def _ground_pins(part: Part, deck: Any, x: str) -> None:
        """1 GOhm from every pin to ground, for the variants that leave the part's inside out (no floating nodes)."""
        for k, node in enumerate(
            sorted(
                {deck.node(pin.net) for pin in part.pins.values() if pin.net} - {"0"}
            )
        ):
            deck.add(f"R{x}_pin{k} {node} 0 1g")

    def spice_switching(self, part: Part, deck: Any, st: Stage) -> None:
        """Open-loop switch node for a ripple simulation: a pulse source at the duty cycle of the operating point."""
        x = part.ref.lower()
        vin_net = st.vin or part.net(self.vin_pin)
        vin = float(deck.bias.get(vin_net, 0.0))
        vout = float(deck.bias.get(st.out, 0.0))
        iout = float(deck.setting(f"{part.address}.iout", 0.0))
        if vin <= 0 or vout <= 0:
            raise NotImplementedError(
                f"{part.ref}: the switching variant needs deck.bias for {vin_net} and {st.out}"
            )
        fsw = (
            deck.p(part, "fsw")
            if "fsw" in self.params
            else self.fsw(part, deck.board).nom
        )
        fsw = float(deck.setting(f"{part.address}.fsw", fsw))
        r_hs, r_ls = self.stage_rds(st)
        dcr = capdata.inductor_dcr(st.inductor) + (
            st.r_sense.nom if st.r_sense else 0.0
        )
        duty = (vout + iout * (dcr + r_ls)) / (vin - iout * (r_hs - r_ls))
        t = 1 / fsw
        edge = t / 200
        deck.add(
            f"V{x}_sw {deck.node(st.sw)} 0 PULSE(0 {vin:.6g} 0 {edge:.4g} {edge:.4g} {duty * t - edge:.6g} {t:.6g})"
        )
        self._ground_pins(part, deck, x)
        deck.notes.append(
            f"{part.ref}: switching variant, open loop at duty {duty:.4f}, {fsw / 1e3:.0f} kHz"
        )
        deck.values[f"{part.ref}:duty"] = duty
        deck.values[f"{part.ref}:fsw"] = fsw

    # Hooks of the averaged model -------------------------------------------------------------

    def spice_enable(self, part: Part, deck: Any, x: str) -> str:
        """Emit the enable and UVLO logic; returns the logic node that is high when the converter may run."""
        p = lambda key: deck.p(part, key)  # noqa: E731
        en, vin = deck.n(part, self.en_pin), deck.n(part, self.vin_pin)
        blocks.comparator(
            deck, f"{x}_en", en, "0", f"{x}_en", p("en_r"), p("en_f"), 2e-6
        )
        blocks.comparator(
            deck, f"{x}_uv", vin, "0", f"{x}_uv", p("uvlo_r"), p("uvlo_f"), 5e-6
        )
        deck.add(f"R{x}_en {en} 0 1g")
        return f"v({x}_en)*v({x}_uv)"

    def spice_reference(self, part: Part, deck: Any, x: str, vref: float) -> str:
        """Emit the soft-start ramp; returns the expression of the reference the loop follows."""
        tss = deck.p(part, "tss")
        deck.add(
            f"B{x}_ss 0 {x}_ss I = v({x}_run) > 0.5 ? (v({x}_ss) < {1.25 * vref:.6g} ? {vref / tss * 1e-6:.6g} : 0) : -v({x}_ss)*1m",
            f"C{x}_ss {x}_ss 0 1u",
            f"R{x}_ss {x}_ss 0 1e12",
        )
        return f"min(v({x}_ss), {vref:.6g})"

    def spice_fb(self, part: Part, deck: Any, st: Stage, vref: float) -> str:
        """Expression of the feedback voltage.

        The generic outer loop takes the output through the DC ratio of the
        feedback divider, at the resistor values of the deck's corner.  A
        feed-forward capacitor across the upper resistor belongs to the
        real part's loop, not to this one: seen by the generic loop it
        would only raise its gain above the frequency it is tuned for.
        Models with the real loop (:class:`LM5148`) read the pin instead.
        """
        if self.fixed_vout is not None:
            return f"v({deck.node(st.out)})*{vref / self.fixed_vout[1]:.6g}"
        fb = deck.n(part, self.fb_pin)
        deck.add(f"R{part.ref.lower()}_fb {fb} 0 1g")
        div = self.feedback(part, deck.board, st)
        if div is None:
            return f"v({fb})"
        top, bottom = deck.value(div.top)[0], deck.value(div.bottom)[0]
        return f"v({deck.node(st.out)})*{bottom / (top + bottom):.6g}"

    def spice_command(
        self,
        part: Part,
        deck: Any,
        st: Stage,
        x: str,
        ref: str,
        fb: str,
        lim_out: str,
        c_eff: float,
        vout: float,
        vref: float,
        fsw: float,
    ) -> None:  # noqa: PLR0913
        """Emit the outer loop: the node ``<x>_ic`` carries the inductor current command in volts per amp.

        The generic loop is a proportional-integral controller whose
        crossover is set to a tenth of the switching frequency with the
        output capacitance in the deck, and its zero a fifth of that.
        """
        fc = fsw / 10
        beta = vref / vout
        kp = 2 * math.pi * fc * max(c_eff, 1e-9) / beta  # A per V of error
        ki = kp * 2 * math.pi * fc / 5
        neg = self.negative_limit if self.forced_pwm(part, deck.board) else 0.0
        deck.add(
            # Integrator with anti-windup by back-calculation: while the command is held at a limit the integrator
            # is led back towards it with the loop's own time constant.  No conditions, so nothing to chatter on
            # when a converter without forced PWM sits at zero current with no load.
            f"B{x}_int 0 {x}_int I = v({x}_run) > 0.5 ? ({ki:.6g}*(({ref}) - ({fb})) + {ki / kp:.6g}*(v({x}_ic) - v({x}_icr)))*1u : -v({x}_int)*1m",
            f"C{x}_int {x}_int 0 1u",
            f"R{x}_int {x}_int 0 1e12",
            f"B{x}_icr {x}_icr 0 V = v({x}_int) + {kp:.6g}*(({ref}) - ({fb}))",
            f"B{x}_ic {x}_ic 0 V = v({x}_run) > 0.5 ? min(max(v({x}_icr), {-neg:.6g}), {lim_out}) : 0",
        )

    def spice_extras(self, part: Part, deck: Any, st: Stage, x: str) -> None:
        """Part-specific additions (internal regulators, pin currents)."""

    def spice_averaged(self, part: Part, deck: Any, st: Stage) -> None:
        x = part.ref.lower()
        p = lambda key: deck.p(part, key)  # noqa: E731
        board = deck.board
        vin, sw, out, mid = (
            deck.n(part, self.vin_pin),
            deck.node(st.sw),
            deck.node(st.out),
            deck.node(st.mid),
        )
        pvin = (
            deck.node(st.vin) if st.vin else vin
        )  # where the power stage draws from; ``vin`` is the part's own supply pin
        got = self.vout(part, board, st)
        vout_nom = got[0].nom if got else 1.0
        vref = p("vref") if "vref" in self.params else 1.0
        fsw = p("fsw") if "fsw" in self.params else self.fsw(part, board).nom
        l_val, _ = deck.value(st.inductor)
        deck.values[st.inductor.ref] = l_val
        dcr = capdata.inductor_dcr(st.inductor)
        r_hs, r_ls = self.stage_rds(st)
        ac = (
            deck.variant(part, "avg") == "ac"
        )  # small-signal deck: always running, soft start finished

        # Enable, UVLO, start delay, hiccup
        if ac:
            deck.add(f"V{x}_run {x}_run 0 DC 1", f"V{x}_hic {x}_hic 0 DC 0")
            ref = f"{vref:.6g}"
        else:
            ok = self.spice_enable(part, deck, x)
            blocks.logic(deck, f"{x}_ok", f"{x}_ok", f"{ok}*(1 - v({x}_hic))", 1e-6)
            blocks.delay(deck, f"{x}_go", f"{x}_ok", f"{x}_run", self.t_start, 1e-6)
            ref = self.spice_reference(part, deck, x, vref)
        fb = self.spice_fb(part, deck, st, vref)

        # Current limit on the output current, from the limit on the valley or the peak
        lim_key = "ilim" if "ilim" in self.params else None
        lim_val = p(lim_key) if lim_key else self.limit(part, board, st).nom
        lim_val = float(deck.setting(f"{part.address}.ilim", lim_val))
        half_ripple = f"0.5*max(v({pvin})-v({out}),0)*max(v({out}),0)/(max(v({pvin}),0.5)*{l_val * fsw:.6g})"
        lim_cmd = self.command_limit(lim_val, half_ripple)

        # Outer loop -> current command
        caps = bank(board, st.out, vout_nom)
        c_eff = sum(
            deck.values.get(c.part.ref, c.val.nominal * c.factor) for c in caps.caps
        )
        self.spice_command(
            part, deck, st, x, ref, fb, lim_cmd, c_eff, vout_nom, vref, fsw
        )

        dmax = 1 - (
            self.params["toff_min"].typ * fsw if "toff_min" in self.params else 0.02
        )
        ts = (
            1 / fsw
        )  # the duty cycle is updated once per switching period: a lag of a quarter period stands for that
        duty = self.spice_duty(part, deck, st, x, pvin, out, l_val, dcr, fsw, vout_nom)
        r_sw = max(0.5 * (r_hs + r_ls), 1e-3)
        v_sw, share = self.spice_switch_node(
            part, deck, st, x, pvin, mid, l_val, dcr + r_sw, fsw
        )
        deck.add(
            f"V{x}_sns {sw} {x}_swl 0",
            f"L{x} {x}_swl {x}_lr {l_val:.6g}",
            f"R{x}_dcr {x}_lr {mid} {dcr:.6g}",
            f"B{x}_dr {x}_dr 0 V = v({x}_run) > 0.5 ? min(max({duty}, 0), {dmax:.6g}) : 0",
            f"R{x}_d {x}_dr {x}_d 1k",
            f"C{x}_d {x}_d 0 {ts / 4 / 1e3:.6g}",
            # Switch node: the duty cycle times the input behind the switch resistance; high impedance when off.
            f"B{x}_sw 0 {sw} I = v({x}_run) > 0.5 ? ({v_sw} - v({sw}))/{r_sw:.6g} : 0",
            f"D{x}_ls 0 {sw} {x}_body",
            f"D{x}_hs {sw} {pvin} {x}_body",
            # Input current: what the switch node delivers, at the duty cycle.
            f"B{x}_in {pvin} 0 I = v({x}_run) > 0.5 ? {share}*i(V{x}_sns) : 0",
            f"R{x}_sw {sw} 0 1meg",
        )
        deck.model(f"{x}_body", "d(is=1e-11 n=1.05 rs=0.02)")

        # Quiescent current
        iq = self.params.get("iq")
        if iq is not None and not ac:
            deck.add(
                f"B{x}_iq {vin} 0 I = v({x}_ok) > 0.5 ? {iq.typ:.6g} : {self.params['isd'].typ if 'isd' in self.params else 0:.6g}*min(max(v({vin}), 0), 1)"
            )

        if ac:
            self.spice_extras(part, deck, st, x)
            self._ground_pins(part, deck, x)
            return

        # Hiccup: in current limit with the output low for longer than the trip time -> off for the off time
        times = self.hiccup_for(part, deck, fsw)
        if times:
            t_trip, t_off = times
            deck.add(
                f"B{x}_oc {x}_oc 0 V = (v({x}_run) > 0.5) && ({self.spice_in_limit(x, lim_cmd)}) && (({fb}) < {self.hiccup_fb * vref:.6g}) && (v({x}_ss) > {0.5 * vref:.6g}) ? 1 : 0"
            )
            blocks.delay(deck, f"{x}_hc", f"{x}_oc", f"{x}_hic", t_trip, t_off)
        else:
            deck.add(f"V{x}_hic {x}_hic 0 DC 0")

        # Power good
        if self.pg_pin and u.pin_net(part, self.pg_pin):
            pg = deck.n(part, self.pg_pin)
            deck.add(f"B{x}_fbv {x}_fbv 0 V = {fb}")
            blocks.comparator(
                deck,
                f"{x}_pgu",
                f"{x}_fbv",
                "0",
                f"{x}_pgu",
                p("pg_r") * vref,
                p("pg_f") * vref,
                2e-6,
            )
            ov = ""
            if "pg_ov_r" in self.params:
                blocks.comparator(
                    deck,
                    f"{x}_pgo",
                    f"{x}_fbv",
                    "0",
                    f"{x}_pgo",
                    p("pg_ov_r") * vref,
                    p("pg_ov_f") * vref,
                    2e-6,
                )
                ov = f"*(1 - v({x}_pgo))"
            blocks.logic(
                deck,
                f"{x}_pgi",
                f"{x}_pgi",
                f"v({x}_run)*v({x}_pgu){ov}*{blocks.above(f'{x}_ss', 0.98 * vref, 0.005)}",
                1e-6,
            )
            blocks.delay(
                deck,
                f"{x}_pgd",
                f"{x}_pgi",
                f"{x}_pgood",
                self.pg_delay[0],
                self.pg_delay[1],
            )
            # The output can pull low only while the part has a supply.
            deck.add(
                f"B{x}_pgl {x}_pgl 0 V = (v({x}_pgood) < 0.5) && (v({self.spice_pg_supply(part, deck, x)}) > {self.pg_valid_vin:.6g}) ? 1 : 0"
            )
            blocks.open_drain(deck, f"{x}_pg", pg, f"{x}_pgl", ron=self.pg_ron)

        # Output discharge while disabled
        if self.discharge:
            deck.model(
                f"{x}_dis", f"sw(vt=0.5 vh=0.1 ron={self.discharge:.6g} roff=1g)"
            )
            deck.add(
                f"B{x}_disc {x}_disc 0 V = (v({x}_run) < 0.5) && (v({x}_ok) < 0.5) && (v({vin}) > {self.pg_valid_vin:.6g}) ? 1 : 0",
                f"S{x}_dis {self.discharge_node(deck, st)} 0 {x}_disc 0 {x}_dis",
            )
        self.spice_extras(part, deck, st, x)

    hiccup_fb = 0.7  # hiccup only while the feedback voltage is below this fraction of the reference
    pg_ron = 50.0

    def spice_pg_supply(self, part: Part, deck: Any, x: str) -> str:
        return deck.n(part, self.vin_pin)

    def discharge_node(self, deck: Any, st: Stage) -> str:
        return deck.node(st.sw)

    def spice_in_limit(self, x: str, lim_cmd: str) -> str:
        """Condition that is true while the current limit, not the loop, sets the inductor current."""
        return f"v({x}_icr) > {lim_cmd}"

    def command_limit(self, lim: float, half_ripple: str) -> str:
        """The highest current command: the output current at which the valley or peak limit acts."""
        return (
            f"({lim:.6g} + {half_ripple})"
            if self.limit_kind == "valley"
            else f"({lim:.6g} - {half_ripple})"
        )

    def spice_duty(
        self,
        part: Part,
        deck: Any,
        st: Stage,
        x: str,
        vin: str,
        out: str,
        l_val: float,
        dcr: float,
        fsw: float,
        vout: float,
    ) -> str:
        """Expression of the duty cycle.

        Generic inner loop: the duty cycle that holds the output, plus a
        correction that brings the average inductor current to the command
        with a bandwidth of a fifth of the switching frequency.
        """
        wc = 2 * math.pi * fsw / 5
        r = dcr + 0.5 * sum(self.stage_rds(st))
        return f"(v({out}) + i(V{x}_sns)*{r:.6g} + {l_val * wc:.6g}*(v({x}_ic) - i(V{x}_sns)))/max(v({vin}), 0.5)"

    def spice_switch_node(
        self,
        part: Part,
        deck: Any,
        st: Stage,
        x: str,
        vin: str,
        mid: str,
        l_val: float,
        r_series: float,
        fsw: float,
    ) -> tuple[str, str]:  # noqa: PLR0913
        """Expressions of the switch node's average voltage and of the share of the inductor current the input carries.

        Both follow the duty cycle: the node is at the input for that part
        of the period and at ground for the rest, and the input carries
        the inductor current while it is at the input.  That holds while
        one of the two switches conducts all the time, which is forced
        PWM, and it is how a model whose loop commands the average
        current keeps that current within ``negative_limit``.

        A model whose part switches both off when the current reverses
        (a zero-cross comparator) overrides this: the node is then not at
        ground for the rest of the period.  ``mid`` is the node on the far
        side of the inductor and ``r_series`` the resistance between the
        switch-node source and it (switches and winding).
        """
        return f"v({x}_d)*v({vin})", f"v({x}_d)"

    def forced_pwm(self, part: Part, board: Board) -> bool:
        """Whether the converter keeps switching at light load (and can then take current back from its output)."""
        return self.fpwm

    def hiccup_times(self, fsw: float) -> tuple[float, float] | None:
        return self.hiccup

    def hiccup_for(
        self, part: Part, deck: Any, fsw: float
    ) -> tuple[float, float] | None:
        """(time in current limit before shutdown, time off) for this part in this deck."""
        return self.hiccup_times(fsw)


__all__ = [
    "Bank",
    "BankCap",
    "BuckModel",
    "Stage",
    "bank",
    "ripple_pp",
    "FAIL",
    "STOPS",
]
