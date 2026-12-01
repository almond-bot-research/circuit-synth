"""Diodes Incorporated AP22653 (AP22653W6-7): pin data.

Source: Diodes Incorporated AP22652/AP22653/AP22652A/AP22653A data sheet, document number
DS41186 Rev. 5 - 2, March 2026. AP22653W6 = active-high enable, auto-recovery (no latch-off), SOT26.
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

DOC = "Diodes Incorporated DS41186 (AP22652/AP22653/AP22652A/AP22653A), rev 5 - 2"

PINS = (
    PinSpec(
        "IN",
        POWER_IN,
        op_min=3.0,
        op_max=5.5,
        abs_max=6.0,
        decap=0.1e-6,
        note="abs max and recommended operating tables; 0.1 uF or greater ceramic IN-GND as close as "
        "possible (pin description; recommended operating conditions: 0.1 uF min); "
        "UVLO - / 2.65 / 2.95 V rising",
    ),
    PinSpec(
        "OUT",
        POWER_OUT,
        supply="IN",
        abs_max=6.0,
        decap=0.1e-6,
        note="abs max 6.0 V; 0.1 uF bypass plus a high-value capacitor close to the IC, at least "
        "10 uF in USB applications (pin description); 120 uF recommended for heavy loads",
    ),
    PinSpec("GND", GND),
    PinSpec(
        "EN/EN",
        IN,
        supply="IN",
        abs_max=6.0,
        vih=1.5,
        vil=0.4,
        note="AP22653: active high (pin 3 of SOT26); VIH 1.5 V min, VIL 0.4 V max (recommended "
        "operating conditions); operating 0..5.5 V independent of VIN; leakage +-2 uA; "
        "internal pull not stated",
    ),
    PinSpec(
        "FAULT",
        OD,
        supply="IN",
        abs_max=6.0,
        vol=0.18,
        iol=1e-3,
        note="open drain, active low; VOL 180 mV max at 1 mA; off current 1 uA max at 5.5 V; "
        "continuous sink 10 mA operating, 25 mA abs max",
    ),
    PinSpec(
        "ILIM",
        ANALOG,
        supply="IN",
        abs_max=6.0,
        note="current-limit resistor to GND, 10k..210k, 1 %; ILIM source current abs max 1 mA",
    ),
)

NOTES = """
All numbers from DS41186 Rev. 5 - 2 (TA = 25 C, VIN = 3.0..5.5 V unless noted), min / typ / max.

Variant: AP22653 = active-high enable, constant-current limiting with automatic recovery;
AP22652 = active low; the "A" versions latch off. W6 = SOT26 (Type A1):
1 IN, 2 GND, 3 EN, 4 FAULT, 5 ILIM, 6 OUT. The board symbol names pin 3 "EN/EN-bar".

Current limit (ILIM), VIN = 5 V, VOUT = 4.5 V
- Best-fit equations (Current-Limit Threshold Programming), R in kohm, result in mA:
    ILIMIT_Min = 28955 / R^1.075
    ILIMIT_Typ = 30321 / R^1.055
    ILIMIT_Max = 31033 / R^1.031
  They include temperature and process, not the resistor tolerance.
- Evaluated for RLIM = 73.2k: min 286.7 mA, typ 327.1 mA, max 371.1 mA (computed from the
  equations; 73.2k is not a table point).
- Table points (25 C / -40..85 C):
    10k    2478 / 2665 / 2852      2398 / 2665 / 2931 mA
    15k    1614 / 1735 / 1856      1561 / 1735 / 1908 mA
    20k    1196 / 1286 / 1376      1157 / 1286 / 1414 mA
    49.9k   456 /  490 /  524       441 /  490 /  539 mA
    210k     95 /  125 /  155 mA (25 C only)
    ILIM shorted to GND: 40 / 80 / 120 mA (the text says "typically 100 mA")
  The equations reproduce the -40..85 C columns at 20k and are within a few percent at 10k..49.9k;
  at 210k the typ equation gives 108 mA against 125 mA in the table.
- Allowed RLIM 10k .. 210k, 1 % initial tolerance.
- Short-circuit current (OUT to GND), typ: 700 mA (10k), 470 (15k), 350 (20k), 140 (49.9k),
  35 (210k), 80 (shorted).
- Continuous output current 0..2.1 A.

Enable
- VIH >= 1.5 V (up to VIN), VIL <= 0.4 V, EN range 0..5.5 V, leakage +-2 uA at 0 and 5.5 V.
  No internal pull is specified and the data sheet does not say whether the pin may float.
- Turn-on time <= 4 ms, turn-off time <= 1 ms (CL = 1 uF, RL = 100 ohm); rise time 0.5 typ /
  1.5 max ms at 5.5 V, 0.3 / 1 ms at 3.0 V; fall time 0.1 .. 0.5 ms.

FAULT
- Open drain, active low for overcurrent, OUT short circuit, reverse voltage and thermal shutdown.
  Blanking (deglitch) 2 / 6 / 20 ms for assertion and deassertion, so capacitive inrush does not
  trigger it. Stays low until the fault is removed (AP22653 recovers by itself).

Other
- UVLO: rising - / 2.65 / 2.95 V, hysteresis 65 mV typ (text: off below about 2.5 V).
- On-resistance (SOT26): 65 typ / 90 max mohm at 25 C, VIN = 5 V; 135 mohm max over -40..85 C.
- Output discharge 600 ohm typ, active when disabled or VIN < UVLO (for a limited time, note 9).
- Reverse blocking: reverse leakage (disabled, VIN = 0, VOUT = 5.5 V) 0.01 / 1 uA; reverse-voltage
  comparator 65 mV typ (VOUT - VIN); reverse current limit 0.32 A typ at VOUT - VIN = 150 mV;
  time from reverse-voltage condition to MOSFET turn-off 2 / 6 / 20 ms.
- Thermal shutdown 145 C typ, hysteresis 40 C.
- Shutdown current 0.1 / 1 uA; quiescent 140 / 160 uA (RLIM 20k), 120 / 140 uA (210k).
- Input capacitor: 0.1 uF minimum (table); Power Supply Considerations says 0.01..0.1 uF ceramic
  and 10 uF minimum electrolytic on the input, 120 uF on the output for heavy loads, plus
  0.1..4.7 uF ceramic on the output.
"""
