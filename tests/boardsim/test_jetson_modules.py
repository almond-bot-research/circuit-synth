"""The Jetson module models: which one a carrier connector gets, and the AGX Orin model against its documents.

The Jetson AGX Orin and the Jetson Thor sit on the same connector (Molex
203456-0003).  The first part holds the choice between their models: by the
pin names of the symbol, either way round, whatever the order the models
are registered in.  The second part holds the AGX Orin model against NVIDIA
DG-10653-001 v1.7 and DS-10662-001 v1.8: the pin table loads, the figures
are the documents', the sequencing requirements are there, and the SPICE
side follows the design guide's sequencing figures.
"""

from __future__ import annotations

import re
from collections import Counter

import pytest

from circuit_synth.boardsim import Analysis, Board, checks, load_config
from circuit_synth.boardsim.parts import _jetson, all_models, find
from circuit_synth.boardsim.parts import jetson_agx_orin as agx
from circuit_synth.boardsim.parts import jetson_thor as thor
from circuit_synth.boardsim.parts.base import REGISTRY
from circuit_synth.boardsim.parts.pindata import jetson_agx_orin as agx_data
from circuit_synth.boardsim.parts.pindata import jetson_thor as thor_data
from circuit_synth.boardsim.results import INFO, SKIP
from circuit_synth.boardsim.spice import Corner, Deck
from circuit_synth.boardsim.spice import measure as m
from circuit_synth.boardsim.spice.runner import run

from . import helpers as h

AGX_NAME, THOR_NAME = "Jetson AGX Orin module", "Jetson Thor module"

TOML = """
[inputs.V12_SOM]
min = 11.4
nom = 12.0
max = 12.6
source = "test"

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
"""

# The power-control pins: both modules have them under these names.
COMMON = {
    "L52": ("MODULE_SHDN_N", "SHDN_N"),
    "L62": ("CARRIER_POWER_ON", "CARRIER_POWER_ON"),
    "L54": ("MODULE_POWER_ON", "MODULE_POWER_ON"),
    "L58": ("PERIPHERAL_RESET_N", "PERIPHERAL_RESET_N"),
    "A3": ("PRSNT0", "PRSNT0"),
    "L63": ("PRSNT1", "PRSNT1"),
    "L60": ("SYS_RESET_N", "SYS_RESET_N"),
    "L55": ("VDDIN_PWR_BAD_N", "VDDIN_PWR_BAD_N"),
}
# AGX Orin: pads and names of its pin table; L53 is not connected on these modules.
AGX_PINS = {
    **COMMON,
    "B3": ("SYS_VIN_HV_001", "V12_SOM"),
    "L22": ("SYS_VIN_MV_001", "V5V"),
    "L53": ("SYS_VIN_SV", "unconnected-(J20-SYS_VIN_SV-PadL53)"),
    "D51": ("HDMI_DP2_TX0_P", "HDMI_TX0_P"),
    "D52": ("HDMI_DP2_TX0_N", "HDMI_TX0_N"),
    "E59": ("GPIO06", "STRAP"),
}
# Thor: the names of its symbol, alternates joined by a slash.
THOR_PINS = {
    **COMMON,
    "A10": ("SYS_VIN_HV_01", "V12_SOM"),
    "L22": ("SYS_VIN_MV_10", "V5V"),
    "L53": ("SYS_VIN_SV", "V3V3"),
    "G39": ("FSI_GPIO08/CAN0_DIN", "CAN0_RX"),
}


def connector(
    tmp_path,
    pins: dict,
    value: str = "203456-0003",
    mpn: str = "2034560003",
    extra: list[dict] | None = None,
):
    """A board with a module connector J20 and its analysis."""
    parts = [h.part("J20", value, "som", pins, mpn=mpn), *(extra or [])]
    config = load_config(h.design(tmp_path, parts, TOML))
    board = Board.load(config.netlist)
    return board, Analysis(board, config)


def claims(part) -> list[str]:
    """Names of all models that would take the part, in registration order."""
    return [model.name for model in all_models() if model.matches(part)]


# --- which model a connector gets ----------------------------------------------------------------------------------------


def test_agx_orin_pin_names_get_the_agx_orin_model(tmp_path):
    board, _an = connector(tmp_path, AGX_PINS)
    part = board.parts["J20"]
    assert find(part).name == AGX_NAME
    assert claims(part) == [AGX_NAME]  # the Thor model does not claim it as well


def test_thor_pin_names_get_the_thor_model(tmp_path):
    board, _an = connector(tmp_path, THOR_PINS)
    part = board.parts["J20"]
    assert find(part).name == THOR_NAME
    assert claims(part) == [THOR_NAME]


def test_the_choice_does_not_depend_on_the_order_of_registration(tmp_path, monkeypatch):
    agx_part = connector(tmp_path / "agx", AGX_PINS)[0].parts["J20"]
    thor_part = connector(tmp_path / "thor", THOR_PINS)[0].parts["J20"]
    models = all_models()
    by_name = {model.name: i for i, model in enumerate(models)}
    orders = {
        "as registered": models,
        "reversed": models[::-1],
        "Thor first": sorted(models, key=lambda mod: mod.name != THOR_NAME),
        "AGX Orin first": sorted(models, key=lambda mod: mod.name != AGX_NAME),
    }
    assert by_name[AGX_NAME] != by_name[THOR_NAME]
    for label, order in orders.items():
        monkeypatch.setattr(REGISTRY, "models", list(order))
        assert find(agx_part).name == AGX_NAME, label
        assert find(thor_part).name == THOR_NAME, label


def test_the_part_number_alone_is_claimed_by_neither_module(tmp_path):
    # only pins that both modules have: the names do not say which module it is
    board, an = connector(tmp_path, COMMON)
    part = board.parts["J20"]
    assert _jetson.module_of(part) is None
    assert find(part) is None and claims(part) == []
    # and the checks say so: the connector is listed with the parts whose pins were not checked
    rows = checks.run(an, only="domains").rows
    listed = next(r for r in rows if r.name == "parts without a model")
    assert listed.status == SKIP and "203456-0003 (2034560003)" in listed.value


def test_pin_names_of_both_modules_are_claimed_by_neither(tmp_path):
    board, _an = connector(tmp_path, {**AGX_PINS, "G39": THOR_PINS["G39"]})
    part = board.parts["J20"]
    assert _jetson.module_of(part) is None
    assert find(part) is None and claims(part) == []


def test_pin_names_without_the_connector_part_number_are_no_module(tmp_path):
    # the Orin NX module's connector (TE 2309413-1) has no model; nor has any other part with these pin names
    for value, mpn in (("2309413-1", "2309413-1"), ("Conn_02x50", "")):
        for pins in (AGX_PINS, THOR_PINS, COMMON):
            board, _an = connector(tmp_path / f"{value}_{len(pins)}", pins, value, mpn)
            assert find(board.parts["J20"]) is None


def alternates(names) -> set[str]:
    return {alt for name in names for alt in name.split("/")}


def test_each_module_is_told_by_names_the_other_does_not_have():
    only_agx, only_thor = _jetson.ONLY[_jetson.AGX_ORIN], _jetson.ONLY[_jetson.THOR]
    agx_names = alternates(agx_data.MODULE_PINS)
    thor_names = alternates({**thor_data.OTHER_PINS, **thor_data.MODULE_PINS})
    assert only_agx and only_thor and not only_agx & only_thor
    # every name is a pin of its own module's table ...
    assert only_agx <= agx_names
    assert only_thor <= thor_names
    # ... and of no pin of the other's: the AGX Orin table has all 699 pins, the Thor table those in use
    assert not only_thor & agx_names
    assert not only_agx & thor_names
    # the pins a sequencing testbench connects are common to both and tell nothing
    assert not set(agx.JetsonAgxOrin.SPICE_PINS) & (only_agx | only_thor)


# --- the AGX Orin pin table ----------------------------------------------------------------------------------------------

# DG-10653-001 v1.7, table 5-1 (power and system pins) and its notes 1 and 2 (the supply pads)
TABLE_5_1 = {
    "PMIC_BBATT": "D37",
    "SYS_VIN_SV": "L53",
    "SYS_RESET_N": "L60",
    "VDDIN_PWR_BAD_N": "L55",
    "MODULE_POWER_ON": "L54",
    "CARRIER_POWER_ON": "L62",
    "POWER_BTN_N": "L61",
    "PERIPHERAL_RESET_N": "L58",
    "FORCE_RECOVERY_N": "L10",
    "SLEEP_REQ_N": "L11",
    "MODULE_SLEEP_N": "J60",
    "WDT_RESET_OUT_N": "B54",
    "VCOMP_ALERT_N": "F61",
    "THERM_ALERT_N": "L56",
    "SYSTEM_OC_N": "A61",
    "MODULE_SHDN_N": "L52",
    "PRSNT0": "A3",
    "PRSNT1": "L63",
    "MID0": "K40",
    "MID1": "H40",
}
HV_PADS = (
    "C65 D65 E65 F65 G65 H65 J65 C64 D64 E64 F64 G64 H64 J64 B63 C63 E63 F63 G63 J63 "
    "B3 D3 F3 H3 K3 C2 D2 E2 F2 G2 H2 J2 C1 D1 E1 F1 G1 H1 J1"
).split()
MV_PADS = "L39 L38 L35 L34 L31 L30 L27 L26 L23 L22".split()


def test_agx_pin_table_loads_with_every_pad_of_the_connector():
    pins = agx_data.MODULE_PINS
    assert len(pins) == 699
    pads = [d["pad"] for d in pins.values()]
    assert len(set(pads)) == 699
    assert all(re.fullmatch(r"[A-L]\d{1,2}", pad) for pad in pads)
    keys = {
        "pad",
        "kind",
        "v",
        "module_pull",
        "pull_to",
        "por",
        "por_pull",
        "tolerant_3v3",
        "direction",
        "pin_type",
        "note",
    }
    assert all(set(d) == keys for d in pins.values())
    assert Counter(d["kind"] for d in pins.values()) == {
        "gnd": 245,
        "analog": 184,
        "io": 94,
        "power_in": 50,
        "passive": 47,
        "io_od": 43,
        "in": 16,
        "out": 16,
        "od": 3,
        "nc": 1,
    }
    # every pin with a level is on one of the module's I/O rails, and every name makes a pin spec
    levels = {d["v"] for d in pins.values()} - {None}
    assert levels == {1.2, 1.8, 3.3, 5.0}
    assert levels == {rail[1] for rail in agx.RAILS.values()}
    assert set(agx.PINS) == set(pins)


def test_agx_pin_table_is_generated_from_named_documents():
    text = agx_data.__doc__
    assert "GENERATED" in text and "do not edit by hand" in text
    assert "DG-10653-001 v1.7" in text and "DS-10662-001 v1.8" in text
    assert "Pin_Descriptions" in text
    # no generator in the repository: the header names none and no path
    assert ".py" not in text and "/home" not in text and "scratch" not in text
    assert "DG-10653-001 v1.7" in agx_data.DOC and "DS-10662-001 v1.8" in agx_data.DOC
    assert agx.DG in agx_data.DOC and agx.DS.removeprefix("NVIDIA ") in agx_data.DOC


def test_agx_pin_table_has_the_pads_of_design_guide_table_5_1():
    pins = agx_data.MODULE_PINS
    assert {name: pins[name]["pad"] for name in TABLE_5_1} == TABLE_5_1
    hv = [d["pad"] for name, d in pins.items() if name.startswith("SYS_VIN_HV_")]
    mv = [d["pad"] for name, d in pins.items() if name.startswith("SYS_VIN_MV_")]
    assert sorted(hv) == sorted(HV_PADS) and sorted(mv) == sorted(MV_PADS)
    supplies = [name for name, d in pins.items() if d["kind"] == "power_in"]
    assert len(supplies) == len(HV_PADS) + len(MV_PADS) + 1  # and PMIC_BBATT
    # L53 is a supply on the industrial module only
    assert pins["SYS_VIN_SV"]["kind"] == "nc"


def test_agx_pin_table_has_the_resistors_on_the_module():
    pins = agx_data.MODULE_PINS
    # DG table 5-1: value and the rail each resistor ends on
    for name, pull, volts in (
        ("SYS_RESET_N", "up:10k", 1.8),
        ("VDDIN_PWR_BAD_N", "up:10k", 5.0),
        ("CARRIER_POWER_ON", "up:10k", 3.3),
        ("PERIPHERAL_RESET_N", "up:100k", 1.8),
        ("SLEEP_REQ_N", "up:10k", 1.8),
        ("MODULE_SHDN_N", "up:10k", 1.8),
    ):
        assert (pins[name]["module_pull"], pins[name]["pull_to"]) == (pull, volts), name
        assert "DG table 5-1" in pins[name]["note"], name
    # the only pad that drives high from power-on reset
    assert agx.JetsonAgxOrin.por_driven_high == ("MODULE_SLEEP_N",)
    # pad pulls at reset: about 50 kOhm, 19.5 kOhm on GPIO06 to GPIO10 and the SD card pins
    assert {d["por_pull"] for d in pins.values()} == {
        "",
        "up:50k",
        "down:50k",
        "down:19.5k",
    }
    strong = {name for name, d in pins.items() if d["por_pull"] == "down:19.5k"}
    assert {f"GPIO{n:02d}" for n in range(6, 11)} <= strong
    assert all(re.match(r"GPIO(0[6-9]|10)$|SDCARD_", name) for name in strong)


# --- the AGX Orin model against the data sheet and the design guide --------------------------------------------------------


def test_agx_model_is_found_and_names_its_documents(tmp_path):
    board, _an = connector(tmp_path, AGX_PINS)
    model = find(board.parts["J20"])
    assert isinstance(model, agx.JetsonAgxOrin)
    assert "DG-10653-001 v1.7" in model.doc and "DS-10662-001 v1.8" in model.doc
    assert (agx.DG, agx.DS) == ("NVIDIA DG-10653-001 v1.7", "NVIDIA DS-10662-001 v1.8")
    fid = model.fidelity
    assert fid.kind == "behavioural" and fid.captures and fid.omits
    assert "DG-10653-001 v1.7" in fid.origin and "DS-10662-001 v1.8" in fid.origin
    assert "DG figures 5-2 to 5-5" in fid.figures
    # the 699 pins are not all in a deck: the sequencer's pins and the supplies are
    assert model.spice_pins(board.parts["J20"]) == {
        "L52",
        "L62",
        "L54",
        "L58",
        "A3",
        "L63",
        "L60",
        "L55",
        "B3",
        "L22",
    }


def test_agx_supply_limits_are_those_of_data_sheet_tables_7_1_and_7_2(tmp_path):
    board, _an = connector(
        tmp_path, {**AGX_PINS, "D37": ("PMIC_BBATT", "VBAT"), "A1": ("GND_001", "GND")}
    )
    model, part = find(board.parts["J20"]), board.parts["J20"]

    def spec(name: str):
        return model.pin_spec(next(iter(part.pins_named(name))), part)

    hv, mv, bb = spec("SYS_VIN_HV_001"), spec("SYS_VIN_MV_001"), spec("PMIC_BBATT")
    # table 7-2 (recommended operating conditions), table 7-1 (maximum ratings)
    assert (hv.op_min, hv.op_max, hv.abs_min, hv.abs_max) == (7.0, 20.0, -0.5, 22.5)
    assert (mv.op_min, mv.op_max, mv.abs_min, mv.abs_max) == (4.75, 5.25, -0.5, 6.0)
    assert (bb.op_min, bb.op_max, bb.abs_min, bb.abs_max) == (1.85, 5.5, -0.3, 5.5)
    assert all(s.kind == "power_in" for s in (hv, mv, bb))
    assert spec("GND_001").kind == "gnd"
    assert "table 7-2" in hv.note and "table 7-1" in hv.note
    # the module's own I/O rails: nominal values in the documents, 5 % taken
    assert agx.RAILS == {
        "VDD_1V2": (1.14, 1.2, 1.26),
        "VDD_1V8": (1.71, 1.8, 1.89),
        "VDD_3V3": (3.135, 3.3, 3.465),
        "VDD_5V0": (4.75, 5.0, 5.25),
    }


def test_agx_logic_levels_are_those_of_data_sheet_tables_7_4_and_7_5():
    pins = agx.PINS
    # table 7-4, CMOS pins: VIH 0.70 x VDD, VIL 0.25 x VDD, VOH 0.75 x VDD, VOL 0.15 x VDD at 1 mA
    for name, rail in (("FAN_PWM", "VDD_1V8"), ("GPIO06", "VDD_3V3")):
        s = pins[name]
        assert s.kind == "io" and s.supply == rail
        assert (s.vih, s.vil) == (f"0.7*{rail}", f"0.25*{rail}")
        assert (s.voh, s.vol, s.iol) == (f"0.75*{rail}", f"0.15*{rail}", 1e-3)
        assert (s.abs_max, s.abs_min) == (f"{rail}+0.5", -0.5)  # table 7-1, VM_PIN
    s = pins["PERIPHERAL_RESET_N"]
    assert (s.kind, s.vih, s.vil, s.pull) == (
        "in",
        "0.7*VDD_1V8",
        "0.25*VDD_1V8",
        "up:100k",
    )
    s = pins["MODULE_SLEEP_N"]
    assert (s.kind, s.voh, s.vol, s.vih) == (
        "out",
        "0.75*VDD_1V8",
        "0.15*VDD_1V8",
        None,
    )
    # table 7-5, open-drain pins: VIH 0.75 x VDD; VOL 0.15 x VDD at 1 mA, 0.3 x VDD at 3.3 mA on I2C;
    # table 7-1: 3.63 V on a 1.8 V pad set to open drain
    s = pins["I2C1_CLK"]
    assert s.kind == "io_od" and (s.supply, s.pull) == ("VDD_1V8", "up:1.5k")
    assert (s.vih, s.vil) == ("0.75*VDD_1V8", "0.25*VDD_1V8")
    assert (s.vol, s.iol, s.abs_max) == ("0.3*VDD_1V8", 3.3e-3, 3.63)
    s = pins["SYS_RESET_N"]
    assert s.kind == "io_od" and (s.vol, s.iol, s.abs_max) == (
        "0.15*VDD_1V8",
        1e-3,
        3.63,
    )
    assert (s.supply, s.pull) == ("VDD_1V8", "up:10k")
    s = pins["CARRIER_POWER_ON"]
    assert (s.kind, s.supply, s.pull, s.abs_max) == (
        "od",
        "VDD_3V3",
        "up:10k",
        "VDD_3V3+0.5",
    )
    # the 5 V power-control inputs: pulled up to SYS_VIN_MV on the module, thresholds in no NVIDIA document
    for name in ("MODULE_POWER_ON", "VDDIN_PWR_BAD_N"):
        s = pins[name]
        assert (s.supply, s.pull, s.vih, s.vil) == ("VDD_5V0", "up:10k", None, None)
    # differential pairs and pins without a level in the sheet carry no thresholds
    assert (
        pins["HDMI_DP2_TX0_P"].kind == "analog" and pins["HDMI_DP2_TX0_P"].vih is None
    )


def test_agx_sequencing_requirements_are_present_with_their_figures():
    seq = agx.SEQUENCE
    # DG figure 5-2 (power on), figures 5-3 to 5-5 (power down) and their notes; DS table 7-1 and section 1
    assert {key: seq[key][:2] for key in seq} == {
        "mv_before_hv": (1e-3, "s"),
        "bad_n_before_power_on": (50e-3, "s"),
        "carrier_power_on_after": (5e-3, "s"),
        "reset_after_power_on": (17e-3, "s"),
        "reset_after_off": (25e-6, "s"),
        "carrier_power_off_after": (760e-6, "s"),
        "carrier_rails_off_after": (1.4e-3, "s"),
        "hv_hold_after_off": (10e-3, "s"),
        "mv_before_restart": (0.1, "V"),
        "io_before_reset": (0.5, "V"),
        "module_power": (60.0, "W"),
    }
    for key, (_limit, _unit, text, source) in seq.items():
        assert text, key
        assert "DG-10653-001 v1.7" in source or "DS-10662-001 v1.8" in source, key
    on = ("mv_before_hv", "bad_n_before_power_on", "carrier_power_on_after")
    assert all("figure 5-2" in seq[key][3] for key in (*on, "reset_after_power_on"))
    off = ("reset_after_off", "carrier_power_off_after", "carrier_rails_off_after")
    assert all(
        "figures 5-3 to 5-5" in seq[key][3] for key in (*off, "hv_hold_after_off")
    )
    assert "table 7-1" in seq["io_before_reset"][3]
    # what the Thor model asks under the same keys is its own: the two modules differ
    assert (
        seq["carrier_power_on_after"][0] != thor.SEQUENCE["carrier_power_on_after"][0]
    )
    assert set(thor.SEQUENCE) - set(seq) == {"sv_before_mv_hv", "peak_power"}


def test_agx_sequencer_parameters_stay_inside_the_figures_limits():
    par, seq = agx.JetsonAgxOrin.params, agx.SEQUENCE
    assert par["t_cpo"].hi == seq["carrier_power_on_after"][0]  # at most 5 ms
    assert (par["t_rst"].lo, par["t_rst"].hi) == (17e-3, 50e-3)  # 17 ms to 50 ms
    assert par["t_rst"].lo == seq["reset_after_power_on"][0]
    assert par["t_rst_off"].hi == seq["reset_after_off"][0]  # 0 to 25 us
    assert par["t_cpo_off"].hi == seq["carrier_power_off_after"][0]  # at most 760 us
    # the lowest operating voltages of table 7-2 are the highest levels at which the model stops
    assert (par["hv_min"].hi, par["mv_min"].hi) == (7.0, 4.75)
    for key in ("mpo_th", "bad_th"):
        assert "NOT in NVIDIA's documents" in par[key].source
    for key, p in par.items():
        assert p.lo <= p.typ <= p.hi, key


# --- the module's own rows ------------------------------------------------------------------------------------------------


def test_agx_reports_a_pad_pull_that_works_against_a_resistor_of_the_board(tmp_path):
    # GPIO06: 19.5 kOhm to ground in the pad at power-on reset, 10 kOhm to 3.3 V on the board
    pull_up = h.resistor("R1", "10kΩ ±1%", "r_strap", "STRAP", "V3V3")
    _board, an = connector(
        tmp_path, {**AGX_PINS, "C10": ("NOT_A_MODULE_PIN", "ODD")}, extra=[pull_up]
    )
    rows = [r for r in checks.run(an, only="config").rows if "J20" in r.name]
    row = next(r for r in rows if "GPIO06 between reset and pinmux" in r.name)
    assert row.status == INFO
    level = 3.3 * 19.5 / (19.5 + 10)
    assert row.value.startswith(f"{level:.2f} V") and "19.5 kOhm pull-down" in row.value
    assert (
        "(between the logic levels)" in row.value
    )  # 0.25 x 3.3 V < 2.18 V < 0.7 x 3.3 V
    assert "DG-10653-001 v1.7" in row.source
    # a pin that is not in the pin table gets no level check, and the model says so
    row = next(r for r in rows if "pins without data" in r.name)
    assert row.status == INFO and "NOT_A_MODULE_PIN" in row.value


# --- the power sequencer in SPICE ------------------------------------------------------------------------------------------

SAVE = ["v(carrier_power_on)", "v(sys_reset_n)", "v(shdn_n)", "i(vtb_hv)"]


def sequencer(tmp_path, settings: dict | None = None, mv: float = 5.0):
    """The AGX Orin module with its supplies coming up: HV at 8 ms, MV at 12 ms, VDDIN_PWR_BAD_N at 20 ms."""
    cpo_pd = h.resistor("R1", "100kΩ ±1%", "r_cpo_pd", "CARRIER_POWER_ON", "GND")
    board, _an = connector(tmp_path, AGX_PINS, extra=[cpo_pd])
    deck = Deck(board, Corner())
    deck.settings.update(settings or {})
    deck.include("som", "r_cpo_pd")
    deck.vsource("tb_hv", "V12_SOM", "PWL(0 0 5m 0 8m 12)")
    deck.vsource("tb_mv", "V5V", f"PWL(0 0 10m 0 12m {mv})")
    deck.vsource("tb_bad", "VDDIN_PWR_BAD_N", "PWL(0 0 20m 0 20.01m 5)")
    return find(board.parts["J20"]), deck


@h.needs_ngspice
def test_agx_module_answers_power_on_and_takes_it_back(tmp_path):
    model, deck = sequencer(tmp_path, {"som.p_hv": 60.0})
    deck.vsource(
        "tb_mpo", "MODULE_POWER_ON", "PWL(0 0 80m 0 80.01m 5 200m 5 200.01m 0)"
    )
    p = run(deck.text([".tran 20u 260m"], SAVE)).plot()
    par = model.params
    cpo = m.cross(p, "carrier_power_on", 1.65)
    rst = m.cross(p, "sys_reset_n", 0.9)
    assert cpo - 80e-3 == pytest.approx(
        par["t_cpo"].typ, rel=0.15
    )  # after MODULE_POWER_ON
    assert rst - cpo == pytest.approx(par["t_rst"].typ, rel=0.15)
    # inside the limits of design guide figure 5-2
    assert cpo - 80e-3 <= agx.SEQUENCE["carrier_power_on_after"][0]
    assert agx.SEQUENCE["reset_after_power_on"][0] <= rst - cpo <= 50e-3
    # off: reset first, then the carrier's supplies (figures 5-3 to 5-5)
    off_rst = m.cross(p, "sys_reset_n", 0.9, rising=False, after=0.2)
    off_cpo = m.cross(p, "carrier_power_on", 1.65, rising=False, after=0.2)
    assert off_rst < off_cpo
    assert off_rst - 0.2 <= agx.SEQUENCE["reset_after_off"][0] + 25e-6
    assert off_cpo - 0.2 == pytest.approx(par["t_cpo_off"].typ, rel=0.3)
    assert off_cpo - 0.2 <= agx.SEQUENCE["carrier_power_off_after"][0]
    # the pull-ups on the module: 10 kOhm to 3.3 V against the board's 100 kOhm, 10 kOhm to 1.8 V
    assert m.at(p, "carrier_power_on", 0.15) == pytest.approx(3.3 * 100 / 110, abs=0.02)
    assert m.at(p, "sys_reset_n", 0.15) == pytest.approx(1.8, abs=0.02)
    # MODULE_SHDN_N: 10 kOhm to the module's 1.8 V against the pad's 50 kOhm, low while the module is off
    assert m.at(p, "shdn_n", 0.15) == pytest.approx(1.8 * 50 / 60, abs=0.02)
    assert m.at(p, "shdn_n", 0.07) < 0.05 and m.at(p, "shdn_n", 0.25) < 0.05
    # the load of the scenario on SYS_VIN_HV: 60 W at 12 V while the module runs, none before or after
    assert -m.at(p, "i(vtb_hv)", 0.15) == pytest.approx(60.0 / 12.0, rel=0.02)
    assert (
        abs(m.at(p, "i(vtb_hv)", 0.07)) < 1e-3
        and abs(m.at(p, "i(vtb_hv)", 0.25)) < 1e-3
    )


@h.needs_ngspice
def test_agx_module_stays_off_without_its_supplies(tmp_path):
    _model, deck = sequencer(tmp_path, mv=3.0)  # under the 4.75 V minimum
    deck.vsource("tb_mpo", "MODULE_POWER_ON", "PWL(0 0 40m 0 40.01m 3.0)")
    p = run(deck.text([".tran 20u 120m"], SAVE)).plot()
    assert m.vmax(p, "carrier_power_on") < 0.3
    assert m.vmax(p, "sys_reset_n") < 0.3


@h.needs_ngspice
def test_agx_module_shuts_itself_down_and_starts_again(tmp_path):
    # a shutdown of the module's own (software, thermal): MODULE_SHDN_N is the first signal to go low
    # (design guide section 5.1.2); with its inputs still saying run it starts again when the request
    # is gone (figure 5-5, note 3)
    model, deck = sequencer(tmp_path, {"som.shutdown": "tb_stop"})
    deck.vsource("tb_mpo", "MODULE_POWER_ON", "PWL(0 0 40m 0 40.01m 5)")
    deck.add("Vtb_stop tb_stop 0 PWL(0 0 120m 0 120.01m 1 180m 1 180.01m 0)")
    p = run(deck.text([".tran 20u 260m"], SAVE)).plot()
    par = model.params
    assert m.at(p, "shdn_n", 0.11) == pytest.approx(1.5, abs=0.02)
    shdn = m.cross(p, "shdn_n", 0.75, rising=False, after=0.1)
    off_rst = m.cross(p, "sys_reset_n", 0.9, rising=False, after=0.1)
    off_cpo = m.cross(p, "carrier_power_on", 1.65, rising=False, after=0.1)
    assert shdn == pytest.approx(0.12, abs=0.1e-3)
    assert shdn <= off_rst < off_cpo
    assert off_cpo - 0.12 == pytest.approx(par["t_cpo_off"].typ, rel=0.3)
    assert (
        m.vmax(p, "shdn_n", 0.125, 0.175) < 0.1
    )  # held low for as long as the request lasts
    again = m.cross(p, "carrier_power_on", 1.65, after=0.18)
    assert again - 0.18 == pytest.approx(par["t_cpo"].typ, rel=0.15)
    assert m.at(p, "sys_reset_n", 0.25) == pytest.approx(1.8, abs=0.02)


@h.needs_ngspice
def test_agx_module_shdn_n_pull_up_can_live_with_the_5v_supply(tmp_path):
    # the documents do not say which 1.8 V the 10 kOhm ends on: by default the rail that is switched on
    # with MODULE_POWER_ON; with <address>.shdn_always a rail that lives with SYS_VIN_MV (section 5.1.3)
    for always, level in ((0.0, 0.0), (1.0, 1.5)):
        _model, deck = sequencer(
            tmp_path / f"always{always:g}", {"som.shdn_always": always}
        )
        deck.vsource(
            "tb_mpo", "MODULE_POWER_ON", "PWL(0 0 40m 0 40.01m 0)"
        )  # stays off
        p = run(deck.text([".tran 20u 60m"], SAVE)).plot()
        assert m.at(p, "shdn_n", 0.05) == pytest.approx(level, abs=0.02)
        assert m.vmax(p, "carrier_power_on") < 0.3
