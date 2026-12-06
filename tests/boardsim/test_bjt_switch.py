"""A bipolar transistor that switches a rail onto a net, in the netlist checks.

The board is the smallest one with the question in it: a PNP (BC856B) with
its emitter on the input rail ``VIN`` and its base through 100 kOhm on
``VSW``, a second rail that can be below the first.  Its collector feeds a
divider (200 kOhm over 49.9 kOhm) to the gate of a grounded-source BSS138P
whose drain pulls an enable divider low.

* Without the transistor as a source, the gate's level is that of its
  pull-down, 0 V, and "gate drive when on" fails on a circuit that works.
* With it (``Bjt.high_side``), the collector's net sits at the rail less
  VCE(sat) while the transistor is on, the gate at a fifth of that; with it
  off, its cut-off current into the divider is the gate's off level.
* The transistor's own rows hold it against its data sheet (onsemi
  BC856ALT1/D): VCEO, the saturation test point, the leakage across the
  base resistor.
"""

from __future__ import annotations

import pytest

from circuit_synth.boardsim import Analysis, Board, checks, load_config
from circuit_synth.boardsim.parts import HighSide
from circuit_synth.boardsim.parts import find as find_model
from circuit_synth.boardsim.results import FAIL, PASS, WARN

from . import helpers as h

TOML = """
[inputs.VIN]
min = 18.0
nom = 24.0
max = {vmax}
source = "test"

[inputs.VSW]
min = 18.0
nom = 24.0
max = {vmax}
source = "test"
"""

DIVIDER = 49.9 / (200.0 + 49.9)


def pnp(base: str = "IL_B", emitter: str = "VIN", collector: str = "IL_C") -> dict:
    """A BC856B in SOT-23: 1 base, 2 emitter, 3 collector (BC856ALT1/D, page 1)."""
    return h.part(
        "Q1",
        "SBC856B",
        "q_il",
        {"1": ("B", base), "2": ("E", emitter), "3": ("C", collector)},
        mpn="SBC856BLT1G",
    )


def board(
    r_base: str = "100kΩ ±1%",
    base_to: str = "VSW",
    pull_down: bool = True,
    r_load: str | None = None,
    transistor: dict | None = None,
    extra: list[dict] | None = None,
) -> list[dict]:
    parts = [
        transistor or pnp(),
        h.resistor("R1", r_base, "r_b", "IL_B", base_to),
        h.resistor("R2", "200kΩ ±1%", "r_g", "IL_C", "IL_G"),
        h.capacitor("C1", "1.5nF 50V X7R", "c_g", "IL_G"),
        h.part(
            "Q2",
            "BSS138P",
            "q_en",
            {"1": ("G", "IL_G"), "2": ("S", "GND"), "3": ("D", "EN")},
            mpn="BSS138P,215",
        ),
        h.resistor("R4", "200kΩ ±1%", "r_en_top", "EN", "VIN"),
        h.resistor("R5", "13.3kΩ ±1%", "r_en_bot", "EN", "GND"),
        *(extra or []),
    ]
    if pull_down:
        parts.append(h.resistor("R3", "49.9kΩ ±1%", "r_gpd", "IL_G", "GND"))
    if r_load:
        parts.append(h.resistor("R6", r_load, "r_load", "IL_C", "GND"))
    return parts


def analysis(tmp_path, parts, vmax: float = 30.0):
    config = load_config(h.design(tmp_path, parts, TOML.format(vmax=vmax)))
    return Analysis(Board.load(config.netlist), config)


def run(tmp_path, parts, vmax: float = 30.0):
    return checks.run(analysis(tmp_path, parts, vmax), only="config").rows


def find(rows, text):
    got = [r for r in rows if text in r.name]
    assert got, f"no row with {text!r} in {[r.name for r in rows]}"
    return got[0]


def names(rows, ref):
    return [r.name.split(": ", 1)[1] for r in rows if r.name.startswith(f"{ref} ")]


# --- the model -----------------------------------------------------------------------------------------------------------


def test_bc856b_carries_the_data_sheet_figures_of_a_switch(tmp_path):
    an = analysis(tmp_path, board())
    model = find_model(an.board.parts["Q1"])
    assert model.name == "BC856B" and "BC856ALT1/D" in model.doc and model.kind == "pnp"
    r = model.ratings
    # BC856ALT1/D, ON characteristics: VCE(sat) 0.3 V max at IC = 10 mA, IB = 0.5 mA; VBE(on) 0.82 V max at 10 mA.
    assert (r["vce_sat"], r["vce_sat_ic"], r["vce_sat_gain"], r["vbe_max"]) == (0.3, 0.010, 20.0, 0.82)
    # OFF characteristics: ICBO 15 nA max at VCB = 30 V, 4 uA at 150 degC; maximum ratings: VCEO 65 V (BC856).
    assert (r["icbo_max"], r["icbo_max_150c"], r["vceo"]) == (15e-9, 4e-6, 65)


def test_a_pnp_from_a_rail_is_a_switch_onto_its_collector_net(tmp_path):
    an = analysis(tmp_path, board())
    part = an.board.parts["Q1"]
    (one,) = find_model(part).high_side(part, an)
    assert isinstance(one, HighSide)
    assert (one.net, one.supply, one.pin, one.control) == ("IL_C", "VIN", "C", "IL_B")
    assert (one.drop, one.i_max, one.leak) == (0.3, 0.010, 4e-6)
    assert list(an.high_sides()) == ["IL_C"]


@pytest.mark.parametrize(
    "parts, why",
    [
        (board(base_to="VIN"), "the base resistor ends on the emitter's own rail: never on"),
        (board(transistor=pnp(emitter="E_NET")), "the emitter is on no rail"),
        (board(transistor=pnp(base="IL_C")), "the base is on the collector: a diode, no switch"),
        (
            board(
                base_to="VIN_F",
                extra=[h.part("FB1", "600R@100MHz", "fb", {"1": "VIN", "2": "VIN_F"})],
            ),
            "the base resistor ends on a copy of the emitter's rail behind a ferrite",
        ),
    ],
)
def test_a_pnp_that_cannot_turn_on_is_no_switch(tmp_path, parts, why):
    an = analysis(tmp_path, parts)
    assert an.high_sides() == {}, why
    assert an.off_level("IL_G") is None


def test_a_grounded_emitter_npn_stays_an_open_collector_output(tmp_path):
    npn = h.part("Q1", "MMBT3904", "q_n", {"1": "IL_B", "2": "GND", "3": "IL_C"}, mpn="MMBT3904LT1G")
    an = analysis(tmp_path, board(transistor=npn))
    assert an.high_sides() == {}
    assert [p.ref for p, _pin, _spec in an.use("IL_C").open_drain] == ["Q1"]


# --- levels and sources --------------------------------------------------------------------------------------------------


def test_the_collector_net_sits_at_the_rail_less_the_saturation_voltage(tmp_path):
    an = analysis(tmp_path, board())
    level = an.level("IL_C")
    assert (level.vmin, level.vnom, level.vmax) == (pytest.approx(17.7), 24.0, 30.0)
    assert level.how == "switch Q1.C from VIN" and level.rails == {"VIN"}
    gate = an.level("IL_G")
    assert gate.how == "resistors" and gate.rails == {"VIN"}
    assert gate.vmin == pytest.approx(17.7 * DIVIDER) and gate.vmax == pytest.approx(30.0 * DIVIDER)
    # The switch is no resistor: the pulls of the net are what they were.
    assert [(other, ohms) for other, ohms, _who in an.pulls("IL_C")] == [("IL_G", 200e3)]


def test_the_rail_is_a_source_of_the_collector_net(tmp_path):
    an = analysis(tmp_path, board())
    (src,) = an.sources("IL_C")
    assert (src.rail, src.ohms) == ("VIN", pytest.approx(30.0))  # 0.3 V at 10 mA
    assert src.text == "switch Q1.C (SBC856B) from VIN"


def test_without_a_switch_the_gate_sits_at_its_pull_down(tmp_path):
    an = analysis(tmp_path, board(base_to="VIN"))
    assert an.level("IL_G").vmax == 0.0 and an.sources("IL_C") == []


def test_off_the_cut_off_current_flows_into_the_resistors_behind_the_switch(tmp_path):
    an = analysis(tmp_path, board())
    volts, switches = an.off_level("IL_G")
    # 4 uA into 200 kOhm + 49.9 kOhm: 0.2 V across the 49.9 kOhm at the gate, 1.0 V on the collector.
    assert volts == pytest.approx(4e-6 * 49.9e3)
    assert [p.ref for p, _hs in switches] == ["Q1"]
    assert an.off_level("IL_C")[0] == pytest.approx(4e-6 * 249.9e3)
    # A net the switch does not feed has no off level.
    assert an.off_level("EN") is None and an.off_level("IL_B") is None
    # Nothing to ground behind the switch: the nets float while it is off.
    floating = analysis(tmp_path / "f", board(pull_down=False))
    assert floating.off_level("IL_G")[0] is None and floating.off_level("IL_C")[0] is None
    assert floating.level("IL_G").vmax == pytest.approx(30.0)


# --- the rows ------------------------------------------------------------------------------------------------------------


def test_gate_drive_of_the_fet_behind_the_switch_is_judged_on_the_divider_level(tmp_path):
    rows = run(tmp_path, board())
    drive = find(rows, "Q2 BSS138P (q_en): gate drive when on")
    # 17.7 V x 49.9 / 249.9 = 3.53 V, above the 1.5 V highest threshold; the drain carries 30 V / 200 kOhm = 150 uA.
    assert drive.status == PASS and "gate at 3.53 V or more" in drive.value and "150 µA" in drive.value
    assert "1.5 V, the highest threshold" in drive.limit
    rating = find(rows, "Q2 BSS138P (q_en): gate-source voltage")
    assert rating.status == PASS and rating.value == "up to 6.0 V" and rating.limit == "<= 20 V"
    off = find(rows, "Q2 BSS138P (q_en): gate level when off")
    assert off.status == PASS and off.value.startswith("up to 0.20 V (cut-off current of Q1 SBC856B, 4 µA (ICBO at 150 °C)")
    assert off.limit.startswith("<= 0.6 V")


def test_the_gate_rating_fails_when_the_divider_puts_too_much_on_it(tmp_path):
    # 49.9 kOhm over 13.3 kOhm instead: 30 V x 200 / 213.3 would be 28 V on a 20 V gate.
    parts = [p for p in board() if p["ref"] not in ("R2", "R3")]
    parts += [
        h.resistor("R2", "13.3kΩ ±1%", "r_g", "IL_C", "IL_G"),
        h.resistor("R3", "200kΩ ±1%", "r_gpd", "IL_G", "GND"),
    ]
    rating = find(run(tmp_path, parts), "Q2 BSS138P (q_en): gate-source voltage")
    assert rating.status == FAIL and rating.value == "up to 28.1 V"


def test_a_transistor_that_never_turns_on_leaves_the_gate_row_failing(tmp_path):
    drive = find(run(tmp_path, board(base_to="VIN")), "gate drive when on")
    assert drive.status == FAIL and "gate at 0.00 V" in drive.value
    assert names(run(tmp_path / "b", board(base_to="VIN")), "Q1") == []


def test_a_gate_with_no_pull_down_behind_the_switch_fails_when_off(tmp_path):
    off = find(run(tmp_path, board(pull_down=False)), "Q2 BSS138P (q_en): gate level when off")
    assert off.status == FAIL and off.value == "nothing holds the gate low while Q1 SBC856B is off"
    assert off.fix == "a resistor from the gate to ground"


def test_the_transistor_is_held_against_its_data_sheet(tmp_path):
    rows = run(tmp_path, board())
    assert names(rows, "Q1") == [
        "collector-emitter voltage",
        "saturation when on",
        "off while its base is not pulled",
    ]
    vce = find(rows, "Q1 SBC856B (q_il): collector-emitter voltage")
    assert vce.status == PASS and vce.value.startswith("up to 30.0 V (VIN") and vce.limit == "<= 65 V"
    sat = find(rows, "Q1 SBC856B (q_il): saturation when on")
    # IC = 30 V / 249.9 kOhm = 120 uA; IB = (18 V - 0.82 V) / 100 kOhm = 172 uA; at 18 V the ratio is 70.8 / 172 = 0.41.
    assert sat.status == PASS
    assert sat.value == (
        "collector current 120 µA (R2 200 kΩ); base current 172 µA (R1 100 kΩ with VSW at 0 V): IC/IB = 0.41"
    )
    assert sat.limit == "IC <= 10 mA and IC/IB <= 20, where VCE(sat) <= 0.3 V is stated"
    # IC/IB = 20 needs 0.82 V + 6 uA x 100 kOhm between the two rails.
    assert "IC/IB = 20 is reached with 1.42 V between the two" in sat.note
    off = find(rows, "Q1 SBC856B (q_il): off while its base is not pulled")
    assert off.status == PASS
    assert off.value == (
        "cut-off current up to 15 nA at 25 °C: 1.5 mV across R1 100 kΩ at the base; with the 4 µA of 150 °C: 400 mV"
    )
    assert off.limit.startswith("base-emitter voltage <= 0.4 V at 25 °C")


def test_collector_emitter_voltage_fails_above_vceo(tmp_path):
    vce = find(run(tmp_path, board(), vmax=70.0), "collector-emitter voltage")
    assert vce.status == FAIL and vce.value.startswith("up to 70.0 V")


@pytest.mark.parametrize(
    "r_base, r_load, status, ratio",
    [
        ("100kΩ ±1%", None, PASS, "0.41"),
        # 1.72 uA of base current for 70.8 uA: outside the saturation test point, inside the lowest gain of 220.
        ("10MΩ ±1%", None, WARN, "41"),
        # 0.17 uA of base current: not even the lowest gain saturates it.
        ("100MΩ ±1%", None, FAIL, "4.1e+02"),
        # 30 V across 1 kOhm: 30 mA, above the 10 mA up to which VCE(sat) is stated.
        ("1kΩ ±1%", "1kΩ ±1%", FAIL, "1"),
    ],
)
def test_saturation_is_judged_at_the_data_sheets_test_point(tmp_path, r_base, r_load, status, ratio):
    sat = find(run(tmp_path, board(r_base=r_base, r_load=r_load)), "saturation when on")
    assert sat.status == status and sat.value.endswith(f"IC/IB = {ratio}")
    if status != PASS:
        assert sat.fix == "a smaller base resistor"


def test_leakage_across_a_large_base_resistor_fails(tmp_path):
    # 15 nA x 47 MOhm = 0.7 V of forward bias at 25 degC: the transistor does not stay off.
    off = find(run(tmp_path, board(r_base="47MΩ ±1%")), "off while its base is not pulled")
    assert off.status == FAIL and "705 mV across R1 47 MΩ" in off.value


def test_a_150_v_pnp_is_judged_on_its_own_data_sheet(tmp_path):
    # onsemi MMBT5401LT1/D: VCEO 150 V; VCE(sat) 0.5 V max at IC = 50 mA, IB = 5 mA; VBE(sat) 1.0 V max;
    # ICBO 50 nA max at 25 degC and 50 uA at 100 degC (the BC856B's hot figure is at 150 degC).
    q = h.part(
        "Q1",
        "MMBT5401",
        "q_il",
        {"1": ("B", "IL_B"), "2": ("E", "VIN"), "3": ("C", "IL_C")},
        mpn="MMBT5401LT1G",
    )
    an = analysis(tmp_path / "a", board(transistor=q), vmax=60.0)
    (one,) = find_model(an.board.parts["Q1"]).high_side(an.board.parts["Q1"], an)
    assert (one.drop, one.i_max, one.leak, one.leak_at) == (0.5, 0.050, 50e-6, "(ICBO at 100 °C)")
    assert an.level("IL_C").vmin == pytest.approx(17.5)
    rows = run(tmp_path, board(transistor=q), vmax=60.0)
    vce = find(rows, "Q1 MMBT5401 (q_il): collector-emitter voltage")
    assert vce.status == PASS and vce.value.startswith("up to 60.0 V") and vce.limit == "<= 150 V"
    sat = find(rows, "Q1 MMBT5401 (q_il): saturation when on")
    # IC = 60 V / 249.9 kOhm = 240 uA; IB = (18 V - 1.0 V) / 100 kOhm = 170 uA; at 18 V the ratio is 70.0 / 170 = 0.41.
    assert sat.status == PASS
    assert sat.value == (
        "collector current 240 µA (R2 200 kΩ); base current 170 µA (R1 100 kΩ with VSW at 0 V): IC/IB = 0.41"
    )
    assert sat.limit == "IC <= 50 mA and IC/IB <= 10, where VCE(sat) <= 0.5 V is stated"
    off = find(rows, "Q1 MMBT5401 (q_il): off while its base is not pulled")
    assert off.status == PASS
    assert off.value == (
        "cut-off current up to 50 nA at 25 °C: 5 mV across R1 100 kΩ at the base; with the 50 µA of 100 °C: 5 V"
    )
    assert off.limit.startswith("base-emitter voltage <= 0.35 V at 25 °C")
    assert "The 100 °C figure is given for a transistor that runs hot" in off.note
    # 50 uA into 200 kOhm + 49.9 kOhm would be 2.5 V on the gate behind it: this divider is too large for the
    # hot cut-off current of this transistor.
    gate = find(rows, "Q2 BSS138P (q_en): gate level when off")
    assert gate.status == FAIL
    assert gate.value.startswith("up to 2.50 V (cut-off current of Q1 MMBT5401, 50 µA (ICBO at 100 °C)")


# --- a diode in series with the base resistor ----------------------------------------------------------------------------
#
# The base is pulled below the emitter through a Schottky diode (BAT46W, anode on the base) and then the resistor:
# the diode keeps the base-emitter junction from being reverse-biased when VSW is above VIN.  The transistor is a
# switch all the same; the diode takes its forward voltage out of the base drive.  Vishay 86406 (BAT46W) gives
# maxima only: 0.25 V at 0.1 mA, 0.45 V at 10 mA, 1.0 V at 250 mA.  The base path carries 30 V / 100 kOhm = 0.3 mA
# at the most, so the figure is that of the lowest listed current above it: 0.45 V.


def diode_board(reverse: bool = False, r_be: bool = False, series: str | None = None, **kw) -> list[dict]:
    """``board()`` with D1 between the base and its resistor R1; ``series`` adds a second resistor R8 behind R1."""
    a, k = ("IL_BD", "IL_B") if reverse else ("IL_B", "IL_BD")
    parts = [p for p in board(**kw) if p["ref"] != "R1"]
    parts.append(h.part("D1", "BAT46W", "d_b", {"1": ("K", k), "2": ("A", a)}, mpn="BAT46W-E3-18"))
    if series:
        parts += [
            h.resistor("R1", kw.get("r_base", "100kΩ ±1%"), "r_b", "IL_BD", "IL_BM"),
            h.resistor("R8", series, "r_b2", "IL_BM", kw.get("base_to", "VSW")),
        ]
    else:
        parts.append(h.resistor("R1", kw.get("r_base", "100kΩ ±1%"), "r_b", "IL_BD", kw.get("base_to", "VSW")))
    if r_be:
        parts.append(h.resistor("R7", "47kΩ ±1%", "r_be", "IL_B", "VIN"))
    return parts


def test_the_diodes_highest_forward_voltage_at_a_current(tmp_path):
    an = analysis(tmp_path, diode_board())
    model = find_model(an.board.parts["D1"])
    # the lowest listed current at or above the one asked for; the highest listed above them all
    assert [model.forward_max(amps) for amps in (50e-6, 0.1e-3, 0.3e-3, 10e-3, 0.1, 1.0)] == [0.25, 0.25, 0.45, 0.45, 1.0, 1.0]


def test_a_pnp_whose_base_is_pulled_through_a_series_diode_is_a_switch(tmp_path):
    an = analysis(tmp_path, diode_board())
    part = an.board.parts["Q1"]
    (one,) = find_model(part).high_side(part, an)
    assert (one.net, one.supply, one.control) == ("IL_C", "VIN", "IL_B")
    assert list(an.high_sides()) == ["IL_C"]
    assert an.level("IL_C").vmin == pytest.approx(17.7)
    rows = run(tmp_path / "r", diode_board())
    drive = find(rows, "Q2 BSS138P (q_en): gate drive when on")
    # as without the diode: 17.7 V x 49.9 / 249.9 = 3.53 V on the gate
    assert drive.status == PASS and "gate at 3.53 V or more" in drive.value


def test_the_diodes_drop_comes_off_the_base_drive(tmp_path):
    sat = find(run(tmp_path, diode_board()), "Q1 SBC856B (q_il): saturation when on")
    # IB = (18 V - 0.82 V - 0.45 V) / 100 kOhm = 167 uA (172 uA without the diode); IC at 18 V 70.8 uA: 0.42.
    assert sat.status == PASS
    assert sat.value == (
        "collector current 120 µA (R2 200 kΩ); "
        "base current 167 µA (R1 100 kΩ behind D1 BAT46W, 0.45 V, with VSW at 0 V): IC/IB = 0.42"
    )
    # IC/IB = 20 needs 0.82 V + 0.45 V + 6 uA x 100 kOhm between the two rails.
    assert "IC/IB = 20 is reached with 1.87 V between the two" in sat.note
    assert "VBE up to 0.82 V, up to 0.45 V across D1, plus IC/20 across R1" in sat.note


def test_resistors_in_series_behind_the_diode_add_up(tmp_path):
    parts = diode_board(series="100kΩ ±1%")
    an = analysis(tmp_path / "a", parts)
    assert list(an.high_sides()) == ["IL_C"]
    sat = find(run(tmp_path, parts), "Q1 SBC856B (q_il): saturation when on")
    # (18 V - 0.82 V - 0.45 V) / 200 kOhm = 83.7 uA; 70.8 uA / 83.7 uA = 0.85
    assert sat.status == PASS
    assert "base current 83.7 µA (R1 + R8 200 kΩ behind D1 BAT46W, 0.45 V, with VSW at 0 V): IC/IB = 0.85" in sat.value


@pytest.mark.parametrize(
    "parts, why",
    [
        (diode_board(reverse=True), "the diode's cathode is on the base: it blocks the base current"),
        (diode_board(base_to="VIN"), "the path ends on the emitter's own rail: never on"),
        (
            [p for p in diode_board() if p["ref"] != "R1"]
            + [h.part("JP9", "SolderJumper_2_Bridged", "jp", {"1": ("A", "IL_BD"), "2": ("B", "VSW")})],
            "no resistor behind the diode: nothing sets the base current",
        ),
    ],
)
def test_a_diode_path_that_cannot_turn_the_transistor_on_is_no_switch(tmp_path, parts, why):
    an = analysis(tmp_path, parts)
    assert an.high_sides() == {}, why
    drive = find(run(tmp_path / "r", parts), "gate drive when on")
    assert drive.status == FAIL and "gate at 0.00 V" in drive.value


def test_the_cut_off_current_does_not_leave_through_the_diode(tmp_path):
    # Off, the collector-base leakage has to come in at the base: against the diode.  Only the 47 kOhm from the base
    # to the emitter carries it: 15 nA x 47 kOhm = 0.7 mV (the 100 kOhm behind the diode is not in parallel).
    off = find(run(tmp_path, diode_board(r_be=True)), "Q1 SBC856B (q_il): off while its base is not pulled")
    assert off.status == PASS
    assert off.value.startswith("cut-off current up to 15 nA at 25 °C: 705 µV across R7 47 kΩ at the base")
    assert "D1 blocks this current" in off.note
    # and the 47 kOhm takes 0.82 V / 47 kOhm = 17.4 uA of the base drive: 167.3 - 17.4 = 150 uA
    sat = find(run(tmp_path / "s", diode_board(r_be=True)), "Q1 SBC856B (q_il): saturation when on")
    assert "base current 150 µA (R1 100 kΩ behind D1 BAT46W, 0.45 V, with VSW at 0 V): IC/IB = 0.47" in sat.value


def test_a_base_with_nothing_but_the_diode_path_cannot_shed_its_cut_off_current(tmp_path):
    # No resistor from the base to the emitter: the 15 nA comes through the emitter instead, times the current gain.
    off = find(run(tmp_path, diode_board()), "Q1 SBC856B (q_il): off while its base is not pulled")
    assert off.status == FAIL
    assert off.value == (
        "cut-off current up to 15 nA at 25 °C has no way out of the base but the base-emitter junction: D1 blocks it"
    )
    assert off.fix == "a resistor from the base to the emitter"
