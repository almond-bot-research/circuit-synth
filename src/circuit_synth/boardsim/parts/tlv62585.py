"""Texas Instruments TLV62585: 5.5 V, 3 A step-down converter (DCS-Control)."""

from __future__ import annotations

from typing import Any

from ..netlist import Part
from ..results import FAIL, MARGIN, PASS, STOPS, WARN, Result
from ..values import fmt
from . import _util as u
from .base import Fidelity, Param, register
from .buck import BuckModel
from .pindata import tlv62585 as data

DOC = data.DOC


@register
class TLV62585(BuckModel):
    name = "TLV62585"
    mpn = ("TLV62585*",)
    doc = DOC
    summary = "2.5 V to 5.5 V, 3 A step-down converter, DCS-Control, power good"
    pins = data.PINS
    pg_pin = "PG"
    limit_kind = "peak"
    fpwm = False
    efficiency = 0.88
    iout_rated = 3.0
    rds = (56e-3, 32e-3)
    discharge = 10.0
    pg_delay = (10e-6, 40e-6)
    pg_valid_vin = 1.4  # PG is high impedance when VIN <= 1.4 V (table 1)
    pg_ron = 200.0  # VOL <= 0.4 V at 1 mA
    t_start = 50e-6
    hiccup = (43e-6, 500e-6)  # 32 + 32 cycles at 1.5 MHz, then 500 us off
    hiccup_fb = 10.0
    cout_range = (5e-6, 56e-6)
    cout_source = f"{DOC}, 8.2.2.4 and table 4: 10 uF to 47 uF, effective capacitance +20 % / -50 %"
    params = {
        "vref": Param.of(0.588, 0.600, 0.612, "VFB over -40 to 125 degC, table 6.5"),
        "en_r": Param.of(
            0.5,
            0.85,
            1.2,
            "EN threshold: only VIH 1.2 V min and VIL 0.4 V max are given; the actual threshold lies between",
        ),
        "en_f": Param.of(
            0.4,
            0.75,
            1.1,
            "EN threshold, falling: 0.1 V under the rising one (assumed)",
            tracks="en_r",
        ),
        "uvlo_r": Param.of(
            2.35,
            2.45,
            2.6,
            "UVLO rising: falling 2.3 V typ / 2.45 V max plus 150 mV hysteresis",
        ),
        "uvlo_f": Param.of(2.2, 2.3, 2.45, "UVLO falling, table 6.5", tracks="uvlo_r"),
        "tss": Param.of(
            0.6e-3,
            0.95e-3,
            1.4e-3,
            "soft start 900 us typ to 95 % (no limits given; -35 % / +50 % used)",
        ),
        "fsw": Param.of(
            1.2e6,
            1.5e6,
            1.8e6,
            "1.5 MHz typ in PWM mode (no limits given; +/-20 % used)",
        ),
        "ilim": Param.of(
            4.0,
            4.6,
            5.4,
            "high-side current limit 4 A min, 4.6 A typ (no maximum given; 5.4 A used)",
        ),
        "pg_r": Param.of(0.93, 0.95, 0.97, "power-good threshold rising 95 % typ"),
        "pg_f": Param.of(
            0.88, 0.90, 0.92, "power-good threshold falling 90 % typ", tracks="pg_r"
        ),
        "iq": Param.of(35e-6, 35e-6, 60e-6, "quiescent current 35 uA typ"),
        "isd": Param.of(0.7e-6, 0.7e-6, 2e-6, "shutdown current"),
    }
    fidelity = Fidelity(
        "averaged",
        captures=(
            "EN threshold, input UVLO, 0.9 ms soft start, high-side current limit with hiccup",
            "power good at 95 % / 90 % with its delay, open drain, high impedance without a supply; 10 Ohm output discharge while disabled",
            "the inductor and output capacitors of the netlist; input current from the output power",
        ),
        omits=(
            "the DCS-Control loop itself: the outer loop is a generic one tuned to the output capacitance",
            "power-save mode at light load, 100 % duty-cycle mode, switching ripple",
            "the exact EN threshold (the data sheet guarantees only below 0.4 V = off, above 1.2 V = on)",
        ),
        figures=(
            "table 6.5 Electrical Characteristics",
            "7.3.3 soft start",
            "7.3.4 current limit",
            "7.4.1 enable and discharge",
            "7.4.2 table 1 power good",
        ),
    )

    def own_checks(self, part: Part, an: Any, f: dict[str, Any]) -> list[Result]:
        out: list[Result] = []
        who = f"{part.ref} {part.value} ({part.address})"
        div = self.feedback(part, an.board, f["stage"])
        if div is not None:
            ok = div.bottom_val.nominal <= 100e3
            out.append(
                Result(
                    "",
                    f"{who}: lower feedback resistor",
                    PASS if ok else WARN,
                    f"{div.bottom.ref} {fmt(div.bottom_val.nominal, 'Ohm')}",
                    "<= 100 kOhm",
                    f"{DOC}, 8.2.2.2",
                    "",
                    "" if ok else MARGIN,
                )
            )
        ind = f["l"]
        ok = 0.7e-6 <= ind.lo and ind.hi <= 1.2e-6 * 1.001
        out.append(
            Result(
                "",
                f"{who}: inductance",
                PASS if ok else WARN,
                ind.text("H"),
                "1 uH nominal; effective 0.7 uH to 1.2 uH",
                f"{DOC}, table 4",
                "Tolerance of the fitted inductor included; the drop at high current is not.",
                "" if ok else MARGIN,
            )
        )
        if f["vout"].nom < 1.8:
            eff = f["c_out_eff"]
            ok = eff.lo >= 22e-6 * 0.5
            out.append(
                Result(
                    "",
                    f"{who}: output capacitance for an output below 1.8 V",
                    PASS if ok else WARN,
                    fmt(eff.nom, "F") + " effective",
                    ">= 22 uF nominal recommended (11 uF effective)",
                    f"{DOC}, 8.2.2.4",
                    "",
                    "" if ok else MARGIN,
                )
            )
        vin = f.get("vin")
        if vin is not None:
            ok = 2.5 <= vin.lo and vin.hi <= 5.5
            out.append(
                Result(
                    "",
                    f"{who}: input voltage range",
                    PASS if ok else FAIL,
                    f"{vin.lo:.2f} V to {vin.hi:.2f} V",
                    "2.5 V to 5.5 V",
                    f"{DOC}, 6.3",
                    "",
                    "" if ok else STOPS,
                )
            )
        pg = u.pin_net(part, "PG")
        lv = an.level(pg) if pg else None
        if lv is not None:
            ok = lv.vmax <= 5.5
            out.append(
                Result(
                    "",
                    f"{who}: power-good pull-up voltage",
                    PASS if ok else FAIL,
                    f"up to {lv.vmax:.2f} V on {pg}",
                    "<= 5.5 V",
                    f"{DOC}, pin functions",
                    "",
                    "" if ok else STOPS,
                )
            )
        return out

    def discharge_node(self, deck: Any, st: Any) -> str:
        return deck.node(st.sw)


__all__ = ["TLV62585"]
