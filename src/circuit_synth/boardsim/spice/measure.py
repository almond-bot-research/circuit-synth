"""Measurements on simulation results: crossings, extremes, averages, loop margins.

All functions take a :class:`~.runner.Plot`.  Times are seconds, a vector is
named as in the raw file (a bare node name means its voltage).  Crossing
times are interpolated linearly between the two samples around the level.
"""

from __future__ import annotations

import numpy as np

from .runner import Plot


def _window(plot: Plot, t0: float | None, t1: float | None) -> np.ndarray:
    x = plot.x
    lo = x[0] if t0 is None else t0
    hi = x[-1] if t1 is None else t1
    return (x >= lo) & (x <= hi)


def vec(plot: Plot, name: str | np.ndarray) -> np.ndarray:
    """A real vector by name; an array is passed through (for computed quantities)."""
    return np.real(plot[name]) if isinstance(name, str) else np.asarray(name)


def at(plot: Plot, name: str | np.ndarray, t: float) -> float:
    """Value at time ``t``."""
    return float(np.interp(t, plot.x, vec(plot, name)))


def vmax(
    plot: Plot, name: str | np.ndarray, t0: float | None = None, t1: float | None = None
) -> float:
    return float(np.max(vec(plot, name)[_window(plot, t0, t1)]))


def vmin(
    plot: Plot, name: str | np.ndarray, t0: float | None = None, t1: float | None = None
) -> float:
    return float(np.min(vec(plot, name)[_window(plot, t0, t1)]))


def t_of_max(
    plot: Plot, name: str | np.ndarray, t0: float | None = None, t1: float | None = None
) -> float:
    w = _window(plot, t0, t1)
    return float(plot.x[w][np.argmax(vec(plot, name)[w])])


def crossings(
    plot: Plot,
    name: str | np.ndarray,
    level: float,
    rising: bool | None = True,
    after: float = 0.0,
) -> list[float]:
    """Times at which a vector crosses ``level`` (rising, falling, or both with ``None``)."""
    y = vec(plot, name) - level
    x = plot.x
    out: list[float] = []
    sign = np.sign(y)
    for i in np.nonzero(sign[1:] != sign[:-1])[0]:
        y0, y1 = y[i], y[i + 1]
        if y0 == y1:
            continue
        up = y1 > y0
        if rising is not None and up != rising:
            continue
        t = float(x[i] - y0 * (x[i + 1] - x[i]) / (y1 - y0))
        if t >= after:
            out.append(t)
    return out


def cross(
    plot: Plot,
    name: str | np.ndarray,
    level: float,
    rising: bool | None = True,
    after: float = 0.0,
    n: int = 1,
) -> float | None:
    """Time of the n-th crossing of ``level`` after ``after``; None when there is none."""
    times = crossings(plot, name, level, rising, after)
    return times[n - 1] if len(times) >= n else None


def last_cross(
    plot: Plot, name: str | np.ndarray, level: float, rising: bool | None = True
) -> float | None:
    times = crossings(plot, name, level, rising)
    return times[-1] if times else None


def average(
    plot: Plot, name: str | np.ndarray, t0: float | None = None, t1: float | None = None
) -> float:
    """Time-weighted mean."""
    w = _window(plot, t0, t1)
    x, y = plot.x[w], vec(plot, name)[w]
    if len(x) < 2 or x[-1] == x[0]:
        return float(y[-1]) if len(y) else float("nan")
    return float(np.trapezoid(y, x) / (x[-1] - x[0]))


def integral(
    plot: Plot, name: str | np.ndarray, t0: float | None = None, t1: float | None = None
) -> float:
    w = _window(plot, t0, t1)
    return float(np.trapezoid(vec(plot, name)[w], plot.x[w]))


def rms(
    plot: Plot, name: str | np.ndarray, t0: float | None = None, t1: float | None = None
) -> float:
    w = _window(plot, t0, t1)
    x, y = plot.x[w], vec(plot, name)[w]
    return float(np.sqrt(np.trapezoid(y * y, x) / (x[-1] - x[0])))


def ripple(
    plot: Plot, name: str | np.ndarray, t0: float | None = None, t1: float | None = None
) -> float:
    """Peak-to-peak value in a window."""
    return vmax(plot, name, t0, t1) - vmin(plot, name, t0, t1)


def settled(
    plot: Plot, name: str | np.ndarray, final: float, band: float, after: float = 0.0
) -> float | None:
    """Time after which the vector stays within ``final +/- band``; None when it never does."""
    x, y = plot.x, vec(plot, name)
    outside = np.nonzero((np.abs(y - final) > band) & (x >= after))[0]
    if len(outside) == 0:
        return after
    if outside[-1] + 1 >= len(x):
        return None
    return float(x[outside[-1] + 1])


def heading_for(plot: Plot, name: str | np.ndarray, t0: float, t1: float) -> float:
    """The level a slow exponential approach is heading for, from the window ``t0..t1``.

    For a node that is still creeping when the run ends (a leakage current
    filling a large capacitor): three samples of ``a + b exp(-t/tau)`` at equal
    spacing give ``a`` without knowing ``tau``.  Returns the last value when
    the vector has settled, runs straight (a ramp has no limit) or speeds up.
    """
    y0, y1, y2 = (at(plot, name, t) for t in (t0, 0.5 * (t0 + t1), t1))
    first, second = y1 - y0, y2 - y1
    if abs(second) < 1e-12 or abs(second) >= 0.98 * abs(first) or first * second < 0:
        return y2
    return y2 + second * second / (first - second)


def monotonic(
    plot: Plot,
    name: str | np.ndarray,
    t0: float,
    t1: float,
    slack: float = 0.0,
    rising: bool = True,
) -> float:
    """Largest step against the direction of a ramp in a window (0 when monotonic)."""
    w = _window(plot, t0, t1)
    y = vec(plot, name)[w]
    if len(y) < 2:
        return 0.0
    if rising:
        back = np.maximum.accumulate(y) - y
    else:
        back = y - np.minimum.accumulate(y)
    worst = float(np.max(back))
    return worst if worst > slack else 0.0


def resample(plot: Plot, name: str | np.ndarray, t: np.ndarray) -> np.ndarray:
    return np.interp(t, plot.x, vec(plot, name))


# ---------------------------------------------------------------- loop gain


def margins(freq: np.ndarray, loop: np.ndarray) -> dict[str, float | None]:
    """Crossover frequency, phase margin and gain margin of a loop gain T(f).

    ``loop`` is the complex loop gain with negative feedback written as
    T = -(returned / injected), so that the phase margin is the phase of T
    at |T| = 1 plus 180 degrees, unwrapped from low frequency.
    """
    mag = 20 * np.log10(np.abs(loop))
    phase = np.degrees(np.unwrap(np.angle(loop)))
    # Low-frequency phase of a negative-feedback loop written this way is near 0 (or -90 with an integrator).
    while phase[0] > 90:
        phase -= 360
    while phase[0] < -270:
        phase += 360
    out: dict[str, float | None] = {
        "fc": None,
        "pm": None,
        "gm": None,
        "f180": None,
        "dc_gain_db": float(mag[0]),
    }
    idx = np.nonzero((mag[:-1] > 0) & (mag[1:] <= 0))[0]
    if len(idx):
        i = int(idx[0])
        frac = mag[i] / (mag[i] - mag[i + 1])
        lf = np.log10(freq[i]) + frac * (np.log10(freq[i + 1]) - np.log10(freq[i]))
        out["fc"] = float(10**lf)
        out["pm"] = float(180 + phase[i] + frac * (phase[i + 1] - phase[i]))
    idx = np.nonzero((phase[:-1] > -180) & (phase[1:] <= -180))[0]
    if len(idx):
        i = int(idx[0])
        frac = (phase[i] + 180) / (phase[i] - phase[i + 1])
        lf = np.log10(freq[i]) + frac * (np.log10(freq[i + 1]) - np.log10(freq[i]))
        out["f180"] = float(10**lf)
        out["gm"] = float(-(mag[i] + frac * (mag[i + 1] - mag[i])))
    return out
