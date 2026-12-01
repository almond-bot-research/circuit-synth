"""Decoupling: the capacitance on every IC supply pin against what its data sheet asks for.

A netlist knows which capacitors are on a supply net, not where they sit.
The check therefore counts, per block of the design (a block is one
function with its own parts: a regulator, a deserializer), the capacitors
on each supply net against the supply pins of the ICs in that block: there
must be at least as much capacitance as the data sheets ask for in total,
and at least one capacitor per pin that asks for its own.  Placement next to
the pin is a layout matter and is not checked here.
"""

from __future__ import annotations

from .. import capdata
from ..analysis import Analysis
from ..netlist import Board, Part
from ..parts.base import POWER_IN, POWER_OUT
from ..results import FAIL, INFO, MARGIN, PASS, SKIP, WARN, Result
from ..values import fmt, try_of
from . import check

NAME = "decoupling"


def _in_block(part: Part, block: str) -> bool:
    return part.block == block or part.block.startswith(block + ".") if block else True


@check(NAME, "capacitance on every IC supply pin against its data sheet")
def run(an: Analysis) -> list[Result]:
    out: list[Result] = []
    groups: dict[tuple[str, str], list[tuple[Part, str, float]]] = {}
    shared: set[tuple[str, str]] = (
        set()
    )  # groups with a rail-wide requirement: no capacitor count per pin
    no_data: set[str] = set()
    for part in an.board.populated():
        model = an.model(part)
        if model is None or part.prefix != "U":
            continue
        seen: set[tuple[str, str]] = set()
        rail_wide: dict[tuple[str, str], tuple[float, str]] = {}
        any_decap = False
        for pin in part.pins.values():
            spec = model.pin_spec(pin, part)
            if (
                spec is None
                or spec.kind not in (POWER_IN, POWER_OUT)
                or Board.is_ground(pin.net)
                or Board.is_unconnected(pin.net)
            ):
                continue
            if spec.decap is None:
                continue
            any_decap = True
            if spec.decap_rail:
                # Asked for the rail as a whole: once per part and net, the largest figure of the pins on it.
                rail_wide[(part.ref, pin.net)] = (
                    max(rail_wide.get((part.ref, pin.net), (0.0, ""))[0], spec.decap),
                    pin.clean_name,
                )
                continue
            # Pads of one pin function (a supply on several pads) count once per pad: each wants its capacitor.
            key = (pin.net, pin.number)
            if key in seen:
                continue
            seen.add(key)
            groups.setdefault((part.block, pin.net), []).append(
                (part, pin.clean_name, spec.decap)
            )
        for (_ref, net), (farads, pin_name) in rail_wide.items():
            groups.setdefault((part.block, net), []).append(
                (part, f"{pin_name} (whole rail)", farads)
            )
            shared.add((part.block, net))
        if not any_decap and any(
            model.pin_spec(p, part) is not None
            and model.pin_spec(p, part).kind == POWER_IN
            for p in part.pins.values()
        ):
            no_data.add(f"{part.value}")
    for (block, net), needs in sorted(groups.items()):
        need_c = sum(c for _p, _n, c in needs)
        caps = [
            (p, try_of(p))
            for p, _pin in an.board.on_net(net)
            if p.prefix == "C"
            and try_of(p) is not None
            and any(Board.is_ground(x.net) for x in p.pins.values())
        ]
        local = [(p, v) for p, v in caps if _in_block(p, block)]
        rail = an.rails.get(net)
        volts = rail.vnom if rail else 0.0
        users = ", ".join(sorted({f"{p.ref} {p.value}" for p, _n, _c in needs}))
        pins = ", ".join(f"{p.ref}.{n} {fmt(c, 'F')}" for p, n, c in needs)
        who = f"{net} in {block or 'the top level'}: {users}"
        doc = "; ".join(sorted({an.model(p).doc for p, _n, _c in needs}))  # type: ignore[union-attr]
        if not caps:
            out.append(
                Result(
                    NAME,
                    who,
                    FAIL,
                    "no capacitor on this net",
                    f">= {fmt(need_c, 'F')} for {len(needs)} pins",
                    doc,
                    pins,
                    MARGIN,
                )
            )
            continue
        if not local:
            total = sum(v.nominal for _p, v in caps)
            out.append(
                Result(
                    NAME,
                    who,
                    WARN,
                    f"no capacitor in this block; {len(caps)} elsewhere on the net ({fmt(total, 'F')})",
                    f">= {fmt(need_c, 'F')} for {len(needs)} pins",
                    doc,
                    f"{pins}. The capacitors belong to other blocks; whether one sits at these pins is a layout question.",
                    MARGIN,
                )
            )
            continue
        nominal = sum(v.nominal for _p, v in local)
        effective = sum(
            v.nominal * capdata.bias_factor(p, v, volts)[0] for p, v in local
        )
        listing: dict[str, int] = {}
        for _p, v in local:
            key = v.text.split()[0]
            listing[key] = listing.get(key, 0) + 1
        have = ", ".join(f"{n}x {k}" for k, n in sorted(listing.items()))
        value = f"{have} = {fmt(nominal, 'F')} ({fmt(effective, 'F')} at {volts:.3g} V)"
        limit = f">= {fmt(need_c, 'F')} for {len(needs)} pins"
        if nominal < need_c * 0.999:
            out.append(
                Result(
                    NAME,
                    who,
                    FAIL,
                    value,
                    limit,
                    doc,
                    pins,
                    MARGIN,
                    "add the capacitance the data sheet asks for",
                )
            )
        elif len(local) < len(needs) and (block, net) not in shared:
            out.append(
                Result(
                    NAME,
                    who,
                    WARN,
                    value,
                    limit + ", one capacitor per pin",
                    doc,
                    f"{pins}. Fewer capacitors than supply pins: enough capacitance, but pins must share.",
                    MARGIN,
                )
            )
        elif effective < need_c * 0.8:
            out.append(
                Result(
                    NAME,
                    who,
                    WARN,
                    value,
                    limit,
                    doc,
                    f"{pins}. Under DC bias less than 80 % of the asked capacitance is left.",
                    MARGIN,
                )
            )
        else:
            out.append(Result(NAME, who, PASS, value, limit, doc, pins))
    if no_data:
        out.append(
            Result(
                NAME,
                "ICs whose model states no decoupling requirement",
                SKIP,
                ", ".join(sorted(no_data)),
                "",
                "",
                "not checked",
            )
        )
    if not out:
        out.append(
            Result(
                NAME, "decoupling", INFO, "no IC model with a decoupling requirement"
            )
        )
    return out
