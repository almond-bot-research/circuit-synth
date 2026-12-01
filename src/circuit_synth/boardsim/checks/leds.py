"""LED currents from the series resistor, the supply and the forward voltage."""

from __future__ import annotations

from ..analysis import Analysis
from ..netlist import Board, Part
from ..results import FAIL, INFO, MARGIN, PASS, SKIP, WARN, Result
from ..values import try_of
from . import check

NAME = "leds"


def _side(
    an: Analysis, led: Part, net: str, high: bool
) -> tuple[float, float, float, float, str] | None:
    """What an LED terminal connects to: (v min, v max, ohms, ohm tolerance, description)."""
    if Board.is_ground(net):
        return 0.0, 0.0, 0.0, 0.0, "GND"
    if net in an.rails:
        r = an.rails[net]
        return r.vmin, r.vmax, 0.0, 0.0, net
    for res, far in an.board.two_terminal(net, ("R",)):
        val = try_of(res)
        if val is None or val.unit != "ohm":
            continue
        if Board.is_ground(far):
            return (
                0.0,
                0.0,
                val.nominal,
                val.tol,
                f"{res.ref} {res.value.split()[0]} to GND",
            )
        level = an.level(far)
        if high and level is not None and level.how != "resistors":
            return (
                level.vmin,
                level.vmax,
                val.nominal,
                val.tol,
                f"{res.ref} {res.value.split()[0]} to {far} ({level.how})",
            )
        if not high:
            # A transistor or an open-drain pin sinks the far end to about 0 V.
            others = [
                p for p, _pin in an.board.on_net(far) if p.ref not in (res.ref, led.ref)
            ]
            if others:
                return (
                    0.0,
                    0.0,
                    val.nominal,
                    val.tol,
                    f"{res.ref} {res.value.split()[0]} to {far} (switched low by {others[0].ref})",
                )
    if not high:
        others = [
            p
            for p, _pin in an.board.on_net(net)
            if p.ref != led.ref and p.prefix in ("Q", "U", "J")
        ]
        if others:
            return 0.0, 0.0, 0.0, 0.0, f"{net} (switched low by {others[0].ref})"
    level = an.level(net)
    if high and level is not None and level.how.startswith("driver"):
        return level.vmin, level.vmax, 0.0, 0.0, f"{net} ({level.how})"
    return None


@check(NAME, "LED currents against the LED's rating")
def run(an: Analysis) -> list[Result]:
    out: list[Result] = []
    for part in an.board.populated():
        model = an.model(part)
        if model is None or getattr(model, "kind", "") != "led":
            continue
        ratings = getattr(model, "ratings", {})
        vf_lo, vf_typ, vf_hi = ratings.get("vf", (1.8, 2.0, 2.4))
        if_max = ratings.get("if_max")
        try:
            anode, cathode = part.net("A"), part.net("K")
        except KeyError:
            out.append(
                Result(
                    NAME,
                    f"{part.ref} {part.value}",
                    SKIP,
                    "pins are not named A and K",
                    "",
                    model.doc,
                )
            )
            continue
        top, bottom = _side(an, part, anode, True), _side(an, part, cathode, False)
        if top is None or bottom is None:
            out.append(
                Result(
                    NAME,
                    f"{part.ref} {part.value} ({part.address})",
                    SKIP,
                    f"could not follow the {'anode' if top is None else 'cathode'} to a supply",
                    "",
                    model.doc,
                    f"anode on {anode}, cathode on {cathode}",
                )
            )
            continue
        ohms = top[2] + bottom[2]
        path = f"{top[4]} -> {part.ref} -> {bottom[4]}"
        if ohms <= 0:
            out.append(
                Result(
                    NAME,
                    f"{part.ref} {part.value} ({part.address})",
                    WARN,
                    "no series resistor found",
                    "a resistor sets the current",
                    model.doc,
                    path,
                    MARGIN,
                )
            )
            continue
        tol = max(top[3], bottom[3])
        i_typ = max(0.0, (0.5 * (top[0] + top[1]) - vf_typ) / ohms)
        i_max = max(0.0, (top[1] - vf_lo) / (ohms * (1 - tol)))
        i_min = max(0.0, (top[0] - vf_hi) / (ohms * (1 + tol)))
        value = f"{i_typ * 1e3:.2f} mA ({i_min * 1e3:.2f} to {i_max * 1e3:.2f} mA)"
        note = f"{path}; forward voltage {vf_lo} / {vf_typ} / {vf_hi} V. The switch's own drop is neglected, so the real current is slightly lower."
        if if_max is None:
            out.append(
                Result(
                    NAME,
                    f"{part.ref} {part.value} ({part.address})",
                    INFO,
                    value,
                    "",
                    model.doc,
                    note,
                )
            )
        elif i_max > if_max:
            out.append(
                Result(
                    NAME,
                    f"{part.ref} {part.value} ({part.address})",
                    FAIL,
                    value,
                    f"<= {if_max * 1e3:.0f} mA continuous",
                    model.doc,
                    note,
                    MARGIN,
                )
            )
        elif i_min <= 0.05e-3:
            out.append(
                Result(
                    NAME,
                    f"{part.ref} {part.value} ({part.address})",
                    WARN,
                    value,
                    "more than 50 uA to be visible at all",
                    model.doc,
                    note
                    + " At the low corner the supply does not reach the forward voltage.",
                    MARGIN,
                )
            )
        else:
            out.append(
                Result(
                    NAME,
                    f"{part.ref} {part.value} ({part.address})",
                    PASS,
                    value,
                    f"<= {if_max * 1e3:.0f} mA continuous",
                    model.doc,
                    note,
                )
            )
    if not out:
        out.append(Result(NAME, "LEDs", INFO, "no LED with a model on this board"))
    return out
