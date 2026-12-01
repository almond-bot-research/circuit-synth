"""boardsim with ngspice: decks from a netlist, behavioural blocks, part models, the testbench runner."""

from __future__ import annotations

import shutil
from pathlib import Path

import numpy as np
import pytest

from circuit_synth.boardsim import Analysis, Board, bench, capdata, load_config
from circuit_synth.boardsim.results import FAIL, INFO, PASS, SKIP, WARN
from circuit_synth.boardsim.spice import Corner, Deck, DeckError, blocks
from circuit_synth.boardsim.spice import measure as m
from circuit_synth.boardsim.spice import run

from . import helpers as h

pytestmark = h.needs_ngspice


def setup(tmp_path, parts, toml=h.RC_TOML, **kw):
    root = h.design(tmp_path, parts, toml, **kw)
    config = load_config(root)
    board = Board.load(config.netlist)
    return root, board, Analysis(board, config)


def simulate(deck, *analyses, save=()):
    return run(deck.text(analyses, save))


# --- decks --------------------------------------------------------------------------------------------------------------


def test_rc_deck_from_the_netlist(tmp_path):
    _root, board, _an = setup(tmp_path, h.RC)
    deck = Deck(board, Corner())
    deck.include("rc.*")
    deck.vsource("tb_in", "VIN", "PULSE(0 5 1m 1u 1u 1 2)")
    p = simulate(deck, ".tran 10u 8m", save=["v(out)"]).plot()
    assert m.cross(p, "out", 5 * (1 - np.exp(-1))) - 1e-3 == pytest.approx(
        1e-3, rel=0.01
    )  # R C = 10 kOhm x 100 nF
    assert m.at(p, "out", 7.9e-3) == pytest.approx(5.0, abs=0.01)


@pytest.mark.parametrize("side,scale", [("lo", 0.99 * 0.90), ("hi", 1.01 * 1.10)])
def test_corner_moves_the_passives(tmp_path, side, scale):
    _root, board, _an = setup(tmp_path, h.RC)
    deck = Deck(board, Corner(side, passives=side))
    deck.include("rc.*")
    deck.vsource("tb_in", "VIN", "PULSE(0 5 1m 1u 1u 1 2)")
    p = simulate(deck, ".tran 10u 8m", save=["v(out)"]).plot()
    assert m.cross(p, "out", 5 * (1 - np.exp(-1))) - 1e-3 == pytest.approx(
        1e-3 * scale, rel=0.01
    )


def test_node_names_and_unknown_nets(tmp_path):
    _root, board, _an = setup(
        tmp_path, [h.resistor("R1", "1kΩ ±1%", "a.r", "/blk/Some-Net", "GND")]
    )
    deck = Deck(board, Corner())
    assert deck.node("/blk/Some-Net") == "blk_some_net"
    assert deck.node("GND") == "0"


def test_setting_changed_after_use_is_an_error(tmp_path):
    part = h.part("L1", "15µH", "f.l", {"1": "A", "2": "B"}, mpn="ADL32VHC-150M")
    _root, board, _an = setup(
        tmp_path, [part, h.resistor("R1", "50Ω ±1%", "f.r", "B", "GND")]
    )
    deck = Deck(board, Corner())
    deck.include("f.*")
    deck.settings["f.l.idc"] = (
        0.5  # the inductor is already in the deck with no DC current
    )
    with pytest.raises(DeckError):
        deck.text([".op"])


def test_inductor_rf_model_in_a_deck_matches_its_equivalent_circuit(tmp_path):
    part = h.part("L1", "15µH", "f.l", {"1": "A", "2": "GND"}, mpn="ADL32VHC-150M")
    _root, board, _an = setup(tmp_path, [part])
    data = capdata.inductor(board.parts["L1"])
    deck = Deck(board, Corner())
    deck.parasitics = True
    deck.include("f.l", passives_on_nets=False)
    deck.add("Itb 0 a DC 0 AC 1")
    p = simulate(deck, ".ac dec 20 1meg 3g", save=["v(a)"]).plot("ac")
    f, z = np.real(p.x), np.abs(p["a"])
    want = np.abs(data.rf.impedance(f, rs=data.dcr))
    assert np.max(np.abs(z / want - 1.0)) < 0.01
    assert f[np.argmax(z)] == pytest.approx(
        1 / (2 * np.pi * np.sqrt((data.rf.la + data.rf.lb) * data.rf.cp)), rel=0.35
    )  # self-resonance


def test_inductor_dc_current_derates_the_inductance(tmp_path):
    part = h.part("L1", "15µH", "f.l", {"1": "A", "2": "GND"}, mpn="ADL32VHC-150M")
    _root, board, _an = setup(tmp_path, [part])
    data = capdata.inductor(board.parts["L1"])

    def z_at_100k(idc):
        deck = Deck(board, Corner())
        deck.parasitics = True
        deck.settings["f.l.idc"] = idc
        deck.include("f.l", passives_on_nets=False)
        deck.add("Itb 0 a DC 0 AC 1")
        p = simulate(deck, ".ac lin 1 100k 100k", save=["v(a)"]).plot("ac")
        return float(np.abs(p["a"])[0])

    assert z_at_100k(0.54) / z_at_100k(0.0) == pytest.approx(
        data.derating(0.54), rel=0.01
    )


def test_capacitor_gets_esl_with_parasitics(tmp_path):
    _root, board, _an = setup(
        tmp_path, [h.capacitor("C1", "100nF ±10% 50V X7R", "a.c", "A")]
    )
    plain, rf = Deck(board, Corner()), Deck(board, Corner())
    rf.parasitics = True
    for deck in (plain, rf):
        deck.include("a.c", passives_on_nets=False)
    assert "_esl" not in plain.text([".op"]) and "LC1_esl" in rf.text([".op"])


def test_power_load_restart_false_latches_off(tmp_path):
    _root, board, _an = setup(tmp_path, h.RC)

    def end_current(restart):
        deck = Deck(board, Corner())
        deck.vsource("tb_in", "VIN", "PWL(0 0 1m 12 20m 12 21m 3 40m 3 41m 12 80m 12)")
        deck.power_load("tb_load", "VIN", 1.2, start=7.0, stop=5.0, restart=restart)
        p = simulate(deck, ".tran 20u 80m", save=["i(vtb_in)"]).plot()
        return -m.at(p, "i(vtb_in)", 79e-3)

    assert end_current(True) == pytest.approx(0.1, rel=0.05)  # 1.2 W at 12 V again
    assert end_current(False) == pytest.approx(0.0, abs=1e-3)


# --- behavioural blocks -------------------------------------------------------------------------------------------------


def block_deck(tmp_path):
    _root, board, _an = setup(tmp_path, h.RC)
    return Deck(board, Corner())


def test_delay_block_times_both_edges_and_ignores_glitches(tmp_path):
    deck = block_deck(tmp_path)
    # high from 10 ms to 100 ms, then a 5 ms pulse at 200 ms
    deck.add(
        "Vin in 0 PWL(0 0 10m 0 10.001m 1 100m 1 100.001m 0 200m 0 200.001m 1 205m 1 205.001m 0)"
    )
    blocks.delay(deck, "t", "in", "out", rise=20e-3, fall=50e-3)
    p = simulate(deck, ".tran 50u 300m", save=["v(out)"]).plot()
    ups, downs = m.crossings(p, "out", 0.5, rising=True), m.crossings(
        p, "out", 0.5, rising=False
    )
    assert (
        len(ups) == 1 and len(downs) == 1
    )  # the 5 ms pulse is shorter than the 20 ms delay
    assert ups[0] - 10e-3 == pytest.approx(20e-3, rel=0.03)
    assert downs[0] - 100e-3 == pytest.approx(50e-3, rel=0.03)


def test_delay_block_in_a_loop_that_clears_its_own_input(tmp_path):
    """A fault timer and its retry timer: the input goes away when the output rises.

    A filter with a comparator would retrigger after a fraction of the fall
    time; the timer holds for all of it.
    """
    deck = block_deck(tmp_path)
    deck.add("Bin in 0 V = v(out) > 0.5 ? 0 : 1")
    blocks.delay(deck, "t", "in", "out", rise=20e-3, fall=250e-3)
    p = simulate(deck, ".tran 100u 900m", save=["v(out)"]).plot()
    ups, downs = m.crossings(p, "out", 0.5, rising=True), m.crossings(
        p, "out", 0.5, rising=False
    )
    assert ups[0] == pytest.approx(20e-3, rel=0.03)
    assert downs[0] - ups[0] == pytest.approx(250e-3, rel=0.03)
    assert ups[1] - downs[0] == pytest.approx(20e-3, rel=0.05)


def test_comparator_block_has_hysteresis(tmp_path):
    deck = block_deck(tmp_path)
    deck.add("Vin in 0 PWL(0 0 10m 2 20m 0)", "Vref ref 0 DC 0")
    blocks.comparator(deck, "c", "in", "ref", "out", vr=1.5, vf=1.0, tau=1e-6)
    p = simulate(deck, ".tran 10u 20m", save=["v(out)", "v(in)"]).plot()
    up, down = m.cross(p, "out", 0.5), m.cross(p, "out", 0.5, rising=False)
    assert m.at(p, "in", up) == pytest.approx(1.5, abs=0.02)
    assert m.at(p, "in", down) == pytest.approx(1.0, abs=0.02)


# --- part models in a deck ----------------------------------------------------------------------------------------------

BUCK = [
    h.part(
        "U1",
        "TLV62585P",
        "buck.regulator",
        {
            "5": ("FB", "FB"),
            "2": ("SW", "SW"),
            "1": ("GND", "GND"),
            "6": ("PG", "PG"),
            "4": ("EN", "VIN"),
            "3": ("VIN", "VIN"),
        },
        mpn="TLV62585PDRLR",
    ),
    h.part(
        "L1", "1µH 7.2A", "buck.inductor", {"1": "SW", "2": "VOUT"}, mpn="74438356010"
    ),
    h.resistor("R1", "200kΩ ±1%", "buck.r_fb_top", "FB", "VOUT"),
    h.resistor("R2", "100kΩ ±1%", "buck.r_fb_bot", "FB", "GND"),
    h.resistor("R3", "100kΩ ±1%", "buck.r_pg", "PG", "VOUT"),
    h.capacitor("C1", "22µF 10V X5R", "buck.c_out", "VOUT"),
    h.capacitor("C2", "10µF 10V X5R", "buck.c_in", "VIN"),
]


def test_buck_facts_come_from_the_feedback_divider(tmp_path):
    _root, board, an = setup(tmp_path, BUCK)
    facts = an.facts(board.parts["U1"])
    assert facts["vout"].nom == pytest.approx(0.6 * 3, rel=1e-3)
    assert facts["vout"].lo < 1.8 < facts["vout"].hi
    assert facts["out_net"] == "VOUT" and facts["inductor"].ref == "L1"
    assert an.rail("VOUT").vnom == pytest.approx(1.8, rel=1e-3)


def test_buck_averaged_model_starts_into_a_load_and_limits_a_short(tmp_path):
    _root, board, an = setup(tmp_path, BUCK)
    deck = Deck(board, Corner())
    deck.include("buck.*")
    deck.vsource("tb_in", "VIN", "PWL(0 0 0.1m 5)")
    deck.rload("tb_load", "VOUT", 1.8)  # 1 A
    deck.add(
        "Stb_short vout 0 tb_s 0 tb_sw",
        ".model tb_sw sw(vt=0.5 ron=0.02 roff=1e9)",
        "Vtb_s tb_s 0 PULSE(0 1 6m 1u 1u 3m 1)",
    )
    p = simulate(
        deck, ".tran 2u 14m", save=["v(vout)", "i(vu1_sns)", "v(pg)"]
    ).plot()  # the averaged model's inductor current
    assert m.at(p, "vout", 5.5e-3) == pytest.approx(1.8, rel=0.02)
    assert (
        m.vmax(p, "vout", 0, 5.9e-3) < 1.8 * 1.05
    )  # no overshoot at the end of the soft start
    limit = an.facts(board.parts["U1"])["ilim"]
    assert (
        limit.lo * 0.9
        < m.vmax(p, np.abs(p["i(vu1_sns)"]), 6.5e-3, 9e-3)
        < limit.hi * 1.3
    )
    assert m.at(p, "vout", 13.9e-3) == pytest.approx(
        1.8, rel=0.02
    )  # back after the short


POC = [
    h.part(
        "U1", "MAX20087", "poc.sw",
        {"2": ("IN", "V12"), "6": ("OUT1", "CAM1"), "20": ("OUT2", "CAM2"), "7": ("OUT3", "CAM3"), "19": ("OUT4", "CAM4"), "10": ("ISET", "ISET"), "11": ("VDD", "V3V3"),
         "15": ("EN", "EN"), "9": ("GND", "GND"), "16": ("ADDR", "GND"), "13": ("SDA", "SDA"), "14": ("SCL", "SCL"), "17": ("INT", "INT")},
        mpn="MAX20087ATPA/VY+",
    ),
    h.resistor("R1", "100kΩ ±1%", "poc.r_iset", "ISET", "GND"),
]  # fmt: skip


def test_camera_switch_limits_times_out_and_retries(tmp_path):
    _root, board, _an = setup(tmp_path, POC)
    deck = Deck(board, Corner())
    deck.include("poc.*")
    deck.vsource("tb_v12", "V12", 12.0)
    deck.vsource("tb_vdd", "V3V3", 3.3)
    deck.vsource("tb_en", "EN", "PWL(0 0 1m 0 1.01m 1.8)")
    deck.rload("tb_cam", "CAM1", 60.0)  # 0.2 A
    deck.add(
        "Stb_short cam1 0 tb_s 0 tb_sw",
        ".model tb_sw sw(vt=0.5 ron=0.1 roff=1e9)",
        "Vtb_s tb_s 0 PULSE(0 1 20m 1u 1u 400m 2)",
    )
    p = simulate(
        deck, ".tran 20u 600m", save=["v(cam1)", "v(cam2)", "i(vtb_v12)"]
    ).plot()
    amps = -np.real(p["i(vtb_v12)"])
    assert m.at(p, "cam1", 15e-3) == pytest.approx(
        12.0 - 0.2 * 0.4, abs=0.05
    )  # 0.4 Ohm on-resistance
    assert m.vmax(p, amps, 21e-3, 29e-3) == pytest.approx(
        0.6, rel=0.03
    )  # 600 mA with 100 kOhm on ISET
    assert m.at(p, amps, 40e-3) == pytest.approx(
        0.0, abs=1e-3
    )  # off after 10 ms into a hard short
    retry = [t for t in m.crossings(p, amps, 0.3, rising=True) if t > 25e-3]
    assert retry and retry[0] - 30e-3 == pytest.approx(
        0.25, rel=0.1
    )  # 250 ms later it tries again
    assert m.at(p, "cam1", 590e-3) > 11.5  # and comes back once the short is gone
    assert m.at(p, "cam2", 15e-3) == pytest.approx(
        12.0, abs=0.01
    )  # an unloaded channel is on too


# --- the testbench runner -----------------------------------------------------------------------------------------------

TB = """
from circuit_synth.boardsim.bench import STANDARD_CORNERS, bench
from circuit_synth.boardsim.spice import measure as m


@bench("rc_step", "RC low-pass: time constant", sweep={"volts": [3.3, 5.0]}, corners=STANDARD_CORNERS, trust="ideal source")
def rc_step(tb):
    deck = tb.deck()
    deck.include("rc.*")
    deck.vsource("tb_in", "VIN", f"PULSE(0 {tb['volts']} 1m 1u 1u 1 2)")
    p = tb.run(deck, ".tran 10u 8m", save=["v(out)"]).plot()
    tau = m.cross(p, "out", tb["volts"] * 0.6321) - 1e-3
    tb.check("time constant", tau, lo=0.85e-3, hi=1.15e-3, unit="s", source="test")
    tb.check("time constant, tight target", tau, hi=1.05e-3, unit="s", source="test", warn=True)
    tb.info("end value", m.at(p, "out", 7.9e-3), "V")


@bench("grid", "a result that depends on the time grid", corners=STANDARD_CORNERS[:1], mc=False)
def grid(tb):
    deck = tb.deck()
    deck.include("rc.*")
    deck.vsource("tb_in", "VIN", "PULSE(0 5 1m 1u 1u 1 2)")
    p = tb.run(deck, ".tran 100u 8m", save=["v(out)"]).plot()
    tb.check("largest time step", float(max(p.x[1:] - p.x[:-1])), hi=60e-6, unit="s", source="test")
    tb.check("end value", m.at(p, "out", 7.9e-3), lo=4.9, unit="V", source="test")


@bench("broken", "a deck ngspice cannot run", corners=STANDARD_CORNERS[:1], mc=False)
def broken(tb):
    deck = tb.deck()
    deck.add("Xnothing a b no_such_subckt")
    tb.run(deck, ".tran 10u 1m")
"""


def rows(report, group):
    return {r.name: r for r in report.rows if r.check == group}


def test_bench_runs_corners_and_monte_carlo(tmp_path):
    root, board, an = setup(tmp_path, h.RC, benches={"tb_rc.py": TB})
    report = bench.run_scenarios(root, board, an, only="rc_step", mc=6, seed=2, jobs=2)
    got = rows(report, "rc_step")
    head = next(r for name, r in got.items() if name.startswith("RC low-pass"))
    assert (
        "12 runs (6 corner, 6 Monte Carlo)" in head.value
        and head.status == INFO
        and head.note.startswith("ideal source")
    )
    assert (
        got["time constant"].status == PASS
        and "over 12 runs" in got["time constant"].value
    )
    assert (
        got["time constant, tight target"].status == WARN
    )  # the hi corner is 1.11 ms: over the target, and only a target
    assert got["end value"].status == INFO
    assert not report.failed
    assert not list((root / "sim").glob("__pycache__"))


def test_bench_typical_only_and_selection(tmp_path):
    root, board, an = setup(tmp_path, h.RC, benches={"tb_rc.py": TB})
    report = bench.run_scenarios(root, board, an, only="rc_step", corners=False)
    got = rows(report, "rc_step")
    assert (
        "2 runs (2 corner, 0 Monte Carlo)"
        in next(r for name, r in got.items() if name.startswith("RC low-pass")).value
    )
    assert got["time constant, tight target"].status == PASS
    assert not rows(report, "broken")
    assert [s.name for s in bench.load_scenarios(root)] == ["rc_step", "grid", "broken"]


def test_bench_reports_a_failed_simulation_as_skip_and_keeps_its_deck(tmp_path):
    root, board, an = setup(tmp_path, h.RC, benches={"tb_rc.py": TB})
    report = bench.run_scenarios(root, board, an, only="broken")
    got = rows(report, "broken")
    skipped = [r for r in got.values() if r.status == SKIP]
    assert len(skipped) == 1 and "did not complete" in skipped[0].name
    kept = next(
        r for r in report.rows if r.name == "decks of the runs that did not complete"
    )
    assert "1 under" in kept.value
    left = Path(kept.value.split(" under ")[1])
    assert (left / "broken").is_dir()
    shutil.rmtree(left)


def test_bench_keep_directory_holds_decks_and_raw_files(tmp_path):
    root, board, an = setup(tmp_path, h.RC, benches={"tb_rc.py": TB})
    keep = tmp_path / "kept"
    bench.run_scenarios(root, board, an, only="rc_step", corners=False, keep=str(keep))
    runs = sorted((keep / "rc_step").iterdir())
    assert (
        len(runs) == 2
        and (runs[0] / "deck1" / "deck.cir").exists()
        and (runs[0] / "deck1" / "out.raw").exists()
    )


def test_bench_gives_raw_files_up_run_by_run(tmp_path, monkeypatch):
    # The temporary directory is often in memory and a long scenario writes gigabytes of raw files: a run that
    # simulated drops its raw files when its checks are made. With the clean-up at the end of the scenario
    # switched off, the decks are still there and the raw files are not.
    root, board, an = setup(tmp_path, h.RC, benches={"tb_rc.py": TB})
    monkeypatch.setenv("TMPDIR", str(tmp_path))
    import tempfile

    monkeypatch.setattr(tempfile, "tempdir", None)
    monkeypatch.setattr(bench.shutil, "rmtree", lambda *a, **k: None)
    bench.run_scenarios(root, board, an, only="rc_step", corners=False)
    (work,) = tmp_path.glob("cs_analog_*")
    assert len(list(work.rglob("deck.cir"))) == 2 and not list(work.rglob("*.raw"))


def test_bench_reports_each_scenario_as_it_finishes_and_takes_finished_ones_as_given(
    tmp_path,
):
    root, board, an = setup(tmp_path, h.RC, benches={"tb_rc.py": TB})
    seen: dict[str, list] = {}
    whole = bench.run_scenarios(
        root, board, an, only="rc_step,grid", corners=False, on_scenario=seen.__setitem__
    )
    assert list(seen) == ["rc_step", "grid"]
    assert [r for rows_ in seen.values() for r in rows_] == whole.rows
    # A second call that is handed the rows of rc_step runs only the other scenario.
    said: list[str] = []
    again = bench.run_scenarios(
        root,
        board,
        an,
        only="rc_step,grid",
        corners=False,
        done={"rc_step": seen["rc_step"]},
        progress=said.append,
    )
    assert "rc_step: taken from the earlier run" in said
    assert not any(line.startswith("rc_step:") and "runs ..." in line for line in said)
    assert [r.name for r in again.rows] == [r.name for r in whole.rows]
    assert again.rows[: len(seen["rc_step"])] == seen["rc_step"]
    # A scenario named as first runs first; the report keeps the order of the testbench file.
    ran: list[str] = []
    swapped = bench.run_scenarios(
        root,
        board,
        an,
        only="rc_step,grid",
        corners=False,
        first="grid",
        on_scenario=lambda name, _rows: ran.append(name),
    )
    assert ran == ["grid", "rc_step"]
    assert [r.name for r in swapped.rows] == [r.name for r in whole.rows]


def test_bench_one_run_of_a_plan_repeats_with_the_same_draw(tmp_path):
    root, board, an = setup(tmp_path, h.RC, benches={"tb_rc.py": TB})
    whole = tmp_path / "whole"
    bench.run_scenarios(root, board, an, only="rc_step", mc=6, seed=2, keep=str(whole))
    alone = tmp_path / "alone"
    report = bench.run_scenarios(
        root, board, an, only="rc_step", mc=6, seed=2, keep=str(alone), runs="mc4"
    )
    head = next(r for r in report.rows if r.name.startswith("RC low-pass"))
    assert "1 runs (0 corner, 1 Monte Carlo)" in head.value
    (one,) = (alone / "rc_step").iterdir()
    assert one.name.endswith("_mc4") and (whole / "rc_step" / one.name).is_dir()
    values = [
        line
        for line in (one / "deck1" / "deck.cir").read_text().splitlines()
        if line.startswith(("R", "C"))
    ]
    same = [
        line
        for line in (whole / "rc_step" / one.name / "deck1" / "deck.cir")
        .read_text()
        .splitlines()
        if line.startswith(("R", "C"))
    ]
    assert values and values == same


def test_bench_limit_missed_is_a_fail(tmp_path):
    slow = [
        h.resistor("R1", "20kΩ ±1%", "rc.r", "VIN", "OUT"),
        h.capacitor("C1", "100nF ±10% 50V C0G", "rc.c", "OUT"),
    ]
    root, board, an = setup(tmp_path, slow, benches={"tb_rc.py": TB})
    report = bench.run_scenarios(root, board, an, only="rc_step", corners=False)
    assert rows(report, "rc_step")["time constant"].status == FAIL and report.failed


def test_bench_failure_is_repeated_on_a_finer_time_grid(tmp_path):
    # the first run takes steps of 100 us and fails the check; the repeat (0.4 times the step) passes it
    root, board, an = setup(tmp_path, h.RC, benches={"tb_rc.py": TB})
    report = bench.run_scenarios(root, board, an, only="grid")
    got = rows(report, "grid")
    assert got["largest time step"].status == PASS and not report.failed
    head = next(r for name, r in got.items() if name.startswith("a result that"))
    assert "1 run(s) with a failing check repeated" in head.value
    assert "1 passed" in head.value and "0 failed again" in head.value
    # switched off, the first result stands
    report = bench.run_scenarios(root, board, an, only="grid", confirm=False)
    assert rows(report, "grid")["largest time step"].status == FAIL


def test_bench_failure_that_repeats_on_the_finer_grid_stays_a_failure(tmp_path):
    slow = [
        h.resistor("R1", "20kΩ ±1%", "rc.r", "VIN", "OUT"),
        h.capacitor("C1", "100nF ±10% 50V C0G", "rc.c", "OUT"),
    ]
    root, board, an = setup(tmp_path, slow, benches={"tb_rc.py": TB})
    report = bench.run_scenarios(root, board, an, only="rc_step", corners=False)
    got = rows(report, "rc_step")
    assert got["time constant"].status == FAIL and report.failed
    head = next(r for name, r in got.items() if name.startswith("RC low-pass"))
    assert "2 run(s) with a failing check repeated" in head.value
    assert "2 failed again" in head.value


TB_MANY = """
from circuit_synth.boardsim.bench import STANDARD_CORNERS, bench
from circuit_synth.boardsim.spice import measure as m


@bench("grid_many", "five runs whose result depends on the time grid", sweep={"volts": [1, 2, 3, 4, 5]}, corners=STANDARD_CORNERS[:1], mc=False)
def grid_many(tb):
    deck = tb.deck()
    deck.include("rc.*")
    deck.vsource("tb_in", "VIN", f"PULSE(0 {tb['volts']} 1m 1u 1u 1 2)")
    p = tb.run(deck, ".tran 100u 8m", save=["v(out)"]).plot()
    tb.check("largest time step", float(max(p.x[1:] - p.x[:-1])), hi=60e-6, unit="s", source="test")
"""


def test_bench_check_that_fails_again_is_confirmed_after_three_repeats(tmp_path):
    # ten runs fail the same check: the first three are repeated, fail again, and the other seven are left alone
    slow = [
        h.resistor("R1", "20kΩ ±1%", "rc.r", "VIN", "OUT"),
        h.capacitor("C1", "100nF ±10% 50V C0G", "rc.c", "OUT"),
    ]
    root, board, an = setup(tmp_path, slow, benches={"tb_rc.py": TB})
    report = bench.run_scenarios(root, board, an, only="rc_step", mc=4)
    got = rows(report, "rc_step")
    assert got["time constant"].status == FAIL
    head = next(r for name, r in got.items() if name.startswith("RC low-pass"))
    assert "10 runs" in head.value
    assert "3 run(s) with a failing check repeated" in head.value
    assert "3 failed again" in head.value
    assert "7 more run(s)" in head.value and "not repeated" in head.value
    # more failing runs than the note names: it says what they have in common instead
    note = got["time constant"].note
    assert "Failed in 10 of 10 runs" in note and "and 2 more" in note
    assert "failing runs by setting:" in note and "Monte Carlo: 4 of 4" in note


def test_bench_check_that_passes_a_repeat_is_repeated_in_every_run(tmp_path):
    # the check passes on the finer grid in the first three repeats: it depends on the grid, so the other two
    # failing runs are repeated as well and none of the five failures is left standing
    root, board, an = setup(tmp_path, h.RC, benches={"tb_rc.py": TB_MANY})
    report = bench.run_scenarios(root, board, an)
    got = rows(report, "grid_many")
    assert got["largest time step"].status == PASS and not report.failed
    head = next(r for name, r in got.items() if name.startswith("five runs"))
    assert "5 run(s) with a failing check repeated" in head.value
    assert "5 passed" in head.value and "more run(s)" not in head.value


def test_run_with_a_scaled_step_rewrites_the_transient(tmp_path):
    _root, board, _an = setup(tmp_path, h.RC)
    deck = Deck(board, Corner())
    deck.include("rc.*")
    deck.vsource("tb_in", "VIN", "PULSE(0 5 1m 1u 1u 1 2)")
    text = deck.text([".tran 100u 8m"], ["v(out)"])
    coarse, fine = run(text).plot(), run(text, step_scale=0.25).plot()
    assert max(fine.x[1:] - fine.x[:-1]) <= 25e-6 * 1.001
    assert max(coarse.x[1:] - coarse.x[:-1]) > 50e-6
