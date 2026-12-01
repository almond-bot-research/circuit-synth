"""Bourns SMCJ36CA (1500 W bidirectional TVS diode, DO-214AB / SMC): ratings.

Source: Bourns "SMCJ Transient Voltage Suppressor Diode Series", REV. 09/20, fetched from
https://www.bourns.com/docs/Product-Datasheets/SMCJ.pdf with `cs parts datasheet SMCJ36CA`.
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

DOC = "Bourns SMCJ Transient Voltage Suppressor Diode Series (SMCJ36CA), REV. 09/20"

PINS = ()

# Units: V, A, W. TA = 25 C unless noted.
RATINGS = {
    "type": "TVS diode, bidirectional",
    "package": "DO-214AB (SMC)",
    "marking": "BFP",  # bidirectional marking code (unidirectional SMCJ36A: GFP)
    "polarity": "bidirectional: no polarity, no cathode band",
    # Electrical characteristics table, row SMCJ36A / SMCJ36CA
    "v_standoff": 36.0,  # working peak reverse voltage VRWM
    "v_br": (40.0, None, 44.2),  # breakdown voltage VBR (min, typ, max) at IT; typ not stated
    "i_test": 1e-3,  # test current IT for VBR
    "v_clamp_max": 58.1,  # maximum clamping voltage Vc at Ipp, 10/1000 us
    "i_pp": 25.9,  # maximum peak pulse current Ipp, 10/1000 us
    "v_clamp_max_8_20": 75.5,  # maximum clamping voltage at Ipp, 8/20 us
    "i_pp_8_20": 129.5,  # maximum peak pulse current, 8/20 us
    "ir_max": 1e-6,  # maximum reverse leakage IR at VRWM
    # Ratings table
    "p_pp_min": 1500,  # minimum peak pulse power dissipation, TP = 1 ms
    "p_m_av": 5.0,  # steady state power dissipation at TL = 75 C
    "tj_range": (-55, 150),
    "tstg_range": (-55, 150),
    "ifsm_max": None,  # 200 A / 8.3 ms and VF 3.5 V at 100 A apply to unidirectional parts only
    "capacitance": None,  # only a typical curve (not transcribed)
    # Package and land pattern, page 3
    "body": {"length": (6.60, 7.11), "width": (5.59, 6.22), "height": (2.00, 2.62), "lead_span": (7.75, 8.13)},
    "land": {"gap_max": 4.69, "pad_width_min": 3.07, "pad_length_min": 1.52},
    "source": {
        "document": DOC,
        "url": "https://www.bourns.com/docs/Product-Datasheets/SMCJ.pdf",
        "limits": "Electrical Characteristics, page 1",
        "electrical": "Electrical Characteristics table, page 2, row SMCJ36A / SMCJ36CA",
        "package": "Product Dimensions and Recommended Footprint, page 3",
    },
}

NOTES = """
SMCJ36CA = bidirectional version of the SMCJ36A (suffix CA: 5 % tolerance, bidirectional), marking BFP.

Row of the electrical characteristics table (TA = 25 C):
working peak reverse voltage 36 V; breakdown VBR 40.0 V min / 44.2 V max at IT = 1 mA; maximum reverse
leakage 1 uA at VRWM; maximum clamping voltage 58.1 V at Ipp 25.9 A (10/1000 us: 58.1 V x 25.9 A =
1505 W) and 75.5 V at 129.5 A (8/20 us).

The neighbours in the table, for choosing: SMCJ30CA 33.3 / 36.8 V, 48.4 V at 31 A; SMCJ33CA 36.7 /
40.6 V, 53.3 V at 28.1 A.

Ratings: 1500 W minimum peak pulse power at TP = 1 ms (non-repetitive, derated above TA = 25 C per the
pulse derating curve); 5.0 W steady state at TL = 75 C; TJ -55 .. 150 C. The forward surge rating
(200 A) and VF apply to unidirectional parts only.

Land pattern (page 3): the two pads at most 4.69 mm apart, each at least 3.07 mm wide and 1.52 mm long;
body 6.60 - 7.11 mm x 5.59 - 6.22 mm, 7.75 - 8.13 mm over the leads. The same DO-214AB outline as the
Littelfuse SMCJ series.

The clamping voltage of 58.1 V is the maximum at the full 25.9 A pulse current. The data sheet gives no
clamping voltage at lower currents; between 1 mA and 25.9 A the voltage lies between VBR and Vc.

Not stated / not transcribed: the temperature coefficient of VBR (Littelfuse states 0.1 % per C typical
for the same series), junction capacitance (typical curve only), typical VBR.
"""
