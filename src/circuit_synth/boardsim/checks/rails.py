"""Supply rails: what each one is, and whether every supply pin on it is inside its ratings."""

from __future__ import annotations

from ..analysis import Analysis, power_pins
from ..netlist import Board
from ..results import FAIL, INFO, MARGIN, PASS, SKIP, STOPS, Result
from . import check

NAME = "rails"
EPS = 1e-6  # volts: rounding of a limit that the rail meets exactly


@check(
    NAME,
    "rail voltages with tolerances against every supply pin's operating range and absolute maximum",
)
def run(an: Analysis) -> list[Result]:
    out: list[Result] = []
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
        out.append(
            Result(
                NAME,
                f"supply pins on {net}",
                SKIP,
                ", ".join(pins[:8]) + (" ..." if len(pins) > 8 else ""),
                "",
                "",
                "the voltage of this net is not known: no regulator model or input declares it",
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
