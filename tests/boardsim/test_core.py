"""boardsim without a simulator: netlist, values, measurements, SOA, component data, part-model registry."""

from __future__ import annotations

import numpy as np
import pytest

from circuit_synth.boardsim import Board, bench, capdata, soa, values
from circuit_synth.boardsim.parts import Fidelity, PartModel, all_models, find
from circuit_synth.boardsim.parts.base import Param
from circuit_synth.boardsim.spice import measure as m
from circuit_synth.boardsim.spice.corner import Corner, monte_carlo
from circuit_synth.boardsim.spice.runner import Plot, _smaller_step

from . import helpers as h

# --- netlist and values -------------------------------------------------------------------------------------------------


def board(tmp_path, parts):
    return Board.load(h.design(tmp_path, parts) / "layouts" / "default" / "default.net")


def test_netlist_lookup(tmp_path):
    b = board(
        tmp_path,
        [*h.RC, h.resistor("R2", "1kΩ ±5%", "rc.spare", "OUT", "GND", dnp=True)],
    )
    assert b.parts["R1"].address == "rc.r"
    assert [p.ref for p in b.select("rc.*")] == ["R1", "C1"]  # not the unpopulated one
    assert [p.ref for p in b.select("rc.*", dnp=True)] == ["R1", "C1", "R2"]
    assert {p.ref for p, _pin in b.on_net("OUT")} == {"R1", "C1"}
    assert [(p.ref, far) for p, far in b.two_terminal("OUT", ("R",))] == [("R1", "VIN")]
    assert Board.is_ground("GND") and not Board.is_ground("OUT")
    with pytest.raises(KeyError):
        b.at("nowhere")


@pytest.mark.parametrize(
    "text,prefix,nominal,tol,unit",
    [
        ("10kΩ ±1%", "R", 10e3, 0.01, "ohm"),
        ("4.7kΩ", "R", 4.7e3, None, "ohm"),
        ("100nF ±10% 50V X7R", "C", 100e-9, 0.10, "F"),
        ("22µF 10V X5R", "C", 22e-6, None, "F"),
        ("1µH 7.2A", "L", 1e-6, None, "H"),
    ],
)
def test_values_parse(text, prefix, nominal, tol, unit):
    v = values.parse(text, prefix)
    assert v.nominal == pytest.approx(nominal)
    assert v.unit == unit
    if tol is not None:
        assert v.tol == pytest.approx(tol)
        assert v.lo == pytest.approx(nominal * (1 - tol)) and v.hi == pytest.approx(
            nominal * (1 + tol)
        )


def test_fmt_engineering_notation():
    assert values.fmt(4.7e-9, "F") == "4.7 nF"
    assert values.fmt(0, "V") == "0 V"
    assert values.fmt(12.016, "V") == "12 V"
    assert values.fmt(1.5e6, "Hz") == "1.5 MHz"


# --- corners ------------------------------------------------------------------------------------------------------------


def test_corner_picks_sides_and_overrides():
    assert Corner("lo", passives="lo").passive(
        "R1", "a.r", 100.0, 0.01
    ) == pytest.approx(99.0)
    assert Corner("hi", passives="hi").passive(
        "R1", "a.r", 100.0, 0.01
    ) == pytest.approx(101.0)
    assert Corner("x", overrides={"a.r": "hi"}).passive(
        "R1", "a.r", 100.0, 0.01
    ) == pytest.approx(101.0)
    assert Corner("x", overrides={"R1": 47.0}).passive("R1", "a.r", 100.0, 0.01) == 47.0


def test_monte_carlo_is_reproducible_and_inside_tolerance():
    a, b = monte_carlo(5, seed=3), monte_carlo(5, seed=3)
    draws = [c.passive("R1", "a.r", 100.0, 0.05) for c in a]
    assert draws == [c.passive("R1", "a.r", 100.0, 0.05) for c in b]
    assert len(set(draws)) == 5 and all(95.0 <= d <= 105.0 for d in draws)
    assert draws != [
        c.passive("R1", "a.r", 100.0, 0.05) for c in monte_carlo(5, seed=4)
    ]


# --- measurements -------------------------------------------------------------------------------------------------------


def ramp_plot():
    t = np.linspace(0.0, 1.0, 1001)
    return Plot(
        "Transient Analysis", t, {"v(a)": t * 10.0, "v(b)": np.sin(2 * np.pi * 5 * t)}
    )


def test_measure_levels_and_crossings():
    p = ramp_plot()
    assert m.at(p, "a", 0.25) == pytest.approx(2.5)
    assert m.cross(p, "a", 5.0) == pytest.approx(0.5, abs=1e-6)
    assert m.cross(p, "a", 20.0) is None
    ups = m.crossings(p, "b", 0.0, rising=True, after=0.01)
    assert ups == pytest.approx([0.2, 0.4, 0.6, 0.8], abs=1e-3)
    assert m.cross(p, "b", 0.0, rising=False, n=2) == pytest.approx(0.3, abs=1e-3)
    assert m.vmax(p, "b", 0.0, 0.2) == pytest.approx(1.0, abs=1e-3) and m.vmin(
        p, "b"
    ) == pytest.approx(-1.0, abs=1e-3)
    assert m.average(p, "a") == pytest.approx(5.0, rel=1e-3)
    assert m.rms(p, "b") == pytest.approx(2**-0.5, rel=1e-3)
    assert m.ripple(p, "b") == pytest.approx(2.0, abs=1e-3)
    assert m.integral(p, "a", 0.0, 1.0) == pytest.approx(5.0, rel=1e-3)
    assert m.settled(p, "a", 10.0, 1.0) == pytest.approx(0.9, abs=2e-3)


def test_margins_of_a_known_loop():
    """Integrator with a pole at 10 kHz and unity gain at 1 kHz: phase margin 90 - atan(0.1) = 84.3 degrees."""
    f = np.logspace(1, 7, 1201)
    loop = (1e3 / (1j * f)) / (1 + 1j * f / 1e4)
    got = m.margins(f, loop)
    assert got["fc"] == pytest.approx(995.0, rel=0.01)
    assert got["pm"] == pytest.approx(84.3, abs=0.3)
    assert got["gm"] is None  # the phase never reaches -180 degrees


def test_margins_gain_margin():
    """Three equal poles at 1 kHz, DC gain 4: phase is -180 degrees at sqrt(3) kHz, where the gain is 4 / 8."""
    f = np.logspace(1, 6, 2001)
    loop = 4.0 / (1 + 1j * f / 1e3) ** 3
    got = m.margins(f, loop)
    assert got["f180"] == pytest.approx(1732.0, rel=0.01)
    assert got["gm"] == pytest.approx(6.02, abs=0.1)


def test_smaller_step_rewrites_the_transient_line():
    deck = "* x\n.tran 10u 6m\n.end\n"
    out = _smaller_step(deck, 0.25)
    assert out is not None and ".tran 2.5e-06 6m" in out.replace("2.5u", "2.5e-06")
    assert _smaller_step("* no transient\n.ac dec 10 1 1k\n.end\n", 0.25) is None


# --- safe operating area ------------------------------------------------------------------------------------------------

# 100 W for 1 ms, 31.6 W for 10 ms (a thermal impedance that grows with the square root of time), 1 W at DC, at every voltage
RATINGS = {
    "tj_max": 150.0,
    "soa": {
        "tc": 25.0,
        "curves": {
            1e-3: [(1.0, 100.0), (100.0, 1.0)],
            10e-3: [(1.0, 31.6228), (100.0, 0.316228)],
            "dc": [(1.0, 1.0), (100.0, 0.01)],
        },
    },
}


def rectangle(width, volts, amps, tail=0.05):
    t = np.array([0.0, 1e-9, width, width + 1e-9, width + tail])
    i = np.array([0.0, amps, amps, 0.0, 0.0])
    return t, np.full_like(t, volts), i


def test_soa_limit_interpolates_and_derates():
    assert soa.limit(RATINGS, 10.0, 1e-3) == pytest.approx(10.0)
    assert soa.limit(RATINGS, 10.0, None) == pytest.approx(0.1)
    assert soa.limit(RATINGS, 10.0, 10**-2.5) == pytest.approx(
        10**0.75, rel=1e-5
    )  # halfway between the lines, log-log
    assert soa.limit(RATINGS, 10.0, 1e-3, tc=87.5) == pytest.approx(5.0)


@pytest.mark.parametrize("width,amps", [(1e-3, 10.0), (10e-3, 3.16228)])
def test_soa_rectangle_on_a_line_is_at_the_limit(width, amps):
    s = soa.assess(*rectangle(width, 10.0, amps), RATINGS)
    assert s.pulse == pytest.approx(1.0, rel=0.02)
    assert s.rect == pytest.approx(1.0, rel=0.02)
    assert s.energy == pytest.approx(10.0 * amps * width, rel=1e-3)
    assert s.dc == pytest.approx(amps / 0.1, rel=1e-6)
    assert s.over_dc == pytest.approx(width, rel=0.01) and s.longest == 10e-3


def test_soa_half_the_current_is_half_the_stress_and_two_pulses_add():
    one = soa.assess(*rectangle(1e-3, 10.0, 5.0), RATINGS)
    assert one.pulse == pytest.approx(0.5, rel=0.02)
    t = np.array(
        [
            0.0,
            1e-9,
            1e-3,
            1e-3 + 1e-9,
            1.2e-3,
            1.2e-3 + 1e-9,
            2.2e-3,
            2.2e-3 + 1e-9,
            0.05,
        ]
    )
    i = np.array([0.0, 5.0, 5.0, 0.0, 0.0, 5.0, 5.0, 0.0, 0.0])
    two = soa.assess(t, np.full_like(t, 10.0), i, RATINGS)
    # At the end of the second pulse the first still counts with 0.5 (sqrt(2.2) - sqrt(1.2)) = 0.194: remembered in part.
    assert two.pulse == pytest.approx(0.694, abs=0.01)


def test_soa_quiet_waveform_has_no_stress():
    t = np.linspace(0, 1, 11)
    s = soa.assess(t, np.full_like(t, 1e-3), np.full_like(t, 0.1), RATINGS)
    assert s.pulse == 0.0 and s.dc == 0.0 and s.over_dc == 0.0


class FakeBench:
    def __init__(self):
        self.rows = []

    def check(self, name, value, **kw):
        self.rows.append(("check", name, value, kw))

    def info(self, name, value, unit="", note=""):
        self.rows.append(("info", name, value, {}))


def test_soa_report_warns_on_the_dc_line_only_beyond_the_drawn_pulse_lines():
    short, long = FakeBench(), FakeBench()
    soa.report(short, soa.assess(*rectangle(1e-3, 10.0, 5.0), RATINGS), "fet", "src")
    soa.report(
        long, soa.assess(*rectangle(50e-3, 10.0, 0.2, tail=0.5), RATINGS), "fet", "src"
    )
    assert [kind for kind, *_ in short.rows] == ["check", "info", "info"]
    assert [kind for kind, *_ in long.rows] == ["check", "check", "info"]
    assert long.rows[1][3]["warn"] is True and long.rows[1][2] == pytest.approx(
        2.0, rel=1e-3
    )


# --- component data -----------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("mpn", ["ADL32VHC-150M", "ADL2012-1R5M-T01"])
def test_rf_inductor_model_follows_the_data_sheet_chart(mpn):
    data = capdata.INDUCTORS[mpn]
    rf = data.rf
    worst = max(abs(abs(rf.impedance(f, rs=data.dcr)) / z - 1.0) for f, z in rf.chart)
    assert worst <= rf.fit + 0.005
    # an inductor at low frequency, a capacitor far above self-resonance
    assert abs(rf.impedance(1e5)) == pytest.approx(
        2 * np.pi * 1e5 * (rf.la + rf.lb), rel=0.02
    )
    assert abs(rf.impedance(1e11)) == pytest.approx(
        1 / (2 * np.pi * 1e11 * rf.cp), rel=0.05
    )


def test_inductor_derating_with_current():
    data = capdata.InductorData(
        0.1, 0.12, isat=1.0, irms=1.0, srf=1e8, tol=0.2, source="test", isat_drop=0.3
    )
    assert data.derating(0.0) == 1.0
    assert data.derating(1.0) == pytest.approx(0.7)
    assert data.derating(0.5) == pytest.approx(1 - 0.3 * 0.25)
    assert data.derating(10.0) == 0.2  # never below a fifth


def test_class2_capacitor_loses_capacitance_with_bias(tmp_path):
    b = board(
        tmp_path,
        [
            h.capacitor("C1", "22µF 25V X5R", "a.c", "V"),
            h.capacitor("C2", "100pF 50V C0G", "a.c2", "V"),
        ],
    )
    x5r, c0g = b.parts["C1"], b.parts["C2"]
    full, _why = capdata.bias_factor(x5r, values.of(x5r), 0.0)
    biased, _why = capdata.bias_factor(x5r, values.of(x5r), 12.0)
    assert full == pytest.approx(1.0, abs=0.05) and biased < 0.8
    assert capdata.bias_factor(c0g, values.of(c0g), 25.0)[0] == pytest.approx(1.0)
    assert capdata.esl(values.of(x5r)) == capdata.ESL["ceramic"]


@pytest.mark.parametrize("mpn", sorted(k for k, v in capdata.CAPS.items() if v.bias))
def test_bias_curves_start_at_the_full_value_and_only_fall_to_the_rated_voltage(mpn):
    data = capdata.CAPS[mpn]
    curve = data.bias
    assert curve.volts[0] == 0 and curve.fraction[0] == pytest.approx(1.0)
    assert list(curve.volts) == sorted(curve.volts)
    if data.rated:
        assert curve.volts[-1] <= 1.2 * data.rated  # KEMET's model runs past the rating
    # a class II part may gain a point or two at a volt of bias, then only loses
    assert max(curve.fraction) <= 1.02
    falling = [f for v, f in zip(curve.volts, curve.fraction) if v >= 2.0]
    assert falling == sorted(falling, reverse=True)
    assert 0.03 < curve.fraction[-1] < 0.9


@pytest.mark.parametrize(
    "mpn,volts,left",
    [
        # (part, DC voltage, capacitance left in uF): the makers' numbers at the voltages the Thor carrier uses them at
        (
            "CL10A106MA8NRNC",
            12.4,
            1.69,
        ),  # 10 uF 25 V 0603 on a 12 V camera supply output
        ("CL10A226MP8NUNE", 1.8, 16.2),  # 22 uF 10 V 0603 on 1.8 V
        ("CL10A226MP8NUNE", 5.0, 6.89),  # ... and on 5 V
        ("CL32B106KBJNNNE", 24.0, 4.42),  # 10 uF 50 V 1210 on a 24 V input
        ("CL21B106KOQNNNE", 5.0, 5.16),  # 10 uF 16 V X7R 0805 on USB VBUS
        # 10 uF 10 V 0603 +/-20 % on the outputs of a 1.8 V and a 1.2 V buck, and on a 5 V port
        ("CL10A106MP8NNNC", 1.8, 7.114),
        ("CL10A106MP8NNNC", 1.2, 8.479),
        ("CL10A106MP8NNNC", 5.0, 2.829),
        # the Jetson carriers' supply alternates (2026-12-04): 22 uF 0603 on 3.3 V and 5 V, 10 uF 0603 on 1.8 V and 5 V
        ("GRM187R61A226ME15D", 3.3, 8.914),
        ("GRM187R61A226ME15D", 5.0, 5.551),
        ("CC0603KRX5R6BB106", 1.8, 8.149),
        ("CC0603KRX5R6BB106", 5.0, 3.739),
    ],
)
def test_capacitance_left_under_bias(mpn, volts, left):
    data = capdata.CAPS[mpn]
    assert data.nominal * data.bias.at(volts) * 1e6 == pytest.approx(left, rel=0.01)


def test_the_20_percent_part_of_a_series_has_the_makers_curve_and_its_own_tolerance(
    tmp_path,
):
    """CL10A106MP8NNNC beside CL10A106KP8NNNC: the maker's typical data is the same, the tolerance is not.

    A part number without an entry falls back on the generic curve of its dielectric, which keeps more
    capacitance under bias than this series does: an order code that differs in one letter must not get it.
    """
    b = board(
        tmp_path,
        [
            h.capacitor("C1", "10µF 10V X5R", "a.k", "V", mpn="CL10A106KP8NNNC"),
            h.capacitor("C2", "10µF 10V X5R", "a.m", "V", mpn="CL10A106MP8NNNC"),
            h.capacitor("C3", "10µF 10V X5R", "a.x", "V", mpn="NO-SUCH-10UF-PART"),
        ],
    )
    k, m20, unknown = b.parts["C1"], b.parts["C2"], b.parts["C3"]
    assert capdata.tolerance(k, values.of(k)) == 0.10
    assert capdata.tolerance(m20, values.of(m20)) == 0.20
    for volts in (1.0, 1.2, 1.8, 3.3, 5.0, 10.0):
        left_k, _why = capdata.bias_factor(k, values.of(k), volts)
        left_m, why = capdata.bias_factor(m20, values.of(m20), volts)
        assert left_m == left_k and why.endswith("(maker)")
    left, why = capdata.bias_factor(unknown, values.of(unknown), 1.8)
    assert why.endswith("(generic)")
    assert left > capdata.bias_factor(m20, values.of(m20), 1.8)[0] + 0.1
    data, k_data = capdata.CAPS["CL10A106MP8NNNC"], capdata.CAPS["CL10A106KP8NNNC"]
    assert data.esr == k_data.esr == 3.58e-3
    assert (data.nominal, data.rated) == (k_data.nominal, k_data.rated) == (10e-6, 10)
    assert capdata.esr(m20, values.of(m20)) == capdata.esr(k, values.of(k))


def test_inductor_table_saturation_points():
    small, tall = capdata.INDUCTORS["74438356010"], capdata.INDUCTORS["74438357010"]
    # WE-MAPI 4020 and 4030, 1 uH: the 10 % point of the taller part lies above the TLV62585's highest peak current
    assert (
        small.isat == 5.3
        and tall.isat == 6.2
        and small.isat_drop == tall.isat_drop == 0.1
    )
    assert tall.derating(5.4) > 0.92 > small.derating(5.4) - 0.03
    assert tall.dcr < small.dcr and tall.dcr_max < small.dcr_max


# --- part models --------------------------------------------------------------------------------------------------------

MODELS = all_models()


def test_model_registry_is_not_empty_and_names_are_unique():
    names = [mod.name for mod in MODELS]
    assert len(names) >= 40 and len(set(names)) == len(names)


@pytest.mark.parametrize("model", MODELS, ids=lambda mod: mod.name)
def test_model_states_its_source_and_spread(model):
    assert isinstance(model, PartModel)
    assert model.doc.strip(), "every model names the data sheet it was written from"
    assert model.summary.strip()
    for key, par in model.params.items():
        assert par.lo <= par.typ <= par.hi, key
        assert par.source.strip(), f"{key}: where the spread comes from"
    simulated = type(model).spice is not PartModel.spice
    if simulated:
        fid = model.fidelity
        assert isinstance(fid, Fidelity) and fid.kind
        assert (
            fid.captures and fid.omits
        ), "a simulated model says what it captures and what it leaves out"
        assert (
            fid.origin.strip()
        ), "and where it comes from (written here from the data sheet, or a vendor model and its licence)"


def test_tracking_parameter_shares_the_draw_of_its_leader():
    rising = Param.of(1.0, 1.2, 1.4)
    falling = Param.of(0.9, 1.1, 1.3, tracks="rising")
    alone = Param.of(0.9, 1.1, 1.3)
    apart = 0
    for corner in monte_carlo(200, seed=3):
        up = corner.param("u1", "rising", rising)
        down = corner.param("u1", "falling", falling)
        assert down == pytest.approx(up - 0.1)  # the same place in its own range
        apart += corner.param("u1", "falling", alone) > up
    assert (
        apart > 10
    )  # drawn on its own, the falling threshold often ends above the rising one
    # corners and overrides are untouched by the tracking
    assert Corner("lo", "lo", "lo").param("u1", "falling", falling) == 0.9
    assert (
        Corner("x", overrides={"u1:falling": 1.0}).param("u1", "falling", falling)
        == 1.0
    )


@pytest.mark.parametrize("model", all_models(), ids=lambda model: model.name)
def test_threshold_pairs_keep_their_order_in_every_draw(model):
    pairs = [(key, spec) for key, spec in model.params.items() if spec.tracks]
    for key, spec in pairs:
        leader = model.params[
            spec.tracks
        ]  # the leader is a parameter of the same model
        assert not leader.tracks
        sign = spec.typ - leader.typ
        assert sign != 0
        for corner in monte_carlo(50, seed=1):
            diff = corner.param("u", key, spec) - corner.param("u", spec.tracks, leader)
            assert diff * sign > 0


def test_find_matches_by_part_number(tmp_path):
    b = board(
        tmp_path,
        [
            h.part("U1", "TLV62585P", "a.u", {"1": ("FB", "FB")}, mpn="TLV62585PDRLR"),
            h.resistor("R1", "1k", "a.r", "FB", "GND"),
        ],
    )
    assert find(b.parts["U1"]).name.startswith("TLV62585")
    assert find(b.parts["R1"]) is None


# --- measurements ---------------------------------------------------------------------------------------------------------


def _plot(x, y):
    return Plot("Transient Analysis", np.asarray(x), {"v(out)": np.asarray(y)})


def test_heading_for_extrapolates_an_exponential_approach():
    t = np.linspace(0, 1.4, 1401)
    p = _plot(
        t, 0.96 * (1 - np.exp(-t / 1.7))
    )  # 0.54 at the end of the run, on its way to 0.96
    assert m.at(p, "out", 1.4) == pytest.approx(0.54, abs=0.01)
    assert m.heading_for(p, "out", 0.6, 1.4) == pytest.approx(0.96, rel=0.01)


def test_heading_for_returns_the_last_value_of_what_has_settled_or_runs_away():
    t = np.linspace(0, 1.0, 1001)
    assert m.heading_for(
        _plot(t, np.full_like(t, 3.3)), "out", 0.2, 1.0
    ) == pytest.approx(3.3)
    assert m.heading_for(_plot(t, 2.0 * t), "out", 0.2, 1.0) == pytest.approx(
        2.0
    )  # a ramp has no limit
    assert m.heading_for(_plot(t, np.exp(3 * t)), "out", 0.2, 1.0) == pytest.approx(
        np.exp(3.0)
    )


def test_tally_says_which_settings_the_failing_runs_share():
    every = [
        f"vin={vin} load={load} {corner}"
        for vin in (18, 30)
        for load in ("idle", "full")
        for corner in ("typ", "lo", "mc1", "mc2")
    ]
    failed = [x for x in every if "load=idle" in x and not x.endswith(" lo")]
    assert bench._tally(failed, every) == (
        "vin=18: 3 of 8, vin=30: 3 of 8; load=idle: 6 of 8, load=full: 0 of 8; "
        "typ: 2 of 4, lo: 0 of 4, Monte Carlo: 4 of 8"
    )


def test_tally_of_runs_without_a_sweep_counts_the_corners():
    every = ["typ", "lo", "hi", "mc1", "mc2", "mc3"]
    assert bench._tally(["hi", "mc2"], every) == (
        "typ: 0 of 1, lo: 0 of 1, hi: 1 of 1, Monte Carlo: 1 of 3"
    )
