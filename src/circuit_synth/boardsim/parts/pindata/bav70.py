"""onsemi BAV70L (dual switching diode, common cathode, SOT-23): ratings.

Source: onsemi data sheet BAV70LT1/D, "BAV70L, SBAV70L Dual Switching Diode Common Cathode",
Rev. 15, dated "September, 2026" as printed in the page footer (text file BAV70LT1G.txt).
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

DOC = "onsemi BAV70LT1/D (BAV70L), Rev. 15, September 2026"

PINS = ()

# Units: V, A, F, s, W, C/W. Tuples are (min, max): this data sheet has only Min and Max columns.
RATINGS = {
    "type": "dual switching diode, common cathode",
    "package": "SOT-23 (TO-236), case 318, style 9",
    # Page 1 symbol: pin 1 anode, pin 2 anode, pin 3 cathode (common).
    "pinout": {"A1": (1,), "A2": (2,), "K": (3,)},
    "anodes": (1, 2),
    "common_cathode": 3,
    # Maximum ratings (each diode)
    "vr_max": 100,
    "if_max": 0.200,
    "ifrm_max": 1.5,  # pulse wave = 1 s, duty cycle = 66 %
    "ifsm_max": {  # square wave, TJ = 25 C prior to surge
        "1us": 31,
        "10us": 16,
        "100us": 10,
        "1ms": 4.5,
        "10ms": 2.5,
        "100ms": 1.0,
        "1s": 0.5,
    },
    "ptot_max": 0.225,  # total device, FR-5 board, TA = 25 C; derate 1.8 mW/C
    "ptot_max_alumina": 0.300,  # alumina substrate; derate 2.4 mW/C
    "tj_max": 150,
    "tj_min": -55,
    # Thermal
    "rth_ja": 556,  # FR-5 board
    "rth_ja_alumina": 417,
    # Electrical characteristics (TA = 25 C, each diode), (min, max)
    "v_br": (100, None),  # I(BR) = 100 uA
    "ir": {  # each diode while the second diode is unbiased (note 3)
        "100V": (None, 1.0e-6),  # TA = 25 C
        "25V_150C": (None, 60e-6),  # TJ = 150 C
        "70V_150C": (None, 100e-6),  # TJ = 150 C
    },
    "cd": (None, 1.5e-12),  # VR = 0 V, f = 1.0 MHz
    "vf": {
        "1mA": (None, 0.715),
        "10mA": (None, 0.855),
        "50mA": (None, 1.000),
        "150mA": (None, 1.250),
    },
    "trr": (None, 6.0e-9),  # IF = IR = 10 mA, IR(REC) = 1.0 mA, RL = 100 ohm
    "source": {
        "document": DOC,
        "limits": "MAXIMUM RATINGS (EACH DIODE) and THERMAL CHARACTERISTICS tables, page 1",
        "electrical": "ELECTRICAL CHARACTERISTICS table, page 2",
        "pinout": "page 1 device symbol and SOT-23 case 318 style 9 outline",
    },
}

NOTES = """
Pin arrangement (page 1, SOT-23 style 9): pin 1 anode, pin 2 anode, pin 3 common cathode.

The electrical characteristics table has only Min and Max columns. Forward voltage maxima: 715 mV at
1 mA, 855 mV at 10 mA, 1000 mV at 50 mA, 1250 mV at 150 mA. No minimum or typical forward voltage is
specified and nothing below 1 mA (typical curves on page 3 were not transcribed).

Reverse leakage maxima: 1.0 uA at VR = 100 V (25 C); 60 uA at VR = 25 V and 100 uA at VR = 70 V, both at
TJ = 150 C. No limit is given for low reverse voltages at 25 C other than the 100 V figure.

Units: the text extraction of this PDF renders the Greek mu as "m" ("I(BR) = 100 mA", "IR ... mA",
surge times "1 ms" printed twice). Checked on the rendered pages: I(BR) = 100 uA, IR in uA, and the surge
table reads 1 us, 10 us, 100 us, 1 ms, 10 ms, 100 ms, 1 s.

The printed date "September, 2026 - Rev. 15" is transcribed as it appears in the page footer.

Not stated: typical values, VF below 1 mA, IR at intermediate temperatures.
"""
