"""Texas Instruments TPS56C215: pin data.

Source: Texas Instruments SLVSD05H, "TPS56C215 3.8V to 17V Input, 12A, Synchronous, Step-Down
SWIFT Converter", March 2016, revised June 2025 (text file TPS56C215.txt).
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

DOC = "Texas Instruments SLVSD05H (TPS56C215), rev H, June 2025"

PINS = (
    PinSpec(
        "BOOT",
        ANALOG,
        abs_max=25.5,
        note="supply of the high-side gate drive; bootstrap capacitor between BOOT and SW (Table 4-1). "
        "Abs max BOOT -0.3 V .. 25.5 V, BOOT - SW -0.3 V .. 6.5 V (7.5 V for 10 ns) (5.1); "
        "recommended BOOT <= 23.5 V (5.3). Capacitor value is not stated in the text; the "
        "application schematic Figure 7-1 shows 0.1 uF",
    ),
    PinSpec(
        "VIN",
        POWER_IN,
        op_min=3.8,
        op_max=17,
        abs_max=20,
        decap=40e-6,
        decap_rail=True,
        note="abs max 20 V (5.1); operating 3.8 V .. 17 V (5.3). 40 uF of X5R/X7R input decoupling "
        "recommended on the input voltage pin (7.2.2.2.5): one figure for the input, not one per VIN pad "
        "(the application circuit, Figure 7-1, has 4 x 22 uF and 2 x 0.1 uF for both pads); connect between "
        "VIN and PGND (Table 4-1). Also VIN - SW <= 22 V (25 V for 10 ns)",
    ),
    PinSpec(
        "PGND", GND, note="power ground; connect to AGND with a short trace (Table 4-1)"
    ),
    PinSpec(
        "SW",
        POWER_OUT,
        supply="VIN",
        abs_max=19,
        abs_min=-2,
        note="switch node, connect to the inductor; the regulated rail is after the inductor. Abs max "
        "-2 V .. 19 V, -5 V .. 25 V for 10 ns transients (5.1); recommended -1.8 V .. 17 V (5.3). "
        "A 500 ohm discharge switch pulls the output low through SW when disabled or in fault (6.3.12)",
    ),
    PinSpec(
        "AGND",
        GND,
        note="ground of the internal analog circuitry; connect to the PGND plane with a short trace",
    ),
    PinSpec(
        "FB",
        ANALOG,
        abs_max=6.5,
        note="feedback input, centre tap of the divider between the output and AGND; regulates at 0.6 V "
        "(5.5). Abs max 6.5 V (5.1)",
    ),
    PinSpec(
        "SS",
        ANALOG,
        abs_max=6.5,
        note="soft-start capacitor to AGND, charged with ISS 4.9/6/7.1 uA; TSS = CSS x 0.6 V / ISS (eq. 3). "
        "Without a capacitor the internal soft start applies (1.2 ms typ in 5.6; Table 4-1 says 1 ms). "
        "Abs max 6.5 V (5.1)",
    ),
    PinSpec(
        "EN",
        IN,
        abs_max=6.5,
        vih=1.3,
        vil=1.025,
        note="enable: vih = VENH max 1.3 V, vil = VENL min 1.025 V (5.5). Abs max 6.5 V (5.1). Internal "
        "pull-up CURRENT (not a resistor): 0.35/1.91/2.95 uA at VEN = 1.0 V, 3/4.197/5.5 uA at "
        "VEN = 1.3 V; leaving the pin floating enables the converter (Table 4-1, 6.3.6). A divider on "
        "EN must allow for this current (eq. 4, 5)",
    ),
    PinSpec(
        "PGOOD",
        OD,
        abs_max=6.5,
        note="open-drain power good, low when FB is outside the window, in thermal shutdown, EN shutdown "
        "or during soft start (Table 4-1). Abs max 6.5 V (5.1). TI recommends 10 kohm pull-up to VREG5 "
        "(6.3.7). Low-level voltage, sink current and leakage are NOT stated in the data sheet",
    ),
    PinSpec(
        "VREG5",
        POWER_OUT,
        op_min=4.58,
        op_max=5.2,
        abs_max=6,
        decap=4.7e-6,
        note="4.7 V internal LDO output, 4.58/4.7/4.83 V (5.5); may be overdriven by an external 5 V "
        "supply, recommended max 5.2 V (5.3; op_min is the LDO minimum, op_max the recommended "
        "maximum). Abs max 6 V (5.1). Bypass with 4.7 uF (Table 4-1, 6.3.3). LDO current limit "
        "100/150/200 mA. UVLO on this pin: 4.25 V rising, 3.52 V falling (typ)",
    ),
    PinSpec(
        "MODE",
        ANALOG,
        abs_max=6.5,
        note="strap: resistor divider from VREG5 (only) to AGND selects frequency, current limit and "
        "light-load mode (Table 6-3, decode in NOTES); read once at start-up and latched, reset only "
        "by cycling VIN (6.3.4). Abs max 6.5 V (5.1)",
    ),
)

NOTES = """
All values from SLVSD05H table 5.5 / 5.6 unless a section is named. Format min / typ / max.
Table 5.5 conditions: TJ = -40 C .. 150 C, VIN = 12 V.

Reference
- VFB 598 / 600 / 602 mV at TJ = 25 C; 597.5 / 600 / 602.5 mV at 0 C .. 85 C;
  594 / 600 / 602.5 mV at -40 C .. 85 C; 594 / 600 / 606 mV at -40 C .. 150 C.
- VOUT = 0.6 x (1 + RUPPER / RLOWER) (eq. 6); output range 0.6 V .. 5.5 V.

MODE pin (6.3.4, Table 6-3): divider RM_H from VREG5 to MODE, RM_L from MODE to AGND, "in 1% resistors".
The MODE voltage must be derived from VREG5 only. Read at start-up (first setting 100 us after VREG5
crosses its UVLO, about 100 us more to finish), latched, reset only by a VIN power cycle.
  RM_L (kohm)  RM_H (kohm)  light load  current limit  frequency (kHz)
  5.1          300          FCCM        ILIM-1         400
  10           200          FCCM        ILIM           400
  20           160          FCCM        ILIM-1         800
  20           120          FCCM        ILIM           800
  51           200          FCCM        ILIM-1         1200
  51           180          FCCM        ILIM           1200
  51           150          DCM         ILIM-1         400
  51           120          DCM         ILIM           400
  51           91           DCM         ILIM-1         800
  51           82           DCM         ILIM           800
  51           62           DCM         ILIM-1         1200
  51           51           DCM         ILIM           1200
- ILIM-1 supports 10 A continuous output, ILIM supports 12 A.
- The data sheet gives no voltage thresholds for the MODE pin, only this resistor table.

Current limit (valley, low-side sourcing)
- ILIM-1 option: 9.775 / 11.5 / 13.225 A.
- ILIM option: 11.73 / 13.8 / 15.87 A.
- Low-side negative current limit 4 A typ.
- The load current at the limit is the valley limit plus half the peak-to-peak inductor ripple (6.3.8).
- UVP: when the output falls below 70 % of VFB (table 5.5; the text of 6.3.8 says 68 %) the device
  shuts down after 1 x tSS and restarts after 14 x tSS (hiccup). OVP at 121 % of VFB.

Enable (6.3.6)
- VENH (turn-on) 1.175 / 1.225 / 1.3 V; VENL (turn-off) 1.025 / 1.104 / 1.15 V; hysteresis 0.121 V typ.
- EN pull-up current IENp1 0.35 / 1.91 / 2.95 uA (VEN = 1.0 V); IENp2 3 / 4.197 / 5.5 uA (VEN = 1.3 V).
  Floating EN enables the converter.
- Adjustable UVLO with R1 (VIN to EN) and R2 (EN to GND):
  R1 = (VSTART x (VENFALLING / VENRISING) - VSTOP) / (Ip1 x (1 - VENFALLING / VENRISING) + Ih) (eq. 4)
  R2 = R1 x VENFALLING / (VSTOP - VENFALLING + R1 x Ip2) (eq. 5)
  with Ip1 = 1.91 uA, Ip2 = 4.197 uA, Ih = 2.287 uA, VENRISING = 1.225 V, VENFALLING = 1.104 V.

Soft start (6.3.5)
- ISS 4.9 / 6 / 7.1 uA. TSS (s) = CSS x VREF / ISS with VREF = 0.6 V, ISS = 6 uA (eq. 3).
- Internal soft-start time 1.2 ms typ (5.6); the device tracks the lower of internal and external ramp.

UVLO
- On VREG5: rising 4.25 V typ, falling 3.52 V typ, hysteresis 730 mV typ.
- On VIN with VREG5 = 4.7 V (external bias): rising 3.32 V typ, falling 3.24 V typ, hysteresis 80 mV typ.
- No min / max are given for either.

Power good (6.3.7)
- Thresholds (typ, as % of VFB): VFB falling (fault) 84 %; VFB rising (good) 93 %;
  VFB rising (fault) 116 %; VFB falling (good) 108 %.
- Text of 6.3.7: PGOOD is released when FB is between 93 % and 107 % of VREF, after a 200 us deglitch
  (107 % in the text versus 108 % in table 5.5).
- Open drain; 10 kohm pull-up to VREG5 recommended. Low during soft start, thermal shutdown, EN low,
  below VUVP or above VOVP.
- Sink capability (VOL at a current) and leakage: NOT stated.

VREG5 (6.3.3)
- 4.58 / 4.7 / 4.83 V; current limit 100 / 150 / 200 mA; bypass with 4.7 uF.
- An external supply above the LDO voltage overrides the LDO (recommended VREG5 max 5.2 V, abs max 6 V).

On-time / off-time
- tON 310 / 340 / 380 ns (VIN = 12 V, VOUT = 3.3 V, 800 kHz).
- Minimum on-time 60 ns typ (VIN = 17 V, VOUT = 0.6 V, 1200 kHz).
- Minimum off-time: 310 ns, printed in the MAX column (25 C, VFB = 0.5 V).

Supply current
- VIN supply current 146 uA typ (VEN = 5 V, non-switching); shutdown 9.3 uA typ (VEN = 0 V; the text
  of 6.4.2 says 7 uA).

Recommended component values (Table 7-2); columns VOUT, RLOWER, RUPPER, FSW, LOUT, COUT(min), COUT(max), CFF
  0.6 V  10 kohm  0 ohm      400 kHz  0.68 uH  300 uF  500 uF  -
                             800 kHz  0.47 uH  100 uF  500 uF  -
                             1200 kHz 0.33 uH   88 uF  500 uF  -
  1.2 V  10 kohm  10 kohm    400 kHz  1.2 uH   100 uF  500 uF  -
                             800 kHz  0.68 uH   88 uF  500 uF  -
                             1200 kHz 0.47 uH   88 uF  500 uF  -
  3.3 V  10 kohm  45.3 kohm  400 kHz  2.4 uH    88 uF  500 uF  100-220 pF
                             800 kHz  1.5 uH    88 uF  500 uF  100-220 pF
                             1200 kHz 1.2 uH    88 uF  500 uF  100-220 pF
  5.5 V  10 kohm  82.5 kohm  400 kHz  3.3 uH    88 uF  500 uF  100-220 pF
                             800 kHz  2.4 uH    88 uF  500 uF  100-220 pF
                             1200 kHz 1.5 uH    88 uF  700 uF  100-220 pF
- Inductor ripple approximately 20 % .. 30 % of IOUT(max) (6.3.2).
- Input: 40 uF X5R/X7R (7.2.2.2.5).

Other
- High-side FET 7.8 mohm typ, low-side 3.2 mohm typ. Thermal shutdown 160 C typ, hysteresis 15 C.
- Output discharge switch 500 ohm through SW on OVP, UVP, thermal shutdown, VREG5 UVLO and EN low (6.3.12).

Not stated in the data sheet: PGOOD low-level voltage / sink current / leakage, pin capacitances,
MODE pin voltage thresholds, boot capacitor value in text (schematic: 0.1 uF), UVLO min / max.
"""
