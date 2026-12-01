"""Result rows: what was checked, what came out, against which cited limit.

Every check and every simulation scenario reports :class:`Result` rows.  A
row names the limit and where the limit comes from (a data sheet table, a
design guide figure, a standard, the board's README), and carries a note on
how far the result can be trusted.  A result without a cited limit is
information (``INFO``), never a pass.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Iterable

from .values import fmt

PASS = "PASS"
FAIL = "FAIL"
WARN = "WARN"  # inside the limit but with little margin, or a limit that is a recommendation
INFO = "INFO"  # computed value with no limit to hold it against
SKIP = "SKIP"  # could not be checked; the note says why

STATUSES = (FAIL, WARN, SKIP, INFO, PASS)

# Severity of a finding, in the words of the board's owner.
STOPS = "stops the board from working"
MARGIN = "reduces margin"
COSMETIC = "cosmetic"


@dataclass
class Result:
    """One line of a report."""

    check: str  # group, e.g. "domains", "straps", "power_on"
    name: str  # what was looked at
    status: str
    value: str = ""  # computed or simulated value
    limit: str = ""  # the limit it is held against
    source: str = ""  # where the limit comes from
    note: str = ""  # trust: what this result can and cannot show
    severity: str = ""  # for FAIL and WARN
    fix: str = ""  # proposed fix, for findings
    num: float | None = (
        None  # the value as a number, for results gathered over many runs
    )
    run: str = ""  # which run (corner, variant) the row comes from

    def line(self) -> str:
        parts = [f"{self.status:4} {self.name}"]
        if self.value:
            parts.append(f": {self.value}")
        if self.limit:
            parts.append(f" | limit {self.limit}")
        if self.source:
            parts.append(f" [{self.source}]")
        return "".join(parts)


def within(
    check: str,
    name: str,
    value: float,
    lo: float | None,
    hi: float | None,
    unit: str,
    source: str,
    *,
    note: str = "",
    warn_margin: float = 0.0,
    severity: str = MARGIN,
    span: tuple[float, float] | None = None,
    fix: str = "",
) -> Result:
    """A result for ``lo <= value <= hi``.

    ``span`` is the (min, max) the value takes over tolerances; when given,
    the whole span must sit inside the limits.  ``warn_margin`` is the
    fraction of the limit below which a pass is reported as a warning.
    """
    v_lo, v_hi = span if span else (value, value)
    ok = (lo is None or v_lo >= lo) and (hi is None or v_hi <= hi)
    limit = (
        f"{fmt(lo, unit)} to {fmt(hi, unit)}"
        if lo is not None and hi is not None
        else (
            f">= {fmt(lo, unit)}"
            if lo is not None
            else f"<= {fmt(hi, unit)}" if hi is not None else ""
        )
    )
    shown = fmt(value, unit)
    if span:
        shown += f" ({fmt(v_lo, unit)} to {fmt(v_hi, unit)})"
    status = PASS if ok else FAIL
    if ok and warn_margin:
        tight = (
            hi is not None and hi != 0 and (hi - v_hi) < warn_margin * abs(hi)
        ) or (lo is not None and lo != 0 and (v_lo - lo) < warn_margin * abs(lo))
        if tight:
            status = WARN
    if lo is None and hi is None:
        status = INFO
    return Result(
        check,
        name,
        status,
        shown,
        limit,
        source,
        note,
        severity if status in (FAIL, WARN) else "",
        fix if status in (FAIL, WARN) else "",
    )


@dataclass
class Report:
    """Result rows of one run, with printing and export."""

    title: str = ""
    rows: list[Result] = field(default_factory=list)

    def add(self, *rows: Result) -> None:
        self.rows.extend(rows)

    def extend(self, rows: Iterable[Result]) -> None:
        self.rows.extend(rows)

    def count(self, status: str) -> int:
        return sum(1 for r in self.rows if r.status == status)

    @property
    def failed(self) -> bool:
        return self.count(FAIL) > 0

    def summary(self) -> str:
        return ", ".join(f"{self.count(s)} {s}" for s in (PASS, FAIL, WARN, INFO, SKIP))

    def text(self, verbose: bool = False) -> str:
        """Plain-text report.  Passes are counted per group unless ``verbose``."""
        out: list[str] = []
        if self.title:
            out.append(self.title)
        groups: dict[str, list[Result]] = {}
        for row in self.rows:
            groups.setdefault(row.check, []).append(row)
        for check, rows in groups.items():
            counts = ", ".join(
                f"{sum(1 for r in rows if r.status == s)} {s}"
                for s in (PASS, FAIL, WARN, INFO, SKIP)
                if any(r.status == s for r in rows)
            )
            out.append(f"\n== {check}: {counts}")
            for row in sorted(rows, key=lambda r: STATUSES.index(r.status)):
                if row.status == PASS and not verbose:
                    continue
                out.append("  " + row.line())
                if row.note and (verbose or row.status in (FAIL, WARN, SKIP)):
                    out.append(f"       note: {row.note}")
                if row.severity:
                    out.append(
                        f"       severity: {row.severity}"
                        + (f"; fix: {row.fix}" if row.fix else "")
                    )
        out.append(f"\n{self.summary()}")
        return "\n".join(out)

    def markdown(self) -> str:
        """One table per group, every row, for a written report."""
        out: list[str] = []
        groups: dict[str, list[Result]] = {}
        for row in self.rows:
            groups.setdefault(row.check, []).append(row)
        for check, rows in groups.items():
            out.append(f"\n### {check}\n")
            out.append("| Result | Check | Value | Limit | Source |")
            out.append("|---|---|---|---|---|")
            for r in sorted(rows, key=lambda r: STATUSES.index(r.status)):
                cells = [r.status, r.name, r.value, r.limit, r.source]
                out.append("| " + " | ".join(c.replace("|", "/") for c in cells) + " |")
        return "\n".join(out)

    def save_json(self, path: str | Path) -> None:
        Path(path).write_text(
            json.dumps(
                {
                    "title": self.title,
                    "summary": self.summary(),
                    "rows": [asdict(r) for r in self.rows],
                },
                indent=1,
                ensure_ascii=False,
            )
        )
