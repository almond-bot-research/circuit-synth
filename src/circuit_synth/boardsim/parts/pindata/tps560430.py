"""Texas Instruments TPS560430 (TPS560430X3F: 1.1 MHz, FPWM, fixed 3.3 V): pin data.

Source: Texas Instruments SLVSE22B, "TPS560430 SIMPLE SWITCHER 4-V to 36-V, 600-mA Synchronous
Step-Down Converter", September 2017, revised June 2018 (text file TPS560430X3FDBVR.txt).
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

DOC = "Texas Instruments SLVSE22B (TPS560430), rev B, June 2018"

PINS = (
    PinSpec(
        "CB",
        ANALOG,
        abs_max=None,
        note="bootstrap pin for the high-side driver; 100 nF (>= 16 V, X7R/X5R) from CB to SW "
        "(Pin Functions, 9.2.2.7). Abs max is only given relative to SW: CB to SW -0.3 V .. 5.5 V "
        "(7.1); no GND-referenced rating is stated",
    ),
    PinSpec(
        "GND", GND, note="power ground, source of the low-side FET (Pin Functions)"
    ),
    PinSpec(
        "FB",
        ANALOG,
        abs_max=5.5,
        note="feedback input; abs max -0.3 V .. 5.5 V (7.1), recommended 0 .. 4.5 V (7.3). On the fixed "
        "3.3 V version (X3F) the pin regulates at 3.3 V (table 7.5), i.e. it is connected to the "
        "output; I(FB) 1.7 uA typ at VFB = 3.96 V (fixed 3.3 V version). Never short FB to ground "
        "during operation (Pin Functions)",
    ),
    PinSpec(
        "EN",
        IN,
        supply="VIN",
        abs_max="VIN+0.3",
        vih=1.36,
        vil=0.95,
        note="precision enable: vih = VEN_H max 1.36 V, vil = VEN_L min 0.95 V (7.5, 8.3.3). Abs max "
        "VIN + 0.3 V (7.1); recommended 0 .. VIN (7.3). Do not float, no internal pull stated; "
        "may be tied to VIN; applying EN with VIN = 0 V is not recommended (8.3.3). "
        "I(EN) 10 nA typ, 200 nA max at VEN = 3.3 V",
    ),
    PinSpec(
        "VIN",
        POWER_IN,
        op_min=4,
        op_max=36,
        abs_max=38,
        decap=2.2e-6,
        note="abs max 38 V (7.1); operating 4 V .. 36 V (7.3). Input capacitor: 2.2 uF or higher "
        "ceramic X5R/X7R plus 0.1 uF close to the pins (9.2.2.6). UVLO rising 3.55/3.75/4.00 V (7.5)",
    ),
    PinSpec(
        "SW",
        POWER_OUT,
        supply="VIN",
        abs_max="VIN+0.3",
        note="switch node (source of high-side FET / drain of low-side FET), connect to the inductor; "
        "the regulated rail is after the inductor. Abs max -0.3 V .. VIN + 0.3 V DC, "
        "-3.5 V .. 38 V for transients shorter than 10 ns (7.1)",
    ),
)

NOTES = """
Variant decoding (section 5, Device Comparison Table): TPS560430XF = 1.1 MHz, FPWM, adjustable;
TPS560430X3F = 1.1 MHz, FPWM, fixed 3.3 V; TPS560430X = 1.1 MHz, PFM, adjustable;
TPS560430Y = 2.1 MHz, PFM, adjustable; TPS560430YF = 2.1 MHz, FPWM, adjustable.
The board part is TPS560430X3FDBVR: 1.1 MHz, forced PWM, fixed 3.3 V.

All values from table 7.5 / 7.6 / 7.7 unless a section is named. Format min / typ / max.

Output accuracy, fixed 3.3 V version
- 3.28 / 3.3 / 3.32 V at TJ = 25 C
- 3.272 / 3.3 / 3.328 V at TJ = -10 C .. 85 C
- 3.25 / 3.3 / 3.35 V at TJ = -40 C .. 125 C
- Adjustable versions: VREF 0.995 / 1.00 / 1.005 V at TJ = 25 C; 0.985 / 1.00 / 1.015 V at -40 C .. 125 C.
- Recommended output range 1.0 V .. 95 % of VIN, output current 0 .. 600 mA (7.3).

Enable (precision, 8.3.3)
- VEN_H rising 1.1 / 1.23 / 1.36 V; VEN_L falling 0.95 / 1.1 / 1.22 V; hysteresis 0.13 V typ.
- I(EN) 10 nA typ / 200 nA max (VEN = 3.3 V).
- EN must not float, must never exceed VIN + 0.3 V; can be tied to VIN; divider RENT / RENB gives a
  system UVLO (9.2.2.8).

Input UVLO
- VIN rising 3.55 / 3.75 / 4.00 V; falling 3.25 / 3.45 / 3.65 V; hysteresis 0.3 V typ.

Switching
- fSW (1.1 MHz versions) 0.935 / 1.1 / 1.265 MHz (2.1 MHz versions 1.785 / 2.1 / 2.415 MHz).
- tON_MIN 60 ns typ; tOFF_MIN 100 ns typ (both at IOUT = 600 mA); tON_MAX 7.5 us typ (frequency
  folds back in dropout, down to about 133 kHz, 8.3.4).
- High-side FET 450 mohm typ, low-side FET 240 mohm typ (TJ = 25 C, VIN = 12 V).

Current limits and protection
- High-side peak current limit IHS_LIMIT 0.8 / 1.1 / 1.4 A.
- Low-side valley current limit ILS_LIMIT 0.62 / 0.8 / 0.98 A.
- Low-side negative current limit ILS_NEG (FPWM versions) -0.7 / -0.5 / -0.3 A.
- Maximum load current IOUT_MAX = ILS + (VIN - VOUT) / (2 x fSW x L) x VOUT / VIN (eq. 6).
- Hiccup (8.3.6): if FB is below VHICCUP = 40 % of VREF and the low-side current hits ILS_LIMIT for
  256 consecutive cycles, the regulator shuts down for THICCUP 135 ms typ and then restarts.
- Hiccup is disabled during the over-current blanking time TOCP_BLK 33 ms typ at power-up (8.3.7);
  the cycle-by-cycle peak and valley limits stay active.
- Thermal shutdown 170 C typ, hysteresis 12 C.

Soft start
- Internal, TSS 1.8 ms typ (no external pin).

Quiescent current
- IQ 80 typ / 120 max uA, specified for the PFM version, non-switching. NOT stated for the FPWM
  version (X3F) that is on the board.
- Shutdown current ISHDN 3 typ / 10 max uA (EN = 0 V).

Recommended external parts
- Table 1 "L and COUT typical values" (no min / max range is given):
  1.1 MHz: 3.3 V -> 12 uH, 22 uF / 10 V;  5 V -> 18 uH, 22 uF / 10 V;  12 V -> 33 uH, 10 uF / 25 V.
  2.1 MHz: 3.3 V -> 6.8 uH, 10 uF / 10 V;  5 V -> 10 uH, 10 uF / 10 V;  12 V -> 18 uH, 10 uF / 25 V.
  (ceramic capacitors; the RFBT / RFBB columns apply to the adjustable versions only.)
- Inductor: LMIN = (VIN_MAX - VOUT) / (IOUT x KIND) x VOUT / (VIN_MAX x fSW), KIND 20 % .. 60 % (eq. 9);
  inductor current rating a bit above the current limit (9.2.2.4).
- CIN 2.2 uF or more, X5R/X7R, plus 0.1 uF (9.2.2.6). CBOOT 0.1 uF, >= 16 V, between CB and SW (9.2.2.7).

Not stated in the data sheet: pin capacitances, EN pull resistor (there is none: do not float),
GND-referenced abs max of CB, quiescent current of the FPWM version.
"""
