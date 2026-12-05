"""Interface and housekeeping ICs: pin data, straps, addresses and limits from their data sheets.

Most of these models have no SPICE side: what matters about them before a
board is built is what the netlist configures (an address, a current limit,
a port role) and whether every pin sees a level it accepts.  The camera
power protector has one, for its current limit and fault timing.
"""

from __future__ import annotations

from typing import Any

from ..netlist import Board, Part
from ..results import FAIL, INFO, MARGIN, PASS, STOPS, WARN, Result
from ..spice import blocks
from ..values import fmt
from . import _util as u
from ._util import Span
from .base import Fidelity, I2CPort, Param, PartModel, RailOut, register
from .pindata import (
    ap22615,
    ap22653,
    at24c02d,
    at24mac402,
    cp2102n,
    esd862,
    hd3ss3220,
    i210,
    max20087,
    max96724,
    mcp2518fd,
    pcal6416a,
    sn74axc4t774,
    sn74lvc157a,
    tcan334g,
    tcan1042hgv,
    tpd4e001,
    tpd4e02b04,
    tps7a20,
    tsd05,
)


def _who(part: Part) -> str:
    return f"{part.ref} {part.value} ({part.address})"


def strap(part: Part, pin: str, an: Any) -> tuple[str, float | None, str]:
    """How a strap pin is tied: ("gnd" | "rail" | "open" | "divider" | "pull", fraction or ohms, description)."""
    net = u.pin_net(part, pin)
    if net is None:
        return "open", None, "not connected"
    if Board.is_ground(net):
        return "gnd", None, "tied to ground"
    if an.rail(net) is not None:
        return "rail", None, f"tied to {net}"
    div = u.divider(an.board, net)
    if div is not None:
        return "divider", None, div.describe()
    res = u.resistors(an.board, net)
    if len(res) == 1:
        p, v, other = res[0]
        where = "ground" if Board.is_ground(other) else other
        return (
            ("down" if Board.is_ground(other) else "up"),
            v.nominal,
            f"{p.ref} {fmt(v.nominal, 'Ohm')} to {where}",
        )
    return "other", None, f"on {net}"


def _i2c_port(
    part: Part,
    an: Any,
    scl: str,
    sda: str,
    addresses: tuple[int, ...],
    why: str,
    cin: float = 10e-12,
) -> list[I2CPort]:
    a, b = u.pin_net(part, scl), u.pin_net(part, sda)
    if not a or not b:
        return []
    return [I2CPort(a, b, addresses, cin, "target", why)]


# ---------------------------------------------------------------------------- USB Type-C


@register
class HD3SS3220(PartModel):
    name = "HD3SS3220"
    mpn = ("HD3SS3220*",)
    doc = hd3ss3220.DOC
    summary = "USB Type-C DRP port controller with SuperSpeed 2:1 mux"
    pins = hd3ss3220.PINS
    divider_ok = ("PORT", "CURRENT_MODE", "ADDR", "VBUS_DET")
    ADVERT = {
        "default": (64e-6, 80e-6, 96e-6),
        "1.5 A": (166e-6, 180e-6, 194e-6),
        "3 A": (304e-6, 330e-6, 356e-6),
    }

    def facts(self, part: Part, an: Any) -> dict[str, Any]:
        f: dict[str, Any] = {}
        vdd5 = u.pin_net(part, "VDD5")
        kind, ohms, text = strap(part, "PORT", an)
        role = {"gnd": "UFP", "down": "UFP", "open": "DRP"}.get(kind)
        if kind in ("rail", "up"):
            role = "DFP"
        f["role"], f["port_strap"], f["port_ohms"] = role, text, ohms
        kind, ohms, text = strap(part, "CURRENT_MODE", an)
        f["current_strap"] = text
        if kind in ("open", "gnd", "down"):
            f["advertises"] = "default"
        elif kind == "up" and ohms is not None:
            # against the internal 275 kOhm pull-down: mid level = 1.5 A, high level = 3 A
            frac = 275e3 / (275e3 + ohms)
            f["current_frac"] = frac
            f["advertises"] = (
                "3 A"
                if frac > 0.9
                else ("1.5 A" if 0.28 <= frac <= 0.56 else "undefined")
            )
        elif kind == "rail":
            f["advertises"] = "3 A"
        kind, _ohms, text = strap(part, "ADDR", an)
        f["mode"] = {"open": "GPIO", "gnd": "I2C", "rail": "I2C"}.get(kind, "?")
        f["i2c_address"] = {"gnd": 0x47, "rail": 0x67}.get(kind)
        det = u.pin_net(part, "VBUS_DET")
        if det:
            res = u.resistors(an.board, det)
            if len(res) == 1:
                f["r_vbus"] = u.span(res[0][1])
                f["vbus_net"] = res[0][2]
        f["vdd5"] = vdd5
        return f

    def i2c(self, part: Part, an: Any) -> list[I2CPort]:
        addr = an.facts(part).get("i2c_address")
        return (
            _i2c_port(part, an, "SCL/OUT2", "SDA/OUT1", (addr,), "ADDR strap")
            if addr
            else []
        )

    def checks(self, part: Part, an: Any) -> list[Result]:
        f = an.facts(part)
        who = _who(part)
        doc = self.doc
        out = [
            Result(
                "",
                f"{who}: port role",
                INFO if f["role"] else FAIL,
                f"{f['role']} (PORT {f['port_strap']})",
                "",
                f"{doc}, pin functions: PORT high = DFP, open = DRP, low = UFP",
                "",
                "" if f["role"] else STOPS,
            )
        ]
        if f.get("port_ohms") and f["role"] == "DFP":
            # level against the internal 1.1 MOhm pull-down must be within 0.3 V of VDD5
            drop = 5.5 * f["port_ohms"] * 1.05 / (1.1e6 * 0.7 + f["port_ohms"])
            ok = drop <= 0.3
            out.append(
                Result(
                    "",
                    f"{who}: PORT high level",
                    PASS if ok else FAIL,
                    f"{drop * 1e3:.0f} mV below VDD5 through {fmt(f['port_ohms'], 'Ohm')}",
                    "within 0.3 V of VDD5 (VIH); 4.7 kOhm nominal",
                    f"{doc}, 5.3 and 5.5",
                    "Against the internal pull-down of 1.1 MOhm typ (taken 30 % low).",
                    "" if ok else STOPS,
                )
            )
        adv = f.get("advertises")
        if f["role"] in ("DFP", "DRP"):
            text = f"{adv} ({f['current_strap']})"
            if "current_frac" in f:
                text += (
                    f": {f['current_frac']:.3f} x VDD5 against the internal 275 kOhm"
                )
            ok = adv != "undefined"
            out.append(
                Result(
                    "",
                    f"{who}: current advertisement",
                    INFO if ok else FAIL,
                    text,
                    "mid level 0.28 to 0.56 x VDD5 = 1.5 A; within 0.3 V of VDD5 = 3 A; low = default",
                    f"{doc}, 5.5 and pin functions",
                    "The tolerance of the internal pull-down is not in the data sheet.",
                    "" if ok else STOPS,
                )
            )
            if adv in self.ADVERT:
                lo, typ, hi = self.ADVERT[adv]
                out.append(
                    Result(
                        "",
                        f"{who}: CC pull-up current for {adv}",
                        INFO,
                        f"{lo * 1e6:.0f} / {typ * 1e6:.0f} / {hi * 1e6:.0f} uA",
                        "",
                        f"{doc}, 5.5",
                        (
                            "USB Type-C asks 80 uA +/-20 % (default), 180 uA +/-8 % (1.5 A), 330 uA +/-8 % (3 A): the part's own limits are inside these."
                            if adv != "3 A"
                            else "The 3 A minimum is printed as 34 uA in the data sheet (taken as 304)."
                        ),
                    )
                )
        out.append(
            Result(
                "",
                f"{who}: control interface",
                INFO,
                f"{f['mode']} mode"
                + (
                    f", address 0x{f['i2c_address']:02X}"
                    if f.get("i2c_address")
                    else ""
                ),
                "",
                f"{doc}, pin functions: ADDR open = GPIO mode",
            )
        )
        if "r_vbus" in f:
            r = f["r_vbus"]
            ok = 855e3 <= r.lo and r.hi <= 920e3
            out.append(
                Result(
                    "",
                    f"{who}: VBUS_DET resistor",
                    PASS if ok else FAIL,
                    f"{r.text('Ohm')} from {f['vbus_net']}",
                    "855 kOhm to 920 kOhm",
                    f"{doc}, 5.5 (RVBUS)",
                    "The recommended operating conditions print 880 / 900 / 910 kOhm, the electrical characteristics 855 / 887 / 920 kOhm; the wider table is used.",
                    "" if ok else MARGIN,
                )
            )
        else:
            out.append(
                Result(
                    "",
                    f"{who}: VBUS_DET resistor",
                    FAIL,
                    "no single resistor on VBUS_DET",
                    "one resistor of about 900 kOhm to VBUS",
                    f"{doc}, pin functions",
                    "",
                    STOPS,
                )
            )
        # supplies: pins pulled up to another supply than VDD5 need VDD5 first
        rail5, rail33 = an.supply_rail(part, "VDD5"), an.supply_rail(part, "VCC33")
        if rail5 is not None and rail33 is not None and an.config:
            a, b = an.config.group_index(rail5.seq), an.config.group_index(rail33.seq)
            ok = a < b
            out.append(
                Result(
                    "",
                    f"{who}: VDD5 before VCC33",
                    PASS if ok else WARN,
                    f"{rail5.net} in group {rail5.seq or '?'}, {rail33.net} in group {rail33.seq or '?'}",
                    "VDD5 at least 2 ms before VCC33 when a non-failsafe pin (DIR, ...) is pulled up to another supply than VDD5",
                    f"{doc}, 6.3.12 and figure 6-2",
                    "Order from the sequencing groups of board.toml; the time between the rails is in the power-on simulation.",
                    "" if ok else MARGIN,
                )
            )
        return out


# ---------------------------------------------------------------------------- load switches


class _LoadSwitch(PartModel):
    conversion = "switch"
    in_pin = "IN"
    out_pins: tuple[str, ...] = ("OUT",)
    r_dis: tuple[float, str] | None = (
        None  # (output discharge resistance while off, where the data sheet says so)
    )
    r_on_max = 0.0  # Ohm, over temperature
    en_pin = "EN"
    set_pin = "ISET"
    r_range = (0.0, 0.0)

    def limit(self, r: Span) -> Span | None:
        raise NotImplementedError

    def rated(self, part: Part, an: Any) -> float | None:
        return None

    def facts(self, part: Part, an: Any) -> dict[str, Any]:
        f: dict[str, Any] = {}
        net = u.pin_net(part, self.set_pin)
        hit = u.resistor_to_ground(an.board, net) if net else None
        if hit:
            f["r_set"] = u.span(hit[1])
            f["r_set_part"] = hit[0]
            lim = self.limit(f["r_set"])
            if lim is not None:
                f["ilim"] = lim
        rated = self.rated(part, an)
        if rated is not None:
            f["iout_max"] = rated
        f["enable"] = u.pin_net(part, self.en_pin)
        return f

    def rails(self, part: Part, an: Any) -> list[RailOut]:
        vin = u.pin_net(part, self.in_pin)
        rail = an.rail(vin) if vin else None
        if rail is None:
            return []
        lim = an.facts(part).get("ilim")
        out = []
        for name in self.out_pins:
            net = u.pin_net(part, name)
            if net:
                out.append(
                    RailOut(
                        net,
                        rail.vmin,
                        rail.vnom,
                        rail.vmax,
                        vin,
                        f"{vin} switched by {part.ref} {part.value}",
                        u.pin_net(part, self.en_pin),
                        tuple(lim) if lim else None,
                    )
                )
        return out

    def checks(self, part: Part, an: Any) -> list[Result]:
        f = an.facts(part)
        who = _who(part)
        out: list[Result] = []
        if "r_set" not in f:
            out.append(
                Result(
                    "",
                    f"{who}: current-limit resistor",
                    FAIL,
                    f"no single resistor from {self.set_pin} to ground",
                    "",
                    self.doc,
                    "",
                    STOPS,
                )
            )
            return out
        r = f["r_set"]
        lo, hi = self.r_range
        ok = lo <= r.lo and r.hi <= hi
        out.append(
            Result(
                "",
                f"{who}: current-limit resistor",
                PASS if ok else FAIL,
                f"{f['r_set_part'].ref} {r.text('Ohm')}",
                f"{fmt(lo, 'Ohm')} to {fmt(hi, 'Ohm')}",
                self.doc,
                "",
                "" if ok else STOPS,
            )
        )
        if "ilim" in f:
            out.append(
                Result(
                    "",
                    f"{who}: current limit",
                    INFO,
                    f["ilim"].text("A"),
                    "",
                    self.doc,
                    self.limit_note,
                )
            )
        en = f.get("enable")
        if en:
            lv = an.level(en)
            if lv is None:
                out.append(
                    Result(
                        "",
                        f"{who}: enable input defined",
                        FAIL,
                        f"nothing sets the level of {en} when it is not driven",
                        "a defined level; the pin must not float",
                        self.doc,
                        "",
                        MARGIN,
                    )
                )
        return out

    limit_note = ""


@register
class AP22615(_LoadSwitch):
    name = "AP22615"
    mpn = ("AP22615*",)
    doc = ap22615.DOC
    summary = (
        "3 A load switch with adjustable current limit, reverse blocking, fault flag"
    )
    pins = ap22615.PINS
    r_range = (1.94e3 * 0.99, 6.8e3 * 1.01)
    r_dis = (
        100.0,
        "discharge resistance RDIS 100 Ohm typ at VIN = 5 V, disabled (no maximum)",
    )
    r_on_max = 0.05
    limit_note = "ILIM = 6800 / RLIM (typical). The data sheet gives limits at two resistors only: 3.1 / 3.6 / 4.2 A at 1.94 kOhm and 0.75 / 1 A at 6.8 kOhm (no maximum); the spread in between is interpolated from these (-14 % to -25 % low, +17 % high)."

    def limit(self, r: Span) -> Span:
        def low(ohms: float) -> float:
            t = (ohms - 1.94e3) / (6.8e3 - 1.94e3)
            return 1 - (0.139 + t * (0.25 - 0.139))

        return Span(6800 / r.hi * low(r.hi), 6800 / r.nom, 6800 / r.lo * 1.17)

    def rated(self, part: Part, an: Any) -> float | None:
        rail = an.supply_rail(part, "IN")
        return 3.0 if rail is None or rail.vmin >= 4.0 else 1.5


@register
class AP22653(_LoadSwitch):
    name = "AP22653"
    mpn = ("AP22653*", "AP22652*")
    doc = ap22653.DOC
    summary = (
        "2.1 A load switch with adjustable current limit, reverse blocking, fault flag"
    )
    pins = ap22653.PINS
    en_pin = "EN/EN"
    set_pin = "ILIM"
    r_range = (10e3 * 0.99, 210e3 * 1.01)
    r_on_max = 0.135
    limit_note = "Best-fit equations of the data sheet (R in kOhm, mA): min 28955 / R^1.075, typ 30321 / R^1.055, max 31033 / R^1.031, over temperature and process; resistor tolerance added here."

    def limit(self, r: Span) -> Span:
        return Span(
            28.955 / (r.hi / 1e3) ** 1.075,
            30.321 / (r.nom / 1e3) ** 1.055,
            31.033 / (r.lo / 1e3) ** 1.031,
        )

    def rated(self, part: Part, an: Any) -> float | None:
        return 2.1


@register
class MAX20087(_LoadSwitch):
    name = "MAX20087"
    mpn = ("MAX20087*",)
    doc = max20087.DOC
    summary = (
        "quad camera power protector: four current-limited switches, I2C diagnostics"
    )
    pins = max20087.PINS
    out_pins = ("OUT1", "OUT2", "OUT3", "OUT4")
    r_range = (12e3, 112e3)
    limit_note = "ILIM = 600 mA x RISET / 100 kOhm, +/-8 % (stated at 50 kOhm and 100 kOhm), per output; resistor tolerance added. A channel that stays in current limit for 20 ms (10 ms below 2 V) turns off and retries after 250 ms."
    ADDRESSES = {
        "A": (0x28, 0x29),
        "B": (0x2A, 0x2B),
        "C": (0x2C, 0x2D),
        "D": (0x2E, 0x2F),
    }

    params = {
        "ilim_acc": Param.of(0.92, 1.0, 1.08, "current limit accuracy, +/-8 %"),
        "ron": Param.of(
            0.4, 0.4, 0.7, "on-resistance per channel: 400 mOhm typ, 700 mOhm max"
        ),
        "t_oc": Param.of(
            20e-3, 20e-3, 20e-3, "shorted-output detection time, typ (no limits given)"
        ),
        "t_short": Param.of(
            10e-3,
            10e-3,
            10e-3,
            "hard-short detection time (output below 2 V), typ (no limits given)",
        ),
        "t_retry": Param.of(0.225, 0.25, 0.275, "shorted-output retry time"),
        "v_short": Param.of(1.8, 1.9, 2.0, "hard-short comparator threshold"),
        "en_r": Param.of(1.3, 1.3, 1.3, "EN input high level, rising (max)"),
        "uvlo_f": Param.of(
            2.5, 2.7, 2.9, "undervoltage lockout of VDD and of IN, falling"
        ),
        "ov_r": Param.of(15.8, 16.5, 17.1, "input overvoltage threshold, rising"),
    }
    fidelity = Fidelity(
        "behavioural",
        captures=(
            "each output as a switch with its on-resistance and the current limit set by the ISET resistor of the netlist (600 mA x RISET / 100 kOhm)",
            "soft start: the current limit ramps from zero in 0.5 ms; soft shutdown in 0.25 ms",
            "fault timing: 20 ms in current limit (10 ms with the output below 2 V) turns the channel off; retry after 250 ms",
            "enable input, undervoltage lockout of VDD and IN, input overvoltage shutdown; reverse blocking",
        ),
        omits=(
            "the I2C registers: every channel is taken as enabled (CONFIG.EN set) unless the setting <address>.on is 0",
            "thermal shutdown (a channel in current limit dissipates up to ILIM x VIN for the detection time)",
            "the 100 us short-to-battery comparator timing; diagnostics, ADC, INT output",
            "limits of the detection times: the data sheet gives typical values only",
        ),
        figures=(
            "Electrical Characteristics (switch, timing)",
            "Equation 1 (current limit)",
            "Current-Limit/Short-Circuit Protection",
            "Soft-Start/Soft-Shutdown",
        ),
    )

    def limit(self, r: Span) -> Span:
        return Span(
            0.6 * r.lo / 100e3 * 0.92, 0.6 * r.nom / 100e3, 0.6 * r.hi / 100e3 * 1.08
        )

    def rated(self, part: Part, an: Any) -> float | None:
        return None

    def spice(self, part: Part, deck: Any) -> None:
        x = part.ref.lower()
        p = lambda key: deck.p(part, key)  # noqa: E731
        vin, vdd, en = deck.n(part, "IN"), deck.n(part, "VDD"), deck.n(part, "EN")
        hit = u.resistor_to_ground(deck.board, u.pin_net(part, self.set_pin))
        if not hit:
            raise NotImplementedError(f"{part.ref}: no resistor from ISET to ground")
        ilim = 0.6 * deck.value(hit[0])[0] / 100e3 * p("ilim_acc")
        ron, uv = p("ron"), p("uvlo_f")
        blocks.comparator(deck, f"{x}_en", en, "0", f"{x}_en", p("en_r"), 0.5, 2e-6)
        blocks.comparator(deck, f"{x}_uvd", vdd, "0", f"{x}_uvd", uv + 0.15, uv, 5e-6)
        blocks.comparator(deck, f"{x}_uvi", vin, "0", f"{x}_uvi", uv + 0.15, uv, 5e-6)
        blocks.comparator(
            deck, f"{x}_ov", vin, "0", f"{x}_ov", p("ov_r"), p("ov_r") - 0.17, 5e-6
        )
        deck.add(
            f"R{x}_en {en} 0 5meg", f"R{x}_vdd {vdd} 0 2.5k"
        )  # EN pull-down 1 uA at 5 V; supply current 2 mA
        for k, pin in enumerate(self.out_pins, start=1):
            net = u.pin_net(part, pin)
            if not net:
                continue
            out, c = deck.node(net), f"{x}_{k}"
            on = float(deck.setting(f"{part.address}.on{k}", 1.0))
            # Channel on: enabled, supplies good, not in the retry pause
            blocks.logic(
                deck,
                f"{c}_on",
                f"{c}_on",
                f"{on:g}*v({x}_en)*v({x}_uvd)*v({x}_uvi)*(1 - v({x}_ov))*(1 - v({c}_flt))",
                1e-6,
            )
            deck.add(
                # Current limit: ramps up in 0.5 ms and down in 0.25 ms
                f"B{c}_ssi 0 {c}_ss I = v({c}_on) > 0.5 ? min(max((1 - v({c}_ss))*200, 0), 1) : -min(max(v({c}_ss)*200, 0), 2)",
                f"C{c}_ss {c}_ss 0 0.5m",
                f"R{c}_ss {c}_ss 0 1g",
                f"B{c}_lim {c}_lim 0 V = {ilim:.6g}*min(max(v({c}_ss), 0), 1)",
                # The switch: on-resistance up to the limit, no reverse current
                f"B{c}_sw {vin} {out} I = min(max((v({vin}) - v({out}))/{ron:.6g}, 0), v({c}_lim))",
                f"R{c}_off {out} 0 10meg",
                f"C{c}_off {out} 0 100p",  # keeps an output with nothing on it solvable; every real output has far more
                # In current limit: the switch would pass more than the limit.  That is also the case while the
                # output capacitance charges at the start, which is why it has to be charged within the detection time.
                f"B{c}_oc {c}_oc 0 V = (v({c}_on) > 0.5) && ((v({vin}) - v({out}))/{ron:.6g} > v({c}_lim)) ? 1 : 0",
                f"B{c}_hs {c}_hs 0 V = (v({c}_oc) > 0.5) && (v({out}) < {p('v_short'):.6g}) ? 1 : 0",
            )
            blocks.delay(
                deck, f"{c}_f20", f"{c}_oc", f"{c}_f20", p("t_oc"), p("t_retry")
            )
            blocks.delay(
                deck, f"{c}_f10", f"{c}_hs", f"{c}_f10", p("t_short"), p("t_retry")
            )
            blocks.logic(
                deck, f"{c}_flt", f"{c}_flt", f"max(v({c}_f20), v({c}_f10))", 1e-6
            )
        for name in ("SCL", "SDA", "ADDR", "INT", self.set_pin):
            net = u.pin_net(part, name)
            if net and not Board.is_ground(net):
                deck.add(f"R{x}_lk_{name.lower()} {deck.node(net)} 0 1g")

    def facts(self, part: Part, an: Any) -> dict[str, Any]:
        f = super().facts(part, an)
        kind, _ohms, text = strap(part, "ADDR", an)
        variant = "A"
        mpn = part.mpn.upper()
        if "ATP" in mpn:
            variant = mpn[mpn.index("ATP") + 3]
        pair = self.ADDRESSES.get(variant, self.ADDRESSES["A"])
        f["addr_strap"] = text
        f["i2c_address"] = (
            pair[1] if kind == "rail" else (pair[0] if kind == "gnd" else None)
        )
        return f

    def i2c(self, part: Part, an: Any) -> list[I2CPort]:
        addr = an.facts(part).get("i2c_address")
        return (
            _i2c_port(
                part,
                an,
                "SCL",
                "SDA",
                (addr,),
                f"{part.ref} ADDR {an.facts(part).get('addr_strap')}",
            )
            if addr is not None
            else []
        )

    def checks(self, part: Part, an: Any) -> list[Result]:
        out = super().checks(part, an)
        f = an.facts(part)
        who = _who(part)
        if f.get("i2c_address") is None:
            out.append(
                Result(
                    "",
                    f"{who}: I2C address strap",
                    FAIL,
                    f.get("addr_strap", "?"),
                    "ADDR tied to ground or VDD",
                    f"{self.doc}, table 1",
                    "",
                    STOPS,
                )
            )
        if "ilim" in f:
            lim = f["ilim"]
            ok = 0.072 <= lim.nom <= 0.672
            out.append(
                Result(
                    "",
                    f"{who}: current limit inside the ISET range",
                    PASS if ok else FAIL,
                    fmt(lim.nom, "A"),
                    "72 mA to 672 mA (outside it the part falls back to 600 mA)",
                    f"{self.doc}, electrical characteristics (ISET operating range)",
                    "",
                    "" if ok else MARGIN,
                )
            )
        return out


# ---------------------------------------------------------------------------- GMSL deserializer


@register
class MAX96724(PartModel):
    name = "MAX96724"
    mpn = ("MAX96724*",)
    doc = max96724.DOC
    summary = "quad GMSL2 / GMSL1 deserializer to CSI-2"
    pins = max96724.PINS
    divider_ok = ("CFG0", "CFG1/MFP6")
    xtal = {
        "cin": 2e-12,
        "ppm": 200.0,
        "gm": 28e-3,
        "source": "Analog Devices MAX96724 data sheet 19-101575 rev 2: 25 MHz +/-200 ppm (frequency stability + tolerance); X1 3 pF, X2 1 pF (2 pF used for both), gm 28 mA/V typ",
    }
    # (min %, typ %, max % of VDDIO, R1 to VDDIO, R2 to ground, meaning)
    CFG0 = (
        (0.0, 0.0, 11.7, None, 10e3, 0x4E),
        (16.9, 20.2, 23.6, 80.6e3, 20.5e3, 0x5C),
        (28.8, 32.1, 35.5, 68.1e3, 32.4e3, 0x9C),
        (40.7, 44.0, 47.4, 56.2e3, 44.2e3, 0x9E),
    )
    CFG1 = (
        (0.0, 0.0, 11.7, None, 10e3, "coax, GMSL2, 6 Gbps"),
        (16.9, 20.2, 23.6, 80.6e3, 20.5e3, "coax, GMSL2, 3 Gbps"),
        (28.8, 32.1, 35.5, 68.1e3, 32.4e3, "coax, GMSL1, HIM disabled"),
        (40.7, 44.0, 47.9, 56.2e3, 44.2e3, "STP, GMSL2, 6 Gbps"),
        (52.6, 56.0, 59.3, 44.2e3, 56.2e3, "STP, GMSL2, 3 Gbps"),
        (64.5, 67.9, 71.2, 32.4e3, 68.1e3, "STP, GMSL1, HIM enabled"),
        (76.4, 79.8, 83.1, 20.5e3, 80.6e3, "(blank in the data sheet), HIM disabled"),
        (88.3, 100.0, 100.0, 10e3, None, "coax, GMSL1, HIM enabled"),
    )

    def _level(self, part: Part, pin: str, an: Any) -> dict[str, Any] | None:
        """Strap level in percent of VDDIO over the resistor tolerances."""
        net = u.pin_net(part, pin)
        if net is None:
            return None
        vddio = u.pin_net(part, "VDDIO")
        res = u.resistors(an.board, net)
        downs = [(p, v) for p, v, o in res if Board.is_ground(o)]
        ups = [(p, v) for p, v, o in res if o == vddio]
        if (
            len(downs) + len(ups) != len(res)
            or len(downs) > 1
            or len(ups) > 1
            or not res
        ):
            return {
                "error": f"{len(res)} resistors on {net}, not one to ground and at most one to VDDIO"
            }
        if not ups:
            return {
                "pct": Span(0.0, 0.0, 0.0),
                "text": f"{downs[0][0].ref} {fmt(downs[0][1].nominal, 'Ohm')} to ground",
                "max_r": downs[0][1].nominal,
                "sum_r": downs[0][1].nominal,
            }
        if not downs:
            return {
                "pct": Span(100.0, 100.0, 100.0),
                "text": f"{ups[0][0].ref} {fmt(ups[0][1].nominal, 'Ohm')} to VDDIO",
                "max_r": ups[0][1].nominal,
                "sum_r": ups[0][1].nominal,
            }
        t, b = ups[0][1], downs[0][1]
        pct = Span(
            100 * b.lo / (b.lo + t.hi),
            100 * b.nominal / (b.nominal + t.nominal),
            100 * b.hi / (b.hi + t.lo),
        )
        return {
            "pct": pct,
            "text": f"{ups[0][0].ref} {fmt(t.nominal, 'Ohm')} / {downs[0][0].ref} {fmt(b.nominal, 'Ohm')}",
            "max_r": max(t.nominal, b.nominal),
            "sum_r": t.nominal + b.nominal,
        }

    @staticmethod
    def _decode(table: tuple, pct: Span) -> tuple[Any, tuple] | None:
        for row in table:
            if row[0] <= pct.lo and pct.hi <= row[2]:
                return row[5], row
        return None

    def facts(self, part: Part, an: Any) -> dict[str, Any]:
        f: dict[str, Any] = {}
        for key, pin, table in (
            ("cfg0", "CFG0", self.CFG0),
            ("cfg1", "CFG1/MFP6", self.CFG1),
        ):
            lv = self._level(part, pin, an)
            f[key] = lv
            if lv and "pct" in lv:
                hit = self._decode(table, lv["pct"])
                f[f"{key}_row"] = hit[1] if hit else None
                if key == "cfg0":
                    f["i2c_address"] = hit[0] >> 1 if hit else None
                else:
                    f["link_mode"] = hit[0] if hit else None
        xres = u.pin_net(part, "XRES")
        hit = u.resistor_to_ground(an.board, xres) if xres else None
        if hit:
            f["r_xres"] = u.span(hit[1])
        return f

    def i2c(self, part: Part, an: Any) -> list[I2CPort]:
        addr = an.facts(part).get("i2c_address")
        f = an.facts(part)
        why = (
            f"{part.ref} CFG0 {f['cfg0']['text']}"
            if f.get("cfg0") and "text" in f["cfg0"]
            else ""
        )
        return (
            _i2c_port(part, an, "SCL", "SDA", (addr,), why) if addr is not None else []
        )

    def checks(self, part: Part, an: Any) -> list[Result]:
        f = an.facts(part)
        who = _who(part)
        out: list[Result] = []
        for key, pin, table, table_name in (
            ("cfg0", "CFG0", self.CFG0, "table 7"),
            ("cfg1", "CFG1/MFP6", self.CFG1, "table 8"),
        ):
            lv = f.get(key)
            src = f"{self.doc}, {table_name} and figure 21"
            if lv is None or "error" in lv:
                out.append(
                    Result(
                        "",
                        f"{who}: {pin} strap",
                        FAIL,
                        lv["error"] if lv else "not connected",
                        "a divider from VDDIO or a resistor to ground",
                        src,
                        "",
                        STOPS,
                    )
                )
                continue
            pct, row = lv["pct"], f.get(f"{key}_row")
            if row is None:
                out.append(
                    Result(
                        "",
                        f"{who}: {pin} strap",
                        FAIL,
                        f"{lv['text']}: {pct.nom:.1f} % of VDDIO ({pct.lo:.1f} to {pct.hi:.1f})",
                        "inside one window of the table",
                        src,
                        "All other levels are reserved.",
                        STOPS,
                    )
                )
                continue
            meaning = (
                f"address 0x{row[5]:02X} (7-bit 0x{row[5] >> 1:02X})"
                if key == "cfg0"
                else row[5]
            )
            margin = min(pct.lo - row[0], row[2] - pct.hi)
            note = "Level over the tolerance of the resistors in the netlist; the windows are the data sheet's (which assume 1 % resistors). The level is latched about 11 ms after the supplies are up; the pin may carry at most 10 pF."
            out.append(
                Result(
                    "",
                    f"{who}: {pin} strap",
                    PASS,
                    f"{lv['text']}: {pct.nom:.1f} % of VDDIO ({pct.lo:.1f} to {pct.hi:.1f}) = {meaning}",
                    f"{row[0]:g} % to {row[2]:g} % (typ {row[1]:g} %)",
                    src,
                    note + f" Margin to the window edge {margin:.1f} % of VDDIO.",
                )
            )
            ok = lv["max_r"] <= 100e3
            out.append(
                Result(
                    "",
                    f"{who}: {pin} strap resistors",
                    PASS if ok else FAIL,
                    f"largest {fmt(lv['max_r'], 'Ohm')}",
                    "<= 100 kOhm each",
                    f"{self.doc}, {table_name} note c",
                    "",
                    "" if ok else MARGIN,
                )
            )
        if "r_xres" in f:
            r = f["r_xres"]
            ok = 402 * 0.99 <= r.lo and r.hi <= 402 * 1.01
            out.append(
                Result(
                    "",
                    f"{who}: XRES resistor",
                    PASS if ok else FAIL,
                    r.text("Ohm"),
                    "402 Ohm +/-1 %",
                    f"{self.doc}, table 3",
                    "",
                    "" if ok else MARGIN,
                )
            )
        # link: series capacitor and 50 Ohm termination on every used SIO pair
        for ch in "ABCD":
            p_net, n_net = u.pin_net(part, f"SIO{ch}P"), u.pin_net(part, f"SIO{ch}N")
            if not p_net or not n_net:
                continue
            cp = u.caps(an.board, p_net)
            cn = u.caps(an.board, n_net)
            term = None
            for _c, _v, far in cn:
                for r, v, other in u.resistors(an.board, far):
                    if Board.is_ground(other):
                        term = (r, v)
            ok = (
                bool(cp)
                and bool(cn)
                and term is not None
                and abs(term[1].nominal - 49.9) < 0.6
                and all(
                    abs(v.nominal - 100e-9) < 1e-9 or abs(v.nominal - 220e-9) < 1e-9
                    for _c, v, _o in cp + cn
                )
            )
            text = f"series {', '.join(fmt(v.nominal, 'F') for _c, v, _o in cp + cn)}; termination {fmt(term[1].nominal, 'Ohm') if term else 'none'} on SIO{ch}N"
            out.append(
                Result(
                    "",
                    f"{who}: link {ch} coupling and termination (coax)",
                    PASS if ok else FAIL,
                    text,
                    "0.1 uF (or 0.22 uF) in series on both pins; 49.9 Ohm +/-1 % to ground on the unused pin",
                    f"{self.doc}, table 3",
                    "",
                    "" if ok else STOPS,
                )
            )
        vdd = an.supply_rail(part, "VDD")
        if vdd is not None:
            mode = (
                "1.2 V (internal regulator)"
                if vdd.vnom > 1.1
                else "1.0 V (regulator bypassed)"
            )
            out.append(
                Result(
                    "",
                    f"{who}: core supply mode",
                    INFO,
                    f"VDD on {vdd.net} {vdd.vnom:.2f} V: {mode}",
                    "",
                    f"{self.doc}, pin description (VDD, CAP_VDD)",
                )
            )
        return out


# ---------------------------------------------------------------------------- Ethernet


@register
class I210(PartModel):
    name = "I210"
    mpn = ("WGI210*", "I210*")
    doc = i210.DOC
    summary = (
        "Gigabit Ethernet controller, PCIe, integrated switched-capacitor regulators"
    )
    pins = i210.PINS
    conversion = "linear"
    xtal = {
        "cin": 0.0,
        "ppm": 65.0,
        "source": "Intel I210 data sheet rev 3.7, table 11-15: +/-30 ppm at 25 degC, +/-30 ppm over temperature, +/-5 ppm per year; pin capacitance is part of the 3 to 7 pF stray of section 12.3.1.6",
    }
    CRYSTAL = {
        "esr_max": 50.0,
        "c0_max": 6e-12,
        "cl": (16e-12, 18e-12),
        "drive_max": 0.5e-3,
    }

    def rails(self, part: Part, an: Any) -> list[RailOut]:
        vin = u.pin_net(part, "VDD3p3")
        out = []
        for pin, v in (("VDD1p5_OUT", 1.5), ("VDD0p9_OUT", 0.9)):
            net = u.pin_net(part, pin)
            if net and vin and an.rail(vin) is not None:
                out.append(
                    RailOut(
                        net,
                        v * 0.95,
                        v,
                        v * 1.05,
                        vin,
                        f"{v:g} V +/-5 % from the regulator inside {part.ref} (section 11.6.6)",
                        None,
                        (0.175, 0.175, 0.175),
                    )
                )
        return out

    def facts(self, part: Part, an: Any) -> dict[str, Any]:
        f: dict[str, Any] = {}
        for pin in ("NVM_SI", "DEV_OFF_N", "LAN_PWR_GOOD", "SDP1[PCIe_DIS]", "SDP3"):
            f[pin] = strap(part, pin, an)
        f["flash"] = [
            p.ref
            for net in (u.pin_net(part, "NVM_CS_N"),)
            if net
            for p, _pin in an.board.on_net(net)
            if p.ref != part.ref and p.prefix == "U"
        ]
        f["security"] = "disabled" if f["NVM_SI"][0] in ("gnd", "down") else "enabled"
        rset = u.pin_net(part, "RSET")
        hit = u.resistor_to_ground(an.board, rset) if rset else None
        if hit:
            f["r_set"] = u.span(hit[1])
        a, b = u.pin_net(part, "CTOP"), u.pin_net(part, "CBOT")
        if a and b:
            fly = [v for _c, v, o in u.caps(an.board, a) if o == b]
            f["c_fly"] = sum(v.nominal for v in fly)
        return f

    def checks(self, part: Part, an: Any) -> list[Result]:
        f = an.facts(part)
        who = _who(part)
        doc = self.doc
        out: list[Result] = []
        kind, ohms, text = f["NVM_SI"]
        flash = ", ".join(f["flash"]) or "none"
        out.append(
            Result(
                "",
                f"{who}: NVM_SI strap (SECURITY_EN)",
                INFO,
                f"{text}: flash security {f['security']}; flash on the NVM pins: {flash}",
                "",
                f"{doc}, table 2-11",
                "Latched at LAN_PWR_GOOD against an internal pull-up. Without a flash the part runs from its internal NVM (iNVM).",
            )
        )
        if kind == "down" and ohms:
            ok = ohms <= 10e3
            out.append(
                Result(
                    "",
                    f"{who}: NVM_SI pull-down against the internal pull-up",
                    PASS if ok else WARN,
                    fmt(ohms, "Ohm"),
                    "strong enough to read low against the internal pull-up (value not in the data sheet; 10 kOhm or less taken here)",
                    f"{doc}, table 2-11",
                    "",
                    "" if ok else MARGIN,
                )
            )
        kind, _o, text = f["DEV_OFF_N"]
        ok = kind in ("up", "rail")
        out.append(
            Result(
                "",
                f"{who}: DEV_OFF_N",
                PASS if ok else FAIL,
                text,
                "high for normal operation",
                f"{doc}, table 2-11",
                "",
                "" if ok else STOPS,
            )
        )
        kind, _o, text = f["LAN_PWR_GOOD"]
        ok = kind == "rail" and u.pin_net(part, "LAN_PWR_GOOD") == u.pin_net(
            part, "VDD3p3"
        )
        out.append(
            Result(
                "",
                f"{who}: LAN_PWR_GOOD",
                PASS if ok else INFO,
                text,
                "tied to the 3.3 V supply when the internal power-on reset is used",
                f"{doc}, table 2-8",
            )
        )
        if "r_set" in f:
            r = f["r_set"]
            ok = 4.99e3 * 0.99 <= r.lo and r.hi <= 4.99e3 * 1.01
            out.append(
                Result(
                    "",
                    f"{who}: RSET resistor",
                    PASS if ok else FAIL,
                    r.text("Ohm"),
                    "4.99 kOhm +/-1 %",
                    f"{doc}, table 2-7",
                    "",
                    "" if ok else MARGIN,
                )
            )
        if "c_fly" in f:
            ok = abs(f["c_fly"] - 39e-9) <= 0.25 * 39e-9
            out.append(
                Result(
                    "",
                    f"{who}: regulator flying capacitor",
                    PASS if ok else FAIL,
                    fmt(f["c_fly"], "F"),
                    "39 nF between CTOP and CBOT",
                    f"{doc}, section 11.6.6 and figure 12-22",
                    "",
                    "" if ok else STOPS,
                )
            )
        for pin, v in (("VDD1p5_OUT", 1.5), ("VDD0p9_OUT", 0.9)):
            net = u.pin_net(part, pin)
            if net:
                c = u.cap_total(an.board, net)
                ok = c.nom >= 15e-6
                out.append(
                    Result(
                        "",
                        f"{who}: capacitance on the {v:g} V regulator output",
                        PASS if ok else FAIL,
                        c.text("F"),
                        ">= 15 uF (20 uF typical)",
                        f"{doc}, section 11.3.1 and 11.6.6",
                        "Nominal values; a ceramic at 0.9 V to 1.5 V loses little to DC bias.",
                        "" if ok else MARGIN,
                    )
                )
        # the crystal against what the data sheet asks of it
        x1 = u.pin_net(part, "XTAL1")
        for other, _pin in an.board.on_net(x1) if x1 else []:
            m = an.model(other)
            if m is None or m.kind != "crystal":
                continue
            r = m.ratings
            rows = (
                ("ESR", r.get("esr"), self.CRYSTAL["esr_max"], "Ohm"),
                ("shunt capacitance C0", r.get("c0"), self.CRYSTAL["c0_max"], "F"),
            )
            for what, got, limit, unit in rows:
                if got is None:
                    continue
                ok = got <= limit
                out.append(
                    Result(
                        "",
                        f"{who}: crystal {other.ref} {what}",
                        PASS if ok else WARN,
                        f"{fmt(got, unit)} max ({m.doc})",
                        f"<= {fmt(limit, unit)}",
                        f"{doc}, table 11-15",
                        "The crystal's data sheet maximum against the maximum the controller's data sheet asks for.",
                        "" if ok else MARGIN,
                    )
                )
            cl = r.get("cl")
            if cl is not None:
                lo, hi = self.CRYSTAL["cl"]
                ok = lo <= cl <= hi
                out.append(
                    Result(
                        "",
                        f"{who}: crystal {other.ref} load capacitance rating",
                        PASS if ok else WARN,
                        fmt(cl, "F"),
                        f"{fmt(lo, 'F')} to {fmt(hi, 'F')}",
                        f"{doc}, table 11-15",
                        "",
                        "" if ok else MARGIN,
                    )
                )
        return out


# ---------------------------------------------------------------------------- USB-UART bridge


@register
class CP2102N(PartModel):
    name = "CP2102N"
    mpn = ("CP2102N*",)
    doc = cp2102n.DOC
    summary = "USB to UART bridge with 3.3 V regulator"
    pins = cp2102n.PINS
    conversion = "linear"
    divider_ok = ("VBUS",)

    def rails(self, part: Part, an: Any) -> list[RailOut]:
        vin, vdd = u.pin_net(part, "VREGIN"), u.pin_net(part, "VDD")
        if not vin or not vdd or vin == vdd or an.rail(vin) is None:
            return []
        return [
            RailOut(
                vdd,
                3.1,
                3.3,
                3.6,
                vin,
                f"3.3 V regulator of {part.ref} (3.1 / 3.3 / 3.6 V, table 3.6)",
                None,
                (0.1, 0.1, 0.1),
            )
        ]

    def facts(self, part: Part, an: Any) -> dict[str, Any]:
        f: dict[str, Any] = {}
        net = u.pin_net(part, "VBUS")
        div = u.divider(an.board, net) if net else None
        if div:
            f["vbus_divider"] = div
            r = div.ratio()
            f["vbus_ratio"] = Span(1 / r.hi, 1 / r.nom, 1 / r.lo)
            f["vbus_net"] = div.top_net
        rst = u.pin_net(part, "RSTb")
        if rst:
            f["rst_pull"] = [
                (p.ref, v.nominal, o) for p, v, o in u.resistors(an.board, rst)
            ]
        return f

    def checks(self, part: Part, an: Any) -> list[Result]:
        f = an.facts(part)
        who = _who(part)
        out: list[Result] = []
        vio = an.supply_rail(part, "VIO")
        if "vbus_divider" in f and vio is not None:
            k = f["vbus_ratio"]
            bus = an.rail(f["vbus_net"])
            v_hi = bus.vmax if bus else 5.5
            v_lo = bus.vmin if bus else 4.0
            top = k.hi * v_hi
            ok = top <= vio.vmin + 2.5
            out.append(
                Result(
                    "",
                    f"{who}: VBUS pin below its maximum",
                    PASS if ok else FAIL,
                    f"{top:.2f} V with {v_hi:.2f} V on {f['vbus_net']} ({f['vbus_divider'].describe()})",
                    f"<= VIO + 2.5 V = {vio.vmin + 2.5:.2f} V",
                    f"{self.doc}, table 3.10 and section 2.3",
                    "With the lowest VIO. While the part is unpowered the limit is not met by any divider; the data sheet accepts this.",
                    "" if ok else STOPS,
                )
            )
            low = k.lo * v_lo
            ok = low >= vio.vmax - 0.6
            out.append(
                Result(
                    "",
                    f"{who}: VBUS pin reads high",
                    PASS if ok else FAIL,
                    f"{low:.2f} V with {v_lo:.2f} V on {f['vbus_net']}",
                    f">= VIO - 0.6 V = {vio.vmax - 0.6:.2f} V",
                    f"{self.doc}, table 3.7 and section 2.3",
                    "Lowest bus voltage against the highest VIO (regulator output 3.1 to 3.6 V): the corner in which the bus is not detected.",
                    "" if ok else MARGIN,
                    (
                        ""
                        if ok
                        else "use the data sheet's divider values (22.1 k / 47.5 k) or check the lowest bus voltage the port must work at"
                    ),
                )
            )
        elif "vbus_divider" not in f:
            out.append(
                Result(
                    "",
                    f"{who}: VBUS divider",
                    FAIL,
                    "no divider on the VBUS pin",
                    "a divider from the bus (22.1 k / 47.5 k in the data sheet)",
                    f"{self.doc}, section 2.3",
                    "",
                    STOPS,
                )
            )
        pulls = f.get("rst_pull", [])
        ok = any(abs(r - 1e3) < 100 for _ref, r, _o in pulls)
        out.append(
            Result(
                "",
                f"{who}: RSTb pull-up",
                PASS if ok else WARN,
                ", ".join(f"{ref} {fmt(r, 'Ohm')} to {o}" for ref, r, o in pulls)
                or "none",
                "1 kOhm to VIO",
                f"{self.doc}, section 2.1",
                "",
                "" if ok else MARGIN,
            )
        )
        vin = an.supply_rail(part, "VREGIN")
        if vin is not None:
            ok = vin.vmax <= 5.25
            out.append(
                Result(
                    "",
                    f"{who}: VREGIN range",
                    PASS if ok else WARN,
                    f"up to {vin.vmax:.2f} V on {vin.net}",
                    "<= 5.25 V operating (5.8 V absolute maximum)",
                    f"{self.doc}, table 3.1",
                    "USB allows up to 5.5 V on VBUS; above 5.25 V the part is outside its operating range but inside its absolute maximum.",
                    "" if ok else MARGIN,
                )
            )
        return out


# ---------------------------------------------------------------------------- linear regulators


@register
class TPS7A20(PartModel):
    """Fixed-output LDO: the output voltage is in the part number."""

    name = "TPS7A20"
    mpn = ("TPS7A20*",)
    doc = tps7a20.DOC
    summary = "300 mA low-dropout regulator, fixed output, 1.6 V to 6.0 V input"
    pins = tps7a20.PINS
    conversion = "linear"
    tolerance = 0.015  # table 5.5, DBV package, VOUT >= 2.8 V
    headroom = 0.3  # VIN - VOUT(NOM) from which that tolerance is specified
    dropout = (
        (2.5, 0.145),
        (1.5, 0.205),
    )  # (lowest VOUT, V max at 300 mA), DBV package
    limit = (0.36, 0.52, 0.73)
    cout = (0.47e-6, 200e-6)  # effective, 5.3 note 3

    def vout(self, part: Part) -> float | None:
        """Nominal output voltage from the part number: TPS7A2033P is 3.3 V, TPS7A20285P 2.85 V."""
        import re

        got = re.match(r"TPS7A20(\d{2,3})", (part.mpn or part.value).upper())
        if not got:
            return None
        digits = got.group(1)
        return int(digits) / (10 if len(digits) == 2 else 100)

    def _dropout(self, v: float) -> float | None:
        for lowest, drop in self.dropout:
            if v >= lowest:
                return drop
        return None

    def rails(self, part: Part, an: Any) -> list[RailOut]:
        vin, out = u.pin_net(part, "IN"), u.pin_net(part, "OUT")
        v = self.vout(part)
        src = an.rail(vin) if vin else None
        if not out or src is None or v is None:
            return []
        drop = self._dropout(v) or 0.0
        # Below VOUT + dropout the output follows the input.
        low = min(v * (1 - self.tolerance), src.vmin - drop)
        return [
            RailOut(
                out,
                low,
                v,
                v * (1 + self.tolerance),
                vin,
                f"{v:g} V +/-{self.tolerance * 100:g} % from {vin} by {part.ref} (table 5.5)",
                u.pin_net(part, "EN"),
                self.limit,
            )
        ]

    def checks(self, part: Part, an: Any) -> list[Result]:
        from .. import capdata

        who = _who(part)
        out: list[Result] = []
        v = self.vout(part)
        vin, onet = u.pin_net(part, "IN"), u.pin_net(part, "OUT")
        src = an.rail(vin) if vin else None
        if v is None:
            return [
                Result(
                    "",
                    f"{who}: output voltage",
                    WARN,
                    f"not read from the part number {part.mpn or part.value}",
                    "TPS7A20 + voltage digits",
                    self.doc,
                    "",
                    MARGIN,
                )
            ]
        if src is not None:
            drop = self._dropout(v)
            need = v + self.headroom
            if src.vmin >= need:
                status, note = (
                    PASS,
                    f"The +/-{self.tolerance * 100:g} % tolerance is specified from this input voltage up.",
                )
            elif drop is not None and src.vmin >= v * (1 + self.tolerance) + drop:
                status, note = (
                    WARN,
                    f"Above the dropout voltage ({drop * 1e3:.0f} mV max at 300 mA) but below the input voltage the output tolerance is specified from.",
                )
            else:
                status, note = (
                    FAIL,
                    "The regulator is in dropout at the lowest input: the output follows the input.",
                )
            out.append(
                Result(
                    "",
                    f"{who}: input above the output",
                    status,
                    f"{src.vmin:.2f} V at the least on {vin}, output {v:g} V",
                    f">= {need:.2f} V (VOUT + {self.headroom:g} V)",
                    f"{self.doc}, table 5.5",
                    note,
                    "" if status == PASS else MARGIN,
                )
            )
        if onet:
            items = u.caps(an.board, onet, "GND")
            lo = sum(c.lo * capdata.bias_factor(p, c, v)[0] for p, c, _o in items)
            hi = sum(c.hi * capdata.bias_factor(p, c, v)[0] for p, c, _o in items)
            nom = sum(c.nominal * capdata.bias_factor(p, c, v)[0] for p, c, _o in items)
            ok = self.cout[0] <= lo and hi <= self.cout[1]
            out.append(
                Result(
                    "",
                    f"{who}: effective output capacitance",
                    PASS if ok else FAIL,
                    f"{fmt(nom, 'F')} ({fmt(lo, 'F')} to {fmt(hi, 'F')}) at {v:g} V on {onet}, {len(items)} capacitors",
                    f"{fmt(self.cout[0], 'F')} to {fmt(self.cout[1], 'F')}",
                    f"{self.doc}, 5.3 note 3",
                    "Every capacitor from the output net to ground, with tolerance and DC-bias loss. Required for stability.",
                    "" if ok else STOPS,
                )
            )
        en = u.pin_net(part, "EN")
        if en is None:
            out.append(
                Result(
                    "",
                    f"{who}: enable",
                    FAIL,
                    "EN not connected",
                    "driven: the internal 500 kOhm pull-down holds the part off",
                    f"{self.doc}, section 4",
                    "",
                    STOPS,
                )
            )
        return out


# ---------------------------------------------------------------------------- I2C parts


@register
class PCAL6416A(PartModel):
    name = "PCAL6416A"
    mpn = ("PCAL6416A*",)
    doc = pcal6416a.DOC
    summary = "16-bit I2C I/O expander with level translation"
    pins = pcal6416a.PINS

    def facts(self, part: Part, an: Any) -> dict[str, Any]:
        kind, _o, text = strap(part, "ADDR", an)
        return {
            "i2c_address": {"gnd": 0x20, "rail": 0x21}.get(kind),
            "addr_strap": text,
        }

    def i2c(self, part: Part, an: Any) -> list[I2CPort]:
        f = an.facts(part)
        return (
            _i2c_port(
                part,
                an,
                "SCL",
                "SDA",
                (f["i2c_address"],),
                f"{part.ref} ADDR {f['addr_strap']}",
            )
            if f["i2c_address"] is not None
            else []
        )

    def checks(self, part: Part, an: Any) -> list[Result]:
        f = an.facts(part)
        ok = f["i2c_address"] is not None
        return [
            Result(
                "",
                f"{_who(part)}: address strap",
                PASS if ok else FAIL,
                f"ADDR {f['addr_strap']}"
                + (f": 0x{f['i2c_address']:02X}" if ok else ""),
                "ADDR tied directly to VDD(P) or ground",
                f"{self.doc}, table 3",
                "",
                "" if ok else STOPS,
            )
        ]


@register
class AT24C02D(PartModel):
    name = "AT24C02D"
    mpn = ("AT24C02D*",)
    doc = at24c02d.DOC
    summary = "2 kbit I2C EEPROM"
    pins = at24c02d.PINS

    def facts(self, part: Part, an: Any) -> dict[str, Any]:
        addr = 0x50
        text = []
        for bit, pin in enumerate(("A0", "A1", "A2")):
            kind, _o, t = strap(part, pin, an)
            text.append(f"{pin} {t}")
            if kind in ("rail", "up"):
                addr |= 1 << bit
        kind, _o, t = strap(part, "WP", an)
        return {
            "i2c_address": addr,
            "addr_strap": ", ".join(text),
            "write_protect": kind in ("rail", "up"),
        }

    def i2c(self, part: Part, an: Any) -> list[I2CPort]:
        f = an.facts(part)
        return _i2c_port(
            part, an, "SCL", "SDA", (f["i2c_address"],), f"{part.ref} {f['addr_strap']}"
        )

    def checks(self, part: Part, an: Any) -> list[Result]:
        f = an.facts(part)
        return [
            Result(
                "",
                f"{_who(part)}: address and write protect",
                INFO,
                f"0x{f['i2c_address']:02X}; write protect {'on' if f['write_protect'] else 'off'}",
                "",
                f"{self.doc}, table 6-1",
            )
        ]


@register
class AT24MAC402(PartModel):
    name = "AT24MAC402"
    mpn = ("AT24MAC402*",)
    doc = at24mac402.DOC
    summary = "2 kbit I2C EEPROM with a factory-programmed EUI-48 and serial number"
    pins = at24mac402.PINS

    def facts(self, part: Part, an: Any) -> dict[str, Any]:
        offset = 0
        text, loose = [], []
        for bit, pin in enumerate(("A0", "A1", "A2")):
            kind, _o, t = strap(part, pin, an)
            text.append(f"{pin} {t}")
            if kind in ("rail", "up"):
                offset |= 1 << bit
            elif kind not in ("gnd", "down"):
                loose.append(pin)
        kind, _o, _t = strap(part, "WP", an)
        return {
            "i2c_address": 0x50 + offset,
            "eui_address": 0x58 + offset,
            "write_protect_address": 0x30 + offset,
            "addr_strap": ", ".join(text),
            "addr_undefined": loose,
            "write_protect": kind in ("rail", "up"),
        }

    def i2c(self, part: Part, an: Any) -> list[I2CPort]:
        f = an.facts(part)
        return _i2c_port(
            part,
            an,
            "SCL",
            "SDA",
            (f["write_protect_address"], f["i2c_address"], f["eui_address"]),
            f"{part.ref} {f['addr_strap']}: write-protect commands, EEPROM, EUI-48 and serial number",
        )

    def checks(self, part: Part, an: Any) -> list[Result]:
        f = an.facts(part)
        ok = not f["addr_undefined"]
        return [
            Result(
                "",
                f"{_who(part)}: addresses and write protect",
                INFO if ok else FAIL,
                (
                    (
                        f"EEPROM 0x{f['i2c_address']:02X}, EUI-48 and serial number 0x{f['eui_address']:02X}, "
                        f"write-protect commands 0x{f['write_protect_address']:02X}; "
                        f"write protect pin {'on' if f['write_protect'] else 'off'}"
                    )
                    if ok
                    else f"{', '.join(f['addr_undefined'])} not tied to a level ({f['addr_strap']})"
                ),
                "" if ok else "A0, A1 and A2 hard wired",
                f"{self.doc}, section 5, tables 9-1 and 11-2",
                "A write to the write-protect address protects the first half of the array for good.",
                "" if ok else STOPS,
            )
        ]


# ---------------------------------------------------------------------------- logic, CAN


@register
class SN74AXC4T774(PartModel):
    name = "SN74AXC4T774"
    mpn = ("SN74AXC4T774*",)
    doc = sn74axc4t774.DOC
    summary = "4-bit dual-supply level translator with a direction input per bit"
    pins = sn74axc4t774.PINS

    def pin_spec(self, pin, part=None):
        """A and B pins are outputs or inputs according to their DIR strap."""
        spec = super().pin_spec(pin, part)
        name = pin.clean_name
        if (
            spec is None
            or part is None
            or len(name) != 2
            or name[0] not in "AB"
            or not name[1].isdigit()
        ):
            return spec
        try:
            dir_net = part.net(f"DIR{name[1]}")
        except KeyError:
            return spec
        if Board.is_ground(dir_net):
            a_to_b = False
        elif dir_net == u.pin_net(part, "VCCA"):
            a_to_b = True
        else:
            return spec
        from dataclasses import replace

        drives = (name[0] == "B") == a_to_b
        return replace(spec, kind="out" if drives else "in")

    def checks(self, part: Part, an: Any) -> list[Result]:
        dirs = []
        for i in "1234":
            kind, _o, _t = strap(part, f"DIR{i}", an)
            dirs.append({"gnd": "B to A", "rail": "A to B"}.get(kind, "driven"))
        kind, _o, text = strap(part, "OE", an)
        return [
            Result(
                "",
                f"{_who(part)}: directions",
                INFO,
                ", ".join(f"bit {i + 1} {d}" for i, d in enumerate(dirs))
                + f"; OE {text}",
                "",
                f"{self.doc}, function table",
                "DIR and OE are referenced to VCCA.",
            )
        ]


@register
class SN74LVC157A(PartModel):
    name = "SN74LVC157A"
    mpn = ("SN74LVC157A*",)
    doc = sn74lvc157a.DOC
    summary = "quad 2-to-1 multiplexer"
    pins = sn74lvc157a.PINS


@register
class MCP2518FD(PartModel):
    name = "MCP2518FD"
    mpn = ("MCP2518FD*",)
    doc = mcp2518fd.DOC
    summary = "CAN FD controller with SPI"
    pins = mcp2518fd.PINS
    clock_ppm = (
        5000.0,
        "Microchip MCP2518FD data sheet, table 7-3: 4, 20 or 40 MHz +/-0.5 %; a CAN FD network may need less, depending on its bit timing",
    )

    def checks(self, part: Part, an: Any) -> list[Result]:
        osc1, osc2 = u.pin_net(part, "OSC1"), u.pin_net(part, "OSC2")
        if osc1 and not osc2:
            users = [
                p.ref for p, pin in an.board.on_net(osc1) if pin.clean_name == "OSC1"
            ]
            return [
                Result(
                    "",
                    f"{_who(part)}: clock source",
                    INFO,
                    f"external clock on OSC1 ({osc1}), shared by {len(users)} controllers; OSC2 open",
                    "",
                    f"{self.doc}, table 7-3",
                    "External clock: 2 to 40 MHz, duty cycle 45 to 55 %, at least 0.5 V peak to peak.",
                )
            ]
        return []


def _can_termination(part: Part, an: Any) -> list[Result]:
    """The termination a board puts between the CANH and CANL pins of a transceiver."""
    high, low = u.pin_net(part, "CANH"), u.pin_net(part, "CANL")
    if not high or not low:
        return []
    term = [(r, v) for r, v, o in u.resistors(an.board, high) if o == low]
    split = [(r, v, o) for r, v, o in u.resistors(an.board, high) if o != low]
    who = _who(part)
    if term:
        r = 1 / sum(1 / v.nominal for _r, v in term)
        ok = 100 <= r <= 130
        return [
            Result(
                "",
                f"{who}: bus termination on the board",
                PASS if ok else WARN,
                f"{', '.join(x.ref for x, _v in term)}: {fmt(r, 'Ohm')} between CANH and CANL, fitted",
                "120 Ohm at each end of the bus, 60 Ohm in total",
                "ISO 11898-2 (100 to 130 Ohm per termination)",
                "Correct only when this board sits at an end of the bus: a node in the middle of a terminated bus brings the load to 40 Ohm.",
                "" if ok else MARGIN,
            )
        ]
    return [
        Result(
            "",
            f"{who}: bus termination on the board",
            INFO,
            "none" if not split else "split termination",
            "",
            "ISO 11898-2",
        )
    ]


@register
class TCAN334G(PartModel):
    name = "TCAN334G"
    mpn = ("TCAN334*", "TCAN330*", "TCAN332*", "TCAN337*")
    doc = tcan334g.DOC
    summary = "3.3 V CAN FD transceiver"
    pins = tcan334g.PINS

    def checks(self, part: Part, an: Any) -> list[Result]:
        return _can_termination(part, an)


@register
class TCAN1042HGV(PartModel):
    """Pin data and the termination check, as the TCAN334G: no SPICE side.

    What the netlist checks take from it: RXD as a push-pull output on VIO
    (a net it drives is driven), the logic thresholds as ratios of VIO, the
    pull-ups of TXD and STB to VIO, the two supply ranges and their bypass
    capacitors, +/-70 V on the bus pins.
    """

    name = "TCAN1042HGV"
    # The two devices with +/-70 V bus pins ("H") and a VIO pin ("V"); "G" is the 5 Mbps rating.
    mpn = ("TCAN1042HGV*", "TCAN1042HV*")
    doc = tcan1042hgv.DOC
    summary = (
        "5 V CAN FD transceiver, +/-70 V bus pins, 3 V to 5.5 V logic on VIO, standby"
    )
    pins = tcan1042hgv.PINS
    ratings = tcan1042hgv.RATINGS
    fidelity = Fidelity(
        "pin data",
        captures=(
            "RXD: push-pull output on VIO, VOH 0.8 x VIO at -2 mA, VOL 0.2 x VIO at +2 mA (section 7.7)",
            "TXD, STB: inputs on VIO, VIH 0.7 x VIO, VIL 0.3 x VIO (section 7.7); not above VIO + 0.3 V (section 7.1)",
            "TXD and STB pull-ups to VIO (sections 9.3.5, 9.3.7.2) as the largest input current of section 7.7: "
            "100 uA and 20 uA at 5.5 V, 55 kOhm and 275 kOhm",
            "VCC 4.5 V to 5.5 V, VIO 3 V to 5.5 V (section 7.4), 7 V absolute maximum (section 7.1); 100 nF at "
            "each supply pin (section 11)",
            "CANH, CANL: -70 V to 70 V absolute maximum (section 7.1), 30 pF to ground (section 7.7)",
            "logic pins may be driven while the part is unpowered (sections 7.7, 9.3.4)",
            "termination between CANH and CANL on the board (ISO 11898-2)",
        ),
        omits=(
            "supply currents in the power budget: 40 mA typical / 70 mA maximum dominant and 1.5 / 2.5 mA "
            "recessive on VCC, 90 / 300 uA on VIO (section 7.7) are in the ratings and notes only",
            "the mode: an open STB pin is standby (pulled up); nothing checks that STB is held low for normal mode",
            "undervoltage states of RXD and the bus (Table 9-2), the TXD dominant time-out, wake-up",
            "the bus itself: driver levels, receiver thresholds, loop delay, common mode range (in the notes)",
            "no SPICE model",
        ),
        figures=(
            "Table 6-1 (pins)",
            "sections 7.1, 7.2, 7.4 (limits)",
            "sections 7.7, 7.8 (electrical, switching)",
            "sections 9.3.3 to 9.3.7, Table 9-3 (states, pulls, modes)",
            "sections 10.2.2.1, 11, 12.1 (termination, bypass, layout)",
        ),
    )

    def checks(self, part: Part, an: Any) -> list[Result]:
        return _can_termination(part, an)


# ---------------------------------------------------------------------------- protection arrays


class _Tvs(PartModel):
    kind = "tvs"

    def checks(self, part: Part, an: Any) -> list[Result]:
        vrwm = self.ratings.get("vrwm")
        if vrwm is None:
            return []
        worst = 0.0
        where = ""
        for pin in part.pins.values():
            spec = self.pin_spec(pin, part)
            if (
                spec is None
                or spec.kind in ("gnd", "power_in", "nc")
                or Board.is_unconnected(pin.net)
            ):
                continue
            lv = an.level(pin.net)
            if lv is not None and lv.vmax > worst:
                worst, where = lv.vmax, pin.net
        if not where:
            return []
        ok = worst <= vrwm
        return [
            Result(
                "",
                f"{_who(part)}: line voltage against the stand-off voltage",
                PASS if ok else FAIL,
                f"up to {worst:.2f} V on {where}",
                f"<= {vrwm:g} V (VRWM)",
                self.doc,
                "Above the stand-off voltage the array leaks or clamps in normal operation.",
                "" if ok else STOPS,
            )
        ]


@register
class ESD862(_Tvs):
    name = "ESD862"
    mpn = ("ESD862*",)
    doc = esd862.DOC
    summary = "two-channel bidirectional 36 V ESD diode for CAN"
    pins = esd862.PINS
    ratings = {"vrwm": 36.0}


@register
class TPD4E001(_Tvs):
    name = "TPD4E001"
    mpn = ("TPD4E001*",)
    doc = tpd4e001.DOC
    summary = "four-channel ESD array with steering diodes to VCC"
    pins = tpd4e001.PINS
    ratings = {"vrwm": 5.5}


@register
class TPD4E02B04(_Tvs):
    name = "TPD4E02B04"
    mpn = ("TPD4E02B04*",)
    doc = tpd4e02b04.DOC
    summary = "four-channel 0.25 pF ESD array for SuperSpeed lines"
    pins = tpd4e02b04.PINS
    ratings = {"vrwm": 3.6}


@register
class TSD05(_Tvs):
    name = "TSD05"
    mpn = ("TSD05*",)
    doc = tsd05.DOC
    summary = "5.5 V unidirectional TVS diode"
    pins = tsd05.PINS
    ratings = {"vrwm": 5.5}


__all__ = [
    "AP22615",
    "AP22653",
    "AT24C02D",
    "AT24MAC402",
    "CP2102N",
    "ESD862",
    "HD3SS3220",
    "I210",
    "MAX20087",
    "MAX96724",
    "MCP2518FD",
    "PCAL6416A",
    "SN74AXC4T774",
    "SN74LVC157A",
    "TCAN334G",
    "TCAN1042HGV",
    "TPD4E001",
    "TPD4E02B04",
    "TSD05",
    "strap",
]
