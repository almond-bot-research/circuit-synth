"""Microchip (Atmel) AT24MAC402 (AT24MAC402-SSHM-T, 8-lead SOIC): pin data.

Source: Atmel-8807E-SEEPROM-AT24MAC402-602-Datasheet_012015 (AT24MAC402 and AT24MAC602).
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

DOC = "Atmel-8807E (AT24MAC402/602), 01/2015"

PINS = (
    PinSpec(
        r"A[0-2]",
        IN,
        supply="VCC",
        abs_max=7.0,
        abs_min=-1.0,
        vih="0.7*VCC",
        vil="0.3*VCC",
        cin=6e-12,
        note="device address inputs, hard wired (section 5); no internal pull is stated; the "
        "reversible software write protection puts 7 to 10 V on A0 (Table 11-1), which is the "
        "only use of a level above VCC; VIH / VIL Table 6-2 (VIH max VCC + 0.5 V, not tested); "
        "CIN 6 pF max (Table 6-1)",
    ),
    PinSpec(
        "WP",
        IN,
        supply="VCC",
        abs_max=7.0,
        abs_min=-1.0,
        vih="0.7*VCC",
        vil="0.3*VCC",
        note="write protect: GND or floating = normal writes, VCC = all writes inhibited "
        "(Table 5-1); connecting it to a known state is recommended, a pull-up 10k or less",
    ),
    PinSpec(
        "SCL",
        IN,
        supply="VCC",
        abs_max=7.0,
        abs_min=-1.0,
        vih="0.7*VCC",
        vil="0.3*VCC",
        cin=6e-12,
        note="serial clock; 400 kHz at 1.7 V, 1 MHz from 2.5 V; thresholds Table 6-2; CIN 6 pF max",
    ),
    PinSpec(
        "SDA",
        IO_OD,
        supply="VCC",
        abs_max=7.0,
        abs_min=-1.0,
        vih="0.7*VCC",
        vil="0.3*VCC",
        vol=0.2,
        iol=0.15e-3,
        cin=8e-12,
        note="open-drain serial data; VOL1 0.2 V max at VCC = 1.7 V, IOL = 0.15 mA; VOL2 0.4 V "
        "max at VCC = 3.0 V, IOL = 2.1 mA (Table 6-2); CI/O 8 pF max (Table 6-1); abs max DC "
        "output current 5 mA",
    ),
    PinSpec("GND", GND),
    PinSpec(
        "VCC",
        POWER_IN,
        op_min=1.7,
        op_max=5.5,
        abs_max=6.25,
        note="1.7..5.5 V (Table 6-2); maximum operating voltage 6.25 V (section 3); decoupling "
        "capacitor value not stated",
    ),
)

NOTES = """
All numbers from Atmel-8807E. SOIC-8 pins: 1 A0, 2 A1, 3 A2, 4 GND, 5 SDA, 6 SCL, 7 WP, 8 VCC
(the AT24C02D's pinout).

Addresses (section 9, Table 9-1; section 11, Table 11-2), with A = (A2 A1 A0) as wired:
- 1010 A: the 2 kbit EEPROM, 7-bit address 0x50 + A.
- 1011 A: the extended block, read only, 7-bit address 0x58 + A. Serial number (128 bit) at
  word addresses 80h to 8Fh, EUI-48 at 9Ah to 9Fh (AT24MAC602: EUI-64 at 98h to 9Fh).
- 0110 A: the software write protection commands, 7-bit address 0x30 + A (permanent
  protection; the reversible one answers at 0x31 / 0x33 and needs 7 to 10 V on A0). A write
  to 0x30 + A sets the permanent write protection of the first half of the array; it cannot
  be undone. The device does not acknowledge this address once the register is programmed.

WP (section 5, Table 5-1)
- At GND or floating: normal read / write. At VCC: the whole array is write protected.

Supply
- VCC 1.7..5.5 V. Any pin -1.0..+7.0 V; maximum operating voltage 6.25 V; DC output current 5 mA.
- Supply current at 5.0 V: read 0.4 typ / 1.0 max mA, write 2.0 / 3.0 mA (400 kHz); standby
  1 uA max at 1.7 V, 2 uA at 2.5 V, 6 uA at 5.5 V.

Logic levels (Table 6-2)
- VIL -0.6 V .. 0.3 x VCC; VIH 0.7 x VCC .. VCC + 0.5 V (the two outer limits are "reference
  only and are not tested").
- VOL1 <= 0.2 V at VCC = 1.7 V, IOL = 0.15 mA; VOL2 <= 0.4 V at VCC = 3.0 V, IOL = 2.1 mA.
- Input leakage 3 uA max; output leakage 3 uA max.

Pin capacitance (Table 6-1, characterised, not 100 % tested)
- CI/O (SDA) 8 pF max; CIN (A0, A1, A2 and SCL) 6 pF max. WP is not listed.
"""
