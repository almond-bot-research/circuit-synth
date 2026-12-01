"""2D quasi-static field solver for printed-circuit-board transmission lines.

Estimates characteristic impedance, effective permittivity, delay and loss
per unit length of a single trace or of an edge-coupled differential pair
from the stack-up, before the board is routed::

    pair = Line("microstrip", 0.14e-3, 40.6e-6, (Dielectric(0.1164e-3, 4.16, 0.02),), gap=0.13e-3, mask=Mask(25e-6, 15e-6))
    s = solve(pair)
    s.z_diff, s.z_even, s.er_eff, s.loss_db_per_inch(4e9)
    width_for(pair, 90.0).width

Cross-sections
--------------
``"microstrip"``: reference plane, the dielectric layers of ``below``, the
trace(s) on top of them, optionally a solder mask, air.  The mask is
``on_laminate`` thick over the laminate and ``on_copper`` thick over the top
and the side walls of the trace, with square corners.  The open space ends at
a grounded box whose walls are 40 sqrt(H (H + W)) away from the trace, H being
the height of the top of the trace over the plane and W the overall width of
the trace or pair.

``"stripline"``: reference planes below and above.  The trace sits on top of
the ``below`` stack; the ``above`` stack is measured from there to the upper
plane, so the trace is inside it.  The layers may differ in thickness, er and
tan delta (offset stripline between a core and prepreg).  Grounded side walls
stand five plane separations away from the trace.

A pair is two identical traces ``gap`` apart, edge to edge.

Method
------
The transverse fields of a quasi-TEM wave are static fields.  Laplace's
equation with the permittivity of each region is solved for the potential by
finite differences (five-point scheme, potentials on the grid nodes, one
permittivity per grid cell, sparse direct solution) with the trace at 1 V and
the planes at 0 V.  Only the half x >= 0 is solved: the symmetry plane is a
magnetic wall for a single trace and for the even mode of a pair
(+1 V / +1 V), an electric wall for the odd mode (+1 V / -1 V).  The field
energy gives the capacitance C per unit length.  A second solution with every
dielectric replaced by vacuum gives C_air and the inductance
L = 1 / (c^2 C_air).  Then::

    Z = 1 / (c sqrt(C C_air))    er_eff = C / C_air    delay = sqrt(er_eff) / c

and for a pair z_diff = 2 z_odd and z_common = z_even / 2.  ``z0``,
``er_eff``, ``delay`` and the loss of a pair are those of the odd mode, per
trace; the odd-mode loss is the differential insertion loss per unit length.

Dielectric loss: the conductance per unit length is the electric energy of
each region weighted with its loss tangent,
G = omega sum_i eps0 er_i tan_i integral |E|^2 dA / V^2, taken from the same
potential, and alpha_d = G Z / 2.

Conductor loss: Wheeler's incremental inductance rule, R = (Rs / mu0) dL/dn
with the surface resistance Rs = sqrt(pi f mu0 / sigma).  dL/dn is the change
of the vacuum inductance when every conductor surface recedes: the trace
shrinks on all four sides and each reference plane moves away.  L is
computed for recessions of one and of two grid steps h, and
dL/dn = (4 L(h) - L(2h) - 3 L(0)) / (2h).  The plain difference
(L(h) - L(0)) / h is first order in h and overstates the loss (by 1.7 to
3.1 % at the default grid in the cases below, 0.8 to 1.6 % at half the
step); the combination used is second order and 0.8 to 1.3 % low (0.3 to
0.4 % at half the step).  alpha_c = R / (2 Z).  R covers the trace and the
planes.  A surface roughness ``rq`` (RMS, metres) multiplies Rs by the
Hammerstad-Jensen factor 1 + (2 / pi) atan(1.4 (rq / skin depth)^2).

The rule needs a skin depth that is small against the copper thickness.  At
low frequency it gives less than the DC resistance of the trace, so
``resistance`` returns max(R_dc, R_rule) with R_dc = 1 / (sigma w t).  The two
are equal at ``skin_crossover()``: 27 MHz for a 7 mil wide, 0.6 mil thick inner
trace, 4.5 MHz for a 1.6 mil thick outer trace; the skin depth is then 0.6 to
0.85 times the thickness for such traces (less for a trace that is not much
wider than thick).  Around that frequency the result is an estimate only.
For orientation, a plane slab carrying the current on one face has a
resistance 9 % above this maximum where the two meet and 8 % below it at a
thickness of 1.5 skin depths; beyond 3 skin depths the difference is under
1 %.

Grid
----
The grid is rectilinear and fitted to the cross-section: every conductor
edge, plane, dielectric interface and receded surface is a grid line, so no
dimension is rounded to the grid and the results vary smoothly with every
dimension (``width_for`` relies on that).  Within eight steps of the trace
edges the step is ``grid`` (each stretch between two fitted lines is divided
into equal steps not larger than ``grid``); farther away every step is 1.1
times its neighbour.  That stretching is what makes far walls and a step of
a few micrometres affordable together: 6000 to 13 000 unknowns and 0.05 to
0.2 s for the cross-sections of the JLC cross-check below, up to 26 000
unknowns and 0.5 s for the thin and the wide traces of the other tests.  With
the same step everywhere
(``solve_with(line, Mesh(growth=1.0))``) a microstrip takes 71 000 unknowns
with the walls 14 times nearer than the default, which takes 8700.

The default step is an eighth of the copper thickness, or a fortieth of the
smallest of trace width, gap and distance to the nearer plane if that is
smaller: 1.9 um for 0.6 mil copper, 2.6 to 2.9 um for the 1.6 mil outer
layer of the JLC cross-check below.

Approximations
--------------
* Quasi-static TEM: no dispersion, valid while the cross-section is small
  against the wavelength.  Z is that of the lossless line and loss is added
  as alpha = R / (2 Z) + G Z / 2 (low-loss approximation).
* Rectangular traces (use the mean of base and top width of an etched
  trace), solid reference planes of unlimited width, no neighbouring copper.
* Conductor loss by the incremental inductance rule with the DC resistance as
  a floor, see above.  Roughness is optional and Hammerstad-Jensen only,
  which saturates at twice the smooth loss.
* er and tan delta do not depend on frequency: give the values at the
  frequency of interest.  Dielectrics are isotropic and uniform: no
  glass-weave or resin-content effects, no moisture.

Validation
----------
``tests/boardsim/test_fieldsolver.py``, default grid, deviations as measured:

1. Parallel-plate limit: a microstrip 200 and 1000 times as wide as its
   dielectric is thick is 1.7 % and 0.4 % below eta0 h / (w sqrt(er)), a
   stripline 100 times as wide 1.0 % below; the rest is fringing.  The
   resistance of a stripline 200 times as wide is Rs / w within 0.3 %.
2. Symmetric stripline against Wheeler's closed form (Wadell, IPC-2141A),
   w/b 0.1 to 2, t/b 0.005 and 0.05: -0.29 to +0.39 %; against Cohn's exact
   zero-thickness value the difference shrinks with the thickness to -0.6 %
   at t/b = 0.001.  Thin coupled striplines against Cohn: odd mode -0.5 to
   +0.7 %, even mode within 0.3 %.  Uncoated microstrip against Hammerstad
   and Jensen, w/h 0.5 to 4, er 4.2: Z -0.09 to -0.32 %, er_eff up to +0.44 %.
3. Dielectric loss of a homogeneous stripline equals
   27.3 sqrt(er) tan_d f / c dB/m to rounding; in mixed dielectrics G / omega
   equals er tan_d dC/d(er) of each region to 1e-5; a microstrip is 1.7 %
   below the filling-factor formula (Pozar 3.198).
4. Conductor loss of a symmetric stripline against Pozar eq. 3.181: -0.7 to
   -2.0 % (+2.4 % in one case) where its wide-strip formula applies, -5.7 to
   -9.0 % against its narrow-strip formula; where the two formulas meet, the
   narrow-strip one gives about 10 % more and the solver lies between them.
   Microstrip against Pucel et al.: -3.4 to +0.8 %.  Against Pozar's
   approximation Rs / (Z w) the solver gives 0.39 to 0.65 times as much for
   w/h 0.5 to 4 (t/h = 0.05; 0.28 to 0.59 for t/h = 0.175) and 0.99 times at
   w/h = 1000: the approximation is the wide-strip limit.  Loss goes exactly
   as sqrt(f) above the cross-over.
5. Grid: halving the step changes Z by +0.07 to +0.12 %, conductor loss by
   +0.4 to +0.8 %, dielectric loss by less than 0.03 %; against an eighth of
   the step Z is 0.10 to 0.19 % low.  The stretched grid is 0.06 % below a
   uniform grid of the same step in Z and within 0.06 % in both losses.
   Doubling the distance of the far walls changes nothing by more than
   0.02 %.
6. JLCPCB's impedance calculator, stack-up JLC08161H-2116, coated microstrip
   on an outer layer and offset stripline on an inner layer, 50 ohms single
   and 85, 90, 100 ohms differential: impedance at JLC's width +0.02 to
   +0.88 % (outer) and -0.05 to +0.50 % (inner), with a rectangle of the mean
   width on the centre line of JLC's trapezoid; width for JLC's impedance
   within 2.1 %.  Other readings of the trapezoid (base width, top width,
   gap kept between the rectangles) move the impedance by -3.2 to +3.6 %.

What the solver cannot tell is how close the board comes to the stack-up it
was given: a fabricator's tolerance on impedance is typically +/- 10 %.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import splu

C0 = 299_792_458.0  # speed of light, m/s
MU0 = 4e-7 * math.pi  # H/m
EPS0 = 1.0 / (MU0 * C0 * C0)  # F/m
ETA0 = MU0 * C0  # impedance of free space, ohms
SIGMA_CU = 5.8e7  # conductivity of copper, S/m
DB_PER_NEPER = 20.0 / math.log(10.0)  # 8.686

_OPEN_REACH = 40.0  # microstrip: distance of the far walls in units of sqrt(H (H + W)), see the module docstring
_STRIP_REACH = (
    5.0  # stripline: distance of the side walls in units of the plane separation
)
_RECESSIONS = (1, 2)  # grid steps by which the conductor surfaces recede for dL/dn


@dataclass(frozen=True)
class Dielectric:
    """One dielectric layer (core or prepreg) of the stack-up."""

    thickness: float  # metres
    er: float
    tan_d: float = 0.0


@dataclass(frozen=True)
class Mask:
    """Solder mask over a microstrip."""

    on_laminate: float  # metres
    on_copper: float  # metres, on top of the trace and on its side walls
    er: float = 3.8
    tan_d: float = 0.03


@dataclass(frozen=True)
class Line:
    """Cross-section of a single trace or of an edge-coupled pair of identical traces."""

    kind: str  # "microstrip" or "stripline"
    width: float  # metres, trace width (rectangular cross-section)
    thickness: float  # metres, copper thickness
    below: tuple[
        Dielectric, ...
    ]  # from the trace downwards to the lower reference plane (first item is next to the trace)
    above: tuple[
        Dielectric, ...
    ] = ()  # stripline: from the trace upwards to the upper plane
    gap: float | None = (
        None  # edge-to-edge gap of a differential pair; None for a single trace
    )
    mask: Mask | None = None  # microstrip only


@dataclass(frozen=True)
class Mesh:
    """Grid settings; the defaults are what :func:`solve` uses.  See "Grid" in the module docstring."""

    grid: float | None = (
        None  # step next to the trace in metres; None: default_grid(line)
    )
    growth: float = (
        1.1  # ratio of neighbouring steps away from the trace; 1.0: the same step everywhere
    )
    core: int = 8  # number of steps from a trace edge over which the step stays `grid`
    box: float = 1.0  # multiplier on the default distance of the far walls


@dataclass(frozen=True)
class Solution:
    """Line parameters of one cross-section.

    For a pair, ``z0``, ``er_eff``, ``delay``, the per-unit-length values and
    the loss are those of the odd mode, per trace.
    """

    line: Line
    z0: float  # single-ended: characteristic impedance; pair: odd-mode impedance
    z_diff: float | None  # pair: 2 * z0
    z_even: float | None  # pair: even-mode impedance
    er_eff: float  # of the mode used for loss (single or odd)
    delay: float  # s/m
    capacitance: float  # F/m (pair: of one trace against the symmetry plane)
    inductance: float  # H/m
    loss_capacitance: (
        float  # F/m: the dielectric conductance per unit length is omega times this
    )
    dl_dn: float  # H/m per metre: change of the inductance per recession of all conductor surfaces
    dl_dn_step: (
        float  # the same from the plain one-step difference, to judge the grid by
    )
    er_eff_even: float | None  # pair: effective permittivity of the even mode
    grid: float  # metres, grid step next to the trace
    unknowns: int  # size of the linear system

    @property
    def z_odd(self) -> float | None:
        """Odd-mode impedance of a pair; None for a single trace."""
        return None if self.z_diff is None else self.z0

    @property
    def z_common(self) -> float | None:
        """Common-mode impedance of a pair (both traces in parallel), z_even / 2; None for a single trace."""
        return None if self.z_even is None else self.z_even / 2.0

    def dc_resistance(self, sigma: float = SIGMA_CU) -> float:
        """DC resistance of the trace in ohms per metre; the return path in the planes is not counted."""
        return 1.0 / (sigma * self.line.width * self.line.thickness)

    def skin_crossover(self, sigma: float = SIGMA_CU) -> float:
        """Frequency in Hz below which :meth:`resistance` is the DC resistance.

        There the incremental inductance rule for smooth copper gives the DC
        resistance; the rule itself is accurate well above this frequency only.
        """
        rs = self.dc_resistance(sigma) * MU0 / self.dl_dn
        return rs * rs * sigma / (math.pi * MU0)

    def resistance(
        self, f_hz: float, rq: float = 0.0, sigma: float = SIGMA_CU
    ) -> float:
        """Series resistance in ohms per metre at f_hz: trace and reference planes, never less than the trace at DC.

        ``rq`` is the RMS surface roughness in metres, ``sigma`` the conductivity in S/m.
        """
        r_dc = self.dc_resistance(sigma)
        if f_hz <= 0.0:
            return r_dc
        rs = math.sqrt(math.pi * f_hz * MU0 / sigma)
        if rq > 0.0:
            skin_depth = 1.0 / math.sqrt(math.pi * f_hz * MU0 * sigma)
            rs *= 1.0 + (2.0 / math.pi) * math.atan(1.4 * (rq / skin_depth) ** 2)
        return max(r_dc, rs * self.dl_dn / MU0)

    def conductance(self, f_hz: float) -> float:
        """Shunt conductance in siemens per metre at f_hz (dielectric loss)."""
        return 2.0 * math.pi * max(f_hz, 0.0) * self.loss_capacitance

    def loss(
        self, f_hz: float, rq: float = 0.0, sigma: float = SIGMA_CU
    ) -> tuple[float, float]:
        """(conductor, dielectric) loss in dB per metre at f_hz."""
        alpha_c = self.resistance(f_hz, rq, sigma) / (2.0 * self.z0)
        alpha_d = self.conductance(f_hz) * self.z0 / 2.0
        return DB_PER_NEPER * alpha_c, DB_PER_NEPER * alpha_d

    def loss_db_per_inch(self, f_hz: float, rq: float = 0.0) -> float:
        """Conductor plus dielectric loss in dB per inch at f_hz."""
        return sum(self.loss(f_hz, rq)) * 0.0254


def default_grid(line: Line) -> float:
    """Grid step in metres that :func:`solve` uses when none is given.

    An eighth of the copper thickness, or a fortieth of the smallest of trace
    width, gap and distance to the nearer plane if that is smaller.
    """
    _check(line)
    spans = [line.width, sum(d.thickness for d in line.below)]
    if line.gap is not None:
        spans.append(line.gap)
    if line.kind == "stripline":
        spans.append(sum(d.thickness for d in line.above) - line.thickness)
    return min(line.thickness / 8.0, min(spans) / 40.0)


def solve(line: Line, grid: float | None = None) -> Solution:
    """Solve one cross-section. `grid` is the grid step in metres; default chosen from the geometry."""
    return solve_with(line, Mesh(grid=grid))


def solve_with(line: Line, mesh: Mesh) -> Solution:
    """Solve one cross-section on a grid with explicit settings (convergence studies)."""
    _check(line)
    sec = _section(line, mesh)
    pair = line.gap is not None
    mode = _mode(sec, wall="electric" if pair else "magnetic", recede=True)
    z0 = 1.0 / (C0 * math.sqrt(mode.c * mode.c_air))
    er_eff = mode.c / mode.c_air
    inductance = 1.0 / (C0 * C0 * mode.c_air)
    # One-sided differences of L over recessions of one and of two grid steps; their combination 2 a - b cancels the
    # error term that is proportional to the step.
    one, two = (
        (1.0 / (C0 * C0 * c) - inductance) / (k * sec.grid)
        for k, c in zip(_RECESSIONS, mode.c_receded)
    )
    z_even = er_eff_even = None
    if pair:
        even = _mode(sec, wall="magnetic", recede=False)
        z_even = 1.0 / (C0 * math.sqrt(even.c * even.c_air))
        er_eff_even = even.c / even.c_air
    return Solution(
        line=line,
        z0=z0,
        z_diff=2.0 * z0 if pair else None,
        z_even=z_even,
        er_eff=er_eff,
        delay=math.sqrt(er_eff) / C0,
        capacitance=mode.c,
        inductance=inductance,
        loss_capacitance=mode.c_loss,
        dl_dn=2.0 * one - two,
        dl_dn_step=one,
        er_eff_even=er_eff_even,
        grid=sec.grid,
        unknowns=mode.unknowns,
    )


def width_for(
    line: Line, target: float, lo: float = 50e-6, hi: float = 600e-6, tol: float = 0.25
) -> Line:
    """The line with its width adjusted (bisection) so that z0 (single) or z_diff (pair) equals target within tol ohms.

    Raises ValueError when no width between ``lo`` and ``hi`` (metres) gives the target.
    """

    def impedance(width: float) -> float:
        s = solve(replace(line, width=width))
        return s.z0 if s.z_diff is None else s.z_diff

    # The impedance falls as the trace gets wider.
    z_lo, z_hi = impedance(lo), impedance(hi)
    if abs(z_lo - target) <= tol:
        return replace(line, width=lo)
    if abs(z_hi - target) <= tol:
        return replace(line, width=hi)
    if not z_hi < target < z_lo:
        raise ValueError(
            f"{target:g} ohms is outside the range of this line: {z_lo:.1f} ohms at {lo * 1e6:.0f} um width, {z_hi:.1f} ohms at {hi * 1e6:.0f} um"
        )
    while hi - lo > 1e-10:
        mid = 0.5 * (lo + hi)
        z = impedance(mid)
        if abs(z - target) <= tol:
            return replace(line, width=mid)
        if z > target:
            lo = mid
        else:
            hi = mid
    raise ValueError(
        f"no width gives {target:g} ohms within {tol:g} ohms: the tolerance is below the resolution of the solver"
    )


# --- geometry and grid -------------------------------------------------------------------------------------------------


def _check(line: Line) -> None:
    """Raise ValueError for a cross-section the solver does not handle."""
    if line.kind not in ("microstrip", "stripline"):
        raise ValueError(
            f"unknown line kind {line.kind!r}: expected microstrip or stripline"
        )
    if not (line.width > 0 and line.thickness > 0):
        raise ValueError("trace width and thickness must be positive")
    if not line.below:
        raise ValueError(
            "a line needs at least one dielectric between the trace and the lower reference plane"
        )
    for d in (*line.below, *line.above):
        if not (d.thickness > 0 and d.er >= 1 and d.tan_d >= 0):
            raise ValueError(f"not a dielectric layer: {d}")
    if line.gap is not None and not line.gap > 0:
        raise ValueError("the gap of a pair must be positive")
    if line.kind == "microstrip":
        if line.above:
            raise ValueError(
                "a microstrip has no dielectric layers above the trace; a coating is given as mask"
            )
        mask = line.mask
        if mask is not None and not (
            mask.on_laminate >= 0
            and mask.on_copper >= 0
            and mask.er >= 1
            and mask.tan_d >= 0
        ):
            raise ValueError(f"not a solder mask: {mask}")
    else:
        if line.mask is not None:
            raise ValueError("a stripline has no solder mask")
        if sum(d.thickness for d in line.above) <= line.thickness:
            raise ValueError(
                "the dielectric above a stripline trace contains the trace and must be thicker than it"
            )


def _axis(
    breaks: list[float], features: list[float], mesh: Mesh, grid: float
) -> np.ndarray:
    """Grid lines of one axis.

    Every position in ``breaks`` becomes a grid line.  The step wanted at a
    distance d from the nearest of ``features`` (the trace edges, which are
    breaks too) is ``grid`` for d up to ``core`` steps and grows in proportion
    to d beyond, which makes neighbouring steps differ by the factor
    ``growth``.  Each stretch between two breaks gets the smallest number of
    steps that keeps them within the wanted step, and the steps follow the
    wanted one.
    """
    stops = sorted(breaks)
    merged = [stops[0]]
    for p in stops[1:]:
        if p - merged[-1] > 1e-4 * grid:  # breaks closer than this are one line
            merged.append(p)
    feats = np.asarray(features, dtype=float)
    u = np.concatenate(([0.0], np.geomspace(1e-7, 0.5, 400)))
    lines = [merged[0]]
    for a, b in zip(merged[:-1], merged[1:]):
        s = np.unique(
            np.concatenate((a + (b - a) * u, b - (b - a) * u))
        )  # sample points, dense at both ends
        distance = np.min(np.abs(s[:, None] - feats[None, :]), axis=1)
        wanted = grid + (mesh.growth - 1.0) * np.maximum(
            distance - mesh.core * grid, 0.0
        )
        count = np.concatenate(
            (
                [0.0],
                np.cumsum(0.5 * (1.0 / wanted[1:] + 1.0 / wanted[:-1]) * np.diff(s)),
            )
        )  # steps from a to s
        n = max(1, math.ceil(count[-1] - 1e-6))
        lines.extend(np.interp(np.arange(1, n) * count[-1] / n, count, s).tolist())
        lines.append(b)
    return np.asarray(lines)


@dataclass
class _Section:
    """Half of the cross-section (x >= 0; the symmetry plane is x = 0) on its grid."""

    x: np.ndarray  # grid lines, metres
    y: np.ndarray  # grid lines; the lower reference plane is y = 0
    er: np.ndarray  # relative permittivity of each cell, shape (len(x) - 1, len(y) - 1)
    er_loss: np.ndarray  # er * tan_d of each cell
    xa: float  # inner edge of the trace (0 for a single trace, whose other half is the mirror image)
    xb: float  # outer edge of the trace
    yb: float  # bottom of the trace
    yt: float  # top of the trace
    y_plane: float | None  # upper reference plane; None for a microstrip
    grid: float
    pair: bool


def _section(line: Line, mesh: Mesh) -> _Section:
    """Lay the grid over the cross-section and assign a material to every cell."""
    grid = mesh.grid if mesh.grid is not None else default_grid(line)
    steps_needed = 2 * max(_RECESSIONS) + 1  # the receded trace must keep some copper
    if not grid > 0 or min(line.width, line.thickness) < (steps_needed - 1e-3) * grid:
        raise ValueError(
            f"grid step {grid * 1e6:.3g} um is too coarse: trace width and thickness must be at least {steps_needed} steps"
        )
    if mesh.growth < 1.0 or mesh.core < 1 or mesh.box <= 0:
        raise ValueError(f"not a usable mesh: {mesh}")
    pair = line.gap is not None
    xa = line.gap / 2.0 if pair else 0.0
    xb = xa + (line.width if pair else line.width / 2.0)
    yb = sum(d.thickness for d in line.below)
    yt = yb + line.thickness
    inward = [k * grid for k in _RECESSIONS]

    # Grid lines on every conductor surface, receded surface and interface.
    x_breaks = [0.0, xb] + [xb - r for r in inward]
    x_features = [xb]
    if pair:
        x_breaks += [xa] + [xa + r for r in inward]
        x_features.append(xa)
    y_breaks = (
        [0.0, yb, yt]
        + [-r for r in inward]
        + [yb + r for r in inward]
        + [yt - r for r in inward]
    )
    y_features = [yb, yt]
    level = yb
    for d in line.below[:-1]:
        level -= d.thickness
        y_breaks.append(level)
    if line.kind == "stripline":
        y_plane = yb + sum(d.thickness for d in line.above)
        level = yb
        for d in line.above[:-1]:
            level += d.thickness
            y_breaks.append(level)
        y_breaks += [y_plane] + [y_plane + r for r in inward]
        x_wall = xb + _STRIP_REACH * mesh.box * y_plane
    else:
        y_plane = None
        reach = _OPEN_REACH * mesh.box * math.sqrt(yt * (yt + 2.0 * xb))
        top = yt
        if line.mask is not None:
            mask = line.mask
            y_breaks += [yb + mask.on_laminate, yt + mask.on_copper]
            x_breaks.append(xb + mask.on_copper)
            if pair and xa - mask.on_copper > 0:
                x_breaks.append(xa - mask.on_copper)
            top = max(yt + mask.on_copper, yb + mask.on_laminate)
        y_breaks.append(top + reach)
        x_wall = xb + reach
    x_breaks.append(x_wall)
    x = _axis(x_breaks, x_features, mesh, grid)
    y = _axis(y_breaks, y_features, mesh, grid)

    # Materials by the position of the cell centre.  Cells inside conductors get a value too; it is never used.
    xc = 0.5 * (x[1:] + x[:-1])
    yc = 0.5 * (y[1:] + y[:-1])
    er = np.ones((len(xc), len(yc)))
    er_loss = np.zeros_like(er)
    if line.mask is not None:
        mask = line.mask
        coated = np.zeros(er.shape, dtype=bool)
        coated[:, (yc > yb) & (yc < yb + mask.on_laminate)] = True
        coated[
            np.ix_(
                (xc > xa - mask.on_copper) & (xc < xb + mask.on_copper),
                (yc > yb) & (yc < yt + mask.on_copper),
            )
        ] = True
        er[coated] = mask.er
        er_loss[coated] = mask.er * mask.tan_d
    level = yb
    for d in line.below:
        rows = (yc < level) & (yc > level - d.thickness)
        er[:, rows] = d.er
        er_loss[:, rows] = d.er * d.tan_d
        level -= d.thickness
    level = yb
    for d in line.above:
        rows = (yc > level) & (yc < level + d.thickness)
        er[:, rows] = d.er
        er_loss[:, rows] = d.er * d.tan_d
        level += d.thickness
    return _Section(
        x=x,
        y=y,
        er=er,
        er_loss=er_loss,
        xa=xa,
        xb=xb,
        yb=yb,
        yt=yt,
        y_plane=y_plane,
        grid=grid,
        pair=pair,
    )


# --- finite differences ------------------------------------------------------------------------------------------------


def _coefficients(
    eps: np.ndarray, dx: np.ndarray, dy: np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    """Coupling of neighbouring nodes in the five-point scheme with one permittivity per cell.

    ``kx[i, j]`` couples node (i, j) to (i + 1, j): each of the two cells that
    share this edge contributes eps * (half its height) / (its width).  ``ky``
    does the same for (i, j) and (i, j + 1).  An edge on the outline of the
    grid has one cell only, which is the condition of no normal field there
    (magnetic wall).
    """
    a = eps * dy[None, :]
    kx = np.zeros((eps.shape[0], eps.shape[1] + 1))
    kx[:, :-1] += a
    kx[:, 1:] += a
    kx /= 2.0 * dx[:, None]
    b = eps * dx[:, None]
    ky = np.zeros((eps.shape[0] + 1, eps.shape[1]))
    ky[:-1, :] += b
    ky[1:, :] += b
    ky /= 2.0 * dy[None, :]
    return kx, ky


def _potential(
    kx: np.ndarray, ky: np.ndarray, fixed: np.ndarray, volts: np.ndarray
) -> np.ndarray:
    """Node potentials: ``volts`` where ``fixed``, elsewhere the solution of the discrete Laplace equation."""
    free = ~fixed
    n = int(free.sum())
    index = np.full(fixed.shape, -1, dtype=np.int64)
    index[free] = np.arange(n)
    diagonal = np.zeros(n)
    rhs = np.zeros(n)
    rows: list[np.ndarray] = [np.arange(n)]
    cols: list[np.ndarray] = [np.arange(n)]
    vals: list[np.ndarray] = [diagonal]
    for k, a, b, va, vb in (
        (kx, index[:-1, :], index[1:, :], volts[:-1, :], volts[1:, :]),
        (ky, index[:, :-1], index[:, 1:], volts[:, :-1], volts[:, 1:]),
    ):
        free_a, free_b = a >= 0, b >= 0
        both = free_a & free_b
        rows += [a[both], b[both]]
        cols += [b[both], a[both]]
        vals += [-k[both], -k[both]]
        diagonal += np.bincount(a[free_a], weights=k[free_a], minlength=n)
        diagonal += np.bincount(b[free_b], weights=k[free_b], minlength=n)
        only_a = free_a & ~free_b
        rhs += np.bincount(a[only_a], weights=k[only_a] * vb[only_a], minlength=n)
        only_b = free_b & ~free_a
        rhs += np.bincount(b[only_b], weights=k[only_b] * va[only_b], minlength=n)
    matrix = coo_matrix(
        (np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))),
        shape=(n, n),
    ).tocsc()
    # The matrix is symmetric positive definite: no pivoting is needed, and a symmetric ordering keeps the factors small.
    factors = splu(
        matrix,
        permc_spec="MMD_AT_PLUS_A",
        diag_pivot_thresh=0.0,
        options={"SymmetricMode": True},
    )
    v = volts.astype(float)
    v[free] = factors.solve(rhs)
    return v


def _energy(kx: np.ndarray, ky: np.ndarray, v: np.ndarray) -> float:
    """Sum of k * dV^2 over all pairs of neighbouring nodes: the integral of eps |E|^2 over the grid."""
    return float(
        np.sum(kx * np.diff(v, axis=0) ** 2) + np.sum(ky * np.diff(v, axis=1) ** 2)
    )


@dataclass
class _Mode:
    """Capacitances per unit length of the trace in one mode."""

    c: float  # F/m with the dielectrics
    c_air: float  # F/m with all dielectrics replaced by vacuum
    c_receded: list[
        float
    ]  # F/m in vacuum with the conductor surfaces receded by each of _RECESSIONS grid steps
    c_loss: float  # F/m: the energy weighted with er * tan_d instead of er
    unknowns: int


def _mode(sec: _Section, wall: str, recede: bool) -> _Mode:
    """Solve for the trace at 1 V with an electric wall (odd mode) or a magnetic wall (even mode, single trace) at x = 0."""
    x, y = sec.x, sec.y
    dx, dy = np.diff(x), np.diff(y)
    xn, yn = x[:, None], y[None, :]
    shape = (len(x), len(y))
    tol = 1e-3 * sec.grid

    def conductors(r: float) -> tuple[np.ndarray, np.ndarray]:
        """Nodes on or inside conductors, and their potential, with all conductor surfaces receded by r."""
        ground = np.zeros(shape, dtype=bool)
        ground |= yn < -r + tol  # lower plane
        if sec.y_plane is not None:
            ground |= yn > sec.y_plane + r - tol  # upper plane
        else:
            ground[:, -1] = True  # far wall above
        ground[-1, :] = True  # far wall at the side
        if wall == "electric":
            ground[0, :] = True
        left = sec.xa + r - tol if sec.pair else -1.0
        trace = (
            (xn > left)
            & (xn < sec.xb - r + tol)
            & (yn > sec.yb + r - tol)
            & (yn < sec.yt - r + tol)
        )
        return ground | trace, np.where(trace, 1.0, 0.0)

    fixed, volts = conductors(0.0)
    kx, ky = _coefficients(sec.er, dx, dy)
    v = _potential(kx, ky, fixed, volts)
    q = _energy(kx, ky, v)
    q_loss = _energy(*_coefficients(sec.er_loss, dx, dy), v)
    ax, ay = _coefficients(np.ones_like(sec.er), dx, dy)
    q_air = _energy(ax, ay, _potential(ax, ay, fixed, volts))
    q_receded = (
        [
            _energy(ax, ay, _potential(ax, ay, *conductors(k * sec.grid)))
            for k in _RECESSIONS
        ]
        if recede
        else []
    )
    scale = (
        EPS0 if sec.pair else 2.0 * EPS0
    )  # the other half of a single trace is the mirror image
    return _Mode(
        c=scale * q,
        c_air=scale * q_air,
        c_receded=[scale * q for q in q_receded],
        c_loss=scale * q_loss,
        unknowns=int((~fixed).sum()),
    )


__all__ = [
    "Dielectric",
    "Line",
    "Mask",
    "Mesh",
    "Solution",
    "default_grid",
    "solve",
    "solve_with",
    "width_for",
]
