"""The `cs sim` board commands: check, analog, channel, models, all; and the checks and the channel estimate behind them."""

from __future__ import annotations

import json

import pytest
from click.testing import CliRunner

from circuit_synth.boardsim import Analysis, Board, channel, checks, load_config
from circuit_synth.boardsim.results import FAIL, INFO, PASS, WARN
from circuit_synth.tools.cs_cli import cli

from . import helpers as h
from .test_spice import TB

# --- netlist checks -----------------------------------------------------------------------------------------------------


def typec(rd1="5.1kΩ ±1%", rd2="5.1kΩ ±1%", cc2_net="CC2"):
    pins = {
        "A4": ("VBUS", "VBUS"),
        "B4": ("VBUS", "VBUS"),
        "A9": ("VBUS", "VBUS"),
        "B9": ("VBUS", "VBUS"),
        "A5": ("CC1", "CC1"),
        "B5": ("CC2", cc2_net),
        "A1": ("GND", "GND"),
    }
    return [
        h.part("J1", "USB-C", "usb.conn", pins),
        h.resistor("R1", rd1, "usb.r_cc1", "CC1", "GND"),
        h.resistor("R2", rd2, "usb.r_cc2", cc2_net, "GND"),
    ]


def run_check(tmp_path, parts, name, toml=""):
    root = h.design(tmp_path, parts, toml)
    config = load_config(root)
    board = Board.load(config.netlist)
    return checks.run(Analysis(board, config), only=name)


def test_check_groups_are_registered():
    assert set(checks.available()) >= {
        "budget",
        "config",
        "crystals",
        "decoupling",
        "domains",
        "i2c",
        "interfaces",
        "leds",
        "opendrain",
        "rails",
        "ratings",
    }


def test_typec_sink_with_rd_on_both_cc_contacts(tmp_path):
    report = run_check(tmp_path, typec(), "interfaces")
    by = {r.name: r for r in report.rows}
    assert (
        by["J1 USB-C (usb.conn): CC1 Rd"].status == PASS
        and by["J1 USB-C (usb.conn): CC2 Rd"].status == PASS
    )
    assert "sink only" in by["J1 USB-C (usb.conn): port role"].value
    assert not report.failed


def test_typec_wrong_rd_and_shared_cc_fail(tmp_path):
    wrong = run_check(tmp_path / "a", typec(rd2="10kΩ ±1%"), "interfaces")
    assert {r.name.split(": ")[-1]: r.status for r in wrong.rows}["CC2 Rd"] == FAIL
    wide = run_check(tmp_path / "b", typec(rd1="5.1kΩ ±20%"), "interfaces")
    assert {r.name.split(": ")[-1]: r.status for r in wide.rows}[
        "CC1 Rd"
    ] == FAIL  # 5.1 kOhm +/-10 % at the most
    shared = run_check(tmp_path / "c", typec(cc2_net="CC1"), "interfaces")
    assert shared.failed and "both on CC1" in shared.rows[0].value


HDMI = [
    h.part(
        "J1",
        "HDMI",
        "hdmi.conn",
        {
            "1": ("TMDS_D2+", "D2P"),
            "15": ("SCL", "SCL5"),
            "16": ("SDA", "SDA5"),
            "18": ("+5V", "V5"),
            "19": ("HPD", "HPD"),
            "17": ("GND", "GND"),
        },
    ),
    h.resistor("R1", "1.8kΩ ±1%", "hdmi.r_scl", "SCL5", "V5"),
    h.resistor("R2", "4.7kΩ ±1%", "hdmi.r_sda", "SDA5", "V5"),
    h.resistor("R3", "100kΩ ±1%", "hdmi.r_hpd", "HPD", "GND"),
]
HDMI_TOML = """
[inputs.V5]
min = 4.9
nom = 5.0
max = 5.1
source = "test"
"""


def test_hdmi_ddc_pullups_and_supply(tmp_path):
    report = run_check(tmp_path, HDMI, "interfaces", HDMI_TOML)
    by = {r.name.split(": ", 1)[1]: r for r in report.rows}
    assert by["DDC SCL pull-up"].status == PASS
    assert by["DDC SDA pull-up"].status == FAIL  # 4.7 kOhm is outside 1.5 to 2.0 kOhm
    assert by["+5 V pin level"].status == PASS
    assert by["+5 V pin current limit"].status == WARN  # nothing limits the current
    assert (
        by["hot-plug detect"].status == INFO
        and "100 kOhm" in by["hot-plug detect"].value
    )


def test_waiver_in_board_toml_turns_a_failure_into_a_note(tmp_path):
    toml = (
        HDMI_TOML
        + '\n[[waive]]\ncheck = "interfaces"\nmatch = "DDC SDA pull-up"\nreason = "sink has its own pull-up"\n'
    )
    report = run_check(tmp_path, HDMI, "interfaces", toml)
    row = next(r for r in report.rows if "DDC SDA pull-up" in r.name)
    assert row.status != FAIL and "sink has its own pull-up" in (row.note + row.value)


# --- channel estimate ---------------------------------------------------------------------------------------------------

CHANNELS = """
[stack]
name = "test stack"
source = "made up"
roughness_um = [0.0, 1.0, 2.0]

[stack.dielectric.prepreg]
thickness_um = 116.4
er = 4.16
df = [0.014, 0.018, 0.021]

[stack.dielectric.core]
thickness_um = 300.0
er = 4.41
df = 0.016

[stack.line.outer]
kind = "microstrip"
below = ["prepreg"]
copper_um = 40.6
layers = "L1"

[stack.line.inner]
kind = "stripline"
below = ["core"]
above = ["prepreg"]
copper_um = 15.2
layers = "L3"

[[channel]]
name = "short"
z = 50
pair = false
length_mm = [10, 25.4]
length_source = "test"
lines = ["outer"]
budget = [[5, 3.0]]
budget_source = "test"
reference = { ghz = 5, db_per_inch = 1.0, source = "guide" }

[[channel]]
name = "long"
z = 50
pair = false
length_mm = [254]
lines = ["outer"]
budget = [[5, 3.0]]

[[channel]]
name = "edge"
z = 50
pair = false
length_mm = [EDGE]
lines = ["outer"]
budget = [[5, 3.0]]

[[channel.extra]]
name = "mux"
db = 1.0
source = "data sheet"

[[channel]]
name = "routed"
z = 90
gap_mm = 0.15
segments = [["outer", 10.0], ["inner", 40.0]]
budget = [[2.5, 3.0], [5, 6.0]]
"""


@pytest.fixture(scope="module")
def solved(tmp_path_factory):
    """Stack, channels and one solver for all channel tests; the edge channel's length is set from the solver's own loss."""
    path = tmp_path_factory.mktemp("chan") / "channels.toml"
    path.write_text(CHANNELS.replace("EDGE", "1.0"))
    stack, _channels = channel.load(path)
    solver = channel.Solver(stack)
    _low, mid, high = solver.db_per_m("outer", 50.0, None, 5e9)
    edge_mm = (
        2.0 / (0.5 * (mid + high)) * 1e3
    )  # 2 dB of trace between the expected and the high case, 1 dB in the extra, 3 dB allowed
    path.write_text(CHANNELS.replace("EDGE", f"{edge_mm:.3f}"))
    stack, channels = channel.load(path)
    return stack, {c.name: c for c in channels}, solver


def loss_rows(rows):
    return [r for r in rows if ": loss at" in r.name]


def test_channel_loss_scales_with_length_and_three_cases_are_ordered(solved):
    stack, channels, solver = solved
    low, mid, high = solver.db_per_m("outer", 50.0, None, 5e9)
    assert low < mid < high
    assert (
        0.3 < mid * 0.0254 < 1.5
    )  # dB per inch at 5 GHz on FR-4: the right order of magnitude
    short = loss_rows(channel.evaluate(stack, channels["short"], solver))[0]
    assert short.status == PASS and f"{mid * 0.0254:.2f} dB expected" in short.value
    long = loss_rows(channel.evaluate(stack, channels["long"], solver))[0]
    assert (
        long.status == FAIL and f"{mid * 0.254:.2f} dB expected" in long.value
    )  # ten times the length, ten times the loss


def test_channel_between_expected_and_high_case_is_a_warning(solved):
    stack, channels, solver = solved
    row = loss_rows(channel.evaluate(stack, channels["edge"], solver))[0]
    assert row.status == WARN and "mux 1.00 dB" in row.value


def test_channel_width_and_reference_rows(solved):
    stack, channels, solver = solved
    rows = channel.evaluate(stack, channels["short"], solver)
    width = solver.width("outer", 50.0, None)
    assert (
        0.15e-3 < width < 0.22e-3
    )  # JLCPCB's calculator gives 0.186 mm (base width) for this cross-section
    assert f"{width * 1e3:.3f} mm wide" in rows[0].value
    assert "assume 1 dB/inch (guide)" in rows[1].note


def test_channel_routed_segments_add_up(solved):
    stack, channels, solver = solved
    rows = loss_rows(channel.evaluate(stack, channels["routed"], solver))
    assert [r.name for r in rows] == [
        "routed: loss at 2.5 GHz, as routed",
        "routed: loss at 5 GHz, as routed",
    ]
    want = (
        0.010 * solver.db_per_m("outer", 90.0, 0.15e-3, 5e9)[1]
        + 0.040 * solver.db_per_m("inner", 90.0, 0.15e-3, 5e9)[1]
    )
    assert f"{want:.2f} dB expected" in rows[1].value and "over 50 mm" in rows[1].value
    pair = solver.solution("inner", 90.0, 0.15e-3)
    assert pair.z_diff == pytest.approx(90.0, abs=0.2)


def test_channel_file_errors(tmp_path):
    with pytest.raises(FileNotFoundError):
        channel.load(tmp_path / "channels.toml")
    bad = tmp_path / "channels.toml"
    bad.write_text(
        CHANNELS.replace("EDGE", "1.0").replace(
            'lines = ["outer"]\nbudget = [[5, 3.0]]\nbudget_source',
            'lines = ["nowhere"]\nbudget = [[5, 3.0]]\nbudget_source',
        )
    )
    with pytest.raises(ValueError, match="nowhere"):
        channel.load(bad)


# --- command line -------------------------------------------------------------------------------------------------------


def cs(*args):
    return CliRunner().invoke(cli, ["sim", *args])


def test_cli_check(tmp_path):
    root = h.design(tmp_path, typec(rd2="10kΩ ±1%"))
    listed = cs("check", str(root), "--list")
    assert listed.exit_code == 0 and "interfaces" in listed.output
    out = tmp_path / "check.json"
    result = cs("check", str(root), "-k", "interfaces", "-v", "--json", str(out))
    assert result.exit_code == 1  # a failing check
    assert "FAIL" in result.output and "CC2 Rd" in result.output
    data = json.loads(out.read_text())
    assert any(
        row["status"] == "FAIL" and "CC2 Rd" in row["name"] for row in data["rows"]
    )
    assert (
        cs(
            "check", str(h.design(tmp_path / "ok", typec())), "-k", "interfaces"
        ).exit_code
        == 0
    )


def test_cli_check_without_board_toml(tmp_path):
    result = cs("check", str(tmp_path))
    assert result.exit_code != 0 and "board.toml" in result.output


@h.needs_ngspice
def test_cli_analog(tmp_path):
    root = h.design(tmp_path, h.RC, h.RC_TOML, benches={"tb_rc.py": TB})
    listed = cs("analog", str(root), "--list")
    assert (
        listed.exit_code == 0
        and "rc_step" in listed.output
        and "6 runs" in listed.output
    )
    md = tmp_path / "analog.md"
    result = cs(
        "analog",
        str(root),
        "-k",
        "rc_step",
        "--typ",
        "--mc",
        "3",
        "--jobs",
        "2",
        "-v",
        "--markdown",
        str(md),
    )
    assert result.exit_code == 0, result.output
    assert (
        "5 runs (2 corner, 3 Monte Carlo)" in result.output
        and "time constant" in result.output
    )
    assert "time constant" in md.read_text()
    one = cs("analog", str(root), "-k", "rc_step", "--mc", "3", "--run", "mc2")
    assert one.exit_code == 0, one.output
    assert "1 runs (0 corner, 1 Monte Carlo)" in one.output


def test_cli_channel(tmp_path):
    root = h.design(tmp_path, h.RC, channels=CHANNELS.replace("EDGE", "1.0"))
    result = cs("channel", str(root), "-v")
    assert result.exit_code == 1  # the long channel is over its budget
    assert "long: loss at 5 GHz" in result.output and "estimate" in result.output
    missing = cs("channel", str(h.design(tmp_path / "none", h.RC)))
    assert missing.exit_code != 0 and "channels.toml" in missing.output


def test_cli_models():
    result = cs("models")
    assert result.exit_code == 0
    for name in (
        "LM74800",
        "LTC4364-1",
        "LTC4364-2",
        "ISC044N15NM6",
        "SMDJ64CA",
        "LM5148",
        "TPS56C215",
        "TLV62585",
        "TPS560430",
        "MAX20087",
        "TPS3840",
        "SN74LVC1G74",
    ):
        assert name in result.output
    one = cs("models", "MAX20087", "-v")
    assert (
        "captures:" in one.output
        and "leaves out:" in one.output
        and "origin:" in one.output
        and "ilim_acc" in one.output
    )
    coil = cs("models", "ADL32VHC")
    assert (
        "equivalent circuit fitted to the data sheet chart" in coil.output
        and "leaves out:" in coil.output
    )


@h.needs_ngspice
def test_cli_all_writes_every_report(tmp_path):
    rc = [
        h.resistor("R9", "10kΩ ±1%", "rc.r", "VIN", "OUT"),
        h.capacitor("C9", "100nF ±10% 50V C0G", "rc.c", "OUT"),
    ]
    root = h.design(
        tmp_path,
        [*typec(), *rc],
        h.RC_TOML,
        benches={"tb_rc.py": TB.split('@bench("broken"')[0]},
        channels=CHANNELS.replace("EDGE", "1.0").split('[[channel]]\nname = "long"')[0],
    )
    out = tmp_path / "out"
    result = cs("all", str(root), "--out", str(out))
    assert "######## summary" in result.output
    assert {p.name for p in out.iterdir()} == {
        "check.json",
        "check.md",
        "analog.json",
        "analog.md",
        "channel.json",
        "channel.md",
    }


@h.needs_ngspice
def test_cli_all_keeps_what_is_finished_and_resumes_from_it(tmp_path):
    # A run of many hours that is stopped must not leave an empty directory: the checks are written when they
    # are done and each testbench when it finishes; --resume takes those and runs the rest.
    benches = {"tb_rc.py": TB.split('@bench("broken"')[0]}
    root = h.design(tmp_path, h.RC, h.RC_TOML, benches=benches)
    out = tmp_path / "out"
    first = cs("all", str(root), "--out", str(out))
    assert first.exit_code in (0, 1), first.output
    assert not (out / "analog.partial.json").exists()  # a finished run leaves only the reports
    rows = json.loads((out / "analog.json").read_text())["rows"]
    # What an interrupted run leaves: the checks, and the first testbench in analog.partial.json.
    import hashlib

    md5 = hashlib.md5((root / "layouts/default/default.net").read_bytes()).hexdigest()
    kept = [dict(r) for r in rows if r["check"] == "rc_step"]
    kept[0]["value"] = "from the earlier run"
    partial = {"netlist_md5": md5, "mc": 0, "seed": 1, "benches": {"rc_step": kept}}
    (out / "analog.json").unlink()
    (out / "analog.partial.json").write_text(json.dumps(partial))
    again = cs("all", str(root), "--out", str(out), "--resume")
    assert again.exit_code == first.exit_code, again.output
    assert "rc_step: taken from the earlier run" in again.output
    assert "grid: 1 runs" in again.output and "rc_step: 6 runs" not in again.output
    now = json.loads((out / "analog.json").read_text())["rows"]
    assert [r["name"] for r in now] == [r["name"] for r in rows]
    assert now[0]["value"] == "from the earlier run"
    assert not (out / "analog.partial.json").exists()
    # Results of another plan are not mixed in.
    (out / "analog.partial.json").write_text(json.dumps(partial | {"seed": 2}))
    other = cs("all", str(root), "--out", str(out), "--resume")
    assert other.exit_code != 0 and "another run" in str(other.exception or other.output)
    assert cs("all", str(root), "--resume").exit_code != 0  # nowhere to resume from
    # --first changes the order the testbenches run in, not the report.
    swapped = cs("all", str(root), "--out", str(out), "--first", "grid")
    assert swapped.output.index("grid: 1 runs") < swapped.output.index("rc_step: 6 runs")
    assert [r["name"] for r in json.loads((out / "analog.json").read_text())["rows"]] == [
        r["name"] for r in rows
    ]
    # A file OUT/stop ends the run after the testbench that is running, with that one kept; --resume does the rest.
    (out / "analog.json").unlink()
    (out / "stop").write_text("")
    halted = cs("all", str(root), "--out", str(out), "--first", "grid")
    assert halted.exit_code == 3, halted.output
    assert "stopped after grid" in halted.output and "rc_step: 6 runs" not in halted.output
    assert not (out / "stop").exists() and not (out / "analog.json").exists()
    assert list(json.loads((out / "analog.partial.json").read_text())["benches"]) == ["grid"]
    rest = cs("all", str(root), "--out", str(out), "--resume")
    assert rest.exit_code == first.exit_code, rest.output
    assert "grid: taken from the earlier run" in rest.output, rest.output[:600]
    assert "rc_step: 6 runs" in rest.output, rest.output[:600]
    assert [r["name"] for r in json.loads((out / "analog.json").read_text())["rows"]] == [
        r["name"] for r in rows
    ]


@h.needs_ngspice
def test_cli_all_passes_the_time_limit_and_the_seed_on(tmp_path, monkeypatch):
    # A slow machine needs a longer limit per ngspice run than the default, in "all" as in "analog": without it the
    # only way to finish a long bench was to run it by itself.
    monkeypatch.setenv(
        "TMPDIR", str(tmp_path)
    )  # a run over its limit keeps its deck in the temporary directory
    root = h.design(
        tmp_path / "design",
        h.RC,
        h.RC_TOML,
        benches={"tb_rc.py": TB.split('@bench("broken"')[0]},
    )
    out = tmp_path / "out"
    result = cs(
        "all", str(root), "--timeout", "0.0001", "--seed", "7", "--out", str(out)
    )
    assert result.exit_code in (0, 1), result.output
    rows = json.loads((out / "analog.json").read_text())["rows"]
    assert any(
        row["status"] == "SKIP" and "ngspice ran longer" in json.dumps(row)
        for row in rows
    ), rows
