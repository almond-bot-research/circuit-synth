"""Signal switches: parts that join two nets while a control input is active.

A signal switch (analogue switch, bus switch) has no direction and no logic
levels of its own; what matters about it before a board is built is

* that the checks follow a net **through** a channel that can be on: the
  pull-ups and pins behind it belong to the same I2C line, with the
  on-resistance in series and the on-capacitance added
  (:meth:`~.base.PartModel.switches`, :class:`~.base.SwitchPath`);
* that a channel is **open** while its supply or its control input is low:
  a source on one side then does not reach a pin on the other, which is what
  an isolating switch is put on a board for.  The sequencing rule of the
  ``domains`` check asks :meth:`~..analysis.Analysis.on_from` for the group
  from which a channel can be on;
* that the part itself stands what is on its pins: the signal range with
  the supply up, and the voltage it isolates with the supply at 0 V
  (powered-off protection), from its own data sheet.

No SPICE side: a closed channel is a few ohms and an open one a few
picofarads, which no testbench of a supply tree needs.
"""

from __future__ import annotations

from typing import Any

from ..netlist import Board, Part
from ..results import FAIL, INFO, PASS, SKIP, STOPS, WARN, Result
from ..values import fmt
from .base import Fidelity, I2CPort, PartModel, SwitchPath, register
from .ics import strap
from .pindata import tca9546a, tmux1511


def _who(part: Part) -> str:
    return f"{part.ref} {part.value} ({part.address})"


class SignalSwitch(PartModel):
    """Independent 1:1 channels, each between two pins and with one control pin.

    A subclass names the channels and gives the data sheet's figures.  The
    checks made here are the two the part's own data sheet sets: the signal
    range with the supply up and, for a part with powered-off protection,
    the voltage on its pins while its supply is at 0 V.
    """

    # (pin of one end, pin of the other end, control pin or "" for a channel that is on whenever powered)
    channels: tuple[tuple[str, str, str], ...] = ()
    supply_pin: str = "VDD"
    enable_high: bool = True
    r_on: float = 0.0  # ohms, maximum
    c_on: float = 0.0  # F, maximum, both pins of a channel that is on
    c_off: float = 0.0  # F, maximum, one pin of a channel that is off
    leak_off: float | None = None  # A, maximum through a pin of an open channel
    off_protected: bool = False
    v_on_max: float | str | None = (
        None  # highest signal voltage with the supply up (number or expression of the supply pin)
    )
    v_off_max: float | None = (
        None  # highest signal voltage with the supply at 0 V for which the channel stays open
    )
    figures: str = ""  # where the figures are in the data sheet

    def switches(self, part: Part, an: Any) -> list[SwitchPath]:
        out: list[SwitchPath] = []
        for one, two, control in self.channels:
            a, b = part.pins_named(one), part.pins_named(two)
            if len(a) != 1 or len(b) != 1:
                continue
            # A package without this channel's own control pin: taken as on whenever powered, which claims no
            # isolation beyond that of the supply.
            sel = part.pins_named(control) if control else []
            out.append(
                SwitchPath(
                    a[0].net,
                    b[0].net,
                    f"{one}-{two}",
                    (a[0].number, b[0].number),
                    self.r_on,
                    self.c_on,
                    self.c_off,
                    self.supply_pin,
                    sel[0].net if len(sel) == 1 else None,
                    control if len(sel) == 1 else "",
                    self.enable_high,
                    self.off_protected,
                    self.leak_off,
                    f"{self.doc}, {self.figures}" if self.figures else self.doc,
                )
            )
        return out

    def facts(self, part: Part, an: Any) -> dict[str, Any]:
        usable = {path.name for owner, path in an.switch_paths() if owner is part}
        return {
            "channels": [
                {
                    "name": path.name,
                    "a": path.a,
                    "b": path.b,
                    "control": path.enable,
                    "can_be_on": path.name in usable,
                }
                for path in self.switches(part, an)
            ]
        }

    def checks(self, part: Part, an: Any) -> list[Result]:
        rows: list[Result] = []
        who = _who(part)
        paths = self.switches(part, an)
        usable = {path.name for owner, path in an.switch_paths() if owner is part}
        rail = an.supply_rail(part, self.supply_pin)
        ends = [
            (name, pin.net)
            for one, two, _control in self.channels
            for name in (one, two)
            for pin in part.pins_named(name)
            if not Board.is_unconnected(pin.net) and not Board.is_ground(pin.net)
        ]
        # What each channel joins and when it can be on.
        cfg = an.config
        for path in paths:
            nets = f"{path.a} to {path.b}"
            open_pin = Board.is_unconnected(path.a) or Board.is_unconnected(path.b)
            if open_pin or path.a == path.b:
                continue  # a channel that is not used
            if path.name not in usable:
                grounded = Board.is_ground(path.a) or Board.is_ground(path.b)
                tied = (
                    f"{path.enable_name} on {path.enable}"
                    if path.enable is not None
                    else "no control pin"
                )
                rows.append(
                    Result(
                        "",
                        f"{who}: channel {path.name}",
                        INFO if grounded else WARN,
                        (
                            f"{nets}: switches a net to ground; the checks do not follow it"
                            if grounded
                            else f"{nets}: never on ({tied})"
                        ),
                        "",
                        path.source,
                        (
                            ""
                            if grounded
                            else "A channel with nets on both pins whose control input is tied to its inactive level never conducts."
                        ),
                    )
                )
                continue
            when = (
                f"on while {path.enable_name} ({path.enable}) is {'high' if path.enable_high else 'low'}"
                if path.enable is not None
                else "on whenever powered"
            )
            if cfg and cfg.sequence:
                index, why = an.on_from(part, path)
                when += f"; can be on from group {an.group_name(index)} ({why})"
            rows.append(
                Result(
                    "",
                    f"{who}: channel {path.name}",
                    INFO,
                    f"{nets}: {when}",
                    "",
                    path.source,
                    f"On: {fmt(self.r_on, 'Ω')} at the most in series, {fmt(self.c_on, 'F')} at the most to ground. "
                    "The netlist checks follow a net through a channel that can be on.",
                )
            )
        # 1. Signal range with the supply up.
        if self.v_on_max is not None and ends:
            limit = an.evaluate(self.v_on_max, part, "min")
            levels = [
                (level.vmax, name, net)
                for name, net in ends
                if (level := an.level(net)) is not None
            ]
            if limit is None or not levels:
                rows.append(
                    Result(
                        "",
                        f"{who}: signal range with the supply up",
                        SKIP,
                        f"{self.supply_pin} is on no known rail"
                        if limit is None
                        else "no level known on its signal pins",
                        f"<= {self.v_on_max}",
                        f"{self.doc}, recommended operating conditions",
                    )
                )
            else:
                volts, name, net = max(levels)
                ok = volts <= limit + 1e-9
                rows.append(
                    Result(
                        "",
                        f"{who}: signal range with the supply up",
                        PASS if ok else FAIL,
                        f"up to {volts:.2f} V ({name} on {net}; {len(levels)} pins looked at)",
                        f"<= {limit:.2f} V ({self.v_on_max} with {self.supply_pin} at its lowest)",
                        f"{self.doc}, recommended operating conditions",
                        "Levels as the domains check finds them: the supply of a driver or the solution of the resistor network.",
                        "" if ok else STOPS,
                    )
                )
        # 2. Voltage on the pins while the supply is at 0 V.
        if (
            self.off_protected
            and self.v_off_max is not None
            and rail is not None
            and cfg
            and cfg.sequence
        ):
            own = cfg.group_index(rail.seq)
            early: list[tuple[float, str, str, str]] = []
            for name, net in ends:
                for src in an.sources(net, through=False):
                    src_rail = an.rail(src.rail)
                    if src_rail is None:
                        continue
                    group = src.group or src_rail.seq
                    if cfg.group_index(group) < own:
                        early.append(
                            (
                                src_rail.vmax,
                                name,
                                net,
                                f"{src.text} (group {group or an.group_name(-1)})",
                            )
                        )
            leak = (
                f"; the channels stay open, {fmt(self.leak_off, 'A')} at the most through a pin"
                if self.leak_off is not None
                else ""
            )
            limit = f"<= {self.v_off_max:g} V with {self.supply_pin} at 0 V{leak}"
            src_doc = f"{self.doc}, recommended operating conditions and powered-off protection"
            if not early:
                rows.append(
                    Result(
                        "",
                        f"{who}: powered-off protection",
                        PASS,
                        f"no source on its signal pins is up before {self.supply_pin} ({rail.net}, group {rail.seq or an.group_name(-1)})",
                        limit,
                        src_doc,
                        "Rail order from board.toml [sequence]; sources are push-pull drivers and resistors to rails.",
                    )
                )
            else:
                volts = max(item[0] for item in early)
                pins = sorted({f"{name} ({net})" for _v, name, net, _t in early})
                worst = max(early)
                ok = volts <= self.v_off_max + 1e-9
                rows.append(
                    Result(
                        "",
                        f"{who}: powered-off protection",
                        PASS if ok else FAIL,
                        f"up to {volts:.2f} V on {', '.join(pins)} while {self.supply_pin} ({rail.net}, group {rail.seq}) is at 0 V: {worst[3]}",
                        limit,
                        src_doc,
                        "Rail order from board.toml [sequence]. What the open channel keeps from the pins behind it is "
                        "judged by the domains check, pin by pin.",
                        "" if ok else STOPS,
                    )
                )
        return rows


@register
class TMUX1511(SignalSwitch):
    name = "TMUX1511"
    mpn = ("TMUX1511*",)
    doc = tmux1511.DOC
    summary = "four 1:1 signal switches, 1.5 V to 5.5 V, powered-off protection to 3.6 V, 1.8 V logic"
    pins = tmux1511.PINS
    channels = tuple((f"S{i}", f"D{i}", f"SEL{i}") for i in (1, 2, 3, 4))
    supply_pin = "VDD"
    enable_high = True  # truth table 7-1: SELx = 1, conducting
    r_on = tmux1511.R_ON_MAX
    c_on = tmux1511.C_ON_MAX
    c_off = tmux1511.C_OFF_MAX
    leak_off = tmux1511.I_POFF_MAX  # the larger of IPOFF (2 uA, supply at 0 V) and IS(OFF) (100 nA, supply up)
    off_protected = True
    v_on_max = f"min(2*VDD, {tmux1511.V_SIGNAL_MAX})"
    v_off_max = tmux1511.V_POFF_MAX
    figures = "sections 5.5 and 5.6: RON 4.5 Ohm max, CON 6 pF max, COFF 4 pF max, IPOFF 2 uA max"


@register
class TCA9546A(SignalSwitch):
    """Four-channel I2C switch: SCL to SCn and SDA to SDn, each channel closed by a bit that software writes.

    The checks cannot know which bits are set, so every channel is taken as on whenever the part has its
    supply (channels with no control pin): the bus is seen with all branches connected, which is the worst
    case for its capacitance and for the current a driver sinks, and compares addresses that software may
    never join.
    """

    name = "TCA9546A"
    # Not the PCA9546A: same pinout and address, but a data sheet of its own, which SCPS205B does not name.
    mpn = ("TCA9546A*",)
    doc = tca9546a.DOC
    summary = "4-channel I2C switch with reset, 1.65 V to 5.5 V"
    pins = tca9546a.PINS
    # (upstream pin, channel pin, no control pin: software closes a channel; taken as on whenever powered)
    channels = tuple(
        (up, f"{down}{n}", "")
        for n in range(4)
        for up, down in (("SCL", "SC"), ("SDA", "SD"))
    )
    supply_pin = "VCC"
    r_on = tca9546a.R_ON_MAX
    c_on = tca9546a.C_UPSTREAM_MAX + tca9546a.C_CHANNEL_MAX
    c_off = tca9546a.C_CHANNEL_MAX
    leak_off = None  # 1 uA is given for VCC 1.65 V to 5.5 V only: no figure for the part without its supply
    off_protected = False
    v_on_max = 6.0  # recommended operating conditions: SCL, SDA up to 6 V
    v_off_max = None
    figures = "section 6.5: RON 70 Ohm max at VCC 1.65 V to 1.95 V, Cio(OFF) 19 pF and 8 pF max"
    fidelity = Fidelity(
        "pin data",
        captures=(
            "the address 0x70 + A2 A1 A0 on SCL / SDA, each address pin tied directly to VCC or ground "
            "(section 8.6.1, figure 13)",
            "each channel as a pass switch from SCL to SCn and from SDA to SDn: 70 Ohm at the most in series at "
            "VCC 1.65 V to 1.95 V, 19 pF + 8 pF at the most when closed (section 6.5); the I2C and level checks "
            "follow a bus through it",
            "every channel taken as on whenever the part has its supply: software closes them, and the netlist "
            "cannot know which. The bus is seen with all branches connected, the worst case for its capacitance "
            "and for the current a driver sinks",
            "a pull-up of its own on every channel line in use: the pass transistor carries a high level only up "
            "to Vpass, 0.5 V to 1.1 V at VCC 1.65 V to 1.95 V (sections 6.5, 9.2.2)",
            "supply 1.65 V to 5.5 V; pins to 7 V absolute maximum, SCL and SDA to 6 V in operation; input "
            "thresholds 0.3 and 0.7 x VCC; SDA sinks 3 mA at 0.4 V (sections 6.1, 6.3, 6.5)",
        ),
        omits=(
            "which channels software closes: addresses on branches that are never joined are compared with each "
            "other",
            "isolation with the supply off: the data sheet gives the pin leakage (1 uA) for VCC 1.65 V to 5.5 V "
            "only and no figure for VCC at 0 V, so none is claimed",
            "the rise above Vpass on a side whose own pull-up is weak: the checks add the pull-ups of all joined "
            "nets, which is right for the low level and for the sink current and optimistic there",
            "the RESET input beyond its levels, the control register and the bus timing; no SPICE model",
        ),
        figures=(
            "sections 6.1, 6.3, 6.5",
            "section 8.6.1, figure 13",
            "section 9.2.2",
        ),
        origin="written from Texas Instruments SCPS205B (TCA9546A), rev B",
    )

    def facts(self, part: Part, an: Any) -> dict[str, Any]:
        """The channels, and the address the straps on A2 to A0 set (None when one is not tied directly)."""
        out = super().facts(part, an)
        bits: int | None = 0
        texts = []
        for n in range(3):
            kind, _ohms, text = strap(part, f"A{n}", an)
            texts.append(f"A{n} {text}")
            if bits is None:
                continue
            if kind == "rail":
                bits |= 1 << n
            elif kind != "gnd":
                bits = None
        out["i2c_address"] = None if bits is None else 0x70 | bits
        out["addr_strap"] = ", ".join(texts)
        return out

    def i2c(self, part: Part, an: Any) -> list[I2CPort]:
        """The part as a target on its upstream bus, at the address of its straps."""
        f = an.facts(part)
        scl = next((p.net for p in part.pins_named("SCL")), None)
        sda = next((p.net for p in part.pins_named("SDA")), None)
        if f["i2c_address"] is None or not scl or not sda:
            return []
        return [
            I2CPort(
                scl,
                sda,
                (f["i2c_address"],),
                tca9546a.C_UPSTREAM_MAX,
                "target",
                f"{part.ref} {f['addr_strap']}",
            )
        ]

    def checks(self, part: Part, an: Any) -> list[Result]:
        """The switch's rows, the address straps, and a pull-up on every channel line in use."""
        rows = super().checks(part, an)
        who = _who(part)
        f = an.facts(part)
        ok = f["i2c_address"] is not None
        rows.append(
            Result(
                "",
                f"{who}: address straps",
                PASS if ok else FAIL,
                f["addr_strap"] + (f": 0x{f['i2c_address']:02X}" if ok else ""),
                "A2 to A0 tied directly to VCC or ground",
                f"{self.doc}, section 8.6.1, figure 13",
            )
        )
        # A used channel needs a pull-up of its own: the pass transistor carries a high only up to Vpass.
        lo, _typ, hi = tca9546a.V_PASS_1V8
        for n in range(4):
            for name in (f"SC{n}", f"SD{n}"):
                for pin in part.pins_named(name):
                    if Board.is_unconnected(pin.net):
                        continue
                    ups = [
                        (other, ohms, by)
                        for other, ohms, by in an.pulls(pin.net, through=False)
                        if not Board.is_ground(other) and an.rail(other) is not None
                    ]
                    rows.append(
                        Result(
                            "",
                            f"{who}: pull-up on {name} ({pin.net})",
                            PASS if ups else FAIL,
                            (
                                ", ".join(
                                    f"{by} {ohms / 1e3:.3g} kOhm to {other}"
                                    for other, ohms, by in ups
                                )
                                if ups
                                else "none on this side of the switch"
                            ),
                            "a pull-up on every channel line in use",
                            f"{self.doc}, section 6.5 (Vpass {lo} V to {hi} V at VCC 1.65 V to 1.95 V) and section 9.2.2",
                            "The switch passes a high level only up to Vpass; the channel's own resistor takes the line to its rail.",
                        )
                    )
        rows.append(
            Result(
                "",
                f"{who}: channels",
                INFO,
                "taken as on whenever the part is powered: software closes them, and the netlist cannot know which",
                "",
                self.doc,
                "No isolation is claimed with VCC at 0 V: the data sheet gives no leakage figure for that state.",
            )
        )
        return rows
