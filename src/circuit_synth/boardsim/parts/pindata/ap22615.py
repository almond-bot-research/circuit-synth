"""Diodes Incorporated AP22615 (AP22615AWU-7): pin data.

Source: Diodes Incorporated AP22815 / AP22615 data sheet, document number DS41022 Rev. 7 - 2,
August 2026. AP22615AWU = active-high enable ("A"), TSOT26 ("WU").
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

DOC = "Diodes Incorporated DS41022 (AP22815 / AP22615), rev 7 - 2"

PINS = (
    PinSpec(
        "IN",
        POWER_IN,
        op_min=3.0,
        op_max=5.5,
        abs_max=6.0,
        decap=1e-6,
        note="abs max and recommended operating tables; 1 uF X7R/X5R IN-GND close to the device is "
        "required (Input and Output Capacitors), note 4 recommends 10 uF instead of 1 uF; "
        "UVLO 2.1 / 2.5 / 2.9 V rising",
    ),
    PinSpec(
        "OUT",
        POWER_OUT,
        supply="IN",
        abs_max=28.0,
        decap=22e-6,
        note="abs max -0.3..28 V (OUT to GND and OUT to IN), operating 0..23 V; reverse blocking; "
        "min 100 uF low-ESR electrolytic/tantalum or 22 uF MLCC plus 0.1 uF required for "
        "hot-plug applications (Input and Output Capacitors)",
    ),
    PinSpec("GND", GND),
    PinSpec(
        "EN",
        IN,
        supply="IN",
        abs_max="IN+0.3",
        vih=1.2,
        vil=0.4,
        note="AP22615A: active high; VIH 1.2 V min, VIL 0.4 V max at VIN = 5 V (electrical "
        "characteristics); leakage 1 typ / 2 max uA; internal pull not stated",
    ),
    PinSpec(
        "FLG",
        OD,
        supply="IN",
        vol=0.6,
        iol=10e-3,
        note="open drain, active low; RFLG 40 typ / 60 max ohm at 10 mA (vol = 60 ohm x 10 mA, "
        "computed); off leakage 0.01 / 1 uA at VFLG = 5 V; abs max not stated",
    ),
    PinSpec(
        "ISET",
        ANALOG,
        supply="IN",
        abs_max="IN+0.3",
        note="current-limit resistor to GND, 1.94k..6.8k, 1 % (recommended operating conditions)",
    ),
)

NOTES = """
All numbers from DS41022 Rev. 7 - 2 (VIN = 5 V, TA = 25 C unless noted), min / typ / max.

Part number: AP22615 A WU -7: "A" = active-high enable (B = active low), WU = TSOT26.
Pinout TSOT26: 1 OUT, 2 GND, 3 FLG, 4 EN, 5 ISET, 6 IN.

Current limit (ISET)
- Pin description: ILIM (A) = 6800 / RLIM (ohm). This is the only equation; no min / max equation.
- Table points (VIN = 5 V, VOUT = 4 V): RLIM 1.94k -> 3.1 / 3.6 / 4.2 A; RLIM 6.8k -> 0.75 / 1 / - A
  (no maximum given at 6.8k).
- Allowed RLIM 1.94k .. 6.8k, 1 % initial tolerance. Tolerance for values in between is not stated.
- Short-circuit current (output shorted to ground) 1 A typ; response 5 us typ.
- Output current rating 0..3 A for VIN 4.0..5.5 V, 0..1.5 A for VIN 3.0..<4.0 V.

Enable
- VIH >= 1.2 V (up to VIN), VIL <= 0.4 V. EN abs max VIN + 0.3 V. No internal pull-up / pull-down is
  specified (leakage only). ON/OFF Input Operator: "This pin should not be left floating. It is
  advisable to hold the EN signal low when applying or removing power."
- Turn-on delay 2.2 ms typ; rise time 1.0 / 1.9 / 3.5 ms; turn-off delay 0.02 ms typ; fall time
  0.2 ms typ (CL = 10 uF, RLOAD = 10 ohm).

FLG
- Open drain, active low on overcurrent, overtemperature or output overvoltage shutdown (FLG
  Response); stays low until the condition is removed. Blanking (deglitch) time for assertion and
  deassertion 2 / 7 / 20 ms, so a capacitive inrush does not trigger it. Below VIN = 4 V the flag
  can trigger at a higher output current.
- On-resistance 40 / 60 ohm at 10 mA; off current 0.01 / 1 uA at 5 V. Maximum voltage on FLG is
  not in the absolute maximum table.

Other
- UVLO 2.1 / 2.5 / 2.9 V rising, hysteresis 180 mV typ (text: turns off below about 2.3 V).
- On-resistance: 40 typ / 50 max mohm, row labelled "(AP22815)"; the features list gives 40 mohm.
- Overcurrent behaviour: constant current (output voltage drops), no latch-off; thermal cycling
  if the fault persists.
- Output discharge 100 ohm typ when disabled (VIN = 5 V, VOUT = 1 V).
- Reverse blocking: reverse leakage (disabled, VIN = 0) 0.5 / 15 uA at VOUT = 5 V, 0.5 / 30 uA at
  20 V; reverse-voltage comparator turns the switch off at VOUT - VIN = 65 mV typ; below 65 mV the
  reverse current is regulated at about 350 mA.
- Output overvoltage lockout: 5.5 / 5.7 / 5.9 V rising, 5.6 V typ falling; response 1 us typ.
- Thermal shutdown 140 C typ, hysteresis 35 C.
- Shutdown current 0.1 / 10 uA; quiescent 300 uA typ.
"""
