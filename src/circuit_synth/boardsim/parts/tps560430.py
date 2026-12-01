"""Texas Instruments TPS560430: 36 V, 600 mA step-down converter (peak current mode, internal compensation)."""

from __future__ import annotations

from typing import Any

from ..netlist import Part
from ..results import FAIL, MARGIN, PASS, STOPS, WARN, Result
from ..values import fmt
from . import _util as u
from .base import Fidelity, Param, register
from .buck import BuckModel
from .pindata import tps560430 as data

DOC = data.DOC


@register
class TPS560430(BuckModel):
    boot = ("CB", 5.5)  # internal bootstrap regulator; CB to SW absolute maximum 6 V
    name = "TPS560430"
    mpn = ("TPS560430*",)
    doc = DOC
    summary = "4 V to 36 V, 600 mA step-down converter, 1.1 MHz, forced PWM, fixed 3.3 V (X3F)"
    pins = data.PINS
    limit_kind = "valley"
    fpwm = True
    efficiency = 0.85
    iout_rated = 0.6
    rds = (0.45, 0.24)
    t_start = 100e-6
    hiccup = (256 / 1.1e6, 135e-3)
    hiccup_fb = 0.4
    negative_limit = 0.5
    ripple_ratio = (0.2, 0.6)
    fixed_vout = (3.25, 3.3, 3.35)  # X3F over -40 to 125 degC, table 7.5
    params = {
        "vref": Param.of(
            0.985,
            1.0,
            1.015,
            "reference; the fixed 3.3 V version is 3.25 / 3.3 / 3.35 V over temperature",
        ),
        "en_r": Param.of(1.1, 1.23, 1.36, "VEN_H rising, table 7.5"),
        "en_f": Param.of(0.95, 1.1, 1.22, "VEN_L falling, table 7.5", tracks="en_r"),
        "uvlo_r": Param.of(3.55, 3.75, 4.0, "VIN UVLO rising, table 7.5"),
        "uvlo_f": Param.of(
            3.25, 3.45, 3.65, "VIN UVLO falling, table 7.5", tracks="uvlo_r"
        ),
        "fsw": Param.of(0.935e6, 1.1e6, 1.265e6, "switching frequency, table 7.5"),
        "tss": Param.of(
            1.3e-3,
            1.8e-3,
            2.4e-3,
            "internal soft start 1.8 ms typ (no limits given; about +/-30 % used)",
        ),
        "ilim": Param.of(0.62, 0.8, 0.98, "low-side valley current limit, table 7.5"),
        "ton_min": Param.of(60e-9, 60e-9, 60e-9, "minimum on-time, typ"),
        "toff_min": Param.of(100e-9, 100e-9, 100e-9, "minimum off-time, typ"),
        "iq": Param.of(
            80e-6,
            1e-3,
            3e-3,
            "supply current: 80 uA is given for the PFM version only; the forced-PWM version switches at no load (about 1 mA assumed)",
        ),
        "isd": Param.of(3e-6, 3e-6, 10e-6, "shutdown current"),
    }
    fidelity = Fidelity(
        "averaged",
        captures=(
            "precision EN thresholds, input UVLO, 1.8 ms soft start",
            "valley current limit and hiccup (256 cycles, 135 ms)",
            "the inductor and output capacitors of the netlist; input current from the output power",
        ),
        omits=(
            "the internal compensation: the outer loop is a generic one tuned to the output capacitance",
            "frequency fold-back in dropout, switching ripple",
            "supply current of the forced-PWM version (not in the data sheet)",
        ),
        figures=(
            "table 7.5 / 7.6 Electrical Characteristics",
            "8.3.3 enable",
            "8.3.6 hiccup",
            "9.2.2 component selection",
        ),
    )

    def own_checks(self, part: Part, an: Any, f: dict[str, Any]) -> list[Result]:
        out: list[Result] = []
        who = f"{part.ref} {part.value} ({part.address})"
        vin = f.get("vin")
        if vin is not None:
            ok = 4.0 <= vin.lo and vin.hi <= 36
            out.append(
                Result(
                    "",
                    f"{who}: input voltage range",
                    PASS if ok else FAIL,
                    f"{vin.lo:.2f} V to {vin.hi:.2f} V",
                    "4 V to 36 V",
                    f"{DOC}, 7.3",
                    "",
                    "" if ok else STOPS,
                )
            )
            en = u.pin_net(part, "EN")
            lv = an.level(en) if en else None
            vin_net = u.pin_net(part, "VIN")
            vin_lv = an.level(vin_net) if vin_net else None
            if lv is not None and vin_lv is not None:
                # EN may sit on the input itself, on a copy of it (a jumper, a link) or on a divider from it.  What the
                # data sheet forbids is EN above VIN: an enable taken in front of a diode in the input, or from
                # another supply.  Same source and never a higher level means it rises and falls with VIN.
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
                        f"{DOC}, 8.3.3",
                        "" if follows else "Check the sequencing by hand.",
                        "" if follows else MARGIN,
                    )
                )
        ind = f["l"]
        ok = 0.7 * 12e-6 <= ind.nom <= 1.5 * 12e-6
        out.append(
            Result(
                "",
                f"{who}: inductance against the data sheet's table",
                PASS if ok else WARN,
                fmt(ind.nom, "H"),
                "about 12 uH for 3.3 V at 1.1 MHz (table 1; 0.7x to 1.5x accepted here)",
                f"{DOC}, 9.2.2 table 1",
                "",
                "" if ok else MARGIN,
            )
        )
        eff = f["c_out_eff"]
        ok = eff.nom >= 0.5 * 22e-6
        out.append(
            Result(
                "",
                f"{who}: output capacitance against the data sheet's table",
                PASS if ok else WARN,
                fmt(eff.nom, "F") + " effective",
                "22 uF / 10 V typical for 3.3 V (table 1): at least half of it left at DC bias",
                f"{DOC}, 9.2.2 table 1",
                f["bank"].describe(),
                "" if ok else MARGIN,
            )
        )
        return out


__all__ = ["TPS560430"]
