"""onsemi BC856B / SBC856B (general purpose PNP transistor, SOT-23): ratings.

Source: onsemi data sheet BC856ALT1/D, "BC856ALT1G Series, General Purpose Transistors, PNP Silicon",
Rev. 18, dated "November, 2026" as printed in the page footer, fetched with `cs parts import C165609`
(https://www.onsemi.com/pub/Collateral/BC856ALT1-D.PDF). SBC856BLT1G is the AEC-Q101 number of the
BC856BLT1G on the same data sheet.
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

DOC = "onsemi BC856ALT1/D (BC856ALT1G Series), Rev. 18, November 2026"

PINS = ()

# Units: V, A, F, s, W, C/W, Hz. Voltages and currents are magnitudes (the data sheet prints them
# negative: PNP). Tuples are (min, typ, max); None where the data sheet has no entry. TA = 25 C.
RATINGS = {
    "type": "PNP bipolar transistor",
    "package": "SOT-23 (TO-236), case 318, style 6",
    "marking": "3B",  # BC856B
    "pinout": {"B": (1,), "E": (2,), "C": (3,)},  # page 1: 1 base, 2 emitter, 3 collector
    # Maximum ratings (BC856, SBC856)
    "vceo_max": 65,
    "vcbo_max": 80,
    "vebo_max": 5.0,
    "ic_max": 0.100,  # continuous
    "ic_peak_max": 0.200,
    "ptot_max": 0.225,  # FR-5 board, TA = 25 C; derate 1.8 mW/C above 25 C
    "ptot_max_alumina": 0.300,  # derate 2.4 mW/C
    "tj_range": (-55, 150),
    "rth_ja": 556,  # FR-5 board 1.0 x 0.75 x 0.062 in
    "rth_ja_alumina": 417,
    # Off characteristics
    "v_br_ceo": (65, None, None),  # IC = 10 mA
    "v_br_ces": (80, None, None),  # IC = 10 uA, VEB = 0
    "v_br_cbo": (80, None, None),  # IC = 10 uA
    "v_br_ebo": (5.0, None, None),  # IE = 1.0 uA
    "icbo": (None, None, 15e-9),  # VCB = 30 V
    "icbo_150c": (None, None, 4.0e-6),  # VCB = 30 V, TA = 150 C
    # On characteristics, gain group B
    "hfe_10ua": (None, 150, None),  # IC = 10 uA, VCE = 5 V
    "hfe_2ma": (220, 290, 475),  # IC = 2 mA, VCE = 5 V
    "vce_sat_10ma": (None, None, 0.3),  # IC = 10 mA, IB = 0.5 mA
    "vce_sat_100ma": (None, None, 0.65),  # IC = 100 mA, IB = 5 mA
    "vbe_sat_10ma": (None, 0.7, None),
    "vbe_sat_100ma": (None, 0.9, None),
    "vbe_on_2ma": (0.6, None, 0.75),  # IC = 2 mA, VCE = 5 V
    "vbe_on_10ma": (None, None, 0.82),  # IC = 10 mA, VCE = 5 V
    # Small-signal and switching
    "ft": (100e6, None, None),  # IC = 10 mA, VCE = 5 V, f = 100 MHz
    "cob": (None, None, 4.5e-12),  # VCB = 10 V, f = 1 MHz
    "td": 35e-9,  # typ; VCC = 3 V, IC = 10 mA
    "tr": 25e-9,
    "ts": 310e-9,
    "tf": 40e-9,
    "source": {
        "document": DOC,
        "url": "https://www.onsemi.com/pub/Collateral/BC856ALT1-D.PDF",
        "limits": "Maximum Ratings, page 1",
        "electrical": "Electrical Characteristics, page 3",
    },
}

NOTES = """
The collector cut-off current is given at 30 V only (15 nA at 25 C, 4 uA at 150 C); nothing is stated
at the 65 V rating. The collector-emitter breakdown is 65 V with the base open and 80 V with the base
tied to the emitter; with a resistor from base to emitter it lies between the two.

No input capacitance, no Early voltage and no typical base-emitter voltage curve for the BC856 are in
the tables: the model's CJE, VAF, RB, RC and TR are typical values for a small-signal PNP.
"""
