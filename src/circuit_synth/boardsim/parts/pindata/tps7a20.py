"""Texas Instruments TPS7A20 (fixed-output versions, SOT-23-5 DBV): pin data.

Source: Texas Instruments SBVS338H, "TPS7A20 300mA, Ultra-Low-Noise, Low-IQ, High PSRR LDO",
March 2020, revised July 2024 (text file tps7a20.txt).
"""

from ..base import (  # noqa: F401
    GND,
    IN,
    NC,
    POWER_IN,
    POWER_OUT,
    PinSpec,
)

DOC = "Texas Instruments SBVS338H (TPS7A20), rev H, July 2024"

PINS = (
    PinSpec(
        "IN",
        POWER_IN,
        op_min=1.6,
        op_max=6.0,
        abs_max=6.5,
        decap=0.47e-6,
        note="input supply, 1.6 V .. 6.0 V (5.3), abs max 6.5 V (5.1). Input capacitor 1 uF nominal; "
        "not needed for stability, 0.47 uF effective or more recommended (5.3 note 2)",
    ),
    PinSpec(
        "OUT",
        POWER_OUT,
        supply="IN",
        abs_max="min(6.5, IN+0.3)",
        decap=0.47e-6,
        note="regulated output. Output capacitor 1 uF .. 200 uF, ESR <= 100 mOhm; 0.47 uF .. 200 uF "
        "effective is required for stability (5.3 note 3). 150 Ohm pull-down while disabled (P versions)",
    ),
    PinSpec(
        "EN",
        IN,
        supply="IN",
        abs_max=6.5,
        vih=0.9,
        vil=0.3,
        pull="down:500k",
        note="enable, high = on. VEN(HI) 0.9 V, VEN(LOW) 0.3 V over VIN = 1.6 V .. 6.0 V; 0 V .. 6.0 V "
        "(5.3), abs max 6.5 V. 500 kOhm pull-down holds the part off; it is disconnected once EN is high",
    ),
    PinSpec("GND", GND, note="common ground"),
    PinSpec("N/?C", NC, note="no internal connection (pin 4 of the SOT-23-5)"),
)

NOTES = """
All values from SBVS338H; SOT-23-5 (DBV) pins per Figure 4-4: 1 IN, 2 GND, 3 EN, 4 N/C, 5 OUT.

Part number: TPS7A20 + output voltage (two digits = x.x V, three = x.xx V) + P (active output
discharge) + package (DBV = SOT-23-5). TPS7A2033PDBVR = 3.3 V.

Recommended operating conditions (5.3)
- VIN 1.6 .. 6.0 V; VEN 0 .. 6.0 V; IOUT 0 .. 300 mA; TJ -40 .. 125 degC.
- CIN 1 uF nominal; COUT 1 .. 200 uF, ESR <= 100 mOhm. Effective output capacitance 0.47 uF minimum
  and 200 uF maximum is required for stability.

Electrical characteristics (5.5), TJ = -40 .. 125 degC
- Output voltage tolerance +/-1.5 % for VIN = VOUT(NOM) + 0.3 V .. 6.0 V, IOUT = 1 .. 300 mA
  (DBV package, VOUT >= 2.8 V); +/-40 mV for VOUT < 2.8 V.
- Dropout (DBV, IOUT = 300 mA, VOUT at 95 %): 145 mV max for 2.5 V <= VOUT < 5.5 V; 205 mV max for
  1.5 V <= VOUT < 2.5 V.
- Ground current 6.5 uA typ / 8.5 uA max at 25 degC, 15 uA max over temperature (IOUT = 0);
  2 mA typ at 300 mA. Shutdown 0.07 / 0.2 uA.
- Output current limit 360 / 520 / 730 mA (VOUT at 90 %); short-circuit current 160 mA typ
  (foldback, 6.3.4).
- UVLO (DBV): rising 1.17 / 1.35 / 1.59 V, falling 1.11 / 1.3 / 1.55 V.
- Start-up time 750 us typ / 1150 us max; internal soft start.
- Thermal shutdown 165 degC rising, 140 degC falling.
"""
