"""Signal switches in the netlist checks: the TMUX1511 model, and what the checks do with a switch.

The board is the smallest one with the question in it: a controller side
with pull-ups to a rail that is up early (``M_SCL``, ``M_SDA``), a
deserializer whose I2C pins take no voltage before their own supply, which
comes up late (``T_SCL``, ``T_SDA``), and a TMUX1511 between the two.

* The I2C check follows the bus through the switch: pull-ups of the far
  side with the on-resistance in series, capacitance of both sides plus the
  channel's.
* The sequencing rule of the domains check asks whether the switch keeps the
  early pull-ups off the unpowered pins: it is open while its supply or its
  control input is low.
* The model holds the part against its own data sheet (TI SCDS390B).
"""

from __future__ import annotations

import pytest

from circuit_synth.boardsim import Analysis, Board, checks, load_config
from circuit_synth.boardsim.parts import find as find_model
from circuit_synth.boardsim.results import FAIL, INFO, PASS, WARN

from . import helpers as h

TOML = """
[inputs.V_EARLY]
min = 1.71
nom = 1.8
max = 1.89
source = "test"

[inputs.V_LATE]
min = 1.71
nom = 1.8
max = 1.89
source = "test"

[inputs.V3_LATE]
min = 3.135
nom = 3.3
max = 3.465
source = "test"

[inputs.V5_EARLY]
min = 4.75
nom = 5.0
max = 5.25
source = "test"

[sequence]
order = ["early", "late"]

[sequence.rails]
V_EARLY = "early"
V5_EARLY = "early"
V_LATE = "late"
V3_LATE = "late"
"""

OPEN = "unconnected-(U1-{}-Pad{})"


def switch(vdd: str = "V_LATE", sel: str = "V_LATE", sel2: str | None = None) -> dict:
    """A TMUX1511: channel 1 in SCL, channel 2 in SDA, channel 3 in an enable line, channel 4 unused."""
    return h.part(
        "U1",
        "TMUX1511",
        "sw",
        {
            "1": ("SEL1", sel),
            "2": ("S1", "M_SCL"),
            "3": ("D1", "T_SCL"),
            "4": ("SEL2", sel if sel2 is None else sel2),
            "5": ("S2", "M_SDA"),
            "6": ("D2", "T_SDA"),
            "7": ("GND", "GND"),
            "8": ("D3", "T_EN"),
            "9": ("S3", "M_EN"),
            "10": ("SEL3", sel),
            "11": ("D4", OPEN.format("D4", 11)),
            "12": ("S4", OPEN.format("S4", 12)),
            "13": ("SEL4", OPEN.format("SEL4", 13)),
            "14": ("VDD", vdd),
        },
        mpn="TMUX1511PWR",
    )


def deserializer(ref: str = "U2", scl: str = "T_SCL", sda: str = "T_SDA") -> list[dict]:
    """A MAX96724 at 0x27 (CFG0 to ground): I2C pins rated VDDIO + 0.3 V, 40 kOhm to VDDIO inside."""
    return [
        h.part(
            ref,
            "MAX96724",
            f"des_{ref}",
            {
                "1": ("VDDIO", "V_LATE"),
                "2": ("SCL", scl),
                "3": ("SDA", sda),
                "4": ("CFG0", f"CFG0_{ref}"),
                "5": ("GND", "GND"),
            },
            mpn="MAX96724GTN/V+",
        ),
        h.resistor(f"R9{ref[1:]}", "10kΩ ±1%", f"r_cfg_{ref}", f"CFG0_{ref}", "GND"),
    ]


def board(
    vdd: str = "V_LATE",
    sel: str = "V_LATE",
    pull_rail: str = "V_EARLY",
    sel2: str | None = None,
    extra: list[dict] | None = None,
) -> list[dict]:
    return [
        switch(vdd, sel, sel2),
        h.capacitor("C1", "100nF ±10% 50V X7R", "c_sw", vdd),
        h.resistor("R1", "2.2kΩ ±1%", "r_scl", "M_SCL", pull_rail),
        h.resistor("R2", "2.2kΩ ±1%", "r_sda", "M_SDA", pull_rail),
        *deserializer(),
        *(extra or []),
    ]


def analysis(tmp_path, parts, toml=TOML):
    config = load_config(h.design(tmp_path, parts, toml))
    return Analysis(Board.load(config.netlist), config)


def run(tmp_path, parts, only=None, toml=TOML):
    return checks.run(analysis(tmp_path, parts, toml), only=only).rows


def find(rows, text):
    got = [r for r in rows if text in r.name]
    assert got, f"no row with {text!r} in {[r.name for r in rows]}"
    return got[0]


# --- the model -----------------------------------------------------------------------------------------------------------


def test_tmux1511_is_found_and_carries_the_data_sheet_figures(tmp_path):
    an = analysis(tmp_path, board())
    part = an.board.parts["U1"]
    model = find_model(part)
    assert model.name == "TMUX1511" and "SCDS390B" in model.doc
    # SCDS390B section 5.5 / 5.6: RON 4.5 Ohm max, CON 6 pF max, COFF 4 pF max, IPOFF 2 uA max (VDD = 0 V, to 3.6 V).
    assert (model.r_on, model.c_on, model.c_off) == (4.5, 6e-12, 4e-12)
    assert model.leak_off == 2e-6 and model.off_protected and model.v_off_max == 3.6
    vdd = model.pin_spec(part.pin("VDD"))
    assert (vdd.op_min, vdd.op_max, vdd.abs_max, vdd.decap) == (1.5, 5.5, 6.0, 100e-9)
    sel = model.pin_spec(part.pin("SEL1"))
    # 1.8 V logic thresholds that do not move with VDD, 6 MOhm to ground, may be high before VDD (Fail-Safe Logic).
    assert (sel.vih, sel.vil, sel.pull, sel.tolerant_off) == (1.2, 0.45, "down:6M", True)
    pin = model.pin_spec(part.pin("D1"))
    assert pin.abs_max == 6.0 and pin.tolerant_off and pin.cin == 4e-12


def test_channels_follow_the_netlist_and_one_that_cannot_close_is_left_out(tmp_path):
    an = analysis(tmp_path, board())
    part = an.board.parts["U1"]
    paths = {p.name: p for p in find_model(part).switches(part, an)}
    assert set(paths) == {"S1-D1", "S2-D2", "S3-D3", "S4-D4"}
    one = paths["S1-D1"]
    assert (one.a, one.b, one.enable, one.enable_name) == ("M_SCL", "T_SCL", "V_LATE", "SEL1")
    assert one.pins == ("2", "3") and one.supply == "VDD" and one.enable_high
    # Channel 4 has open pins and an open control input: it is no path between two nets.
    assert {p.name for _part, p in an.switch_paths()} == {"S1-D1", "S2-D2", "S3-D3"}
    assert [(far, p.name) for far, _part, p in an.joined("T_SCL")] == [("M_SCL", "S1-D1")]
    # SEL tied to ground: the channel never closes, and the checks do not follow it.
    off = analysis(tmp_path / "off", board(sel="GND"))
    assert off.switch_paths() == [] and off.joined("T_SCL") == []


def test_level_and_pulls_of_a_net_include_what_a_closed_channel_joins(tmp_path):
    an = analysis(tmp_path, board())
    here = an.pulls("T_SCL", through=False)
    assert [(other, ohms) for other, ohms, _who in here] == [("V_LATE", 40e3)]
    far = [x for x in an.pulls("T_SCL") if "through" in x[2]]
    assert [(other, ohms, who) for other, ohms, who in far] == [
        ("V_EARLY", pytest.approx(2204.5), "R1 through U1 S1-D1")
    ]
    assert an.level("T_SCL").rails == {"V_LATE", "V_EARLY"}
    # T_EN has nothing on it but the switch: its level is that of the net behind the channel.
    parts = board(extra=[h.resistor("R3", "10kΩ ±1%", "r_en", "M_EN", "V_EARLY")])
    an = analysis(tmp_path / "en", parts)
    assert an.level("T_EN").vmax == pytest.approx(1.89, abs=1e-3)
    assert analysis(tmp_path / "off", board(sel="GND")).level("T_SCL").rails == {"V_LATE"}


# --- I2C through the switch ---------------------------------------------------------------------------------------------


def test_i2c_rise_time_uses_the_pull_ups_behind_the_switch(tmp_path):
    rows = run(tmp_path, board(), only="i2c")
    pull = find(rows, "SCL: pull-up")
    assert pull.status == PASS and "2.2k (R1 through U1 S1-D1)" in pull.name
    assert "40k (U2.SCL internal)" in pull.name
    rise = find(rows, "SCL: rise time at 400 kHz")
    # 40 kOhm inside the deserializer in parallel with 2.2 kOhm + 4.5 Ohm; 30 pF of traces (the default),
    # 3 pF of the deserializer's pin and 6 pF of the closed channel: no 10 pF per switch pin.
    r_par = 1 / (1 / 40e3 + 1 / 2204.5)
    cap = 30e-12 + 3e-12 + 6e-12
    assert rise.status == PASS
    assert rise.value == f"{0.8473 * r_par * cap * 1e9:.0f} ns with {cap * 1e12:.0f} pF"
    assert "T_SCL + M_SCL" in rise.note and "U1 TMUX1511 S1-D1" in rise.note
    # The same bus with the control inputs tied low: the far pull-ups are not on it, and 40 kOhm is too weak.
    rows = run(tmp_path / "off", board(sel="GND"), only="i2c")
    assert "R1" not in find(rows, "SCL: pull-up").name
    assert find(rows, "SCL: rise time at 400 kHz").status == FAIL


def test_i2c_bus_is_one_bus_on_both_sides_and_named_by_either(tmp_path):
    for side, nets in (("target", ("T_SCL", "T_SDA")), ("controller", ("M_SCL", "M_SDA"))):
        toml = (
            TOML
            + f'\n[i2c.CAM]\nscl = "{nets[0]}"\nsda = "{nets[1]}"\nspeed = "fast"\ntrace_pf = 20\n'
            + '\n[i2c.CAM.expect]\n0x27 = "deserializer"\n'
        )
        rows = run(tmp_path / side, board(), only="i2c", toml=toml)
        assert find(rows, "bus CAM: address map").status == PASS
        assert "29 pF" in find(rows, "bus CAM SCL: rise time").value  # 20 + 3 + 6
    # A second target on the controller's side with the same address is on the same bus.
    twin = board(extra=deserializer("U3", "M_SCL", "M_SDA"))
    rows = run(tmp_path / "twin", twin, only="i2c")
    clash = find(rows, "address conflict")
    assert clash.status == FAIL and "U2" in clash.value and "U3" in clash.value
    assert len([r for r in rows if "rise time" in r.name]) == 2  # one bus, two lines


# --- sequencing: is the pin behind the switch driven before its supply? ----------------------------------------------------


def seq_rows(tmp_path, **kw):
    rows = run(tmp_path, board(**kw), only="domains")
    pins = [r for r in rows if r.name.endswith("driven before its supply")]
    return pins, find(rows, "no pin driven from a rail that is up before the pin's supply")


def test_without_the_switch_the_early_pull_up_is_a_finding(tmp_path):
    # The same board with the switch taken out and the nets of its two sides joined.
    join = {"M_SCL": "T_SCL", "M_SDA": "T_SDA"}
    direct = [
        p | {"pins": {n: (f, join.get(net, net)) for n, (f, net) in p["pins"].items()}}
        for p in board()
        if p["ref"] not in ("U1", "C1")
    ]
    rows = run(tmp_path, direct, only="domains")
    pins = [r for r in rows if r.name.endswith("driven before its supply")]
    assert [r.status for r in pins] == [WARN, WARN] and "2.2 kOhm" in pins[0].value


def test_switch_that_is_powered_with_the_pin_keeps_the_pull_up_off_it(tmp_path):
    pins, summary = seq_rows(tmp_path)
    assert [r.status for r in pins] == [PASS, PASS]
    scl = pins[0]
    assert scl.name == "U2 MAX96724 SCL on T_SCL: driven before its supply"
    assert "1.89 V from R1 to V_EARLY through U1 TMUX1511 S1-D1" in scl.value
    assert "open switch until group late" in scl.value
    # What is left is the open channel's leakage, 2 uA, across the deserializer's own 40 kOhm.
    assert "at most 2 uA, 80 mV across the 40 kOhm" in scl.value
    assert scl.limit.startswith("0.30 V with the supply at 0 V")
    assert "SCDS390B" in scl.source and "supply V_LATE in group late" in scl.note
    assert summary.status == PASS
    assert summary.value.startswith("2 pin/source pairs checked, 0 findings; 2 of the pairs are kept apart")


def test_open_switch_needs_only_one_of_supply_and_control_low(tmp_path):
    # Control input high early, supply late: the part is unpowered and has powered-off protection.
    pins, summary = seq_rows(tmp_path / "sel_early", sel="V_EARLY")
    assert [r.status for r in pins] == [PASS, PASS] and summary.status == PASS
    assert "SEL1 on V_EARLY can be high from group early" in pins[0].note
    # Supply early, control input held low until the late rail is up.
    pins, summary = seq_rows(tmp_path / "vdd_early", vdd="V_EARLY")
    assert [r.status for r in pins] == [PASS, PASS] and summary.status == PASS


def test_switch_that_closes_before_the_pins_supply_isolates_nothing(tmp_path):
    pins, summary = seq_rows(tmp_path, vdd="V_EARLY", sel="V_EARLY")
    assert [r.status for r in pins] == [WARN, WARN]
    assert "through U1 TMUX1511 S1-D1" in pins[0].value
    assert "while the pin's supply (group late) is off" in pins[0].value
    assert "mA through 2.2 kOhm" in pins[0].value
    assert summary.status == WARN and "2 findings" in summary.value


def test_switch_without_powered_off_protection_gets_no_credit_while_unpowered(tmp_path, monkeypatch):
    an = analysis(tmp_path, board(sel="V_EARLY"))
    model = find_model(an.board.parts["U1"])
    monkeypatch.setattr(model, "off_protected", False)
    rows = checks.run(an, only="domains").rows
    pins = [r for r in rows if r.name.endswith("driven before its supply")]
    assert [r.status for r in pins] == [WARN, WARN]
    assert "no powered-off protection" in pins[0].note


def test_isolated_net_that_nothing_holds_is_a_warning(tmp_path):
    # An enable line: 10 kOhm to the early rail on one side, an input rated VDD + 0.3 V and no resistor on the other.
    extra = [
        h.resistor("R3", "10kΩ ±1%", "r_en", "M_EN", "V_EARLY"),
        h.part(
            "U4",
            "MAX20087",
            "poc",
            {"15": ("EN", "T_EN"), "11": ("VDD", "V3_LATE"), "12": ("GND", "GND")},
            mpn="MAX20087ATPA/VY+",
        ),
    ]
    rows = run(tmp_path, board(extra=extra), only="domains")
    row = find(rows, "U4 MAX20087 EN on T_EN: driven before its supply")
    assert row.status == WARN and "no resistor holds the net" in row.value
    held = extra + [h.resistor("R4", "100kΩ ±1%", "r_en_dn", "T_EN", "GND")]
    rows = run(tmp_path / "held", board(extra=held), only="domains")
    row = find(rows, "U4 MAX20087 EN on T_EN: driven before its supply")
    assert row.status == PASS and "200 mV across the 100 kOhm" in row.value


# --- the part against its own data sheet -----------------------------------------------------------------------------------


def test_switch_rows_say_what_each_channel_joins_and_from_when(tmp_path):
    rows = run(tmp_path, board(), only="config")
    row = find(rows, "U1 TMUX1511 (sw): channel S1-D1")
    assert row.status == INFO and "M_SCL to T_SCL" in row.value
    assert "on while SEL1 (V_LATE) is high" in row.value and "can be on from group late" in row.value
    assert find(rows, "U1 TMUX1511 (sw): signal range with the supply up").status == PASS
    off = find(rows, "U1 TMUX1511 (sw): powered-off protection")
    assert off.status == PASS and "1.89 V" in off.value and "<= 3.6 V" in off.limit
    assert not [r for r in rows if "channel S4-D4" in r.name]  # not used
    # A channel with nets on both pins and its control input on ground never conducts.
    rows = run(tmp_path / "tied", board(sel2="GND"), only="config")
    assert find(rows, "channel S2-D2").status == WARN
    assert "never on (SEL2 on GND)" in find(rows, "channel S2-D2").value


def test_switch_pins_are_held_against_the_signal_range_and_the_powered_off_limit(tmp_path):
    rows = run(tmp_path, board(pull_rail="V5_EARLY"), only="config")
    live = find(rows, "U1 TMUX1511 (sw): signal range with the supply up")
    # 5.25 V through 2.2 kOhm against the deserializer's 40 kOhm to 1.89 V; the limit is 2 x VDD at its lowest, 1.71 V.
    assert live.status == FAIL and "5.07 V" in live.value and "<= 3.42 V" in live.limit
    off = find(rows, "U1 TMUX1511 (sw): powered-off protection")
    assert off.status == FAIL and "5.25 V" in off.value and "V_LATE, group late" in off.value
    # With its supply up first nothing reaches the part unpowered.
    rows = run(tmp_path / "first", board(vdd="V_EARLY"), only="config")
    off = find(rows, "U1 TMUX1511 (sw): powered-off protection")
    assert off.status == PASS and "no source" in off.value


def test_decoupling_of_the_switch_is_checked_from_its_pin_data(tmp_path):
    # The switch alone on its rail (the deserializer asks for far more on the rail it shares in the other tests).
    rows = run(tmp_path, board(vdd="V_EARLY"), only="decoupling")
    row = find(rows, "U1 TMUX1511")
    assert row.status == PASS and ">= 100 nF" in row.limit
    bare = [p for p in board(vdd="V_EARLY") if p["ref"] != "C1"]
    assert find(run(tmp_path / "bare", bare, only="decoupling"), "U1 TMUX1511").status == FAIL
