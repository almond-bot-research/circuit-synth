"""Run ngspice in batch mode and read its results.

ngspice is used as an external program (``ngspice -b``): no Python binding
is needed, a deck that fails can be rerun by hand from the file left in the
work directory, and a crash of the simulator cannot take the caller down.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np


class SpiceError(RuntimeError):
    """ngspice is missing, failed, or produced no data."""


def find_ngspice() -> str:
    """Path of the ngspice executable, or an error that says how to get it."""
    exe = os.environ.get("NGSPICE") or shutil.which("ngspice")
    if not exe:
        raise SpiceError(
            "ngspice not found; install it (Debian/Ubuntu: sudo apt-get install -y ngspice) or set NGSPICE to the executable"
        )
    return exe


@dataclass
class Plot:
    """One analysis of a raw file: a sweep variable and the saved vectors."""

    name: str  # "Transient Analysis", "AC Analysis", "Operating Point", ...
    x: np.ndarray  # time, frequency or the swept source
    vectors: dict[str, np.ndarray] = field(
        default_factory=dict
    )  # lower-case name -> data

    def __contains__(self, name: str) -> bool:
        return self._key(name) in self.vectors

    @staticmethod
    def _key(name: str) -> str:
        name = name.lower()
        if name.startswith("@"):
            return f"i({name})"  # a device quantity saved as @m1[id] comes back as i(@m1[id])
        if name in ("time", "frequency") or "(" in name or "#" in name:
            return name
        return f"v({name})"

    def __getitem__(self, name: str) -> np.ndarray:
        """A vector by name.  A bare node name means its voltage: ``plot["v12"]``."""
        key = self._key(name)
        if key not in self.vectors:
            alt = name.lower()
            if alt in self.vectors:
                return self.vectors[alt]
            raise KeyError(
                f"no vector {name!r} in plot {self.name!r}; saved: {sorted(self.vectors)[:40]}"
            )
        return self.vectors[key]

    def names(self) -> list[str]:
        return sorted(self.vectors)


def read_raw(path: str | Path) -> list[Plot]:
    """Read every plot of a binary ngspice raw file."""
    data = Path(path).read_bytes()
    plots: list[Plot] = []
    pos = 0
    while pos < len(data):
        header: dict[str, str] = {}
        names: list[str] = []
        in_vars = False
        while True:
            end = data.find(b"\n", pos)
            if end < 0:
                return plots
            line = data[pos:end].decode("utf-8", "replace")
            pos = end + 1
            if line.startswith("Binary:"):
                break
            if line.startswith("Values:"):
                raise SpiceError(
                    "ASCII raw files are not supported; run without 'set filetype=ascii'"
                )
            if line.startswith("Variables:"):
                in_vars = True
                continue
            if in_vars and line.startswith("\t"):
                parts = line.split()
                names.append(parts[1].lower())
                continue
            key, _, value = line.partition(":")
            header[key.strip()] = value.strip()
        n_vars = int(header["No. Variables"])
        n_points = int(header["No. Points"])
        is_complex = "complex" in header.get("Flags", "")
        width = 16 if is_complex else 8
        count = n_vars * n_points
        raw = np.frombuffer(
            data,
            dtype=np.complex128 if is_complex else np.float64,
            count=count,
            offset=pos,
        )
        pos += count * width
        table = raw.reshape(n_points, n_vars)
        x = np.real(table[:, 0]).copy()
        vectors = {name: table[:, i].copy() for i, name in enumerate(names)}
        plots.append(Plot(header.get("Plotname", ""), x, vectors))
    return plots


@dataclass
class Run:
    """Outcome of one ngspice run."""

    plots: list[Plot]
    log: str
    workdir: Path
    seconds: float = 0.0
    attempts: int = (
        1  # 2 or more: ngspice gave up and the run was repeated with a smaller step
    )

    def plot(self, kind: str = "tran") -> Plot:
        """The (last) plot of a kind: "tran", "ac", "op" or "dc"."""
        want = {
            "tran": "transient",
            "ac": "ac analysis",
            "op": "operating point",
            "dc": "dc transfer",
        }[kind]
        for plot in reversed(self.plots):
            if want in plot.name.lower():
                return plot
        raise SpiceError(
            f"no {kind} analysis in the results ({[p.name for p in self.plots]})"
        )


_TROUBLE = (
    "error",
    "too small",
    "singular",
    "aborted",
    "unknown",
    "no such",
    "undefined",
    "unrecognized",
    "fatal",
    "not found",
    "cannot",
)


def _reason(log: str) -> str:
    """The lines of an ngspice log that say what went wrong (its last lines when none stand out)."""
    lines = [line.strip() for line in log.splitlines() if line.strip()]
    hits = [line for line in lines if any(word in line.lower() for word in _TROUBLE)]
    picked = hits[:4] if hits else lines[-4:]
    return " | ".join(line[:200] for line in picked) or "no message"


_SUFFIX = {
    "t": 1e12,
    "g": 1e9,
    "meg": 1e6,
    "k": 1e3,
    "m": 1e-3,
    "u": 1e-6,
    "n": 1e-9,
    "p": 1e-12,
    "f": 1e-15,
}
_NUMBER = re.compile(
    r"^([+-]?(?:\d+\.?\d*|\.\d+)(?:e[+-]?\d+)?)(meg|[tgkmunpf])?[a-z]*$", re.IGNORECASE
)


def spice_number(text: str) -> float:
    """A number as SPICE writes it: ``100u``, ``1e-6``, ``2.2meg``, ``10ms``."""
    match = _NUMBER.match(text.strip())
    if not match:
        raise ValueError(f"not a SPICE number: {text!r}")
    return float(match.group(1)) * _SUFFIX.get((match.group(2) or "").lower(), 1.0)


_TRAN = re.compile(r"^(\.tran\s+)(\S+)", re.MULTILINE | re.IGNORECASE)
_GAVE_UP = ("timestep too small",)


def _smaller_step(deck: str, factor: float) -> str | None:
    """The deck with the step of its ``.tran`` lines scaled; None when it has none that can be scaled."""

    def scaled(match: re.Match[str]) -> str:
        return f"{match.group(1)}{spice_number(match.group(2)) * factor:.6g}"

    try:
        text, count = _TRAN.subn(scaled, deck)
    except ValueError:
        return None
    return text if count else None


def run(
    deck: str,
    workdir: str | Path | None = None,
    timeout: float = 1800.0,
    keep: bool = False,
    retries: int = 2,
    step_scale: float = 1.0,
) -> Run:
    """Run a deck and return its plots.

    The deck must not name a raw file itself; the results are written with
    ``-r``.  ``workdir`` keeps the deck, the log and the raw file; without it
    a temporary directory is used and removed unless ``keep`` is set.

    A transient that ngspice gives up on with "Timestep too small" is run
    again, up to ``retries`` times, with the step of ``.tran`` (which is also
    the largest internal step) scaled by 0.8 each time.  Such an abort is
    the simulator failing to get past one switching instant of a behavioural
    model, and whether it happens depends on where the time grid falls; the
    circuit and the tolerances are the same in the repeated run.
    ``Run.attempts`` says how many runs it took.

    ``step_scale`` scales the step of ``.tran`` from the start: the same
    deck on another time grid, to see whether a result depends on the grid.
    """
    if step_scale != 1.0:
        deck = _smaller_step(deck, step_scale) or deck
    attempt, text = 1, deck
    while True:
        try:
            result = _run_once(text, workdir, timeout, keep)
            result.attempts = attempt
            return result
        except SpiceError as exc:
            again = (
                _smaller_step(deck, 0.8**attempt)
                if attempt <= retries
                and any(word in str(exc).lower() for word in _GAVE_UP)
                else None
            )
            if again is None:
                raise
            attempt, text = attempt + 1, again


def _run_once(deck: str, workdir: str | Path | None, timeout: float, keep: bool) -> Run:
    """One ngspice run of a deck."""
    import time

    exe = find_ngspice()
    temp = None
    if workdir is None:
        temp = tempfile.mkdtemp(prefix="cs_spice_")
        work = Path(temp)
    else:
        work = Path(workdir)
        work.mkdir(parents=True, exist_ok=True)
    deck_path = work / "deck.cir"
    raw_path = work / "out.raw"
    log_path = work / "ngspice.log"
    deck_path.write_text(deck)
    if raw_path.exists():
        raw_path.unlink()
    start = time.monotonic()
    try:
        proc = subprocess.run(
            [exe, "-b", "-r", str(raw_path), "-o", str(log_path), str(deck_path)],
            cwd=work,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        raise SpiceError(
            f"ngspice ran longer than {timeout:.0f} s; deck kept in {work}"
        ) from exc
    seconds = time.monotonic() - start
    log = log_path.read_text(errors="replace") if log_path.exists() else ""
    log += proc.stdout + proc.stderr
    try:
        if not raw_path.exists() or raw_path.stat().st_size == 0:
            raise SpiceError(
                f"ngspice produced no data (exit {proc.returncode}): {_reason(log)}; deck in {work}"
            )
        plots = read_raw(raw_path)
        if not plots or any(len(p.x) == 0 for p in plots):
            raise SpiceError(
                f"ngspice produced an empty analysis: {_reason(log)}; deck in {work}"
            )
        if (
            "simulation(s) aborted" in log
            or "Timestep too small" in log
            or "timestep too small" in log
        ):
            raise SpiceError(
                f"ngspice aborted the analysis: {_reason(log)}; deck in {work}"
            )
    except SpiceError:
        raise  # the work directory stays, so the deck can be rerun by hand
    if temp and not keep:
        shutil.rmtree(temp, ignore_errors=True)
    return Run(plots, log, work, seconds)
