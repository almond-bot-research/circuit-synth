"""The netlist checks of ``cs sim check`` on a small synthetic board: each group finds the fault put in for it."""

from __future__ import annotations

import re

import pytest

from circuit_synth.boardsim import Analysis, Board, checks, load_config
from circuit_synth.boardsim.results import FAIL, INFO, PASS, SKIP, WARN

from . import helpers as h

TOML = """
[inputs.VIN]
min = 4.5
nom = 5.0
max = 5.5
source = "test"

[inputs.V12]
min = 11.4
nom = 12.0
max = 12.6
source = "test"
"""


def buck(n: int, top: str, out: str) -> list[dict]:
    """A TLV62585 from VIN: 0.6 V x (1 + top / 100 kOhm)."""
    a = f"buck{n}"
    return [
        h.part(
            f"U{n}",
            "TLV62585P",
            f"{a}.regulator",
            {
                "5": ("FB", f"FB{n}"),
                "2": ("SW", f"SW{n}"),
                "1": ("GND", "GND"),
                "6": ("PG", f"PG{n}"),
                "4": ("EN", "VIN"),
                "3": ("VIN", "VIN"),
            },
            mpn="TLV62585PDRLR",
        ),
        h.part(
            f"L{n}",
            "1µH 7.2A",
            f"{a}.inductor",
            {"1": f"SW{n}", "2": out},
            mpn="74438356010",
        ),
        h.resistor(f"R{n}1", top, f"{a}.r_fb_top", f"FB{n}", out),
        h.resistor(f"R{n}2", "100kΩ ±1%", f"{a}.r_fb_bot", f"FB{n}", "GND"),
        h.resistor(f"R{n}3", "100kΩ ±1%", f"{a}.r_pg", f"PG{n}", out),
        h.capacitor(f"C{n}1", "22µF 10V X5R", f"{a}.c_out", out),
        h.capacitor(f"C{n}2", "10µF 10V X5R", f"{a}.c_in", "VIN"),
    ]


def camera_switch(n: int, addr: str, decoupled: bool) -> list[dict]:
    """A MAX20087 on the I2C bus SCL/SDA, enabled by RST_N."""
    parts = [
        h.part(
            f"U3{n}",
            "MAX20087",
            f"poc{n}",
            {
                "6": ("OUT1", f"P{n}A"),
                "20": ("OUT2", f"P{n}B"),
                "7": ("OUT3", f"P{n}C"),
                "19": ("OUT4", f"P{n}D"),
                "10": ("ISET", f"ISET{n}"),
                "1": ("PGND", "GND"),
                "12": ("GND", "GND"),
                "16": ("ADDR", addr),
                "15": ("EN", "RST_N"),
                "14": ("SCL", "SCL"),
                "13": ("SDA", "SDA"),
                "11": ("VDD", "V3V3"),
                "2": ("IN", "V12"),
            },
            mpn="MAX20087ATPA/VY+",
        ),
        h.resistor(f"R31{n}", "100kΩ ±1% 100mW", f"r_iset{n}", f"ISET{n}", "GND"),
    ]
    if decoupled:
        parts += [
            h.capacitor(f"C31{n}", "1µF ±10% 25V X7R", f"c_vdd{n}", "V3V3"),
            h.capacitor(f"C32{n}", "10µF 25V X5R", f"c_in{n}", "V12"),
        ]
    return parts


def board(
    pullup: str | None = "V3V3",
    addr2: str = "V3V3",
    xcap: str = "33pF 50V C0G",
    led_r: str = "1kΩ ±1% 100mW",
    c12: str = "10µF 25V X5R",
    decoupled: bool = True,
    top2: str = "453kΩ ±1%",
) -> list[dict]:
    """Two bucks (1.8 V, 3.3 V), a supervisor with an open-drain reset, an LED, a crystal, two I2C targets."""
    parts = [
        *buck(1, "200kΩ ±1%", "V1V8"),
        *buck(2, top2, "V3V3"),
        h.part(
            "U8",
            "TPS3840DL30",
            "sup",
            {
                "1": ("~{RESET}", "RST_N"),
                "5": ("CT", "CT"),
                "4": ("~{MR}/NC", "MR"),
                "3": ("GND", "GND"),
                "2": ("VDD", "V3V3"),
            },
            mpn="TPS3840DL30DBVR",
        ),
        h.capacitor("C86", "1µF ±10% 25V X7R", "c_ct", "CT"),
        h.capacitor("C87", "100nF ±10% 50V X7R", "c_sup", "V3V3"),
        h.part(
            "D23",
            "Green",
            "led",
            {"2": ("A", "LED_A"), "1": ("K", "GND")},
            mpn="LTST-C190GKT",
        ),
        h.resistor("R174", led_r, "r_led", "LED_A", "V3V3"),
        h.part(
            "Y3",
            "25MHz 18pF",
            "xtal",
            {"1": "X1", "3": "X2", "2": ("GND", "GND"), "4": ("GND", "GND")},
            mpn="ABM8-25.000MHZ-B2-T",
        ),
        h.capacitor("C215", xcap, "c_x1", "X1"),
        h.capacitor("C216", xcap, "c_x2", "X2"),
        h.capacitor("C300", c12, "c_12", "V12"),
        h.resistor("R301", "2.2kΩ ±1%", "r_scl", "SCL", "V3V3"),
        h.resistor("R302", "2.2kΩ ±1%", "r_sda", "SDA", "V3V3"),
        *camera_switch(1, "GND", decoupled),
        *camera_switch(2, addr2, decoupled),
    ]
    if pullup:
        parts.append(h.resistor("R29", "10kΩ ±1% 100mW", "r_rst", "RST_N", pullup))
    return parts


def run(tmp_path, parts, only=None, toml=TOML):
    config = load_config(h.design(tmp_path, parts, toml))
    return checks.run(Analysis(Board.load(config.netlist), config), only=only).rows


def find(rows, text, check=None):
    got = [r for r in rows if text in r.name and (check is None or r.check == check)]
    assert got, f"no row with {text!r}"
    return got[0]


def bad(rows, check):
    """FAIL rows of one group, without the outputs of the camera switches (no capacitor in this board)."""
    return [
        r.name
        for r in rows
        if r.check == check and r.status == FAIL and " in the top level" not in r.name
    ]


def test_sound_board_has_no_failure_outside_decoupling(tmp_path):
    rows = run(tmp_path, board())
    failing = {r.check for r in rows if r.status == FAIL}
    assert failing == {
        "decoupling"
    }  # the camera switches' outputs have no capacitor here
    assert find(rows, "bus SCL/SDA: addresses").status == PASS
    assert "0x28 U31" in find(rows, "bus SCL/SDA: addresses").value
    assert find(rows, "open-drain nets have a pull-up").status == PASS


def test_rails_follow_the_feedback_dividers_and_their_tolerances(tmp_path):
    rows = run(tmp_path, board(), only="rails")
    v18, v33 = find(rows, "rail V1V8"), find(rows, "rail V3V3")
    assert v18.status == INFO and v18.value.startswith("1.741 / 1.800 / 1.861")
    assert " / 3.318 / " in v33.value
    assert find(rows, "supply pins inside operating range").status == PASS


def test_rail_above_a_supply_pins_maximum_fails(tmp_path):
    # 0.6 V x (1 + 820k / 100k) = 5.5 V on the rail that feeds 3.3 V parts
    rows = run(tmp_path, board(top2="820kΩ ±1%"), only="rails")
    assert find(rows, "supply pins inside operating range").status == FAIL
    assert any(
        r.status == FAIL and "MAX20087" in r.name and "VDD" in r.name for r in rows
    )


def test_open_drain_output_without_pull_up_fails(tmp_path):
    rows = run(tmp_path, board(pullup=None), only="opendrain,config")
    row = find(rows, "RST_N: open-drain output without pull-up")
    assert row.status == FAIL and "U8" in row.value and "U31.EN" in row.value
    assert (
        find(rows, "U31 MAX20087 (poc1): enable input defined").status == FAIL
    )  # the model of the reader says so too


def test_pull_up_to_a_higher_rail_exceeds_the_pins_maximum(tmp_path):
    rows = run(tmp_path, board(pullup="V12"), only="domains")
    reset = find(rows, "U8 TPS3840DL30 RESET on RST_N")
    enable = find(rows, "U31 MAX20087 EN on RST_N")
    assert reset.status == FAIL and "12.60 V" in reset.value
    assert enable.status == FAIL and "VDD+0.3" in enable.limit
    assert find(rows, "signal pins inside absolute maximum").status == FAIL
    assert not bad(run(tmp_path / "ok", board(), only="domains"), "domains")


def test_i2c_address_conflict_and_weak_pull_up(tmp_path):
    rows = run(tmp_path, board(addr2="GND"), only="i2c")
    row = find(rows, "address conflict")
    assert row.status == FAIL and "0x28" in row.value and "U32" in row.value
    weak = [
        p | {"value": "47kΩ ±1%"} if p["ref"] == "R301" else p
        for p in board()  # the SCL pull-up
    ]
    rows = run(tmp_path / "weak", weak, only="i2c")
    assert find(rows, "SCL: rise time at 400 kHz").status in (FAIL, WARN)
    assert find(rows, "SDA: rise time at 400 kHz").status == PASS


def id_rom(a0: str | None = "GND", mpn: str = "AT24MAC402-SSHM-T") -> list[dict]:
    """An ID EEPROM on the board's I2C bus (the MAX20087s there are at 0x28 and 0x29)."""
    pins = {
        "2": ("A1", "GND"),
        "3": ("A2", "GND"),
        "4": ("GND", "GND"),
        "5": ("SDA", "SDA"),
        "6": ("SCL", "SCL"),
        "7": ("WP", "GND"),
        "8": ("VCC", "V3V3"),
    }
    if a0:
        pins["1"] = ("A0", a0)
    return [h.part("U50", mpn.split("-")[0], "id.eeprom", pins, mpn=mpn)]


def test_eui48_eeprom_takes_three_addresses_and_wants_its_address_pins_tied(tmp_path):
    rows = run(tmp_path, board() + id_rom(), only="i2c,config")
    row = find(rows, "addresses")
    assert row.status == PASS
    assert all(a in row.value for a in ("0x30 U50", "0x50 U50", "0x58 U50"))
    info = find(rows, "U50 AT24MAC402 (id.eeprom): addresses and write protect")
    assert info.status == INFO and "EUI-48 and serial number 0x58" in info.value
    # A0 high moves all three
    rows = run(tmp_path / "a0", board() + id_rom(a0="V3V3"), only="i2c,config")
    assert all(a in find(rows, "addresses").value for a in ("0x31", "0x51", "0x59"))
    # a floating address pin has no stated level in this part
    rows = run(tmp_path / "open", board() + id_rom(a0=None), only="config")
    assert find(rows, "U50 AT24MAC402 (id.eeprom): addresses").status == FAIL
    # the plain AT24C02D has one address
    rows = run(tmp_path / "c02", board() + id_rom(mpn="AT24C02D-SSHM-T"), only="i2c")
    assert "0x58" not in find(rows, "addresses").value


def test_led_current_and_resistor_power(tmp_path):
    assert (
        find(run(tmp_path, board(), only="leds"), "D23 Green").status == PASS
    )  # 1.3 mA
    rows = run(tmp_path / "bad", board(led_r="22Ω ±1% 100mW"), only="leds,ratings")
    led = find(rows, "D23 Green")
    assert led.status == FAIL and "<= 30 mA" in led.limit
    assert find(rows, "R174").status == WARN  # 0.5 W in a 100 mW part if shorted


def test_resistor_tally_does_not_pass_over_what_it_shows(tmp_path):
    # A summary row must not say PASS beside a figure above the rating, and it says what it could not check.
    sound = find(run(tmp_path, board(), only="ratings"), "resistor power within")
    assert (
        sound.status == PASS and "0 above in steady state, 0 above only" in sound.value
    )
    # the two bucks' feedback dividers and power-good pull-ups (6) and the I2C pull-ups (2)
    assert "8 resistors without a power rating" in sound.note
    rows = run(tmp_path / "bad", board(led_r="22Ω ±1% 100mW"), only="ratings")
    tally = find(rows, "resistor power within")
    assert tally.status == WARN
    assert "0 above in steady state, 1 above only if" in tally.value
    assert "R174" in tally.value  # the highest, named
    caps = find(rows, "capacitor DC voltage within rating")
    assert "resistor" not in caps.note  # each row counts its own kind


def test_capacitor_above_its_rated_voltage_fails(tmp_path):
    rows = run(tmp_path, board(c12="10µF 6.3V X5R"), only="ratings")
    row = find(rows, "C300")
    assert row.status == FAIL and "12.60 V" in row.value and "6.3 V" in row.limit


def test_crystal_load_capacitance(tmp_path):
    # two 33 pF in series plus the stray capacitance the check assumes: at the crystal's 18 pF
    ok = find(run(tmp_path, board(), only="crystals"), "load capacitance")
    assert ok.status == PASS and "18 pF" in ok.limit
    low = find(
        run(tmp_path / "low", board(xcap="12pF 50V C0G"), only="crystals"),
        "load capacitance",
    )
    assert low.status in (WARN, FAIL)
    assert float(low.value.split()[0]) < float(ok.value.split()[0])


def test_decoupling_counts_capacitors_per_supply_pin_and_their_bias_loss(tmp_path):
    rows = run(tmp_path, board(), only="decoupling")
    v33 = find(rows, "V3V3 in the top level")
    assert v33.status == PASS and "3 pins" in v33.limit
    assert find(rows, "P1A in the top level").status == FAIL  # no capacitor at all
    vin = find(rows, "VIN in buck1")
    assert vin.status == WARN and "at 5 V" in vin.value  # 10 uF loses to DC bias
    fewer = find(
        run(tmp_path / "few", board(decoupled=False), only="decoupling"),
        "V3V3 in the top level",
    )
    assert fewer.status == WARN and "one capacitor per pin" in fewer.limit


def test_supervisor_delay_and_threshold_against_its_rail(tmp_path):
    rows = run(tmp_path, board(), only="config")
    delay = find(rows, "U8 TPS3840DL30 (sup): reset delay")
    assert delay.value.startswith("619 ms")  # 1 uF on CT
    assert (
        find(rows, "releases on the lowest V3V3").status == PASS
    )  # 3.20 V rail, 3.17 V
    # a 3.0 V rail (0.6 V x 5) never reaches the 3.03 to 3.17 V rising threshold
    rows = run(tmp_path / "low", board(top2="400kΩ ±1%"), only="config")
    assert find(rows, "releases on the lowest V3V3").status == FAIL


def test_current_limit_resistor_of_the_camera_switch(tmp_path):
    rows = run(tmp_path, board(), only="config")
    assert "600 mA" in find(rows, "U31 MAX20087 (poc1): current limit").value
    parts = [p | {"value": "220kΩ ±1%"} if p["ref"] == "R311" else p for p in board()]
    rows = run(tmp_path / "bad", parts, only="config")
    assert (
        find(rows, "U31 MAX20087 (poc1): current-limit resistor").status == FAIL
    )  # outside 12 to 112 kOhm


def test_enable_divider_must_start_the_converter_at_the_lowest_input(tmp_path):
    """TPS56C215: with VENH and the pin's pull-up current at their limits a 1 MOhm divider starts above the rail."""
    from . import boards

    def rows_for(top: str, bottom: str):
        parts = [dict(part) for part in boards.BUCK_5V]
        for part in parts:
            if part["ref"] == "R179":
                part["value"] = top
            if part["ref"] == "R180":
                part["value"] = bottom
        return run(tmp_path / top[:4].strip(), parts, only="config")

    row = find(
        rows_for("1MΩ ±1% 100mW", "113kΩ ±1%"), "start voltage below the lowest input"
    )
    assert row.status == FAIL and "12.7 V" in row.value and "11.4 V" in row.limit
    assert "stops the board" in row.severity
    row = find(
        rows_for("49.9kΩ ±1%", "6.81kΩ ±1%"), "start voltage below the lowest input"
    )
    assert row.status == PASS


def test_enable_fed_from_the_converters_own_input_is_not_reported(tmp_path):
    """TPS560430: EN may not be above VIN.  EN on the input net behind the same diode is fine; in front of it is not."""
    from . import boards

    toml = TOML.replace("inputs.VIN]", "inputs.VIN_PROT]")
    name = "U2 TPS560430X3FDBVR (buck_aon.regulator): EN not above VIN"

    def rows_for(en_from: str):
        parts = [dict(part) for part in boards.BUCK_AON]
        for part in parts:
            if part["ref"] == "U2":
                part["pins"] = {**part["pins"], "4": ("EN", "AON_EN")}
        parts += [
            h.part(
                "D26",
                "B5819W",
                "d_aon_vin",
                {"1": ("K", "VIN_AON"), "2": ("A", "VIN_PROT")},
                mpn="B5819W",
            ),
            h.part(
                "JP2",
                "SolderJumper_2_Bridged",
                "jp_aon_en",
                {"1": ("A", en_from), "2": ("B", "AON_EN")},
            ),
            h.resistor("R177", "1MΩ ±1% 100mW", "r_aon_en_pd", "AON_EN", "GND"),
        ]
        return run(tmp_path / en_from, parts, only="config", toml=toml)

    behind = find(rows_for("VIN_AON"), name)
    assert behind.status == PASS and "follows VIN_AON" in behind.value
    in_front = find(rows_for("VIN_PROT"), name)
    assert in_front.status == WARN and "above" in in_front.value


def des(cfg0_top: str | None, cfg0_bot: str) -> list[dict]:
    """The strap pins of a MAX96724 on a 1.8 V rail; CFG1 to ground through 10 kOhm."""
    parts = [
        *buck(1, "200kΩ ±1%", "V1V8"),
        h.part(
            "U27",
            "MAX96724",
            "des",
            {
                "4": ("CFG0", "CFG0"),
                "25": ("CFG1/MFP6", "CFG1"),
                "24": ("VDDIO", "V1V8"),
                "21": ("VDD18", "V1V8"),
            },
            mpn="MAX96724GTN/VY+",
        ),
        h.resistor("R108", "10kΩ ±1% 100mW", "r_cfg1", "CFG1", "GND"),
        h.resistor("R109", cfg0_bot, "r_cfg0_bot", "CFG0", "GND"),
    ]
    if cfg0_top:
        parts.append(h.resistor("R107", cfg0_top, "r_cfg0_top", "CFG0", "V1V8"))
    return parts


def test_strap_divider_reads_as_an_address_with_tolerance(tmp_path):
    rows = run(tmp_path, des(None, "10kΩ ±1% 100mW"), only="config")
    low = find(rows, "CFG0 strap")
    assert low.status == PASS and "0x27" in low.value
    assert "coax, GMSL2, 6 Gbps" in find(rows, "CFG1/MFP6 strap").value
    # 20 % of VDDIO is the next level of the table: another address
    rows = run(tmp_path / "div", des("80.6kΩ ±1%", "20kΩ ±1%"), only="config")
    second = find(rows, "CFG0 strap")
    assert second.status == PASS and "19.9 %" in second.value
    assert "0x2E" in second.value and "16.9 % to 23.6 %" in second.limit
    # the same divider from 10 % resistors reaches outside that window
    rows = run(tmp_path / "wide", des("80.6kΩ ±10%", "20kΩ ±10%"), only="config")
    assert find(rows, "CFG0 strap").status == FAIL
    # half of VDDIO is between two levels
    rows = run(tmp_path / "half", des("10kΩ ±1%", "10kΩ ±1%"), only="config")
    half = find(rows, "CFG0 strap")
    assert half.status == FAIL and "one window" in half.limit
    # too high a resistance for the pin's leakage
    rows = run(tmp_path / "big", des(None, "1MΩ ±1%"), only="config")
    assert find(rows, "CFG0 strap resistors").status == FAIL


def test_power_budget_needs_loads_and_compares_them_with_the_regulator(tmp_path):
    rows = run(tmp_path, board(), only="budget")
    assert find(rows, "power budget").status == SKIP  # no loads stated
    loads = """
[[loads]]
rail = "V1V8"
name = "logic"
amps = 0.5
source = "test"

[[loads]]
rail = "V3V3"
name = "radio"
amps = 6.0
source = "test"
"""
    rows = run(tmp_path / "loads", board(), only="budget", toml=TOML + loads)
    by_rail = {
        name: [r for r in rows if name in r.name and r.status in (PASS, FAIL, WARN)]
        for name in ("V1V8", "V3V3")
    }
    assert by_rail["V1V8"] and all(r.status == PASS for r in by_rail["V1V8"])
    assert any(r.status == FAIL for r in by_rail["V3V3"])  # 6 A from a 3 A regulator
    assert any("VIN" in r.name for r in rows)  # the input's share is listed


def test_power_budget_quotes_watts_at_the_voltage_its_amps_are_for(tmp_path):
    # The 1.8 V buck fed from the 3.3 V rail draws its power at that rail's lowest voltage: the row's amps are for
    # that voltage, so its watts are too, not amps times the nominal.
    parts = board()
    for p in parts:
        if p["address"].startswith("buck1."):
            p["pins"] = {
                number: (function, "V3V3" if net == "VIN" else net)
                for number, (function, net) in p["pins"].items()
            }
    loads = '\n[[loads]]\nrail = "V1V8"\nname = "logic"\namps = 2.0\nsource = "test"\n'
    row = find(
        run(tmp_path, parts, only="budget", toml=TOML + loads), "V3V3: sustained load"
    )
    got = re.search(
        r"([\d.]+) A sustained, [\d.]+ A peak \(([\d.]+) W / [\d.]+ W at ([\d.]+) V",
        row.value,
    )
    assert got, row.value
    amps, watts, volts = (float(text) for text in got.groups())
    assert amps > 1.0  # 2 A at 1.8 V out of about 3.2 V, over the efficiency
    assert 3.0 < volts < 3.3  # the rail's lowest voltage; its nominal is 3.318 V
    assert watts == pytest.approx(amps * volts, rel=0.01)
    assert "lowest" in row.value


def usb_bridge(c_out: str = "22µF 10V X5R", mpn: str = "TPS7A2033PDBVR") -> list[dict]:
    """A CP2102N on a 3.3 V LDO from VIN (4.5 to 5.5 V), its regulator input tied to VDD."""
    return [
        h.part(
            "U40",
            "TPS7A2033P",
            "dbg.ldo",
            {
                "1": ("IN", "VIN"),
                "2": ("GND", "GND"),
                "3": ("EN", "VIN"),
                "4": ("NC", "unconnected-(U40-NC-Pad4)"),
                "5": ("OUT", "VDD_DBG"),
            },
            mpn=mpn,
        ),
        h.capacitor("C401", "1µF ±10% 25V X7R", "dbg.c_in", "VIN"),
        h.capacitor("C402", c_out, "dbg.c_out_1", "VDD_DBG"),
        h.capacitor("C403", c_out, "dbg.c_out_2", "VDD_DBG"),
        h.part(
            "U41",
            "CP2102N",
            "dbg.bridge",
            {
                "2": ("GND", "GND"),
                "5": ("VIO", "VDD_DBG"),
                "6": ("VDD", "VDD_DBG"),
                "7": ("VREGIN", "VDD_DBG"),
                "8": ("VBUS", "SENSE"),
                "9": ("~{RST}", "RSTB"),
            },
            mpn="CP2102N-A02-GQFN24R",
        ),
        h.resistor("R401", "20kΩ ±1%", "dbg.r_top", "VIN", "SENSE"),
        h.resistor("R402", "47kΩ ±1%", "dbg.r_bot", "SENSE", "GND"),
        h.resistor("R403", "1kΩ ±1%", "dbg.r_rst", "RSTB", "VDD_DBG"),
    ]


def test_ldo_makes_a_rail_from_its_part_number_and_keeps_a_5v5_bus_off_the_bridge(
    tmp_path,
):
    config = load_config(h.design(tmp_path, usb_bridge(), TOML))
    an = Analysis(Board.load(config.netlist), config)
    rail = an.rail("VDD_DBG")
    # 3.3 V +/-1.5 %, made from VIN; the bridge's own regulator is not a second source on the net
    assert (rail.vmin, rail.vnom, rail.vmax) == pytest.approx((3.2505, 3.3, 3.3495))
    assert rail.source_net == "VIN"
    assert "U40" in rail.origin and "U41" not in rail.origin
    rows = checks.run(an).rows
    assert find(rows, "U40 TPS7A2033P (dbg.ldo): input above the output").status == PASS
    cap = find(rows, "U40 TPS7A2033P (dbg.ldo): effective output capacitance")
    assert cap.status == PASS and "2 capacitors" in cap.value
    assert find(rows, "U41 CP2102N (dbg.bridge): VREGIN range").status == PASS
    assert not [r.name for r in rows if r.check == "rails" and r.status == FAIL]


def test_ldo_faults_are_found(tmp_path):
    # 100 nF alone is under the 0.47 uF the regulator needs to be stable
    rows = run(tmp_path, usb_bridge(c_out="100nF ±10% 50V X7R"), only="config")
    assert (
        find(rows, "U40 TPS7A2033P (dbg.ldo): effective output capacitance").status
        == FAIL
    )
    # a 5.0 V version from a bus that can be 4.5 V is in dropout
    rows = run(tmp_path / "v50", usb_bridge(mpn="TPS7A2050PDBVR"), only="config")
    assert find(rows, "U40 TPS7A2033P (dbg.ldo): input above the output").status == FAIL
    # an input above 6.0 V is outside the operating range
    high = TOML.replace("max = 5.5", "max = 6.2")
    rows = run(tmp_path / "high", usb_bridge(), only="rails", toml=high)
    assert find(rows, "U40 TPS7A2033P IN on VIN").status == FAIL


@pytest.mark.parametrize("group", list(checks.available()))
def test_every_group_runs_alone_and_names_its_rows(tmp_path, group):
    rows = run(tmp_path, board(), only=group)
    assert rows and all(r.check == group and r.name and r.status for r in rows)
    assert all(r.source for r in rows if r.status == FAIL)  # a failure names its source


# --- an open-drain output whose pull-up is inside the part that reads it ----------------------------------------------
#
# A TPS3840 pulls its MR input up to its own VDD pin through 100 kOhm (SNVSB03E table 6.5, RMR, typ only; 7.3.3).
# Here VDD is not on a rail: the supervisor watches V12 through a divider, 24 kOhm over 6.81 kOhm, so the pin sits
# at 12 V x 6.81 / 30.81 = 2.652 V (2.520 V at 11.4 V, 2.785 V at 12.6 V).  A grounded-source FET pulls MR low.


def sensed_supervisor(vdd: str = "VSENSE") -> list[dict]:
    return [
        h.part(
            "U9",
            "TPS3840DL30",
            "sup_vin",
            {
                "1": ("~{RESET}", "EN"),
                "5": ("CT", "CT"),
                "4": ("~{MR}/NC", "MR_N"),
                "3": ("GND", "GND"),
                "2": ("VDD", vdd),
            },
            mpn="TPS3840DL30DBVR",
        ),
        h.capacitor("C86", "1µF ±10% 25V X7R", "c_ct", "CT"),
        h.capacitor("C87", "100nF ±10% 50V X7R", "c_sup", vdd),
        h.resistor("R31", "24kΩ ±1%", "r_top", "VSENSE", "V12"),
        h.resistor("R32", "6.81kΩ ±1%", "r_bot", "VSENSE", "GND"),
        h.resistor("R10", "100kΩ ±1%", "r_en", "EN", "VIN"),
        h.part(
            "Q37",
            "BSS138P",
            "q_mr",
            {"1": ("G", "HOLD"), "2": ("S", "GND"), "3": ("D", "MR_N")},
            mpn="BSS138P,215",
        ),
        h.resistor("R40", "10kΩ ±1%", "r_hold", "HOLD", "VIN"),
    ]


def test_an_internal_pull_up_ends_on_the_net_of_the_supply_pin_when_that_is_no_rail(
    tmp_path,
):
    config = load_config(h.design(tmp_path, sensed_supervisor(), TOML))
    an = Analysis(Board.load(config.netlist), config)
    assert "VSENSE" not in an.rails
    assert an.pulls("MR_N") == [("VSENSE", 100e3, "U9.MR/NC internal")]
    sense, mr = an.level("VSENSE"), an.level("MR_N")
    ratio = 6.81 / (24.0 + 6.81)
    assert (sense.vmin, sense.vnom, sense.vmax) == pytest.approx(
        (11.4 * ratio, 12.0 * ratio, 12.6 * ratio)
    )
    # nothing else on MR_N: no current in the 100 kOhm, the pin sits at the level of VDD
    assert (mr.vmin, mr.vnom, mr.vmax) == pytest.approx(
        (sense.vmin, sense.vnom, sense.vmax)
    )
    assert mr.how == "resistors" and mr.rails == {"V12"}


def test_open_drain_output_onto_an_internal_pull_up_behind_a_divider_passes(tmp_path):
    rows = run(tmp_path, sensed_supervisor(), only="opendrain")
    assert not [r for r in rows if "MR_N" in r.name]
    row = find(rows, "open-drain nets have a pull-up")
    assert row.status == PASS and row.value == "2 nets checked, 0 without"
    assert "the net its supply pin is on" in row.note


@pytest.mark.parametrize(
    "vdd, why",
    [
        (
            "VFLOAT",
            "nothing but a capacitor on the supply pin's net: no level to pull up to",
        ),
        ("GND", "the supply pin is on ground: the pull-up pulls nothing up"),
    ],
)
def test_an_internal_pull_up_to_a_supply_pin_without_a_level_is_no_pull_up(
    tmp_path, vdd, why
):
    rows = run(tmp_path, sensed_supervisor(vdd=vdd), only="opendrain")
    row = find(rows, "MR_N: open-drain output without pull-up")
    assert row.status == FAIL and row.value == "driven by Q37.D; read by U9.MR/NC", why
