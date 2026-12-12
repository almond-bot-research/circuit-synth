"""`cs sim check` on boards with parts that have no model, as the Almond boards in circuits-py have.

Each case is a misreading found on a real board (mantis, jelly_legs,
almond_safety, almond_can_hub): what the check said, and what it says now.
"""

from __future__ import annotations

import pytest

from circuit_synth.boardsim import Analysis, Board, checks, load_config
from circuit_synth.boardsim.results import FAIL, INFO, PASS, SKIP

from . import helpers as h

V24 = """
[inputs.V24]
min = 20.0
nom = 24.0
max = 29.5
source = "test"

[externals.VBUS]
min = 4.35
nom = 5.0
max = 5.5
supply = true
source = "test"
"""


def mantis_power(b340a_mpn: str = "B340A-E3/61T") -> list[dict]:
    """Mantis's supply: V24 through a B340A (no model) and USB VBUS through a B5819W, ORed into a TPS560430."""
    return [
        h.part(
            "D5",
            "B340A",
            "or_diode_24v",
            {"2": ("A", "V24"), "1": ("K", "VIN_BUCK")},
            mpn=b340a_mpn,
        ),
        h.part(
            "D6",
            "B5819W",
            "or_diode_vbus",
            {"2": ("A", "VBUS"), "1": ("K", "VIN_BUCK")},
            mpn="B5819W",
        ),
        h.part(
            "U1",
            "TPS560430X3FDBVR",
            "buck.regulator",
            {
                "1": ("CB", "CB"),
                "2": ("GND", "GND"),
                "3": ("FB", "V3V3"),
                "4": ("EN", "VIN_BUCK"),
                "5": ("VIN", "VIN_BUCK"),
                "6": ("SW", "SW"),
            },
            mpn="TPS560430X3FDBVR",
        ),
        h.capacitor("C1", "100nF ±10% 50V X7R", "buck.c_boot", "CB", "SW"),
        h.capacitor("C2", "2.2µF ±10% 50V X7R", "buck.c_in", "VIN_BUCK"),
        h.capacitor("C3", "22µF ±10% 10V X7R", "buck.c_out", "V3V3"),
        h.part(
            "L1",
            "10uH",
            "buck.inductor",
            {"1": "SW", "2": "V3V3"},
            mpn="SDCL1V4030-100M-R",
        ),
    ]


def _dir(tmp_path):
    """A fresh directory for each design written in one test."""
    n = len(list(tmp_path.iterdir()))
    path = tmp_path / f"d{n}"
    path.mkdir()
    return path


def analysis(tmp_path, parts, toml=V24) -> Analysis:
    config = load_config(h.design(_dir(tmp_path), parts, toml))
    return Analysis(Board.load(config.netlist), config)


def rows(tmp_path, parts, toml=V24, only=None):
    return checks.run(analysis(tmp_path, parts, toml), only=only).rows


def find(got, text):
    hits = [r for r in got if text in r.name]
    assert hits, f"no row with {text!r}: {[r.name for r in got]}"
    return hits[0]


def test_a_diode_or_with_an_unmodelled_leg_takes_both_legs(tmp_path):
    # Before: VIN_BUCK came from the USB leg alone (4.35 to 5.4 V) and the buck's input range failed.
    an = analysis(tmp_path, mantis_power())
    rail = an.rails["VIN_BUCK"]
    assert rail.vmax == pytest.approx(
        29.5
    )  # the B340A leg, taken with no drop at the top
    assert rail.vmin == pytest.approx(19.0)  # and 1 V at the bottom
    assert "no model" in rail.origin
    got = rows(tmp_path, mantis_power(), only="config,opendrain")
    assert not [r for r in got if r.status == FAIL], [
        r.name for r in got if r.status == FAIL
    ]


def test_the_switching_node_of_a_buck_is_no_rail(tmp_path):
    # Before: the inductor was a link, so /buck/SW was reported as a 3.3 V rail.
    an = analysis(tmp_path, mantis_power())
    assert "SW" not in an.rails
    assert "V3V3" in an.rails


def test_a_leg_whose_source_is_unknown_is_reported(tmp_path):
    parts = mantis_power() + [
        h.part(
            "D17",
            "B5819W",
            "hold_out_diode",
            {"2": ("A", "V24_HOLD"), "1": ("K", "VIN_BUCK")},
            mpn="B5819W",
        ),
        h.capacitor("C41", "470µF 35V", "hold_cap", "V24_HOLD"),
    ]
    got = rows(tmp_path, parts, only="rails")
    row = find(got, "rail VIN_BUCK: not every source is known")
    assert row.status == SKIP and "D17" in row.value and "V24_HOLD" in row.value


def test_a_flyback_diode_across_a_relay_coil_is_no_supply_leg(tmp_path):
    parts = mantis_power() + [
        h.part(
            "K2",
            "G2RL-2 DC24",
            "k_sw",
            {"1": ("1", "V24"), "8": ("8", "K_SW_COIL")},
            mpn="G2RL-2 DC24",
        ),
        h.part(
            "D9",
            "1N4148WS",
            "k_sw_flyback",
            {"2": ("A", "K_SW_COIL"), "1": ("C", "V24")},
            mpn="1N4148WS",
        ),
    ]
    got = rows(tmp_path, parts, only="rails")
    assert not [r for r in got if "not every source" in r.name and "V24" in r.name]


def test_board_toml_names_a_net_the_netlist_does_not_have(tmp_path):
    parts = [
        h.part(
            "D5",
            "B340A",
            "d",
            {"2": ("A", "/V24"), "1": ("K", "VIN")},
            mpn="B340A-E3/61T",
        )
    ]
    got = rows(tmp_path, parts, only="rails")
    row = find(got, "board.toml [inputs.V24]")
    assert row.status == FAIL and "/V24" in row.value


STATED = (
    V24
    + """
[rails.V5V]
min = 5.152
nom = 5.324
max = 5.501
from = "V24"
made_by = "U2"
efficiency = 0.85
amps_max = 3.0
source = "LMR51430 data sheet: VFB 0.591 / 0.6 / 0.609 V, 100k / 12.7k"

[[loads]]
rail = "V5V"
name = "load"
amps = 3.5
source = "test"
"""
)


def lmr51430() -> list[dict]:
    """A buck without a model in circuit-synth (the jelly_legs and almond_can_hub 5.3 V bucks)."""
    return [
        h.part(
            "U2",
            "LMR51430XDDCR",
            "buck.regulator",
            {
                "1": ("GND", "GND"),
                "2": ("SW", "SW2"),
                "3": ("VIN", "V24"),
                "4": ("FB", "FB2"),
                "5": ("EN", "V24"),
                "6": ("CB", "CB2"),
            },
            mpn="LMR51430XDDCR",
        ),
        h.part("L2", "10uH", "buck.inductor", {"1": "SW2", "2": "V5V"}),
        h.resistor("R1", "100kΩ ±1% 100mW", "buck.r_top", "FB2", "V5V"),
        h.resistor("R2", "12.7kΩ ±1% 100mW", "buck.r_bot", "FB2", "GND"),
    ]


def test_a_rail_of_a_part_without_a_model_is_taken_from_board_toml(tmp_path):
    an = analysis(tmp_path, lmr51430(), STATED)
    rail = an.rails["V5V"]
    assert (rail.vmin, rail.vmax) == (5.152, 5.501)
    assert "stated in board.toml (no model of U2 LMR51430XDDCR)" in rail.origin
    got = rows(tmp_path, lmr51430(), STATED, only="budget")
    # 3.5 A against the stated 3 A rating; the input current follows at the stated efficiency.
    assert find(got, "V5V: sustained load against the rating of U2").status == FAIL
    v24 = find(got, "V24: input current")
    assert v24.value.startswith(
        "1.13 A"
    )  # 3.5 A x 5.501 V / (0.85 x 20 V), at the lowest input


def test_without_the_statement_the_unknown_rail_names_the_part_without_a_model(
    tmp_path,
):
    parts = lmr51430() + [
        h.part(
            "U4",
            "TCAN334GDCNR",
            "xcvr",
            {"3": ("VCC", "V5V"), "2": ("GND", "GND")},
            mpn="TCAN334GDCNR",
        )
    ]
    got = rows(tmp_path, parts, only="rails")
    row = find(got, "supply pins on V5V")
    assert row.status == SKIP and "U2 LMR51430XDDCR" in row.note


@pytest.mark.parametrize("stated_max, status", [(3.4, PASS), (3.32, FAIL)])
def test_a_statement_is_compared_with_the_model_once_there_is_one(
    tmp_path, stated_max, status
):
    toml = (
        V24
        + f"""
[rails.V3V3]
min = 3.2
max = {stated_max}
made_by = "U1"
source = "stated before the TPS560430 had a model"
"""
    )
    an = analysis(tmp_path, mantis_power(), toml)
    assert an.rails["V3V3"].stated is None  # the model's rail is used
    got = rows(tmp_path, mantis_power(), toml, only="rails")
    assert find(got, "rail V3V3: board.toml statement").status == status


def test_a_usb_supply_with_a_load_behind_it_does_not_stop_the_budget(tmp_path):
    # Before: KeyError, the budget looked a supply external up in [inputs].
    toml = V24.replace("[inputs.V24]", "[inputs.V24_UNUSED]") + (
        '\n[[loads]]\nrail = "V3V3"\nname = "mcu"\namps = 0.1\nsource = "test"\n'
    )
    got = rows(tmp_path, mantis_power(), toml, only="budget")
    assert find(got, "VBUS: input current").status == INFO


def test_drain_behind_a_part_without_a_model_is_not_passed_at_0_v(tmp_path):
    # Before: "drain-source voltage: up to 0.0 V", PASS, for a drain behind a relay coil.
    parts = [
        h.part(
            "K2",
            "G2RL-2 DC24",
            "k_sw",
            {"1": ("1", "V24"), "8": ("8", "K_SW_COIL")},
            mpn="G2RL-2 DC24",
        ),
        h.part(
            "Q2",
            "BSS138P",
            "k_sw_driver",
            {"1": ("G", "GATE"), "2": ("S", "GND"), "3": ("D", "K_SW_COIL")},
            mpn="BSS138P,215",
        ),
        h.resistor("R13", "100kΩ ±1%", "r_gate", "GATE", "GND"),
    ]
    got = rows(tmp_path, parts, only="config")
    row = find(got, "Q2 BSS138P (k_sw_driver): drain-source voltage")
    assert row.status == SKIP and "K_SW_COIL" in row.value


def test_an_input_next_to_a_part_without_a_model_is_not_called_floating(tmp_path):
    # Before: FAIL "input with nothing driving it" for an SPI line the MCU (no model) drives.
    parts = mantis_power() + [
        h.part(
            "U3",
            "TPS560430X3FDBVR",
            "buck2.regulator",
            {
                "2": ("GND", "GND"),
                "3": ("FB", "V3V3_B"),
                "4": ("EN", "EN_B"),
                "5": ("VIN", "VIN_BUCK"),
                "6": ("SW", "SW_B"),
            },
            mpn="TPS560430X3FDBVR",
        ),
        h.part(
            "U12", "RP2354A", "mcu", {"30": ("GPIO18", "EN_B")}, mpn="SC1511(13)-A4"
        ),
    ]
    got = rows(tmp_path, parts, only="opendrain,domains")
    row = find(got, "EN_B: input whose driver may be a part without a model")
    assert row.status == SKIP and "U12.GPIO18" in row.value
    assert "U12" in find(got, "parts without a model").value


def test_a_low_side_fet_on_a_switching_node_is_no_open_drain_output(tmp_path):
    # The carrier boards' discrete 12 V buck: once its switching node stopped being a "rail" at the
    # output voltage, the low-side FET's drain read as an open-drain output without a pull-up.
    parts = [
        h.part(
            "U3",
            "CTRL",
            "buck_12v.ctrl",
            {"1": ("SW", "SW"), "2": ("VIN", "V24"), "3": ("GND", "GND")},
            mpn="CTRL-1",
        ),
        h.part(
            "Q4",
            "BSS138P",
            "buck_12v.q_ls",
            {"1": ("G", "LO"), "2": ("S", "GND"), "3": ("D", "SW")},
            mpn="BSS138P,215",
        ),
        h.part("L1", "10uH", "buck_12v.inductor", {"1": "SW", "2": "V12"}),
        h.part("TP1", "TestPoint", "tp_sw", {"1": "SW"}),
    ]
    got = rows(tmp_path, parts, only="opendrain,config")
    assert not [r for r in got if r.name.startswith("SW:")]
    row = find(got, "Q4 BSS138P (buck_12v.q_ls): drain-source voltage")
    assert row.status == SKIP and "switching node" in row.value


def test_a_fet_with_one_end_on_a_rail_keeps_its_bound(tmp_path):
    # Back-to-back input FETs: the common source has no level, the drain is on the input. The input's
    # level still bounds the voltage across the FET, as before.
    parts = [
        h.part(
            "Q1",
            "BSS138P",
            "fet_a",
            {"1": ("G", "GATE"), "2": ("S", "SRC"), "3": ("D", "V24")},
            mpn="BSS138P,215",
        ),
        h.resistor("R1", "1kΩ ±1%", "r_gate", "GATE", "SRC"),
    ]
    got = rows(tmp_path, parts, only="config")
    row = find(got, "Q1 BSS138P (fet_a): drain-source voltage")
    assert row.status == PASS and "29.5 V" in row.value and "SRC" in row.note



@pytest.mark.parametrize(
    "figure, slack",
    [(5.501, 0.0005), ("5.5014", 0.00005), (19.95, 1e-6), (30, 1e-6), (5.5, 1e-6)],
)
def test_a_statement_agrees_with_the_model_to_the_millivolt_it_is_written_with(figure, slack):
    # Before: a model at 5.5014 V failed a statement of 5.501 V written from the same data sheet figures.
    from circuit_synth.boardsim.checks.rails import _half_digit

    assert _half_digit(figure) == pytest.approx(slack)
