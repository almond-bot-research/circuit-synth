"""NVIDIA Jetson AGX Orin module (32GB / 64GB) as seen from its carrier connector.

The module sits on the same Molex 203456-0003 connector as the Jetson Thor module, so the part number cannot
tell the two apart: this model answers for the part when the symbol's pin names are the AGX Orin's and not the
Thor's (``matches``; the names are in ``_jetson``).
"""

from __future__ import annotations

import re
from typing import Any

from ..netlist import Board, Part, Pin
from ..results import INFO, Result
from ..spice import blocks
from ._jetson import AGX_ORIN, module_of
from .base import (
    ANALOG,
    GND,
    IN,
    IO,
    IO_OD,
    NC,
    OD,
    OUT,
    PASSIVE,
    POWER_IN,
    Fidelity,
    Param,
    PartModel,
    PinSpec,
    register,
)
from .pindata import jetson_agx_orin as data

DOC = data.DOC
DG = "NVIDIA DG-10653-001 v1.7"
DS = "NVIDIA DS-10662-001 v1.8"

# Requirements of the design guide's sequencing figures, for testbenches: key -> (limit, unit, text, source)
SEQUENCE = {
    "mv_before_hv": (
        1e-3,
        "s",
        "SYS_VIN_MV up at least 1 ms before SYS_VIN_HV",
        f"{DG}, figure 5-2",
    ),
    "bad_n_before_power_on": (
        50e-3,
        "s",
        "MODULE_POWER_ON rises at least 50 ms after VDDIN_PWR_BAD_N goes high",
        f"{DG}, figure 5-2",
    ),
    "carrier_power_on_after": (
        5e-3,
        "s",
        "the module raises CARRIER_POWER_ON at most 5 ms after its own rails are up",
        f"{DG}, figure 5-2",
    ),
    "reset_after_power_on": (
        17e-3,
        "s",
        "the module releases SYS_RESET_N 17 to 50 ms after CARRIER_POWER_ON; carrier rails that need longer hold PERIPHERAL_RESET_N low",
        f"{DG}, figure 5-2 and its note 1",
    ),
    "reset_after_off": (
        25e-6,
        "s",
        "SYS_RESET_N falls 0 to 25 us after the shutdown begins",
        f"{DG}, figures 5-3 to 5-5",
    ),
    "carrier_power_off_after": (
        760e-6,
        "s",
        "the module drops CARRIER_POWER_ON at most 760 us after the shutdown begins",
        f"{DG}, figures 5-3 to 5-5",
    ),
    "carrier_rails_off_after": (
        1.4e-3,
        "s",
        "carrier 3.3 V and 1.8 V switched off within 1.4 ms (the figures draw the time between the carrier's VDD_3V3 and VDD_1V8)",
        f"{DG}, figures 5-3 to 5-5",
    ),
    "hv_hold_after_off": (
        10e-3,
        "s",
        "SYS_VIN_HV begins to fall at least 10 ms after the shutdown begins",
        f"{DG}, figures 5-3 to 5-5",
    ),
    "mv_before_restart": (
        0.1,
        "V",
        "SYS_VIN_MV below 100 mV before the system is powered on again",
        f"{DG}, figures 5-3 to 5-5, note 2",
    ),
    "io_before_reset": (
        0.5,
        "V",
        "no I/O pin above its supply + 0.5 V: 0.5 V into a module without power",
        f"{DS}, table 7-1 (VM_PIN); {DG} figures 5-3 to 5-5, note 1",
    ),
    "module_power": (
        60.0,
        "W",
        "module power: up to 60 W (64GB), 40 W (32GB)",
        f"{DS}, section 1 and table 7-1 (SYS_VIN_HV 5.4 A at 20 V, SYS_VIN_MV 6 A)",
    ),
}

RAILS = {  # I/O rails inside the module: the documents give nominal values only; +/-5 % used
    "VDD_1V2": (1.14, 1.2, 1.26),
    "VDD_1V8": (1.71, 1.8, 1.89),
    "VDD_3V3": (3.135, 3.3, 3.465),
    "VDD_5V0": (4.75, 5.0, 5.25),
}
_RAIL_OF = {1.2: "VDD_1V2", 1.8: "VDD_1V8", 3.3: "VDD_3V3", 5.0: "VDD_5V0"}
_KINDS = {
    "analog": ANALOG,
    "io": IO,
    "in": IN,
    "out": OUT,
    "od": OD,
    "io_od": IO_OD,
    "passive": PASSIVE,
    "nc": NC,
    "gnd": GND,
    "power_in": POWER_IN,
}


def _spec(name: str, d: dict[str, Any]) -> PinSpec:
    """One row of the pin table as a PinSpec, with the levels of data sheet tables 7-1, 7-4 and 7-5."""
    kind = _KINDS.get(d["kind"], PASSIVE)
    v = d.get("v")
    rail = _RAIL_OF.get(v, "")
    if kind in (PASSIVE, NC) or not rail:
        return PinSpec(re.escape(name), kind, note=d.get("note", ""))
    pull_to = d.get("pull_to")
    pull = d.get("module_pull") or ""
    supply = rail
    if pull and pull_to and pull_to != v:
        supply = _RAIL_OF.get(pull_to, rail)
    open_drain = kind in (OD, IO_OD)
    kw: dict[str, Any] = {}
    if kind in (IN, IO, IO_OD):
        # DS table 7-4 (CMOS pins) and table 7-5 (open-drain pins)
        kw.update(vih=f"{0.75 if open_drain else 0.7}*{rail}", vil=f"0.25*{rail}")
    if kind in (OUT, IO):
        kw.update(voh=f"0.75*{rail}", vol=f"0.15*{rail}", iol=1e-3)
    if open_drain:
        i2c = re.fullmatch(r"I2C\d_(CLK|DAT)", name) is not None
        kw.update(vol=f"{0.3 if i2c else 0.15}*{rail}", iol=3.3e-3 if i2c else 1e-3)
    if name in ("MODULE_POWER_ON", "VDDIN_PWR_BAD_N"):
        kw.pop(
            "vih", None
        )  # thresholds of the 5 V power-control inputs are not in any NVIDIA document
        kw.pop("vil", None)
    abs_max = f"{rail}+0.5"  # DS table 7-1, VM_PIN
    if open_drain and rail == "VDD_1V8":
        abs_max = 3.63  # DS table 7-1: DD pads configured as open drain; table 7-5: VIH up to 3.63 V
    return PinSpec(
        re.escape(name),
        kind,
        supply=supply,
        abs_max=abs_max,
        abs_min=-0.5,
        pull=pull,
        note=d.get("note", ""),
        **kw,
    )


PINS = {name: _spec(name, d) for name, d in data.MODULE_PINS.items()}
POWER = (
    PinSpec(
        r"SYS_VIN_HV_\d+",
        POWER_IN,
        op_min=7.0,
        op_max=20.0,
        abs_max=22.5,
        abs_min=-0.5,
        note="DS table 7-2: 7 to 20 V; table 7-1: -0.5 to 22.5 V, 5.4 A at 20 V for the whole rail. Decoupling at the pads: not stated.",
    ),
    PinSpec(
        r"SYS_VIN_MV_\d+",
        POWER_IN,
        op_min=4.75,
        op_max=5.25,
        abs_max=6.0,
        abs_min=-0.5,
        note="DS table 7-2: 4.75 to 5.25 V; table 7-1: -0.5 to 6.0 V, 6 A for the whole rail. Below 100 mV before the "
        "system may be powered on again (DG figures 5-3 to 5-5, note 2).",
    ),
    PinSpec(
        r"PMIC_BBATT",
        POWER_IN,
        op_min=1.85,
        op_max=5.5,
        abs_max=5.5,
        abs_min=-0.3,
        note="DS table 7-2: 1.85 to 5.5 V, input only; no rechargeable cell or super capacitor (DG table 5-1).",
    ),
    PinSpec(r"GND_\d+", GND),
)


@register
class JetsonAgxOrin(PartModel):
    name = "Jetson AGX Orin module"
    mpn = ("203456-0003", "2034560003")
    doc = DOC
    summary = "NVIDIA Jetson AGX Orin 32GB / 64GB on its 699-pin carrier connector: pin levels, supply limits and the power sequencer"
    internal_rails = RAILS
    internal_seq = {name: "module" for name in RAILS}
    # The module's rails are up before CARRIER_POWER_ON; its push-pull outputs are high-impedance, pulled
    # or driven low until software sets them, which is after SYS_RESET_N is released (pinmux POR states).
    output_seq = "boot"
    por_driven_high = tuple(
        name for name, d in data.MODULE_PINS.items() if d.get("por") == "1"
    )
    params = {
        "mpo_th": Param.of(
            1.5,
            2.5,
            3.5,
            "MODULE_POWER_ON threshold: NOT in NVIDIA's documents; a 5 V CMOS input is assumed (0.3 to 0.7 x 5 V)",
        ),
        "bad_th": Param.of(
            1.0, 2.0, 3.0, "VDDIN_PWR_BAD_N threshold: NOT in NVIDIA's documents"
        ),
        "hv_min": Param.of(
            6.0,
            6.5,
            7.0,
            "SYS_VIN_HV below which the module stops: 7 V is the lowest operating voltage; the actual cut-off is not stated",
        ),
        "mv_min": Param.of(
            3.8,
            4.3,
            4.75,
            "SYS_VIN_MV below which the module stops: 4.75 V is the lowest operating voltage; the actual cut-off is not stated",
        ),
        "t_cpo": Param.of(
            0.5e-3,
            2e-3,
            5e-3,
            "MODULE_POWER_ON to CARRIER_POWER_ON: at most 5 ms after the module's rails (figure 5-2); no minimum given",
        ),
        "t_rst": Param.of(
            17e-3,
            30e-3,
            50e-3,
            "CARRIER_POWER_ON to SYS_RESET_N high: 17 to 50 ms (figure 5-2)",
        ),
        "t_rst_off": Param.of(
            1e-6,
            10e-6,
            25e-6,
            "shutdown to SYS_RESET_N low: 0 to 25 us (figures 5-3 to 5-5)",
        ),
        "t_cpo_off": Param.of(
            50e-6,
            300e-6,
            760e-6,
            "shutdown to CARRIER_POWER_ON low: at most 760 us (figures 5-3 to 5-5)",
        ),
    }
    fidelity = Fidelity(
        "behavioural",
        captures=(
            "the module's side of design guide figures 5-2 to 5-5: it starts when MODULE_POWER_ON and VDDIN_PWR_BAD_N are high with SYS_VIN_HV and SYS_VIN_MV present, raises CARRIER_POWER_ON and releases SYS_RESET_N after the figures' delays, and takes both back in the figures' order when it stops",
            "a shutdown of its own (software, thermal) on request of the testbench: MODULE_SHDN_N is pulled low for as long as the request lasts and the power-down starts at that moment (section 5.1.2); it starts again when the request is gone and the inputs still say run (figure 5-5, note 3)",
            "the pull-ups on the module: CARRIER_POWER_ON 10 kOhm to its 3.3 V, SYS_RESET_N 10 kOhm and PERIPHERAL_RESET_N 100 kOhm to its 1.8 V, VDDIN_PWR_BAD_N and MODULE_POWER_ON 10 kOhm to SYS_VIN_MV",
            "MODULE_SHDN_N: 10 kOhm to the module's 1.8 V against the pad's 50 kOhm pull-down after reset (1.5 V). The documents do not say which 1.8 V: by default the rail that is switched on with MODULE_POWER_ON, so the pin is low while the module is off and falls the moment the module stops for any reason; with the setting <address>.shdn_always = 1 a rail that lives with SYS_VIN_MV (section 5.1.3: the pin 'drains with the MV rail')",
            "PRSNT0 tied to PRSNT1",
            "loads on SYS_VIN_HV (constant power) and SYS_VIN_MV and a capacitance on SYS_VIN_HV as scenario settings",
        ),
        omits=(
            "everything inside the module: its PMIC, rails and firmware. The delays are the limits of the figures, not measurements",
            "the input thresholds of MODULE_POWER_ON and VDDIN_PWR_BAD_N and the supply levels at which the module stops: not published; the model's values are assumptions with a wide spread",
            "input capacitance and inrush of the module (not published; a scenario setting), the I/O pins (the netlist checks cover their levels)",
            "whether a restart needs MODULE_POWER_ON low first (figure 5-2, note 2): the model starts on the level",
        ),
        figures=(
            "DG figures 5-2 to 5-5",
            "DG table 5-1",
            "DS tables 7-1, 7-2, 7-4, 7-5",
        ),
        origin="written from NVIDIA DG-10653-001 v1.7 and DS-10662-001 v1.8",
    )

    SPICE_PINS = (
        "MODULE_POWER_ON",
        "VDDIN_PWR_BAD_N",
        "CARRIER_POWER_ON",
        "SYS_RESET_N",
        "PERIPHERAL_RESET_N",
        "MODULE_SHDN_N",
        "PRSNT0",
        "PRSNT1",
        "PMIC_BBATT",
    )

    def matches(self, part: Part) -> bool:
        """The connector's part number, and pin names that are the AGX Orin's and not the Thor's."""
        return super().matches(part) and module_of(part) == AGX_ORIN

    def pin_spec(self, pin: Pin, part: Part | None = None) -> PinSpec | None:
        """The pin's data: by name from the pin table, the supply and ground pins by pattern."""
        name = pin.clean_name
        if name in PINS:
            return (
                PINS[name]
                if not re.fullmatch(r"(SYS_VIN_[HM]V|GND)_\d+|PMIC_BBATT", name)
                else next(s for s in POWER if s.matches(name))
            )
        for spec in POWER:
            if spec.matches(name):
                return spec
        return None

    def spice_pins(self, part: Part) -> set[str]:
        """Pins the SPICE model connects (the rest of the 699 are not in a deck)."""
        return {
            p.number
            for p in part.pins.values()
            if p.clean_name in self.SPICE_PINS
            or re.fullmatch(r"SYS_VIN_(HV|MV)_\d+", p.clean_name)
        }

    def checks(self, part: Part, an: Any) -> list[Result]:
        """Pads whose pull at power-on reset works against a resistor of the board; pins without data."""
        out = []
        who = f"{part.ref} {part.value} ({part.address})"
        unknown = sorted(
            {
                p.clean_name
                for p in part.pins.values()
                if not Board.is_unconnected(p.net) and self.pin_spec(p, part) is None
            }
        )
        # Pads whose pull at power-on reset works against a resistor on the board.
        for pin in part.pins.values():
            d = data.MODULE_PINS.get(pin.clean_name)
            if (
                not d
                or not d.get("por_pull")
                or Board.is_unconnected(pin.net)
                or Board.is_ground(pin.net)
            ):
                continue
            direction, _, text = d["por_pull"].partition(":")
            ohms = float(text.rstrip("k")) * 1e3
            v = float(d.get("v") or 0)
            if not v:
                continue
            for other, r_ext, who_ext in an.pulls(pin.net):
                rail = an.rail(other)
                if rail is None or who_ext.startswith(part.ref):
                    continue
                against = (direction == "down" and rail.vnom > 0.5) or (
                    direction == "up" and rail.vnom < 0.5
                )
                if not against:
                    continue
                level = (
                    rail.vnom * ohms / (ohms + r_ext)
                    if direction == "down"
                    else v * r_ext / (ohms + r_ext)
                )
                open_drain = d["kind"] in ("od", "io_od")
                vih, vil = (0.75 if open_drain else 0.7) * v, 0.25 * v
                between = vil < level < vih
                out.append(
                    Result(
                        "",
                        f"{who}: {pin.clean_name} between reset and pinmux",
                        INFO,
                        f"{level:.2f} V: {who_ext} {r_ext / 1e3:g} kOhm to {other} against the pad's {ohms / 1e3:g} kOhm pull-{direction} at power-on reset"
                        + (" (between the logic levels)" if between else ""),
                        "the pinmux must switch the pad's pull off",
                        DOC
                        + ": pin description workbook (power-on reset state) and schematic checklist (strength of the pad pulls)",
                        "Until the pinmux is applied the pad's own pull works against the board's resistor; the level is software's to settle. "
                        + d.get("note", "")[:160],
                    )
                )
        if unknown:
            out.append(
                Result(
                    "",
                    f"{who}: pins without data",
                    INFO,
                    f"{len(unknown)}: {', '.join(unknown[:12])}{' ...' if len(unknown) > 12 else ''}",
                    "",
                    DOC,
                    "These pins are not in the pin table of the model; no level check is made on them.",
                )
            )
        return out

    # ------------------------------------------------------------ SPICE

    def spice(self, part: Part, deck: Any) -> None:
        """The power sequencer of design guide figures 5-2 to 5-5 with the module's pull-ups and loads."""
        x = part.ref.lower()
        p = lambda key: deck.p(part, key)  # noqa: E731
        a = part.address or part.ref
        hv = deck.node(
            next(
                pin.net
                for pin in part.pins.values()
                if pin.clean_name.startswith("SYS_VIN_HV")
            )
        )
        mv = deck.node(
            next(
                pin.net
                for pin in part.pins.values()
                if pin.clean_name.startswith("SYS_VIN_MV")
            )
        )
        mpo, bad, cpo, rst, prst, shdn = (
            deck.n(part, n)
            for n in (
                "MODULE_POWER_ON",
                "VDDIN_PWR_BAD_N",
                "CARRIER_POWER_ON",
                "SYS_RESET_N",
                "PERIPHERAL_RESET_N",
                "MODULE_SHDN_N",
            )
        )
        blocks.comparator(
            deck, f"{x}_hv", hv, "0", f"{x}_hvok", p("hv_min") + 0.3, p("hv_min"), 20e-6
        )
        blocks.comparator(
            deck, f"{x}_mv", mv, "0", f"{x}_mvok", p("mv_min") + 0.2, p("mv_min"), 20e-6
        )
        blocks.comparator(
            deck,
            f"{x}_mpo",
            mpo,
            "0",
            f"{x}_mpo",
            p("mpo_th") + 0.1,
            p("mpo_th") - 0.1,
            2e-6,
        )
        blocks.comparator(
            deck,
            f"{x}_bad",
            bad,
            "0",
            f"{x}_badn",
            p("bad_th") + 0.1,
            p("bad_th") - 0.1,
            2e-7,
        )
        stop = deck.setting(
            f"{a}.shutdown", ""
        )  # testbench node: 1 = the module shuts itself down (software, thermal)
        always = float(deck.setting(f"{a}.shdn_always", 0.0))
        req = f"v({x}_hvok)*v({x}_mvok)*v({x}_mpo)*v({x}_badn)" + (
            f"*(1 - v({stop}))" if stop else ""
        )
        blocks.logic(deck, f"{x}_req", f"{x}_req", req, 1e-6)
        blocks.delay(
            deck, f"{x}_cpo", f"{x}_req", f"{x}_cpo_ok", p("t_cpo"), p("t_cpo_off")
        )
        # SYS_RESET_N: released t_rst after CARRIER_POWER_ON, taken back at once with the request
        blocks.logic(deck, f"{x}_rq2", f"{x}_rq2", f"v({x}_req)*v({x}_cpo_ok)", 1e-6)
        blocks.delay(
            deck, f"{x}_rst", f"{x}_rq2", f"{x}_rst_ok", p("t_rst"), p("t_rst_off")
        )
        # the module's own rails for its pull-ups: there while it runs, gone with SYS_VIN_MV
        alive = blocks.above(mv, 2.0, 0.2)
        deck.add(
            f"B{x}_v33 {x}_v33 0 V = min(3.3*v({x}_cpo_ok), max(v({mv}), 0))",
            f"B{x}_v18 {x}_v18 0 V = min(1.8*v({x}_req), max(v({mv}), 0))",
            f"B{x}_v18a {x}_v18a 0 V = min(1.8, max(v({mv}), 0))",
            f"R{x}_cpo {x}_v33 {cpo} 10k",
            f"R{x}_rst {x}_v18 {rst} 10k",
            f"R{x}_prst {x}_v18 {prst} 100k",
            f"R{x}_shdn {x}_v18{'a' if always else ''} {shdn} 10k",
            f"R{x}_shdn_pd {shdn} 0 50k",
            f"R{x}_bad {mv} {bad} 10k",
            f"R{x}_mpo {mv} {mpo} 10k",
            f"B{x}_cpo_lo {x}_cpo_lo 0 V = (1 - v({x}_cpo_ok)) * {alive}",
            f"B{x}_rst_lo {x}_rst_lo 0 V = (1 - v({x}_rst_ok)) * {alive}",
            f"R{x}_cpo_lo {x}_cpo_lo 0 1meg",
            f"R{x}_rst_lo {x}_rst_lo 0 1meg",
        )
        blocks.open_drain(deck, f"{x}_cpo_od", cpo, f"{x}_cpo_lo", 100.0)
        blocks.open_drain(deck, f"{x}_rst_od", rst, f"{x}_rst_lo", 100.0)
        if (
            stop
        ):  # the module's own shutdown: MODULE_SHDN_N low for as long as the request lasts (section 5.1.2)
            deck.add(
                f"B{x}_shdn_lo {x}_shdn_lo 0 V = v({stop}) * {alive}",
                f"R{x}_shdn_lo {x}_shdn_lo 0 1meg",
            )
            blocks.open_drain(deck, f"{x}_shdn_od", shdn, f"{x}_shdn_lo", 100.0)
        # PRSNT0 is tied to PRSNT1 on the module
        try:
            deck.add(
                f"R{x}_prsnt {deck.n(part, 'PRSNT0')} {deck.n(part, 'PRSNT1')} 10m"
            )
        except KeyError:
            pass
        # loads: scenario settings, drawn while the module runs
        p_hv = float(deck.setting(f"{a}.p_hv", 0.0))
        i_mv = float(deck.setting(f"{a}.i_mv", 0.0))
        c_hv = float(deck.setting(f"{a}.c_hv", 0.0))
        if p_hv:
            deck.add(
                f"B{x}_ihv {hv} 0 I = v({x}_cpo_ok)*v({x}_hvok)*{p_hv:.6g}/max(v({hv}), 5)"
            )
        if i_mv:
            deck.add(
                f"B{x}_imv {mv} 0 I = v({x}_req)*{i_mv:.6g}*min(max(v({mv})/4, 0), 1)"
            )
        if c_hv:
            deck.add(f"C{x}_hv {hv} {x}_chv {c_hv:.6g}", f"R{x}_chv {x}_chv 0 5m")
        try:
            bb = deck.n(part, "PMIC_BBATT")
            deck.add(f"B{x}_bb {bb} 0 I = 50u*min(max(v({bb})/1.5, 0), 1)")
        except KeyError:
            pass


__all__ = ["JetsonAgxOrin", "SEQUENCE"]
