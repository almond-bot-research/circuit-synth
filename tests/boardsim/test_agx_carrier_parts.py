"""Parts of the AGX Orin carrier board, each held against its data sheet.

* TCA9546A, a four-channel I2C switch (TI SCPS205B): a ``SignalSwitch``
  whose channels software closes.  The model's figures, its address from
  the straps, the bus followed through it, and its own rows.
* BSC030P03NS3, a P-channel power MOSFET (Infineon, Rev. 2.1): ratings, the
  SPICE fit at the data sheet's test conditions, the safe operating area,
  and the rail behind it when it is a high-side switch.
* IHLP6767GZ 3.3 uH inductors (Vishay documents 34000 and 34282).
"""

from __future__ import annotations

import pytest
from click.testing import CliRunner

from circuit_synth.boardsim import Analysis, Board, capdata, checks, load_config, soa
from circuit_synth.boardsim.parts import all_models, find
from circuit_synth.boardsim.parts.pindata import tca9546a
from circuit_synth.boardsim.parts.switches import SignalSwitch
from circuit_synth.boardsim.results import FAIL, INFO, PASS
from circuit_synth.boardsim.spice import Corner, Deck
from circuit_synth.boardsim.spice.runner import run as simulate
from circuit_synth.tools.cs_cli import cli

from . import helpers as h

TOML = """
[inputs.V1V8]
min = 1.71
nom = 1.8
max = 1.89
source = "test"

[inputs.V12]
min = 11.4
nom = 12.0
max = 12.6
source = "test"
"""

OPEN = "unconnected-(U1-{}-Pad{})"


def analysis(tmp_path, parts, toml=TOML):
    config = load_config(h.design(tmp_path, parts, toml))
    return Analysis(Board.load(config.netlist), config)


def rows_of(tmp_path, parts, only=None):
    return checks.run(analysis(tmp_path, parts), only=only).rows


def row(rows, text):
    got = [r for r in rows if text in r.name]
    assert got, f"no row with {text!r} in {[r.name for r in rows]}"
    return got[0]


# --- TCA9546A ------------------------------------------------------------------------------------------------------------


def i2c_switch(
    a0: str = "GND", a1: str = "GND", a2: str = "GND", mpn: str = "TCA9546APWR"
) -> dict:
    """A TCA9546A in its PW package: channels 0 and 1 in use, 2 and 3 open."""
    return h.part(
        "U1",
        "TCA9546A",
        "mux",
        {
            "1": ("A0", a0),
            "2": ("A1", a1),
            "3": ("~{RESET}", "MUX_RESET_N"),
            "4": ("SD0", "SDA_0"),
            "5": ("SC0", "SCL_0"),
            "6": ("SD1", "SDA_1"),
            "7": ("SC1", "SCL_1"),
            "8": ("GND", "GND"),
            "9": ("SD2", OPEN.format("SD2", 9)),
            "10": ("SC2", OPEN.format("SC2", 10)),
            "11": ("SD3", OPEN.format("SD3", 11)),
            "12": ("SC3", OPEN.format("SC3", 12)),
            "13": ("A2", a2),
            "14": ("SCL", "M_SCL"),
            "15": ("SDA", "M_SDA"),
            "16": ("VCC", "V1V8"),
        },
        mpn=mpn,
    )


def deserializer() -> list[dict]:
    """A MAX96724 at 0x27 on channel 0."""
    return [
        h.part(
            "U2",
            "MAX96724",
            "des",
            {
                "1": ("VDDIO", "V1V8"),
                "2": ("SCL", "SCL_0"),
                "3": ("SDA", "SDA_0"),
                "4": ("CFG0", "CFG0"),
                "5": ("GND", "GND"),
            },
            mpn="MAX96724GTN/V+",
        ),
        h.resistor("R9", "10kΩ ±1%", "r_cfg", "CFG0", "GND"),
    ]


def pulls(*nets: str) -> list[dict]:
    return [
        h.resistor(f"R{i}", "4.7kΩ ±1%", f"r_{net.lower()}", net, "V1V8")
        for i, net in enumerate(nets, start=1)
    ]


def mux_board(
    switch: dict | None = None,
    pulled=("M_SCL", "M_SDA", "SCL_0", "SDA_0", "SCL_1", "SDA_1"),
):
    return [
        switch or i2c_switch(),
        h.resistor("R8", "10kΩ ±1%", "r_reset", "MUX_RESET_N", "V1V8"),
        *pulls(*pulled),
        *deserializer(),
    ]


def test_tca9546a_is_found_and_carries_the_data_sheet_figures(tmp_path):
    an = analysis(tmp_path, mux_board())
    part = an.board.parts["U1"]
    model = find(part)
    assert model.name == "TCA9546A" and isinstance(model, SignalSwitch)
    assert "SCPS205B" in model.doc and "rev B" in model.doc
    # SCPS205B section 6.5: RON 70 Ohm max at VCC 1.65 V to 1.95 V (VO 0.4 V, 10 mA); Cio(OFF) 19 pF max on
    # SCL / SDA, 8 pF max on SCn / SDn; Vpass 0.5 / 0.8 / 1.1 V at VCC 1.65 V to 1.95 V
    assert (tca9546a.R_ON_MAX, tca9546a.C_UPSTREAM_MAX, tca9546a.C_CHANNEL_MAX) == (
        70.0,
        19e-12,
        8e-12,
    )
    assert tca9546a.V_PASS_1V8 == (0.5, 0.8, 1.1)
    assert (model.r_on, model.c_off) == (70.0, 8e-12)
    assert model.c_on == pytest.approx(27e-12)  # both sides of a closed channel
    # no leakage figure with VCC at 0 V in the data sheet: no isolation is claimed
    assert (
        model.leak_off is None and not model.off_protected and model.v_off_max is None
    )
    assert model.v_on_max == 6.0  # section 6.3: SCL, SDA up to 6 V
    vcc = model.pin_spec(part.pin("VCC"))
    assert (vcc.op_min, vcc.op_max, vcc.abs_min, vcc.abs_max) == (
        1.65,
        5.5,
        -0.5,
        7.0,
    )  # sections 6.3, 6.1
    for name, cin in (("A0", 6e-12), ("RESET", 5.5e-12), ("SCL", 19e-12)):
        pin = model.pin_spec(part.pin(name))
        assert (pin.kind, pin.vih, pin.vil) == ("in", "0.7*VCC", "0.3*VCC"), name
        assert (pin.abs_max, pin.cin) == (7.0, cin), name
    sda = model.pin_spec(part.pin("SDA"))
    assert (sda.kind, sda.vol, sda.iol, sda.cin) == (
        "io_od",
        0.4,
        3e-3,
        19e-12,
    )  # IOL 3 mA min at 0.4 V
    down = model.pin_spec(part.pin("SC3"))
    assert (down.kind, down.abs_max, down.cin) == ("analog", 7.0, 8e-12)
    # the PCA9546A has the same pinout and address but a data sheet of its own (SCPS205B does not name it):
    # it does not get the TCA9546A's figures
    other = i2c_switch(mpn="PCA9546APW,118") | {"value": "PCA9546A"}
    twin = analysis(tmp_path / "pca", mux_board(other))
    assert find(twin.board.parts["U1"]) is None


def test_tca9546a_states_what_it_knows_and_what_it_leaves_out(tmp_path):
    model = next(mod for mod in all_models() if mod.name == "TCA9546A")
    fid = model.fidelity
    assert fid.kind == "pin data" and "SCPS205B" in fid.origin
    assert any("0x70" in line for line in fid.captures)
    assert any("on whenever the part has its supply" in line for line in fid.captures)
    assert any("supply off" in line for line in fid.omits)
    assert any("Vpass" in line for line in fid.omits)
    assert not model.has_spice()


@pytest.mark.parametrize(
    "a0,a1,a2,address",
    [
        ("GND", "GND", "GND", 0x70),
        ("V1V8", "GND", "GND", 0x71),
        ("GND", "V1V8", "V1V8", 0x76),
    ],
)
def test_tca9546a_address_follows_its_straps(tmp_path, a0, a1, a2, address):
    # figure 13: 1 1 1 0 A2 A1 A0
    an = analysis(tmp_path, mux_board(i2c_switch(a0, a1, a2)))
    part = an.board.parts["U1"]
    assert an.facts(part)["i2c_address"] == address
    port = find(part).i2c(part, an)[0]
    assert (port.scl, port.sda, port.addresses) == ("M_SCL", "M_SDA", (address,))
    strap = row(checks.run(an, only="config").rows, "U1 TCA9546A (mux): address straps")
    assert strap.status == PASS and strap.value.endswith(f": 0x{address:02X}")
    assert "section 8.6.1" in strap.source


def test_tca9546a_address_pin_that_is_not_tied_directly_is_a_finding(tmp_path):
    # "no internal pullup resistors are incorporated on the hardware-selectable address pins": through a
    # resistor is not tied directly, and an open pin floats
    parts = mux_board(i2c_switch(a0="A0_STRAP")) + [
        h.resistor("R7", "10kΩ ±1%", "r_a0", "A0_STRAP", "V1V8")
    ]
    an = analysis(tmp_path, parts)
    part = an.board.parts["U1"]
    assert an.facts(part)["i2c_address"] is None and find(part).i2c(part, an) == []
    strap = row(checks.run(an, only="config").rows, "address straps")
    assert strap.status == FAIL and "R7" in strap.value


def test_tca9546a_channels_are_on_whenever_powered_and_the_bus_is_followed_through(
    tmp_path,
):
    an = analysis(tmp_path, mux_board())
    part = an.board.parts["U1"]
    paths = {p.name: p for p in find(part).switches(part, an)}
    assert set(paths) == {
        f"{up}-{down}{n}"
        for n in range(4)
        for up, down in (("SCL", "SC"), ("SDA", "SD"))
    }
    one = paths["SCL-SC0"]
    assert (one.a, one.b, one.enable, one.supply) == ("M_SCL", "SCL_0", None, "VCC")
    assert (one.r_on, one.off_protected, one.leak_off) == (70.0, False, None)
    assert one.c_on == pytest.approx(27e-12)
    # channels 2 and 3 have open pins: no path between two nets
    assert {p.name for _part, p in an.switch_paths()} == {
        "SCL-SC0",
        "SDA-SD0",
        "SCL-SC1",
        "SDA-SD1",
    }
    # the I2C check sees one bus: the switch and the deserializer behind it, pull-ups of every joined net
    rows = checks.run(an, only="i2c").rows
    addresses = row(rows, "addresses")
    assert (
        addresses.status == PASS
        and "0x27 U2 MAX96724" in addresses.value
        and "0x70 U1 TCA9546A" in addresses.value
    )
    pull = row(rows, "SCL: pull-up")
    assert (
        pull.status == PASS
        and "through U1 SCL-SC0" in pull.name
        and "through U1 SCL-SC1" in pull.name
    )
    rise = row(rows, "SCL: rise time")
    assert (
        "U1 TCA9546A SCL-SC0 (70 Ohm at the most in series" in rise.note
        and "27 pF at the most" in rise.note
    )


def test_tca9546a_rows_ask_for_a_pull_up_on_every_channel_line_in_use(tmp_path):
    rows = rows_of(tmp_path, mux_board(), only="config")
    for name in ("SC0 (SCL_0)", "SD0 (SDA_0)", "SC1 (SCL_1)", "SD1 (SDA_1)"):
        pull = row(rows, f"U1 TCA9546A (mux): pull-up on {name}")
        assert pull.status == PASS and "4.7 kOhm to V1V8" in pull.value
        assert "Vpass 0.5 V to 1.1 V" in pull.source and "section 9.2.2" in pull.source
    assert not [
        r for r in rows if "pull-up on SC2" in r.name or "pull-up on SD3" in r.name
    ]  # not in use
    channel = row(rows, "U1 TCA9546A (mux): channel SCL-SC0")
    assert (
        channel.status == INFO
        and "M_SCL to SCL_0: on whenever powered" in channel.value
    )
    note = row(rows, "U1 TCA9546A (mux): channels")
    assert (
        note.status == INFO
        and "software closes them" in note.value
        and "VCC at 0 V" in note.note
    )
    live = row(rows, "U1 TCA9546A (mux): signal range with the supply up")
    assert live.status == PASS and "<= 6.00 V" in live.limit
    # channel 1 without resistors of its own: the pass transistor does not take the line to its rail
    bare = mux_board(pulled=("M_SCL", "M_SDA", "SCL_0", "SDA_0"))
    rows = rows_of(tmp_path / "bare", bare, only="config")
    for name in ("SC1 (SCL_1)", "SD1 (SDA_1)"):
        pull = row(rows, f"pull-up on {name}")
        assert pull.status == FAIL and pull.value == "none on this side of the switch"
    assert row(rows, "pull-up on SC0 (SCL_0)").status == PASS


# --- BSC030P03NS3 ------------------------------------------------------------------------------------------------------------

PFET = "BSC030P03NS3GAUMA1"
# the SuperSO8 symbol: three source pins, five drain pins
SWITCH_PINS = {
    "4": ("G", "HV_GATE"),
    **{n: ("S", "V12") for n in "123"},
    **{n: ("D", "V12_SOM") for n in "56789"},
}
FET_PINS = {"4": ("G", "G"), "5": ("D", "D"), "1": ("S", "S")}


def pfet(tmp_path, pins=FET_PINS):
    """The FET alone in a deck; a P-channel part is on with gate and drain below its source."""
    config = load_config(
        h.design(tmp_path, [h.part("Q1", "BSC030P03NS3 G", "q", pins, mpn=PFET)], TOML)
    )
    board = Board.load(config.netlist)
    Analysis(board, config)
    deck = Deck(board, Corner())
    deck.include("q")
    return board, deck


def op(deck, *save):
    return simulate(deck.text([".op"], list(save))).plot("op")


def test_p_fet_is_found_by_its_ordering_code_and_carries_the_data_sheet_ratings(
    tmp_path,
):
    board, _deck = pfet(tmp_path)
    model = find(board.parts["Q1"])
    assert model.name == "BSC030P03NS3" and (model.kind, model.channel) == ("pmos", "p")
    assert "Rev. 2.1" in model.doc and "2009-11-16" in model.doc
    r = model.ratings
    # magnitudes of the data sheet's negative figures
    assert (r["vds_max"], r["vgs_max"], r["tj_max"]) == (30, 25, 150.0)
    assert r["vgs_th"] == (1.9, 2.5, 3.1) and r["vgs_th_id"] == 345e-6
    assert (r["rds_on"], r["rds_on_max"], r["vgs_drive"]) == (2.3e-3, 3.0e-3, 6.0)
    assert (r["ciss"], r["ciss_max"], r["coss"], r["crss"]) == (
        10500e-12,
        14000e-12,
        4690e-12,
        350e-12,
    )
    assert (r["qg"], r["qgd"], r["v_plateau"], r["gfs"]) == (140e-9, 19e-9, 4.1, 93.0)
    assert (r["ptot_max"], r["rth_jc"], r["eas_max"], r["id_pulse_max"]) == (
        125.0,
        1.0,
        345e-3,
        200.0,
    )
    # the SPICE model is a P-channel VDMOS: negative threshold
    assert model.vdmos["vto"] < 0
    # the part number without the package letter and reel code is the same part
    assert next(mod for mod in all_models() if mod.name == "BSC030P03NS3").mpn == (
        "BSC030P03NS3*",
    )


@h.needs_ngspice
def test_p_fet_on_resistance_at_the_data_sheet_point(tmp_path):
    # VGS = -10 V, ID = -50 A: 2.3 mOhm typ, 3.0 mOhm max
    board, deck = pfet(tmp_path)
    ratings = find(board.parts["Q1"]).ratings
    deck.add("Vs s 0 12", "Vg g 0 2", "Id d 0 50")  # 50 A out of the drain
    rds = (12.0 - float(op(deck, "v(d)")["d"][0])) / 50
    assert rds == pytest.approx(ratings["rds_on"], rel=0.15)
    assert rds < ratings["rds_on_max"]


@h.needs_ngspice
def test_p_fet_threshold_at_the_data_sheet_current(tmp_path):
    # gate tied to drain, the threshold's test current drawn from it: the gate sits at the typical threshold
    pins = {"4": ("G", "D"), "5": ("D", "D"), "1": ("S", "S")}
    board, deck = pfet(tmp_path, pins)
    lo, typ, hi = find(board.parts["Q1"]).ratings["vgs_th"]
    deck.add("Vs s 0 12", "Id d 0 345u")
    vgs = 12.0 - float(op(deck, "v(d)")["d"][0])
    assert vgs == pytest.approx(typ, abs=0.1)
    assert lo < vgs < hi


@h.needs_ngspice
def test_p_fet_transconductance_and_plateau_at_the_data_sheet_points(tmp_path):
    # in saturation at the gate plateau voltage (4.1 V) the part carries the 50 A the plateau is given at;
    # gfs there is 120 S, which is the data sheet's 93 S typ at 30 A on a square law
    _board, deck = pfet(tmp_path)
    deck.add("Vs s 0 12", "Vg g 0 7.9", "Vd d 0 6")
    amps = float(op(deck, "i(vd)")["i(vd)"][0])
    assert amps == pytest.approx(50.0, rel=0.15)
    _board, deck = pfet(tmp_path / "more")
    deck.add("Vs s 0 12", "Vg g 0 7.8", "Vd d 0 6")
    more = float(op(deck, "i(vd)")["i(vd)"][0])
    assert (more - amps) / 0.1 == pytest.approx(120.0, rel=0.2)


@h.needs_ngspice
def test_p_fet_is_off_with_its_gate_on_the_source_and_has_a_body_diode(tmp_path):
    _board, deck = pfet(tmp_path)
    deck.add("Vs s 0 12", "Vg g 0 12", "Vd d 0 0")
    assert abs(float(op(deck, "i(vd)")["i(vd)"][0])) < 1e-4
    _board, deck = pfet(tmp_path / "rev")
    deck.add(
        "Vs s 0 12", "Vg g 0 12", "Id 0 d 50"
    )  # 50 A into the drain: through the body diode to the source
    assert 0.7 < float(op(deck, "v(d)")["d"][0]) - 12.0 < 1.1  # 1.1 V max at 50 A


def test_p_fet_soa_points_and_derating():
    r = next(mod for mod in all_models() if mod.name == "BSC030P03NS3").ratings
    # points of Diagram 3 at TC = 25 degC (magnitudes): the DC line, the 10 ms, 1 ms and 100 us lines
    assert soa.limit(r, 10.0, None) == pytest.approx(2.63, rel=0.02)
    assert soa.limit(r, 30.0, None) == pytest.approx(0.404, rel=0.02)
    assert soa.limit(r, 12.6, None) == pytest.approx(1.77, rel=0.05)
    assert soa.limit(r, 10.0, 1e-2) == pytest.approx(5.52, rel=0.02)
    assert soa.limit(r, 30.0, 1e-3) == pytest.approx(3.97, rel=0.02)
    assert soa.limit(r, 30.0, 1e-4) == pytest.approx(36.9, rel=0.02)
    assert soa.limit(r, 20.0, 1e-5) == pytest.approx(
        200.0, rel=0.01
    )  # the pulsed drain current
    # the DC line is the power the case can take: 125 W over most of it would be 12.5 A at 10 V; the
    # diagram's line is lower (second breakdown), and the model follows the diagram
    assert soa.limit(r, 10.0, None) < r["ptot_max"] / 10.0
    # Diagram 4: 1 K/W from 0.1 s on, which is the junction-to-case resistance
    assert r["zth_jc"][-1] == (1.0, r["rth_jc"]) and r["zth_jc"][0] == (1e-5, 0.0177)
    assert [z for _t, z in r["zth_jc"]] == sorted(z for _t, z in r["zth_jc"])
    # 150 degC junction limit: half the current at a case of 87.5 degC
    assert soa.derating(r, 87.5) == pytest.approx(0.5)


def test_p_fet_from_a_rail_makes_the_net_behind_it_a_rail(tmp_path):
    # source on a 12 V supply, drain to the module's supply pins: a high-side switch
    load = h.resistor("R1", "100kΩ ±1%", "r_gate", "HV_GATE", "V12")
    an = analysis(
        tmp_path, [h.part("Q5", "BSC030P03NS3 G", "hv.q", SWITCH_PINS, mpn=PFET), load]
    )
    model = find(an.board.parts["Q5"])
    assert model.conversion == "switch"
    rail = an.rail("V12_SOM")
    assert rail is not None and (rail.source_net, rail.made_by) == ("V12", "Q5")
    assert "switched by Q5" in rail.origin and "P-channel" in rail.origin
    assert (rail.vnom, rail.vmax) == (12.0, 12.6)
    assert rail.vmin == pytest.approx(
        11.4 - 0.1
    )  # 3 mOhm at the board's currents: 0.1 V allowed
    # drain on the supply and source to the load is no high-side switch of this kind: nothing is claimed
    swapped = {
        n: (f, {"V12": "V12_SOM", "V12_SOM": "V12"}.get(net, net))
        for n, (f, net) in SWITCH_PINS.items()
    }
    an = analysis(
        tmp_path / "swapped",
        [h.part("Q5", "BSC030P03NS3 G", "hv.q", swapped, mpn=PFET), load],
    )
    assert an.rail("V12_SOM") is None


# --- inductors ---------------------------------------------------------------------------------------------------------------


def test_ihlp6767gz_inductors_carry_their_own_data_sheets_figures():
    high_sat, low_dcr = (
        capdata.INDUCTORS["IHLP6767GZER3R3M01"],
        capdata.INDUCTORS["IHLP6767GZER3R3M11"],
    )
    # Vishay document 34000 (IHLP-6767GZ-01), 3.3 uH: DCR 3.68 mOhm typ / 3.88 max, heat rating 28 A,
    # saturation 54 A; no self-resonance in its table
    assert (high_sat.dcr, high_sat.dcr_max, high_sat.irms, high_sat.isat) == (
        3.68e-3,
        3.88e-3,
        28.0,
        54.0,
    )
    assert high_sat.srf is None and "34000" in high_sat.source
    # Vishay document 34282 (IHLP-6767GZ-11), 3.3 uH: DCR 2.79 mOhm typ / 2.93 max, heat rating 35 A,
    # saturation 27 A, SRF 16 MHz
    assert (low_dcr.dcr, low_dcr.dcr_max, low_dcr.irms, low_dcr.isat) == (
        2.79e-3,
        2.93e-3,
        35.0,
        27.0,
    )
    assert low_dcr.srf == 16e6 and "34282" in low_dcr.source
    # both: +/-20 %, the saturation current is where the inductance is down 20 % (the data sheets' note 2)
    for data in (high_sat, low_dcr):
        assert (data.tol, data.isat_drop) == (0.20, 0.2)
        assert data.derating(data.isat) == pytest.approx(0.8)
    # same case, two series: the -01 keeps its inductance to twice the current, the -11 has the lower resistance
    assert high_sat.isat == 2 * low_dcr.isat and low_dcr.dcr < high_sat.dcr
    assert high_sat.derating(27.0) == pytest.approx(0.95)


# --- cs sim models -------------------------------------------------------------------------------------------------------------


def cs(*args):
    return CliRunner().invoke(cli, ["sim", *args])


def test_cli_models_lists_the_agx_carrier_parts_with_their_fidelity_notes():
    result = cs("models")
    assert result.exit_code == 0, result.output
    for name in (
        "Jetson AGX Orin module",
        "Jetson Thor module",
        "TCA9546A",
        "BSC030P03NS3",
        "IHLP6767GZER3R3M01",
        "IHLP6767GZER3R3M11",
    ):
        assert f"\n{name}: " in "\n" + result.output, name
    module = cs("models", "AGX Orin", "-v")
    assert "SPICE (behavioural)" in module.output
    assert (
        "captures: the module's side of design guide figures 5-2 to 5-5"
        in module.output
    )
    assert "leaves out: everything inside the module" in module.output
    assert (
        "origin: written from NVIDIA DG-10653-001 v1.7 and DS-10662-001 v1.8"
        in module.output
    )
    assert (
        "t_rst = 0.017 / 0.03 / 0.05" in module.output and "figure 5-2" in module.output
    )
    assert "Jetson Thor" not in module.output
    mux = cs("models", "TCA9546A", "-v")
    assert (
        "has: pin data, configuration checks" in mux.output and "SCPS205B" in mux.output
    )
    assert (
        "captures:" in mux.output
        and "leaves out:" in mux.output
        and "origin:" in mux.output
    )
    fet = cs("models", "BSC030P03NS3", "-v")
    assert "P-channel" in fet.output and "SPICE (data sheet fit)" in fet.output
    assert "captures: in the netlist checks, the drain as a supply" in fet.output
    assert "leaves out: in the netlist checks, whether and when the gate" in fet.output
    assert (
        "leaves out: temperature dependence" in fet.output
    )  # and what every fitted discrete says
    coil = cs("models", "IHLP6767GZ")
    assert "document 34000" in coil.output and "document 34282" in coil.output
    assert "20 % at 54 A" in coil.output and "20 % at 27 A" in coil.output
