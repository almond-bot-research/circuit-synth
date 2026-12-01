"""Insertion loss of a board's high-speed channels from its stack-up and trace lengths.

``cs sim channel <design_dir>`` reads ``<design_dir>/sim/channels.toml``:

* ``[stack]``: the fabricator's build: dielectric layers (thickness,
  permittivity, loss tangent as low / expected / high), copper thicknesses,
  solder mask, copper roughness as low / expected / high, and the line types
  the board can route on (a microstrip on an outer layer, a stripline between
  two planes), each with the dielectrics below and above the trace.
* ``[[channel]]``: one link each: target impedance, single-ended or a pair,
  the length (a range while the board is unrouted, or the routed
  ``segments`` per line type), the loss it may have at one or more
  frequencies with the source of that budget, and the parts in the path
  that take a share of it (``[[channel.extra]]``: a multiplexer, an ESD
  array, a filter).

For every channel and line type the 2D field solver
(:mod:`circuit_synth.boardsim.fieldsolver`) finds the trace width for the
target impedance and the loss per length at each budget frequency, three
times: with the low, the expected and the high set of loss tangent and
roughness.  Trace loss times length plus the extras is held against the
budget:

* PASS: inside the budget with the high set,
* WARN: inside with the expected set only,
* FAIL: over the budget with the expected set.

What it is not: a channel simulation.  There are no vias and no via stubs, no
connectors or pads unless given as an extra, no reflections, no crosstalk, no
glass-weave skew.  The loss tangents are laminate data sheet values, the
roughness is an assumption, and a fabricator's impedance tolerance is
typically +/-10 %.  Before routing, the lengths are distances between pads.
Results are estimates and are labelled so.

Phase 2 (routed board): give ``segments = [["outer", 12.0], ["inner", 55.0]]``
(line type, millimetres) per channel instead of ``length_mm``, and
``vias = 2`` with ``via_db`` under ``[stack]`` once the via loss is known.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field, replace
from functools import lru_cache
from pathlib import Path
from typing import Any

from . import config as board_config
from . import fieldsolver as fs
from .results import FAIL, INFO, MARGIN, PASS, STOPS, WARN, Report, Result

GROUP = "channel"
CASES = ("low", "expected", "high")
MM_PER_INCH = 25.4


@dataclass(frozen=True)
class Material:
    name: str
    thickness: float  # m
    er: float
    df: tuple[float, float, float]  # low, expected, high
    source: str = ""


@dataclass(frozen=True)
class LineType:
    name: str
    kind: str  # "microstrip" or "stripline"
    below: tuple[str, ...]
    above: tuple[str, ...]
    copper: float  # m
    layers: str  # which copper layers this stands for, as text
    embed: bool = (
        True  # stripline: the trace is pressed into the first dielectric above it
    )


@dataclass(frozen=True)
class Stack:
    name: str
    source: str
    estimate: str
    materials: dict[str, Material]
    lines: dict[str, LineType]
    roughness: tuple[float, float, float]  # m RMS: low, expected, high
    roughness_source: str
    mask: fs.Mask | None
    min_width: float  # m
    min_gap: float  # m
    via_db: dict[float, float] = field(
        default_factory=dict
    )  # GHz -> dB per via, when known

    def line(self, kind: str, width: float, gap: float | None, case: int) -> fs.Line:
        """The cross-section of a line type with the loss tangents of one case (0 low, 1 expected, 2 high)."""
        lt = self.lines[kind]
        below = tuple(
            fs.Dielectric(
                self.materials[m].thickness,
                self.materials[m].er,
                self.materials[m].df[case],
            )
            for m in lt.below
        )
        above = [
            fs.Dielectric(
                self.materials[m].thickness,
                self.materials[m].er,
                self.materials[m].df[case],
            )
            for m in lt.above
        ]
        if above and lt.embed:
            above[0] = replace(above[0], thickness=above[0].thickness + lt.copper)
        return fs.Line(
            lt.kind,
            width,
            lt.copper,
            below,
            tuple(above),
            gap=gap,
            mask=self.mask if lt.kind == "microstrip" else None,
        )


@dataclass(frozen=True)
class Extra:
    name: str
    db: tuple[float, ...]  # one value per budget point
    source: str


@dataclass(frozen=True)
class Channel:
    name: str
    z: float
    pair: bool
    gap: float | None  # m
    budgets: tuple[tuple[float, float], ...]  # (Hz, dB)
    budget_source: str
    length: tuple[float, float] | None  # m: shortest and longest, unrouted
    length_source: str
    segments: tuple[tuple[str, float], ...]  # routed: (line type, m)
    vias: int
    extras: tuple[Extra, ...]
    lines: tuple[str, ...]  # line types to evaluate (unrouted)
    reference: (
        tuple[float, float, str] | None
    )  # the budget's own trace loss: (Hz, dB per inch, source)
    note: str = ""


def load(path: str | Path) -> tuple[Stack, list[Channel]]:
    """Read a channels.toml."""
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(
            f"{path} not found: cs sim channel needs the stack-up and the channels there"
        )
    raw = tomllib.loads(path.read_text())
    s = raw["stack"]
    materials = {
        name: Material(
            name,
            m["thickness_um"] * 1e-6,
            m["er"],
            _three(m["df"]),
            m.get("source", ""),
        )
        for name, m in s["dielectric"].items()
    }
    lines = {}
    for name, ln in s["line"].items():
        for m in (*ln["below"], *ln.get("above", [])):
            if m not in materials:
                raise ValueError(
                    f"{path}: line {name} names dielectric {m!r}, which [stack.dielectric] does not have"
                )
        lines[name] = LineType(
            name,
            ln["kind"],
            tuple(ln["below"]),
            tuple(ln.get("above", ())),
            ln["copper_um"] * 1e-6,
            ln.get("layers", ""),
            ln.get("embed", True),
        )
    mask = None
    if "mask" in s:
        mk = s["mask"]
        mask = fs.Mask(
            mk["on_laminate_um"] * 1e-6,
            mk["on_copper_um"] * 1e-6,
            mk.get("er", 3.8),
            mk.get("df", 0.03),
        )
    stack = Stack(
        s["name"], s.get("source", ""), s.get("estimate", ""), materials, lines, tuple(x * 1e-6 for x in _three(s["roughness_um"])), s.get("roughness_source", ""), mask,
        s.get("min_width_mm", 0.09) * 1e-3, s.get("min_gap_mm", 0.09) * 1e-3, {float(k): float(v) for k, v in s.get("via_db", {}).items()},
    )  # fmt: skip
    channels = []
    for c in raw.get("channel", []):
        budgets = tuple((float(f) * 1e9, float(db)) for f, db in c["budget"])
        extras = tuple(
            Extra(e["name"], _per_point(e["db"], len(budgets)), e.get("source", ""))
            for e in c.get("extra", [])
        )
        length = tuple(x * 1e-3 for x in c["length_mm"]) if "length_mm" in c else None
        segments = tuple((kind, mm * 1e-3) for kind, mm in c.get("segments", []))
        for kind in (*c.get("lines", []), *(k for k, _mm in segments)):
            if kind not in lines:
                raise ValueError(
                    f"{path}: channel {c['name']!r} names line type {kind!r}, which [stack.line] does not have"
                )
        if length is None and not segments:
            raise ValueError(
                f"{path}: channel {c['name']!r} needs length_mm or segments"
            )
        ref = c.get("reference")
        channels.append(
            Channel(
                c["name"], float(c["z"]), bool(c.get("pair", True)), c["gap_mm"] * 1e-3 if c.get("pair", True) else None, budgets, c.get("budget_source", ""),
                (length[0], length[-1]) if length else None, c.get("length_source", ""), segments, int(c.get("vias", 0)), extras, tuple(c.get("lines", lines)),
                (ref["ghz"] * 1e9, ref["db_per_inch"], ref.get("source", "")) if ref else None, c.get("note", ""),
            )
        )  # fmt: skip
    return stack, channels


def _three(x: Any) -> tuple[float, float, float]:
    if isinstance(x, (int, float)):
        return (float(x),) * 3
    if len(x) != 3:
        raise ValueError(f"expected one value or [low, expected, high], got {x!r}")
    return tuple(float(v) for v in x)  # type: ignore[return-value]


def _per_point(x: Any, n: int) -> tuple[float, ...]:
    if isinstance(x, (int, float)):
        return (float(x),) * n
    if len(x) != n:
        raise ValueError(f"extra loss {x!r}: one value, or one per budget point ({n})")
    return tuple(float(v) for v in x)


class Solver:
    """Widths and losses of the lines of one stack, each cross-section solved once."""

    def __init__(self, stack: Stack):
        self.stack = stack
        self._solve = lru_cache(maxsize=None)(self._solve_uncached)

    def _solve_uncached(
        self, kind: str, z: float, gap: float | None
    ) -> tuple[float, tuple[fs.Solution, fs.Solution, fs.Solution]]:
        fitted = fs.width_for(
            self.stack.line(kind, 150e-6, gap, 1), z, lo=40e-6, hi=1.2e-3, tol=0.1
        )
        return fitted.width, tuple(fs.solve(self.stack.line(kind, fitted.width, gap, case)) for case in range(3))  # type: ignore[return-value]

    def width(self, kind: str, z: float, gap: float | None) -> float:
        """Trace width (rectangular cross-section) for an impedance on a line type."""
        return self._solve(kind, z, gap)[0]

    def solution(
        self, kind: str, z: float, gap: float | None, case: int = 1
    ) -> fs.Solution:
        return self._solve(kind, z, gap)[1][case]

    def db_per_m(
        self, kind: str, z: float, gap: float | None, f_hz: float
    ) -> tuple[float, float, float]:
        """Loss in dB per metre at f_hz for the low, expected and high case."""
        return tuple(sum(sol.loss(f_hz, self.stack.roughness[case])) for case, sol in enumerate(self._solve(kind, z, gap)[1]))  # type: ignore[return-value]


def evaluate(
    stack: Stack, channel: Channel, solver: Solver | None = None
) -> list[Result]:
    """The rows of one channel."""
    solver = solver or Solver(stack)
    out: list[Result] = []
    what = f"{channel.z:g} Ohm {'pair' if channel.pair else 'single'}"
    routed = bool(channel.segments)
    variants: list[tuple[str, list[tuple[str, float]]]]
    if routed:
        variants = [("as routed", list(channel.segments))]
    else:
        assert channel.length is not None
        variants = [
            (f"all on {kind}", [(kind, channel.length[1])]) for kind in channel.lines
        ]
    for kind in dict.fromkeys(k for _label, segs in variants for k, _m in segs):
        lt = stack.lines[kind]
        width = solver.width(kind, channel.z, channel.gap)
        sol = solver.solution(kind, channel.z, channel.gap)
        geometry = f"{width * 1e3:.3f} mm wide" + (
            f", {channel.gap * 1e3:.3f} mm gap" if channel.gap else ""
        )
        thin = width < stack.min_width or (
            channel.gap is not None and channel.gap < stack.min_gap
        )
        out.append(Result(GROUP, f"{channel.name}: {what} on {kind} ({lt.layers})", WARN if thin else INFO, f"{geometry}; delay {sol.delay * 1e9:.2f} ps/mm", f"width and gap >= {stack.min_width * 1e3:.2f} mm" if thin else "",
                          stack.source if thin else "", "Width of the rectangle the field solver uses: the mean of base and top of the etched trace. The fabricator sets its own width when impedance control is ordered.", MARGIN if thin else ""))  # fmt: skip
        for f_hz, _db in channel.budgets:
            lo, mid, hi = (
                x * MM_PER_INCH * 1e-3
                for x in solver.db_per_m(kind, channel.z, channel.gap, f_hz)
            )
            note = ""
            if channel.reference and abs(channel.reference[0] - f_hz) < 1e6:
                _f, ref, src = channel.reference
                note = f"The budget's own lengths assume {ref:g} dB/inch ({src}): this estimate is {mid / ref:.2f} times that (expected case, {hi / ref:.2f} times in the high case); a length limit derived from it scales by the inverse."
            out.append(
                Result(
                    GROUP,
                    f"{channel.name}: trace loss on {kind} at {f_hz / 1e9:g} GHz",
                    INFO,
                    f"{lo:.2f} / {mid:.2f} / {hi:.2f} dB/inch (low / expected / high)",
                    "",
                    "",
                    note,
                )
            )
    for label, segs in variants:
        for k, (f_hz, budget) in enumerate(channel.budgets):
            trace = [0.0, 0.0, 0.0]
            per_m = [0.0, 0.0, 0.0]
            for kind, metres in segs:
                for case, db in enumerate(
                    solver.db_per_m(kind, channel.z, channel.gap, f_hz)
                ):
                    trace[case] += db * metres
                    per_m[case] += db * metres / sum(m for _k, m in segs)
            fixed = sum(e.db[k] for e in channel.extras)
            via = channel.vias * stack.via_db.get(f_hz / 1e9, 0.0)
            total = [t + fixed + via for t in trace]
            status = (
                PASS if total[2] <= budget else (WARN if total[1] <= budget else FAIL)
            )
            length = sum(m for _k, m in segs)
            room = [
                (budget - fixed - via) / p if p > 0 else float("inf") for p in per_m
            ]
            parts = (
                [f"trace {trace[1]:.2f} dB over {length * 1e3:.0f} mm"]
                + [f"{e.name} {e.db[k]:.2f} dB" for e in channel.extras]
                + ([f"{channel.vias} vias {via:.2f} dB"] if via else [])
            )
            value = f"{total[1]:.2f} dB expected, {total[0]:.2f} to {total[2]:.2f} dB ({'; '.join(parts)}); margin {budget - total[1]:.2f} dB expected, {budget - total[2]:.2f} dB in the high case"
            note = f"Budget used up at {room[1] * 1e3:.0f} mm of trace (expected case), {room[2] * 1e3:.0f} mm (high case)."
            if not routed:
                assert channel.length is not None
                note += f" Lengths: {channel.length[0] * 1e3:.0f} to {channel.length[1] * 1e3:.0f} mm, {channel.length_source}; the longest is used."
            if channel.vias and not via:
                note += f" {channel.vias} vias in the path, their loss is not given ([stack] via_db)."
            if channel.note:
                note += " " + channel.note
            out.append(Result(GROUP, f"{channel.name}: loss at {f_hz / 1e9:g} GHz, {label}", status, value, f"<= {budget:g} dB", channel.budget_source, note,
                              "" if status == PASS else (MARGIN if status == WARN else STOPS),
                              "" if status == PASS else "shorter route, a lower-loss laminate, or a retimer; settle after routing with the fabricator's loss figure", None))  # fmt: skip
    return out


def run(design_dir: str | Path) -> Report:
    """All channels of a design: the report of ``cs sim channel``."""
    design_dir = Path(design_dir)
    stack, channels = load(design_dir / "sim" / "channels.toml")
    try:
        title = board_config.load(design_dir).title
    except (
        Exception
    ):  # noqa: BLE001 - the title is decoration; channels.toml is all this command needs
        title = ""
    report = Report((title + " - " if title else "") + "channel loss estimates")
    df = "; ".join(
        f"{m.name} {m.thickness * 1e6:.1f} um, er {m.er:g}, tan delta {m.df[0]:g} / {m.df[1]:g} / {m.df[2]:g}"
        for m in stack.materials.values()
    )
    report.add(
        Result(GROUP, f"stack-up {stack.name}", INFO, df, "", stack.source, stack.estimate),
        Result(GROUP, "copper roughness (RMS)", INFO, " / ".join(f"{r * 1e6:g} um" for r in stack.roughness) + " (low / expected / high)", "", stack.roughness_source,
               "Hammerstad-Jensen factor on the conductor loss; it saturates at twice the smooth loss."),
        Result(GROUP, "scope", INFO, "estimate: trace loss from a 2D field solver times length, plus the parts named per channel", "", "",
               "Not in it: vias and via stubs, connectors and pads unless listed, reflections, crosstalk, glass-weave skew, moisture, the fabricator's impedance tolerance (typically +/-10 %). "
               "PASS: inside the budget with the high loss set; WARN: with the expected set only; FAIL: over the budget with the expected set."),
    )  # fmt: skip
    solver = Solver(stack)
    for channel in channels:
        report.extend(evaluate(stack, channel, solver))
    return report


__all__ = [
    "Channel",
    "Extra",
    "LineType",
    "Material",
    "Solver",
    "Stack",
    "evaluate",
    "load",
    "run",
]
