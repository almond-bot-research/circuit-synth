"""Configuration of every part: straps, programming resistors, feedback dividers, timing parts.

The part models do the work: a model reads the external parts on its pins
from the netlist, applies the data sheet's formula with the resistor and
threshold tolerances, and holds the result against the data sheet's limits
(:meth:`PartModel.checks`).  What the design *intends* (an address, a
current limit, a frequency) is in ``board.toml`` under ``[expect]`` with its
source, and is compared with what the netlist actually configures
(:meth:`PartModel.facts`).
"""

from __future__ import annotations

from typing import Any

from ..analysis import Analysis
from ..results import FAIL, INFO, PASS, SKIP, STOPS, Result
from . import check

NAME = "config"


def _same(got: Any, want: Any) -> bool:
    if (
        isinstance(want, (list, tuple))
        and len(want) == 2
        and all(isinstance(x, (int, float)) for x in want)
    ):
        lo, hi = want
        if isinstance(got, (list, tuple)):
            return lo <= min(got) and max(got) <= hi
        return isinstance(got, (int, float)) and lo <= got <= hi
    if isinstance(got, float) and isinstance(want, (int, float)):
        return abs(got - want) <= 1e-9 * max(1.0, abs(want))
    return got == want


def _show(x: Any) -> str:
    if isinstance(x, float):
        return f"{x:.4g}"
    if isinstance(x, (list, tuple)):
        return "(" + ", ".join(_show(v) for v in x) + ")"
    return str(x)


@check(
    NAME,
    "straps, programming resistors, dividers and timing parts of every IC, with tolerances",
)
def run(an: Analysis) -> list[Result]:
    out: list[Result] = []
    for part in an.board.populated():
        model = an.model(part)
        if model is None:
            continue
        for row in model.checks(part, an):
            row.check = NAME
            if not row.source:
                row.source = model.doc
            out.append(row)
    if an.config:
        for address, wants in an.config.expect.items():
            source = wants.get("source", "board.toml [expect]")
            try:
                part = an.board.at(address)
            except KeyError:
                out.append(
                    Result(
                        NAME,
                        f"{address}: expected configuration",
                        SKIP,
                        "no such part in the netlist",
                        "",
                        source,
                    )
                )
                continue
            facts = an.facts(part)
            for key, want in wants.items():
                if key == "source":
                    continue
                who = f"{part.ref} {part.value} ({address}) {key}"
                if key not in facts:
                    out.append(
                        Result(
                            NAME,
                            who,
                            SKIP,
                            "the model does not report this",
                            _show(want),
                            source,
                        )
                    )
                    continue
                got = facts[key]
                ok = _same(got, want)
                shown = (
                    f"0x{got:02X}"
                    if key.endswith("address") and isinstance(got, int)
                    else _show(got)
                )
                wanted = (
                    f"0x{want:02X}"
                    if key.endswith("address") and isinstance(want, int)
                    else _show(want)
                )
                out.append(
                    Result(
                        NAME,
                        who,
                        PASS if ok else FAIL,
                        shown,
                        wanted,
                        source,
                        "",
                        "" if ok else STOPS,
                    )
                )
    if not out:
        out.append(
            Result(
                NAME, "part configuration", INFO, "no part with a configuration model"
            )
        )
    return out
