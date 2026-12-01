"""Texas Instruments ESD862 (ESD862DBZR): pin data.

Source: Texas Instruments SLVSH15B, November 2023, revised January 2026 (ESD852 / ESD862, 36 V
2-channel bidirectional ESD protection diodes; ESD862 in DBZ SOT-23).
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

DOC = "Texas Instruments SLVSH15B (ESD852 / ESD862), rev B, January 2026"

PINS = (
    PinSpec(
        "IO",
        ANALOG,
        abs_max=36.0,
        abs_min=-36.0,
        note="ESD protected IO, pins 1 and 2 (two separate channels); abs_max / abs_min = VRWM "
        "+-36 V (5.4; also the recommended input voltage, 5.2); the abs max table (5.1) lists "
        "only surge power / current; bidirectional clamp to GND, breakdown 37.8 V min",
    ),
    PinSpec("GND", GND, note="pin 3: connect to ground"),
)

RATINGS = {
    "vrwm": 36.0,  # V, +-36 V reverse stand-off
    "vbr_min": 37.8,  # V min at 1 mA (VBRF)
    "vbr": (
        37.8,
        40.0,
        44.2,
    ),  # V min / typ / max at 1 mA; VBRR -44.2 / -40 / -37.8 V at -1 mA
    "clamp": {
        "1A_8/20us": 47.0,  # V typ, IO to GND (ESD862, SOT-23)
        "3.1A_8/20us": 61.0,  # V typ, IO to GND
        "16A_TLP": 64.0,  # V typ, both polarities
    },
    "ipp": 3.1,  # A, IEC 61000-4-5 8/20 us at 25 C (abs max, ESD862 SOT-23)
    "ppp": 175.0,  # W, IEC 61000-4-5 8/20 us at 25 C (abs max, ESD862 SOT-23)
    "cap_io": (2.6, 2.9),  # pF typ / max, any IO to GND, VIO = 0 V, 1 MHz
    "leakage": 50e-9,  # A max at VIO = +-36 V
    "source": "Texas Instruments SLVSH15B (ESD862), rev B: 5.1 Absolute Maximum Ratings, "
    "5.2 Recommended Operating Conditions, 5.4 Electrical Characteristics (ESD862 SOT-23 rows)",
}

NOTES = """
All numbers from SLVSH15B, ESD862 / SOT-23 rows (TA = 25 C).

- Two bidirectional ESD channels (pins 1 and 2, both named IO) to a common GND (pin 3).
- VRWM -36 .. +36 V; recommended input voltage -36 .. 36 V (5.2).
- Breakdown VBRF 37.8 / 40 / 44.2 V at 1 mA; VBRR -44.2 / -40 / -37.8 V at -1 mA (defined before
  the device latches into the snapback state, note 1).
- Clamping voltage (typ): 47 V at 1 A (8/20 us), 61 V at 3.1 A (8/20 us), 64 V at 16 A TLP (both
  polarities). Dynamic resistance 0.49 ohm typ.
- Leakage 50 nA max at +-36 V.
- Line capacitance 2.6 typ / 2.9 max pF (0 V, 1 MHz).
- Abs max: peak pulse 175 W, 3.1 A (8/20 us, 25 C). No DC voltage rating in 5.1.
- ESD: IEC 61000-4-2 +-18 kV contact, +-18 kV air (ESD862, features list).
- The 4.3 A surge figure in the description belongs to the ESD852 (SOT-23); ESD862 is 3.1 A.
"""
