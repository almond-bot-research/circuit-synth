"""Netlist checks: everything a netlist and the data sheets decide.

Each check is a function from an :class:`~..analysis.Analysis` to
:class:`~..results.Result` rows.  ``cs sim check`` runs them all.  A check
never guesses: a pin without model data is counted and listed as not
checked, not passed.
"""

from __future__ import annotations

from typing import Callable

from ..analysis import Analysis
from ..results import FAIL, SKIP, WARN, Report, Result

Check = Callable[[Analysis], list[Result]]

_CHECKS: dict[str, tuple[Check, str]] = {}


def check(name: str, summary: str) -> Callable[[Check], Check]:
    """Register a check under a name shown in the report and usable with ``-k``."""

    def wrap(fn: Check) -> Check:
        _CHECKS[name] = (fn, summary)
        return fn

    return wrap


def available() -> dict[str, str]:
    _load()
    return {name: summary for name, (_fn, summary) in _CHECKS.items()}


def _load() -> None:
    from . import (  # noqa: F401
        budget,
        crystals,
        decoupling,
        discretes,
        domains,
        i2c,
        interfaces,
        leds,
        opendrain,
        rails,
        straps,
    )


def run(an: Analysis, only: str | None = None) -> Report:
    """Run the checks (those whose name contains ``only``, or any of several texts separated by commas) and apply the design's waivers."""
    _load()
    report = Report(an.config.title if an.config else "")
    wanted = [text for text in (only or "").split(",") if text]
    for name, (fn, _summary) in _CHECKS.items():
        if wanted and not any(text in name for text in wanted):
            continue
        for row in fn(an):
            if an.config and row.status in (FAIL, WARN):
                reason = an.config.waiver(row.check, row.name)
                if reason:
                    row.note = f"waived in board.toml: {reason}. " + row.note
                    row.status = SKIP
                    row.severity = ""
            report.add(row)
    return report


__all__ = ["Check", "available", "check", "run"]
