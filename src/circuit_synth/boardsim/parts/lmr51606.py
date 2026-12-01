"""Texas Instruments LMR51606: 65 V, 600 mA step-down converter (peak current mode, internal compensation)."""

from __future__ import annotations

from typing import Any

from ..netlist import Board, Part
from ..results import FAIL, INFO, MARGIN, PASS, STOPS, WARN, Result
from ..values import fmt
from . import _util as u
from ._util import Span
from .base import Fidelity, Param, register
from .buck import BuckModel
from .pindata import lmr51606 as data

DOC = data.DOC

# Table 8-1 (1 A), 1.1 MHz: (output voltage, inductance, output capacitance)
L_TABLE = ((3.3, 8.2e-6, 10e-6), (5.0, 10e-6, 10e-6), (12.0, 22e-6, 32e-6))


def _fpwm(part: Part) -> bool:
    """Forced PWM from the orderable part number: LMR51606Y is PFM at light load, LMR51606YF forced PWM."""
    tail = (part.mpn or part.value or "").upper().split("LMR51606")[-1]
    return tail[1:2] == "F"


@register
class LMR51606(BuckModel):
    boot = (
        "CB",
        5.5,
    )  # internal bootstrap regulator; CBOOT to SW absolute maximum 5.5 V
    name = "LMR51606"
    mpn = (
        "LMR51606Y*",
    )  # the 1.1 MHz versions; the 400 kHz "X" versions are not modelled
    doc = DOC
    summary = (
        "4 V to 65 V, 600 mA step-down converter, 1.1 MHz (Y versions), adjustable"
    )
    pins = data.PINS
    divider_ok = ("EN",)
    limit_kind = "valley"
    fpwm = True
    efficiency = 0.85
    iout_rated = 0.6
    rds = (0.7, 0.36)
    t_start = 100e-6
    hiccup = (256 / 1.1e6, 150e-3)
    hiccup_fb = 0.4
    negative_limit = 0.36
    ripple_ratio = (0.2, 0.6)
    params = {
        "vref": Param.of(0.788, 0.8, 0.812, "VFB over -40 to 150 degC, table 6.5"),
        "en_r": Param.of(1.1, 1.227, 1.36, "VEN(R) rising, table 6.5"),
        "en_f": Param.of(0.85, 1.0, 1.15, "VEN(F) falling, table 6.5", tracks="en_r"),
        "uvlo_r": Param.of(
            3.64,
            3.82,
            4.0,
            "VIN UVLO rising 3.82 V typ, 4.0 V max, table 6.5 (no minimum given: as far below the typical value as the maximum is above)",
        ),
        "uvlo_f": Param.of(
            3.4,
            3.56,
            3.72,
            "VIN UVLO falling 3.4 V min, 3.56 V typ, table 6.5 (no maximum given: as far above the typical value as the minimum is below)",
            tracks="uvlo_r",
        ),
        "fsw": Param.of(
            0.935e6, 1.1e6, 1.265e6, 'switching frequency, "Y" version, table 6.5'
        ),
        "tss": Param.of(
            1.6e-3,
            2.3e-3,
            3.0e-3,
            "internal soft start 2.3 ms typ (no limits given; about +/-30 % used)",
        ),
        "ilim": Param.of(0.62, 0.8, 0.98, "low-side valley current limit, table 6.5"),
        "ton_min": Param.of(80e-9, 80e-9, 80e-9, "minimum on-time, typ"),
        "toff_min": Param.of(200e-9, 200e-9, 200e-9, "minimum off-time, typ"),
        "iq": Param.of(
            420e-6,
            420e-6,
            1e-3,
            "supply current in FPWM operation 420 uA typ (no limits given; 1 mA taken as the maximum)",
        ),
        "isd": Param.of(0.8e-6, 0.8e-6, 3e-6, "shutdown current"),
    }
    fidelity = Fidelity(
        "averaged",
        captures=(
            "precision EN thresholds on the pin (with whatever resistors the netlist puts there), input UVLO, 2.3 ms soft start",
            "valley current limit and hiccup (256 cycles, 150 ms)",
            "the inductor and output capacitors of the netlist; input current from the output power",
        ),
        omits=(
            "the internal compensation: the outer loop is a generic one tuned to the output capacitance",
            "frequency fold-back at the minimum on- and off-time, switching ripple",
            "the 33 ms blanking of the hiccup after power-up",
        ),
        figures=(
            "table 6.5 / 6.6 Electrical and System Characteristics",
            "7.3.3 enable",
            "7.3.6 over-current and hiccup",
            "8.2.2 component selection, table 8-1",
        ),
    )

    # ------------------------------------------------------------ variants

    def fsw_note(self, part: Part, board: Board) -> str:
        return f'"Y" version{", forced PWM" if _fpwm(part) else ", PFM at light load"} (section 4)'

    def forced_pwm(self, part: Part, board: Board) -> bool:
        return _fpwm(part)

    # ------------------------------------------------------------ enable network

    def en_window(
        self, part: Part, an: Any, f: dict[str, Any]
    ) -> dict[str, Any] | None:
        """Start and stop voltage set by the resistors on EN.

        One resistor up to the input (or a copy of it), at most one to
        ground and at most one to the converter's own output.  The last one
        is hysteresis: it pulls EN down while the output is at 0 V and up
        once it is there.
        """
        en = u.pin_net(part, "EN")
        if en is None:
            return None
        res = u.resistors(an.board, en)
        bottoms = [(p, v) for p, v, o in res if Board.is_ground(o)]
        hyst = [(p, v) for p, v, o in res if o == f["out_net"]]
        tops = [
            (p, v, o) for p, v, o in res if not Board.is_ground(o) and o != f["out_net"]
        ]
        if len(tops) != 1 or len(bottoms) > 1 or len(hyst) > 1 or not bottoms + hyst:
            return None
        top, top_val, top_net = tops[0]
        par = lambda a, b: a * b / (a + b) if a and b else (a or b)  # noqa: E731
        inf = float("inf")
        p = self.params
        vout: Span = f["vout"]

        def gains(rt: float, rb: float, rh: float) -> tuple[float, float]:
            """EN per volt on the top net, EN per volt on the output."""
            low = 1 / ((1 / rb if rb != inf else 0) + (1 / rh if rh != inf else 0))
            g_top = low / (rt + low)
            if rh == inf:
                return g_top, 0.0
            up = par(rt, rb) if rb != inf else rt
            return g_top, up / (rh + up)

        def corner(which: str) -> tuple[float, float]:
            # "lo": the network that gives EN the most per volt (earliest start); "hi": the least
            pick = (
                (lambda v, most: v.lo if most else v.hi)
                if which == "lo"
                else (lambda v, most: v.hi if most else v.lo)
            )
            rt = pick(top_val, True) if which != "nom" else top_val.nominal
            rb = (
                inf
                if not bottoms
                else (
                    bottoms[0][1].nominal
                    if which == "nom"
                    else pick(bottoms[0][1], False)
                )
            )
            rh = (
                inf
                if not hyst
                else (hyst[0][1].nominal if which == "nom" else pick(hyst[0][1], False))
            )
            return gains(rt, rb, rh)

        g_lo, g_nom, g_hi = corner("lo"), corner("nom"), corner("hi")
        start = Span(
            p["en_r"].lo / g_lo[0], p["en_r"].typ / g_nom[0], p["en_r"].hi / g_hi[0]
        )
        # With the output up the hysteresis resistor adds vout x gain to EN.
        floor = Span(vout.lo * g_hi[1], vout.nom * g_nom[1], vout.hi * g_lo[1])
        stop = Span(
            (p["en_f"].lo - vout.hi * g_lo[1]) / g_lo[0],
            (p["en_f"].typ - vout.nom * g_nom[1]) / g_nom[0],
            (p["en_f"].hi - vout.lo * g_hi[1]) / g_hi[0],
        )
        names = [f"{top.ref} {top.value.split()[0]} to {top_net}"]
        if bottoms:
            names.append(
                f"{bottoms[0][0].ref} {bottoms[0][0].value.split()[0]} to ground"
            )
        if hyst:
            names.append(
                f"{hyst[0][0].ref} {hyst[0][0].value.split()[0]} to {f['out_net']}"
            )
        return {
            "start": start,
            "stop": stop,
            "floor": floor,
            "gain": Span(g_hi[0], g_nom[0], g_lo[0]),
            "top_net": top_net,
            "hysteresis": bool(hyst),
            "describe": ", ".join(names),
        }

    def facts(self, part: Part, an: Any) -> dict[str, Any]:
        f = super().facts(part, an)
        if not f:
            return f
        w = self.en_window(part, an, f)
        if w:
            f["en_start"], f["en_stop"], f["en"] = w["start"], w["stop"], w
        return f

    # ------------------------------------------------------------ checks

    def own_checks(self, part: Part, an: Any, f: dict[str, Any]) -> list[Result]:
        out: list[Result] = []
        who = f"{part.ref} {part.value} ({part.address})"
        p = self.params
        vin = f.get("vin")
        if vin is not None:
            ok = 4.0 <= vin.lo and vin.hi <= 65
            out.append(
                Result(
                    "",
                    f"{who}: input voltage range",
                    PASS if ok else FAIL,
                    f"{vin.lo:.2f} V to {vin.hi:.2f} V",
                    "4 V to 65 V (absolute maximum 70 V)",
                    f"{DOC}, 6.1 and 6.3",
                    "",
                    "" if ok else STOPS,
                )
            )
        w = f.get("en")
        en = u.pin_net(part, "EN")
        vin_net = u.pin_net(part, "VIN")
        if w is not None:
            stays = w["stop"].hi <= p["uvlo_f"].lo
            out.append(
                Result(
                    "",
                    f"{who}: start / stop voltage on {w['top_net']} set by the EN resistors",
                    INFO,
                    f"starts above {w['start'].text('V')}"
                    + (
                        f"; once the output is up EN rests at {w['floor'].text('V')} or more, above the {p['en_f'].hi:g} V falling threshold: the input UVLO ({p['uvlo_f'].lo:g} to {p['uvlo_f'].hi:g} V) stops it, not EN"
                        if stays and w["hysteresis"]
                        else f", stops below {w['stop'].text('V')}"
                    ),
                    "",
                    f"{DOC}, 7.3.3 and 8.2.2.8 (VEN(R) 1.1 / 1.227 / 1.36 V, VEN(F) 0.85 / 1.0 / 1.15 V)",
                    f"{w['describe']}. Thresholds and 1 % resistors stacked worst case; EN's own current (50 nA at most) is left out.",
                )
            )
            rail = an.rail(w["top_net"])
            if rail is not None:
                ok = w["start"].hi < rail.vmin
                out.append(
                    Result(
                        "",
                        f"{who}: start voltage below the lowest input",
                        PASS if ok else FAIL,
                        f"starts above {w['start'].text('V')}",
                        f"< {rail.vmin:.4g} V (lowest {w['top_net']})",
                        f"{DOC}, table 6.5 (VEN(R) 1.1 to 1.36 V)",
                        w["describe"],
                        "" if ok else STOPS,
                        "" if ok else "a lower divider ratio",
                    )
                )
                if not stays:
                    ok = w["stop"].hi < rail.vmin
                    out.append(
                        Result(
                            "",
                            f"{who}: stop voltage below the lowest input",
                            PASS if ok else FAIL,
                            f"stops below {w['stop'].text('V')}",
                            f"< {rail.vmin:.4g} V (lowest {w['top_net']})",
                            f"{DOC}, table 6.5 (VEN(F) 0.85 to 1.15 V)",
                            w["describe"],
                            "" if ok else STOPS,
                        )
                    )
            # EN against VIN: the highest EN at the lowest input the converter still runs from
            v_low = p["uvlo_f"].lo
            en_high = v_low * w["gain"].hi + (w["floor"].hi if w["hysteresis"] else 0.0)
            same = an.root(w["top_net"]) == an.root(vin_net) if vin_net else False
            ok = same and en_high <= v_low + 0.3
            out.append(
                Result(
                    "",
                    f"{who}: EN not above VIN",
                    PASS if ok else WARN,
                    (
                        f"EN {en_high:.2f} V at most with VIN at {v_low:g} V (the lowest input the converter runs from) and the output up; below that the output is off and EN is a fraction of VIN again"
                        if same
                        else f"EN on {en} is fed from {w['top_net']}, not from {vin_net}"
                    ),
                    "EN <= VIN + 0.3 V at all times",
                    f"{DOC}, 6.1 and 7.3.3",
                    (
                        "With the output held up from elsewhere while VIN is at 0 V the hysteresis resistor would put a voltage on EN: nothing else may feed this output."
                        if ok and w["hysteresis"]
                        else ("" if ok else "Check the sequencing by hand.")
                    ),
                    "" if ok else MARGIN,
                )
            )
        elif vin is not None:
            lv = an.level(en) if en else None
            vin_lv = an.level(vin_net) if vin_net else None
            if lv is not None and vin_lv is not None:
                follows = (
                    lv.rails == vin_lv.rails
                    and lv.vmax <= vin_lv.vmax + 1e-6
                    and lv.vmin <= vin_lv.vmin + 1e-6
                )
                span = f"{lv.vmin:.2f} V to {lv.vmax:.2f} V against {vin_lv.vmin:.2f} V to {vin_lv.vmax:.2f} V"
                out.append(
                    Result(
                        "",
                        f"{who}: EN not above VIN",
                        PASS if follows else WARN,
                        (
                            f"EN on {en} follows {vin_net} ({span})"
                            if follows
                            else f"EN on {en} can be above {vin_net} ({span}, from {', '.join(sorted(lv.rails)) or 'no rail'})"
                        ),
                        "EN <= VIN + 0.3 V at all times",
                        f"{DOC}, 6.1 and 7.3.3",
                        "" if follows else "Check the sequencing by hand.",
                        "" if follows else MARGIN,
                    )
                )
        # Inductor and output capacitor against table 8-1
        row = min(L_TABLE, key=lambda r: abs(r[0] - f["vout"].nom))
        ind = f["l"]
        ok = 0.7 * row[1] <= ind.nom <= 1.5 * row[1]
        out.append(
            Result(
                "",
                f"{who}: inductance against the data sheet's table",
                PASS if ok else WARN,
                fmt(ind.nom, "H"),
                f"about {fmt(row[1], 'H')} for {row[0]:g} V at 1.1 MHz (table 8-1, drawn up for 1 A; 0.7x to 1.5x accepted here)",
                f"{DOC}, 8.2.2.4 and table 8-1",
                "The table is for the 1 A LMR51610; the ripple row above compares the ripple with this part's 0.6 A.",
                "" if ok else MARGIN,
            )
        )
        eff = f["c_out_eff"]
        ok = eff.nom >= 0.5 * row[2]
        out.append(
            Result(
                "",
                f"{who}: output capacitance against the data sheet's table",
                PASS if ok else WARN,
                fmt(eff.nom, "F") + " effective",
                f"{fmt(row[2], 'F')} typical for {row[0]:g} V (table 8-1): at least half of it left at DC bias",
                f"{DOC}, 8.2.2.5 and table 8-1",
                f["bank"].describe(),
                "" if ok else MARGIN,
            )
        )
        return out


__all__ = ["LMR51606"]
