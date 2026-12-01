"""Texas Instruments TSD05 (TSD05DYFR): pin data.

Source: Texas Instruments SLVSH43C, July 2023, revised May 2025 (TSDxx unidirectional surge / TVS
protection diodes; TSD05 in DYF 2-pin SOD-323). Table 5.7 Electrical Characteristics - TSD05.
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

DOC = "Texas Instruments SLVSH43C (TSD05), rev C, May 2025"

PINS = (
    PinSpec(
        "C",
        ANALOG,
        abs_max=5.5,
        note="data sheet pin 1 IO (protected channel, cathode side; symbol pin name C); abs_max = "
        "VRWM 5.5 V (5.7); the abs max table (5.1) lists only surge power / current; "
        "unidirectional: forward diode from GND to IO, 0.7 V typ at 1 mA",
    ),
    PinSpec(
        "A", GND, note="data sheet pin 2 GND (symbol pin name A): connect to ground"
    ),
)

RATINGS = {
    "vrwm": 5.5,  # V max, IIO < 50 nA over the operating temperature range
    "vbr_min": 6.0,  # V min at 1 mA, IO to GND (typ / max not stated)
    "vf": {"1mA": (None, 0.7, None)},  # V, GND to IO
    "clamp": {
        "24A_8/20us": (8.0, 11.5),  # V typ / max, IO to GND
        "60A_8/20us": (9.0, 15.0),  # V typ / max, IO to GND
        "60A_8/20us_GND_to_IO": 5.5,  # V typ
        "16A_TLP": 7.5,  # V typ, IO to GND (2.5 V typ GND to IO)
    },
    "ipp": 60.0,  # A, IEC 61000-4-5 8/20 us at 25 C (abs max)
    "ppp": 529.0,  # W, IEC 61000-4-5 8/20 us at 25 C (abs max)
    "cap_io": (19.0, None),  # pF typ / max (max not stated), VIO = 0 V, 1 MHz
    "leakage": (None, 5e-9, 50e-9),  # A min / typ / max at VIO = 5.5 V, IO to GND
    "source": "Texas Instruments SLVSH43C (TSD05), rev C: 5.1 Absolute Maximum Ratings, "
    "5.3 ESD Ratings - IEC, 5.7 Electrical Characteristics - TSD05",
}

NOTES = """
All numbers from SLVSH43C, TSD05 rows (TA = 25 C).

- Unidirectional TVS. Pin 1 = IO (protected line), pin 2 = GND. The board symbol calls them
  C (pin 1) and A (pin 2).
- VRWM 5.5 V max (IIO < 50 nA across the operating temperature range).
- Breakdown >= 6 V at 1 mA (only a minimum is given).
- Reverse leakage 5 typ / 50 max nA at 5.5 V.
- Forward voltage (GND to IO) 0.7 V typ at 1 mA.
- Surge clamping (8/20 us): 8 typ / 11.5 max V at 24 A; 9 typ / 15 max V at 60 A (IO to GND);
  5.5 V typ at 60 A GND to IO. TLP (100 ns): 7.5 V typ at 16 A IO to GND, 2.5 V typ GND to IO.
- Line capacitance 19 pF typ at 0 V, 1 MHz.
- Abs max: IPP 60 A, PPP 529 W (8/20 us, 25 C). No DC voltage rating is given in 5.1.
- ESD: IEC 61000-4-2 +-30 kV contact and air gap; HBM +-2.5 kV; CDM +-1 kV.
"""
