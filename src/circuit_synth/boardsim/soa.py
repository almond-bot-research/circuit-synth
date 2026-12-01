"""Safe operating area: a simulated drain voltage and current against a MOSFET's SOA diagram.

A transistor that limits inrush or closes onto a charged bus works in its
linear region for a while: voltage across it and current through it at the
same time.  Its data sheet draws how much current it survives at each
drain-source voltage for single rectangular pulses of a few lengths and for
DC, at a case temperature of 25 degC.  That diagram, as points in the
part's model (``ratings["soa"]``), is what a simulated waveform is held
against here.

A simulated event is not a rectangle: a switch that closes onto a
discharged bus takes a burst of a few microseconds at a kilowatt and then
ramps the rest for a tenth of a second at a watt.  Three figures are
computed, each as a fraction of the limit (1.0 = on the line):

``pulse``
    The diagram read as a thermal impedance and the waveform superposed on
    it.  A rectangle of length T on the line for T at a voltage V reaches
    the limit, so the diagram gives, for each voltage, how much of the limit
    one watt costs after a time T: Z(T, V) = 1 / (V x I_line(V, T)).  The
    waveform is taken as a row of short rectangles, and each adds
    P x (Z(t - start, V) - Z(t - end, V)) to the stress at a later time t
    (Duhamel's superposition, as for a junction temperature from a
    thermal-impedance curve); the figure is the highest value reached.  It
    is 1.0 for a rectangle on a line, counts a burst of spikes together and
    forgets heat after the time at which the diagram's DC line applies.
    Below the shortest line of the diagram Z is continued with the square
    root of the time.  This is the figure to judge by.

``rect``
    All the energy of the window as one rectangle at the highest power
    (width = energy / peak power), against the line for that width at the
    peak's voltage.  This is the usual hot-swap hand method (it is what
    TI's and ADI's hot-swap design tools do).  Right for one smooth pulse
    (an inrush); far too severe for a spike with a long tail of little
    power, whose energy it counts as if it came at the peak power.

``dc``
    The largest ratio, over the whole waveform, of the current to the DC
    line at that instant's voltage.  Safe without further thought, and far
    too severe for an event that lasts milliseconds.

All are derated linearly from the diagram's 25 degC to the stated case
temperature: (Tj,max - Tc) / (Tj,max - 25 degC).

What this cannot show: a diagram is a typical-part guarantee drawn by the
manufacturer, with no margin stated; where the lines bend down at high
voltage the limit is current crowding inside the die and not the average
temperature, and superposition is then an approximation that follows the
diagram's own voltage dependence and nothing more; repeated events are not
covered.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Sequence

import numpy as np

DC_KEY = "dc"


def _interp_loglog(points: Sequence[tuple[float, float]], x: float) -> float:
    """Log-log interpolation through (x, y) points; the end segments are extended."""
    pts = sorted(points)
    if x <= pts[0][0]:
        return pts[0][
            1
        ]  # below the first voltage the diagram is flat or limited by RDS(on): take the first current
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        if x <= x1:
            if x1 == x0 or y0 <= 0 or y1 <= 0:
                return y1
            k = math.log(y1 / y0) / math.log(x1 / x0)
            return y0 * (x / x0) ** k
    (x0, y0), (x1, y1) = pts[-2], pts[-1]
    k = math.log(y1 / y0) / math.log(x1 / x0)
    return y1 * (x / x1) ** k


def dc_time(ratings: dict[str, Any]) -> float:
    """Pulse length from which the DC line applies: where the thermal impedance reaches its final value."""
    zth = ratings.get("zth_jc")
    if zth:
        final = zth[-1][1]
        for tp, z in zth:
            if z >= 0.98 * final:
                return float(tp)
    return 0.1


def derating(ratings: dict[str, Any], tc: float) -> float:
    """Factor on the diagram's currents at a case temperature other than the diagram's."""
    soa = ratings["soa"]
    tj = float(ratings.get("tj_max", 150.0))
    t0 = float(soa.get("tc", 25.0))
    return max(0.0, (tj - tc) / (tj - t0))


def limit(
    ratings: dict[str, Any], vds: float, tp: float | None, tc: float = 25.0
) -> float:
    """Current the SOA diagram allows at ``vds`` for a single pulse of ``tp`` seconds (None: DC)."""
    soa = ratings["soa"]
    curves = soa["curves"]
    k = derating(ratings, tc)
    dc = _interp_loglog(curves[DC_KEY], vds)
    if tp is None:
        return k * dc
    t_dc = dc_time(ratings)
    times = sorted(t for t in curves if t != DC_KEY)
    pts = [(t, _interp_loglog(curves[t], vds)) for t in times] + [
        (max(t_dc, times[-1] * 1.0001), dc)
    ]
    if tp >= pts[-1][0]:
        return k * dc
    if tp <= pts[0][0]:
        return k * pts[0][1]
    return k * _interp_loglog(pts, tp)


@dataclass
class Stress:
    """Result of :func:`assess`."""

    peak_power: float  # W, highest power in the window
    t_peak: float  # s, when
    v_peak: float  # V across the transistor at the peak
    i_peak: float  # A at the peak
    energy: float  # J in the window
    width: float  # s, energy / peak power
    pulse: float  # highest stress by superposition, as a fraction of the SOA limit
    t_pulse: float  # s, when it is reached
    rect: float  # the window's energy as one rectangle at the peak power, against the line for its width
    dc: float  # largest i / DC limit over the window
    t_dc: float  # s, where that is
    v_dc: float
    i_dc: float
    over_dc: float = 0.0  # s spent above the DC line
    longest: float = 0.0  # s, the longest pulse line the diagram draws

    def text(self) -> str:
        return (
            f"{self.pulse:.2f} of the SOA limit at the worst moment, the waveform superposed on the diagram's pulse lines "
            f"(peak {self.peak_power:.3g} W: {self.i_peak:.3g} A at {self.v_peak:.3g} V; {self.energy:.3g} J in the event); "
            f"as one rectangle of the peak power and all the energy ({self.width * 1e3:.3g} ms): {self.rect:.2f}; "
            f"against the DC line at the worst instant ({self.i_dc:.3g} A at {self.v_dc:.3g} V): {self.dc:.2f}, above it for {self.over_dc * 1e3:.3g} ms"
        )


class _Lines:
    """The diagram's lines as arrays, for many (voltage, time) pairs at once."""

    def __init__(self, ratings: dict[str, Any]):
        curves = ratings["soa"]["curves"]
        times = sorted(t for t in curves if t != DC_KEY)
        self.t_min = times[0]
        self.t_dc = max(dc_time(ratings), times[-1] * 1.0001)
        self.log_t = np.log(np.array([*times, self.t_dc]))
        self.tables = [np.log(np.array(sorted(curves[t]), float)) for t in times] + [
            np.log(np.array(sorted(curves[DC_KEY]), float))
        ]

    def at_voltage(self, v: np.ndarray) -> np.ndarray:
        """log of the allowed current on every line (rows) at each voltage (columns); the ends as in :func:`_interp_loglog`."""
        log_v = np.log(np.maximum(v, 1e-3))
        rows = []
        for table in self.tables:
            x, y = table[:, 0], table[:, 1]
            row = np.interp(log_v, x, y)
            above = log_v > x[-1]
            if above.any() and len(x) > 1:
                row[above] = y[-1] + (y[-1] - y[-2]) / (x[-1] - x[-2]) * (
                    log_v[above] - x[-1]
                )
            rows.append(row)
        return np.stack(rows)

    def cost(self, at_v: np.ndarray, v: np.ndarray, u: np.ndarray) -> np.ndarray:
        """Z(u, V): fraction of the limit that one watt reaches after ``u`` seconds (0 for u <= 0)."""
        n = np.arange(at_v.shape[1])
        log_u = np.log(np.clip(u, self.t_min, self.t_dc))
        k = np.clip(
            np.searchsorted(self.log_t, log_u, side="right") - 1, 0, len(self.log_t) - 2
        )
        w = (log_u - self.log_t[k]) / (self.log_t[k + 1] - self.log_t[k])
        amps = np.exp(at_v[k, n] + w * (at_v[k + 1, n] - at_v[k, n]))
        z = 1.0 / (np.maximum(v, 1e-3) * amps)
        short = u < self.t_min
        z[short] *= np.sqrt(np.maximum(u[short], 0.0) / self.t_min)
        return z


def assess(
    t: np.ndarray,
    vds: np.ndarray,
    amps: np.ndarray,
    ratings: dict[str, Any],
    tc: float = 25.0,
    floor: float = 1e-3,
    points: int = 400,
) -> Stress:
    """Hold a simulated drain-source voltage and drain current against the SOA diagram.

    ``floor`` (W): instants with less power are ignored (a closed switch
    carrying the load current is not a linear-mode stress).  ``points``: the
    stress by superposition is worked out at that many moments, spread
    evenly over the energy of the event.
    """
    t = np.asarray(t, float)
    v = np.maximum(np.asarray(vds, float), 0.0)
    i = np.maximum(np.asarray(amps, float), 0.0)
    p = v * i
    trapz = getattr(np, "trapezoid", None) or np.trapz
    energy = float(trapz(p, t))
    k = int(np.argmax(p))
    peak = float(p[k])
    if peak <= floor or len(t) < 2:
        return Stress(
            peak,
            float(t[k]),
            float(v[k]),
            float(i[k]),
            energy,
            0.0,
            0.0,
            float(t[k]),
            0.0,
            0.0,
            float(t[k]),
            float(v[k]),
            float(i[k]),
        )
    derate = derating(ratings, tc)
    rect = float(i[k]) / max(
        limit(ratings, max(float(v[k]), 1e-3), energy / peak, tc), 1e-12
    )

    # Superposition: the waveform as rectangles between its samples, at the mean power and voltage of each.
    lines = _Lines(ratings)
    start, end = t[:-1], t[1:]
    p_mid, v_mid = 0.5 * (p[:-1] + p[1:]), 0.5 * (v[:-1] + v[1:])
    keep = (p_mid > floor) & (end > start)
    start, end, p_mid, v_mid = start[keep], end[keep], p_mid[keep], v_mid[keep]
    stress, t_stress = 0.0, float(t[k])
    if len(start):
        at_v = lines.at_voltage(v_mid)
        done = np.cumsum(p_mid * (end - start))
        marks = np.unique(
            np.searchsorted(
                done, np.linspace(0.0, done[-1], points)[1:], side="left"
            ).clip(0, len(end) - 1)
        )
        for moment in np.unique(np.concatenate([end[marks], [float(t[k])]])):
            before = start < moment
            if not before.any():
                continue
            since_start = moment - start[before]
            since_end = np.maximum(moment - end[before], 0.0)
            part = at_v[:, before]
            value = float(
                np.sum(
                    p_mid[before]
                    * (
                        lines.cost(part, v_mid[before], since_start)
                        - lines.cost(part, v_mid[before], since_end)
                    )
                )
            )
            if value > stress:
                stress, t_stress = value, float(moment)
        stress /= max(derate, 1e-12)

    # Every instant against the DC line.  Below the diagram's first voltage the transistor is limited by RDS(on), not by the SOA.
    lowest = min(x for x, _y in ratings["soa"]["curves"][DC_KEY])
    counted = (p > floor) & (v >= lowest)
    worst, k_dc, over = 0.0, k, 0.0
    if counted.any():
        ratio = np.zeros(len(t))
        ratio[counted] = i[counted] / (
            np.exp(lines.at_voltage(v[counted])[-1]) * max(derate, 1e-12)
        )
        k_dc = int(np.argmax(ratio))
        worst = float(ratio[k_dc])
        above = 0.5 * (ratio[:-1] + ratio[1:]) > 1.0
        over = float(np.sum((t[1:] - t[:-1])[above]))
    longest = max(tp for tp in ratings["soa"]["curves"] if tp != DC_KEY)
    return Stress(
        peak,
        float(t[k]),
        float(v[k]),
        float(i[k]),
        energy,
        energy / peak,
        stress,
        t_stress,
        rect,
        worst,
        float(t[k_dc]),
        float(v[k_dc]),
        float(i[k_dc]),
        over,
        longest,
    )


def report(tb: Any, stress: Stress, what: str, source: str, fix: str = "") -> None:
    """The rows of a testbench for one assessed event: the figure that decides, and the DC line.

    The DC line is the limit for a stress of any length.  An event may exceed
    it for a time the diagram draws a pulse line for; that is the first row.
    Above the DC line for longer than the diagram's longest pulse line, the
    first row rests on an interpolation the data sheet does not draw: then the
    DC line is a warning of its own.  ``tb`` is the
    :class:`~circuit_synth.boardsim.bench.Bench` of the run.
    """
    tb.check(
        f"{what}: against its SOA, the waveform superposed on the diagram's pulse lines",
        stress.pulse,
        hi=1.0,
        source=source,
        note=stress.text(),
        fix=fix,
    )
    if stress.over_dc > stress.longest:
        tb.check(
            f"{what}: above the DC line of its SOA for longer than the diagram's longest pulse line, by a factor",
            stress.dc,
            hi=1.0,
            source=source,
            warn=True,
            note=f"Above the DC line for {stress.over_dc * 1e3:.3g} ms; the diagram's longest pulse line is {stress.longest * 1e3:.3g} ms. "
            "Between that line and DC the row above rests on an interpolation the data sheet does not draw. "
            + stress.text(),
            fix=fix,
        )
    else:
        tb.info(
            f"{what}: time above the DC line of its SOA",
            stress.over_dc,
            "s",
            f"The diagram draws pulse lines up to {stress.longest * 1e3:.3g} ms: within them, the row above decides.",
        )
    tb.info(f"{what}: energy in the transistor", stress.energy, "J")


__all__ = ["Stress", "assess", "dc_time", "derating", "limit", "report"]
