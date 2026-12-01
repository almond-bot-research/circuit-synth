"""Analogue testbenches: the scenario from the design, the circuit from the netlist.

A design keeps its testbenches in ``sim/tb_*.py``.  Each is a small function
decorated with :func:`bench`; it names the blocks that take part, adds
sources and loads, runs ngspice and holds measurements against cited limits:

    @bench("inrush", "VIN_PROT soft start", sweep={"vin": [18, 24, 30]}, trust="...")
    def inrush(tb):
        deck = tb.deck()
        deck.include("input_protection.*")
        deck.vsource("in", "VIN", f"PWL(0 0 100u {tb['vin']})")
        run = tb.run(deck, ".tran 10u 30m uic", save=["v(vin_prot)"])
        tb.check("peak inrush current", peak, hi=30, unit="A", source="...")

The function is run once per combination of ``sweep`` values and corner, and
again per Monte Carlo draw (``cs sim analog --mc N``).  The component values
are the netlist's at the run's corner; the function never states one.

Results of all runs of a scenario are gathered per check: the row reports
the worst run, the range over all runs, and which runs failed.
"""

from __future__ import annotations

import importlib.util
import itertools
import random
import re
import shutil
import sys
import tempfile
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterable

from .analysis import Analysis
from .config import Config
from .netlist import Board
from .results import FAIL, INFO, MARGIN, PASS, SKIP, STATUSES, WARN, Report, Result
from .spice import Corner, Deck, DeckError, Run, SpiceError, monte_carlo
from .spice import run as run_spice
from .spice.corner import HI, LO, MC
from .values import fmt

# The standard corners: everything typical, everything at its low limit, everything at its high limit.
STANDARD_CORNERS = (Corner("typ"), Corner("lo", LO, LO), Corner("hi", HI, HI))

# Time-step factor of the repeat of a run that failed a check (see run_scenarios).
CONFIRM_STEP = 0.4
CONFIRM_RUNS = 3  # repeats after which a check that failed again each time is taken as a real failure


@dataclass
class Scenario:
    """One registered testbench."""

    name: str
    summary: str
    fn: Callable[["Bench"], None]
    sweep: dict[str, list[Any]] = field(default_factory=dict)
    corners: tuple[Corner, ...] = STANDARD_CORNERS
    mc: bool = True
    trust: str = ""
    file: str = ""

    def variants(self) -> list[dict[str, Any]]:
        if not self.sweep:
            return [{}]
        keys = list(self.sweep)
        return [
            dict(zip(keys, combo))
            for combo in itertools.product(*(self.sweep[k] for k in keys))
        ]


_SCENARIOS: list[Scenario] = []


def bench(
    name: str,
    summary: str,
    *,
    sweep: dict[str, list[Any]] | None = None,
    corners: Iterable[Corner] | None = None,
    mc: bool = True,
    trust: str = "",
) -> Callable[[Callable[["Bench"], None]], Callable[["Bench"], None]]:
    """Register a testbench function.

    ``sweep`` maps a scenario parameter to the values to run (all
    combinations are run); ``corners`` are the tolerance corners (default:
    typical, all-low, all-high); ``trust`` says what the result can and
    cannot show, and is printed with the results.
    """

    def wrap(fn: Callable[["Bench"], None]) -> Callable[["Bench"], None]:
        _SCENARIOS.append(
            Scenario(
                name,
                summary,
                fn,
                dict(sweep or {}),
                tuple(corners) if corners is not None else STANDARD_CORNERS,
                mc,
                trust,
            )
        )
        return fn

    return wrap


class Bench:
    """What a testbench function works with for one run."""

    def __init__(
        self,
        scenario: Scenario,
        board: Board,
        an: Analysis,
        corner: Corner,
        variant: dict[str, Any],
        workdir: Path,
        timeout: float = 1800.0,
        step_scale: float = 1.0,
    ):
        self.scenario = scenario
        self.board = board
        self.an = an
        self.config = an.config
        self.corner = corner
        self.variant = variant
        self.workdir = workdir
        self.timeout = timeout
        self.step_scale = step_scale  # of every transient's step: 1, or CONFIRM_STEP in the repeat of a failed run
        self.transients = 0
        self.confirm = ""  # "passed" / "failed again": this is the repeat of a run that failed a check
        self.rows: list[tuple[Result, float | None]] = (
            []
        )  # (row, margin as a fraction of the limit)
        self.decks = 0
        self.seconds = 0.0
        self.repeats = 0  # simulations that ngspice gave up on and that ran through with a smaller step
        self.cuts: set[tuple[str, str, str]] = set()
        self.used: dict[str, float] = {}

    @property
    def label(self) -> str:
        text = " ".join(f"{k}={v}" for k, v in self.variant.items())
        return f"{text} {self.corner.name}".strip()

    def __getitem__(self, key: str) -> Any:
        """A sweep parameter of this run."""
        return self.variant[key]

    def draw(self, key: str, lo: float, nom: float, hi: float) -> float:
        """A scenario quantity with a spread (an input voltage, a load).

        Nominal at the named corners unless the corner overrides ``tb:<key>``;
        uniform between the limits in a Monte Carlo run.
        """
        how = self.corner.overrides.get(f"tb:{key}")
        if isinstance(how, (int, float)):
            value = float(how)
        elif how == LO:
            value = lo
        elif how == HI:
            value = hi
        elif how is None and self.corner.passives == MC:
            value = random.Random(f"{self.corner.seed}/tb:{key}").uniform(lo, hi)
        else:
            value = nom
        self.used[key] = value
        return value

    # ------------------------------------------------------------ simulation

    def deck(self, title: str = "", bias: dict[str, float] | None = None) -> Deck:
        """A new deck for the board at this run's corner."""
        return Deck(
            self.board,
            self.corner,
            title or f"{self.scenario.name} [{self.label}]",
            bias,
        )

    def run(self, deck: Deck, *analyses: str, save: Iterable[str] = ()) -> Run:
        """Run a deck; the files stay in the run's work directory."""
        self.decks += 1
        work = self.workdir / f"deck{self.decks}"
        self.cuts |= set(deck.cuts)
        self.transients += any(a.strip().lower().startswith(".tran") for a in analyses)
        result = run_spice(
            deck.text(analyses, save),
            work,
            timeout=self.timeout,
            step_scale=self.step_scale,
        )
        self.seconds += result.seconds
        self.repeats += result.attempts > 1
        return result

    # ------------------------------------------------------------ results

    def check(
        self,
        name: str,
        value: float | None,
        lo: float | None = None,
        hi: float | None = None,
        unit: str = "",
        source: str = "",
        note: str = "",
        severity: str = MARGIN,
        fix: str = "",
        scale: float = 1.0,
        warn: bool = False,
    ) -> bool:
        """Hold a measured value against a cited limit.  ``None`` (the event never happened) fails.

        ``warn``: a missed limit is a warning, not a failure - for a limit
        that is the testbench's own reading of a source that gives none, or
        a criterion known to be more severe than the one that decides.
        """
        miss = WARN if warn else FAIL
        limit = (
            f"{fmt(lo * scale, unit)} to {fmt(hi * scale, unit)}"
            if lo is not None and hi is not None
            else (
                f">= {fmt(lo * scale, unit)}"
                if lo is not None
                else f"<= {fmt(hi * scale, unit)}" if hi is not None else ""
            )
        )
        if value is None:
            self.rows.append(
                (
                    Result(
                        self.scenario.name,
                        name,
                        miss,
                        "did not happen in the simulated time",
                        limit,
                        source,
                        note,
                        severity,
                        fix,
                        None,
                        self.label,
                    ),
                    -1.0,
                )
            )
            return False
        ok = (lo is None or value >= lo) and (hi is None or value <= hi)
        margins = []
        if hi is not None:
            margins.append((hi - value) / (abs(hi) or 1.0))
        if lo is not None:
            margins.append((value - lo) / (abs(lo) or 1.0))
        status = INFO if lo is None and hi is None else (PASS if ok else miss)
        row = Result(
            self.scenario.name,
            name,
            status,
            fmt(value * scale, unit),
            limit,
            source,
            note,
            severity if status == miss else "",
            fix if status == miss else "",
            value * scale,
            self.label,
        )
        row._unit = unit  # type: ignore[attr-defined]
        self.rows.append((row, min(margins) if margins else None))
        return ok

    def ok(
        self,
        name: str,
        condition: bool,
        value: str,
        limit: str,
        source: str = "",
        note: str = "",
        severity: str = MARGIN,
        fix: str = "",
    ) -> bool:
        """A yes/no result (a state reached, an order kept)."""
        row = Result(
            self.scenario.name,
            name,
            PASS if condition else FAIL,
            value,
            limit,
            source,
            note,
            "" if condition else severity,
            "" if condition else fix,
            None,
            self.label,
        )
        self.rows.append((row, 0.0 if condition else -1.0))
        return condition

    def info(
        self, name: str, value: str | float | None, unit: str = "", note: str = ""
    ) -> None:
        """A computed value with no limit to hold it against."""
        if value is None:
            row = Result(
                self.scenario.name,
                name,
                INFO,
                "did not happen in the simulated time",
                "",
                "",
                note,
                "",
                "",
                None,
                self.label,
            )
        elif isinstance(value, (int, float)):
            row = Result(
                self.scenario.name,
                name,
                INFO,
                fmt(value, unit),
                "",
                "",
                note,
                "",
                "",
                float(value),
                self.label,
            )
            row._unit = unit  # type: ignore[attr-defined]
        else:
            row = Result(
                self.scenario.name,
                name,
                INFO,
                value,
                "",
                "",
                note,
                "",
                "",
                None,
                self.label,
            )
        self.rows.append((row, None))


# ---------------------------------------------------------------- loading and running


def load_scenarios(design_dir: str | Path) -> list[Scenario]:
    """Import ``sim/tb_*.py`` of a design and return the testbenches they register."""
    sim_dir = Path(design_dir) / "sim"
    del _SCENARIOS[:]
    found: list[Scenario] = []
    for path in sorted(sim_dir.glob("tb_*.py")):
        before = len(_SCENARIOS)
        name = f"_cs_tb_{path.stem}"
        spec = importlib.util.spec_from_file_location(name, path)
        if spec is None or spec.loader is None:
            continue
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        # Running a simulation leaves nothing behind in the design: no __pycache__ next to the testbenches.
        keep, sys.dont_write_bytecode = sys.dont_write_bytecode, True
        try:
            spec.loader.exec_module(module)
        finally:
            sys.dont_write_bytecode = keep
        for scenario in _SCENARIOS[before:]:
            scenario.file = path.name
        found = list(_SCENARIOS)
    return found


def _one(
    scenario: Scenario,
    board: Board,
    an: Analysis,
    corner: Corner,
    variant: dict[str, Any],
    workdir: Path,
    timeout: float,
    step_scale: float = 1.0,
) -> Bench:
    tb = Bench(scenario, board, an, corner, variant, workdir, timeout, step_scale)
    try:
        scenario.fn(tb)
    except (SpiceError, DeckError) as exc:
        first = str(exc).strip().splitlines()
        tb.rows.append(
            (
                Result(
                    scenario.name,
                    "simulation completed",
                    SKIP,
                    f"{type(exc).__name__}: {first[0] if first else ''}",
                    "",
                    "",
                    "\n".join(first[1:][-6:]),
                    "",
                    "",
                    None,
                    tb.label,
                ),
                None,
            )
        )
    except (
        Exception
    ) as exc:  # noqa: BLE001 - a testbench bug must not hide the other results
        tail = traceback.format_exc().strip().splitlines()[-3:]
        tb.rows.append(
            (
                Result(
                    scenario.name,
                    "simulation completed",
                    SKIP,
                    f"testbench error: {type(exc).__name__}: {exc}",
                    "",
                    "",
                    " | ".join(tail),
                    "",
                    "",
                    None,
                    tb.label,
                ),
                None,
            )
        )
    return tb


def _tally(failed: list[str], every: list[str]) -> str:
    """What the failing runs have in common: failing runs out of the runs with each setting.

    A run's label is its sweep settings as ``key=value`` words and then the
    name of its corner; the Monte Carlo draws (``mc1``, ``mc2``, ...) count
    as one corner. ``every`` are the runs that reported the check.
    """

    def words(label: str) -> list[tuple[str, str]]:
        out = []
        for word in label.split():
            if "=" in word:
                out.append((word.split("=")[0], word))
            else:
                mc = re.fullmatch(r"mc\d+", word)
                out.append(("corner", "Monte Carlo" if mc else word))
        return out

    total: dict[str, dict[str, int]] = {}
    bad: dict[str, int] = {}
    for label in every:
        for key, value in words(label):
            group = total.setdefault(key, {})
            group[value] = group.get(value, 0) + 1
    for label in failed:
        for _key, value in words(label):
            bad[value] = bad.get(value, 0) + 1
    return "; ".join(
        ", ".join(f"{value}: {bad.get(value, 0)} of {n}" for value, n in group.items())
        for group in total.values()
    )


def _gather(scenario: Scenario, runs: list[Bench]) -> list[Result]:
    """One row per check name over all runs of a scenario."""
    order: list[str] = []
    by_name: dict[str, list[tuple[Result, float | None]]] = {}
    for tb in runs:
        for row, margin in tb.rows:
            if row.name not in by_name:
                order.append(row.name)
            by_name.setdefault(row.name, []).append((row, margin))
    out: list[Result] = []
    n_runs = len(runs)
    for name in order:
        items = by_name[name]
        rows = [r for r, _m in items]
        status = min((r.status for r in rows), key=STATUSES.index)
        with_margin = [(r, m) for r, m in items if m is not None]
        worst = min(with_margin, key=lambda x: x[1])[0] if with_margin else rows[0]
        nums = [r.num for r in rows if r.num is not None]
        value = worst.value
        if len(rows) > 1:
            if nums and len(nums) == len(rows):
                unit = getattr(worst, "_unit", "")
                value = f"{worst.value} worst ({worst.run}); {fmt(min(nums), unit)} to {fmt(max(nums), unit)} over {len(rows)} runs"
            elif all(r.value == rows[0].value for r in rows):
                value = f"{rows[0].value} in all {len(rows)} runs"
            elif not nums:
                # Outcomes in words: how many runs ended in each, the worse ones first.
                counts: dict[str, list[Result]] = {}
                for r in sorted(rows, key=lambda r: STATUSES.index(r.status)):
                    counts.setdefault(r.value, []).append(r)
                value = "; ".join(
                    f"{text} in {len(group)} of {len(rows)} runs"
                    + (f" (first: {group[0].run})" if len(counts) > 1 else "")
                    for text, group in list(counts.items())[:4]
                )
                if len(counts) > 4:
                    value += f"; and {len(counts) - 4} other outcomes"
            else:
                value = f"{worst.value} ({worst.run}); {len(rows)} runs"
        note = worst.note
        failed = (
            [r.run for r in rows if r.status == status]
            if status in (FAIL, WARN)
            else []
        )
        if failed and len(rows) > 1:
            shown = ", ".join(failed[:8])
            if len(failed) > 8:
                # too many to name: say which settings they share instead
                shown += f" and {len(failed) - 8} more (failing runs by setting: {_tally(failed, [r.run for r in rows])})"
            note = (
                f"{'Failed' if status == FAIL else 'Limit missed'} in {len(failed)} of {len(rows)} runs: {shown}. "
                + note
            )
        if len(rows) < n_runs and name != "simulation completed":
            note = f"Reported by {len(rows)} of {n_runs} runs. " + note
        if name == "simulation completed":
            shown = "; ".join(f"{r.run}: {r.value}" for r in rows[:4])
            out.append(
                Result(
                    scenario.name,
                    f"{len(rows)} of {n_runs} runs did not complete",
                    SKIP,
                    shown,
                    "",
                    "",
                    rows[0].note,
                    "",
                    "",
                )
            )
            continue
        severity = next(
            (r.severity for r in rows if r.status == status and r.severity), ""
        )
        fix = next((r.fix for r in rows if r.status == status and r.fix), "")
        out.append(
            Result(
                scenario.name,
                name,
                status,
                value,
                worst.limit,
                worst.source,
                note,
                severity,
                fix,
                worst.num,
                worst.run,
            )
        )
    return out


def _label(variant: dict[str, Any], corner: Corner) -> str:
    """Name of one run: its sweep values and its corner."""
    label = "_".join(f"{k}{v}" for k, v in variant.items())
    return f"{label}_{corner.name}".replace("__", "_").strip("_")


def _failing(tb: Bench) -> set[str]:
    """Names of the checks a run with a transient failed (nothing else is worth a finer grid)."""
    if not tb.transients:
        return set()
    return {row.name for row, _margin in tb.rows if row.status == FAIL}


def _confirm(done: list[Bench], finer: Callable[[int], Bench], pool: Any) -> int:
    """Repeat failing runs on the finer time grid, in place; returns how many were left alone.

    Which runs are repeated depends only on the results, not on the order
    the threads finish in:

    1. for every failing check, the first CONFIRM_RUNS runs (in plan order)
       that fail it are repeated;
    2. a check that passed in one of those repeats depends on the time grid:
       every other run failing it is repeated as well.

    A run failing only checks that failed again in all their repeats keeps
    its first result: the failure is real, and repeating a scenario that
    fails in every run would only triple its time.
    """
    failing = {k: names for k, tb in enumerate(done) if (names := _failing(tb))}
    sample: set[int] = set()
    for name in sorted({name for names in failing.values() for name in names}):
        sample |= set([k for k in sorted(failing) if name in failing[k]][:CONFIRM_RUNS])
    order = sorted(sample)
    for k, tb in zip(order, list(pool.map(finer, order))):
        done[k] = tb
    shaky = {name for k in order for name in failing[k] - _failing(done[k])}
    rest = sorted(k for k in failing if k not in sample and failing[k] & shaky)
    for k, tb in zip(rest, list(pool.map(finer, rest))):
        done[k] = tb
    return len(failing) - len(order) - len(rest)


def run_scenarios(
    design_dir: str | Path,
    board: Board,
    an: Analysis,
    only: str | None = None,
    mc: int = 0,
    seed: int = 1,
    jobs: int = 4,
    keep: str | Path | None = None,
    corners: bool = True,
    timeout: float = 1800.0,
    progress: Callable[[str], None] | None = None,
    runs: str | None = None,
    confirm: bool = True,
    done: dict[str, list[Result]] | None = None,
    on_scenario: Callable[[str, list[Result]], None] | None = None,
    first: str | None = None,
) -> Report:
    """Run a design's testbenches and gather their results.

    ``only`` selects scenarios whose name contains the text (several texts
    separated by commas: any of them); ``mc`` adds that
    many Monte Carlo draws per scenario (spread over its sweep values);
    ``corners=False`` runs the typical corner only.  ``runs`` keeps, of the
    runs so planned, those whose label (``vin30_loadfull_mc6``) contains the
    text or one of several separated by commas: one run of a large plan can
    be repeated alone, with the same draw.

    ``confirm``: a run with a transient that fails a check is run once more
    with CONFIRM_STEP times the time step, and the finer run's rows are the
    ones reported.  A failure has to survive a change of the time grid to be
    one: a board with a latching loop (a power-good that restarts the
    supplies) has two valid states at an instant, and at an abrupt event the
    solver can land on the wrong one when its step is longer than the
    loop's delays.  A check that fails again in CONFIRM_RUNS repeats is taken
    as a real failure and causes no more repeats in the scenario (see
    ``_confirm``).  The first row of the scenario says how many runs were
    repeated, how many failed again and how many were left alone.

    ``done`` holds the rows of scenarios that an earlier, interrupted call
    finished: they are taken from there and not run again.  ``on_scenario``
    is called with the name and the rows of every scenario as it finishes,
    so that a caller can save them (``cs sim all --out`` does; a long plan
    that is stopped then keeps what it had).  ``first`` names scenarios (as
    ``only`` does) that run before the others, in the order given; the
    report keeps the order of the testbench files.
    """
    wanted = [text for text in (only or "").split(",") if text]
    scenarios = [
        s
        for s in load_scenarios(design_dir)
        if not wanted or any(text in s.name for text in wanted)
    ]
    config: Config | None = an.config
    report = Report((config.title if config else "") + " - analogue simulation")
    if not scenarios:
        report.add(
            Result(
                "analog",
                "testbenches",
                SKIP,
                (
                    f"no testbench matches {only!r}"
                    if only
                    else f"no sim/tb_*.py in {design_dir}"
                ),
            )
        )
        return report
    root = Path(keep) if keep else Path(tempfile.mkdtemp(prefix="cs_analog_"))
    ahead = [text for text in (first or "").split(",") if text]
    order = sorted(
        scenarios,
        key=lambda s: next(
            (i for i, text in enumerate(ahead) if text in s.name), len(ahead)
        ),
    )  # a stable sort: the rest keeps its order
    per: dict[str, list[Result]] = {}
    earlier = dict(done or {})  # "done" is the list of finished runs further down
    for scenario in order:
        if scenario.name in earlier:
            per[scenario.name] = list(earlier[scenario.name])
            if progress:
                progress(f"{scenario.name}: taken from the earlier run")
            continue
        start = time.monotonic()
        plan: list[tuple[Corner, dict[str, Any]]] = []
        variants = scenario.variants()
        for variant in variants:
            for corner in scenario.corners if corners else scenario.corners[:1]:
                plan.append((corner, variant))
        if mc and scenario.mc:
            for i, corner in enumerate(monte_carlo(mc, seed)):
                plan.append((corner, variants[i % len(variants)]))
        numbered = list(enumerate(plan))
        if runs:
            texts = [text for text in runs.split(",") if text]
            numbered = [
                (i, (corner, variant))
                for i, (corner, variant) in numbered
                if any(text in _label(variant, corner) for text in texts)
            ]
            plan = [item for _i, item in numbered]
        if progress:
            progress(f"{scenario.name}: {len(plan)} runs ...")

        def work_of(item: tuple[int, tuple[Corner, dict[str, Any]]]) -> Path:
            i, (corner, variant) = item
            return root / scenario.name / f"{i:03d}_{_label(variant, corner)}"

        def drop_raw(tb: Bench, work: Path) -> None:
            # Raw files are large (megabytes to hundreds of megabytes per run) and the temporary directory is
            # often in memory: unless asked to keep them, a run that simulated gives its raw files up as soon as
            # its checks are made, not when the whole scenario is done.
            if keep is None and not any(row.status == SKIP for row, _m in tb.rows):
                for raw in work.rglob("*.raw"):
                    raw.unlink(missing_ok=True)

        def first(item: tuple[int, tuple[Corner, dict[str, Any]]]) -> Bench:
            _i, (corner, variant) = item
            tb = _one(scenario, board, an, corner, variant, work_of(item), timeout)
            drop_raw(tb, work_of(item))
            return tb

        def finer(k: int) -> Bench:
            item, tb = numbered[k], done[k]
            _i, (corner, variant) = item
            fine = _one(
                scenario,
                board,
                an,
                corner,
                variant,
                work_of(item) / "finer",
                timeout,
                CONFIRM_STEP,
            )
            if any(row.status == SKIP for row, _margin in fine.rows):
                return tb  # the finer run did not simulate: the first result stands
            drop_raw(fine, work_of(item) / "finer")
            fine.confirm = "failed again" if _failing(fine) else "passed"
            fine.repeats += tb.repeats
            fine.seconds += tb.seconds
            return fine

        with ThreadPoolExecutor(max_workers=max(1, jobs)) as pool:
            done = list(pool.map(first, numbered))
            left = _confirm(done, finer, pool) if confirm else 0
        # Raw files are large (megabytes per run): unless asked to keep them, only those of runs that failed to simulate stay.
        if keep is None:
            for item, tb in zip(numbered, done):
                if not any(row.status == SKIP for row, _margin in tb.rows):
                    shutil.rmtree(work_of(item), ignore_errors=True)
        rows = _gather(scenario, done)
        seconds = time.monotonic() - start
        cuts = sorted(
            {f"{ref}.{pin} on {net}" for tb in done for net, ref, pin in tb.cuts}
        )
        scope = scenario.trust or "No statement of scope given by the testbench."
        if cuts:
            shown = ", ".join(cuts[:12]) + (
                f" and {len(cuts) - 12} more" if len(cuts) > 12 else ""
            )
            scope += f" Pins on simulated nets whose parts were left out: {shown}."
        n_mc = sum(1 for corner, _v in plan if corner.passives == MC)
        repeats = sum(tb.repeats for tb in done)
        again = (
            f"; {repeats} simulation(s) repeated with a smaller step after ngspice gave up (timestep too small)"
            if repeats
            else ""
        )
        finer_runs = [tb.confirm for tb in done if tb.confirm]
        if finer_runs:
            again += (
                f"; {len(finer_runs)} run(s) with a failing check repeated with {CONFIRM_STEP:g} times the time step: "
                f"{finer_runs.count('failed again')} failed again, {finer_runs.count('passed')} passed (their first failure came from the time grid)"
            )
        if left:
            again += f"; {left} more run(s) failed only checks that had failed again in {CONFIRM_RUNS} repeats and were not repeated"
        head = Result(
            scenario.name,
            f"{scenario.summary} ({scenario.file})",
            INFO,
            f"{len(plan)} runs ({len(plan) - n_mc} corner, {n_mc} Monte Carlo) in {seconds:.0f} s{again}",
            "",
            "",
            scope,
        )
        per[scenario.name] = [head, *rows]
        if on_scenario:
            on_scenario(scenario.name, per[scenario.name])
        if progress:
            bad = sum(1 for r in rows if r.status == FAIL)
            progress(f"{scenario.name}: done in {seconds:.0f} s, {bad} failing checks")
    for scenario in scenarios:
        report.extend(per[scenario.name])
    if keep is None:
        left = [d for d in root.glob("*/*") if d.is_dir()]
        if left:
            report.add(
                Result(
                    "analog",
                    "decks of the runs that did not complete",
                    INFO,
                    f"{len(left)} under {root}",
                )
            )
        else:
            shutil.rmtree(root, ignore_errors=True)
    return report


__all__ = [
    "Bench",
    "Scenario",
    "bench",
    "load_scenarios",
    "run_scenarios",
    "STANDARD_CORNERS",
    "Corner",
    "WARN",
]
