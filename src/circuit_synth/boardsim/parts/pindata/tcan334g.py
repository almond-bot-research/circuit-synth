"""Texas Instruments TCAN334G (3.3 V CAN FD transceiver with shutdown and standby, DCN SOT-23-8): pin data.

Source: Texas Instruments SLLSEQ7F - December 2015 - Revised May 2025 (TCAN330, TCAN332, TCAN334, TCAN337 and G versions).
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

DOC = "Texas Instruments SLLSEQ7F (TCAN33x / TCAN33xG), rev F (May 2025)"

PINS = (
    PinSpec(
        "VCC",
        POWER_IN,
        op_min=3.0,
        op_max=3.6,
        abs_max=5.0,
        decap=100e-9,
        note='pin 3, "3.3-V supply voltage" (Table 4-1). abs max -0.3..5 V (section 5.1). Recommended 3..3.6 V '
        "(section 5.3). Undervoltage: rising 2.2 typ / 2.6 max V, falling 1.65 / 2 / 2.5 V, hysteresis "
        '200 mV typ (section 5.5). decap: "each supply should be decoupled with a 100nF ceramic capacitor '
        'located as close to the VCC supply pins as possible" (section 7.4). Supply current: dominant '
        "55 mA max (60 ohm), 60 mA max (50 ohm), 180 mA max dominant with bus fault (CANH = -12 V)",
    ),
    PinSpec("GND", GND, note='pin 2, "Ground connection" (Table 4-1)'),
    PinSpec(
        "TXD",
        IN,
        supply="VCC",
        abs_max=5.0,
        vih=2.0,
        vil=0.8,
        tolerant_off=True,
        cin=2.5e-12,
        note='pin 1, "CAN transmit data input (LOW for dominant and HIGH for recessive bus states), integrated '
        'pull up" (Table 4-1). Pull-up VALUE not stated (Table 6-2: "Weakly biases TXD toward recessive"; '
        'IIL -4 uA min at TXD = 0 V, VCC = 3.6 V), so `pull` is left empty; "The internal bias should not '
        'be relied on by design" (section 6.3.6). VIH 2 V min, VIL 0.8 V max, input capacitance 2.5 pF typ '
        '(section 5.5); "TTL threshold levels" (section 6.3.9). abs max logic input -0.3..5 V (section '
        '5.1). tolerant_off: "Unpowered leakage current" -2..2.5 uA at TXD = 3.6 V, VCC = 0 V (section '
        '5.5), "Logic pins also have low leakage currents when the device is unpowered" (section 6.3.4). '
        "Dominant time-out 1.2 / 2.6 / 3.8 ms (section 5.6)",
    ),
    PinSpec(
        "RXD",
        OUT,
        supply="VCC",
        abs_max=5.0,
        voh="0.8*VCC",
        vol=0.4,
        iol=2e-3,
        tolerant_off=True,
        note='pin 4, "CAN receive data output (LOW for dominant and HIGH for recessive bus states), tri-state" '
        "(Table 4-1): a push-pull output that goes high impedance during VCC undervoltage and when "
        "unpowered (Table 6-1). VOH 0.8 x VCC min at -2 mA, VOL 0.4 V max (0.2 typ) at 2 mA (section 5.5); "
        "recommended logic output current +/-2 mA (section 5.3), abs max 8 mA and -0.3..5 V (section 5.1). "
        "Unpowered leakage +/-1 uA at RXD = 3.6 V, VCC = 0 V. High in shutdown; high until a wake-up "
        "pattern in standby (Tables 6-4, 6-5)",
    ),
    PinSpec(
        "SHDN",
        IN,
        supply="VCC",
        abs_max=5.0,
        vih=2.0,
        vil=0.8,
        tolerant_off=True,
        note='pin 5 on TCAN334 / TCAN334G: "Drive high for shutdown mode. Internal pull-down." (Table 4-1, '
        'Device Options table). HIGH = "Lowest Current", driver and receiver off, RXD high; LOW / NC = '
        "normal mode (Table 6-5). Pull-down VALUE not stated (IIH 10 uA max at 3.6 V), so `pull` is left "
        "empty. VIH 2 V min, VIL 0.8 V max; unpowered leakage -3..5 uA at 3.6 V, VCC = 0 V (section 5.5). "
        "abs max -0.3..5 V (section 5.1). Pin capacitance not stated",
    ),
    PinSpec(
        "STB",
        IN,
        supply="VCC",
        abs_max=5.0,
        vih=2.0,
        vil=0.8,
        tolerant_off=True,
        note='pin 8 on TCAN334 / TCAN334G: "Drive high for low power standby mode, integrated pull down" '
        "(Table 4-1, Device Options table). HIGH = standby (driver off, low-power receiver and bus monitor "
        "on, RXD high until a wake-up pattern); LOW / NC = normal mode (Table 6-4). Pull-down VALUE not "
        "stated, so `pull` is left empty. Levels and leakage as SHDN (section 5.5)",
    ),
    PinSpec(
        "CAN[HL]",
        ANALOG,
        supply="VCC",
        abs_max=14.0,
        abs_min=-14.0,
        tolerant_off=True,
        cin=20e-12,
        note='pins 7 (CANH, "High level CAN bus line") and 6 (CANL, "Low level CAN bus line") (Table 4-1). abs '
        'max "Voltage at any bus terminal (CANH or CANL)" -14..14 V (section 5.1); "Bus pin fault '
        'protection of +/-14V" (Features). Common mode range -12..12 V; input capacitance to ground 20 pF '
        "max, differential 10 pF max; input resistance 15..40 kohm, differential 30..80 kohm; short-circuit "
        'current +/-200 mA max dominant, +/-5 mA recessive (-12 V to 12 V) (section 5.5). Unpowered: "High '
        'Impedance (no load)" (Table 6-1), leakage 12 uA max at CANH = CANL = 3.3 V. ESD +/-25 kV HBM, '
        "+/-12 kV IEC 61000-4-2 contact (section 5.2)",
    ),
)

NOTES = """
TCAN334G, DCN (SOT-23, 8 pins).  Pins (Table 4-1, column TCAN334): TXD 1, GND 2, VCC 3, RXD 4, SHDN 5, CANL 6,
CANH 7, STB 8.  The board part is TCAN334GDCNT (small reel); the data-sheet text file is named after TCAN334GDCNR.

VARIANT (Device Options table):  TCAN334G: pin 5 = SHDN, pin 8 = STB, 5 Mbps, "Shutdown and standby with wake".
  (TCAN330/G: SHDN + S; TCAN332/G: NC + NC; TCAN337/G: FAULT + S; non-G parts 1 Mbps.)
  SHDN (Table 6-5): HIGH -> "Lowest Current", driver disabled, receiver disabled, RXD high (recessive); LOW / NC ->
  normal mode.
  STB (Table 6-4): HIGH -> "Ultra Low Current Standby Mode", driver disabled, "Low Power Receiver and Bus Monitor
  Enabled", RXD "High (Recessive) until WUP, then filtered mirrors of Bus State"; LOW / NC -> normal mode.
  Mode change time 5 typ / 10 max us (section 5.6).

SUPPLY: VCC 3 V to 3.6 V recommended (section 5.3); abs max -0.3..5 V (section 5.1).  Undervoltage detection:
  rising 2.2 typ / 2.6 max V; falling 1.65 min / 2 typ / 2.5 max V; hysteresis 200 mV typ; re-enable time after UV
  1000 us max.  In undervoltage the bus is "Common mode bias to GND" and RXD is high impedance (Table 6-1).
  ICC: dominant 55 mA max (RL = 60 ohm), 60 mA max (50 ohm), 180 mA max dominant with bus fault (CANH = -12 V);
  recessive 3.5 mA max; standby 15 uA max (TA < 85 degC) / 20 uA max; shutdown 1 uA max (TA < 85 degC) / 2.5 uA max.
  BYPASS (section 7.4): "each supply should be decoupled with a 100nF ceramic capacitor located as close to the VCC
  supply pins as possible".

INTERNAL PULLS (Table 4-1, Table 6-2): TXD pull-up ("Weakly biases TXD toward recessive to prevent bus blockage or
  TXD DTO triggering"); STB pull-down and SHDN pull-down ("Weakly biases ... towards normal mode").  Resistor values
  are NOT given; only leakage currents: TXD IIH -2.5..3 uA, IIL -4..0 uA; STB / SHDN IIH -3..10 uA, IIL -4..1 uA
  (VCC = 3.6 V).  "The internal bias should not be relied on by design, especially in noisy environments, but should
  be considered a fall back protection."  With an open-drain driver on TXD "an external pullup resistor between 1kohm
  and 10kohm must be used" (section 7.5.1).

TXD / RXD LEVELS (section 5.5, section 6.3.9): "The digital logic input and output levels for these devices have TTL
  threshold levels."  TXD, STB, SHDN: VIH 2 V min, VIL 0.8 V max (fixed values, not ratios of VCC).  RXD: VOH
  0.8 x VCC min at IO = -2 mA; VOL 0.2 typ / 0.4 max V at IO = 2 mA.  Absolute maximum of logic inputs and outputs
  -0.3..5 V, not tied to VCC (section 5.1); logic output current 8 mA abs max, +/-2 mA recommended.

RXD OUTPUT TYPE: push-pull CMOS output described as "tri-state" (Table 4-1): high impedance when VCC is below the
  undervoltage threshold or absent (Table 6-1).  It is not open drain (the only open-drain pin of the family is
  FAULT on the TCAN337).

UNPOWERED BEHAVIOUR (section 6.3.4): the device is designed to be an ideal passive or no load to the CAN bus if it
  is unpowered; "Logic pins also have low leakage currents when the device is unpowered, so the device does not load
  other circuits which may remain powered."  Leakage with VCC = 0 V: TXD -2..2.5 uA at 3.6 V; RXD
  +/-1 uA at 3.6 V; STB / SHDN -3..5 uA at 3.6 V; bus 6 uA max (TA < 85 degC) / 12 uA max at CANH = CANL = 3.3 V.

TXD DOMINANT TIME-OUT (section 5.6, section 6.3.1): tTXD_DTO 1.2 min / 2.6 typ / 3.8 max ms; "The DTO circuit
  disables the CAN bus driver if no rising edge is seen before the timeout period expires"; re-enabled by a recessive
  level on TXD; "Minimum Bit Rate = 11 / tTXD_DTO = 11 bits / 1.2 ms = 9.2kbps".
  RXD dominant time-out tRXD_DTO 1.6 / 3 / 5 ms (minimum bit rate 6.9 kbps).

BUS PINS
  Absolute maximum (section 5.1): "Voltage at any bus terminal (CANH or CANL)" -14 V to 14 V.  Features: "Bus pin
  fault protection of +/-14V", "Wide common mode range of operation +/-12V".  This is far below a 24 V supply: a
  short of CANH or CANL to a 24 V rail exceeds the rating.
  Driver: VOD(D) 1.6..3 V (50 ohm <= RL <= 65 ohm), 1.5..3 V (45 ohm <= RL < 50 ohm); CANH dominant 2.45 V..VCC,
  CANL dominant 0.5..1.25 V (60 ohm); recessive bus output 1.85 V typ (no load); short-circuit current -200 mA min (CANH = -12 V) / 200 mA max (CANL = 12 V)
  dominant, +/-5 mA recessive.  Receiver: threshold 500..900 mV, hysteresis 120 mV typ, common mode -12..12 V
  (normal and silent modes); standby threshold 400..1150 mV (-2 V < VCM < 7 V), 400..1350 mV (-12 V < VCM < 12 V).
  RIN 15..40 kohm, RID 30..80 kohm, CI 20 pF max, CID 10 pF max.
  ESD: +/-25 kV HBM and +/-12 kV IEC 61000-4-2 contact on CANH / CANL; +/-4 kV HBM other pins; +/-1.5 kV CDM.

TERMINATION (sections 7.2.1.1, 7.2.2): "Resistors equal to the characteristic impedance of the line should be used to
  terminate both ends of the cable"; "Termination is typically a 120ohm resistor at each end of the bus"; split
  termination = "two 60ohm resistors with a capacitor in the middle of these resistors to ground" (capacitor value not
  given in the text).  "The termination may be on the cable or in a node, but if nodes may be removed from the bus
  the termination must be carefully placed so that it is not removed from the bus."  "Care should be taken in the
  power ratings of the termination resistors used. Typically the worst case condition would be if the system power
  supply was shorted across the termination resistance to ground."

DATA RATE: "Data rates up to 5Mbps (TCAN33xG devices)"; loop delay 100 typ / 135 max ns (60 ohm, 100 pF); 2 Mbps and
  5 Mbps bit-symmetry parameters specified for the G devices (section 5.6).  Minimum 9.2 kbps (TXD DTO).
"""
