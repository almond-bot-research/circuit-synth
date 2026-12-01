"""Renesas AT25SF161B (16-Mbit SPI serial flash, AT25SF161B-SSHB-T, 8-lead 150-mil SOIC): pin data.

Source: Renesas DS-AT25SF161B-188 Rev. H, Sep 19, 2024.
"""

from ..base import (  # noqa: F401
    ANALOG,
    GND,
    IN,
    IO,
    IO_OD,
    NC,
    OD,
    OUT,
    PASSIVE,
    POWER_IN,
    POWER_OUT,
    PinSpec,
)

DOC = "Renesas DS-AT25SF161B-188 (AT25SF161B), rev H"

PINS = (
    PinSpec(
        "VCC",
        POWER_IN,
        op_min=2.7,
        op_max=3.6,
        note='pin 8, "DEVICE POWER SUPPLY" (Table 1). Operating range 2.7..3.6 V for ordering code B '
        '(AT25SF161B-SSHB-T; section 15: "B = 2.7 V - 3.6 V", "D = 2.5 V - 3.6 V"); section 13.2 prints '
        '"2.5 V to 3.6 V or 2.5 V to 3.6 V". abs max for VCC: not stated separately (section 13.1 only '
        'gives "All Input Voltages ... -0.5 V to +4.0 V" and "All Output Voltages"). Decoupling '
        "capacitor: not stated anywhere in the data sheet",
    ),
    PinSpec("GND", GND, note='pin 4, "Connect GND to the system ground." (Table 1)'),
    PinSpec(
        "CS",
        IN,
        supply="VCC",
        abs_max=4.0,
        abs_min=-0.5,
        vih="0.8*VCC",
        vil="0.2*VCC",
        note='pin 1, chip select, asserted low (Table 1). "To ensure correct power-up sequencing, it is '
        "recommended to add a 10k Ohm pull-up resistor from CS to VCC. This ensures CS ramps together with "
        'VCC during power-up." (Table 1); no internal pull stated. tVSL: VCC min to CS low 70 us min '
        "(section 13.6). VIH VCC x 0.8 min (VCC + 0.4 max), VIL VCC x 0.2 max (-0.5 min), input load "
        "current +/-2 uA (section 13.3). abs max -0.5..+4.0 V (section 13.1). Pin capacitance: not stated",
    ),
    PinSpec(
        "SCK",
        IN,
        supply="VCC",
        abs_max=4.0,
        abs_min=-0.5,
        vih="0.8*VCC",
        vil="0.2*VCC",
        note="pin 6, serial clock (Table 1). Levels as CS (section 13.3). fCLK 108 MHz max, 85 MHz for 0Bh / 3Bh "
        "/ 6Bh, 55 MHz for 03h (section 13.4)",
    ),
    PinSpec(
        r"SI\(IO0\)",
        IO,
        supply="VCC",
        abs_max="min(VCC+0.5, 4.0)",
        abs_min=-0.5,
        vih="0.8*VCC",
        vil="0.2*VCC",
        voh="VCC-0.2",
        vol=0.4,
        iol=100e-6,
        note="pin 5, serial input; an output (I/O0) only in dual / quad output read commands (Table 1). VOH "
        "VCC - 0.2 V min at -100 uA, VOL 0.4 V max at 100 uA (section 13.3; no higher-current point is "
        "given). abs max: inputs -0.5..+4.0 V, outputs -0.6 V..VCC + 0.5 V (section 13.1)",
    ),
    PinSpec(
        r"SO\(IO1\)",
        IO,
        supply="VCC",
        abs_max="min(VCC+0.5, 4.0)",
        abs_min=-0.5,
        vih="0.8*VCC",
        vil="0.2*VCC",
        voh="VCC-0.2",
        vol=0.4,
        iol=100e-6,
        note='pin 2, serial output (I/O1). "The SO pin is in a high-impedance state whenever the device is '
        'deselected (CS is deasserted)." (Table 1). Levels as SI (section 13.3); output leakage +/-2 uA',
    ),
    PinSpec(
        r"WP#\(IO2\)",
        IO,
        supply="VCC",
        abs_max="min(VCC+0.5, 4.0)",
        abs_min=-0.5,
        vih="0.8*VCC",
        vil="0.2*VCC",
        voh="VCC-0.2",
        vol=0.4,
        iol=100e-6,
        note='pin 3, write protect (active low) when QE = 0 and SRP1, SRP0 = 0, 1; I/O2 when QE = 1: "In this '
        'setting, do not use the pin for write-protection." "The WP pin is internally pulled-high and can '
        'be left floating if not used." (Table 1); pull-up value not stated, so `pull` is left empty. '
        "Levels as SI (section 13.3)",
    ),
    PinSpec(
        r"HOLD#\(IO3\)",
        IO,
        supply="VCC",
        abs_max="min(VCC+0.5, 4.0)",
        abs_min=-0.5,
        vih="0.8*VCC",
        vil="0.2*VCC",
        voh="VCC-0.2",
        vol=0.4,
        iol=100e-6,
        note='pin 7, hold (active low) when QE = 0; I/O3 when QE = 1. "The HOLD/IO3 pin is internally '
        'pulled-high and can be left floating if not used." (Table 1); pull-up value not stated, so `pull` '
        "is left empty. Levels as SI (section 13.3)",
    ),
)

NOTES = """
AT25SF161B-SSHB-T: 16-Mbit SPI NOR flash, 8-lead 150-mil SOIC, 2.7 V - 3.6 V (voltage code B), -40..85 degC, tape and
reel (section 15).  Pins (Figure 1): CS 1, SO (IO1) 2, WP (IO2) 3, GND 4, SI (IO0) 5, SCK 6, HOLD (IO3) 7, VCC 8.

ABSOLUTE MAXIMUM (section 13.1): "All Input Voltages (including NC Pins) with Respect to Ground -0.5 V to +4.0 V";
  "All Output Voltages with Respect to Ground -0.6 V to VCC + 0.5 V".  No separate line for VCC.

OPERATING RANGE (section 13.2): the VCC line is printed "2.5 V to 3.6 V or 2.5 V to 3.6 V" (a misprint: the Features
  page says "Two supply voltage options: 2.7 V - 3.6 V, 2.5 V - 3.6 V" and the ordering code B is 2.7 V - 3.6 V).

DC (section 13.3, 2.5 V to 3.6 V): VIL -0.5 min, VCC x 0.2 max; VIH VCC x 0.8 min, VCC + 0.4 max; VOL 0.4 V max at
  IOL = 100 uA; VOH VCC - 0.2 V min at IOH = -100 uA; input load current +/-2 uA; output leakage +/-2 uA; standby
  15 uA typ / 30 uA max (the Features page says "Standby current: 15 uA (maximum)"); deep power-down 1.5 uA typ /
  10 uA max (Features page: "1.5 uA (maximum)"); read 4..13 mA; program 20 mA max; erase 14 mA max.

SPI: modes 0 and 3; fCLK 108 MHz max (all opcodes except 03h, 0Bh, 3Bh, 6Bh), 85 MHz (0Bh, 3Bh, 6Bh), 55 MHz (03h)
  (section 13.4).  Power-up: tVSL (VCC min to CS low) 70 us min; "Chip Selection is not Allowed" before that
  (section 13.6, Figure 39).

CS: 10 kohm pull-up to VCC recommended "to ensure correct power-up sequencing" (Table 1).

WP / HOLD: pulled high internally (value not stated), may be left floating.  With QE = 0 (Status Register 2, value 0:
  "HOLD and WP function normally (default).") they are inputs; with QE = 1 they become I/O2 / I/O3.  (Inference, not
  a data-sheet statement: a board that ties them directly to a rail must keep QE = 0 or never issue a quad output
  command, since the flash would then drive against the rail.)

NOT STATED in this data sheet: pin capacitance, internal pull-up values, a VCC decoupling capacitor, behaviour of the
  pins with VCC = 0 V (no tolerant_off).
"""
