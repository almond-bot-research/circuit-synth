"""Crystals, oscillators and connectors: the passive ends of a board that still have data sheets."""

from __future__ import annotations

from .base import PartModel, register
from .pindata import (
    abls_25m,
    abm8_25m,
    cts_625,
    ecs_327mvatx,
    hdmi_receptacle,
    usbc_receptacle,
    wurth_7499111446,
)


def _crystal(r: dict) -> dict:
    total = r["tolerance_ppm"] + r["stability_ppm"] + r["aging_ppm"]
    return {
        "f": r["frequency"],
        "cl": r["load_capacitance"],
        "esr": r["esr_max"],
        "c0": r["c0_max"],
        "drive_max": r["drive_level_max"],
        "ppm_total": total,
        "ppm_note": f"The crystal's own error: +/-{r['tolerance_ppm']:g} ppm at 25 degC, +/-{r['stability_ppm']:g} ppm over {r['temp_range'][0]:g} to {r['temp_range'][1]:g} degC, +/-{r['aging_ppm']:g} ppm first-year ageing.",
        "temp_range": r["temp_range"],
    }


@register
class ABLS25M(PartModel):
    name = "ABLS-25.000MHZ-D2YF"
    mpn = ("ABLS-25.000MHZ*",)
    doc = abls_25m.DOC
    summary = "25 MHz HC49/US SMD crystal, 18 pF load"
    pins = abls_25m.PINS
    kind = "crystal"
    ratings = _crystal(abls_25m.RATINGS)


@register
class ABM825M(PartModel):
    name = "ABM8-25.000MHZ-B2"
    mpn = ("ABM8-25.000MHZ*",)
    doc = abm8_25m.DOC
    summary = "25 MHz 3.2 x 2.5 mm crystal, 18 pF load"
    pins = abm8_25m.PINS
    kind = "crystal"
    ratings = _crystal(abm8_25m.RATINGS)


@register
class ECS327MVATX(PartModel):
    name = "ECS-327MVATX"
    mpn = ("ECS-327MVATX*",)
    doc = ecs_327mvatx.DOC
    summary = "32.768 kHz CMOS oscillator"
    pins = ecs_327mvatx.PINS
    kind = "oscillator"
    ratings = {
        "f": 32768.0,
        "ppm_total": 28.0,
        "ppm_note": "+/-25 ppm stability (initial tolerance, temperature, supply, load, reflow) plus +/-3 ppm ageing.",
    }


@register
class CTS625(PartModel):
    name = "CTS 625"
    mpn = ("625L3C040M*", "625L*")
    doc = cts_625.DOC
    summary = "HCMOS clock oscillator, 40 MHz"
    pins = cts_625.PINS
    kind = "oscillator"
    ratings = {
        "f": 40e6,
        "ppm_total": 50.0,
        "ppm_note": "+/-50 ppm all-in (initial tolerance, supply, load, temperature, first-year ageing): stability code 3 of the part number.",
    }


@register
class HdmiReceptacle(PartModel):
    name = "HDMI receptacle 685119134923"
    mpn = ("685119134923*",)
    doc = hdmi_receptacle.DOC
    summary = "HDMI type A receptacle"
    pins = hdmi_receptacle.PINS
    kind = "connector"
    ratings = {"current_per_contact": 0.5}


@register
class UsbCReceptacle(PartModel):
    name = "USB Type-C receptacle KUSBX-SL2-CS1N24-B"
    mpn = ("KUSBX-SL2-CS1N24-B*",)
    doc = usbc_receptacle.DOC
    summary = "USB 3.2 Gen 2 Type-C receptacle, 24 pins"
    pins = usbc_receptacle.PINS
    kind = "connector"
    ratings = {"vbus_current": 5.0, "vconn_current": 1.25}


@register
class Rj45Magjack(PartModel):
    name = "RJ45 with magnetics 7499111446"
    mpn = ("7499111446*",)
    doc = wurth_7499111446.DOC
    summary = "RJ45 jack with 1000BASE-T magnetics and two bicolour LEDs"
    pins = wurth_7499111446.PINS
    kind = "connector"
    ratings = {"led_vf": (1.8, 2.1, 2.4)}


@register
class Wago2604(PartModel):
    name = "WAGO 2604-1102"
    mpn = ("2604-1102*",)
    doc = "WAGO data sheet 2604-1102 (PCB terminal block, 4 mm2, 2-pole)"
    summary = "lever terminal block, 2-pole: the board's supply input"
    kind = "connector"
    ratings = {"current": 20.0, "current_note": "UL use group B: 20 A"}


@register
class PassiveConnector(PartModel):
    """Connectors that only pass signals on: no levels of their own, nothing to simulate.

    Listed so that the checks know these parts are accounted for; what is
    plugged into them is described in the design's board.toml (externals,
    loads).
    """

    name = "connector (passive)"
    mpn = (
        "2601-1102*",
        "1-2199230-6*",
        "2199230-2*",
        "142-0701-801*",
        "47053-1000*",
        "0470531000*",
        "AMS29D-40MZ5*",
        "2474520-*",
        "FM4-NZRP-PCB*",
        "U.FL-R-SMT-1*",
        "20579-001E*",
        "BAT-HLD-012*",
        "KMR2*",
    )
    doc = "manufacturers' drawings; no electrical model"
    summary = "terminal blocks, M.2 sockets, SMA, fan headers, quad mini-FAKRA, U.FL, MHF 4L, coin-cell holder, tactile switches"
    kind = "connector"


__all__ = [
    "ABLS25M",
    "ABM825M",
    "CTS625",
    "ECS327MVATX",
    "HdmiReceptacle",
    "PassiveConnector",
    "Rj45Magjack",
    "UsbCReceptacle",
    "Wago2604",
]
