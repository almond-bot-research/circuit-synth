"""Texas Instruments LM5148: 80 V synchronous buck controller (peak current mode, external FETs)."""

from __future__ import annotations

import math
from typing import Any

from ..netlist import Board, Part
from ..results import FAIL, INFO, MARGIN, PASS, STOPS, WARN, Result
from ..spice import blocks
from ..values import fmt, try_of
from . import _util as u
from ._util import Span
from .base import Fidelity, Param, register
from .buck import BuckModel, Stage
from .pindata import lm5148 as data

DOC = data.DOC


@register
class LM5148(BuckModel):
    boot = ("CBOOT", 5.3)  # VCC 5 V, 5.3 V max (7.5)
    name = "LM5148"
    mpn = ("LM5148*",)
    doc = DOC
    summary = "80 V synchronous buck controller, peak current mode, external FETs"
    pins = data.PINS
    internal_rails = {"VCC": (4.7, 5.0, 5.3), "VDDA": (4.75, 5.0, 5.25)}
    divider_ok = ("EN",)
    out_pin = "VOUT"
    pg_pin = "PG/SYNCOUT"
    limit_kind = "peak"
    loop_model = "ea"
    fpwm = True
    efficiency = 0.95
    pg_delay = (25e-6, 25e-6)
    pg_valid_vin = 2.0
    pg_ron = 150.0  # VPG-OL <= 0.8 V at 2 mA
    hiccup_fb = 10.0  # hiccup does not depend on the output voltage
    t_start = 50e-6
    params = {
        "vref": Param.of(0.795, 0.800, 0.808, "regulated FB voltage, table 7.5"),
        "en_r": Param.of(0.95, 1.0, 1.05, "VEN-HIGH, table 7.5"),
        "i_en_hys": Param.of(8e-6, 10e-6, 12e-6, "IEN-HYS, table 7.5"),
        "gm": Param.of(
            1020e-6,
            1200e-6,
            1380e-6,
            "error amplifier transconductance: 1020 uS min, 1200 uS typ, no maximum given (typ + 15 % used)",
        ),
        "gcs": Param.of(9.0, 10.0, 10.8, "current sense amplifier gain, table 7.5"),
        "vcs_th": Param.of(
            49e-3, 60e-3, 73e-3, "current limit threshold ISNS+ to VOUT, table 7.5"
        ),
        "tss": Param.of(1.9e-3, 3e-3, 4.6e-3, "internal soft-start time, table 7.5"),
        "fsw_tol": Param.of(
            0.9,
            1.0,
            1.1,
            "oscillator accuracy: 1.98 / 2.2 / 2.42 MHz at RRT = 9.52 kOhm, table 7.5",
        ),
        "pg_f": Param.of(
            0.90, 0.92, 0.94, "power-good undervoltage trip, falling, table 7.5"
        ),
        "pg_ov_r": Param.of(
            1.08, 1.10, 1.12, "power-good overvoltage trip, rising, table 7.5"
        ),
        "vcc": Param.of(4.7, 5.0, 5.3, "VCC regulator output, table 7.5"),
        "vcc_uvlo_r": Param.of(3.3, 3.4, 3.5, "VCC UVLO rising, table 7.5"),
        "ton_min": Param.of(50e-9, 50e-9, 50e-9, "minimum on-time, typ"),
        "toff_min": Param.of(90e-9, 90e-9, 90e-9, "minimum off-time, typ"),
        "vzc_sw": Param.of(
            -5.5e-3,
            -5.5e-3,
            -5.5e-3,
            "VZC-SW, zero-cross threshold on SW in diode emulation, table 7.5 (typ only)",
        ),
        "vzc_dis": Param.of(
            100e-3,
            100e-3,
            100e-3,
            "VZC-DIS, zero-cross threshold with PFM/SYNC = 0 V, 1000 SW cycles after the first HO pulse, table 7.5 (typ only)",
        ),
        "zc_cycles": Param.of(
            1000,
            1000,
            1000,
            "switching cycles from the first HO pulse to VZC-DIS, test condition of VZC-DIS in table 7.5",
        ),
        "iq": Param.of(
            1e-3,
            1.5e-3,
            3e-3,
            "controller supply current while switching, without gate charge (not in the data sheet as one figure; estimate)",
        ),
    }
    fidelity = Fidelity(
        "averaged",
        captures=(
            "EN threshold with the 10 uA hysteresis current, shutdown below 0.5 V, VCC regulator and its UVLO",
            "peak current-mode power stage, cycle-averaged: duty cycle from the COMP voltage, the sensed inductor current, the slope compensation of equation 9 and the inductor ripple",
            "the transconductance error amplifier into the compensation parts of the netlist, with its +/-180 uA output limit and the 2.1 V COMP clamp",
            "current limit as the data sheet's comparator on the sense voltage (VCS-TH over the sense resistors of the netlist, on the peak of the inductor current, not reduced by the slope ramp); hiccup after 512 cycles for 16384 cycles",
            "the power stage on the nets of the external FETs (input at the high-side drain, not at the controller's VIN pin) with their on-resistance",
            "3 ms soft start, power-good window (92 % / 110 %) with the 25 us filter, open-collector output",
            "input current from the output power; output impedance while off (body diodes of the FETs)",
            "start-up into a pre-biased output (8.4.2): every start, also the one after a hiccup, begins in diode emulation, with the inductor current held at or above zero and the switch node high-impedance at zero; "
            "nothing is taken from the output or returned to the input before the first HO pulse, which comes when the soft-start reference reaches the feedback voltage (figure 9-25: the output stays where it is, then rises)",
            "the change to forced PWM with PFM/SYNC at ground: the zero-cross threshold on SW goes from VZC-SW (-5.5 mV) to VZC-DIS (100 mV) in the 1000 switching cycles after the first HO pulse (table 7.5), "
            "and the reverse inductor current is limited to that threshold over the on-resistance of the low-side FET in the netlist; with PFM/SYNC at VDDA the part stays in diode emulation",
            "the reverse-current limit acts on the inductor current itself, and the input current follows the switch-node voltage (power balance), so what the low-side FET sinks in forced PWM comes back out of the input pin of the stage",
        ),
        omits=(
            "switching ripple and the sampling effect of peak current mode above about a third of the switching frequency",
            "gate drive, dead time, switching losses, FET temperature",
            "COMP-to-current offset voltage (not in the data sheet; 0.3 V assumed). It shifts the COMP voltage, and with COMP's ground clamp it sets how much reverse current the loop can ask for in forced PWM: "
            "a peak of -0.3 V / (GCS x RS), the average lower by the slope ramp and half the ripple. The data sheet gives no figure for either",
            "error amplifier output resistance (not in the data sheet; 20 MOhm assumed: sets only the DC gain)",
            "the shape of the change from diode emulation to forced PWM: 8.4.2 says gradual and table 7.5 gives the two ends, typical values only; a straight line over the 1000 cycles is assumed, "
            "and the first HO pulse is taken as the first cycle whose averaged duty cycle is above zero (whether the part issues minimum on-time pulses before that is not stated). "
            "If it does, the 1000 cycles can run out while the soft-start reference is still below a pre-biased output, and the part then takes current back from that output: this model does not show it",
            "a negative current limit as such: the data sheet names none. VZC-DIS over the low-side RDS(on) (typical, 25 degC) is used as the limit; whether the comparator still acts at 100 mV or is switched off is not stated. "
            "The comparator sees the valley of the current, the model limits the average: half the ripple more reverse current than the part",
            "an output above the set point before the start: there is no HO pulse, so the model stays in diode emulation until the output has come down",
            "pulse skipping and sleep at light load in diode emulation mode (PFM/SYNC at VDDA): the model only keeps the current from reversing",
            "spread spectrum; thermal shutdown",
            "the soft-start clamp to FB + 150 mV after sixteen overcurrent events (8.3.12.1): recovery from an overload is the plain loop's",
        ),
        figures=(
            "table 7.5 Electrical Characteristics",
            "8.3.3 enable",
            "8.3.5 equation 4 (RT)",
            "8.3.10 error amplifier",
            "8.3.11 equation 9 (slope compensation)",
            "8.3.12 hiccup",
            "8.3.4 power good",
            "8.4.2 diode emulation at a pre-biased start-up, gradual change from DCM to CCM",
            "table 7.5 VZC-SW and VZC-DIS (zero-cross thresholds)",
            "figure 9-25 pre-biased start-up (12 V output from 5 V at 48 V in)",
        ),
    )

    # ------------------------------------------------------------ netlist

    def external_fets(self, part: Part, board: Board) -> list[Part]:
        out: list[Part] = []
        for pin_name in ("HO", "LO"):
            net = u.pin_net(part, pin_name)
            if net is None:
                continue
            nets = {net}
            for r, _v, other in u.resistors(board, net):
                val = try_of(r)
                if val is not None and val.nominal <= 22:
                    nets.add(other)
            for n in nets:
                out.extend(q for q in u.partner(board, n, "G", "Q") if q not in out)
        return out

    def fsw(self, part: Part, board: Board) -> Span:
        rt_net = u.pin_net(part, "RT")
        got = u.resistor_to_ground(board, rt_net) if rt_net else None
        if got is None:
            return Span(0.0, 0.0, 0.0)
        _r, val = got
        f = lambda r: 1e9 / (45 * r / 1e3 + 53)  # noqa: E731  equation 4, Hz from ohms
        tol = self.params["fsw_tol"]
        return Span(f(val.hi) * tol.lo, f(val.nominal), f(val.lo) * tol.hi)

    def fsw_note(self, part: Part, board: Board) -> str:
        rt_net = u.pin_net(part, "RT")
        got = u.resistor_to_ground(board, rt_net) if rt_net else None
        return (
            f"equation 4 with {got[0].ref} {got[0].value}; range with the resistor tolerance and the oscillator's +/-10 %"
            if got
            else "no single resistor from RT to ground"
        )

    def limit(self, part: Part, board: Board, st: Stage) -> Span:
        if st.r_sense is None:
            return Span(0.0, 0.0, 0.0)
        th = self.params["vcs_th"]
        return Span(
            th.lo / st.r_sense.hi, th.typ / st.r_sense.nom, th.hi / st.r_sense.lo
        )

    def slope_i(self, fsw: float, r_sense: float) -> float:
        """Slope compensation referred to the inductor current, A/s (equation 9: LO-IDEAL = VOUT x RS / (24 x FSW))."""
        return 24 * fsw / (r_sense * 1e3)

    def forced_pwm(self, part: Part, board: Board) -> bool:
        """PFM/SYNC at VDDA selects diode emulation; at ground, forced PWM (8.4.2).

        Anything else on the pin (a clock) counts as forced PWM: the data
        sheet does not say which mode a synchronised part is in, and forced
        PWM is the one that lets current flow back.
        """
        net, vdda = u.pin_net(part, "PFM/SYNC"), u.pin_net(part, "VDDA")
        if net is None or vdda is None or Board.is_ground(net):
            return True
        return net != vdda and all(
            other != vdda for _r, _val, other in u.resistors(board, net)
        )

    @staticmethod
    def low_side_rds(st: Stage) -> float | None:
        """Typical on-resistance of the low-side FETs (drain on the switch node) in parallel; None without a model."""
        from . import find

        g = 0.0
        for q in st.fets:
            nets = {pin.clean_name: pin.net for pin in q.pins.values()}
            if nets.get("D") != st.sw:
                continue
            model = find(q)
            rds = model.ratings.get("rds_on") if model is not None else None
            if not rds:
                return None
            g += 1 / rds
        return 1 / g if g else None

    def zero_cross_ohms(self, part: Part, board: Board, st: Stage) -> float:
        """Resistance across which the zero-cross comparator reads the inductor current on SW.

        The low-side FET of the netlist at the typical on-resistance of
        its model; the stage's own figure where it has no model.
        """
        return self.low_side_rds(st) or self.stage_rds(st)[1]

    def uvlo(self, part: Part, an: Any) -> dict[str, Any] | None:
        en = u.pin_net(part, "EN")
        div = u.divider(an.board, en) if en else None
        if div is None:
            return None
        r, th, ih = div.ratio(), self.params["en_r"], self.params["i_en_hys"]
        par = div.parallel()
        on = Span(th.lo * r.lo, th.typ * r.nom, th.hi * r.hi)
        off = Span(
            (th.lo - ih.hi * par * 1.01) * r.lo,
            (th.typ - ih.typ * par) * r.nom,
            (th.hi - ih.lo * par * 0.99) * r.hi,
        )
        c = u.cap_total(an.board, en)
        return {
            "divider": div,
            "on": on,
            "off": off,
            "top_net": div.top_net,
            "tau": par * c.nom,
            "c": c,
        }

    def facts(self, part: Part, an: Any) -> dict[str, Any]:
        f = super().facts(part, an)
        if not f:
            return f
        board = an.board
        st: Stage = f["stage"]
        uv = self.uvlo(part, an)
        if uv:
            f["uvlo_on"], f["uvlo_off"], f["uvlo"] = uv["on"], uv["off"], uv
        cnfg = u.pin_net(part, "CNFG")
        chain = u.series_to_ground(board, cnfg) if cnfg else None
        if chain:
            f["r_cnfg"] = chain[0]
        if st.r_sense is not None and f["fsw"].nom > 0:
            rs = st.r_sense.nom
            f["l_ideal"] = f["vout"].nom * rs * 1e3 / (24 * f["fsw"].nom / 1e6) * 1e-6
            f["slope_i"] = self.slope_i(f["fsw"].nom, rs)
        # Compensation network on EXTCOMP: a series R-C to ground and a capacitor to ground
        comp = u.pin_net(part, "EXTCOMP")
        if comp:
            c_hf = u.cap_total(board, comp)
            rc = [
                (r, v, o)
                for r, v, o in u.resistors(board, comp)
                if not Board.is_ground(o)
            ]
            if len(rc) == 1:
                r_c, r_val, mid = rc[0]
                c_c = u.cap_total(board, mid)
                f["comp"] = {
                    "r": r_val.nominal,
                    "c": c_c.nom,
                    "c_hf": c_hf.nom,
                    "parts": f"{r_c.ref} {r_c.value.split()[0]} + {fmt(c_c.nom, 'F')}, {fmt(c_hf.nom, 'F')} to ground",
                }
                if st.r_sense is not None and c_c.nom > 0:
                    gm, gcs = self.params["gm"].typ, self.params["gcs"].typ
                    beta = self.params["vref"].typ / f["vout"].nom
                    c_eff = f["c_out_eff"].nom
                    f["fc_est"] = (
                        gm
                        * r_val.nominal
                        * beta
                        / (2 * math.pi * c_eff * gcs * st.r_sense.nom)
                    )
                    f["f_zero"] = 1 / (2 * math.pi * r_val.nominal * c_c.nom)
                    f["f_pole"] = (
                        1 / (2 * math.pi * r_val.nominal * c_hf.nom)
                        if c_hf.nom > 0
                        else None
                    )
        f["fets"] = st.fets
        # Reverse inductor current the low-side FET sinks at most, A: none in diode emulation, and in forced PWM
        # the zero-cross threshold of table 7.5 over its on-resistance.
        f["i_reverse"] = (
            self.params["vzc_dis"].typ / self.zero_cross_ohms(part, board, st)
            if self.forced_pwm(part, board)
            else 0.0
        )
        boot = u.pin_net(part, "CBOOT")
        if boot:
            f["c_boot"] = u.cap_total(board, boot, st.sw)
        return f

    def own_checks(self, part: Part, an: Any, f: dict[str, Any]) -> list[Result]:
        out: list[Result] = []
        who = f"{part.ref} {part.value} ({part.address})"
        fsw = f["fsw"]
        ok = 100e3 <= fsw.lo and fsw.hi <= 2.2e6
        out.append(
            Result(
                "",
                f"{who}: switching frequency in range",
                PASS if ok else FAIL,
                fsw.text("Hz"),
                "100 kHz to 2.2 MHz",
                f"{DOC}, 8.3.5",
                "",
                "" if ok else STOPS,
            )
        )
        if "r_cnfg" in f:
            r = f["r_cnfg"]
            ok = 28.7e3 <= r.lo and r.hi <= 31e3
            out.append(
                Result(
                    "",
                    f"{who}: CNFG resistor selects single phase, no spread spectrum",
                    PASS if ok else FAIL,
                    r.text("Ohm"),
                    "28.7 kOhm to 31 kOhm (option 1 window)",
                    f"{DOC}, table 7.5 (RCNFG-OPT1) and table 8-2",
                    "The data sheet is not consistent on the nominal value: table 8-2 says 29.9 kOhm, table 7.5 29.4 kOhm typ, the application schematic shows 24.9 kOhm. The window of table 7.5 is what the part is tested to.",
                    "" if ok else STOPS,
                )
            )
        if "uvlo_on" in f:
            on, off = f["uvlo_on"], f["uvlo_off"]
            uv = f["uvlo"]
            rail = an.rail(uv["top_net"])
            note = f"{uv['divider'].describe()} from {uv['top_net']}: on = VEN x (1 + Rtop/Rbot), off = (VEN - IHYS x Rtop||Rbot) x (1 + Rtop/Rbot); VEN 0.95 / 1.0 / 1.05 V, IHYS 8 / 10 / 12 uA. Filter {fmt(uv['tau'], 's')} with {fmt(uv['c'].nom, 'F')} on EN."
            if rail is not None:
                ok = on.hi < rail.vmin
                out.append(
                    Result(
                        "",
                        f"{who}: turn-on voltage below the lowest input",
                        PASS if ok else FAIL,
                        f"on {on.text('V')}",
                        f"< {rail.vmin:g} V (lowest {uv['top_net']})",
                        f"{DOC}, 8.3.3 equations 2 and 3",
                        note,
                        "" if ok else STOPS,
                    )
                )
            out.append(
                Result(
                    "",
                    f"{who}: turn-off voltage",
                    INFO,
                    f"off {off.text('V')}",
                    "",
                    f"{DOC}, 8.3.3",
                    note,
                )
            )
        if "l_ideal" in f:
            st: Stage = f["stage"]
            ind, vin, v = f["l"], f["vin"], f["vout"]
            se = f["slope_i"]
            # Quality factor of the sampling double pole at the highest duty cycle (Ridley): Q = 1 / (pi (mc D' - 0.5))
            d = v.nom / vin.lo
            m1 = (vin.lo - v.nom) / ind.lo
            mc = 1 + se / m1 if m1 > 0 else float("inf")
            q = (
                1 / (math.pi * (mc * (1 - d) - 0.5))
                if mc * (1 - d) > 0.5
                else float("inf")
            )
            ok = q < 1.5
            out.append(
                Result(
                    "",
                    f"{who}: slope compensation",
                    PASS if ok else FAIL,
                    f"Q = {q:.2f} of the half-switching-frequency pole pair at {vin.lo:g} V in (duty {d:.2f})",
                    "Q < 1.5 (no sub-harmonic oscillation: Q finite; well damped below about 1)",
                    f"{DOC}, 8.3.11 equation 9; R. Ridley, sampled-data model of current-mode control",
                    f"Internal ramp equal to the down-slope of a {fmt(f['l_ideal'], 'H')} inductor (equation 9 with {fmt(st.r_sense.nom, 'Ohm')}); fitted {st.inductor.ref} {fmt(ind.nom, 'H')}.",
                    "" if ok else STOPS,
                )
            )
        if "comp" in f and "fc_est" in f:
            c = f["comp"]
            pole = f"{fmt(f['f_pole'], 'Hz')}" if f.get("f_pole") else "none"
            out.append(
                Result(
                    "",
                    f"{who}: compensation (estimate; the loop is measured in cs sim analog)",
                    INFO,
                    f"crossover about {fmt(f['fc_est'], 'Hz')}, zero {fmt(f['f_zero'], 'Hz')}, pole {pole}",
                    "",
                    f"{DOC}, 8.3.10; crossover = gm x Rcomp x (VREF/VOUT) / (2 pi Cout GCS RS)",
                    f"{c['parts']}; output capacitance {fmt(f['c_out_eff'].nom, 'F')} at DC bias",
                )
            )
        for q in f.get("fets", []):
            m = an.model(q)
            if m is None:
                continue
            drive = m.ratings.get("vgs_drive")
            if drive is not None:
                ok = drive <= self.params["vcc"].lo
                out.append(
                    Result(
                        "",
                        f"{who}: gate drive of {q.ref} {q.value}",
                        PASS if ok else FAIL,
                        f"RDS(on) specified at {drive:g} V gate drive",
                        f"<= {self.params['vcc'].lo:g} V (lowest VCC)",
                        f"{DOC}, 8.3.14; {m.doc}",
                        "",
                        "" if ok else STOPS,
                    )
                )
            vds = m.ratings.get("vds_max")
            if vds is not None and "vin" in f:
                ok = f["vin"].hi <= 0.8 * vds
                out.append(
                    Result(
                        "",
                        f"{who}: drain rating of {q.ref} {q.value}",
                        PASS if ok else WARN,
                        f"{f['vin'].hi:g} V highest input",
                        f"<= {0.8 * vds:g} V (80 % of {vds:g} V, room for switch-node ringing)",
                        m.doc,
                        "The ringing itself depends on the layout and is not simulated.",
                        "" if ok else MARGIN,
                    )
                )
        if "c_boot" in f and f.get("fets"):
            qg = max(
                (
                    an.model(q).ratings.get("qg", 0.0)
                    for q in f["fets"]
                    if an.model(q) is not None
                ),
                default=0.0,
            )
            if qg and f["c_boot"].lo > 0:
                dv = qg / f["c_boot"].lo
                ok = dv <= 0.3
                out.append(
                    Result(
                        "",
                        f"{who}: bootstrap capacitor",
                        PASS if ok else WARN,
                        f"{f['c_boot'].text('F')}: {dv * 1e3:.0f} mV droop per cycle for {fmt(qg, 'C')} gate charge",
                        "<= 300 mV (100 mV to 300 mV recommended)",
                        f"{DOC}, 8.3.14 equation 12",
                        "",
                        "" if ok else MARGIN,
                    )
                )
        return out

    # ------------------------------------------------------------ SPICE

    def spice_enable(self, part: Part, deck: Any, x: str) -> str:
        p = lambda key: deck.p(part, key)  # noqa: E731
        en, vin = deck.n(part, "EN"), deck.n(part, "VIN")
        vcc, vdda = deck.n(part, "VCC"), deck.n(part, "VDDA")
        th = p("en_r")
        blocks.comparator(deck, f"{x}_en", en, "0", f"{x}_en", th, th - 0.005, 2e-6)
        blocks.comparator(deck, f"{x}_sdn", en, "0", f"{x}_sdn", 0.5, 0.45, 2e-6)
        # Hysteresis current out of EN while enabled; it needs the bias supply
        deck.add(
            f"B{x}_ihys 0 {en} I = v({x}_en)*{p('i_en_hys'):.6g}*min(max(v({vin})/2, 0), 1)",
            f"R{x}_en {en} 0 1g",
        )
        # VCC regulator: on above the shutdown threshold, dropout 0.3 V, 170 mA limit as 8 Ohm
        deck.add(
            f"B{x}_vcc {x}_vcci 0 V = v({x}_sdn)*min(max(v({vin}) - 0.3, 0), {p('vcc'):.6g})",
            f"R{x}_vcc {x}_vcci {vcc} 8",
            f"R{x}_vdda {vcc} {vdda} 20",
        )
        uv = p("vcc_uvlo_r")
        blocks.comparator(deck, f"{x}_uv", vcc, "0", f"{x}_uv", uv, uv - 0.148, 5e-6)
        return f"v({x}_en)*v({x}_uv)"

    def spice_pg_supply(self, part: Part, deck: Any, x: str) -> str:
        return deck.n(part, "VCC")

    def command_limit(self, lim: float, half_ripple: str) -> str:
        return f"{lim:.6g}"  # the command is the peak current

    def hiccup_times(self, fsw: float) -> tuple[float, float]:
        return 512 / fsw, 16384 / fsw

    def spice_fb(self, part: Part, deck: Any, st: Stage, vref: float) -> str:
        # The real loop: the error amplifier reads the FB pin, with whatever the netlist puts on it.
        fb = deck.n(part, "FB")
        deck.add(f"R{part.ref.lower()}_fb {fb} 0 1g")
        return f"v({fb})"

    def _rs(self, part: Part, deck: Any, st: Stage) -> float:
        g = sum(1 / deck.value(r)[0] for r in st.sense)
        return 1 / g

    def spice_averaged(self, part: Part, deck: Any, st: Stage) -> None:
        if st.r_sense is None:
            raise NotImplementedError(
                f"{part.ref}: no sense resistors between the inductor and VOUT"
            )
        rs = self._rs(part, deck, st)
        deck.settings.setdefault(f"{part.address}.ilim", deck.p(part, "vcs_th") / rs)
        super().spice_averaged(part, deck, st)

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
        p = lambda key: deck.p(part, key)  # noqa: E731
        comp = deck.n(part, "EXTCOMP")
        rs = self._rs(part, deck, st)
        k = 1 / (p("gcs") * rs)  # A per V on COMP
        deck.add(
            f"B{x}_ea 0 {comp} I = v({x}_run) > 0.5 ? min(max({p('gm'):.6g}*(({ref}) - ({fb})), -180u), 180u) : 0",
            f"R{x}_ea {comp} 0 20meg",
            # COMP clamps: 2.1 V at the top, ground at the bottom, held at ground while off
            f"B{x}_cl {comp} 0 I = max(v({comp}) - 2.1, 0)*0.1 + min(v({comp}), 0)*0.1 + (v({x}_run) > 0.5 ? 0 : v({comp})*0.01)",
            # The command is what COMP asks for; its two clamps bound it (2.1 V, and ground: a peak of -0.3 V x k).
            # The current limit is a separate comparator on the sense voltage itself (8.3.12.1) and acts on the
            # duty cycle, see spice_duty.  The command is a peak: the average current lies below it by the slope
            # ramp and half the ripple, so a clamp here does not bound the inductor current.  What bounds the
            # reverse current is the zero-cross comparator on the switch node, see spice_switch_node.
            f"B{x}_icr {x}_icr 0 V = (v({comp}) - 0.3)*{k:.6g}",
            f"B{x}_ic {x}_ic 0 V = v({x}_run) > 0.5 ? min(v({x}_icr), {(2.1 - 0.3) * k:.6g}) : 0",
        )

    # Not used by this model (the generic loop's figure): the reverse current is limited where the part limits it,
    # by the zero-cross threshold over the low-side FET (facts["i_reverse"]).
    negative_limit = math.inf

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
        """The switch node with the zero-cross comparator: the inductor current does not fall below a floor.

        Diode emulation switches the low-side FET off when the current
        through it reverses; the switch node is then at neither rail and
        the inductor current stays at zero.  Averaged, that is a switch
        node whose voltage is the duty cycle times the input, or what
        holds the current at the floor, whichever is higher.  The current
        is led to the floor with a fifth of the switching frequency as
        bandwidth, like the generic inner loop leads it to its command.

        The floor is zero from every start until the first HO pulse
        (8.4.2: diode emulation is engaged at a pre-biased start-up).
        With PFM/SYNC at ground the zero-cross threshold then goes from
        VZC-SW to VZC-DIS in ``zc_cycles`` switching cycles (table 7.5; a
        straight line is assumed for the "gradual change" of 8.4.2), and
        the floor is that threshold over the low-side on-resistance.
        With PFM/SYNC at VDDA the floor stays at zero.

        The input carries the inductor current for the part of the period
        the node is at the input: the node voltage over the input voltage.
        """
        d_vin = f"v({x}_d)*v({vin})"
        if deck.variant(part, "avg") == "ac":
            return d_vin, f"v({x}_d)"  # small signal around a forward current
        p = lambda key: deck.p(part, key)  # noqa: E731
        board = deck.board
        if self.forced_pwm(part, board):
            r_zc = self.zero_cross_ohms(part, board, st)
            v0, v1 = p("vzc_sw"), p("vzc_dis")
            if self.low_side_rds(st) is None:
                deck.notes.append(
                    f"{part.ref}: no on-resistance on file for the low-side FET; reverse-current limit of forced PWM with {fmt(r_zc, 'Ohm')}"
                )
            deck.add(
                # The first HO pulse of this start: a latch, cleared while the controller is off.
                f"B{x}_ho 0 {x}_ho I = v({x}_run) > 0.5 ? (v({x}_dr) > 1m ? (1 - v({x}_ho))*1m : 0) : -v({x}_ho)*1m",
                f"C{x}_ho {x}_ho 0 1n",
                f"R{x}_ho {x}_ho 0 1e12",
                # Progress of the change to forced PWM, 0 to 1 in zc_cycles switching cycles after that pulse.
                f"B{x}_zc 0 {x}_zc I = v({x}_run) > 0.5 ? ((v({x}_ho) > 0.5) && (v({x}_zc) < 1) ? {fsw / p('zc_cycles') * 1e-6:.6g} : 0) : -v({x}_zc)*0.1",
                f"C{x}_zc {x}_zc 0 1u",
                f"R{x}_zc {x}_zc 0 1e12",
                # Floor of the inductor current, A: the zero-cross threshold over the low-side FET, never above zero.
                f"B{x}_ifl {x}_ifl 0 V = -max({v0:.6g} + {v1 - v0:.6g}*min(max(v({x}_zc), 0), 1), 0)/{r_zc:.6g}",
            )
        else:
            deck.add(f"V{x}_ifl {x}_ifl 0 DC 0")
        wf = 2 * math.pi * fsw / 5
        deck.add(
            f"B{x}_th {x}_th 0 V = max({d_vin}, min(v({mid}) + i(V{x}_sns)*{r_series:.6g}"
            f" + {l_val * wf:.6g}*(v({x}_ifl) - i(V{x}_sns)), v({vin})))"
        )
        return f"v({x}_th)", f"v({x}_th)/max(v({vin}), 0.5)"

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
    ) -> str:  # noqa: PLR0913
        rs = self._rs(part, deck, st)
        se = self.slope_i(fsw, rs)
        lim = float(deck.setting(f"{part.address}.ilim", deck.p(part, "vcs_th") / rs))
        t = 1 / fsw
        up = f"max(v({vin})-v({out}), 0.05)/{2 * l_val:.6g}"  # half the up-slope of the inductor current, A/s
        deck.add(
            # PWM comparator: peak command = average current + slope ramp at the end of the on-time + half the ripple
            f"B{x}_dpwm {x}_dpwm 0 V = (v({x}_ic) - i(V{x}_sns))/({t:.6g}*({se:.6g} + {up}))",
            # Current limit comparator: the peak of the sensed current itself, without the slope ramp (8.3.12.1)
            f"B{x}_dcl {x}_dcl 0 V = ({lim:.6g} - i(V{x}_sns))/({t:.6g}*{up})",
        )
        return f"min(v({x}_dpwm), v({x}_dcl))"

    def spice_in_limit(self, x: str, lim_cmd: str) -> str:
        return f"v({x}_dcl) < v({x}_dpwm)"

    def spice_extras(self, part: Part, deck: Any, st: Stage, x: str) -> None:
        for name in ("RT", "CNFG", "ISNS+", "CBOOT", "HO", "LO"):
            net = u.pin_net(part, name)
            if net:
                deck.add(
                    f"R{x}_lk_{name.lower().replace('+', 'p')} {deck.node(net)} 0 1g"
                )


# The base class reads the rising thresholds from ``params``; LM5148 gives falling UV and rising OV with hysteresis.
LM5148.params["pg_r"] = Param.of(
    0.936,
    0.956,
    0.976,
    "power-good undervoltage trip plus 3.6 % hysteresis",
    tracks="pg_f",
)
LM5148.params["pg_ov_f"] = Param.of(
    1.046,
    1.066,
    1.086,
    "power-good overvoltage trip less 3.4 % hysteresis",
    tracks="pg_ov_r",
)
LM5148.params["isd"] = Param.of(2.3e-6, 2.3e-6, 3.8e-6, "shutdown current, table 7.5")

__all__ = ["LM5148", "INFO"]
