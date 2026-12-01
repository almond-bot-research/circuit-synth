"""Connector-side rules of USB Type-C and HDMI that a netlist decides.

USB Type-C receptacles are recognised by their contact numbers (A4, A5, A9,
B4, B5, B9 on a connector of at most 30 pins) or by pins named CC1 and CC2,
HDMI source connectors by a hot-plug-detect pin next to TMDS pins.  What sits on
those pins is read from the netlist:

* Type-C: each CC contact either goes to a port controller (its role and
  current advertisement are in the ``config`` group) or has its own Rd to
  ground, which makes the port a sink; the bulk capacitance a source keeps on
  VBUS while nothing is attached; how fast a switched VBUS discharges.
* HDMI: the DDC pull-ups to the +5 V pin, the +5 V pin's level and current
  limit.  The hot-plug detector's threshold needs a transistor model and is
  an analogue testbench of the design.

Limits: USB Type-C Cable and Connector Specification release 2.1 and
HDMI 1.4b.  Rows name the section and the parameter; table numbers are left
out because they differ between releases of both documents.
"""

from __future__ import annotations

from ..analysis import Analysis
from ..netlist import Board, Part
from ..parts.buck import bank
from ..results import FAIL, INFO, MARGIN, PASS, STOPS, WARN, Result
from ..values import fmt, try_of
from . import check

NAME = "interfaces"
TYPEC = "USB Type-C Cable and Connector Specification, release 2.1"
HDMI = "HDMI Specification 1.4b"


def _pin_net(part: Part, *names: str) -> str | None:
    """Net on the first pin whose number or function name is one of ``names``."""
    wanted = {n.upper() for n in names}
    for pin in part.pins.values():
        if (
            pin.number.upper() in wanted
            or pin.clean_name.upper().replace(" ", "") in wanted
        ):
            return pin.net
    return None


def _who(part: Part) -> str:
    return f"{part.ref} {part.value} ({part.address})"


def _resistors(an: Analysis, net: str) -> list[tuple[Part, str, float, float]]:
    """Resistors on a net: (part, far net, ohms, tolerance)."""
    out = []
    for res, far in an.board.two_terminal(net, ("R",)):
        val = try_of(res)
        if val is not None and val.unit == "ohm":
            out.append((res, far, val.nominal, val.tol))
    return out


def _controller(an: Analysis, net: str, conn: Part) -> Part | None:
    """The IC on a CC net that has a port role (a model with a ``role`` fact); protection parts have none."""
    for part, _pin in an.board.on_net(net):
        if (
            part.ref != conn.ref
            and an.model(part) is not None
            and "role" in an.facts(part)
        ):
            return part
    return None


def _typec(an: Analysis, conn: Part) -> list[Result]:
    out: list[Result] = []
    who = _who(conn)
    cc = [_pin_net(conn, "A5", "CC1"), _pin_net(conn, "B5", "CC2")]
    if cc[0] == cc[1]:
        out.append(
            Result(
                NAME,
                f"{who}: CC1 and CC2 separate",
                FAIL,
                f"both on {cc[0]}",
                "each CC contact terminated on its own",
                f"{TYPEC}, 4.5.1.2 (a powered cable puts Ra on the other contact, which would pull a shared Rd down)",
                "",
                STOPS,
            )
        )
        return out
    sink = 0
    for k, net in enumerate(cc, start=1):
        if net is None or net.startswith("unconnected"):
            out.append(
                Result(
                    NAME,
                    f"{who}: CC{k}",
                    FAIL,
                    "not connected",
                    "Rd, Rp or a port controller",
                    f"{TYPEC}, 4.5.1.2",
                    "",
                    STOPS,
                )
            )
            continue
        ctrl = _controller(an, net, conn)
        if ctrl is not None:
            f = an.facts(ctrl)
            text = f"role {f.get('role')}" + (
                f", advertises {f['advertises']}"
                if f.get("role") == "DFP" and f.get("advertises")
                else ""
            )
            out.append(
                Result(
                    NAME,
                    f"{who}: CC{k}",
                    INFO,
                    f"{net} to {ctrl.ref} {ctrl.value} ({text})",
                    "",
                    TYPEC,
                    "The controller's straps are checked against the design's intent in the config group.",
                )
            )
            continue
        to_gnd = [
            (r, ohms, tol)
            for r, far, ohms, tol in _resistors(an, net)
            if Board.is_ground(far)
        ]
        if len(to_gnd) != 1:
            out.append(
                Result(
                    NAME,
                    f"{who}: CC{k} termination",
                    FAIL,
                    f"{len(to_gnd)} resistors from {net} to ground and no port controller",
                    "one Rd of 5.1 kOhm",
                    f"{TYPEC}, 4.11 (sink CC termination Rd)",
                    "",
                    STOPS,
                )
            )
            continue
        res, ohms, tol = to_gnd[0]
        lo, hi = ohms * (1 - tol), ohms * (1 + tol)
        ok = 5.1e3 * 0.9 <= lo and hi <= 5.1e3 * 1.1
        sink += 1
        out.append(
            Result(
                NAME,
                f"{who}: CC{k} Rd",
                PASS if ok else FAIL,
                f"{res.ref} {fmt(ohms, 'Ohm')} +/-{tol * 100:.0f} % to ground",
                "5.1 kOhm +/-10 %",
                f"{TYPEC}, 4.11 (sink CC termination: Rd of a sink that reads the source's current advertisement)",
                "",
                "" if ok else STOPS,
            )
        )
    if sink == 2:
        out.append(
            Result(
                NAME,
                f"{who}: port role",
                INFO,
                "sink only (device): Rd on both CC contacts, nothing drives VBUS from this side",
                "",
                TYPEC,
                "A sink with plain resistors takes the default USB current unless something reads the CC voltage.",
            )
        )
    vbus = _pin_net(conn, "A4", "VBUS")
    rail = an.rails.get(vbus) if vbus else None
    if rail is not None and vbus is not None:
        caps = bank(an.board, vbus, rail.vnom)
        c_nom = sum(c.val.nominal for c in caps.caps)
        c_max = sum(c.val.nominal * (1 + c.tol) for c in caps.caps)
        src = next(
            (
                p
                for p, _pin in an.board.on_net(vbus)
                if getattr(an.model(p), "conversion", "") == "switch"
            ),
            None,
        )
        if src is not None:
            r_dis = getattr(an.model(src), "r_dis", None)
            if r_dis:
                # Time for an RC discharge from the highest rail voltage to vSafe0V
                import math

                t = r_dis[0] * c_max * math.log(rail.vmax / 0.8)
                ok = t <= 0.65
                out.append(Result(NAME, f"{who}: VBUS discharges to 0.8 V after the switch opens, in", PASS if ok else FAIL, f"{fmt(t, 's')}: {fmt(c_max, 'F')} (nominal {fmt(c_nom, 'F')} plus tolerance, no DC-bias loss) through {r_dis[0]:g} Ohm in {src.ref}",
                                  "<= 650 ms", f"{TYPEC}, 4.11 (VBUS timing: tVBUSOFF 650 ms to vSafe0V, 0.8 V); {an.model(src).doc}: {r_dis[1]}", "The data sheet gives the discharge resistance as a typical value only; three times as much still passes." if 3 * t <= 0.65 else "The data sheet gives the discharge resistance as a typical value only.", "" if ok else MARGIN))  # fmt: skip
            else:
                to_gnd = [
                    ohms
                    for _r, far, ohms, _t in _resistors(an, vbus)
                    if Board.is_ground(far)
                ]
                out.append(
                    Result(
                        NAME,
                        f"{who}: VBUS discharge path",
                        WARN if not to_gnd else INFO,
                        f"{src.ref} has no discharge resistance in its model; resistors to ground: {', '.join(fmt(o, 'Ohm') for o in to_gnd) or 'none'}",
                        "VBUS at 0.8 V or less within 650 ms of a detach",
                        f"{TYPEC}, 4.11 (tVBUSOFF, vSafe0V)",
                        "",
                        MARGIN if not to_gnd else "",
                    )
                )
            ok = c_nom >= 10e-6
            out.append(
                Result(
                    NAME,
                    f"{who}: source bulk capacitance on VBUS",
                    PASS if ok else WARN,
                    f"{fmt(c_nom, 'F')} nominal ({caps.describe()})",
                    ">= 10 uF",
                    "USB Power Delivery specification, source bulk capacitance cSrcBulk: 10 uF minimum on the VBUS side of a source",
                    "",
                    "" if ok else MARGIN,
                )
            )
    return out


def _hdmi(an: Analysis, conn: Part) -> list[Result]:
    out: list[Result] = []
    who = _who(conn)
    v5 = _pin_net(conn, "+5V", "5V", "+5VPOWER", "P5V")
    for name in ("SCL", "SDA"):
        net = _pin_net(conn, name, f"DDC_{name}", f"DDC/{name}")
        if net is None:
            continue
        ups = [
            (r, far, ohms, tol)
            for r, far, ohms, tol in _resistors(an, net)
            if not Board.is_ground(far) and an.rail(far) is not None
        ]
        if not ups:
            out.append(
                Result(
                    NAME,
                    f"{who}: DDC {name} pull-up",
                    FAIL,
                    f"no resistor from {net} to a supply",
                    "1.5 kOhm to 2.0 kOhm to the +5 V pin",
                    f"{HDMI}, 4.2.8 (DDC: pull-up resistance of a source)",
                    "",
                    STOPS,
                )
            )
            continue
        res, far, ohms, tol = ups[0]
        lo, hi = ohms * (1 - tol), ohms * (1 + tol)
        ok = 1.5e3 <= lo and hi <= 2.0e3
        at_5v = far == v5 or (
            an.rail(far) is not None and 4.5 <= an.rail(far).vnom <= 5.5
        )
        out.append(
            Result(
                NAME,
                f"{who}: DDC {name} pull-up",
                PASS if ok and at_5v else FAIL,
                f"{res.ref} {fmt(ohms, 'Ohm')} +/-{tol * 100:.0f} % to {far}",
                "1.5 kOhm to 2.0 kOhm to +5 V",
                f"{HDMI}, 4.2.8 (DDC: pull-up resistance of a source)",
                "",
                "" if ok and at_5v else MARGIN,
            )
        )
    if v5 is not None:
        rail = an.rail(v5)
        if rail is None:
            out.append(
                Result(
                    NAME,
                    f"{who}: +5 V pin",
                    FAIL,
                    f"{v5} is not a supply",
                    "4.8 V to 5.3 V, 55 mA or more",
                    f"{HDMI}, 4.2.7",
                    "",
                    STOPS,
                )
            )
        else:
            src = next(
                (
                    p
                    for p, _pin in an.board.on_net(v5)
                    if getattr(an.model(p), "conversion", "") == "switch"
                ),
                None,
            )
            drop = (
                0.055 * getattr(an.model(src), "r_on_max", 0.0)
                if src is not None
                else 0.0
            )
            ok = rail.vmin - drop >= 4.8 and rail.vmax <= 5.3
            out.append(Result(NAME, f"{who}: +5 V pin level", PASS if ok else FAIL, f"{rail.vmin - drop:.2f} V to {rail.vmax:.2f} V" + (f" ({rail.vmin:.2f} V less {drop * 1e3:.0f} mV across {src.ref} at 55 mA)" if drop else ""), "4.8 V to 5.3 V",
                              f"{HDMI}, 4.2.7 (+5V Power signal, source)", "Rail range from the regulator's tolerances; trace and connector drop are not in it.", "" if ok else MARGIN))  # fmt: skip
            lim = an.rails[v5].current_limit if v5 in an.rails else None
            if lim:
                ok = lim[0] >= 0.055 and lim[2] <= 0.5
                out.append(Result(NAME, f"{who}: +5 V pin current limit", PASS if ok else FAIL, f"{lim[0] * 1e3:.0f} / {lim[1] * 1e3:.0f} / {lim[2] * 1e3:.0f} mA (min / typ / max)", "55 mA or more available; over-current protection at 0.5 A or less",
                                  f"{HDMI}, 4.2.7", "", "" if ok else MARGIN))  # fmt: skip
            else:
                out.append(
                    Result(
                        NAME,
                        f"{who}: +5 V pin current limit",
                        WARN,
                        f"nothing limits the current into {v5}",
                        "over-current protection at 0.5 A or less",
                        f"{HDMI}, 4.2.7",
                        "",
                        MARGIN,
                    )
                )
    hpd = _pin_net(conn, "HOTPLUGDETECT", "HPD", "HOTPLUG")
    if hpd is not None:
        down = [
            fmt(ohms, "Ohm")
            for _r, far, ohms, _t in _resistors(an, hpd)
            if Board.is_ground(far)
        ]
        out.append(Result(NAME, f"{who}: hot-plug detect", INFO, f"{hpd}: pull-down {', '.join(down) or 'none'}", "reads 2.0 V or more as connected and 0.8 V or less as not connected", f"{HDMI}, 4.2.9 (Hot Plug Detect, levels seen by a source)",
                          "The detector's threshold depends on the transistor behind it: an analogue testbench of the design, not this check."))  # fmt: skip
    return out


@check(
    NAME,
    "USB Type-C and HDMI connectors: CC termination, VBUS discharge and bulk, DDC pull-ups, +5 V pin",
)
def run(an: Analysis) -> list[Result]:
    out: list[Result] = []
    for part in an.board.populated():
        if part.prefix not in ("J", "P", "X", "CN"):
            continue
        numbers = {pin.number.upper() for pin in part.pins.values()}
        names = {pin.clean_name.upper().replace(" ", "") for pin in part.pins.values()}
        # A Type-C receptacle: 24 contacts in rows A and B (plus shield pins), or CC1 and CC2 by name.
        if ({"A4", "A5", "A9", "B4", "B5", "B9"} <= numbers and len(numbers) <= 30) or (
            {"CC1", "CC2"} <= names and len(numbers) <= 30
        ):
            out.extend(_typec(an, part))
        elif names & {"HOTPLUGDETECT", "HPD", "HOTPLUG"} and any(
            n.startswith("TMDS") for n in names
        ):
            out.extend(_hdmi(an, part))
    if not out:
        out.append(
            Result(
                NAME,
                "USB Type-C or HDMI connectors",
                INFO,
                "none found in the netlist",
                "",
                "",
            )
        )
    return out
