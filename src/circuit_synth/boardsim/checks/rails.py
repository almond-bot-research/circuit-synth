"""Supply rails: what each one is, and whether every supply pin on it is inside its ratings."""

from __future__ import annotations

import difflib

from ..analysis import Analysis, power_pins
from ..netlist import Board
from ..results import FAIL, INFO, MARGIN, PASS, SKIP, STOPS, WARN, Result

PASSIVE_PREFIXES = (
    "R",
    "C",
    "L",
    "FB",
    "F",
    "J",
    "TP",
    "H",
    "M",
    "MH",
    "FID",
    "SW",
    "JP",
    "LOGO",
)
from . import check

NAME = "rails"
EPS = 1e-6  # volts: rounding of a limit that the rail meets exactly


@check(
    NAME,
    "rail voltages with tolerances against every supply pin's operating range and absolute maximum",
)
def run(an: Analysis) -> list[Result]:
    out: list[Result] = _unknown_nets(an)
    for rail in an.rails.values():
        seq = f", group {rail.seq}" if rail.seq else ""
        out.append(
            Result(
                NAME,
                f"rail {rail.net}",
                INFO,
                f"{rail.vmin:.3f} / {rail.vnom:.3f} / {rail.vmax:.3f} V (min/nom/max)",
                "",
                "",
                f"{rail.origin}{seq}",
            )
        )
        if rail.missing:
            out.append(
                Result(
                    NAME,
                    f"rail {rail.net}: not every source is known",
                    SKIP,
                    "also fed through " + ", ".join(rail.missing),
                    "",
                    "",
                    "the level of these legs is not known (no model or input makes their net), so the range above "
                    "leaves them out and may understate the rail's maximum",
                )
            )
    out.extend(_stated(an))
    checked = bad = own = 0
    unknown: dict[str, list[str]] = {}
    for part in an.board.populated():
        model = an.model(part)
        if model is None:
            continue
        seen: set[tuple[str, str]] = set()
        for pin, spec in power_pins(an, part):
            if (pin.clean_name, pin.net) in seen:
                continue
            seen.add((pin.clean_name, pin.net))
            if Board.is_unconnected(pin.net):
                out.append(
                    Result(
                        NAME,
                        f"{part.ref} {part.value} supply pin {pin.clean_name}",
                        FAIL,
                        "not connected",
                        "",
                        model.doc,
                        severity=STOPS,
                    )
                )
                bad += 1
                continue
            rail = an.rail(pin.net)
            if rail is None:
                others = [
                    o for o, _pin in an.board.on_net(pin.net) if o.ref != part.ref
                ]
                if others and all(o.prefix == "C" for o in others):
                    out.append(
                        Result(
                            NAME,
                            f"{part.ref} {part.value} supply pin {pin.clean_name} on {pin.net}",
                            INFO,
                            "on its bypass capacitor only, not tied to a supply",
                            "",
                            model.doc,
                            spec.note,
                        )
                    )
                    continue
                unknown.setdefault(pin.net, []).append(f"{part.ref}.{pin.clean_name}")
                continue
            checked += 1
            who = f"{part.ref} {part.value} {pin.clean_name} on {rail.net}"
            if rail.made_by == part.ref:
                # A rail the part makes for itself (an internal regulator brought out and fed back in).
                own += 1
                continue
            abs_max = an.evaluate(spec.abs_max, part, "min")
            if abs_max is not None and rail.vmax > abs_max + EPS:
                bad += 1
                out.append(
                    Result(
                        NAME,
                        who,
                        FAIL,
                        f"rail up to {rail.vmax:.2f} V",
                        f"absolute maximum {abs_max:.2f} V",
                        model.doc,
                        spec.note,
                        STOPS,
                    )
                )
                continue
            lo, hi = spec.op_min, spec.op_max
            if (lo is not None and rail.vmin < lo - EPS) or (
                hi is not None and rail.vmax > hi + EPS
            ):
                bad += 1
                limit = f"{lo if lo is not None else '-'} to {hi if hi is not None else '-'} V operating"
                out.append(
                    Result(
                        NAME,
                        who,
                        FAIL,
                        f"{rail.vmin:.3f} to {rail.vmax:.3f} V",
                        limit,
                        model.doc,
                        spec.note,
                        MARGIN,
                    )
                )
    for net, pins in sorted(unknown.items()):
        suspects = _unmodelled_on(an, net)
        out.append(
            Result(
                NAME,
                f"supply pins on {net}",
                SKIP,
                ", ".join(pins[:8]) + (" ..." if len(pins) > 8 else ""),
                "",
                "",
                "the voltage of this net is not known: no regulator model or input declares it"
                + (
                    f"; parts on it without a model: {', '.join(suspects)} "
                    "(a model, or a [rails] entry in board.toml, would give it a level)"
                    if suspects
                    else ""
                ),
            )
        )
    status = PASS if checked and not bad else (SKIP if not checked else FAIL)
    out.append(
        Result(
            NAME,
            "supply pins inside operating range and absolute maximum",
            status,
            f"{checked} supply pins checked, {bad} outside"
            + (f"; {own} more are on a rail the part makes itself" if own else ""),
            "each part's recommended operating conditions and absolute maximum ratings",
            "part data sheets",
            "Rail range = regulator reference tolerance and feedback resistor tolerances from the netlist; load regulation, ripple and transients are not in this number.",
        )
    )
    return out


def _unmodelled_on(an: Analysis, net: str) -> list[str]:
    """Active parts on a net that have no model: the likely makers of a rail nobody knows."""
    # The net itself and the nets one series part away (a buck's output is behind its inductor).
    nets = [net]
    for part, _pin in an.board.on_net(net):
        if part.prefix in ("L", "FB", "F", "D") and len(part.pins) == 2:
            nets += [
                p.net
                for p in part.pins.values()
                if p.net != net and not Board.is_ground(p.net)
            ]
    seen: list[str] = []
    for part, _pin in [hit for n in nets for hit in an.board.on_net(n)]:
        if part.prefix in PASSIVE_PREFIXES or part.dnp or an.model(part) is not None:
            continue
        label = f"{part.ref} {part.mpn or part.value}"
        if label not in seen:
            seen.append(label)
    return seen


def _half_digit(value: object) -> float:
    """Half a unit in the last decimal a board.toml figure is written with, for figures written to the
    millivolt or finer (5.501 -> 0.0005 V, 5.5014 -> 0.00005 V); a coarser figure (19.95, 30) is taken
    as exact, so a whole-volt statement never gets half a volt of slack."""
    text = repr(float(value)) if not isinstance(value, str) else value
    decimals = len(text.partition(".")[2].rstrip("0")) if "." in text and "e" not in text.lower() else 0
    return max(EPS, 0.5 * 10.0**-decimals) if decimals >= 3 else EPS


def _stated(an: Analysis) -> list[Result]:
    """Rails stated in board.toml: used as stated while no model makes them, compared with the model once one does."""
    out: list[Result] = []
    for net, item, rail in an.stated_vs_model:
        lo, hi = float(item["min"]), float(item["max"])
        # A statement is written to some number of decimals ("5.501"): the model agrees with it when it
        # rounds to the same figure, so 5.5014 V meets a stated 5.501 V.
        ok = rail.vmin >= lo - _half_digit(item["min"]) and rail.vmax <= hi + _half_digit(item["max"])
        out.append(
            Result(
                NAME,
                f"rail {net}: board.toml statement against the model of {rail.made_by or 'its source'}",
                PASS if ok else FAIL,
                f"model {rail.vmin:.3f} to {rail.vmax:.3f} V",
                f"stated {lo:.3f} to {hi:.3f} V",
                item.get("source", "board.toml"),
                "The model is used; a statement that the model contradicts is wrong (or the design changed) "
                "and should be corrected or removed from board.toml.",
                "" if ok else MARGIN,
            )
        )
    return out


def _unknown_nets(an: Analysis) -> list[Result]:
    """Nets that board.toml names and the netlist does not have: a typo would silently drop an input."""
    cfg = an.config
    if not cfg:
        return []
    named: list[tuple[str, str]] = [(f"[inputs.{n}]", n) for n in cfg.inputs]
    named += [(f"[externals.{n}]", n) for n in cfg.externals]
    named += [(f"[rails.{n}]", n) for n in cfg.rails]
    named += [(f"[sequence.rails] {n}", n) for n in cfg.sequence_rails]
    out: list[Result] = []
    nets = an.board.nets
    for where, net in named:
        if net in nets:
            continue
        # The same name on a sheet ("V24" for "/V24") is the usual slip: whatever board.toml says is lost.
        same = [n for n in nets if n.rsplit("/", 1)[-1] == net.rsplit("/", 1)[-1]]
        near = same or difflib.get_close_matches(net, list(nets), n=3)
        out.append(
            Result(
                NAME,
                f"board.toml {where}",
                FAIL if same else WARN,
                "no such net in the netlist"
                + (f"; did you mean {', '.join(near)}?" if near else ""),
                "every net board.toml names is in the netlist",
                str(cfg.path),
                "Whatever board.toml says about this net is not used.",
                STOPS if same else MARGIN,
                "use the net name as the netlist has it (sheet-local nets carry their sheet path, /V24)",
            )
        )
    return out
