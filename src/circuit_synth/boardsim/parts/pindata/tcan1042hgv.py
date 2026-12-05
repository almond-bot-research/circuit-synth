"""Texas Instruments TCAN1042HGV-Q1 (5 V CAN FD transceiver, +/-70 V bus pins, VIO level shifting, standby; VSON-8 / SOIC-8): pin data.

Source: Texas Instruments SLLSES9D - February 2016 - Revised October 2021 (TCAN1042-Q1, TCAN1042V-Q1,
TCAN1042H-Q1, TCAN1042HV-Q1, TCAN1042G-Q1, TCAN1042GV-Q1, TCAN1042HG-Q1, TCAN1042HGV-Q1), fetched from
https://www.ti.com/lit/ds/symlink/tcan1042hgv-q1.pdf.

The data sheet covers eight devices. This file is the two with the "H" and the "V" suffix: +/-70 V on the
bus pins and a VIO pin (5) that sets the logic levels. The rows quoted are those for 'Devices with the "V"
suffix' and 'Devices with the "H" suffix' wherever a table has both.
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

DOC = "Texas Instruments SLLSES9D (TCAN1042-Q1 family), rev D (October 2021)"

PINS = (
    PinSpec(
        "VCC",
        POWER_IN,
        op_min=4.5,
        op_max=5.5,
        abs_max=7.0,
        decap=100e-9,
        note='pin 3, "Transceiver 5-V supply voltage" (Table 6-1). abs max -0.3..7 V (section 7.1). Recommended '
        "4.5..5.5 V (section 7.4). Undervoltage: rising 4.2 typ / 4.4 max V, falling 3.8 / 4.0 / 4.25 V, hysteresis "
        "200 mV typ (section 7.7). Supply current (section 7.7): dominant 40 typ / 70 max mA (RL = 60 ohm), 45 / 80 mA "
        "(50 ohm), 110 mA max dominant with a bus fault (CANH = -12 V); recessive 1.5 typ / 2.5 max mA; standby 0.5 "
        'typ / 5 max uA ("V" devices: "VCC not needed in Standby mode"). decap: "a bypass capacitor, typically '
        '0.1 uF, should be placed as close to the device VCC and VIO supply terminals", with "a bulk capacitance, '
        'typically 4.7 uF" near the supply output (section 11)',
    ),
    PinSpec(
        "VIO",
        POWER_IN,
        op_min=3.0,
        op_max=5.5,
        abs_max=7.0,
        decap=100e-9,
        note='pin 5, "Transceiver I/O level shifting supply voltage (Devices with "V" suffix only)" (Table 6-1). abs '
        'max -0.3..7 V (section 7.1). Recommended 3..5.5 V, "I/O Level-Shifting Voltage Range" (section 7.4). '
        "Undervoltage detection 1.3 min / 2.75 max V, hysteresis 80 mV typ (section 7.7). Supply current (section "
        "7.7): normal mode 90 typ / 300 max uA (RXD floating, TXD = STB = 0 or 5.5 V); standby 12 typ / 17 max uA. "
        'decap: section 11 as VCC; "bypass capacitors should be placed as close to the pin as possible" (section 12.1, '
        "Terminal 5)",
    ),
    PinSpec(
        "GND|EP",
        GND,
        note='pin 2, "Ground connection"; "For DRB (VSON) package options, the thermal pad may be connected to GND in '
        'order to optimize the thermal characteristics of the package" (Table 6-1 and its note 1)',
    ),
    PinSpec(
        "TXD",
        IN,
        supply="VIO",
        abs_max="min(VIO+0.3, 7.0)",
        vih="0.7*VIO",
        vil="0.3*VIO",
        pull="up:55k",
        tolerant_off=True,
        cin=5e-12,
        note='pin 1, "CAN transmit data input (LOW for dominant and HIGH for recessive bus states)" (Table 6-1). VIH '
        '0.7 x VIO min, VIL 0.3 x VIO max ("V" devices); input capacitance 5 pF typ (section 7.7). abs max "Logic '
        'input terminal voltage range (TXD, STB)" -0.3 V to "7 and VI <= VIO + 0.3" (section 7.1). Pull-up: "The TXD '
        'terminal is pulled up to VCC or VIO to force a recessive input level if the terminal floats" (section 9.3.5); '
        '"the internal pull ups on TXD and STB are pulled up to VIO" (section 9.3.7.2). No resistance is stated, only '
        "the input current at TXD = 0 V with VCC = VIO = 5.5 V: -100 min / -25 typ / -7 max uA (section 7.7). `pull` "
        "is 5.5 V / 100 uA = 55 kohm, the strongest pull-up the table allows (220 kohm typical, 786 kohm weakest): "
        "the value that asks most of anything that has to pull the pin low. IIH -2.5..1 uA at 5.5 V. tolerant_off: "
        '"Unpowered leakage current" -1..1 uA at TXD = 5.5 V, VCC = VIO = 0 V (section 7.7); "The logic terminals '
        'also have extremely low leakage currents when the device is unpowered" (section 9.3.4). Dominant time-out '
        "1.2 min / 3.8 max ms (section 7.8). With an open-drain host a pull-up resistor (R1 of the layout "
        'example) "is mandatory to ensure the bit timing into the device is met" (section 12.1)',
    ),
    PinSpec(
        "RXD",
        OUT,
        supply="VIO",
        abs_max="min(VIO+0.3, 7.0)",
        voh="0.8*VIO",
        vol="0.2*VIO",
        iol=2e-3,
        tolerant_off=True,
        note='pin 4, "CAN receive data output (LOW for dominant and HIGH for recessive bus states)" (Table 6-1): a '
        "push-pull output between VIO and ground. VOH 0.8 x VIO min at IO = -2 mA, VOL 0.2 x VIO max at IO = +2 mA "
        '("V" devices, section 7.7); recommended output current -2 mA / +2 mA (section 7.4), abs max +/-8 mA and '
        '-0.3 V to "7 and VI <= VIO + 0.3" (section 7.1). Unpowered leakage -1..1 uA at RXD = 5.5 V, VCC = VIO = '
        "0 V (section 7.7). High impedance while VIO is under its undervoltage threshold; high (recessive) with VCC "
        "under its threshold and STB low (Table 9-2). High in standby until a wake-up pattern (Table 9-3)",
    ),
    PinSpec(
        "STB",
        IN,
        supply="VIO",
        abs_max="min(VIO+0.3, 7.0)",
        vih="0.7*VIO",
        vil="0.3*VIO",
        pull="up:275k",
        tolerant_off=True,
        note='pin 8, "Standby Mode control input (active high)" (Table 6-1). LOW = normal mode, HIGH = standby '
        "(driver off, low-power bus monitor on, RXD high until a wake-up pattern) (Table 9-3). VIH 0.7 x VIO min, VIL "
        '0.3 x VIO max ("V" devices, section 7.7). Pull-up: "The STB terminal is also pulled up to force the device '
        'into low power Standby mode if the terminal floats" (section 9.3.5), to VIO (section 9.3.7.2): an open STB '
        "pin is standby, not normal mode. No resistance is stated, only the input current at STB = 0 V with VCC = VIO "
        '= 5.5 V: -20 min / -2 max uA (the typical column prints "0", outside its own limits) (section 7.7). `pull` '
        "is 5.5 V / 20 uA = 275 kohm, the strongest the table allows (2.75 Mohm weakest): what a pull-down resistor "
        'to ground has to win against ("R5 could be used for the pull down resistor to GND", section 12.1). IIH '
        "-2..2 uA at 5.5 V. Unpowered leakage -1..1 uA at STB = 5.5 V, VCC = VIO = 0 V. abs max as TXD (section "
        "7.1). Mode change time 9 typ / 45 max us (section 7.8). Pin capacitance not stated",
    ),
    PinSpec(
        "CAN[HL]",
        ANALOG,
        supply="VCC",
        abs_max=70.0,
        abs_min=-70.0,
        tolerant_off=True,
        cin=30e-12,
        note='pins 7 (CANH, "High level CAN bus input/output line") and 6 (CANL, "Low level CAN bus input/output '
        'line") (Table 6-1). abs max "CAN Bus I/O voltage range (CANH, CANL)" -70..70 V and "Max differential '
        'voltage between CANH and CANL" -70..70 V for devices with the "H" suffix (section 7.1; +/-58 V without it). '
        "Receiver common mode -30..30 V in normal mode; thresholds 500 mV min / 900 mV max (-20 V..20 V), 400 / "
        "1000 mV (-30 V..30 V), hysteresis 120 mV typ; input capacitance to ground 24 typ / 30 max pF, differential "
        "12 / 15 pF; input resistance 15..40 kohm, differential 30..80 kohm (section 7.7). Driver: CANH dominant "
        "2.75..4.5 V, CANL dominant 0.5..2.25 V, recessive 2 / 0.5 x VCC / 3 V; short-circuit current -100 mA min "
        '(CANH) / 100 mA max (CANL) dominant, +/-5 mA recessive (-27 V..32 V) (section 7.7). Unpowered: "ideal '
        'passive or no load to the CAN bus" (section 9.3.4), leakage 4.8 uA max at CANH = CANL = 5 V, VCC = VIO = '
        "0 V. ESD +/-16 kV HBM on CANH / CANL, +/-6 kV other pins (section 7.2)",
    ),
)

# Units: V, A, F, s. Tuples are (min, typ, max); None where the data sheet has no entry. Section 7.7 unless noted;
# typical values at 25 C, VCC = VIO = 5 V, RL = 60 ohm; limits over TA = -55..125 C.
RATINGS = {
    "vcc": (4.5, None, 5.5),  # section 7.4
    "vio": (3.0, None, 5.5),  # section 7.4
    "vcc_abs_max": 7.0,  # section 7.1
    "vio_abs_max": 7.0,
    "vbus_abs_max": 70.0,  # +/-, devices with the "H" suffix
    "vdiff_abs_max": 70.0,  # +/-, CANH to CANL
    "io_rxd_abs_max": 8e-3,  # +/-
    "icc_dominant": (None, 40e-3, 70e-3),  # normal mode, TXD = 0 V, RL = 60 ohm
    "icc_dominant_50ohm": (None, 45e-3, 80e-3),  # RL = 50 ohm
    "icc_dominant_fault": (None, None, 110e-3),  # CANH = -12 V, RL open
    "icc_recessive": (
        None,
        1.5e-3,
        2.5e-3,
    ),  # normal mode, TXD = VCC or VIO, RL = 50 ohm
    "icc_standby": (None, 0.5e-6, 5e-6),  # "V" devices, STB = VIO
    "iio_normal": (None, 90e-6, 300e-6),  # RXD floating, TXD = STB = 0 or 5.5 V
    "iio_standby": (None, 12e-6, 17e-6),  # RXD floating, TXD = STB = VIO
    "uv_vcc_rising": (None, 4.2, 4.4),
    "uv_vcc_falling": (3.8, 4.0, 4.25),
    "uv_vio": (1.3, None, 2.75),
    "vih_ratio": 0.7,  # x VIO, TXD and STB
    "vil_ratio": 0.3,
    "voh_ratio": 0.8,  # x VIO at IO = -2 mA
    "vol_ratio": 0.2,  # x VIO at IO = +2 mA
    "io_rxd": 2e-3,  # section 7.4, +/-
    "iil_txd": (-100e-6, -25e-6, -7e-6),  # TXD = 0 V, VCC = VIO = 5.5 V
    "iil_stb": (
        -20e-6,
        None,
        -2e-6,
    ),  # STB = 0 V, VCC = VIO = 5.5 V; the typical column prints 0
    "ilkg_off": (-1e-6, 0.0, 1e-6),  # TXD, STB, RXD at 5.5 V with VCC = VIO = 0 V
    "ci_txd": 5e-12,
    "vcm": (-30.0, None, 30.0),  # receiver common mode, normal mode
    "vit": (0.5, None, 0.9),  # receiver thresholds for -20 V <= VCM <= 20 V
    "vit_30v": (0.4, None, 1.0),  # for -30 V <= VCM <= 30 V
    "vit_standby": (0.4, None, 1.15),
    "ci_bus": (None, 24e-12, 30e-12),
    "cid_bus": (None, 12e-12, 15e-12),
    "rin": (15e3, None, 40e3),
    "rid": (30e3, None, 80e3),
    "ios_dominant": (-100e-3, None, 100e-3),
    "ilkg_bus_off": (None, None, 4.8e-6),  # CANH = CANL = 5 V, VCC = VIO = 0 V
    "t_txd_dto": (1.2e-3, None, 3.8e-3),  # section 7.8
    "t_mode": (None, 9e-6, 45e-6),  # section 7.8
    "source": {
        "document": DOC,
        "url": "https://www.ti.com/lit/ds/symlink/tcan1042hgv-q1.pdf",
        "limits": "section 7.1 Absolute Maximum Ratings, section 7.4 Recommended Operating Conditions",
        "electrical": "section 7.7 Electrical Characteristics, section 7.8 Switching Characteristics",
    },
}

NOTES = """
TCAN1042HGV-Q1, DRB (VSON, 8 pins and thermal pad) or D (SOIC-8).  Pins (Table 6-1, column "(V), (GV), (HV),
(HGV)"; Figure 6-4): TXD 1, GND 2, VCC 3, RXD 4, VIO 5, CANL 6, CANH 7, STB 8.  The board part is
TCAN1042HGVDRBRQ1.

VARIANT (section 5, Device Comparison Table):  TCAN1042HGV-Q1: +/-70 V bus fault protection, 5 Mbps flexible data
  rate, "3-V level shifter integrated", pin 8 "Low Power Standby Mode with Remote Wake".  TCAN1042HV-Q1 is the
  same without the 5 Mbps rating; its pin data is the same.  Not this file: the devices without "H" (+/-58 V on
  the bus pins) and those without "V" (pin 5 not connected, logic levels 2 V / 0.8 V from VCC).

SUPPLIES (sections 7.1, 7.4, 7.7, 11)
  VCC 4.5 V to 5.5 V recommended, 7 V absolute maximum.  VIO 3 V to 5.5 V recommended, 7 V absolute maximum: a
  1.8 V host is outside the data sheet (the level shifter is called "3-V" in section 5).
  ICC: dominant 40 typ / 70 max mA (RL = 60 ohm), 45 / 80 mA (50 ohm), 110 mA max dominant with a bus fault (CANH =
  -12 V); recessive 1.5 typ / 2.5 max mA; standby 0.5 typ / 5 max uA.  IIO: 90 typ / 300 max uA in normal mode, 12 /
  17 uA in standby.  Average power at 500 kbps and 25 % dominant: 52 mW (section 7.6).
  Undervoltage (Table 9-2): VCC below UVVCC with VIO present and STB low: "Protected Mode", bus high impedance, RXD
  high; with STB high: standby.  VIO below UVVIO: protected, bus and RXD high impedance.  UVVCC rising 4.2 typ /
  4.4 max V, falling 3.8 / 4.0 / 4.25 V; UVVIO 1.3..2.75 V.  "the device typically resumes normal operation within
  50 us" after an undervoltage (section 9.3.3).
  BYPASS (section 11): "A bulk capacitance, typically 4.7 uF, should be placed near the CAN transceiver's main VCC
  supply output, and in addition a bypass capacitor, typically 0.1 uF, should be placed as close to the device VCC
  and VIO supply terminals."

LOGIC PINS (sections 7.1, 7.7, 9.3.5, 9.3.7.2)
  TXD, STB: VIH 0.7 x VIO, VIL 0.3 x VIO.  RXD: VOH 0.8 x VIO min at -2 mA, VOL 0.2 x VIO max at +2 mA, push-pull.
  Absolute maximum of all three: -0.3 V to "7 and VI <= VIO + 0.3" V.  The same table rates them at 5.5 V with VCC
  = VIO = 0 V for leakage (+/-1 uA), and section 9.3.4 says the logic terminals do not load circuits that stay
  powered: the pins are taken as safe to drive while the part is unpowered, and held to VIO + 0.3 V while it is not.
  INTERNAL PULLS: TXD and STB are pulled up to VIO.  Resistor values are NOT given; the input currents at 0 V with
  5.5 V supplies are TXD -100 / -25 / -7 uA and STB -20 / (0) / -2 uA.  `pull` takes the largest current of each as
  a resistance: 55 kohm and 275 kohm.  An open STB pin is standby: the driver is off.  For normal mode STB has to
  be held low; a resistor to ground has to carry up to 20 uA below 0.3 x VIO (under 49.5 kohm at VIO = 3.3 V).

BUS PINS (sections 7.1, 7.2, 7.7)
  Absolute maximum -70 V to 70 V on CANH and CANL and between them ("H" devices).  Receiver common mode -30 V to
  30 V in normal mode; in standby -12 V to 12 V with VIO from 4.5 V, -2 V to 7 V with VIO from 3 V to 4.5 V.
  Thresholds 500..900 mV (400..1000 mV over the full common mode range), hysteresis 120 mV typ; standby 400..1150
  mV.  Driver: VOD dominant 1.5..3 V (50 ohm <= RL <= 65 ohm), 1.4..3 V (45 ohm <= RL < 50 ohm); recessive bus
  output 0.5 x VCC.  RIN 15..40 kohm, RID 30..80 kohm, CI 24 typ / 30 max pF, CID 12 / 15 pF.  ESD +/-16 kV HBM on
  the bus pins.

TERMINATION (section 10.2.2.1): "Resistors equal to the characteristic impedance of the line should be used to
  terminate both ends of the cable"; "Termination may be a single 120-ohm resistor at the end of the bus, either on
  the cable or in a terminating node"; split termination (two resistors with a capacitor from their centre to
  ground, Figure 10-2) "improves the electromagnetic emissions behavior of the network".

TIMING (section 7.8): loop delay 100 typ / 160 max ns (RL = 60 ohm, CL = 100 pF); mode change 9 typ / 45 max us;
  TXD dominant time-out 1.2..3.8 ms, which sets a lowest data rate ("Minimum Data Rate = 11 / tTXD_DTO", section
  9.3.1: 9.2 kbps); wake-up filter 0.5..1.8 us.  5 Mbps for the "G" devices.
"""
