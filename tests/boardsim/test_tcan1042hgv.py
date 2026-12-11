"""The TCAN1042HGV-Q1 CAN transceiver: its pin data against the data sheet, and what the netlist checks do with it.

Every number here is from Texas Instruments SLLSES9D (revision D, October 2021) and is named with its table or
section. The data sheet covers eight devices; the model is the two with the "H" suffix (+/-70 V bus pins) and the
"V" suffix (a VIO pin that sets the logic levels).

The board is one CAN channel: the transceiver on 5 V and 3.3 V, an MCP2518FD controller on its TXD and RXD, 100 nF
at each supply pin, 120 Ohm across the bus pins, STB to ground.

* Without pin data the net that RXD drives is "input with nothing driving it"; with it the net is driven, at VIO.
* TXD and STB have pull-ups to VIO inside the part: an open pin is defined, and for STB that level is standby.
* The model has no SPICE side; its fidelity notes say what the pin data covers.
"""

from __future__ import annotations

import pytest
from click.testing import CliRunner

from circuit_synth.boardsim import Analysis, Board, checks, load_config
from circuit_synth.boardsim.parts import find as find_model
from circuit_synth.boardsim.parts.pindata import tcan1042hgv
from circuit_synth.boardsim.results import FAIL, INFO, PASS, SKIP, WARN
from circuit_synth.tools.cs_cli import cli

from . import helpers as h

TOML = """
[inputs.V5V]
min = 4.75
nom = 5.0
max = 5.25
source = "test"

[inputs.V3V3]
min = 3.135
nom = 3.3
max = 3.465
source = "test"

[inputs.V1V8]
min = 1.71
nom = 1.8
max = 1.89
source = "test"
"""


def board(
    value: str = "TCAN1042HGV",
    mpn: str = "TCAN1042HGVDRBRQ1",
    vio: str = "V3V3",
    txd: str = "CAN_TX",
    stb: str = "GND",
    bypass: bool = True,
    termination: str = "120Ω ±1%",
    extra: list[dict] | None = None,
) -> list[dict]:
    """One CAN channel, pins as Table 6-1 gives them for the devices with VIO (DRB package, pad 9)."""
    parts = [
        h.part(
            "U1",
            value,
            "can.transceiver",
            {
                "1": ("TXD", txd),
                "2": ("GND", "GND"),
                "3": ("VCC", "V5V"),
                "4": ("RXD", "CAN_RX"),
                "5": ("VIO", vio),
                "6": ("CANL", "CANL"),
                "7": ("CANH", "CANH"),
                "8": ("STB", stb),
                "9": ("EP", "GND"),
            },
            mpn=mpn,
        ),
        h.part(
            "U2",
            "MCP2518FD",
            "can.controller",
            {
                "1": ("VDD", vio),
                "2": ("VSS", "GND"),
                "3": ("TXCAN", "CAN_TX"),
                "4": ("RXCAN", "CAN_RX"),
            },
            mpn="MCP2518FDT-H/QBB",
        ),
    ]
    if bypass:
        parts += [
            h.capacitor("C1", "100nF ±10% 50V X7R", "can.c_vcc", "V5V"),
            h.capacitor("C2", "100nF ±10% 50V X7R", "can.c_vio", vio),
        ]
    if termination:
        parts.append(h.resistor("R1", termination, "can.r_term", "CANH", "CANL"))
    return parts + (extra or [])


def analysis(tmp_path, parts):
    config = load_config(h.design(tmp_path, parts, TOML))
    return Analysis(Board.load(config.netlist), config)


def run(tmp_path, parts, only=None):
    return checks.run(analysis(tmp_path, parts), only=only).rows


def find(rows, text):
    got = [r for r in rows if text in r.name]
    assert got, f"no row with {text!r} in {[r.name for r in rows]}"
    return got[0]


@pytest.fixture
def spec(tmp_path):
    """The model's data for one pin of the transceiver, by pin name."""
    part = analysis(tmp_path, board()).board.parts["U1"]
    model = find_model(part)
    return lambda name: model.pin_spec(part.pin(name))


# --- the model -----------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "mpn, found",
    [
        ("TCAN1042HGVDRBRQ1", True),  # the board's part: VSON-8
        ("TCAN1042HGVDRQ1", True),  # SOIC-8
        (
            "TCAN1042HVDRQ1",
            True,
        ),  # as HGV without the 5 Mbps rating: same pins and limits
        (
            "TCAN1042HGDRQ1",
            False,
        ),  # no VIO pin: logic levels from VCC, pin 5 not connected
        ("TCAN1042GVDRQ1", False),  # no "H": +/-58 V on the bus pins (section 7.1)
        ("TCAN1042VDRQ1", False),
        ("TCAN1042DRQ1", False),
    ],
)
def test_only_the_devices_with_70_v_bus_pins_and_vio_are_this_model(
    tmp_path, mpn, found
):
    part = analysis(tmp_path, board(value="CAN transceiver", mpn=mpn)).board.parts["U1"]
    model = find_model(part)
    assert (model is not None and model.name == "TCAN1042HGV") == found


def test_it_is_found_by_its_value_and_names_its_data_sheet(tmp_path):
    part = analysis(tmp_path, board(mpn="")).board.parts["U1"]
    model = find_model(part)
    assert model.name == "TCAN1042HGV" and "SLLSES9D" in model.doc
    assert not model.has_spice()


def test_supply_pins_carry_sections_7_1_7_4_and_11(spec):
    vcc, vio = spec("VCC"), spec("VIO")
    # 7.4: VCC 4.5..5.5 V; 7.1: 7 V; section 11: "a bypass capacitor, typically 0.1 uF ... VCC and VIO supply terminals".
    assert (vcc.op_min, vcc.op_max, vcc.abs_max, vcc.decap) == (4.5, 5.5, 7.0, 100e-9)
    # 7.4: "I/O Level-Shifting Voltage Range" 3..5.5 V: the lower end is 3 V, not 1.8 V.
    assert (vio.op_min, vio.op_max, vio.abs_max, vio.decap) == (3.0, 5.5, 7.0, 100e-9)
    assert (
        "section 7.4" in vcc.note
        and "section 7.4" in vio.note
        and "section 11" in vcc.note
    )


def test_supply_currents_are_those_of_section_7_7():
    r = tcan1042hgv.RATINGS
    # ICC, normal mode: dominant with 60 Ohm 40 typ / 70 max mA, with 50 Ohm 45 / 80 mA, with a bus fault 110 mA max;
    # recessive 1.5 typ / 2.5 max mA; standby 0.5 typ / 5 max uA.
    assert r["icc_dominant"] == (None, 40e-3, 70e-3)
    assert r["icc_dominant_50ohm"] == (None, 45e-3, 80e-3)
    assert r["icc_dominant_fault"] == (None, None, 110e-3)
    assert r["icc_recessive"] == (None, 1.5e-3, 2.5e-3)
    assert r["icc_standby"] == (None, 0.5e-6, 5e-6)
    # IIO: normal mode 90 typ / 300 max uA, standby 12 typ / 17 max uA.
    assert r["iio_normal"] == (None, 90e-6, 300e-6) and r["iio_standby"] == (
        None,
        12e-6,
        17e-6,
    )
    # Undervoltage: VCC rising 4.2 typ / 4.4 max V, falling 3.8 / 4.0 / 4.25 V; VIO 1.3 min / 2.75 max V.
    assert r["uv_vcc_rising"] == (None, 4.2, 4.4) and r["uv_vcc_falling"] == (
        3.8,
        4.0,
        4.25,
    )
    assert r["uv_vio"] == (1.3, None, 2.75)
    for figure in ("40 typ / 70 max mA", "1.5 typ / 2.5 max mA", "90 typ / 300 max uA"):
        assert figure in tcan1042hgv.NOTES or figure in " ".join(
            p.note for p in tcan1042hgv.PINS
        )


def test_rxd_is_a_push_pull_output_on_vio(spec):
    rxd = spec("RXD")
    # 7.7: VOH 0.8 x VIO min at IO = -2 mA, VOL 0.2 x VIO max at IO = +2 mA; 7.1: -0.3 V to "7 and VI <= VIO + 0.3".
    assert (rxd.kind, rxd.supply, rxd.voh, rxd.vol, rxd.iol) == (
        "out",
        "VIO",
        "0.8*VIO",
        "0.2*VIO",
        2e-3,
    )
    assert rxd.abs_max == "min(VIO+0.3, 7.0)" and not rxd.pull
    assert tcan1042hgv.RATINGS["io_rxd_abs_max"] == 8e-3  # 7.1: IO(RXD) -8..8 mA


def test_txd_and_stb_are_inputs_on_vio_with_pull_ups(spec):
    txd, stb = spec("TXD"), spec("STB")
    for pin in (txd, stb):
        # 7.7, devices with the "V" suffix: VIH 0.7 x VIO, VIL 0.3 x VIO; 7.1: -0.3 V to "7 and VI <= VIO + 0.3".
        assert (pin.kind, pin.supply, pin.vih, pin.vil) == (
            "in",
            "VIO",
            "0.7*VIO",
            "0.3*VIO",
        )
        assert pin.abs_max == "min(VIO+0.3, 7.0)"
        # 7.7: unpowered leakage -1..1 uA at 5.5 V with VCC = VIO = 0 V; 9.3.4.
        assert pin.tolerant_off
        # 9.3.5 says there is a pull-up, 9.3.7.2 that it goes to VIO.
        assert "9.3.5" in pin.note and "9.3.7.2" in pin.note
    # No resistance is stated, only the low-level input current with 5.5 V supplies (7.7): TXD -100 / -25 / -7 uA,
    # STB -20 / -2 uA. The model takes the largest: 5.5 V / 100 uA = 55 kOhm, 5.5 V / 20 uA = 275 kOhm.
    r = tcan1042hgv.RATINGS
    assert r["iil_txd"] == (-100e-6, -25e-6, -7e-6) and r["iil_stb"] == (
        -20e-6,
        None,
        -2e-6,
    )
    assert txd.pull == "up:55k" and 5.5 / -r["iil_txd"][0] == pytest.approx(55e3)
    assert stb.pull == "up:275k" and 5.5 / -r["iil_stb"][0] == pytest.approx(275e3)
    assert txd.cin == 5e-12  # 7.7: CI 5 pF typical


def test_bus_pins_take_70_v_either_way(spec):
    for name in ("CANH", "CANL"):
        pin = spec(name)
        # 7.1, devices with the "H" suffix: VBUS -70..70 V; 7.7: CI 24 typ / 30 max pF; 9.3.4: no load when unpowered.
        assert (pin.abs_min, pin.abs_max, pin.cin, pin.tolerant_off) == (
            -70.0,
            70.0,
            30e-12,
            True,
        )
    r = tcan1042hgv.RATINGS
    assert r["vbus_abs_max"] == 70.0 and r["vdiff_abs_max"] == 70.0
    # 7.7, receiver: common mode -30..30 V; thresholds 500..900 mV inside +/-20 V, 400..1000 mV inside +/-30 V.
    assert (
        r["vcm"] == (-30.0, None, 30.0)
        and r["vit"] == (0.5, None, 0.9)
        and r["vit_30v"] == (0.4, None, 1.0)
    )
    assert r["rin"] == (15e3, None, 40e3) and r["rid"] == (30e3, None, 80e3)


def test_every_pin_of_table_6_1_has_data_and_the_pad_is_ground(tmp_path):
    part = analysis(tmp_path, board()).board.parts["U1"]
    model = find_model(part)
    kinds = {pin.clean_name: model.pin_spec(pin).kind for pin in part.pins.values()}
    assert kinds == {
        "TXD": "in",
        "GND": "gnd",
        "VCC": "power_in",
        "RXD": "out",
        "VIO": "power_in",
        "CANL": "analog",
        "CANH": "analog",
        "STB": "in",
        "EP": "gnd",
    }


# --- what the netlist checks do with it ----------------------------------------------------------------------------------


def test_the_net_rxd_drives_is_driven(tmp_path):
    an = analysis(tmp_path, board())
    level = an.level("CAN_RX")
    assert "driver U1.RXD" in level.how and (level.vmin, level.vmax) == (3.135, 3.465)
    rows = checks.run(an).rows
    assert not [r for r in rows if "nothing driving" in r.name]
    # The file's board.toml also names V1V8, which this board does not have (a WARN of its own).
    assert not [
        r
        for r in rows
        if r.status in (FAIL, WARN) and not r.name.startswith("board.toml [")
    ]


def test_without_pin_data_the_net_is_not_decided(tmp_path):
    """What the model decides: without it, the transceiver's RXD may or may not drive the net.

    The input is not called floating (the part without a model may well be
    its driver); the row names that part, so the missing model is plain.
    """
    rows = run(tmp_path, board(value="XCVR", mpn="XCVR-1"), only="opendrain")
    assert not [r for r in rows if "nothing driving" in r.name]
    row = find(rows, "CAN_RX: input whose driver may be a part without a model")
    assert row.status == SKIP and "U2.RXCAN" in row.value and "U1.RXD" in row.value


def test_open_txd_and_stb_pins_are_defined_by_their_pull_ups(tmp_path):
    an = analysis(tmp_path, board(txd="TXD_OPEN", stb="STB_OPEN"))
    txd, stb = an.level("TXD_OPEN"), an.level("STB_OPEN")
    # Both sit at VIO: TXD recessive, STB in standby (Table 9-3: STB high = standby mode, driver off).
    assert (txd.vmin, txd.weak) == (3.135, 55e3)
    assert (stb.vmin, stb.weak) == (3.135, 275e3)
    rows = checks.run(an, only="opendrain").rows
    assert not [r for r in rows if "nothing driving" in r.name]
    assert find(rows, "inputs without a driver").status == PASS


@pytest.mark.parametrize(
    "pull_down, low, status",
    [
        # The pull-up carries up to 20 uA (5.5 V / 275 kOhm). Level = VIO x R / (R + 275 kOhm); VIL = 0.3 x VIO.
        ("10kΩ ±1%", 3.465 * 10 / 285, PASS),  # 0.12 V
        ("100kΩ ±1%", 3.465 * 100 / 375, PASS),  # 0.92 V of 0.3 x 3.465 = 1.04 V
        ("220kΩ ±1%", 3.465 * 220 / 495, FAIL),  # 1.54 V: neither low nor high
    ],
)
def test_a_pull_down_on_stb_has_to_win_against_the_pull_up(
    tmp_path, pull_down, low, status
):
    parts = board(
        stb="STB", extra=[h.resistor("R9", pull_down, "can.r_stb", "STB", "GND")]
    )
    an = analysis(tmp_path, parts)
    assert an.level("STB").vmax == pytest.approx(low, rel=1e-3)
    rows = checks.run(an, only="domains").rows
    assert find(rows, "logic inputs see valid high and low levels").status == status
    if status == FAIL:
        row = find(rows, "U1 TCAN1042HGV STB on STB")
        assert (
            "neither high nor low" in row.value
            and row.limit == "VIH 2.31 V, VIL 0.99 V"
        )


def test_a_1v8_logic_supply_is_under_the_recommended_range(tmp_path):
    rows = run(tmp_path, board(vio="V1V8"), only="rails")
    row = find(rows, "U1 TCAN1042HGV VIO on V1V8")
    assert row.status == FAIL and row.limit == "3.0 to 5.5 V operating"


def test_each_supply_pin_wants_its_100_nf(tmp_path):
    rows = run(tmp_path, board(), only="decoupling")
    for rail in ("V5V", "V3V3"):
        row = find(rows, f"{rail} in can: U1 TCAN1042HGV")
        assert (
            row.status == PASS
            and row.limit == ">= 100 nF for 1 pins"
            and "SLLSES9D" in row.source
        )
    bare = run(tmp_path / "bare", board(bypass=False), only="decoupling")
    assert find(bare, "V5V in can: U1 TCAN1042HGV").status == FAIL
    assert find(bare, "V3V3 in can: U1 TCAN1042HGV").status == FAIL


@pytest.mark.parametrize(
    "resistor, status, value",
    [
        ("120Ω ±1%", PASS, "R1: 120 Ohm between CANH and CANL, fitted"),
        ("60Ω ±1%", WARN, "R1: 60 Ohm between CANH and CANL, fitted"),
        ("", INFO, "none"),
    ],
)
def test_termination_on_the_board_is_reported(tmp_path, resistor, status, value):
    """Section 10.2.2.1: "Termination may be a single 120-ohm resistor at the end of the bus"."""
    row = find(
        run(tmp_path, board(termination=resistor), only="config"),
        "bus termination on the board",
    )
    assert (row.status, row.value) == (status, value)


def test_the_tcan334g_keeps_its_termination_row(tmp_path):
    """The row is shared with the 3.3 V transceiver, whose model it came from."""
    parts = [
        h.part(
            "U1",
            "TCAN334G",
            "can.transceiver",
            {
                "1": ("TXD", "CAN_TX"),
                "2": ("GND", "GND"),
                "3": ("VCC", "V3V3"),
                "6": ("CANL", "CANL"),
                "7": ("CANH", "CANH"),
            },
            mpn="TCAN334GDCNR",
        ),
        h.capacitor("C1", "100nF ±10% 50V X7R", "can.c_vcc", "V3V3"),
        h.resistor("R1", "120Ω ±1%", "can.r_term", "CANH", "CANL"),
    ]
    row = find(
        run(tmp_path, parts, only="config"),
        "U1 TCAN334G (can.transceiver): bus termination on the board",
    )
    assert (row.status, row.value) == (
        PASS,
        "R1: 120 Ohm between CANH and CANL, fitted",
    )


# --- cs sim models -------------------------------------------------------------------------------------------------------


def test_cs_sim_models_prints_what_the_pin_data_covers():
    result = CliRunner().invoke(cli, ["sim", "models", "TCAN1042HGV", "-v"])
    assert result.exit_code == 0
    out = result.output
    assert (
        "TCAN1042HGV: 5 V CAN FD transceiver" in out
        and "has: pin data, configuration checks" in out
    )
    assert "source: Texas Instruments SLLSES9D" in out
    assert "captures: RXD: push-pull output on VIO" in out
    assert "captures: TXD and STB pull-ups to VIO" in out
    assert "leaves out: supply currents in the power budget" in out
    assert "leaves out: no SPICE model" in out
    assert "data sheet figures: Table 6-1 (pins)" in out


def test_a_model_without_fidelity_notes_prints_as_before():
    out = CliRunner().invoke(cli, ["sim", "models", "TCAN334G", "-v"]).output
    assert (
        "TCAN334G: 3.3 V CAN FD transceiver" in out
        and "captures:" not in out
        and "leaves out:" not in out
    )
