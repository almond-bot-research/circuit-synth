"""Texas Instruments TPS3840: voltage supervisor with manual reset and programmable delay."""

from __future__ import annotations

import math
import re
from typing import Any

from ..netlist import Part, Pin
from ..results import FAIL, INFO, MARGIN, PASS, STOPS, WARN, Result
from ..spice import blocks
from ..values import fmt
from . import _util as u
from ._util import Span
from .base import Fidelity, Param, PartModel, PinSpec, register
from .pindata import tps3840 as data

DOC = data.DOC
X7R_TEMP = (
    0.15  # capacitance change of a class 2 ceramic over temperature (X7R: +/-15 %)
)


def decode(part: Part) -> tuple[str, float] | None:
    """Output type ("DL", "PL", "PH") and falling threshold from the part number."""
    m = re.search(r"TPS3840(DL|PL|PH)(\d\d)", f"{part.mpn} {part.value}")
    return (m.group(1), int(m.group(2)) / 10) if m else None


@register
class TPS3840(PartModel):
    name = "TPS3840"
    mpn = ("TPS3840DL*", "TPS3840PL*")
    doc = DOC
    summary = "nano-power voltage supervisor, manual reset, delay set by a capacitor; DL open drain, PL push-pull"
    pins = data.PINS
    params = {
        "vit": Param.of(
            0.985,
            1.0,
            1.015,
            "threshold accuracy +/-1.5 % over -40 to 125 degC, table 6.5",
        ),
        "hys": Param.of(
            -25e-3,
            0.0,
            25e-3,
            "hysteresis 100 +/-25 mV (thresholds up to 3.0 V), 200 +/-25 mV (above)",
        ),
        "rct": Param.of(350e3, 500e3, 650e3, "CT resistance RCT, table 6.5"),
        "ct_level": Param.of(
            0.64,
            0.71,
            0.74,
            "fraction of the CT charge at which the delay ends: 1 - 0.36 / 0.29 / 0.26 (equations 3, 6, 7)",
        ),
        "t_fixed": Param.of(
            0.0, 50e-6, 50e-6, "delay with CT open: 50 us (no minimum given)"
        ),
        "t_start": Param.of(100e-6, 220e-6, 350e-6, "start-up delay tSTRT"),
        "t_phl": Param.of(
            5e-6, 15e-6, 30e-6, "propagation delay, VDD falling: 15 us typ, 30 us max"
        ),
        "mr_pos": Param.of(
            0.0,
            0.5,
            1.0,
            "where the MR threshold lies between 0.6 V (guaranteed low) and 0.7 x VDD (guaranteed high)",
        ),
        "rmr": Param.of(
            70e3,
            100e3,
            130e3,
            "MR pull-up 100 kOhm typ (no limits given; +/-30 % used)",
        ),
    }
    fidelity = Fidelity(
        "behavioural",
        captures=(
            "falling threshold of the part number with its accuracy and hysteresis, propagation delay on a falling supply",
            "manual reset input with its pull-up to VDD and a threshold anywhere between the two guaranteed levels",
            "the delay as the charging of the capacitor on CT through RCT to the release level, and its discharge during reset: a short reset restarts the delay",
            "open-drain (DL) or push-pull (PL) output that only acts above the power-on-reset voltage",
        ),
        omits=(
            "the output below VPOR (undefined in the data sheet; modelled as high impedance)",
            "glitch immunity as a function of overdrive (a fixed propagation delay is used)",
            "the speed at which CT is discharged (not in the data sheet; 1 kOhm assumed)",
        ),
        figures=(
            "table 6.5 / 6.6",
            "7.3.2 equations 3 to 7 (delay)",
            "7.3.3 manual reset",
            "table 7-1 truth table",
            "table 9-2 (hysteresis by threshold)",
        ),
    )

    def pin_spec(self, pin: Pin, part: Part | None = None) -> PinSpec | None:
        pins = data.PINS
        if part is not None:
            kind = decode(part)
            if kind and kind[0] == "PL":
                pins = data.PINS_PL
        for spec in pins:
            if spec.matches(pin.clean_name):
                return spec
        return None

    # ------------------------------------------------------------ calculations

    @staticmethod
    def thresholds(vit: float) -> tuple[Span, Span]:
        """Falling and rising threshold over the data sheet limits."""
        fall = Span(vit * 0.985, vit, vit * 1.015)
        hys = (0.075, 0.100, 0.125) if vit <= 3.0 else (0.175, 0.200, 0.225)
        return fall, Span(fall.lo + hys[0], vit + hys[1], fall.hi + hys[2])

    @staticmethod
    def delay(c: Span) -> Span:
        """Reset delay for a capacitance on CT (equations 4, 6 and 7)."""
        return Span(
            -math.log(0.36) * 350e3 * c.lo,
            618937 * c.nom + 50e-6,
            -math.log(0.26) * 650e3 * c.hi + 50e-6,
        )

    def facts(self, part: Part, an: Any) -> dict[str, Any]:
        kind = decode(part)
        if kind is None:
            return {}
        out, vit = kind
        fall, rise = self.thresholds(vit)
        f: dict[str, Any] = {
            "output": out,
            "vit_f": fall,
            "vit_r": rise,
            "monitors": u.pin_net(part, "VDD"),
        }
        ct = u.pin_net(part, "CT")
        c = u.cap_total(an.board, ct) if ct else Span(0.0, 0.0, 0.0)
        f["c_ct"] = c
        if c.nom > 0:
            f["delay"] = self.delay(c)
            f["delay_cold"] = self.delay(
                Span(c.lo * (1 - X7R_TEMP), c.nom, c.hi * (1 + X7R_TEMP))
            )
        else:
            f["delay"] = f["delay_cold"] = Span(0.0, 50e-6, 50e-6)
        f["mr"] = u.pin_net(part, "MR/NC")
        return f

    def checks(self, part: Part, an: Any) -> list[Result]:
        f = an.facts(part)
        if not f:
            return []
        who = f"{part.ref} {part.value} ({part.address})"
        out: list[Result] = []
        d, dc = f["delay"], f["delay_cold"]
        out.append(
            Result(
                "",
                f"{who}: thresholds on {f['monitors']}",
                INFO,
                f"falling {f['vit_f'].text('V')}, rising {f['vit_r'].text('V')}",
                "",
                f"{DOC}, table 6.5 and table 9-2",
                "accuracy +/-1.5 %; hysteresis 100 +/-25 mV up to 3.0 V, 200 +/-25 mV above",
            )
        )
        note = f"{f['c_ct'].text('F')} on CT. Typical: 618937 x C + 50 us (eq. 4); shortest: -ln(0.36) x 350 kOhm x Cmin (eq. 6); longest: -ln(0.26) x 650 kOhm x Cmax + 50 us (eq. 7). With +/-15 % for the capacitor over temperature: {fmt(dc.lo, 's')} to {fmt(dc.hi, 's')}."
        out.append(
            Result(
                "", f"{who}: reset delay", INFO, d.text("s"), "", f"{DOC}, 7.3.2", note
            )
        )
        if f["c_ct"].nom:
            ok = f["c_ct"].hi <= 10e-6
            out.append(
                Result(
                    "",
                    f"{who}: capacitor on CT",
                    PASS if ok else WARN,
                    fmt(f["c_ct"].nom, "F"),
                    "<= 10 uF",
                    f"{DOC}, 7.3.2",
                    "A larger capacitor may not discharge fully during a short fault.",
                    "" if ok else MARGIN,
                )
            )
        rail = an.rail(f["monitors"]) if f["monitors"] else None
        if rail is not None:
            ok = rail.vmin > f["vit_r"].hi
            out.append(
                Result(
                    "",
                    f"{who}: releases on the lowest {f['monitors']}",
                    PASS if ok else FAIL,
                    f"rail {rail.vmin:.3f} V to {rail.vmax:.3f} V; rising threshold up to {f['vit_r'].hi:.3f} V",
                    "lowest rail voltage above the highest rising threshold",
                    f"{DOC}, table 6.5",
                    "Otherwise the reset may never release on a board whose rail is at the low end.",
                    "" if ok else STOPS,
                )
            )
            ok = rail.vmax <= 10
            out.append(
                Result(
                    "",
                    f"{who}: supply range",
                    PASS if ok else FAIL,
                    f"up to {rail.vmax:.2f} V",
                    "1.5 V to 10 V",
                    f"{DOC}, 6.3",
                    "",
                    "" if ok else STOPS,
                )
            )
        mr = f.get("mr")
        if mr:
            use = an.use(mr)
            pushers = [f"{p.ref}.{pin.clean_name}" for p, pin, _s in use.push_pull]
            lv = an.level(mr)
            if (
                pushers
                and rail is not None
                and lv is not None
                and lv.vmax > rail.vmin + 0.01
            ):
                out.append(
                    Result(
                        "",
                        f"{who}: MR not above VDD",
                        FAIL,
                        f"driven by {', '.join(pushers)} up to {lv.vmax:.2f} V with VDD down to {rail.vmin:.2f} V",
                        "V(MR) <= VDD",
                        f"{DOC}, 6.1 note 2 and 7.3.3",
                        "",
                        STOPS,
                    )
                )
            else:
                out.append(
                    Result(
                        "",
                        f"{who}: MR drive",
                        PASS,
                        (
                            "open drain / switch to ground only; the pin's own pull-up sets the high level"
                            if not pushers
                            else f"driven by {', '.join(pushers)} from the same rail"
                        ),
                        "V(MR) <= VDD; low below 0.6 V",
                        f"{DOC}, 7.3.3",
                    )
                )
        return out

    # ------------------------------------------------------------ SPICE

    def spice(self, part: Part, deck: Any) -> None:
        kind = decode(part)
        if kind is None:
            raise NotImplementedError(
                f"{part.ref}: cannot read the TPS3840 variant from {part.value!r}"
            )
        output, vit = kind
        x = part.ref.lower()
        p = lambda key: deck.p(part, key)  # noqa: E731
        vdd, rst = deck.n(part, "VDD"), deck.n(part, "RESET")
        hys = (0.100 if vit <= 3.0 else 0.200) + p("hys")
        vf = vit * p("vit")
        blocks.comparator(
            deck, f"{x}_v", vdd, "0", f"{x}_vok", vf + hys, vf, p("t_phl") / 0.69
        )
        # Manual reset: pull-up to VDD, threshold between 0.6 V and 0.7 x VDD
        mr_net = u.pin_net(part, "MR/NC")
        good = f"v({x}_vok)"
        if mr_net:
            mr = deck.n(part, "MR/NC")
            pos = p("mr_pos")
            deck.add(
                f"R{x}_mr {vdd} {mr} {p('rmr'):.6g}",
                f"B{x}_mrt {x}_mrt 0 V = 0.6 + {pos:.6g}*max(0.7*v({vdd}) - 0.6, 0)",
                f"R{x}_mrt {x}_mrt 0 1meg",
                f"B{x}_mrx {x}_mrx 0 V = 0.5*(1+tanh((v({mr}) - v({x}_mrt) + 0.02*(v({x}_mrh)-0.5))/0.005))",
                f"R{x}_mrx {x}_mrx {x}_mrh 1k",
                f"C{x}_mrx {x}_mrh 0 0.7n",
            )
            good = f"v({x}_vok)*v({x}_mrh)"
        blocks.delay(deck, f"{x}_st", f"{x}_vok", f"{x}_st", p("t_start"), 1e-6)
        blocks.logic(deck, f"{x}_good", f"{x}_good", f"{good}*v({x}_st)")
        # CT: charged through RCT while the conditions are good, discharged otherwise
        ct_net = u.pin_net(part, "CT")
        ct = deck.n(part, "CT") if ct_net else f"{x}_ct"
        has_cap = bool(ct_net) and u.cap_total(deck.board, ct_net).nom > 0
        if not has_cap:
            deck.add(f"C{x}_ct {ct} 0 5p")
        rct = p("rct")
        deck.add(
            f"B{x}_ct 0 {ct} I = v({x}_good) > 0.5 ? (1 - v({ct}))/{rct:.6g} : -v({ct})/1k",
            f"R{x}_ctl {ct} 0 1e12",
        )
        level = p("ct_level")
        blocks.comparator(
            deck, f"{x}_c", ct, "0", f"{x}_cdone", level, level - 0.05, 1e-6
        )
        fixed = max(p("t_fixed"), 2e-6)
        blocks.delay(deck, f"{x}_rel", f"{x}_cdone", f"{x}_rel0", fixed, 1e-6)
        blocks.logic(deck, f"{x}_out", f"{x}_rel", f"v({x}_rel0)*v({x}_good)", 2e-6)
        deck.add(f"B{x}_iq {vdd} 0 I = 0.3u*min(max(v({vdd}), 0), 1)")
        if output == "DL":
            # low while in reset, once VDD is above the power-on-reset voltage (0.95 V max)
            deck.add(
                f"B{x}_lo {x}_lo 0 V = (1 - v({x}_rel)) * {blocks.above(vdd, 0.8, 0.05)}",
                f"R{x}_lo {x}_lo 0 1meg",
            )
            blocks.open_drain(deck, f"{x}_od", rst, f"{x}_lo", 100.0)
        else:
            deck.add(
                f"B{x}_on {x}_on 0 V = {blocks.above(vdd, 0.3, 0.03)}",
                f"R{x}_on {x}_on 0 1meg",
            )
            blocks.push_pull(deck, f"{x}_pp", rst, vdd, f"{x}_rel", f"{x}_on", 100.0)
            deck.add(f"R{x}_rstl {rst} 0 1g")


__all__ = ["TPS3840", "decode"]
