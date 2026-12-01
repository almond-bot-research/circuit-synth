"""Texas Instruments TLV62585 (TLV62585PDRL, SOT563 with power good): pin data.

Source: Texas Instruments SLVSDE5F, "TLV62585 3-A High Efficiency Synchronous Buck Converter in QFN or
SOT563 Package", revision F. Page header as printed: "SLVSDE5F - NOVEMBER 2019 - REVISED NOVEMBER 2019";
the revision history gives July 2017 for the original (text file TLV62585.txt).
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

DOC = "Texas Instruments SLVSDE5F (TLV62585), rev F, November 2019"

PINS = (
    PinSpec(
        "GND", GND, note="ground pin (pin 1 of DRL / PDRL; Pin Functions, section 5)"
    ),
    PinSpec(
        "SW",
        POWER_OUT,
        supply="VIN",
        abs_max="VIN+0.3",
        note="switch pin, connect to the inductor; the regulated rail is after the inductor. Abs max "
        "-0.3 V .. VIN + 0.3 V DC, -3.0 V .. 9 V for less than 10 ns while switching (6.1). The "
        "output is discharged through SW (10 ohm typ) in shutdown (7.4.1)",
    ),
    PinSpec(
        "VIN",
        POWER_IN,
        op_min=2.5,
        op_max=5.5,
        abs_max=6,
        decap=10e-6,
        note="abs max 6 V (6.1); operating 2.5 V .. 5.5 V (6.3). Input capacitor: 10 uF low-ESR ceramic "
        "is sufficient for most applications (8.2.2.5). UVLO 2.3 typ / 2.45 max V falling, "
        "150 mV hysteresis (6.5)",
    ),
    PinSpec(
        "EN",
        IN,
        abs_max=6,
        vih=1.2,
        vil=0.4,
        note="logic enable: VIH min 1.2 V, VIL max 0.4 V for VIN = 2.5 V .. 5.5 V (6.5). Abs max 6 V "
        "(6.1), not tied to VIN. Do not leave floating (Pin Functions); no internal pull stated",
    ),
    PinSpec(
        "FB",
        ANALOG,
        abs_max=3,
        note="feedback input, external divider; regulates at 0.6 V (6.5). Abs max -0.3 V .. 3 V (6.1). "
        "Leakage 0.01 uA typ. R2 (FB to GND) must not be higher than 100 kohm (8.2.2.2)",
    ),
    PinSpec(
        "PG",
        OD,
        abs_max=6,
        vol=0.4,
        iol=1e-3,
        note="open-drain power good (pin 6 of the PDRL version only; DRL has NC there). VPG,OL <= 0.4 V "
        "at 1 mA (6.5); recommended sink current <= 1 mA (6.3). Abs max 6 V (6.1) but the pull-up "
        "must not go to a voltage above 5.5 V (Pin Functions). Leakage 0.01 uA typ at 5 V. If unused "
        "leave floating or connect to ground. High-Z when VIN <= 1.4 V (Table 1)",
    ),
)

NOTES = """
All values from SLVSDE5F table 6.5 unless a section is named. Format min / typ / max.
Table 6.5 conditions: TJ = 25 C and VIN = 5 V unless otherwise noted (so most limits are 25 C values).

Package / suffix decoding (Device Information, section 5)
- TLV62585RWT: QFN-12, has PG.  TLV62585DRL: SOT563, pin 6 = NC (no power good).
  TLV62585PDRL: SOT563, pin 6 = PG.
- The data sheet does not explain the letter "P" in words. The only difference it shows between
  DRL and PDRL is pin 6: NC versus PG, so "P" marks the power-good version. It is NOT an
  output-discharge option: output discharge is listed as a feature of the device family without
  any variant restriction (features list, 7.4.1, RDIS in table 6.5).

Reference
- VFB 594 / 600 / 606 mV (PWM mode, VIN 2.5 .. 5.5 V, 0 C .. 85 C);
  588 / 600 / 612 mV (-40 C .. 125 C).
- VOUT = 0.6 V x (1 + R1 / R2) (eq. 2); R2 must not be higher than 100 kohm. Output range 0.6 V .. VIN.

Enable (7.4.1)
- VIH 1.2 V min, VIL 0.4 V max (VIN = 2.5 .. 5.5 V). Do not leave floating.
- Shutdown current 0.7 typ / 2 max uA.

UVLO (7.3.5)
- VIN falling 2.3 typ / 2.45 max V; hysteresis 150 mV typ (so rising about 2.45 V typ; rising max not stated).

Switching
- PWM switching frequency 1.5 MHz typ (VOUT = 1.8 V, IOUT = 1 A); no min / max. Power save mode at
  light load (frequency drops). 100 % duty cycle possible.
- High-side FET 56 mohm typ, low-side 32 mohm typ.

Current limit (7.3.4)
- High-side switch current limit ILIM 4 min / 4.6 typ A (max not stated). No low-side limit is specified.
- Hiccup: after the limit is hit 32 times the limit is reduced for 32 more cycles, then switching stops;
  restart after 500 us typ. Active during start-up as well.

Soft start (7.3.3)
- tSS 900 us typ, EN high to 95 % of nominal VOUT. Internal, not adjustable. Starts into a pre-biased output.

Power good (7.4.2)
- Threshold: VOUT rising 95 % typ, VOUT falling 90 % typ of nominal.
- Delay tPG,DLY 40 us typ (VFB falling); no delay stated for the rising edge.
- Open drain, VOL <= 0.4 V at 1 mA; specified to sink up to 1 mA; leakage 0.01 uA typ at VPG = 5.0 V.
- Pull-up to a rail of no more than 5.5 V.
- Table 1 PG logic: high-Z when EN high and VFB >= VPG; low when EN high and VFB <= VPG, when EN low,
  in thermal shutdown and in UVLO (1.4 V < VIN < 2.3 V); high-Z when VIN <= 1.4 V (supply removed).

Output discharge (7.4.1)
- In shutdown (EN low) an internal FET discharges the output through SW; RDIS 10 ohm typ
  (EN low, VOUT = 1.8 V).

Recommended external parts (8.2.2.3 .. 8.2.2.5, Table 4)
- Table 4: L = 1 uH (nominal) with COUT = 10 uF, 22 uF (typical configuration) or 47 uF. The 0.47 uH and
  2.2 uH rows and the 100 uF column carry no recommendation mark.
  Effective inductance may vary +20 % / -30 %, effective capacitance +20 % / -50 %.
- Output capacitor 10 uF .. 47 uF. For output voltages below 1.8 V more capacitance is recommended
  (usually >= 22 uF). Above 47 uF a feed-forward capacitor is needed.
- Feed-forward capacitor: 22 pF "is good for the 1.8-V output typical application".
- Input capacitor 10 uF. Inductor saturation current 20 % .. 30 % above IL,MAX.

Other
- Quiescent current 35 uA typ (no load, not switching). Thermal shutdown 150 C typ, hysteresis 20 C.

Not stated in the data sheet: meaning of "P" in words, switching frequency min / max, current limit max,
UVLO rising max, pin capacitances, EN input current.
"""
