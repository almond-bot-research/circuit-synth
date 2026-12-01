"""Texas Instruments TPD4E02B04: pin data.

Source: Texas Instruments SLVSD85B, November 2015, revised July 2016 (TPD4E02B04, 4-channel
bidirectional ESD protection diode array for USB Type-C and HDMI 2.0, DQA 10-pin USON).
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

DOC = "Texas Instruments SLVSD85B (TPD4E02B04), rev B, July 2016"

PINS = (
    PinSpec(
        r"IO[1-4]",
        ANALOG,
        abs_max=3.6,
        abs_min=-3.6,
        note="ESD protected channel (pins 1, 2, 4, 5); abs_max / abs_min = VRWM +-3.6 V (6.6; "
        "also the recommended operating input pin voltage, 6.4); bidirectional snapback "
        "clamp to GND, breakdown 5.5 V min; table 6.1 abs max lists no voltage",
    ),
    PinSpec("GND", GND, note="pins 3 and 8"),
    PinSpec(
        "NC",
        NC,
        note="pins 6, 7, 9, 10: not connected, for optional straight-through routing; "
        "can be left floating or grounded (pin functions)",
    ),
)

RATINGS = {
    "vrwm": 3.6,  # V, +-3.6 V reverse stand-off (IIO < 10 nA)
    "vbr_min": 5.5,  # V, VBRF min at 1 mA, 25 C
    "vbr": (5.5, 6.4, 7.5),  # V min / typ / max at 1 mA (VBRR: same, negative)
    "vhold": 5.8,  # V typ at 1 mA, after snapback
    "clamp": {"1A_TLP": 6.6, "5A_TLP": 8.8},  # V typ, either polarity
    "ipp": 2.0,  # A, IEC 61000-4-5 8/20 us (17 W), abs max
    "cap_io": (0.25, 0.33),  # pF typ / max, IO to GND, VIO = 0 V, 1 MHz, 25 C
    "leakage": 10e-9,  # A max at VIO = +-2.5 V
    "source": "Texas Instruments SLVSD85B (TPD4E02B04), rev B: 6.1 Absolute Maximum Ratings, "
    "6.4 Recommended Operating Conditions, 6.6 Electrical Characteristics",
}

NOTES = """
All numbers from SLVSD85B section 6.

- Bidirectional (snapback) ESD clamps from each IO to GND; there is no VCC pin.
- VRWM -3.6 .. +3.6 V (IIO < 10 nA); recommended operating VIO -3.6 .. 3.6 V (6.4).
- Breakdown VBRF 5.5 / 6.4 / 7.5 V at 1 mA, 25 C (IO to GND); VBRR -5.5 / -6.4 / -7.5 V.
  Holding voltage after snapback 5.8 V typ at 1 mA.
- Clamping voltage (typ, TLP): 6.6 V at 1 A, 8.8 V at 5 A, both polarities. Dynamic resistance
  0.47 ohm typ.
- Leakage 10 nA max at +-2.5 V.
- Line capacitance 0.25 typ / 0.33 max pF; delta between any two IO 0.01 typ / 0.07 max pF;
  channel to channel 0.13 pF typ.
- Absolute maximum (6.1): EFT 80 A (5/50 ns); surge 2 A, 17 W (8/20 us). No voltage limit is
  listed there, so abs_max in PINS is the stand-off voltage.
- ESD: IEC 61000-4-2 +-12 kV contact, +-15 kV air gap; HBM +-2.5 kV; CDM +-1 kV.
"""
