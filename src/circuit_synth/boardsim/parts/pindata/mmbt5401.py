"""onsemi MMBT5401L / SMMBT5401L / NSVMMBT5401L (150 V PNP transistor, SOT-23): ratings and typical curves.

Source: onsemi data sheet MMBT5401LT1/D, "MMBT5401L, SMMBT5401L, NSVMMBT5401L, High Voltage Transistor,
PNP Silicon", Rev. 16, dated "November, 2026" as printed in the page footer
(https://www.onsemi.com/pdf/datasheet/mmbt5401lt1-d.pdf). SMMBT5401LT1G and NSVMMBT5401LT3G are the
AEC-Q101 numbers of the MMBT5401LT1G / LT3G on the same data sheet.

The tables are on pages 1 and 2 and have Min and Max columns only; every typical figure here is read
from the curves on pages 3 to 5. The curves are vector drawings in the PDF: each was read from its path
and placed between the grid lines of its own figure, so a point is good to the width of the line
(about 1 % of a logarithmic decade, 2 mV on the linear voltage axes).

Text extraction of this PDF prints the micro sign as "m" (ICBO at 100 C reads "mAdc", the V(BR)CBO test
current "100 mAdc"): the units below are those of the rendered page.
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
    "onsemi MMBT5401LT1/D (MMBT5401L, SMMBT5401L, NSVMMBT5401L), Rev. 16, November 2026"
)

PINS = ()

# Units: V, A, F, s, W, C/W, Hz. Voltages and currents are magnitudes (the data sheet prints them
# negative: PNP). Tuples are (min, typ, max); None where the data sheet has no entry. TA = 25 C.
RATINGS = {
    "type": "PNP bipolar transistor",
    "package": "SOT-23 (TO-236), case 318, style 6",
    "marking": "2L",
    "pinout": {
        "B": (1,),
        "E": (2,),
        "C": (3,),
    },  # page 1: 1 base, 2 emitter, 3 collector
    # Maximum Ratings, page 1
    "vceo_max": 150,
    "vcbo_max": 160,
    "vebo_max": 5.0,
    "ic_max": 0.500,  # continuous
    # Thermal Characteristics, page 1
    "ptot_max": 0.225,  # FR-5 board 1.0 x 0.75 x 0.062 in, TA = 25 C; derate 1.8 mW/C above 25 C
    "ptot_max_alumina": 0.300,  # derate 2.4 mW/C
    "tj_range": (-55, 150),
    "rth_ja": 556,
    "rth_ja_alumina": 417,
    # Electrical Characteristics, page 2: Off Characteristics
    "v_br_ceo": (150, None, None),  # IC = 1.0 mA, IB = 0
    "v_br_cbo": (160, None, None),  # IC = 100 uA, IE = 0
    "v_br_ebo": (5.0, None, None),  # IE = 10 uA, IC = 0
    "icbo": (None, None, 50e-9),  # VCB = 120 V, IE = 0
    "icbo_100c": (None, None, 50e-6),  # VCB = 120 V, IE = 0, TA = 100 C
    # On Characteristics, all at VCE = 5.0 V
    "hfe_1ma": (50, None, None),
    "hfe_10ma": (60, None, 240),
    "hfe_50ma": (50, None, None),
    "vce_sat_10ma": (None, None, 0.2),  # IC = 10 mA, IB = 1.0 mA
    "vce_sat_50ma": (None, None, 0.5),  # IC = 50 mA, IB = 5.0 mA
    "vbe_sat_10ma": (None, None, 1.0),  # IC = 10 mA, IB = 1.0 mA
    "vbe_sat_50ma": (None, None, 1.0),  # IC = 50 mA, IB = 5.0 mA
    # Small-Signal Characteristics
    "ft": (100e6, None, 300e6),  # IC = 10 mA, VCE = 10 V, f = 100 MHz
    "cobo": (None, None, 6.0e-12),  # VCB = 10 V, IE = 0, f = 1.0 MHz
    "hfe_small_signal": (40, None, 200),  # IC = 1.0 mA, VCE = 10 V, f = 1.0 kHz
    "nf_db": (None, None, 8.0),  # IC = 200 uA, VCE = 5.0 V, RS = 10 Ohm, f = 1.0 kHz
    "source": {
        "document": DOC,
        "url": "https://www.onsemi.com/pdf/datasheet/mmbt5401lt1-d.pdf",
        "limits": "Maximum Ratings and Thermal Characteristics, page 1",
        "electrical": "Electrical Characteristics, page 2",
        "curves": "Figures 1 to 7 and 9 to 13, pages 3 to 5",
    },
}

# Typical curves at 25 C, as (x, y) points read from the figures.
CURVES = {
    # Figure 1, DC Current Gain: (IC, hFE) at VCE = 5.0 V (dashed) and 1.0 V (solid)
    "hfe_5v": (
        (0.0002, 63.9),
        (0.0005, 73.0),
        (0.001, 78.6),
        (0.002, 86.2),
        (0.005, 95.5),
        (0.01, 101.0),
        (0.02, 106.0),
        (0.03, 107.0),
        (0.05, 107.0),
        (0.07, 105.0),
        (0.1, 102.0),
    ),
    "hfe_1v": (
        (0.0002, 57.6),
        (0.0005, 65.4),
        (0.001, 71.9),
        (0.002, 78.6),
        (0.005, 86.2),
        (0.01, 89.6),
        (0.02, 90.5),
        (0.03, 87.6),
        (0.05, 75.2),
        (0.07, 60.5),
        (0.1, 40.7),
    ),
    # Figure 2, Collector Saturation Region: (IC, IB, VCE). An older drawing than Figure 4: at IC/IB = 10 it
    # reads about twice Figure 4's voltage.
    "sat_region": (
        (0.001, 0.00005, 0.146),
        (0.001, 0.00007, 0.133),
        (0.01, 0.0005, 0.148),
        (0.01, 0.0007, 0.131),
        (0.03, 0.0015, 0.185),
        (0.03, 0.002, 0.163),
        (0.1, 0.007, 0.260),
        (0.1, 0.01, 0.236),
    ),
    # Figure 3, Collector Cut-Off Region, VCE = 30 V: (forward VBE, IC) at 25 C, and the level the current
    # settles at with the base at or beyond the emitter (IC = ICES) at three temperatures
    "cutoff": (
        (0.30, 9.85e-9),
        (0.35, 4.54e-8),
        (0.40, 2.62e-7),
        (0.45, 1.79e-6),
        (0.50, 1.22e-5),
        (0.55, 7.98e-5),
        (0.60, 5.29e-4),
    ),
    "ices": ((25.0, 4.8e-9), (75.0, 1.36e-7), (125.0, 2.2e-6)),
    # Figure 4, Collector Emitter Saturation Voltage: (IC, VCE(sat)) at IC/IB = 10
    "vce_sat": (
        (0.0001, 0.0847),
        (0.0002, 0.0806),
        (0.0005, 0.0727),
        (0.001, 0.0666),
        (0.002, 0.0616),
        (0.005, 0.0557),
        (0.01, 0.0568),
        (0.02, 0.0641),
        (0.03, 0.0705),
        (0.05, 0.0873),
        (0.07, 0.105),
        (0.1, 0.129),
    ),
    # Figure 5, Base Emitter Saturation Voltage: (IC, VBE(sat)) at IC/IB = 10
    "vbe_sat": (
        (0.0001, 0.582),
        (0.0002, 0.597),
        (0.0005, 0.621),
        (0.001, 0.643),
        (0.002, 0.664),
        (0.005, 0.696),
        (0.01, 0.724),
        (0.02, 0.753),
        (0.03, 0.771),
        (0.05, 0.797),
        (0.07, 0.814),
        (0.1, 0.834),
    ),
    # Figure 6, Base Emitter Voltage: (IC, VBE(on)) at VCE = 10 V
    "vbe_on": (
        (0.0001, 0.576),
        (0.0002, 0.593),
        (0.0005, 0.612),
        (0.001, 0.631),
        (0.002, 0.651),
        (0.005, 0.675),
        (0.01, 0.695),
        (0.02, 0.714),
        (0.03, 0.724),
        (0.05, 0.740),
        (0.07, 0.750),
        (0.1, 0.761),
    ),
    # Figure 9, Capacitances: (reverse voltage, F)
    "cobo": (
        (0.2, 26.3e-12),
        (0.3, 25.1e-12),
        (0.5, 22.7e-12),
        (1.0, 19.8e-12),
        (2.0, 15.7e-12),
        (3.0, 13.2e-12),
        (5.0, 10.3e-12),
        (10.0, 7.07e-12),
        (20.0, 4.12e-12),
    ),
    "cibo": (
        (0.2, 56.0e-12),
        (0.3, 52.7e-12),
        (0.5, 49.1e-12),
        (1.0, 42.1e-12),
        (2.0, 35.8e-12),
        (3.0, 31.6e-12),
        (5.0, 25.9e-12),
    ),
    # Figure 11, Turn-Off Time: ts at VCC = 120 V, IC/IB = 10, level from 0.2 mA to 20 mA (read off the scale)
    "ts": 210e-9,
    # Figure 12, Current Gain Bandwidth Product: (IC, fT) at VCE = 1 V. The axis is labelled in A; the
    # numbers are mA (the table's fT is at 10 mA, where this curve peaks).
    "ft": (
        (0.001, 30.5e6),
        (0.002, 54.2e6),
        (0.003, 70.4e6),
        (0.005, 92.3e6),
        (0.007, 106e6),
        (0.009, 117e6),
        (0.012, 90.2e6),
        (0.015, 66.7e6),
        (0.02, 42.1e6),
    ),
    # Other temperatures, for reference (the model is at 25 C): Figure 1 at VCE = 5 V, Figure 6
    "hfe_5v_125c": ((0.001, 121.0), (0.01, 137.0), (0.05, 144.0)),
    "hfe_5v_m55c": ((0.001, 41.4), (0.01, 61.5), (0.05, 71.6)),
    "vbe_on_150c": ((0.001, 0.365), (0.01, 0.456)),
    "vbe_on_m55c": ((0.001, 0.799), (0.01, 0.836)),
}

NOTES = """
The table has no typical column and no base-emitter on voltage: VBE(on) is Figure 6 only, and every
typical value comes from a curve.

The collector cut-off current is given at 120 V: 50 nA at 25 C and 50 uA at 100 C, a thousand times
more for 75 K. Figure 3 shows the typical current with the base on the emitter at 30 V: 4.8 nA at 25 C,
0.14 uA at 75 C, 2.2 uA at 125 C. No typical figure is given at 120 V.

The figures do not all agree. Figure 2 (VCE over IB) and Figure 4 (VCE(sat) at IC/IB = 10) give 0.12 V
and 0.057 V for 10 mA with 1 mA into the base; both are under the table's 0.2 V. Figure 9 shows 7.1 pF
of output capacitance at 10 V, where the table's maximum is 6.0 pF.

Gain over collector voltage: the 5 V curve of Figure 1 is 10 % above the 1 V curve from 0.2 mA to 5 mA,
and Figure 3 (30 V) carries 1.9 times the current of Figure 6 (10 V) at the same base-emitter voltage.
Nothing is stated above 30 V.

Above 20 mA at VCE = 1 V the gain (Figure 1) and the transition frequency (Figure 12) fall steeply: the
collector's own resistance takes the voltage. At 5 V the gain is level to 100 mA.

Safe operating area (Figure 13): 0.5 A up to 4.9 V (1 s) or 21 V (10 ms), then falling to 8 mA (1 s) and
16 mA (10 ms) at 150 V.
"""
