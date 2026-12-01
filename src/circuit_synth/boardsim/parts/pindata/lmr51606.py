"""Texas Instruments LMR51606 (LMR51606YF: 1.1 MHz, FPWM, adjustable): pin data.

Source: Texas Instruments SLUSEY1B, "LMR516xx SIMPLE SWITCHER Power Converter, 4-V to 65-V,
0.6-A/1-A Buck Converter", June 2023, revised December 2023 (text file LMR51606.txt).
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

DOC = "Texas Instruments SLUSEY1B (LMR51606), rev B, December 2023"

PINS = (
    PinSpec(
        "CB",
        ANALOG,
        abs_max=None,
        note="bootstrap pin for the high-side driver; 100 nF (>= 16 V) from CB to SW (table 5-1, "
        "8.2.2.7). Abs max is only given relative to SW: CBOOT to SW -0.3 V .. 5.5 V (6.1); no "
        "GND-referenced rating is stated",
    ),
    PinSpec("GND", GND, note="power ground, source of the low-side FET (table 5-1)"),
    PinSpec(
        "FB",
        ANALOG,
        abs_max=5.5,
        note="feedback input, 0.8 V reference (0.788 / 0.8 / 0.812 V); abs max -0.3 V .. 5.5 V (6.1), "
        "recommended 0 .. 4.5 V (6.3). Leakage 0.2 nA typ. Never short FB to ground during "
        "operation (table 5-1). RFBT 10 k .. 100 k recommended (8.2.2.2)",
    ),
    PinSpec(
        "EN",
        IN,
        supply="VIN",
        abs_max="VIN+0.3",
        vih=1.36,
        vil=0.85,
        note="precision enable: vih = VEN(R) max 1.36 V, vil = VEN(F) min 0.85 V (6.5, 7.3.3). Abs max "
        "VIN + 0.3 V (6.1); recommended 0 .. VIN (6.3). Do not float; may be tied to VIN; applying "
        "EN with VIN = 0 V is not recommended (7.3.3). The pin sources 10 nA typ, 50 nA max once "
        "above the rising threshold",
    ),
    PinSpec(
        "VIN",
        POWER_IN,
        op_min=4,
        op_max=65,
        abs_max=70,
        decap=2.2e-6,
        note="abs max 70 V (6.1); operating 4 V .. 65 V (6.3). Input capacitor: 2.2 uF or higher "
        "ceramic X5R/X7R, rated for twice the highest input to make up for the loss with voltage, "
        "plus 0.1 uF close to the pins (8.2.2.6). UVLO rising 3.82 typ / 4.0 max V, falling "
        "3.4 min / 3.56 typ V (6.5)",
    ),
    PinSpec(
        "SW",
        POWER_OUT,
        supply="VIN",
        abs_max=70,
        note="switch node (source of high-side FET / drain of low-side FET), connect to the inductor; "
        "the regulated rail is after the inductor. Abs max -0.3 V .. 70 V DC, -5 V for transients "
        "shorter than 10 ns (6.1)",
    ),
)

NOTES = """
Variant decoding (section 4, Device Comparison Table): LMR51606X = 400 kHz, PFM; LMR51606XF =
400 kHz, FPWM; LMR51606Y = 1.1 MHz, PFM; LMR51606YF = 1.1 MHz, FPWM. All are adjustable; there is
no fixed-output version. The LMR51610 is the 1 A part of the same data sheet (not modelled).
Pin-to-pin compatible with the TPS560430 (SOT-23-6, DBV): CB, GND, FB, EN, VIN, SW.

All values from table 6.5 / 6.6 unless a section is named. Format min / typ / max.

Reference and output
- VFB 0.788 / 0.8 / 0.812 V over -40 C .. 150 C junction.
- Output 0.8 V .. 28 V, 0 .. 0.6 A (6.3).

Enable (precision, 7.3.3)
- VEN(R) rising 1.1 / 1.227 / 1.36 V; VEN(F) falling 0.85 / 1.0 / 1.15 V; hysteresis 0.227 V typ
  (8.2.2.8).
- EN must not float, must never exceed VIN + 0.3 V; can be tied to VIN; divider RENT / RENB gives a
  system UVLO (8.2.2.8, equations 13 to 15).

Input UVLO
- VIN rising - / 3.82 / 4.0 V; falling 3.4 / 3.56 / - V; hysteresis 0.25 V typ. The missing limits
  are taken as far from the typical value as the stated one.

Switching
- fSW "X" 340 / 400 / 460 kHz; "Y" 0.935 / 1.1 / 1.265 MHz.
- tON_MIN 80 ns typ; tOFF_MIN 200 ns typ; tON_MAX 5 us typ. At either limit the frequency folds
  back (down to about 200 kHz), 7.3.4. DMAX 98 %.
- High-side FET 0.7 ohm typ, low-side FET 0.36 ohm typ (TJ = 25 C, VIN = 12 V).

Current limits and protection (LMR51606)
- High-side peak current limit 0.8 / 1.1 / 1.4 A.
- Low-side valley current limit 0.62 / 0.8 / 0.98 A.
- Low-side negative current limit (FPWM versions) -0.36 A typ.
- Hiccup (7.3.6): FB below VHC = 0.32 V (40 % of the reference) with the low side in limit for 256
  consecutive cycles: off for 150 ms typ, then a new soft start. Hiccup is blanked for 33 ms typ
  at power-up (7.3.7); the cycle-by-cycle limits stay active.
- Thermal shutdown 165 C typ, hysteresis 20 C.

Soft start
- Internal, 2.3 ms typ (no external pin, no limits stated).

Supply current
- 420 uA typ in FPWM operation (VEN = 3 V); 26.5 typ / 40 max uA non-switching for the PFM
  versions. Shutdown 0.8 typ / 3 max uA (EN = 0 V).

Recommended external parts
- Table 8-1 "L and COUT typical values" (no min / max range is given), for 1 A:
  400 kHz: 3.3 V -> 22 uH, 22 uF / 16 V;  5 V -> 33 uH, 22 uF / 25 V;  12 V -> 68 uH, 2 x 22 uF / 25 V.
  1.1 MHz: 3.3 V -> 8.2 uH, 10 uF / 16 V;  5 V -> 10 uH, 10 uF / 25 V;  12 V -> 22 uH, 22 uF + 10 uF / 25 V.
  RFBT 69.8 k / RFBB 22.1 k for 3.3 V.
- Inductor: LMIN = (VIN_MAX - VOUT) / (IOUT x KIND) x VOUT / (VIN_MAX x fSW), KIND 20 % .. 60 %
  (8.2.2.4).
- CIN 2.2 uF or more, X5R/X7R, voltage rating twice the highest input, plus 0.1 uF (8.2.2.6).
  CBOOT 0.1 uF, >= 16 V, between CB and SW (8.2.2.7).

Not stated in the data sheet: pin capacitances, EN pull resistor (there is none: do not float),
GND-referenced abs max of CB, limits of the soft-start time and of the minimum on- and off-time.
"""
