"""NXP PCAL6416A (PCAL6416APW, TSSOP24): pin data.

Source: NXP Semiconductors PCAL6416A Product data sheet, Rev. 7.1, 30 August 2022.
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

DOC = "NXP PCAL6416A product data sheet (PCAL6416A), rev 7.1"

PINS = (
    PinSpec(
        r"VDD\(I2C-bus\)",
        POWER_IN,
        op_min=1.65,
        op_max=5.5,
        abs_max=6.5,
        abs_min=-0.5,
        note="supply of the I2C-bus side (SCL, SDA, RESET thresholds); connect directly to the VDD "
        "of the external I2C master (Table 3); limiting values Table 31, operating Table 32; "
        "decoupling value not stated",
    ),
    PinSpec(
        r"VDD\(P\)",
        POWER_IN,
        op_min=1.65,
        op_max=5.5,
        abs_max=6.5,
        abs_min=-0.5,
        note="supply of the device core and port P (Table 3); power-on reset acts on this pin "
        "(7.6, Table 30); limiting values Table 31, operating Table 32; decoupling value "
        "not stated",
    ),
    PinSpec("VSS", GND),
    PinSpec(
        "SCL",
        IN,
        supply="VDD(I2C-bus)",
        abs_max=6.5,
        abs_min=-0.5,
        vih="0.7*VDD_I2C_bus_",
        vil="0.3*VDD_I2C_bus_",
        cin=7e-12,
        note="serial clock, needs pull-up to VDD(I2C-bus) (Table 3); VIH 0.7 x VDD(I2C-bus)..5.5 V, "
        "VIL -0.5..0.3 x VDD(I2C-bus) (Table 32); VI limit Table 31; Ci 6 typ / 7 max pF "
        "(Table 34)",
    ),
    PinSpec(
        "SDA",
        IO_OD,
        supply="VDD(I2C-bus)",
        abs_max=6.5,
        abs_min=-0.5,
        vih="0.7*VDD_I2C_bus_",
        vil="0.3*VDD_I2C_bus_",
        vol=0.4,
        iol=3e-3,
        cin=8e-12,
        note="serial data, open drain, needs pull-up to VDD(I2C-bus) (Table 3); thresholds Table 32; "
        "IOL >= 3 mA at VOL = 0.4 V (Table 34); abs max sink 25 mA (Table 31); Cio 7 typ / "
        "8 max pF (Table 34)",
    ),
    PinSpec(
        "RESET",
        IN,
        supply="VDD(I2C-bus)",
        abs_max=6.5,
        abs_min=-0.5,
        vih="0.7*VDD_I2C_bus_",
        vil="0.3*VDD_I2C_bus_",
        cin=7e-12,
        note="active-low reset input; needs a pull-up to VDD(I2C-bus) if not actively driven "
        "(Table 3, 7.7); thresholds Table 32; pulse width 30 ns min (Table 36); "
        "Ci 6 typ / 7 max pF",
    ),
    PinSpec(
        "INT",
        OD,
        supply="VDD(I2C-bus)",
        abs_max=6.5,
        abs_min=-0.5,
        vol=0.4,
        iol=3e-3,
        note="open-drain interrupt output, active low; pull-up to VDD(I2C-bus) or VDD(P) depending "
        "on which device needs the interrupt (Table 3, 7.8); IOL >= 3 mA at VOL 0.4 V "
        "(15 mA typ, Table 34); abs max sink 25 mA",
    ),
    PinSpec(
        "ADDR",
        IN,
        supply="VDD(P)",
        abs_max=6.5,
        abs_min=-0.5,
        vih="0.7*VDD_P_",
        vil="0.3*VDD_P_",
        cin=7e-12,
        note="address input; connect directly to VDD(P) or ground (Table 3); VIH 0.7 x VDD(P), "
        "VIL 0.3 x VDD(P) (Table 32); Ci 6 typ / 7 max pF",
    ),
    PinSpec(
        r"P[01]_[0-7]",
        IO,
        supply="VDD(P)",
        abs_max=6.5,
        abs_min=-0.5,
        vih="0.7*VDD_P_",
        vil="0.3*VDD_P_",
        voh="VDD_P_-0.5",
        vol=0.45,
        iol=8e-3,
        cin=8.5e-12,
        note="port I/O, input at power-on with pulls disconnected; VIH 0.7 x VDD(P)..5.5 V "
        "(5 V tolerant), VIL 0.3 x VDD(P) (Table 32); VOH at -8 mA: 1.2 V (1.65 V), 1.8 V "
        "(2.3 V), 2.6 V (3 V), 4.1 V (4.5 V), i.e. at worst VDD(P) - 0.5 V; VOL at 8 mA: "
        "0.45 V (1.65 V), 0.25 V (2.3 V and 3 V), 0.2 V (4.5 V) (Table 34, drive strength "
        "11b); optional internal 100k pull-up / pull-down (50..150k) off by default; "
        "Cio 7.5 typ / 8.5 max pF",
    ),
)

NOTES = """
All numbers from PCAL6416A Rev. 7.1. TSSOP24 pins: 1 INT, 2 VDD(I2C-bus), 3 RESET, 4-11 P0_0..P0_7,
12 VSS, 13-20 P1_0..P1_7, 21 ADDR, 22 SCL, 23 SDA, 24 VDD(P).

I2C address (7.1, Figure 8, Table 5)
- 7-bit address 0100 00[ADDR]: ADDR low -> 0x20, ADDR high -> 0x21 (8-bit 0x40 / 0x42 write).
  ADDR is connected directly to VDD(P) or ground (Table 3).

Supplies (Tables 3, 4, 31, 32)
- VDD(I2C-bus) 1.65..5.5 V: supplies the I2C side, connect to the VDD of the I2C master.
- VDD(P) 1.65..5.5 V: supplies the core and port P. Any combination of 1.8 / 2.5 / 3.3 / 5 V on
  the two rails is listed in Table 4 (voltage translation).
- Limiting values: both supplies -0.5..+6.5 V; VI and VO -0.5..+6.5 V (the input negative and
  output ratings may be exceeded if the clamp current ratings are observed); IOL 50 mA per port
  pin, 25 mA SDA / INT; IOH 25 mA per port pin; ISS 200 mA; IDD(P) 160 mA; IDD(I2C-bus) 10 mA.
- Power-on reset (7.6, Table 30) is on VDD(P): VPOR 1.1 typ / 1.4 max V rising, >= 0.7 V falling;
  for a power-reset cycle VDD(P) must go below VPOR and back up; ramp rates 0.1..2000 ms.
- No supply sequencing between VDD(I2C-bus) and VDD(P) is stated; no decoupling capacitor value is
  stated; behaviour of the pins with one supply absent is not stated.

Power-on default state (7.4, Table 3 notes)
- All 16 port pins are inputs (configuration registers = 1); output registers = 1; polarity
  inversion = 0; pull-up / pull-down enable registers 46h / 47h = 0, so the internal resistors are
  disconnected and unconnected port pins float; selection registers default to pull-up; interrupts
  masked; outputs push-pull (register 4Fh = 0); drive strength 11b (full).
- Figure 17 note 1: external resistors are required for P-port inputs that may float (or use the
  internal pull-up / pull-down).
- Internal pulls when enabled: 100 kohm nominal, 50 / 100 / 150 kohm (Table 34).

RESET (7.7, Tables 3, 36)
- Active low, referenced to VDD(I2C-bus); "requires a pull-up resistor to VDD(I2C-bus) if no
  active connection is used". Pulse width >= 30 ns; recovery >= 200 ns; time to reset 600 ns.
  Resets registers and the I2C state machine to defaults without removing power.

INT (7.8, Table 3)
- Open drain, active low, pull-up to VDD(I2C-bus) or VDD(P) (the supply of the device reading it).
  IOL >= 3 mA at 0.4 V (15 mA typ). Reset when the port data returns to the original value or when
  the port that generated the interrupt is read. Interrupts are masked at power-on (7.4.9).

I2C pins
- SCL, SDA, RESET: VIH 0.7 x VDD(I2C-bus) (up to 5.5 V), VIL 0.3 x VDD(I2C-bus) (Table 32).
- SDA: IOL >= 3 mA at 0.4 V. 100 kHz / 400 kHz; spike filter 50 ns.
- Capacitance (Table 34): Ci 6 typ / 7 max pF (SCL, and the other inputs); Cio 7 typ / 8 max pF
  (SDA); Cio 7.5 typ / 8.5 max pF (port pins).
- Input leakage +-1 uA (SCL, SDA, RESET, ADDR); port pins 1 uA.

Port pins
- VIH 0.7 x VDD(P), max 5.5 V whatever VDD(P) is ("5 V tolerant I/O ports"; 7.5: as an input the
  voltage "may be raised above VDD(P) to a maximum of 5.5 V"); VIL 0.3 x VDD(P).
- Recommended IOH 10 mA, IOL 25 mA per pin (Table 32).
- VOH (Table 34, drive 11b) at -8 mA / -10 mA: 1.2 / 1.1 V (1.65 V), 1.8 / 1.7 V (2.3 V),
  2.6 / 2.5 V (3 V), 4.1 / 4.0 V (4.5 V). VOL at 8 mA / 10 mA: 0.45 / 0.5 V (1.65 V),
  0.25 / 0.3 V (2.3 V), 0.25 / 0.25 V (3 V), 0.2 / 0.2 V (4.5 V).
  The voh expression VDD_P_-0.5 is the worst table point at -8 mA (2.3 V -> 1.8 V); it is a
  simplification of the table, not a data sheet formula.
- Supply current: standby 1.5 typ / 7 max uA (3.6..5.5 V), 1 / 3.2 uA (2.3..3.6 V), 0.5 / 1.7 uA
  (1.65..2.3 V); additional current up to 80 uA per port / ADDR input held at VDD(P) - 0.6 V and
  25 uA per SCL / SDA / RESET input at VDD(I2C-bus) - 0.6 V.
"""
