"""Littelfuse SMDJ64CA (3000 W bidirectional TVS diode, DO-214AB / SMC): ratings.

Source: Littelfuse "SMDJ Series" TVS diode data sheet, revised 10/29/20 (6 pages): the same document
as pindata/smdj36ca.py, read from the PDF named under "file" below.  Tables transcribed; figure 5 read
by eye from the PDF (see NOTES).  Package, ratings and curves common to the series are in smdj36ca.py.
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

DOC = "Littelfuse SMDJ Series TVS Diodes data sheet (SMDJ64CA), revised 10/29/20"

PINS = ()

# Units: V, A, W. TA = 25 C unless noted.
RATINGS = {
    "type": "TVS diode, bidirectional",
    "package": "DO-214AB (SMC)",
    "marking": "DGM",  # bidirectional marking code (unidirectional SMDJ64A: PGM)
    "polarity": "bidirectional: no polarity",
    # Electrical characteristics table, row SMDJ64A / SMDJ64CA
    "v_standoff": 64.0,  # reverse stand-off voltage VR
    "v_br": (
        71.10,
        None,
        78.60,
    ),  # breakdown voltage VBR (min, typ, max) at IT; typ not stated
    "i_test": 1e-3,  # test current IT for VBR
    "v_clamp_max": 103.0,  # maximum clamping voltage VC at Ipp, 10/1000 us
    "i_pp": 29.1,  # maximum peak pulse current Ipp, 10/1000 us
    "v_clamp_max_8_20": 133.07,  # maximum clamping voltage VC at Ipp, 8/20 us
    "i_pp_8_20": 145.5,  # maximum peak pulse current Ipp, 8/20 us
    "ir_max": 2e-6,  # maximum reverse leakage IR at VR (64 V)
    "v_br_tempco_max": 0.00104,  # per C: maximum temperature coefficient of VBR, 0.104 %/C (features list: typical 0.1 %)
    # Maximum ratings and thermal characteristics (the series; see smdj36ca.py)
    "p_pp_max": 3000,  # peak pulse power, 10/1000 us, single-die parts, non-repetitive
    "p_d_max": 6.5,  # power dissipation on infinite heat sink at TL = 50 C
    "tj_range": (-65, 150),
    "capacitance": None,  # only a typical curve versus VBR (Fig. 5): about 1.1 nF at 0 V, 0.45 nF at VR, read by eye
    "source": {
        "document": DOC,
        "limits": "Maximum Ratings and Thermal Characteristics table",
        "electrical": "Electrical Characteristics table, row SMDJ64A / SMDJ64CA",
        "tempco": "Electrical Characteristics table (maximum) and Features list (typical)",
        "curves": "Ratings and Characteristic Curves, pages 3 and 4",
        "file": "packages/input_protection/parts/Littelfuse_SMCJ30CA/SMDJ36CA.pdf in the designs repo (md5 ae9c7cac340f7ce9916d7a6365ab31c5)",
    },
}

NOTES = """
SMDJ64CA = bidirectional version of the SMDJ64A (suffix CA), marking DGM. A single-die part.

Row of the electrical characteristics table (TA = 25 C):
stand-off VR 64.0 V; breakdown VBR 71.10 V min / 78.60 V max at IT = 1 mA; maximum reverse leakage 2 uA
at VR; maximum temperature coefficient of VBR 0.104 % per C.

Clamping, two pulse shapes, each a MAXIMUM voltage at the MAXIMUM peak pulse current of that shape:
  10/1000 us:  103.0 V  at  29.1 A   (103.0 V x 29.1 A = 2997 W: the 3000 W rating)
  8/20 us:     133.07 V at 145.5 A   (19.4 kW)
No clamping voltage at other currents and no V-I curve; the columns follow the series' rule (8/20 us:
5 times the current, 1.292 times the voltage; see smdj36ca.py).

Slope from the highest breakdown voltage to each point:
  10/1000 us:  (103.0  - 78.6) V /  29.1 A = 0.838 Ohm
  8/20 us:     (133.07 - 78.6) V / 145.5 A = 0.374 Ohm
  between the two points:  30.07 V / 116.4 A = 0.258 Ohm
The model in diodes.py takes the 10/1000 us slope, as the tool's other TVS models do: it reads high for
a pulse of microseconds (about 200 V at 145.5 A, where the data sheet's maximum is 133.07 V).

Temperature: with 0.104 % per C the lowest breakdown voltage, 71.1 V at 25 C, is 66.3 V at -40 C (2.3 V
above the stand-off voltage) and the highest, 78.6 V, is 86.8 V at 125 C. The model applies the
coefficient to the deck's temperature; the junction's own heating during a pulse (Fig. 6: 0.1 C/W at
1 ms, so 200 C and more for a 1 ms pulse at the rating) is in the 10/1000 us slope instead.

Capacitance (Fig. 5, typical against VBR, read by eye at 75 V): bidirectional about 1.1 nF at 0 V and
about 0.45 nF at VR.

Not stated: typical VBR, typical clamping voltage, any clamping voltage away from the two table points.
"""
