"""Texas Instruments LM74800-Q1 ideal diode controller with load-disconnect switch.

Pin data, configuration arithmetic and a behavioural SPICE model, all from
the data sheet SNOSD95C (LM7480-Q1, rev. C, December 2020).
"""

from __future__ import annotations

from typing import Any

from ..netlist import Board, Part
from ..results import FAIL, INFO, MARGIN, PASS, STOPS, WARN, Result
from ..spice import blocks
from ..values import fmt
from . import _util as u
from .base import (
    ANALOG,
    GND,
    POWER_IN,
    POWER_OUT,
    Fidelity,
    Param,
    PartModel,
    PinSpec,
    RailOut,
    register,
)

DOC = "Texas Instruments SNOSD95C (LM7480-Q1 / LM74800-Q1), rev C, December 2020"
T75 = f"{DOC}, section 7.5 Electrical Characteristics"


@register
class LM74800(PartModel):
    name = "LM74800-Q1"
    mpn = ("LM74800*",)
    doc = DOC
    summary = "ideal diode controller driving back-to-back N-FETs: reverse polarity, reverse current, over-voltage cut-off, inrush limiting"

    pins = (
        PinSpec(
            "DGATE",
            ANALOG,
            note="gate drive of the ideal-diode FET; rated against pin A only (DGATE to A -0.3 to 15 V, 7.1)",
        ),
        PinSpec(
            "A",
            ANALOG,
            abs_max=70,
            abs_min=-65,
            note="anode sense, -65 to 70 V (7.1); 0.1 uF to GND (7.3)",
        ),
        PinSpec(
            "VSNS",
            ANALOG,
            abs_max=70,
            note="input of the VSNS-SW switch, -0.3 to 70 V (7.1)",
        ),
        PinSpec(
            "SW",
            ANALOG,
            abs_max=70,
            note="output of the VSNS-SW switch, 10 / 19.5 / 46 Ohm, open in shutdown (7.5)",
        ),
        PinSpec(
            "OV",
            ANALOG,
            abs_max=70,
            note="over-voltage comparator, rising 1.195 / 1.231 / 1.267 V, falling 1.091 / 1.13 / 1.159 V (7.5)",
        ),
        PinSpec(
            "EN/UVLO",
            ANALOG,
            abs_max=70,
            note="enable and UVLO comparators (7.5); may be tied to VS (9.3.4)",
        ),
        PinSpec("GND", GND),
        PinSpec(
            "HGATE",
            ANALOG,
            note="gate drive of the load switch; rated against OUT only (HGATE to OUT -0.3 to 15 V, 7.1)",
        ),
        PinSpec(
            "OUT",
            ANALOG,
            supply="VS",
            abs_max="min(70, VS+16.5)",
            note="source of the load switch; OUT to VS -65 to 16.5 V (7.1)",
        ),
        PinSpec(
            "VS",
            POWER_IN,
            op_min=3,
            op_max=65,
            abs_max=70,
            abs_min=-1,
            decap=100e-9,
            note="supply, 3 to 65 V operating (7.5), -1 to 70 V (7.1); 0.1 uF to GND (7.3)",
        ),
        PinSpec(
            "CAP",
            POWER_OUT,
            supply="VS",
            abs_max="VS+15",
            note="charge pump output; the capacitor goes to VS, not to GND (table 6-1)",
        ),
        PinSpec(
            "C",
            ANALOG,
            abs_max=70,
            note="cathode sense, -0.3 to 70 V; C to A -5 to 85 V (7.1)",
        ),
        PinSpec(
            "RTN",
            ANALOG,
            abs_max=0.3,
            abs_min=-65,
            note="exposed pad: must float (table 6-1, section 10.4)",
        ),
    )

    params = {
        "vs_por_r": Param.of(2.4, 2.6, 2.85, T75),
        "vs_por_f": Param.of(1.9, 2.1, 2.3, T75, tracks="vs_por_r"),
        "a_por_r": Param.of(2.2, 2.35, 2.6, T75),
        "a_por_f": Param.of(2.0, 2.2, 2.4, T75, tracks="a_por_r"),
        "en_f": Param.of(0.3, 0.67, 0.93, f"{T75}: V(ENF)"),
        "uvlo_r": Param.of(1.195, 1.231, 1.267, T75),
        "uvlo_f": Param.of(1.091, 1.132, 1.159, T75, tracks="uvlo_r"),
        "ov_r": Param.of(1.195, 1.231, 1.267, T75),
        "ov_f": Param.of(1.091, 1.13, 1.159, T75, tracks="ov_r"),
        "r_sw": Param.of(10, 19.5, 46, T75),
        "i_cap": Param.of(
            1.3e-3,
            2.7e-3,
            2.7e-3,
            f"{T75}: I(CAP) 1.3 mA min, 2.7 mA typ; no maximum is given, the typical value is used as the upper end",
        ),
        "cap_on": Param.of(
            11.0,
            12.2,
            13.2,
            f"{T75}: V(CAP)-V(VS) at which the pump turns on",
            tracks="cap_off",
        ),
        "cap_off": Param.of(
            11.9, 13.2, 14.1, f"{T75}: V(CAP)-V(VS) at which the pump turns off"
        ),
        "cap_uvlo_r": Param.of(5.4, 6.6, 7.9, T75),
        "cap_uvlo_f": Param.of(4.4, 5.5, 6.6, T75, tracks="cap_uvlo_r"),
        "i_hgate": Param.of(39e-6, 55e-6, 75e-6, f"{T75}: I(HGATE) source"),
        "i_hgate_sink": Param.of(
            0.168, 0.26, 0.26, f"{T75}: I(HGATE) sink 168 mA min, 260 mA typ"
        ),
        "v_hgate": Param.of(10.0, 11.1, 14.5, f"{T75}: V(HGATE)-V(OUT)"),
        "v_dgate": Param.of(10.0, 11.5, 13.0, f"{T75}: V(DGATE)-V(A)"),
        "ac_reg": Param.of(6.8e-3, 10.5e-3, 13.4e-3, f"{T75}: V(AC_REG)"),
        "ac_rev": Param.of(-6.4e-3, -4.5e-3, -1.3e-3, f"{T75}: V(AC_REV)"),
        "ac_fwd": Param.of(0.150, 0.177, 0.200, f"{T75}: V(AC_FWD)"),
        "i_dgate_reg": Param.of(
            8.4e-6,
            12.3e-6,
            12.3e-6,
            f"{T75}: I(DGATE) regulation sink 8.4 uA min, 12.3 uA typ",
        ),
        "t_dgate_off": Param.of(
            0.5e-6,
            0.5e-6,
            0.875e-6,
            f"{DOC}, 7.6: t(DGATE_OFF(dly)) 0.5 us typ, 0.875 us max",
        ),
        "t_dgate_on": Param.of(
            2.8e-6,
            2.8e-6,
            3.8e-6,
            f"{DOC}, 7.6: t(DGATE_ON(dly)) 2.8 us typ, 3.8 us max",
        ),
        "t_ov_off": Param.of(
            3.98e-6,
            3.98e-6,
            5.4e-6,
            f"{DOC}, 7.6: OV to HGATE off deglitch 3.98 us typ, 5.4 us max",
        ),
        "t_en_dly": Param.of(
            98e-6, 175e-6, 270e-6, f"{DOC}, 7.6 and equation 1: 175 us typ"
        ),
        "iq": Param.of(
            413e-6, 413e-6, 495e-6, f"{T75}: I(Q) 413 uA typ, 495 uA max at 24 V"
        ),
    }

    fidelity = Fidelity(
        "behavioural",
        captures=(
            "VS and A power-on resets, EN and UVLO comparators (enable / HGATE-only disable), with hysteresis",
            "charge pump: 2.7 mA into the CAP capacitor of the netlist, regulated between the on and off thresholds, CAP under-voltage lock-out and the 175 us driver enable delay (equation 1 results from these)",
            "DGATE: regulation of the forward drop at V(AC_REG) with the 12.3 uA regulation sink, 20 mA source, fast turn-off at V(AC_REV) after t(DGATE_OFF), turn-on again at V(AC_FWD) after t(DGATE_ON), gate clamped at V(DGATE)-V(A)",
            "HGATE: 55 uA source up to V(HGATE)-V(OUT), 260 mA pull-down to OUT on over-voltage, UVLO or shutdown, with the over-voltage deglitch",
            "over-voltage comparator on OV with its two thresholds; VSNS-SW switch resistance, open in shutdown",
            "supply current I(Q) on VS",
            "every threshold, current and delay as a corner parameter with the data sheet's minimum and maximum",
        ),
        omits=(
            "small-signal behaviour of the DGATE regulation amplifier: the source side is a transconductance that reaches the 20 mA peak at 100 mV of forward drop (the data sheet's test point); the loop's bandwidth is not specified and not modelled",
            "how the part settles into regulation at almost no load: with under a milliampere through the diode FET and V(AC_REV) at its -1.3 mV limit the model turns the FET on at V(AC_FWD), trips the reverse comparator on the recharge current and repeats (a 0.2 to 0.35 V sawtooth at about 30 kHz on the cathode until the load arrives); whether the part does the same is not in the data sheet, and such runs are slow",
            "the weaker gate drive between VS = 3 V and 5 V (7 V minimum instead of 10 V)",
            "leakage currents of OV, EN/UVLO, A, C and OUT (nA to uA), the charge pump's own ripple and its input current beyond I(Q)",
            "behaviour beyond the absolute maximum ratings (clamping of the pins, avalanche)",
            "temperature",
        ),
        figures=(
            "7.5 Electrical Characteristics",
            "7.6 Switching Characteristics",
            "9.3.1 equation 1 and figure 9-1",
            "9.3.2 to 9.3.4",
        ),
    )

    conversion = "switch"

    # ------------------------------------------------------------ what the netlist configures

    def rails(self, part: Part, an: Any) -> list[RailOut]:
        """The protected rail: the input behind the two FETs (pins C / VS, then OUT).

        The drop is the two channel resistances at the board's current,
        tens of millivolts; 0.1 V is allowed for it at the low end.  The top
        end is the input's own maximum: the over-voltage cut-off opens the
        switch, it does not regulate.
        """
        src_net = u.pin_net(part, "A")
        src = an.rails.get(src_net) if src_net else None
        if src is None:
            return []
        out = []
        for pin_name, what in (
            ("C", "the ideal-diode FET"),
            ("OUT", "the ideal-diode FET and the switch"),
        ):
            net = u.pin_net(part, pin_name)
            if net and net != src_net and not Board.is_ground(net):
                out.append(
                    RailOut(
                        net,
                        src.vmin - 0.1,
                        src.vnom - 0.02,
                        src.vmax,
                        src_net,
                        f"{src_net} behind {what} of {part.ref}",
                    )
                )
        return out

    def across(self, part: Part, an: Any) -> dict[tuple[str, str], tuple[float, str]]:
        """The charge pump capacitor between CAP and VS carries the pump voltage, not the input voltage."""
        cap, vs = u.pin_net(part, "CAP"), u.pin_net(part, "VS")
        if cap and vs:
            return {
                (cap, vs): (
                    self.params["cap_off"].hi,
                    f"charge pump: V(CAP)-V(VS) up to {self.params['cap_off'].hi:g} V (7.5)",
                )
            }
        return {}

    def facts(self, part: Part, an: Any) -> dict[str, Any]:
        board: Board = an.board
        out: dict[str, Any] = {}
        ov, sw = u.pin_net(part, "OV"), u.pin_net(part, "SW")
        if ov and sw:
            div = u.divider(board, ov, sw)
            if div:
                k = div.ratio()
                r, f = self.params["ov_r"], self.params["ov_f"]
                out["ov_divider"] = div
                out["ov_trip"] = u.Span(r.lo * k.lo, r.typ * k.nom, r.hi * k.hi)
                out["ov_release"] = u.Span(f.lo * k.lo, f.typ * k.nom, f.hi * k.hi)
                out["ov_ladder"] = div.top_val.nominal + div.bottom_val.nominal
                c_ov = u.cap_total(board, ov)
                out["ov_filter"] = div.parallel() * c_ov.nom
        en, vs = u.pin_net(part, "EN/UVLO"), u.pin_net(part, "VS")
        out["always_on"] = bool(en and vs and en == vs)
        cap = u.pin_net(part, "CAP")
        if cap and vs:
            c = u.cap_total(board, cap, vs)
            out["c_cap"] = c
            i = self.params["i_cap"]
            uv = self.params["cap_uvlo_r"]
            out["t_drv_en"] = u.Span(
                175e-6 + c.lo * uv.lo / i.hi,
                175e-6 + c.nom * uv.typ / i.typ,
                175e-6 + c.hi * uv.hi / i.lo,
            )
        hgate = u.pin_net(part, "HGATE")
        if hgate:
            # Slew capacitor: behind a series resistor from HGATE, to ground.
            for res, val, far in u.resistors(board, hgate):
                c = u.cap_total(board, far)
                if c.nom > 0:
                    ih = self.params["i_hgate"]
                    out["c_dvdt"] = c
                    out["r_gate"] = val.nominal
                    out["slew"] = u.Span(ih.lo / c.hi, ih.typ / c.nom, ih.hi / c.lo)
        fets = []
        for pin_name in ("DGATE", "HGATE"):
            net = u.pin_net(part, pin_name)
            if net:
                fets += u.partner(board, net, "G")
        out["fets"] = fets
        return out

    def checks(self, part: Part, an: Any) -> list[Result]:
        f = an.facts(part)
        who = f"{part.ref} {part.value}"
        out: list[Result] = []
        vin_max = max(
            (r.vmax for r in an.rails.values() if r.origin.startswith("input")),
            default=None,
        )
        if "ov_trip" in f:
            trip, rel, div = f["ov_trip"], f["ov_release"], f["ov_divider"]
            note = f"{div.describe()} from SW; thresholds {T75}. Resistor tolerances from the values."
            if vin_max is not None:
                ok = trip.lo > vin_max
                out.append(
                    Result(
                        "",
                        f"{who}: over-voltage cut-off above the input range",
                        PASS if ok else FAIL,
                        f"cut-off {trip.text('V')}",
                        f"> {vin_max:g} V (highest input)",
                        f"{T75}; input range from board.toml",
                        note,
                        "" if ok else STOPS,
                    )
                )
                ok = rel.lo > vin_max
                out.append(
                    Result(
                        "",
                        f"{who}: over-voltage release above the input range",
                        PASS if ok else WARN,
                        f"release {rel.text('V')}",
                        f"> {vin_max:g} V (highest input)",
                        f"{T75}; input range from board.toml",
                        note
                        + " After a trip the switch closes again only below the release voltage: with a release below the top of the input range, an input at the top of its range stays cut off after a surge until it has dipped below the release voltage.",
                        "" if ok else MARGIN,
                        (
                            ""
                            if ok
                            else "raise the divider ratio so that the lowest release voltage is above the highest input, if the cut-off may then still protect what is behind it"
                        ),
                    )
                )
            else:
                out.append(
                    Result(
                        "",
                        f"{who}: over-voltage cut-off / release",
                        INFO,
                        f"{trip.text('V')} / {rel.text('V')}",
                        "",
                        T75,
                        note,
                    )
                )
            ok = f["ov_ladder"] < 120e3
            out.append(
                Result(
                    "",
                    f"{who}: over-voltage ladder resistance",
                    PASS if ok else WARN,
                    fmt(f["ov_ladder"], "Ohm"),
                    "< 120 kOhm",
                    f"{DOC}, section 10.2.3.5",
                    "The data sheet sizes the ladder for 1 uA of OV leakage.",
                    "" if ok else MARGIN,
                )
            )
        if "c_cap" in f:
            ciss = [
                an.model(q).ratings.get("ciss_max") or an.model(q).ratings.get("ciss")
                for q in f["fets"]
                if an.model(q) is not None
            ]
            need = max(100e-9, 10 * sum(c for c in ciss if c))
            c = f["c_cap"]
            ok = c.lo >= need
            out.append(
                Result(
                    "",
                    f"{who}: charge pump capacitor",
                    PASS if ok else FAIL,
                    c.text("F"),
                    f">= {fmt(need, 'F')} (10 x Ciss of the FETs, 0.1 uF minimum)",
                    f"{DOC}, section 10.2.3.2",
                    f"Ciss of {', '.join(q.ref for q in f['fets'])}: {', '.join(fmt(x, 'F') for x in ciss if x)}",
                    "" if ok else MARGIN,
                )
            )
            out.append(
                Result(
                    "",
                    f"{who}: gate driver enable delay",
                    INFO,
                    f["t_drv_en"].text("s"),
                    "",
                    f"{DOC}, equation 1",
                    "175 us + C(CAP) x V(CAP_UVLOR) / I(CAP)",
                )
            )
        if "slew" in f:
            out.append(
                Result(
                    "",
                    f"{who}: output slew rate during soft start",
                    INFO,
                    f["slew"].text("V/s"),
                    "",
                    f"{DOC}, equation 2",
                    f"I(HGATE) 39 / 55 / 75 uA into {f['c_dvdt'].text('F')} behind {fmt(f['r_gate'], 'Ohm')}; nominal capacitance, no DC-bias loss",
                )
            )
        for q in f.get("fets", []):
            m = an.model(q)
            vgs = m.ratings.get("vgs_max") if m else None
            if vgs is not None:
                ok = vgs >= 15
                out.append(
                    Result(
                        "",
                        f"{who}: gate rating of {q.ref} {q.value}",
                        PASS if ok else FAIL,
                        f"+/-{vgs:g} V",
                        ">= 15 V",
                        f"{DOC}, section 7.3 (external MOSFET VGS rating)",
                        "",
                        "" if ok else STOPS,
                    )
                )
        rtn = [p for p in part.pins.values() if p.clean_name == "RTN"]
        if rtn:
            ok = all(Board.is_unconnected(p.net) for p in rtn)
            out.append(
                Result(
                    "",
                    f"{who}: RTN (exposed pad) floats",
                    PASS if ok else FAIL,
                    "not connected" if ok else f"on {rtn[0].net}",
                    "not connected",
                    f"{DOC}, table 6-1 and section 10.4",
                    "Connected to ground, the pad defeats the reverse-polarity protection.",
                    "" if ok else STOPS,
                )
            )
        for pin_name, what in (("A", "A to GND"), ("OUT", "OUT to GND")):
            net = u.pin_net(part, pin_name)
            if net:
                c = u.cap_total(an.board, net)
                ok = c.nom >= 100e-9
                out.append(
                    Result(
                        "",
                        f"{who}: capacitance {what}",
                        PASS if ok else WARN,
                        c.text("F"),
                        ">= 0.1 uF",
                        f"{DOC}, section 7.3",
                        "",
                        "" if ok else MARGIN,
                    )
                )
        return out

    # ------------------------------------------------------------ SPICE

    def spice(self, part: Part, deck: Any) -> None:
        x = part.ref.lower()
        p = lambda key: deck.p(part, key)  # noqa: E731
        n = {
            name: deck.n(part, name)
            for name in (
                "DGATE",
                "A",
                "VSNS",
                "SW",
                "OV",
                "EN/UVLO",
                "HGATE",
                "OUT",
                "VS",
                "CAP",
                "C",
            )
        }
        dg, a, vsns, sw, ov, en, hg, out, vs, cap, c = (
            n[k]
            for k in (
                "DGATE",
                "A",
                "VSNS",
                "SW",
                "OV",
                "EN/UVLO",
                "HGATE",
                "OUT",
                "VS",
                "CAP",
                "C",
            )
        )
        cmp_ = blocks.comparator
        # Supplies and enables
        cmp_(
            deck, f"{x}_vsok", vs, "0", f"{x}_vsok", p("vs_por_r"), p("vs_por_f"), 2e-6
        )
        cmp_(deck, f"{x}_aok", a, "0", f"{x}_aok", p("a_por_r"), p("a_por_f"), 2e-6)
        en_f = p("en_f")
        cmp_(deck, f"{x}_en", en, "0", f"{x}_en", en_f + 0.072, en_f, 5e-6)
        cmp_(
            deck,
            f"{x}_uv",
            en,
            "0",
            f"{x}_uvok",
            p("uvlo_r"),
            p("uvlo_f"),
            4.6e-6 / 0.69,
        )
        cmp_(
            deck,
            f"{x}_ov",
            ov,
            "0",
            f"{x}_ovhi",
            p("ov_r"),
            p("ov_f"),
            p("t_ov_off") / 0.69,
        )
        deck.add(f"B{x}_on {x}_on 0 V = v({x}_vsok)*v({x}_en) > 0.5 ? 1 : 0")
        # Supply current
        deck.add(f"B{x}_iq {vs} 0 I = v({x}_on) > 0.5 ? {p('iq'):.6g} : 2.87u")
        # VSNS-SW switch
        deck.model(f"{x}_swm", f"sw(vt=0.5 vh=0.1 ron={p('r_sw'):.6g} roff=1g)")
        deck.add(f"S{x}_sw {vsns} {sw} {x}_on 0 {x}_swm")
        # Charge pump: current into CAP while enabled and below the off threshold. The pump turns on and off every
        # few tens of ms for good; 20 us on the comparator keeps that from being a step in the solver's eyes
        # (at the full pump current CAP moves 54 mV in that time with 1 uF, 0.2 V with what a 1 uF 25 V ceramic
        # keeps at 13 V: inside the band of about 1 V between the two thresholds).
        cmp_(deck, f"{x}_cpf", cap, vs, f"{x}_cpfull", p("cap_off"), p("cap_on"), 20e-6)
        deck.add(
            f"B{x}_cp {vs} {cap} I = v({x}_on) > 0.5 ? (1 - v({x}_cpfull))*{p('i_cap'):.6g} - v({x}_cpfull)*15u : -15u*min(max(v({cap},{vs})/0.1, 0), 1)"
        )
        cmp_(
            deck,
            f"{x}_cuv",
            cap,
            vs,
            f"{x}_capok",
            p("cap_uvlo_r"),
            p("cap_uvlo_f"),
            1e-6,
        )
        deck.add(f"B{x}_rdy {x}_rdy 0 V = v({x}_on)*v({x}_capok) > 0.5 ? 1 : 0")
        blocks.delay(deck, f"{x}_drv", f"{x}_rdy", f"{x}_drv", p("t_en_dly"), 1e-6)
        # DGATE: ideal diode
        t_off, t_on = p("t_dgate_off"), p("t_dgate_on")
        # A latch, not a comparator with fed-back hysteresis: C - A rests a few mV under the reverse threshold of a band 170 mV wide (blocks.latch).
        blocks.latch(
            deck,
            f"{x}_rev",
            c,
            a,
            f"{x}_rev",
            -p("ac_rev"),
            -p("ac_fwd"),
            t_off / 0.69,
            0.3e-3,
        )
        blocks.delay(
            deck, f"{x}_revd", f"{x}_rev", f"{x}_revd", 1e-8, max(t_on - t_off, 1e-7)
        )
        deck.add(
            f"B{x}_dgon {x}_dgon 0 V = v({x}_drv)*v({x}_aok)*(1 - v({x}_revd)) > 0.5 ? 1 : 0"
        )
        reg, vdg = p("ac_reg"), p("v_dgate")
        gm_src = 20e-3 / (0.1 - reg)
        gm_sink = p("i_dgate_reg") / reg
        lim = lambda expr: f"min(max({expr}, 0), 1)"  # noqa: E731
        deck.add(
            f"B{x}_dgs {cap} {dg} I = v({x}_dgon) * min(max((v({a},{c}) - {reg:.6g})*{gm_src:.6g}, 0), 20m) * {lim(f'({vdg:.6g} - v({dg},{a}))/0.2')} * {lim(f'v({cap},{dg})/0.2')}",
            f"B{x}_dgk {dg} {a} I = v({x}_dgon) * min(max(({reg:.6g} - v({a},{c}))*{gm_sink:.6g}, 0), {p('i_dgate_reg'):.6g}) * {lim(f'v({dg},{a})/0.2')}",
        )
        deck.model(f"{x}_dgm", "sw(vt=0.5 vh=0.1 ron=4.5 roff=1g)")
        deck.add(
            f"B{x}_dgoff {x}_dgoff 0 V = 1 - v({x}_dgon)",
            f"S{x}_dg {dg} {a} {x}_dgoff 0 {x}_dgm",
        )
        # HGATE: load switch
        deck.add(
            f"B{x}_hgon {x}_hgon 0 V = v({x}_drv)*v({x}_uvok)*(1 - v({x}_ovhi)) > 0.5 ? 1 : 0"
        )
        vhg = p("v_hgate")
        deck.add(
            f"B{x}_hgs {cap} {hg} I = v({x}_hgon) * {p('i_hgate'):.6g} * {lim(f'({vhg:.6g} - v({hg},{out}))/0.2')} * {lim(f'v({cap},{hg})/0.2')}"
        )
        r_hg = 11.0 / p("i_hgate_sink")
        deck.model(f"{x}_hgm", f"sw(vt=0.5 vh=0.1 ron={r_hg:.6g} roff=1g)")
        deck.add(
            f"B{x}_hgoff {x}_hgoff 0 V = 1 - v({x}_hgon)",
            f"S{x}_hg {hg} {out} {x}_hgoff 0 {x}_hgm",
        )
        # Sense pins load their nets with a large resistance, so that no node floats in DC
        for node in {ov, en, c, out, a}:
            if node != "0":
                deck.add(f"R{x}_lk_{node} {node} 0 1g")
