"""Microchip MCP2518FD (external CAN FD controller with SPI interface, SOIC-14): pin data.

Source: Microchip DS20006027B, Revision B (December 2020), (c) 2019-2020 Microchip Technology Inc.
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

DOC = "Microchip DS20006027B (MCP2518FD), rev B"

PINS = (
    PinSpec(
        "VDD",
        POWER_IN,
        op_min=2.7,
        op_max=5.5,
        abs_max=6.0,
        note='pin 14, "Positive Supply" (Table 1-1). abs max "VDD -0.3V to 6.0V" (section 7.1). Voltage range '
        "2.7..5.5 V; POR release 2.65 V max (VPORH), POR assert 2.2 V min (VPORL); VDD rise rate 0.05 V/ms "
        "min (Table 7-1). decap: no text recommendation; the typical application drawing (Figure 1-2) shows "
        "0.1uF at VDD",
    ),
    PinSpec("VSS", GND, note='pin 7, "Ground" (Table 1-1)'),
    PinSpec(
        "TXCAN",
        OUT,
        supply="VDD",
        abs_max="VDD+0.3",
        voh="VDD-0.7",
        vol=0.6,
        iol=8e-3,
        note='pin 1, "Transmit output to CAN FD transceiver" (Table 1-1). Push-pull after POR (IOCON.TXCANOD '
        '= 0 "Push/Pull Output"; 1 = open drain; Register 3-2). VOH VDD - 0.7 V min at -2 mA, VOL 0.6 V '
        'max at 8 mA, both at VDD = 2.7 V (Table 7-1). abs max "DC Voltage at all I/O w.r.t GND -0.3V to '
        'VDD + 0.3V" (section 7.1). Level of TXCAN during reset / Configuration mode: not stated in the '
        "sections read",
    ),
    PinSpec(
        "RXCAN",
        IN,
        supply="VDD",
        abs_max="VDD+0.3",
        vih="0.7*VDD",
        vil="0.3*VDD",
        note='pin 2, "Receive input from CAN FD transceiver" (Table 1-1). VIH 0.7 VDD min (VDD + 0.3 max), VIL '
        "0.3 VDD max (-0.3 min), leakage +/-1 uA (Table 7-1). No internal pull stated. Pin capacitance: not "
        "stated",
    ),
    PinSpec(
        "CLKO/SOF",
        OUT,
        supply="VDD",
        abs_max="VDD+0.3",
        voh="VDD-0.7",
        vol=0.6,
        iol=2e-3,
        note='pin 3, "Clock output/Start of Frame output" (Table 1-1). After POR: clock output (IOCON.SOF = 0) '
        "divided by 10 (OSC.CLKODIV = 11; Registers 3-1, 3-2), so the pin toggles at FOSC/10 until "
        "reconfigured. VOH VDD - 0.7 V min at -2 mA, VOL 0.6 V max at 2 mA (Table 7-1)",
    ),
    PinSpec(
        "INT",
        OUT,
        supply="VDD",
        abs_max="VDD+0.3",
        voh="VDD-0.7",
        vol=0.6,
        iol=2e-3,
        note='pin 4, "Interrupt output (active low)" (Table 1-1). PUSH-PULL after POR: IOCON.INTOD = 0 '
        '"Push/Pull Output"; 1 = "Open Drain Output" for all interrupt pins (Register 3-2). Kind is the '
        "POR default; use OD only if firmware sets INTOD. VOH/VOL: Table 7-1",
    ),
    PinSpec(
        "OSC2",
        ANALOG,
        supply="VDD",
        abs_max="VDD+0.3",
        note='pin 5, "External oscillator output" (Table 1-1). What to do with OSC2 when OSC1 is driven by an '
        "external clock is not stated (Figure 5-1 only draws the crystal between OSC1 and OSC2)",
    ),
    PinSpec(
        "OSC1",
        IN,
        supply="VDD",
        abs_max="VDD+0.3",
        vih="0.7*VDD",
        vil="0.3*VDD",
        note='pin 6, "External oscillator input" (Table 1-1); crystal / ceramic resonator or "External Clock '
        'Input". External digital clock: 2..40 MHz, high and low time 0.45..0.55 x TOSC, duty cycle '
        '45..55 %, rise / fall 20 ns max (design guidance) (Table 7-3). Table 7-1 lists OSC1 under "Digital '
        'Input Pins" (VIH 0.7 VDD, VIL 0.3 VDD; leakage +/-5 uA) and adds "OSC1 detection Voltage" 0.5 V '
        "peak-to-peak min; whether the 0.7 / 0.3 VDD levels are required of an external clock is not said "
        "explicitly",
    ),
    PinSpec(
        "INT1/GPIO1",
        IO,
        supply="VDD",
        abs_max="VDD+0.3",
        vih="0.7*VDD",
        vil="0.3*VDD",
        voh="VDD-0.7",
        vol=0.6,
        iol=2e-3,
        note='pin 8, "RX Interrupt output (active low)/GPIO" (Table 1-1). After POR it is a GPIO INPUT: '
        'IOCON.PM1 = 1 "Pin is used as GPIO1", TRIS1 = 1 "Input Pin" (Register 3-2). No internal pull '
        "stated. As INT1 (PM1 = 0) it is an output, push-pull unless INTOD = 1. Levels: Table 7-1",
    ),
    PinSpec(
        "INT0/GPIO0/XSTBY",
        IO,
        supply="VDD",
        abs_max="VDD+0.3",
        vih="0.7*VDD",
        vil="0.3*VDD",
        voh="VDD-0.7",
        vol=0.6,
        iol=2e-3,
        note='pin 9, "TX Interrupt output (active low)/GPIO/Transceiver Standby output" (Table 1-1). After POR '
        'it is a GPIO INPUT: IOCON.PM0 = 1, TRIS0 = 1, XSTBYEN = 0 "XSTBY control disabled" (Register 3-2). '
        "No internal pull stated. Levels: Table 7-1",
    ),
    PinSpec(
        "SCK",
        IN,
        supply="VDD",
        abs_max="VDD+0.3",
        vih="0.7*VDD",
        vil="0.3*VDD",
        note='pin 10, "SPI clock input" (Table 1-1). FSCK 17 MHz max, and "FSCK must be less than or equal to '
        '0.85*(FSYSCLK/2)" (Table 7-6 note 3; the Features page says "Up to 20 MHz SPI clock speed"). SPI '
        "modes 0,0 and 1,1. Levels: Table 7-1",
    ),
    PinSpec(
        "SDI",
        IN,
        supply="VDD",
        abs_max="VDD+0.3",
        vih="0.7*VDD",
        vil="0.3*VDD",
        note='pin 11, "SPI data input" (Table 1-1). Levels: Table 7-1',
    ),
    PinSpec(
        "SDO",
        OUT,
        supply="VDD",
        abs_max="VDD+0.3",
        voh="VDD-0.7",
        vol=0.6,
        iol=2e-3,
        note='pin 12, "SPI data output" (Table 1-1); high-Z within 2 TSCK after nCS high (Table 7-6, param 10). '
        '"In order to minimize the Sleep current, the SDO pin of the MCP2518FD device must not be left '
        'floating while the device is in Sleep mode" (section 4.0 note 2). VOH VDD - 0.7 V min at -2 mA, VOL '
        "0.6 V max at 2 mA (Table 7-1)",
    ),
    PinSpec(
        "nCS",
        IN,
        supply="VDD",
        abs_max="VDD+0.3",
        vih="0.7*VDD",
        vil="0.3*VDD",
        note='pin 13, "SPI chip select input" (Table 1-1), active low. No internal pull and no external pull '
        "requirement is stated anywhere in the data sheet. Levels: Table 7-1",
    ),
)

NOTES = """
MCP2518FD, SOIC-14 (Table 1-1): TXCAN 1, RXCAN 2, CLKO/SOF 3, INT 4, OSC2 5, OSC1 6, VSS 7, INT1/GPIO1 8,
INT0/GPIO0/XSTBY 9, SCK 10, SDI 11, SDO 12, nCS 13, VDD 14.  Board part MCP2518FDT-E/SLVAO: T = tape and reel, E =
-40 to +125 degC, SL = SOIC 14-lead, "VAO = Automotive Qualification" (Product Identification System); one set of
electrical tables for all options.

ABSOLUTE MAXIMUM (section 7.1): "VDD -0.3V to 6.0V"; "DC Voltage at all I/O w.r.t GND -0.3V to VDD + 0.3V".
  No pin is 5 V tolerant above VDD and nothing is said about driving pins with VDD = 0 V.

SUPPLY (Table 7-1, VDD = 2.7 V to 5.5 V): VDD 2.7..5.5 V; VPORH 2.65 V max "Highest voltage on VDD before device
  releases POR"; VPORL 2.2 V min; VDD rise rate 0.05 V/ms min "to ensure POR"; IDD 15 typ / 20 max mA (40 MHz SYSCLK,
  20 MHz SPI activity); sleep 15 uA typ / 60 uA max (up to +85 degC), 600 uA max (up to +150 degC); LPM 4 typ / 10 max
  uA.  Decoupling: only the 0.1uF drawn in Figure 1-2.

LOGIC LEVELS (Table 7-1): VIH 0.7 VDD min, VDD + 0.3 max; VIL -0.3 min, 0.3 VDD max (so 2.31 V / 0.99 V at VDD =
  3.3 V); input leakage OSC1 +/-5 uA, all other +/-1 uA; VOH VDD - 0.7 V min at IOH = -2 mA, VDD = 2.7 V; VOL TXCAN
  0.6 V max at 8 mA, all other 0.6 V max at 2 mA (VDD = 2.7 V).  Input hysteresis and pin capacitance: not stated.

OSC1 / CLOCK (section 5.0, Table 7-3)
  "The time reference for clock generation can be an external 40, 20 or 4 MHz crystal, ceramic resonator or external
  clock."  "It is recommended by the CAN FD community to use either a 40 or 20 MHz SYSCLK."  The PLL multiplies a
  4 MHz clock by 10.
  External digital clock (FOSC1,CLKI): 2 MHz min, 40 MHz typ, 40 MHz max; TOSC1 25 ns min; OSC1 input high and low
  time 0.45..0.55 x TOSC; duty cycle 45 / 50 / 55 % "External clock duty cycle requirement"; rise / fall 20 ns max
  (design guidance); "OSC1 detection Voltage" 0.5 V minimum peak-to-peak (Table 7-1).  Crystal / resonator
  frequencies 4, 20 or 40 MHz +/-0.5 %.  Oscillator stabilization 3 ms max from POR.
  Required logic levels of an external clock: not given separately (OSC1 is listed among the digital input pins, VIH
  0.7 VDD / VIL 0.3 VDD).  OSC2 with an external clock: not stated.

CLKO / SOF (Registers 3-1, 3-2; Table 7-2): after POR the pin outputs the clock divided by 10 (CLKODIV = 11, SOF = 0);
  CLKODIV selects divide by 1, 2, 4, 10; SOF = 1 puts the start-of-frame signal on the pin.  No register bit that
  turns the clock output off was found (only the choice clock / SOF).

INTERRUPT PINS (section 6.0, Register 3-2 IOCON, POR values)
  INTOD = 0: "Push/Pull Output" (1 = "Open Drain Output"); applies to INT, INT0 and INT1.  "All interrupt pins are
  active low."  INT is "asserted on any interrupt in the CiINT register".
  PM1 = PM0 = 1 after POR: "Pin is used as GPIO1 / GPIO0"; TRIS1 = TRIS0 = 1: "Input Pin".  So INT1/GPIO1 and
  INT0/GPIO0/XSTBY are high-impedance GPIO inputs after reset until IOCON is written; "If PMx = 0, TRISx will be
  ignored and the pin will be an output."
  XSTBYEN = 0 after POR: "XSTBY control disabled"; with XSTBYEN = 1 the INT0/GPIO0/XSTBY pin "can also be used to
  automatically control the standby pin of the transceiver".
  TXCANOD = 0 after POR: TXCAN push-pull.

SPI (section 4.0, Table 7-6): modes 0,0 and 1,1; FSCK 17 MHz max, TSCK 59 ns min, and FSCK <= 0.85 x (FSYSCLK / 2)
  (17 MHz at 40 MHz SYSCLK, 8.5 MHz at 20 MHz); the Features page says "Up to 20 MHz SPI clock speed" (the two
  numbers do not agree; 17 MHz is the specified limit).  SDO valid 20 ns max after SCK falling (50 pF); SDO high-Z
  2 TSCK max after nCS rising.  SDO must not float in Sleep mode (section 4.0 note 2).
  nCS: no pull-up requirement stated.

CAN BIT RATE (Table 7-4): nominal 0.125 / 0.5 / 1 Mbps; data 0.5 / 2 / 8 Mbps ("Tested bit rates").
"""
