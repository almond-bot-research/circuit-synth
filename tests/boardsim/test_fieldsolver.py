"""circuit_synth.boardsim.fieldsolver: limits, closed forms, loss, grid convergence and JLCPCB's impedance calculator.

Each test states the deviation that was measured when it was written; the
asserted tolerance is wider than that, and never wider than what the closed
form or the reference itself is good for.  The closed forms live here and not
in the module: the module must not depend on them.
"""

import math
from dataclasses import replace
from functools import lru_cache

import pytest
from scipy.special import ellipk

from circuit_synth.boardsim.fieldsolver import (
    C0,
    ETA0,
    MU0,
    SIGMA_CU,
    Dielectric,
    Line,
    Mask,
    Mesh,
    Solution,
    default_grid,
    solve,
    solve_with,
    width_for,
)

UM = 1e-6
MIL = 25.4e-6


@lru_cache(maxsize=None)
def solved(line: Line) -> Solution:
    """solve(line) with the default grid, computed once per cross-section."""
    return solve(line)


def impedance(s: Solution) -> float:
    """What a designer specifies: z0 of a single trace, z_diff of a pair."""
    return s.z0 if s.z_diff is None else s.z_diff


def surface_resistance(f_hz: float, sigma: float = SIGMA_CU) -> float:
    return math.sqrt(math.pi * f_hz * MU0 / sigma)


def symmetric_stripline(
    w: float,
    b: float,
    t: float,
    er: float = 4.2,
    tan_d: float = 0.0,
    gap: float | None = None,
) -> Line:
    """Trace of thickness t centred between planes b apart, one dielectric."""
    return Line(
        "stripline",
        w,
        t,
        (Dielectric((b - t) / 2, er, tan_d),),
        (Dielectric((b + t) / 2, er, tan_d),),
        gap=gap,
    )


# --- closed forms ------------------------------------------------------------------------------------------------------


def cohn_stripline(w: float, b: float, er: float) -> float:
    """Z0 of a zero-thickness strip centred between two planes; exact (Cohn 1954, conformal mapping)."""
    k = 1.0 / math.cosh(math.pi * w / (2 * b))
    k1 = math.tanh(math.pi * w / (2 * b))
    return ETA0 / (4 * math.sqrt(er)) * ellipk(k * k) / ellipk(k1 * k1)


def wheeler_stripline(w: float, b: float, t: float, er: float) -> float:
    """Z0 of a strip of thickness t centred between two planes.

    Wheeler 1978, as given in Wadell, Transmission Line Design Handbook,
    section 3.6.1 and in IPC-2141A; stated accuracy 0.5 % for w / (b - t) < 10.
    """
    x = t / b
    m = 2.0 / (1.0 + 2.0 / 3.0 * x / (1.0 - x))
    dw = (
        x
        / (math.pi * (1.0 - x))
        * (
            1.0
            - 0.5
            * math.log((x / (2.0 - x)) ** 2 + (0.0796 * x / (w / b + 1.1 * x)) ** m)
        )
        * (b - t)
    )
    a = 8.0 * (b - t) / (math.pi * (w + dw))
    return (
        30.0 / math.sqrt(er) * math.log(1.0 + 0.5 * a * (a + math.sqrt(a * a + 6.27)))
    )


def cohn_coupled_stripline(
    w: float, s: float, b: float, t: float, er: float
) -> tuple[float, float]:
    """(odd, even) impedance of edge-coupled strips of thickness t centred between two planes.

    Cohn 1955 (Wadell section 4.6.2); for w / (b - t) >= 0.35 and thin strips:
    the capacitance between the facing edges is not in it.
    """
    cf = 2.0 * math.log((2 * b - t) / (b - t)) - t / b * math.log(
        t * (2 * b - t) / (b - t) ** 2
    )
    theta = math.pi * s / (2 * b)
    a_even = 1.0 + math.log(1.0 + math.tanh(theta)) / math.log(2.0)
    a_odd = 1.0 + math.log(1.0 + 1.0 / math.tanh(theta)) / math.log(2.0)
    scale = 30.0 * math.pi * (b - t) / math.sqrt(er)
    return scale / (w + b * cf * a_odd / (2 * math.pi)), scale / (
        w + b * cf * a_even / (2 * math.pi)
    )


def hammerstad_jensen(w: float, h: float, t: float, er: float) -> tuple[float, float]:
    """(Z0, er_eff) of an uncoated microstrip, Hammerstad and Jensen 1980, with their thickness correction.

    Stated accuracy for t = 0: 0.2 % in er_eff, 0.01 % in the impedance in air.
    """

    def z01(u: float) -> float:
        f = 6.0 + (2.0 * math.pi - 6.0) * math.exp(-((30.666 / u) ** 0.7528))
        return (
            ETA0 / (2.0 * math.pi) * math.log(f / u + math.sqrt(1.0 + (2.0 / u) ** 2))
        )

    def ee(u: float) -> float:
        a = (
            1.0
            + math.log((u**4 + (u / 52.0) ** 2) / (u**4 + 0.432)) / 49.0
            + math.log(1.0 + (u / 18.1) ** 3) / 18.7
        )
        b = 0.564 * ((er - 0.9) / (er + 3.0)) ** 0.053
        return (er + 1.0) / 2.0 + (er - 1.0) / 2.0 * (1.0 + 10.0 / u) ** (-a * b)

    u = w / h
    du1 = (
        t
        / h
        / math.pi
        * math.log(1.0 + 4.0 * math.e / (t / h / math.tanh(math.sqrt(6.517 * u)) ** 2))
    )
    dur = 0.5 * (1.0 + 1.0 / math.cosh(math.sqrt(er - 1.0))) * du1
    u1, ur = u + du1, u + dur
    return z01(ur) / math.sqrt(ee(ur)), ee(ur) * (z01(u1) / z01(ur)) ** 2


def pozar_stripline_alpha_c(
    w: float, b: float, t: float, er: float, z0: float, rs: float
) -> float:
    """Conductor attenuation of a symmetric stripline in Np/m: Pozar, Microwave Engineering, eq. 3.181.

    Wheeler's rule applied to Cohn's impedance formulas; one formula for
    sqrt(er) z0 < 120 ohms (wide strips) and one above (narrow strips).
    """
    if math.sqrt(er) * z0 < 120.0:
        a = (
            1.0
            + 2.0 * w / (b - t)
            + (b + t) / (math.pi * (b - t)) * math.log((2 * b - t) / t)
        )
        return 2.7e-3 * rs * er * z0 * a / (30.0 * math.pi * (b - t))
    bb = 1.0 + b / (0.5 * w + 0.7 * t) * (
        0.5 + 0.414 * t / w + math.log(4 * math.pi * w / t) / (2 * math.pi)
    )
    return 0.16 * rs * bb / (z0 * b)


def pucel_microstrip_loss(
    w: float, h: float, t: float, z0: float, er_eff: float, rs: float
) -> float:
    """Conductor loss of a microstrip in dB/m: Pucel, Masse and Hartwig 1968 (as in Bahl and Garg), for w / h > 1 / (2 pi).

    Wheeler's rule applied to Wheeler's microstrip formulas; the two branches
    differ by 3 % where they meet at w / h = 1.
    """
    we = w + 1.25 * t / math.pi * (1.0 + math.log(2 * h / t))
    a = 1.0 + h / we * (1.0 + 1.25 / math.pi * math.log(2 * h / t))
    if w / h <= 1.0:
        return (
            1.38 * a * rs / (h * z0) * (32.0 - (we / h) ** 2) / (32.0 + (we / h) ** 2)
        )
    return (
        6.1e-5 * a * rs * z0 * er_eff / h * (we / h + 0.667 * we / h / (we / h + 1.444))
    )


def test_closed_forms_agree_with_each_other():
    """Guard against a typing error in the references: Wheeler's formula tends to Cohn's exact one as t -> 0."""
    b = 400 * UM
    for w_b in (0.1, 0.25, 0.5, 1.0, 2.0):
        assert wheeler_stripline(w_b * b, b, 1e-6 * b, 4.2) == pytest.approx(
            cohn_stripline(w_b * b, b, 4.2), rel=0.005
        )
    z_odd, z_even = cohn_coupled_stripline(
        200 * UM, 2000 * UM, b, 2 * UM, 4.2
    )  # far apart: both are the single strip
    assert z_odd == pytest.approx(
        wheeler_stripline(200 * UM, b, 2 * UM, 4.2), rel=0.005
    )
    assert z_even == pytest.approx(z_odd, rel=1e-4)


# --- 1. parallel-plate limit: units ------------------------------------------------------------------------------------


@pytest.mark.parametrize("w_h,tol", [(200, 0.03), (1000, 0.01)])
def test_wide_microstrip_is_a_parallel_plate_line(w_h, tol):
    """Z -> eta0 h / (w sqrt(er)).  Measured: -1.7 % at w/h = 200, -0.4 % at w/h = 1000 (the rest is the fringing field)."""
    h, er = 100 * UM, 4.0
    s = solved(Line("microstrip", w_h * h, 10 * UM, (Dielectric(h, er),)))
    plates = ETA0 * h / (w_h * h * math.sqrt(er))
    assert plates * (1 - tol) < s.z0 < plates
    assert er * (1 - tol) < s.er_eff < er


def test_wide_stripline_is_two_parallel_plate_lines():
    """Z -> eta0 h / (2 w sqrt(er)) with h to each plane.  Measured: -1.0 % at w/h = 100."""
    h, t, er = 100 * UM, 10 * UM, 4.0
    s = solved(
        Line("stripline", 100 * h, t, (Dielectric(h, er),), (Dielectric(h + t, er),))
    )
    plates = ETA0 * h / (2 * 100 * h * math.sqrt(er))
    assert plates * 0.98 < s.z0 < plates
    assert s.er_eff == pytest.approx(er, rel=1e-9)
    assert s.delay == pytest.approx(math.sqrt(er) / C0, rel=1e-9)


# --- 2. closed forms for the impedance ---------------------------------------------------------------------------------


@pytest.mark.parametrize("t_b", [0.005, 0.05])
@pytest.mark.parametrize("w_b", [0.1, 0.25, 0.5, 1.0, 2.0])
def test_symmetric_stripline_against_wheeler(w_b, t_b):
    """Measured: -0.29 % to +0.39 % (the formula claims 0.5 %)."""
    b, er = 400 * UM, 4.2
    s = solved(symmetric_stripline(w_b * b, b, t_b * b, er))
    assert s.z0 == pytest.approx(wheeler_stripline(w_b * b, b, t_b * b, er), rel=0.01)


@pytest.mark.parametrize("w_b", [0.25, 1.0])
def test_thin_stripline_tends_to_cohn(w_b):
    """Against the exact zero-thickness value: -6.4/-3.9 % at t/b = 0.02, -2.1/-1.2 % at 0.005, -0.6/-0.3 % at 0.001.

    The remaining difference is the thickness of the strip, which lowers the
    impedance; it goes to zero with the thickness.
    """
    b, er = 400 * UM, 4.2
    exact = cohn_stripline(w_b * b, b, er)
    below = [
        1 - solved(symmetric_stripline(w_b * b, b, t_b * b, er)).z0 / exact
        for t_b in (0.02, 0.005, 0.001)
    ]
    assert below[0] > below[1] > below[2] > 0
    assert below[2] < 0.01


@pytest.mark.parametrize(
    "w_b,s_b", [(0.4, 0.1), (0.4, 0.3), (0.5, 0.2), (0.5, 1.0), (1.0, 0.2)]
)
def test_coupled_stripline_against_cohn(w_b, s_b):
    """Thin strips (t/b = 0.005).  Measured: odd mode -0.48 % to +0.74 %, even mode -0.06 % to +0.26 %."""
    b, er = 400 * UM, 4.2
    t = 0.005 * b
    s = solved(symmetric_stripline(w_b * b, b, t, er, gap=s_b * b))
    z_odd, z_even = cohn_coupled_stripline(w_b * b, s_b * b, b, t, er)
    assert s.z0 == pytest.approx(z_odd, rel=0.015)
    assert s.z_even == pytest.approx(z_even, rel=0.015)


@pytest.mark.parametrize("t_h", [0.01, 0.05])
@pytest.mark.parametrize("w_h", [0.5, 1.0, 2.0, 4.0])
def test_microstrip_against_hammerstad_jensen(w_h, t_h):
    """Uncoated microstrip, er = 4.2.  Measured: Z -0.09 % to -0.32 %, er_eff +0.03 % to +0.44 %."""
    h, er = 200 * UM, 4.2
    s = solved(Line("microstrip", w_h * h, t_h * h, (Dielectric(h, er),)))
    z0, er_eff = hammerstad_jensen(w_h * h, h, t_h * h, er)
    assert s.z0 == pytest.approx(z0, rel=0.01)
    assert s.er_eff == pytest.approx(er_eff, rel=0.01)


# --- 3. dielectric loss ------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "line",
    [
        symmetric_stripline(150 * UM, 400 * UM, 18 * UM, 4.2, 0.02),
        Line(
            "stripline",
            140 * UM,
            15 * UM,
            (Dielectric(300 * UM, 3.6, 0.008),),
            (Dielectric(170 * UM, 3.6, 0.008),),
            gap=130 * UM,
        ),
    ],
)
def test_dielectric_loss_of_homogeneous_stripline(line):
    """alpha_d = 27.3 sqrt(er) tan_d f / c dB/m.  Measured: equal to rounding with the unrounded constant 27.288 (the mode sees one material only)."""
    d = line.below[0]
    f = 5e9
    conductor, dielectric = solved(line).loss(f)
    assert dielectric == pytest.approx(
        27.3 * math.sqrt(d.er) * d.tan_d * f / C0, rel=0.01
    )
    assert dielectric == pytest.approx(
        20 / math.log(10) * math.pi * math.sqrt(d.er) * d.tan_d * f / C0, rel=1e-9
    )
    assert conductor > 0


def test_dielectric_loss_is_the_permittivity_derivative_of_the_capacitance():
    """G / omega = er tan_d dC/d(er) for each region, exactly (perturbation of a lossless line).

    This checks the energy bookkeeping in mixed dielectrics: substrate under an
    uncoated microstrip, odd mode of a pair, and the solder mask alone.
    Measured: 7e-7, 3e-7 and 1e-5 relative difference.
    """
    h, er, tan_d = 200 * UM, 4.2, 0.02
    single = Line("microstrip", 300 * UM, 35 * UM, (Dielectric(h, er, tan_d),))
    pair = Line(
        "microstrip", 150 * UM, 35 * UM, (Dielectric(h, er, tan_d),), gap=150 * UM
    )
    for line in (single, pair):
        up = solved(replace(line, below=(Dielectric(h, er * 1.01, tan_d),)))
        down = solved(replace(line, below=(Dielectric(h, er * 0.99, tan_d),)))
        slope = (up.capacitance - down.capacitance) / (0.02 * er)
        assert solved(line).loss_capacitance == pytest.approx(
            er * tan_d * slope, rel=1e-4
        )
    mask = Mask(25 * UM, 15 * UM, 3.8, 0.03)
    line = Line("microstrip", 300 * UM, 35 * UM, (Dielectric(h, er, 0.0),), mask=mask)
    up = solved(replace(line, mask=replace(mask, er=3.8 * 1.01)))
    down = solved(replace(line, mask=replace(mask, er=3.8 * 0.99)))
    slope = (up.capacitance - down.capacitance) / (0.02 * 3.8)
    assert solved(line).loss_capacitance == pytest.approx(3.8 * 0.03 * slope, rel=1e-3)


def test_microstrip_dielectric_loss_against_filling_factor_formula():
    """Pozar eq. 3.198: alpha_d = k0 er (er_eff - 1) tan_d / (2 sqrt(er_eff) (er - 1)).  Measured: -1.7 %."""
    h, er, tan_d, f = 200 * UM, 4.2, 0.02, 1e9
    s = solved(Line("microstrip", 300 * UM, 35 * UM, (Dielectric(h, er, tan_d),)))
    nepers = (
        2
        * math.pi
        * f
        / C0
        * er
        * (s.er_eff - 1)
        * tan_d
        / (2 * math.sqrt(s.er_eff) * (er - 1))
    )
    assert s.loss(f)[1] == pytest.approx(20 / math.log(10) * nepers, rel=0.04)


# --- 4. conductor loss -------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("t_b", [0.02, 0.05, 0.1])
@pytest.mark.parametrize("w_b", [0.1, 0.25, 0.5, 1.0, 2.0])
def test_stripline_conductor_loss_against_pozar(w_b, t_b):
    """Symmetric stripline against Pozar eq. 3.181 (at 1 GHz; the ratio does not depend on frequency).

    Measured: -0.7 % to -2.0 % where the wide-strip formula applies
    (sqrt(er) z0 < 120 ohms: w/b >= 0.5, and w/b = 0.25 at t/b = 0.1 with
    +2.4 %), -5.7 % to -9.0 % against the narrow-strip formula (w/b = 0.1 and
    0.25).  Where the two formulas meet, the narrow-strip one gives about 10 %
    more than the wide-strip one and the solver lies between them, so the
    narrow-strip figures say more about the formula than about the solver.
    """
    b, er, f = 400 * UM, 4.2, 1e9
    s = solved(symmetric_stripline(w_b * b, b, t_b * b, er))
    assert (
        f > 5 * s.skin_crossover()
    )  # 3 to 181 MHz here; above it both sides scale with Rs alone
    nepers = s.resistance(f) / (2 * s.z0)
    wide_formula = math.sqrt(er) * s.z0 < 120.0
    assert nepers == pytest.approx(
        pozar_stripline_alpha_c(w_b * b, b, t_b * b, er, s.z0, surface_resistance(f)),
        rel=0.04 if wide_formula else 0.10,
    )
    assert s.loss(f)[0] == pytest.approx(20 / math.log(10) * nepers, rel=1e-12)


@pytest.mark.parametrize("t", [10 * UM, 35 * UM])
def test_wide_stripline_resistance_is_rs_over_w(t):
    """Half the current on each face of the strip and in each plane: R = Rs / w.  Measured: +0.1 % and -0.2 % at w/h = 200."""
    h, f = 100 * UM, 1e9
    s = solved(
        Line("stripline", 200 * h, t, (Dielectric(h, 4.0),), (Dielectric(h + t, 4.0),))
    )
    assert s.resistance(f) == pytest.approx(surface_resistance(f) / (200 * h), rel=0.01)


@pytest.mark.parametrize("t_h", [0.05, 0.175])
@pytest.mark.parametrize("w_h", [0.5, 1.0, 2.0, 4.0])
def test_microstrip_conductor_loss_against_pucel(w_h, t_h):
    """Uncoated microstrip at 1 GHz.  Measured: -3.4 % to +0.8 %."""
    h, er, f = 200 * UM, 4.2, 1e9
    s = solved(Line("microstrip", w_h * h, t_h * h, (Dielectric(h, er),)))
    assert s.loss(f)[0] == pytest.approx(
        pucel_microstrip_loss(
            w_h * h, h, t_h * h, s.z0, s.er_eff, surface_resistance(f)
        ),
        rel=0.06,
    )


def test_microstrip_conductor_loss_against_pozar_approximation():
    """Pozar eq. 3.199, alpha_c = Rs / (z0 w), is the wide-strip limit and far too high for usual traces.

    It puts all the current on the bottom face of the strip and under the strip
    in the plane.  Measured solver / approximation: 0.39, 0.47, 0.56, 0.65 for
    w/h = 0.5, 1, 2, 4 (t/h = 0.05; 0.28 to 0.59 for t/h = 0.175), 0.76 at
    w/h = 10 and 0.99 at w/h = 1000.  So the approximation overstates the loss
    of a 50 ohm trace on FR-4 by a factor of about 1.8 to 2.1.
    """
    h, er, f = 200 * UM, 4.2, 1e9
    ratios = []
    for w_h in (0.5, 1.0, 2.0, 4.0, 10.0):
        s = solved(Line("microstrip", w_h * h, 0.05 * h, (Dielectric(h, er),)))
        ratios.append(
            s.resistance(f) / (2 * s.z0) / (surface_resistance(f) / (s.z0 * w_h * h))
        )
    assert ratios == sorted(ratios)
    assert 0.35 < ratios[0] < 0.45 and 0.6 < ratios[3] < 0.7 and 0.7 < ratios[4] < 0.8
    s = solved(
        Line("microstrip", 1000 * 100 * UM, 10 * UM, (Dielectric(100 * UM, 4.0),))
    )
    assert s.resistance(f) == pytest.approx(
        2 * surface_resistance(f) / (1000 * 100 * UM), rel=0.02
    )


def test_conductor_loss_scales_with_sqrt_f_and_dielectric_loss_with_f():
    s = solved(jlc_line("inner", 5.73, 5.0))
    f = 20 * s.skin_crossover()
    assert s.loss(4 * f)[0] == pytest.approx(2 * s.loss(f)[0], rel=1e-12)
    assert s.loss(4 * f)[1] == pytest.approx(4 * s.loss(f)[1], rel=1e-12)
    assert s.loss_db_per_inch(f) == pytest.approx(sum(s.loss(f)) * 0.0254, rel=1e-12)
    assert s.loss(f, sigma=SIGMA_CU / 4)[0] == pytest.approx(
        2 * s.loss(f)[0], rel=1e-12
    )


def test_resistance_never_falls_below_dc():
    """Below skin_crossover() the trace's DC resistance is reported.

    Measured cross-over: 27 MHz for a 0.6 mil inner trace, 4.5 MHz for a
    1.6 mil outer trace; the skin depth is then 0.83 and 0.77 times the copper
    thickness.
    """
    for layer, w_mil, t in (("inner", 7.00, 0.6 * MIL), ("outer", 7.31, 1.6 * MIL)):
        s = solved(jlc_line(layer, w_mil, None))
        r_dc = 1 / (SIGMA_CU * s.line.width * t)
        fx = s.skin_crossover()
        assert s.dc_resistance() == pytest.approx(r_dc, rel=1e-12)
        assert s.resistance(0.0) == s.resistance(fx / 100) == pytest.approx(r_dc)
        assert s.resistance(fx) == pytest.approx(r_dc, rel=1e-9)
        assert s.resistance(4 * fx) == pytest.approx(2 * r_dc, rel=1e-9)
        assert s.loss(fx / 100)[0] == pytest.approx(
            20 / math.log(10) * r_dc / (2 * s.z0), rel=1e-12
        )
        assert s.loss(0.0)[1] == 0.0
        skin_depth = 1 / math.sqrt(math.pi * fx * MU0 * SIGMA_CU)
        assert 0.5 < skin_depth / t < 0.9
    assert 20e6 < solved(jlc_line("inner", 7.00, None)).skin_crossover() < 35e6
    assert 3e6 < solved(jlc_line("outer", 7.31, None)).skin_crossover() < 6e6


def test_roughness_is_the_hammerstad_jensen_factor():
    s = solved(jlc_line("inner", 7.00, None))
    f = 5e9
    skin_depth = 1 / math.sqrt(math.pi * f * MU0 * SIGMA_CU)
    smooth = s.loss(f)[0]
    assert s.loss(f, rq=0.0)[0] == smooth
    for rq in (0.3 * UM, 1.0 * UM, 3.0 * UM):
        factor = 1 + 2 / math.pi * math.atan(1.4 * (rq / skin_depth) ** 2)
        assert s.loss(f, rq=rq)[0] == pytest.approx(factor * smooth, rel=1e-12)
        assert s.loss(f, rq=rq)[1] == s.loss(f)[1]
    assert s.loss(f, rq=1.0)[0] == pytest.approx(
        2 * smooth, rel=1e-6
    )  # very rough: twice the smooth loss
    assert s.loss_db_per_inch(f, rq=1.0 * UM) > s.loss_db_per_inch(f)


# --- 5. numerics -------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "layer,w_mil,gap_mil",
    [
        ("outer", 7.31, None),
        ("outer", 5.77, 5.0),
        ("inner", 7.00, None),
        ("inner", 5.73, 5.0),
    ],
)
def test_grid_convergence(layer, w_mil, gap_mil):
    """Halving the default grid.  Measured: Z +0.07 % to +0.12 %, conductor loss +0.4 % to +0.8 %, dielectric loss < 0.03 %."""
    line = jlc_line(layer, w_mil, gap_mil)
    coarse, fine = solved(line), solve(line, default_grid(line) / 2)
    assert coarse.grid == default_grid(line) and fine.grid == coarse.grid / 2
    assert abs(fine.z0 / coarse.z0 - 1) < 0.003
    assert abs(fine.er_eff / coarse.er_eff - 1) < 0.001
    if gap_mil is not None:
        assert abs(fine.z_even / coarse.z_even - 1) < 0.003
    f = 4e9
    assert abs(fine.loss(f)[0] / coarse.loss(f)[0] - 1) < 0.02
    assert abs(fine.loss(f)[1] / coarse.loss(f)[1] - 1) < 0.002


@pytest.mark.parametrize(
    "layer,w_mil,gap_mil", [("outer", 5.77, 5.0), ("inner", 7.00, None)]
)
def test_recession_difference_is_second_order(layer, w_mil, gap_mil):
    """Why dL/dn is extrapolated from recessions of one and two grid steps instead of taken from one step.

    Against a grid four times finer, measured for the two cases: one-step
    difference +2.6 % / +2.7 % at the default grid and +1.4 % / +1.4 % at half
    of it (first order: it overstates the loss); the extrapolated difference
    -1.0 % / -1.0 % and -0.3 % / -0.2 %.
    """
    line = jlc_line(layer, w_mil, gap_mil)
    grid = default_grid(line)
    coarse, half, reference = solved(line), solve(line, grid / 2), solve(line, grid / 4)
    exact = reference.dl_dn
    for s in (coarse, half):
        assert s.dl_dn < exact < s.dl_dn_step
        assert abs(s.dl_dn - exact) < 0.5 * abs(s.dl_dn_step - exact)
    assert abs(coarse.dl_dn / exact - 1) < 0.02
    assert abs(half.dl_dn_step - exact) > 0.4 * abs(
        coarse.dl_dn_step - exact
    )  # one step: halves with the grid
    assert abs(half.dl_dn - exact) < 0.4 * abs(
        coarse.dl_dn - exact
    )  # extrapolated: better than halves


@pytest.mark.parametrize(
    "line",
    [
        Line(
            "microstrip",
            7.06 * MIL,
            1.6 * MIL,
            (Dielectric(116.4 * UM, 4.16, 0.02),),
            mask=Mask(1.0 * MIL, 0.6 * MIL),
        ),
        Line(
            "microstrip",
            5.52 * MIL,
            1.6 * MIL,
            (Dielectric(116.4 * UM, 4.16, 0.02),),
            gap=5.25 * MIL,
            mask=Mask(1.0 * MIL, 0.6 * MIL),
        ),
        Line("microstrip", 20e-3, 35 * UM, (Dielectric(100 * UM, 4.0),)),
        Line(
            "stripline",
            6.75 * MIL,
            0.6 * MIL,
            (Dielectric(300 * UM, 4.41),),
            (Dielectric(168 * UM, 3.91),),
            gap=5.25 * MIL,
        ),
    ],
)
def test_far_walls_are_far_enough(line):
    """The open boundary of a microstrip is a grounded box; doubling its distance must not matter.

    Measured change of the impedances, er_eff and dL/dn when the walls are
    moved to twice the default distance: at most 0.02 % for the microstrips,
    below 0.01 % for the side walls of the stripline.
    """
    near, far = solved(line), solve_with(line, Mesh(box=2.0))
    assert far.z0 == pytest.approx(near.z0, rel=0.001)
    assert far.er_eff == pytest.approx(near.er_eff, rel=0.001)
    assert far.dl_dn == pytest.approx(near.dl_dn, rel=0.002)
    if line.gap is not None:
        assert far.z_even == pytest.approx(near.z_even, rel=0.001)


@pytest.mark.parametrize(
    "line,box",
    [
        (symmetric_stripline(120 * UM, 320 * UM, 17.5 * UM, 4.2, 0.02), 0.6),
        (
            Line(
                "microstrip",
                7.06 * MIL,
                1.6 * MIL,
                (Dielectric(116.4 * UM, 4.16, 0.02),),
                mask=Mask(1.0 * MIL, 0.6 * MIL),
            ),
            0.07,
        ),
    ],
)
def test_stretched_grid_against_uniform_grid(line, box):
    """The default grid is stretched away from the trace; a uniform grid of the same step gives the same result.

    Same walls for both (moved in, a uniform grid cannot reach the default
    ones).  Measured, stripline / microstrip: Z -0.06 % / -0.05 %, dL/dn
    -0.01 % / -0.05 %, dielectric loss +0.06 % / +0.04 %, with 17 / 16 times
    fewer unknowns.
    """
    stretched = solve_with(line, Mesh(box=box))
    uniform = solve_with(line, Mesh(box=box, growth=1.0))
    assert uniform.unknowns > 10 * stretched.unknowns
    assert stretched.z0 == pytest.approx(uniform.z0, rel=0.002)
    assert stretched.er_eff == pytest.approx(uniform.er_eff, rel=0.001)
    assert stretched.dl_dn == pytest.approx(uniform.dl_dn, rel=0.003)
    assert stretched.loss_capacitance == pytest.approx(
        uniform.loss_capacitance, rel=0.002
    )


def test_impedance_is_smooth_in_the_width():
    """Edges lie on grid lines whatever the width: a quarter of a grid step in width changes Z, without steps.

    Measured: nine widths a quarter step apart give eight impedance
    differences of -0.0966 to -0.0938 ohms, each within 0.6 % of its neighbour.
    """
    line = jlc_line("outer", 7.31, None)
    grid = default_grid(line)
    z = [
        solve(replace(line, width=line.width + k * 0.25 * grid), grid).z0
        for k in range(9)
    ]
    steps = [b - a for a, b in zip(z[:-1], z[1:])]
    assert all(step < 0 for step in steps)
    assert all(abs(b / a - 1) < 0.03 for a, b in zip(steps[:-1], steps[1:]))


# --- structure of the solution -----------------------------------------------------------------------------------------


def test_pair_and_single_results():
    pair = solved(jlc_line("outer", 5.77, 5.0))
    assert pair.z_diff == 2 * pair.z0 and pair.z_odd == pair.z0
    assert pair.z_common == pair.z_even / 2
    assert pair.z_even > pair.z0
    assert (
        pair.er_eff_even > pair.er_eff
    )  # odd mode: more field in the air and mask above the gap
    assert pair.delay == pytest.approx(math.sqrt(pair.er_eff) / C0, rel=1e-12)
    assert pair.z0 == pytest.approx(
        math.sqrt(pair.inductance / pair.capacitance), rel=1e-12
    )
    assert pair.delay == pytest.approx(
        math.sqrt(pair.inductance * pair.capacitance), rel=1e-12
    )
    single = solved(jlc_line("outer", 7.31, None))
    assert (
        single.z_diff is None
        and single.z_even is None
        and single.z_odd is None
        and single.z_common is None
        and single.er_eff_even is None
    )
    assert 1 < single.er_eff < 4.16
    assert single.unknowns > 1000 and single.grid == default_grid(single.line)


def test_pair_far_apart_is_two_single_traces():
    """Measured: stripline below 1e-4; microstrip odd -0.12 %, even +0.15 % at a gap of 3 mm (its coupling falls off slowly)."""
    line = Line(
        "stripline",
        150 * UM,
        18 * UM,
        (Dielectric(300 * UM, 4.41, 0.015),),
        (Dielectric(168 * UM, 3.91, 0.025),),
    )
    single, pair = solved(line), solved(replace(line, gap=2e-3))
    assert pair.z0 == pytest.approx(single.z0, rel=1e-3)
    assert pair.z_even == pytest.approx(single.z0, rel=1e-3)
    assert pair.dl_dn == pytest.approx(single.dl_dn, rel=1e-3)
    assert pair.loss_capacitance == pytest.approx(single.loss_capacitance, rel=1e-3)
    line = jlc_line("outer", 7.31, None)
    single, pair = solved(line), solved(replace(line, gap=3e-3))
    assert pair.z0 < single.z0 < pair.z_even
    assert pair.z0 == pytest.approx(
        single.z0, rel=0.004
    ) and pair.z_even == pytest.approx(single.z0, rel=0.004)


def test_stripline_upside_down_is_the_same_line():
    """`below` and `above` are measured as documented: the trace is inside `above`.  Measured: identical to 1e-14."""
    line = Line(
        "stripline",
        150 * UM,
        18 * UM,
        (Dielectric(300 * UM, 4.41, 0.015),),
        (Dielectric(168 * UM, 3.91, 0.025),),
        gap=130 * UM,
    )
    flipped = replace(
        line,
        below=(Dielectric(150 * UM, 3.91, 0.025),),
        above=(Dielectric(18 * UM, 3.91, 0.025), Dielectric(300 * UM, 4.41, 0.015)),
    )
    a, b = solved(line), solved(flipped)
    for name in ("z0", "z_even", "er_eff", "dl_dn", "loss_capacitance"):
        assert getattr(a, name) == pytest.approx(getattr(b, name), rel=1e-6)
    # More dielectric of lower er on the far side must not be the same line.
    assert solved(
        replace(
            line,
            below=(Dielectric(168 * UM, 3.91, 0.025),),
            above=(Dielectric(300 * UM, 4.41, 0.015),),
        )
    ).z0 != pytest.approx(a.z0, rel=1e-3)


def test_layers_of_the_same_material_can_be_split():
    """Measured: 3e-6 in Z, 2e-4 in dL/dn (the grid gets two more lines)."""
    line = Line(
        "stripline",
        150 * UM,
        18 * UM,
        (Dielectric(300 * UM, 4.41, 0.015),),
        (Dielectric(168 * UM, 3.91, 0.025),),
        gap=130 * UM,
    )
    split = replace(
        line,
        below=(Dielectric(100 * UM, 4.41, 0.015), Dielectric(200 * UM, 4.41, 0.015)),
        above=(Dielectric(68 * UM, 3.91, 0.025), Dielectric(100 * UM, 3.91, 0.025)),
    )
    a, b = solved(line), solved(split)
    for name in ("z0", "z_even", "er_eff", "dl_dn", "loss_capacitance"):
        assert getattr(a, name) == pytest.approx(getattr(b, name), rel=1e-3)
    two = Line(
        "microstrip",
        200 * UM,
        35 * UM,
        (Dielectric(100 * UM, 3.0), Dielectric(100 * UM, 6.0)),
    )
    assert (
        solved(replace(two, below=(Dielectric(200 * UM, 6.0),))).z0
        < solved(two).z0
        < solved(replace(two, below=(Dielectric(200 * UM, 3.0),))).z0
    )


def test_solder_mask_lowers_the_impedance():
    """Measured for the 50 ohm outer trace: 53.2 ohms bare, 50.4 ohms coated; er_eff 2.93 and 3.25."""
    coated = jlc_line("outer", 7.31, None)
    bare = replace(coated, mask=None)
    assert 0.92 < solved(coated).z0 / solved(bare).z0 < 0.97
    assert solved(coated).er_eff > 1.05 * solved(bare).er_eff
    assert solved(coated).loss(4e9)[1] > solved(bare).loss(4e9)[1]
    assert solved(coated).inductance == pytest.approx(
        solved(bare).inductance, rel=1e-3
    )  # the mask is not magnetic
    nothing = solved(replace(coated, mask=Mask(0.0, 0.0)))
    assert nothing.z0 == pytest.approx(solved(bare).z0, rel=1e-9)
    thicker = solved(replace(coated, mask=Mask(2.0 * MIL, 1.2 * MIL)))
    assert thicker.z0 < solved(coated).z0


def test_width_for_single_and_pair():
    line = jlc_line("inner", 7.00, None)
    found = width_for(line, 50.0)
    assert found == replace(line, width=found.width)
    assert solve(found).z0 == pytest.approx(50.0, abs=0.25)
    pair = jlc_line("inner", 5.73, 5.0)
    found = width_for(pair, 95.0, lo=80 * UM, hi=250 * UM, tol=0.1)
    assert solve(found).z_diff == pytest.approx(95.0, abs=0.1)
    assert 80 * UM < found.width < pair.width  # narrower than the 90 ohm pair
    assert (
        width_for(
            pair,
            impedance(solve(replace(pair, width=80 * UM))),
            lo=80 * UM,
            hi=250 * UM,
        ).width
        == 80 * UM
    )


def test_width_for_reports_an_unreachable_target():
    line = jlc_line("inner", 7.00, None)
    with pytest.raises(ValueError, match="outside the range"):
        width_for(line, 150.0)
    with pytest.raises(ValueError, match="outside the range"):
        width_for(line, 10.0)


@pytest.mark.parametrize(
    "line,message",
    [
        (Line("coplanar", 1e-4, 2e-5, (Dielectric(1e-4, 4.0),)), "unknown line kind"),
        (
            Line("microstrip", 0.0, 2e-5, (Dielectric(1e-4, 4.0),)),
            "width and thickness",
        ),
        (Line("microstrip", 1e-4, 2e-5, ()), "at least one dielectric"),
        (Line("microstrip", 1e-4, 2e-5, (Dielectric(1e-4, 0.5),)), "not a dielectric"),
        (Line("microstrip", 1e-4, 2e-5, (Dielectric(1e-4, 4.0),), gap=0.0), "gap"),
        (
            Line(
                "microstrip",
                1e-4,
                2e-5,
                (Dielectric(1e-4, 4.0),),
                above=(Dielectric(1e-4, 4.0),),
            ),
            "no dielectric layers above",
        ),
        (
            Line(
                "microstrip",
                1e-4,
                2e-5,
                (Dielectric(1e-4, 4.0),),
                mask=Mask(-1e-6, 1e-6),
            ),
            "solder mask",
        ),
        (Line("stripline", 1e-4, 2e-5, (Dielectric(1e-4, 4.0),)), "thicker than"),
        (
            Line(
                "stripline",
                1e-4,
                2e-5,
                (Dielectric(1e-4, 4.0),),
                (Dielectric(1e-5, 4.0),),
            ),
            "thicker than",
        ),
        (
            Line(
                "stripline",
                1e-4,
                2e-5,
                (Dielectric(1e-4, 4.0),),
                (Dielectric(1e-4, 4.0),),
                mask=Mask(1e-5, 1e-5),
            ),
            "no solder mask",
        ),
    ],
)
def test_invalid_lines_are_rejected(line, message):
    with pytest.raises(ValueError, match=message):
        solve(line)


def test_too_coarse_a_grid_is_rejected():
    line = jlc_line("inner", 7.00, None)
    with pytest.raises(ValueError, match="too coarse"):
        solve(line, grid=line.thickness / 4)
    assert solve(line, grid=line.thickness / 5).z0 == pytest.approx(
        solved(line).z0, rel=0.01
    )
    with pytest.raises(ValueError, match="mesh"):
        solve_with(line, Mesh(growth=0.9))


# --- 6. JLCPCB's impedance calculator ----------------------------------------------------------------------------------

# Results of the fabricator's calculator for its 8-layer 1.6 mm stack-up JLC08161H-2116, with the permittivity it
# uses per layer.  W is the width at the base of the trace; the calculator's trace is a trapezoid 0.5 mil narrower
# at the top.  (target impedance in ohms, W in mil, gap in mil or None for a single-ended trace)
JLC = {
    # coated microstrip on an outer layer: 0.1164 mm prepreg, er 4.16; 1.6 mil copper; mask 1.0 mil on laminate, 0.6 mil on copper, er 3.8
    "outer": (
        (50.0, 7.31, None),
        (85.0, 6.62, 5.0),
        (90.0, 5.77, 5.0),
        (100.0, 4.36, 5.0),
    ),
    # offset stripline on an inner layer: 0.300 mm core, er 4.41, below; 0.1528 mm prepreg plus the trace, er 3.91, above; 0.6 mil copper
    "inner": (
        (50.0, 7.00, None),
        (85.0, 6.58, 5.0),
        (90.0, 5.73, 5.0),
        (100.0, 4.33, 5.0),
    ),
}
JLC_CASES = [
    (layer, target, w, gap) for layer, rows in JLC.items() for target, w, gap in rows
]
TAPER = 0.5  # mil: base width minus top width


def jlc_line(
    layer: str,
    w_mil: float,
    gap_mil: float | None,
    shrink: float = TAPER / 2,
    keep_pitch: bool = True,
) -> Line:
    """The rectangular trace that stands for JLC's trapezoid: `shrink` mil narrower than the base (default: the mean width).

    With `keep_pitch` the traces of a pair stay where they are, so the gap
    between the rectangles grows by what the width shrinks; without it the
    gap is the stated one.
    """
    width = (w_mil - shrink) * MIL
    gap = None if gap_mil is None else (gap_mil + (shrink if keep_pitch else 0.0)) * MIL
    if layer == "outer":
        return Line(
            "microstrip",
            width,
            1.6 * MIL,
            (Dielectric(116.4 * UM, 4.16, 0.02),),
            gap=gap,
            mask=Mask(1.0 * MIL, 0.6 * MIL, er=3.8),
        )
    return Line(
        "stripline",
        width,
        0.6 * MIL,
        (Dielectric(300 * UM, 4.41, 0.02),),
        (Dielectric(168.0 * UM, 3.91, 0.02),),
        gap=gap,
    )


@pytest.mark.parametrize("layer,target,w_mil,gap_mil", JLC_CASES)
def test_jlc_impedance_at_the_stated_width(layer, target, w_mil, gap_mil):
    """Mean-width rectangle on the centre line of JLC's trapezoid.

    Measured solver / JLC - 1: outer +0.88 % (50), +0.64 % (85), +0.40 % (90),
    +0.02 % (100); inner -0.05 %, +0.50 %, +0.38 %, +0.32 %.
    """
    z = impedance(solved(jlc_line(layer, w_mil, gap_mil)))
    assert z == pytest.approx(target, rel=0.015)


@pytest.mark.parametrize("layer,target,w_mil,gap_mil", JLC_CASES)
def test_jlc_impedance_with_other_readings_of_the_trapezoid(
    layer, target, w_mil, gap_mil
):
    """What the unknowns of the comparison are worth; every reading stays inside the +/- 4 % of the cross-check.

    Measured solver / JLC - 1 over the eight cases:
    mean width, stated gap between the rectangles: -1.32 % to -0.55 % for the pairs;
    base width (no taper) and stated gap: -3.18 % to -0.78 %;
    top width on the same centre line: +1.74 % to +3.61 %.
    """
    mean_gap = impedance(solved(jlc_line(layer, w_mil, gap_mil, keep_pitch=False)))
    base = impedance(solved(jlc_line(layer, w_mil, gap_mil, shrink=0.0)))
    top = impedance(solved(jlc_line(layer, w_mil, gap_mil, shrink=TAPER)))
    mean = impedance(solved(jlc_line(layer, w_mil, gap_mil)))
    assert base < mean_gap <= mean < top
    assert mean_gap == pytest.approx(target, rel=0.02)
    assert base == pytest.approx(target, rel=0.04)
    assert top == pytest.approx(target, rel=0.04)


@pytest.mark.parametrize(
    "layer,target,w_mil,gap_mil",
    [case for case in JLC_CASES if case[1] in (50.0, 100.0)],
)
def test_jlc_width_for_the_stated_impedance(layer, target, w_mil, gap_mil):
    """width_for against JLC's width (tolerance of the cross-check: 6 %).

    Measured base width, solver / JLC - 1, with tol = 0.05 ohms: outer +1.8 %
    (50), +0.1 % (100); inner -0.04 %, +0.8 %; the 85 and 90 ohm pairs, not
    repeated here to save time, +1.1 % to +1.6 %.  With the default tol of
    0.25 ohms all eight are within 2.1 %.
    """
    found = width_for(
        jlc_line(layer, w_mil, gap_mil), target, lo=75 * UM, hi=300 * UM, tol=0.05
    )
    base_width = found.width / MIL + TAPER / 2
    assert base_width == pytest.approx(w_mil, rel=0.03)
