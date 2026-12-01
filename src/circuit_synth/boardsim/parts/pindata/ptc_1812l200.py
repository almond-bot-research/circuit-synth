"""Littelfuse 1812L200/16 (ordering number 1812L200/16DR): ratings.

Source: Littelfuse "PolySwitch Resettable PPTC Datasheet, 1812L Series, Surface Mount",
copyright 2024, revised 06/10/24 (no document number printed).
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

DOC = (
    "Littelfuse 1812L Series PolySwitch PPTC data sheet (1812L200/16), revised 06/10/24"
)

PINS = ()

RATINGS = {
    "i_hold": 2.00,  # A, maximum current passed without tripping, 20 C still air
    "i_trip": 3.50,  # A, minimum current at which the device trips, 20 C still air
    "v_max": 16.0,  # V dc, at rated current I max
    "i_max": 100.0,  # A, maximum fault current at rated voltage
    "r_min": 0.020,  # ohm, initial (un-soldered) state
    "r_1max": 0.070,  # ohm, at 20 C one hour after tripping or reflow soldering
    "time_to_trip": {"8A": 2.00},  # s max at 8.00 A
    "pd_typ": 1.0,  # W, dissipation in the tripped state, 20 C still air
    "i_hold_vs_temp": {  # A, Temperature Rerating table, row 1812L200/16
        -40: 2.60,
        -20: 2.44,
        0: 2.22,
        20: 2.00,
        40: 1.78,
        50: 1.67,
        60: 1.50,
        70: 1.45,
        85: 1.29,
    },
    "source": "Littelfuse 1812L Series data sheet revised 06/10/24: Electrical Characteristics table "
    "and Temperature Rerating table, row 1812L200/16",
}

NOTES = """
All numbers from the Littelfuse 1812L Series data sheet (revised 06/10/24), row 1812L200/16
(marking LF200 . 16). Ordering number 1812L200/16DR: I hold code 200, voltage option /16,
packaging code DR = 1500 pieces per reel, halogen free.

- I hold 2.00 A: maximum current the device passes without tripping in 20 C still air.
- I trip 3.50 A: minimum current at which the device trips in 20 C still air. Between I hold and
  I trip the behaviour is not guaranteed either way.
- V max 16 Vdc: maximum voltage the device can withstand without damage at rated current (I max).
- I max 100 A: maximum fault current the device can withstand without damage at rated voltage.
- Maximum time to trip 2.00 s at 8.00 A.
- Resistance: R min 0.020 ohm (initial, un-soldered); R1max 0.070 ohm (at 20 C, one hour after
  tripping or after reflow soldering at 260 C for 20 s). R typ is defined but not listed for
  this part.
- Pd typ 1.0 W in the tripped state.
- Hold current versus ambient temperature (Temperature Rerating table):
  -40 C 2.60 A; -20 C 2.44 A; 0 C 2.22 A; 20 C 2.00 A; 40 C 1.78 A; 50 C 1.67 A; 60 C 1.50 A;
  70 C 1.45 A; 85 C 1.29 A.
- Trip current versus temperature is not tabulated (only the rerating curve in percent).
- The two terminals are interchangeable (no polarity).
"""
