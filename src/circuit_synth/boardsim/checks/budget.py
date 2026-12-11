"""Power budget: the load on every rail against what makes the rail, up to the input.

The loads are in ``board.toml`` (``[[loads]]``: rail, name, sustained amps,
optional peak amps, source), because a netlist does not know what a
connector's device or a module draws.  The tree of rails, the converters
between them, their rated currents and current limits come from the netlist
and the part models.  A switching converter passes power (with the
efficiency its model states), a linear regulator or a switch passes current.
"""

from __future__ import annotations

from ..analysis import Analysis
from ..results import FAIL, INFO, MARGIN, PASS, SKIP, STOPS, WARN, Result
from . import check

NAME = "budget"


@check(
    NAME,
    "load on every rail against the regulator's rating, its current limit and the input",
)
def run(an: Analysis) -> list[Result]:
    cfg = an.config
    if not cfg or not cfg.loads:
        return [
            Result(
                NAME,
                "power budget",
                SKIP,
                "no [[loads]] in board.toml",
                "",
                "",
                "The loads of a board are not in its netlist.",
            )
        ]
    out: list[Result] = []
    for item in cfg.loads:
        if item.get("rail") not in an.rails:
            out.append(
                Result(
                    NAME,
                    f"load {item.get('name', '?')} on {item.get('rail')}",
                    SKIP,
                    "no such rail in the netlist",
                    "",
                    item.get("source", ""),
                )
            )
    direct = an.direct_loads()
    children = an.converters()
    total = an.load

    for net in sorted(an.rails):
        if an.root(net) != net:
            continue
        sus, peak = total(net)
        if sus == 0 and peak == 0:
            continue
        rail = an.rails[net]
        parts = [
            f"{name} {amps:.3g} A" for name, amps, _pk, _src in direct.get(net, [])
        ]
        for child in children.get(net, []):
            c_sus, _ = total(child.net)
            if c_sus:
                parts.append(f"{child.net} ({child.made_by}) {c_sus:.3g} A out")
        detail = "; ".join(parts)
        maker = an.board.parts.get(rail.made_by)
        model = an.model(maker) if maker else None
        facts = an.facts(maker) if maker else {}
        rated = facts.get("iout_max")
        if (
            rated is None
            and model is None
            and rail.stated
            and "amps_max" in rail.stated
        ):
            rated = float(rail.stated["amps_max"])
        sources = sorted({src for _n, _a, _p, src in direct.get(net, []) if src})
        src_text = "; ".join(sources)
        # The amps are the worst case: a converter on this rail draws its power at the rail's lowest voltage
        # (Analysis.load), so that is the voltage the watts are quoted at.
        value = f"{sus:.2f} A sustained, {peak:.2f} A peak ({sus * rail.vmin:.1f} W / {peak * rail.vmin:.1f} W at {rail.vmin:.3g} V, the rail's lowest)"
        if rail.origin.startswith("input"):
            # An input from board.toml, or a supply from outside ([externals] with supply = true, USB VBUS).
            given = cfg.inputs.get(net, {})
            limit = given.get("amps_max")
            vmin = rail.vmin
            value = f"{sus:.2f} A sustained, {peak:.2f} A peak at {vmin:.3g} V ({sus * vmin:.0f} W / {peak * vmin:.0f} W)"
            if limit is None:
                out.append(
                    Result(
                        NAME,
                        f"{net}: input current at the lowest input voltage",
                        INFO,
                        value,
                        "",
                        "",
                        detail,
                    )
                )
            else:
                ok = sus <= float(limit)
                out.append(
                    Result(
                        NAME,
                        f"{net}: input current at the lowest input voltage",
                        PASS if ok else FAIL,
                        value,
                        f"<= {float(limit):.3g} A sustained",
                        given.get("amps_source", "board.toml"),
                        detail,
                        "" if ok else STOPS,
                    )
                )
            continue
        if rated is None and rail.current_limit is None:
            out.append(
                Result(
                    NAME,
                    f"{net}: load",
                    INFO,
                    value,
                    "",
                    "",
                    f"{detail}. No rated current known for {rail.made_by or 'its source'}.",
                )
            )
            continue
        doc = (
            model.doc
            if model
            else (
                rail.stated.get("amps_source", rail.stated.get("source", ""))
                if rail.stated
                else ""
            )
        )
        if rated is not None:
            ok = sus <= rated
            tight = ok and sus > 0.8 * rated
            out.append(
                Result(
                    NAME,
                    f"{net}: sustained load against the rating of {rail.made_by} {maker.value if maker else ''}".rstrip(),
                    FAIL if not ok else (WARN if tight else PASS),
                    value,
                    f"<= {rated:.3g} A",
                    f"{doc}; loads: {src_text}",
                    detail + ("" if not tight else ". Above 80 % of the rating."),
                    STOPS if not ok else (MARGIN if tight else ""),
                )
            )
        if rail.current_limit is not None:
            lim_min = rail.current_limit[0]
            ok = peak <= lim_min
            out.append(
                Result(
                    NAME,
                    f"{net}: peak load against the lowest current limit of {rail.made_by}",
                    PASS if ok else FAIL,
                    f"{peak:.2f} A peak",
                    f"<= {lim_min:.3g} A (limit {rail.current_limit[0]:.3g} / {rail.current_limit[1]:.3g} / {rail.current_limit[2]:.3g} A min/typ/max)",
                    f"{doc}; loads: {src_text}",
                    detail,
                    "" if ok else STOPS,
                )
            )
    return out
