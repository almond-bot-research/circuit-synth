"""Microchip AT24C02D (AT24C02D-SSHM-T, 8-lead SOIC): pin data.

Source: Microchip Technology AT24C01D/AT24C02D data sheet, DS20006100A, 2018.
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

DOC = "Microchip DS20006100A (AT24C01D/AT24C02D), rev A"

PINS = (
    PinSpec(
        r"A[0-2]",
        IN,
        supply="VCC",
        abs_max=4.1,
        abs_min=-0.6,
        vih="0.7*VCC",
        vil="0.3*VCC",
        cin=6e-12,
        note="device address inputs, hard-wired to GND or VCC (2.1); internal pull-down when not "
        "driven, described as somewhat strong, resistance not stated, disengages above about "
        "0.5 x VCC (Table 2-1 note 2); external pull-up 10k or less; VIH / VIL Table 4-2 "
        "(VIH max VCC + 0.5 V); abs max 4.1; CIN 6 pF max (Table 4-5)",
    ),
    PinSpec(
        "WP",
        IN,
        supply="VCC",
        abs_max=4.1,
        abs_min=-0.6,
        vih="0.7*VCC",
        vil="0.3*VCC",
        note="write protect: GND = normal writes, VCC = all writes inhibited (2.5); internal "
        "pull-down as for A0-A2 (value not stated); thresholds Table 4-2; capacitance not "
        "listed in Table 4-5",
    ),
    PinSpec(
        "SCL",
        IN,
        supply="VCC",
        abs_max=4.1,
        abs_min=-0.6,
        vih="0.7*VCC",
        vil="0.3*VCC",
        cin=6e-12,
        note="serial clock; must be driven high or pulled up when the bus is idle (2.4); "
        "thresholds Table 4-2; CIN 6 pF max (Table 4-5)",
    ),
    PinSpec(
        "SDA",
        IO_OD,
        supply="VCC",
        abs_max=4.1,
        abs_min=-0.6,
        vih="0.7*VCC",
        vil="0.3*VCC",
        vol=0.2,
        iol=0.15e-3,
        cin=8e-12,
        note="open-drain serial data; external pull-up required, not to exceed 10k (2.3); "
        "VOL1 0.2 V max at VCC = 1.7 V, IOL = 0.15 mA; VOL2 0.4 V max at VCC = 3.0 V, "
        "IOL = 2.1 mA (Table 4-2); CI/O 8 pF max (Table 4-5); abs max DC output current "
        "5 mA (4.1)",
    ),
    PinSpec("GND", GND),
    PinSpec(
        "VCC",
        POWER_IN,
        op_min=1.7,
        op_max=3.6,
        abs_max=4.1,
        note="1.7..3.6 V (Table 4-1, -SSHM ordering code = 1.7 V to 3.6 V grade); abs max 4.1 V "
        "(4.1); decoupling capacitor value not stated",
    ),
)

NOTES = """
All numbers from DS20006100A. SOIC-8 pins: 1 A0, 2 A1, 3 A2, 4 GND, 5 SDA, 6 SCL, 7 WP, 8 VCC.
AT24C02D-SSHM-T: SS = 8-lead SOIC, H = industrial (-40..85 C), M = 1.7 V to 3.6 V, T = tape and reel.

Address (6.1, Table 6-1)
- Device address byte 1 0 1 0 A2 A1 A0 R/W. 7-bit address 0x50 + (A2 A1 A0); all three pins low
  -> 0x50, all high -> 0x57.
- A0..A2 are meant to be hard-wired to GND or VCC. If left floating an internal circuit pulls them
  to logic 0; the pull-down is "intentionally designed to be somewhat strong" (no value given) and
  disengages once the pin is above about 0.5 x VCC. A pull-up, if used, should be 10 kohm or less.

WP (2.5)
- At GND: normal write operation. At VCC: all writes to the memory are inhibited.
  Floating: internally pulled down (same mechanism as the address pins), tying it is recommended.

Supply
- VCC 1.7..3.6 V. Abs max 4.1 V on VCC; any pin -0.6..+4.1 V; DC output current 5 mA.
- Power-up (4.5.1, Table 4-4): VCC should rise monotonically with a slew rate no faster than
  0.1 V/us; VPOR 1.5 V max; wait tPUP >= 100 us after VCC is stable; if VCC drops below VPOR a
  full power cycle with tPOFF >= 1 ms at 0 V is recommended.
- Supply current: read 0.08 typ / 0.3 max mA (1.8 V, 400 kHz), 0.15 / 0.5 mA (3.6 V, 1 MHz);
  write 0.2 / 1.0 mA (3.6 V, 1 MHz); standby 0.08 / 0.4 uA (1.8 V), 0.1 / 0.8 uA (3.6 V).
- No decoupling capacitor value is stated.

Logic levels (Table 4-2)
- VIL -0.6 V .. 0.3 x VCC; VIH 0.7 x VCC .. VCC + 0.5 V (inputs are not tolerant above VCC + 0.5 V).
- VOL1 <= 0.2 V at VCC = 1.7 V, IOL = 0.15 mA; VOL2 <= 0.4 V at VCC = 3.0 V, IOL = 2.1 mA.
  PINS uses VOL1 (the low-voltage point); there is no guaranteed VOL at a larger sink current for
  VCC below 3.0 V.
- Input leakage 3 uA max; output leakage 3 uA max.
- AC measurement conditions (AC characteristics, note 1): CL 100 pF; SDA pull-up to VCC
  1.3 kohm (1 MHz), 4 kohm (400 kHz), 10 kohm (100 kHz).

Pin capacitance (Table 4-5, characterised, not 100 % tested)
- CI/O (SDA) 8 pF max; CIN (A0, A1, A2 and SCL) 6 pF max. WP is not listed.
"""
