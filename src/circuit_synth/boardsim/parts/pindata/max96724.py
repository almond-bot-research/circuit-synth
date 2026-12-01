"""Analog Devices MAX96724 (MAX96724/F/R quad tunneling GMSL2/1 to CSI-2 deserializer): pin data.

Source: Analog Devices 19-101575; Rev 2; 9/22 (as printed on page 1), part MAX96724GTN/VY+ (56 TQFN-SW-EP, 6 Gbps).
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

DOC = "Analog Devices 19-101575 (MAX96724/F/R), rev 2 (9/22)"

PINS = (
    # ---- supplies -------------------------------------------------------------------------------
    PinSpec(
        "VDD18",
        POWER_IN,
        op_min=1.7,
        op_max=1.9,
        abs_max=2.0,
        decap=10.02e-6,
        note="1.8 V analog supply, pins 7 and 21 (Pin Description p.22). abs max -0.3..+2.0 V (Absolute Maximum "
        'Ratings p.7); operating 1.7/1.8/1.9 V (Table 2 p.25); decoupling "2 x 0.01uF + 10uF" at EACH VDD18 '
        'pin (Table 3 p.26, marked "recommendations only"): decap is that sum per pin. Supply current max '
        "325 mA at 1.9 V (Electrical Characteristics p.11)",
    ),
    PinSpec(
        "VDDIO",
        POWER_IN,
        op_min=1.7,
        op_max=3.6,
        abs_max=3.9,
        decap=10.01e-6,
        note='"3.3V or 1.8V I/O Power Supply", pin 24. abs max -0.3..+3.9 V (p.7); operating 1.7..3.6 V, no typ '
        '(Table 2); decoupling "0.01uF + 10uF" (Table 3, recommendation only)',
    ),
    PinSpec(
        "VTERM",
        POWER_IN,
        op_min=1.14,
        op_max=1.26,
        abs_max=1.32,
        decap=10.01e-6,
        note='"1.2V CSI C/D-PHY Supply", pin 30. abs max -0.3..+1.32 V (p.7); operating 1.14/1.2/1.26 V (Table 2); '
        'decoupling "0.01uF + 10uF" (Table 3, recommendation only). Supply current max 70 mA (p.11)',
    ),
    PinSpec(
        "VDD",
        POWER_IN,
        op_min=0.95,
        op_max=1.26,
        abs_max=2.0,
        decap=10.2e-6,
        note='core supply, pins 55 and 56: "1.2/1.0V core supply. 1.2V uses an internal regulator. 1.0V will '
        'bypass the regulator." (Pin Description p.22). abs max -0.3..+2.0 V (p.7). Table 2 gives TWO '
        "windows, not one range: 0.95/1.0/1.05 V (1.0 V nominal) or 1.14/1.2/1.26 V (1.2 V nominal); "
        "op_min/op_max here are the outer envelope, 1.05..1.14 V is NOT a specified operating point. "
        'Decoupling "2 x 0.1uF + 10uF" at EACH VDD pin (Table 3, recommendation only): decap is that sum '
        "per pin. Supply current max 725 mA at 1.05 V / 700 mA at 1.26 V (p.11)",
    ),
    PinSpec(
        "CAP_VDD",
        POWER_OUT,
        abs_max=1.2,
        decap=10.2e-6,
        note='"Decoupling for VDD Core Supply", pins 8 and 20 (Pin Description p.22): output of the internal core '
        'regulator when VDD = 1.2 V. abs max -0.3..+1.2 V (p.7). "2 x 0.1uF + 10uF" at EACH CAP_VDD pin '
        '(Table 3; this row has NO "recommendation only" asterisk): decap is that sum per pin. The CAP_VDD '
        "voltage and what to do with the pins when VDD = 1.0 V are not stated",
    ),
    PinSpec("EP", GND, note='"Exposed Pad connect to ground" (Pin Description p.22)'),
    # ---- GMSL serial links ----------------------------------------------------------------------
    PinSpec(
        r"SIO[A-D][PN]",
        ANALOG,
        supply="VDD18",
        abs_max="VDD18",
        note="GMSL serial-data I/O, internal termination 50/55/60 ohm from each pin to VDD18 (Electrical "
        'Characteristics p.8). abs max: "SIO_ (Active State) (VDD18 - 1.1V) to VDD18", "SIO_ (Inactive '
        'State) -0.3V to +1.1V" (p.7; Note a defines both states in a self-contradictory way, see NOTES). '
        "The pins must be AC-coupled (link isolation capacitors, Table 3); in coax mode SIO_N is terminated "
        "with 49.9 ohm 1% (Table 3)",
    ),
    # ---- CSI-2 outputs --------------------------------------------------------------------------
    PinSpec(
        r"D[AB][0-3][PN]",
        ANALOG,
        supply="VTERM",
        abs_max="min(VTERM+0.1, 1.36)",
        note="CSI-2 D-PHY data lanes (default after power-up: port A and port B 4-lane D-PHY; alternate C-PHY "
        'trios / 2-lane ports C..F), Pin Description p.18-21. abs max -0.3V to (VTERM + 0.1V) "or 1.36V, '
        'whichever is lower" (p.7, Note b). LP transmitter Thevenin VOH 0.95/1.2/1.3 V, VOL -50..+50 mV; '
        "HS common mode 150/200/250 mV, |VOD| 140/200/270 mV (p.8-9)",
    ),
    PinSpec(
        r"CK[AB][PN]",
        ANALOG,
        supply="VTERM",
        abs_max="min(VTERM+0.1, 1.36)",
        note="CSI-2 D-PHY clock lanes of port A / port B (default enabled), Pin Description p.19-20. abs max as "
        "the data lanes (p.7, Note b)",
    ),
    PinSpec(
        r"CK[CF][PN]",
        ANALOG,
        supply="VTERM",
        abs_max="min(VTERM+0.1, 1.36)",
        note='default DISABLED ("CKCP is Disabled in 4-Lane Mode", "CKFP Output is Disabled in 4-Lane"); '
        "alternate: 2-lane port C / F clock, CKA/CKB(alt), C-PHY trio wire (Pin Description p.19-20). "
        "abs max as the data lanes (p.7, Note b). Whether a disabled lane may be left open is not stated",
    ),
    # ---- control / configuration ----------------------------------------------------------------
    PinSpec(
        "PWDNB",
        IN,
        supply="VDDIO",
        abs_max="min(VDDIO+0.3, 3.9)",
        vih="0.7*VDDIO",
        vil="0.3*VDDIO",
        pull="down:1M",
        cin=3e-12,
        note='"Active-low, Input with a 1Mohm Pulldown to Ground. Set low to enter Power-Down mode. Attach pullup '
        'resistor to VDDIO for normal operation." (Pin Description p.22). VIH 0.7 x VDDIO min, VIL 0.3 x '
        'VDDIO max, IIN 6 uA max, RPD 1 Mohm typ, CIN 3 pF typ (PWDNB INPUT, p.10). abs max "All Other '
        'Pins" -0.3V to (VDDIO + 0.3V) or 3.9 V whichever is lower (p.7, Note c). tHOLD_PWDNB 1 us (p.12)',
    ),
    PinSpec(
        "CFG0",
        IN,
        supply="VDDIO",
        abs_max="min(VDDIO+0.3, 3.9)",
        note='multi-level strap, "Latched at Power-Up (Table 7)": ratio of VDDIO from a resistor divider selects '
        "the I2C device address (Table 7 p.41, see NOTES). No VIH/VIL: analogue levels. Until latched: load "
        "other than R1/R2 >= 25 x (R1 + R2), lumped capacitance <= 10 pF, each resistor <= 100 kohm "
        '(Table 8 notes b, c). abs max "All Other Pins" (p.7, Note c)',
    ),
    PinSpec(
        "CFG1/MFP6",
        IO,
        supply="VDDIO",
        abs_max="min(VDDIO+0.3, 3.9)",
        vih="0.7*VDDIO",
        vil="0.3*VDDIO",
        voh="VDDIO-0.4",
        vol=0.4,
        iol=4e-3,
        cin=3e-12,
        note='multi-level strap CFG1 "Latched at Power-Up. See Table 8" (coax/STP, GMSL1/GMSL2, rate); "After '
        'Latching CFG1 at Power-Up, Pin is disabled and goes to Hi-Z"; alternate GPIO aggregation / GPO6 '
        "(Pin Description p.21, Table 9). Logic levels are the I/O PINS / PUSH-PULL OUTPUTS rows (p.9-10) "
        "and only apply once the pin is used as MFP6; same strap loading limits as CFG0",
    ),
    PinSpec(
        "X1/OSC",
        ANALOG,
        abs_max="min(VDDIO+0.3, 3.9)",
        cin=3e-12,
        note='"25MHz Crystal/Clock Source" (Pin Description p.22). abs max: not listed by name, falls under "All '
        'Other Pins" -0.3V to (VDDIO + 0.3V) (p.7). CIN_X1 3 pF typ (p.10). External clock (X2 unconnected): '
        "VIH 0.9 V min, VIL 0.4 V max, RIN 10 kohm typ, 25 MHz +/-200 ppm, duty 40/50/60 %, jitter 150 ps "
        "p-p max (p.11, p.17). Which supply the oscillator runs from is not stated",
    ),
    PinSpec(
        "X2",
        ANALOG,
        supply="VDD18",
        abs_max="VDD18+0.3",
        cin=1e-12,
        note='"Connect to 25MHz. OSC requires X2 to be floating." (Pin Description p.22). abs max "XRES, X2 -0.3V '
        'to (VDD18 + 0.3V)" (p.7). CIN_X2 1 pF typ, internal X2 limit resistor 1.2 kohm typ, internal '
        "feedback resistor 10 kohm typ, gm 28 mA/V typ (p.10-11)",
    ),
    PinSpec(
        "XRES",
        ANALOG,
        supply="VDD18",
        abs_max="VDD18+0.3",
        note='"Connect 402ohm 1% resistor to ground." (Pin Description p.22; Table 3: RXRES 402 ohm +/-1%). abs '
        'max "XRES, X2 -0.3V to (VDD18 + 0.3V)" (p.7)',
    ),
    # ---- I2C ------------------------------------------------------------------------------------
    PinSpec(
        "SDA",
        IO_OD,
        supply="VDDIO",
        abs_max="min(VDDIO+0.3, 3.9)",
        vih="0.7*VDDIO",
        vil="0.3*VDDIO",
        vol=0.4,
        iol=4e-3,
        pull="up:40k",
        cin=3e-12,
        note='"Open-Drain with 40kohm Pullup to VDDIO" (Pin Description p.22). OPEN-DRAIN PINS: VIH 0.7 x VDDIO '
        "min, VIL 0.3 x VDDIO max, VOL 0.4 V max at IOL = 4 mA, CIN 3 pF typ, RPU 40 kohm typ (p.10). "
        '"External pullup resistors are required on SDA and SCL." (I2C section p.24). abs max VDDIO + 0.3 V '
        "(p.7): NOT tolerant of a bus pulled above VDDIO",
    ),
    PinSpec(
        "SCL",
        IO_OD,
        supply="VDDIO",
        abs_max="min(VDDIO+0.3, 3.9)",
        vih="0.7*VDDIO",
        vil="0.3*VDDIO",
        vol=0.4,
        iol=4e-3,
        pull="up:40k",
        cin=3e-12,
        note='as SDA. The part stretches the clock: "The I2C interface uses clock stretching (holding SCL low)" '
        "(p.24), so SCL is bidirectional. fSCL up to 1000 kHz (high range), bus capacitance CB 100 pF max "
        "(I2C TIMING p.16-17)",
    ),
    PinSpec(
        "SDA1/MFP7",
        IO_OD,
        supply="VDDIO",
        abs_max="min(VDDIO+0.3, 3.9)",
        vih="0.7*VDDIO",
        vil="0.3*VDDIO",
        vol=0.4,
        iol=4e-3,
        pull="up:40k",
        cin=3e-12,
        note='default SDA1 "Open-Drain with 40kohm Pullup to VDDIO"; alternates FSYNC(ALT), VSYNC2/DE2/HSYNC2 '
        "push-pull, GPIO7 (Pin Description p.22, Table 9). Levels: OPEN-DRAIN PINS (p.10)",
    ),
    PinSpec(
        "SCL1/MFP8",
        IO_OD,
        supply="VDDIO",
        abs_max="min(VDDIO+0.3, 3.9)",
        vih="0.7*VDDIO",
        vil="0.3*VDDIO",
        vol=0.4,
        iol=4e-3,
        pull="up:40k",
        cin=3e-12,
        note='default SCL1 "Open-Drain Output with 40kohm Pullup to VDDIO"; alternates VSYNC3/DE3/HSYNC3 '
        "push-pull, GPIO8 (Pin Description p.22, Table 9). Levels: OPEN-DRAIN PINS (p.10)",
    ),
    # ---- multifunction pins ---------------------------------------------------------------------
    PinSpec(
        r"MFP[0-3]",
        IO,
        supply="VDDIO",
        abs_max="min(VDDIO+0.3, 3.9)",
        vih="0.7*VDDIO",
        vil="0.3*VDDIO",
        voh="VDDIO-0.4",
        vol=0.4,
        iol=4e-3,
        pull="down:1M",
        cin=3e-12,
        note='default after power-up DISABLED: "a high impedance state where the MFP pin receiver is disabled '
        'and the 1Mohm internal pull-down resistor enabled" (Table 9 p.42). MFP0: FSYNC output (master) or '
        "input (slave) / LMN0 / GPI0 / GPIO0; MFP1: VSYNC0/DE0/HSYNC0 / LMN1 / GPIO1; MFP2: LMN2 / GPIO2; "
        "MFP3: VSYNC1/DE1/HSYNC1 / LMN3 / GPIO3 (Pin Description p.21). I/O PINS: VIH 0.7 x VDDIO min, VIL "
        "0.3 x VDDIO max, VOH VDDIO - 0.4 V min at -4 mA, VOL 0.4 V max at 4 mA, CIN 3 pF typ, pull "
        "40 kohm or 1 Mohm typ (p.9-10). Line-fault open pin voltage 1.25 V typ (LMN0/2), 0.75 V typ "
        "(LMN1/3) (p.10)",
    ),
    PinSpec(
        "MFP4",
        OD,
        supply="VDDIO",
        abs_max="min(VDDIO+0.3, 3.9)",
        vih="0.7*VDDIO",
        vil="0.3*VDDIO",
        vol=0.4,
        iol=4e-3,
        pull="up:40k",
        cin=3e-12,
        note='default LOCK: "Open-Drain with 40kohm Pullup to VDDIO"; alternate GPIO4 (Pin Description p.21, '
        "Table 9). Levels: OPEN-DRAIN PINS (p.10)",
    ),
    PinSpec(
        "MFP5",
        OD,
        supply="VDDIO",
        abs_max="min(VDDIO+0.3, 3.9)",
        vih="0.7*VDDIO",
        vil="0.3*VDDIO",
        vol=0.4,
        iol=4e-3,
        pull="up:40k",
        cin=3e-12,
        note='default ERRB: "Open-Drain with 40kohm Pullup to VDDIO"; alternates ERRB/LOCK, GPIO5 (Pin '
        "Description p.21, Table 9). Levels: OPEN-DRAIN PINS (p.10)",
    ),
)

NOTES = """
MAX96724GTN/VY+ = MAX96724 (6 Gbps), 56 TQFN-SW-EP (Ordering Information). All quotes: 19-101575 Rev 2, 9/22.
Page numbers are the printed "Analog Devices | N" numbers.

SUPPLIES (Table 2 "Recommended Operating Conditions", p.25; MIN / TYP / MAX)
  VTERM 1.14 / 1.2 / 1.26 V      VDD18 1.7 / 1.8 / 1.9 V      VDDIO 1.7 / - / 3.6 V
  VDD   0.95 / 1.0 / 1.05 V (1.0 V nominal)   or   1.14 / 1.2 / 1.26 V (1.2 V nominal)
  Pin Description p.22: VDD = "1.2/1.0V core supply. 1.2V uses an internal regulator. 1.0V will bypass the
  regulator."  CAP_VDD (pins 8, 20) = "Decoupling for VDD Core Supply."  The regulator output voltage, its
  dropout, and the CAP_VDD connection in 1.0 V mode are not stated in this data sheet.
  Absolute maximum (p.7): VDDIO -0.3..+3.9 V; VDD18 -0.3..+2.0 V; VDD -0.3..+2.0 V; VTERM -0.3..+1.32 V;
  CAP_VDD -0.3..+1.2 V; "SIO_ (Active State) (Note a) (VDD18 - 1.1V) to VDD18"; "SIO_ (Inactive State) (Note a)
  -0.3V to +1.1V"; "DA/B_P/N, CKA/B/C/FP/N (Note b) -0.3V to (VTERM + 0.1V)"; "XRES, X2 -0.3V to (VDD18 + 0.3V)";
  "All Other Pins (Note c) -0.3V to (VDDIO + 0.3V)".  Note b: "Specified maximum voltage or 1.36V, whichever is
  lower".  Note c: "Specified maximum voltage or 3.9V, whichever is lower."  Note a as printed: "Active state means
  the device is powered-up and not power-down mode. Inactive means the device is not in power-down mode." (the second
  sentence contradicts the first; presumably "is in power-down mode" is meant - data sheet error).
  Supply current, max (p.11, GMSL2): VTERM 25..70 mA, VDD18 325 mA, VDD 600..725 mA depending on mode.

POWER SEQUENCING
  No sequence between VDD18 / VDDIO / VTERM / VDD is stated anywhere in the data sheet. "Power-Up and Link
  Start-Up" (p.42): "GMSL2 ICs are in power-down mode when the PWDNB pin is low or when any of the power supplies are
  disabled."  "The serializer and deserializer can power up in any order. After PWDNB is released and all power
  supplies have settled, each device starts its power-up sequence" (first step: "Latch CFG pin states").
  Lock time tLOCK2 45 typ / 60 max ms from power-up or PWDNB rising edge (p.12); Note 9: tRD must be < 90 ms if the
  serializer powers up before the deserializer.

DECOUPLING (Table 3 "External Component Requirements", p.26)
  VDDIO: 0.01 uF + 10 uF, "as close as possible to pin VDDIO"            (*)
  VDD18: 2 x 0.01 uF + 10 uF, "as close as possible to each VDD18 pin"   (*)
  VDD:   2 x 0.1 uF + 10 uF, at "each VDD pin"                           (*)
  VTERM: 0.01 uF + 10 uF, "as close as possible to pin VTERM"            (*)
  CAP_VDD: 2 x 0.1 uF + 10 uF, "as close as possible to each CAP_VDD pin"   (no asterisk)
  "* Power supply decoupling capacitor values are recommendations only. It is the responsibility of the board
  designer to determine what decoupling is necessary for the specific application."

CFG PINS ("CFG Latch at Power-up Pins", Figure 21, p.41-42)
  R1 from VDDIO to the pin, R2 from the pin to ground (Figure 21). "The voltage level at the CFG pins is typically
  latched 11ms after supplies reach the minimum levels required. CFG pins must not be loaded with more than 10pF at
  power-up to ensure the proper voltage level."  Resistor tolerance: 1 % (table headings "(1% TOLERANCE)" /
  "(+/-1% TOLERANCE)").

  Table 7 "CFG0 Input Map" (percentage of VDDIO MIN / TYP / MAX; R1; R2; I2CSEL; device address):
     0.0 % /  0.0 % / 11.7 %    OPEN    10k      I2C    0x4E
    16.9 % / 20.2 % / 23.6 %    80.6k   20.5k    I2C    0x5C
    28.8 % / 31.2 % / 35.5 %    68.1k   32.4k    I2C    0x9C
    40.7 % / 44.0 % / 47.4 %    56.2k   44.2k    I2C    0x9E
    "All other voltage levels are reserved or not applicable."
  I2CSEL is "I2C" for every row and for both MAX96724/F and MAX96724R: this part has no UART strap option in Table 7.
  The addresses are 8-bit write addresses (register REG0 0x00, DEV_ADDR in bits 7:1, reset value 0x4E):
  7-bit 0x27, 0x2E, 0x4E, 0x4F.
  Data sheet inconsistency: the third level is printed 31.2 % typ here and 32.1 % typ in Table 8, the fourth level
  47.4 % max here and 47.9 % max in Table 8 (68.1k/32.4k gives 32.2 %).

  Table 8 "CFG1/MFP6 Input Map" (percentage of VDDIO MIN / TYP / MAX; R1; R2; CX/STP; GMSL1/GMSL2;
  MAX96724; MAX96724F/R):
     0.0 /  0.0 / 11.7 %    OPEN     10000    COAX   GMSL2   6Gbps          3Gbps
    16.9 / 20.2 / 23.6 %    80600    20500    COAX   GMSL2   3Gbps          3Gbps
    28.8 / 32.1 / 35.5 %    68100    32400    COAX   GMSL1   HIM Disabled   HIM Disabled
    40.7 / 44.0 / 47.9 %    56200    44200    STP    GMSL2   6Gbps          3Gbps
    52.6 / 56.0 / 59.3 %    44200    56200    STP    GMSL2   3Gbps          3Gbps
    64.5 / 67.9 / 71.2 %    32400    68100    STP    GMSL1   HIM Enabled    HIM Enabled
    76.4 / 79.8 / 83.1 %    20500    80600    (CX/STP and GMSL cells are BLANK in the data sheet)  HIM Disabled  HIM Disabled
    88.3 / 100  / 100  %    10000    OPEN     COAX   GMSL1   HIM Enabled    HIM Enabled
  The cells are merged in the PDF; the row assignment above was read from the rendered page. The 76.4..83.1 % row
  is ambiguous (blank cells on the continuation page).
  Notes: "a. CFG0 or CFG1/MFP6 input voltage to exceed the maximum or minimum limits." (sic - the sentence is
  incomplete in the data sheet)  "b. Until the input voltage is latched, any load on CFG0 or CFG1/MFP6 (other than R1
  and R2) must be >= 25 x (R1 + R2). Load capacitance (including R1 and R2) must be lumped load <= 10pF."  "c. Each
  resistor in the voltage divider must be <= 100kohm."  "d. GMSL1 default BWS = 0 (24 bit)."
  There is NO strap for C-PHY / D-PHY, lane count or UART: the CSI-2 port defaults to 2 x 4-lane D-PHY (Pin
  Description "* denotes default state after power-up") and is changed by register.

XRES: "Connect 402ohm 1% resistor to ground." (Pin Description p.22); Table 3: RXRES 402 ohm +/-1 %.

CRYSTAL / REFERENCE CLOCK
  REFERENCE CLOCK REQUIREMENTS (CRYSTAL) (p.17): fXTAL 25 MHz typ; "Frequency Stability + Frequency Tolerance"
  +/-200 ppm max.  Table 3: "Crystal ... Place as close as possible to pins X1 and X2. 25MHz +/-200ppm".
  Note 10: "Production tested using ECS ECS-250-18-33Q-DS crystal."
  X1 input capacitance 3 pF typ, X2 input capacitance 1 pF typ, internal X2 limit resistor 1.2 kohm typ, internal
  feedback resistor 10 kohm typ, transconductance 28 mA/V typ (p.10-11).
  NOT STATED in this data sheet: crystal ESR maximum, crystal load capacitance, drive level, and any guidance or
  recommended value for the external load capacitors.
  External clock on X1/OSC with X2 unconnected (p.11, p.17): VIH 0.9 V min, VIL 0.4 V max, RIN 10 kohm typ, 25 MHz,
  -200..+200 ppm, duty cycle 40 / 50 / 60 %, input jitter 150 ps p-p max (sinusoidal < 1 MHz), rise / fall 5 ns typ.

PWDNB: "Active-low, Input with a 1Mohm Pulldown to Ground. Set low to enter Power-Down mode. Attach pullup resistor
  to VDDIO for normal operation."  VIH 0.7 x VDDIO min, VIL 0.3 x VDDIO max, IIN 6 uA max, tHOLD_PWDNB 1 us.
  "When in power-down mode, the device configuration is reset to the default power-up state." (p.42)

LOCK / ERRB: MFP4 = LOCK and MFP5 = ERRB by default, both "Open-Drain with 40kohm Pullup to VDDIO" (Pin Description
  p.21); VOL 0.4 V max at 4 mA.

MFP DEFAULTS (Table 9 "MFP Pin Function Map", p.42; Pin Description p.21-22)
  MFP0  Disabled*  (FSYNC / Line Fault 0 / GPI0 (GMSL1) / GPIO0)
  MFP1  Disabled*  (VS0/DE0/HS0 / CNTL0, CNTL2 (GMSL1) / Line Fault 1 / GPI1 / GPIO1)
  MFP2  Disabled*  (CNTL1, CNTL3 (GMSL1) / Line Fault 2 / GPI2 / GPIO2)
  MFP3  Disabled*  (VS1/DE1/HS1 / CNTL4 (GMSL1) / Line Fault 3 / GPI3 / GPIO3)
  MFP4  LOCK       (GPIO4)
  MFP5  ERRB       (ERRB/LOCK, GPIO5)
  MFP6  CFG1 (startup only), then disabled / Hi-Z (GPIO aggregation, GPO6)
  MFP7  SDA1       (FSYNC (alternate), VS2/DE2/HS2, GPIO7)
  MFP8  SCL1       (VS3/DE3/HS3, GPIO8)
  "*Disabled represents a high impedance state where the MFP pin receiver is disabled and the 1Mohm internal
  pull-down resistor enabled."

I2C (p.10, p.16-17, p.24): thresholds relative to VDDIO: VIH 0.7 x VDDIO min, VIL 0.3 x VDDIO max; VOL 0.4 V max
  at 4 mA; internal 40 kohm pull-up to VDDIO; "External pullup resistors are required on SDA and SCL."; fSCL
  9.6..100 kHz / 100..400 kHz / 400..1000 kHz depending on the programmed range; CB 100 pF max; the part stretches SCL ("The host I2C master and peripheral I2C slave must support clock
  stretching by the GMSL2 device.").

LINK COMPONENTS (Table 3, p.26)
  Link isolation capacitors CLINK, "Place in close proximity to the SIO pins.": two rows, 0.1 uF and 0.22 uF, BOTH
  printed with the same condition "GMSL2, GMSL1 - HIM Enabled" (data sheet typo; which value belongs to GMSL1 with
  HIM disabled cannot be told from this document; 0.1 uF is the first row).
  Termination for coax mode RTERM 49.9 ohm +/-1 %, "Place near associated SIO_N pin."  The capacitor in series with
  it on SIO_N is not given a separate value (the link isolation capacitor value applies by implication).
  "Power-over-Coax (PoC): Contact the factory, PoC cannot be used with line-fault."  No PoC filter values are given.
  "Line Fault: Refer to GMSL User Guide for proper line-fault setup."  No line-fault resistor values are given;
  the only line-fault numbers are the open-pin voltages 1.25 V typ (LMN0, LMN2) and 0.75 V typ (LMN1, LMN3), p.10.
  ESD (Table 4): SIO_ +/-8 kV HBM, +/-6 kV ISO 10605 contact (coax), +/-4 kV contact (STP).
"""
