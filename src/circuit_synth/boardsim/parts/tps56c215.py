"""Texas Instruments TPS56C215: 17 V, 12 A synchronous step-down converter (D-CAP3)."""

from __future__ import annotations

from typing import Any

import numpy as np

from ..netlist import Board, Part
from ..results import FAIL, INFO, MARGIN, PASS, STOPS, WARN, Result
from ..spice import blocks
from ..values import fmt
from . import _util as u
from ._util import Span
from .base import Fidelity, Param, register
from .buck import BuckModel, Stage
from .pindata import tps56c215 as data

DOC = data.DOC

# Table 6-3: (RM_L ohm, RM_H ohm) -> (light-load mode, current limit option, frequency Hz)
MODE_TABLE = (
    (5.1e3, 300e3, "FCCM", "ILIM-1", 400e3),
    (10e3, 200e3, "FCCM", "ILIM", 400e3),
    (20e3, 160e3, "FCCM", "ILIM-1", 800e3),
    (20e3, 120e3, "FCCM", "ILIM", 800e3),
    (51e3, 200e3, "FCCM", "ILIM-1", 1200e3),
    (51e3, 180e3, "FCCM", "ILIM", 1200e3),
    (51e3, 150e3, "DCM", "ILIM-1", 400e3),
    (51e3, 120e3, "DCM", "ILIM", 400e3),
    (51e3, 91e3, "DCM", "ILIM-1", 800e3),
    (51e3, 82e3, "DCM", "ILIM", 800e3),
    (51e3, 62e3, "DCM", "ILIM-1", 1200e3),
    (51e3, 51e3, "DCM", "ILIM", 1200e3),
)
VALLEY = {"ILIM-1": (9.775, 11.5, 13.225), "ILIM": (11.73, 13.8, 15.87)}  # A, table 5.5
RATED = {"ILIM-1": 10.0, "ILIM": 12.0}
# Table 7-2: recommended inductance by output voltage, per frequency
L_TABLE = {
    400e3: ((0.6, 0.68e-6), (1.2, 1.2e-6), (3.3, 2.4e-6), (5.5, 3.3e-6)),
    800e3: ((0.6, 0.47e-6), (1.2, 0.68e-6), (3.3, 1.5e-6), (5.5, 2.4e-6)),
    1200e3: ((0.6, 0.33e-6), (1.2, 0.47e-6), (3.3, 1.2e-6), (5.5, 1.5e-6)),
}


@register
class TPS56C215(BuckModel):
    boot = ("BOOT", 5.2)  # from VREG5, 5.2 V max
    name = "TPS56C215"
    mpn = ("TPS56C215*",)
    doc = DOC
    summary = "3.8 V to 17 V, 12 A synchronous step-down converter, D-CAP3 control"
    pins = data.PINS
    divider_ok = ("EN", "MODE")
    pg_pin = "PGOOD"
    limit_kind = "valley"
    efficiency = 0.92
    rds = (7.8e-3, 3.2e-3)
    discharge = 500.0
    pg_delay = (200e-6, 20e-6)
    pg_valid_vin = 2.0
    pg_ron = 100.0  # not in the data sheet
    t_start = 200e-6  # two 100 us steps to read MODE after VREG5 is up (6.3.4)
    hiccup_fb = 0.7
    negative_limit = 4.0
    cout_range = (88e-6, 500e-6)
    cout_source = f"{DOC}, table 7-2 (COUT min / max for 3.3 V and 5.5 V outputs)"
    params = {
        "vref": Param.of(0.594, 0.600, 0.606, "VFB over -40 to 150 degC, table 5.5"),
        "en_r": Param.of(1.175, 1.225, 1.3, "VENH, table 5.5"),
        "en_f": Param.of(1.025, 1.104, 1.15, "VENL, table 5.5", tracks="en_r"),
        "i_en1": Param.of(
            0.35e-6, 1.91e-6, 2.95e-6, "EN pull-up current at VEN = 1.0 V, table 5.5"
        ),
        "i_en2": Param.of(
            3e-6, 4.197e-6, 5.5e-6, "EN pull-up current at VEN = 1.3 V, table 5.5"
        ),
        "iss": Param.of(4.9e-6, 6e-6, 7.1e-6, "soft-start charge current, table 5.5"),
        "uvlo_r": Param.of(
            4.1,
            4.25,
            4.4,
            "VREG5 UVLO rising: 4.25 V typ, no limits given (+/-0.15 V used)",
        ),
        "uvlo_f": Param.of(
            3.37,
            3.52,
            3.67,
            "VREG5 UVLO falling: 3.52 V typ, no limits given (+/-0.15 V used)",
            tracks="uvlo_r",
        ),
        "fsw_tol": Param.of(
            0.9,
            1.0,
            1.1,
            "on-time 310 / 340 / 380 ns at 12 V in, 3.3 V out, 800 kHz (table 5.5): about +/-10 %",
        ),
        "pg_r": Param.of(
            0.91,
            0.93,
            0.95,
            "PGOOD threshold, VFB rising (good): 93 % typ, no limits given (+/-2 % used)",
        ),
        "pg_f": Param.of(
            0.82,
            0.84,
            0.86,
            "PGOOD threshold, VFB falling (fault): 84 % typ, no limits given (+/-2 % used)",
            tracks="pg_r",
        ),
        "pg_ov_r": Param.of(
            1.14, 1.16, 1.18, "PGOOD threshold, VFB rising (fault): 116 % typ"
        ),
        "pg_ov_f": Param.of(
            1.06,
            1.08,
            1.10,
            "PGOOD threshold, VFB falling (good): 108 % typ",
            tracks="pg_ov_r",
        ),
        "vreg5": Param.of(4.58, 4.7, 4.83, "VREG5 output, table 5.5"),
        "toff_min": Param.of(310e-9, 310e-9, 310e-9, "minimum off-time, table 5.5"),
        "ton_min": Param.of(60e-9, 60e-9, 60e-9, "minimum on-time, typ"),
        "iq": Param.of(
            146e-6, 146e-6, 300e-6, "supply current, enabled, not switching: 146 uA typ"
        ),
        "isd": Param.of(7e-6, 9.3e-6, 15e-6, "shutdown current: 9.3 uA typ"),
    }
    fidelity = Fidelity(
        "averaged",
        captures=(
            "EN thresholds with the pin's pull-up currents (so a divider on EN starts and stops where equations 4 and 5 put it)",
            "VREG5 regulator and its UVLO, start delay, soft start from the capacitor on SS (6 uA), limited by the internal 1.2 ms ramp",
            "valley current limit of the option MODE selects, shutdown after one soft-start time below 70 % and restart after fourteen",
            "PGOOD window (93 % / 84 %, 116 % / 108 %) with its 200 us delay, open drain; 500 Ohm output discharge while off",
            "the inductor and output capacitors of the netlist; input current from the output power",
        ),
        omits=(
            "the D-CAP3 loop itself: the outer loop is a generic one tuned to the output capacitance, so loop stability and the exact shape of a load-step response are not from this model",
            "switching ripple, pulse skipping (DCM options), the frequency change during load transients",
            "PGOOD pull-down strength (not in the data sheet; 100 Ohm assumed), thermal shutdown",
        ),
        figures=(
            "table 5.5 Electrical Characteristics",
            "6.3.4 table 6-3 (MODE)",
            "6.3.5 equation 3 (soft start)",
            "6.3.6 equations 4 and 5 (EN)",
            "6.3.7 power good",
            "6.3.8 current limit",
            "6.3.12 discharge",
        ),
    )

    # ------------------------------------------------------------ straps

    def mode(self, part: Part, board: Board) -> dict[str, Any] | None:
        net = u.pin_net(part, "MODE")
        div = u.divider(board, net) if net else None
        if div is None:
            return None
        lo, hi = div.bottom_val.nominal, div.top_val.nominal
        best = min(
            MODE_TABLE,
            key=lambda row: abs(np.log(row[0] / lo)) + abs(np.log(row[1] / hi)),
        )
        exact = abs(best[0] / lo - 1) < 0.02 and abs(best[1] / hi - 1) < 0.02
        return {
            "divider": div,
            "light_load": best[2],
            "ilim": best[3],
            "fsw": best[4],
            "exact": exact,
            "row": best,
            "top_net": div.top_net,
        }

    def forced_pwm(self, part: Part, board: Board) -> bool:
        m = self.mode(part, board)
        return m is None or m["light_load"] == "FCCM"

    def fsw(self, part: Part, board: Board) -> Span:
        m = self.mode(part, board)
        if m is None:
            return Span(0.0, 0.0, 0.0)
        tol = self.params["fsw_tol"]
        return Span(m["fsw"] * tol.lo, m["fsw"], m["fsw"] * tol.hi)

    def fsw_note(self, part: Part, board: Board) -> str:
        m = self.mode(part, board)
        return (
            f"MODE divider {m['divider'].describe()}: {m['light_load']}, {m['ilim']}, {m['fsw'] / 1e3:.0f} kHz (table 6-3); about +/-10 % from the on-time tolerance"
            if m
            else "no divider on MODE"
        )

    def limit(self, part: Part, board: Board, st: Stage) -> Span:
        m = self.mode(part, board)
        lo, typ, hi = VALLEY[m["ilim"] if m else "ILIM-1"]
        return Span(lo, typ, hi)

    def soft_start(self, part: Part, board: Board) -> Span:
        net = u.pin_net(part, "SS")
        c = u.cap_total(board, net) if net else Span(0, 0, 0)
        i = self.params["iss"]
        ext = Span(c.lo * 0.6 / i.hi, c.nom * 0.6 / i.typ, c.hi * 0.6 / i.lo)
        return Span(max(ext.lo, 1.2e-3), max(ext.nom, 1.2e-3), max(ext.hi, 1.2e-3))

    def en_window(self, part: Part, an: Any) -> dict[str, Any] | None:
        en = u.pin_net(part, "EN")
        div = u.divider(an.board, en) if en else None
        if div is None:
            return None
        r, par = div.ratio(), div.parallel()
        p = self.params
        start = Span(
            (p["en_r"].lo - p["i_en1"].hi * par) * r.lo,
            (p["en_r"].typ - p["i_en1"].typ * par) * r.nom,
            (p["en_r"].hi - p["i_en1"].lo * par) * r.hi,
        )
        stop = Span(
            (p["en_f"].lo - p["i_en2"].hi * par) * r.lo,
            (p["en_f"].typ - p["i_en2"].typ * par) * r.nom,
            (p["en_f"].hi - p["i_en2"].lo * par) * r.hi,
        )
        return {"divider": div, "start": start, "stop": stop, "top_net": div.top_net}

    def facts(self, part: Part, an: Any) -> dict[str, Any]:
        f = super().facts(part, an)
        if not f:
            return f
        m = self.mode(part, an.board)
        if m:
            f["mode"] = m
            f["light_load"], f["ilim_option"] = m["light_load"], m["ilim"]
            rated = RATED[m["ilim"]]
            f["iout_rated"] = rated
            if "ilim_out" in f:
                f["iout_max"] = min(rated, f["ilim_out"].lo)
        w = self.en_window(part, an)
        if w:
            f["en_start"], f["en_stop"], f["en"] = w["start"], w["stop"], w
        fb = u.pin_net(part, "FB")
        if fb:
            ff = [c for c in u.caps(an.board, fb) if c[2] == f["out_net"]]
            f["c_ff"] = sum(v.nominal for _p, v, _o in ff)
        return f

    def own_checks(self, part: Part, an: Any, f: dict[str, Any]) -> list[Result]:
        out: list[Result] = []
        who = f"{part.ref} {part.value} ({part.address})"
        m = f.get("mode")
        if m is None:
            out.append(
                Result(
                    "",
                    f"{who}: MODE strap",
                    FAIL,
                    "no divider on MODE",
                    "a divider from VREG5 (table 6-3)",
                    DOC,
                    "",
                    STOPS,
                )
            )
        else:
            vreg = u.pin_net(part, "VREG5")
            ok = m["exact"] and m["top_net"] == vreg
            what = f"{m['divider'].describe()} from {m['top_net']}: {m['light_load']}, {m['ilim']} ({RATED[m['ilim']]:g} A), {m['fsw'] / 1e3:.0f} kHz"
            out.append(
                Result(
                    "",
                    f"{who}: MODE strap",
                    PASS if ok else FAIL,
                    what,
                    "a row of table 6-3 (1 % resistors), divider fed from VREG5",
                    f"{DOC}, 6.3.4 table 6-3",
                    "The data sheet gives resistor pairs only, no voltage thresholds: only the listed pairs are known to work.",
                    "" if ok else STOPS,
                )
            )
            table = L_TABLE.get(m["fsw"])
            if table:
                want = float(
                    np.interp(
                        f["vout"].nom, [x for x, _ in table], [y for _, y in table]
                    )
                )
                ind = f["l"]
                ok = 0.7 * want <= ind.nom <= 1.4 * want
                out.append(
                    Result(
                        "",
                        f"{who}: inductance against the data sheet's table",
                        PASS if ok else WARN,
                        fmt(ind.nom, "H"),
                        f"about {fmt(want, 'H')} (table 7-2, interpolated for {f['vout'].nom:.2f} V at {m['fsw'] / 1e3:.0f} kHz; 0.7x to 1.4x accepted here)",
                        f"{DOC}, table 7-2",
                        "D-CAP3 relies on the inductor ripple: the table's values are what TI validated.",
                        "" if ok else MARGIN,
                    )
                )
        if "en" in f:
            w = f["en"]
            note = f"{w['divider'].describe()} from {w['top_net']}; start = (VENH - Ip1 x Rpar) x (1 + Rtop/Rbot), stop = (VENL - Ip2 x Rpar) x (1 + Rtop/Rbot), with the pin's pull-up current 1.91 uA below and 4.197 uA above the threshold (equations 4 and 5), over the data sheet limits and resistor tolerances"
            out.append(
                Result(
                    "",
                    f"{who}: start / stop voltage on {w['top_net']} set by the EN divider",
                    INFO,
                    f"starts above {f['en_start'].text('V')}, stops below {f['en_stop'].text('V')}",
                    "",
                    f"{DOC}, 6.3.6",
                    note,
                )
            )
            rail = an.rail(w["top_net"])
            if rail is not None:
                ok = f["en_start"].hi < rail.vmin
                out.append(
                    Result(
                        "",
                        f"{who}: start voltage below the lowest input",
                        PASS if ok else FAIL,
                        f"starts above {f['en_start'].text('V')}",
                        f"< {rail.vmin:.4g} V (lowest {w['top_net']})",
                        f"{DOC}, table 5.5 (VENH 1.175 to 1.3 V, EN pull-up current 0.35 to 2.95 uA at 1.0 V) and 6.3.6 equation 4",
                        note
                        + ". The highest start voltage is the one with VENH at its maximum and the pull-up current at its minimum: the larger the divider's resistance, the more of the threshold rides on that current.",
                        "" if ok else STOPS,
                        (
                            ""
                            if ok
                            else "a divider of lower resistance with the same ratio (the pull-up current then moves the threshold less), or a lower ratio"
                        ),
                    )
                )
        else:
            en = u.pin_net(part, "EN")
            pulls = (
                [(r, v) for r, v, o in u.resistors(an.board, en) if Board.is_ground(o)]
                if en
                else []
            )
            if pulls:
                r = 1 / sum(1 / v.hi for _r, v in pulls)
                v_float = self.params["i_en1"].hi * r
                ok = v_float < self.params["en_f"].lo
                out.append(
                    Result(
                        "",
                        f"{who}: EN pull-down holds the converter off",
                        PASS if ok else FAIL,
                        f"{v_float:.2f} V on EN from the pin's pull-up current (2.95 uA max) in {fmt(r, 'Ohm')}",
                        f"< {self.params['en_f'].lo:g} V (lowest turn-off threshold)",
                        f"{DOC}, table 5.5 and 6.3.6",
                        "A floating EN pin enables this converter: the pull-down must win against the pin's own pull-up current when the driver is absent or high impedance.",
                        "" if ok else STOPS,
                    )
                )
        if f["vout"].nom >= 3.0:
            c = f.get("c_ff", 0.0)
            ok = 100e-12 <= c <= 220e-12
            out.append(
                Result(
                    "",
                    f"{who}: feed-forward capacitor",
                    PASS if ok else WARN,
                    fmt(c, "F") if c else "none",
                    "100 pF to 220 pF across the upper feedback resistor",
                    f"{DOC}, table 7-2",
                    "",
                    "" if ok else MARGIN,
                )
            )
        vin = f.get("vin")
        if vin is not None:
            ok = vin.hi <= 17 and vin.lo >= 3.8
            out.append(
                Result(
                    "",
                    f"{who}: input voltage range",
                    PASS if ok else FAIL,
                    f"{vin.lo:.2f} V to {vin.hi:.2f} V",
                    "3.8 V to 17 V",
                    f"{DOC}, 5.3",
                    "",
                    "" if ok else STOPS,
                )
            )
        return out

    # ------------------------------------------------------------ SPICE

    def _soft_start_time(self, part: Part, deck: Any) -> float:
        c_ss = sum(
            deck.value(c)[0] for c, _v, _o in u.caps(deck.board, part.net("SS"), "GND")
        )
        return max(c_ss * 0.6 / deck.p(part, "iss"), 1.2e-3)

    def hiccup_for(self, part: Part, deck: Any, fsw: float) -> tuple[float, float]:
        tss = self._soft_start_time(part, deck)
        return tss, 14 * tss

    def spice_averaged(self, part: Part, deck: Any, st: Stage) -> None:
        m = self.mode(part, deck.board)
        lo, typ, hi = VALLEY[m["ilim"] if m else "ILIM-1"]
        from .base import Param as P

        value = deck.corner.param(part.address or part.ref, "ilim", P.of(lo, typ, hi))
        deck.settings.setdefault(f"{part.address}.ilim", value)
        super().spice_averaged(part, deck, st)

    def spice_enable(self, part: Part, deck: Any, x: str) -> str:
        p = lambda key: deck.p(part, key)  # noqa: E731
        en, vin, vreg = deck.n(part, "EN"), deck.n(part, "VIN"), deck.n(part, "VREG5")
        blocks.comparator(
            deck, f"{x}_en", en, "0", f"{x}_en", p("en_r"), p("en_f"), 2e-6
        )
        i1, i2 = p("i_en1"), p("i_en2")
        # Pull-up current out of EN (needs the input supply), larger above the threshold
        deck.add(
            f"B{x}_ien 0 {en} I = ({i1:.6g} + {max(i2 - i1, 0):.6g}*v({x}_en))*min(max(v({vin})/2, 0), 1)*min(max((5.5 - v({en}))/0.5, 0), 1)",
            f"R{x}_en {en} 0 1g",
        )
        # VREG5: on while EN is high; 150 mA limit as 6 Ohm
        deck.add(
            f"B{x}_vreg {x}_vregi 0 V = v({x}_en)*min(max(v({vin}) - 0.1, 0), {p('vreg5'):.6g})",
            f"R{x}_vreg {x}_vregi {vreg} 6",
        )
        blocks.comparator(
            deck, f"{x}_uv", vreg, "0", f"{x}_uv", p("uvlo_r"), p("uvlo_f"), 5e-6
        )
        return f"v({x}_en)*v({x}_uv)"

    def spice_pg_supply(self, part: Part, deck: Any, x: str) -> str:
        return deck.n(part, "VIN")

    def spice_reference(self, part: Part, deck: Any, x: str, vref: float) -> str:
        ss = deck.n(part, "SS")
        iss = deck.p(part, "iss")
        deck.add(
            # external soft start: 6 uA into the capacitor on SS, discharged while off
            f"B{x}_iss 0 {ss} I = v({x}_run) > 0.5 ? (v({ss}) < 2.5 ? {iss:.6g} : 0) : -v({ss})/200",
            f"R{x}_ssl {ss} 0 1g",
            # internal 1.2 ms ramp; the reference follows the lower of the two
            f"B{x}_ssi 0 {x}_ssi I = v({x}_run) > 0.5 ? (v({x}_ssi) < {1.25 * vref:.6g} ? {vref / 1.2e-3 * 1e-6:.6g} : 0) : -v({x}_ssi)*1m",
            f"C{x}_ssi {x}_ssi 0 1u",
            f"R{x}_ssi {x}_ssi 0 1e12",
            f"B{x}_ss {x}_ss 0 V = min(v({ss}), v({x}_ssi))",
        )
        return f"min(v({x}_ss), {vref:.6g})"

    def spice_extras(self, part: Part, deck: Any, st: Stage, x: str) -> None:
        for name in ("MODE", "BOOT"):
            net = u.pin_net(part, name)
            if net:
                deck.add(f"R{x}_lk_{name.lower()} {deck.node(net)} 0 1g")


__all__ = ["TPS56C215", "INFO"]
