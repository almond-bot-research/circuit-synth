"""Littelfuse SMDJ36CA (3000 W bidirectional TVS diode, DO-214AB / SMC): ratings.

Source: Littelfuse "SMDJ Series" TVS diode data sheet, revised 10/29/20 (6 pages),
https://m.littelfuse.com/~/media/electronics/datasheets/tvs_diodes/littelfuse_tvs_diode_smdj_datasheet.pdf.pdf
Tables and notes transcribed; figures 2, 5 and 6 read by eye from the PDF (see NOTES).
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

DOC = "Littelfuse SMDJ Series TVS Diodes data sheet (SMDJ36CA), revised 10/29/20"

PINS = ()

# Units: V, A, W, C/W, mm. TA = 25 C unless noted.
RATINGS = {
    "type": "TVS diode, bidirectional",
    "package": "DO-214AB (SMC)",
    "marking": "DFP",  # bidirectional marking code (unidirectional SMDJ36A: PFP)
    "polarity": "bidirectional: no polarity (the colour band marks the cathode of unidirectional parts only)",
    # Electrical characteristics table, row SMDJ36A / SMDJ36CA
    "v_standoff": 36.0,  # reverse stand-off voltage VR
    "v_br": (40.00, None, 44.20),  # breakdown voltage VBR (min, typ, max) at IT; typ not stated
    "i_test": 1e-3,  # test current IT for VBR
    "v_clamp_max": 58.1,  # maximum clamping voltage VC at Ipp, 10/1000 us
    "i_pp": 51.6,  # maximum peak pulse current Ipp, 10/1000 us
    "v_clamp_max_8_20": 75.06,  # maximum clamping voltage VC at Ipp, 8/20 us
    "i_pp_8_20": 258.0,  # maximum peak pulse current Ipp, 8/20 us
    "ir_max": 2e-6,  # maximum reverse leakage IR at VR (36 V)
    "v_br_tempco_max": 0.00098,  # per C: maximum temperature coefficient of VBR, 0.098 %/C (features list: typical 0.1 %)
    # Maximum ratings and thermal characteristics
    "p_pp_max": 3000,  # peak pulse power, 10/1000 us, single-die parts, non-repetitive
    "p_d_max": 6.5,  # power dissipation on infinite heat sink at TL = 50 C
    "tj_range": (-65, 150),
    "tstg_range": (-65, 175),
    "rth_jl_typ": 15,  # typical, junction to lead
    "rth_ja_typ": 75,  # typical, junction to ambient
    "ifsm_max": None,  # 300 A / 8.3 ms and VF 3.5 V at 100 A apply to unidirectional parts only
    "capacitance": None,  # only a typical curve versus VBR (Fig. 5): about 2 nF at 0 V, 0.9 nF at VR, read by eye
    # Fig. 2, single die, read by eye: peak pulse power against pulse width, a straight line of slope -1/2
    "p_pp_curve": ((1e-6, 100e3), (10e-6, 30e3), (100e-6, 9.5e3), (1e-3, 3e3), (10e-3, 1e3)),  # (s, W)
    # Fig. 6, typical, read by eye: transient thermal impedance (the figure starts at 1 ms)
    "zth_curve": ((1e-3, 0.1), (10e-3, 0.35), (0.1, 1.3), (1.0, 5.0), (10.0, 22.0), (300.0, 75.0)),  # (s, C/W)
    # Dimensions table and drawing, page 5
    "body": {"length": (6.60, 7.11), "width": (5.59, 6.22), "height": (2.06, 2.62), "lead_span": (7.75, 8.13)},
    "lead": {"width": (2.90, 3.20), "foot": (0.76, 1.52)},
    "land": {"gap_max": 4.2, "pad_width_min": 3.3, "pad_length_min": 2.4},
    "source": {
        "document": DOC,
        "url": "https://m.littelfuse.com/~/media/electronics/datasheets/tvs_diodes/littelfuse_tvs_diode_smdj_datasheet.pdf.pdf",
        "limits": "Maximum Ratings and Thermal Characteristics table",
        "electrical": "Electrical Characteristics table, row SMDJ36A / SMDJ36CA",
        "tempco": "Electrical Characteristics table (maximum) and Features list (typical)",
        "package": "Dimensions table and drawing with the soldering pads, page 5",
        "curves": "Ratings and Characteristic Curves, pages 3 and 4",
        "file": "packages/input_protection/parts/Littelfuse_SMCJ30CA/SMDJ36CA.pdf in the designs repo (md5 ae9c7cac340f7ce9916d7a6365ab31c5)",
    },
}

NOTES = """
SMDJ36CA = bidirectional version of the SMDJ36A (suffix CA), marking DFP. A single-die part.

Row of the electrical characteristics table (TA = 25 C):
stand-off VR 36.0 V; breakdown VBR 40.00 V min / 44.20 V max at IT = 1 mA; maximum reverse leakage 2 uA
at VR; maximum temperature coefficient of VBR 0.098 % per C.

Clamping, two pulse shapes, each a MAXIMUM voltage at the MAXIMUM peak pulse current of that shape:
  10/1000 us:  58.1 V  at  51.6 A   (58.1 V x 51.6 A = 2998 W: the 3000 W rating)
  8/20 us:     75.06 V at 258.0 A   (19.4 kW)
The data sheet gives no clamping voltage at other currents and no V-I curve. In every row of the table
the 8/20 us current is 5 times the 10/1000 us current and the 8/20 us voltage 1.292 times the 10/1000 us
voltage, and the 10/1000 us voltage 1.314 times the highest VBR: the columns are a rule applied to the
series, not a measurement of each type.

Slope from the highest breakdown voltage to each point:
  10/1000 us:  (58.1  - 44.2) V /  51.6 A = 0.269 Ohm
  8/20 us:     (75.06 - 44.2) V / 258.0 A = 0.120 Ohm
  between the two points:  16.96 V / 206.4 A = 0.082 Ohm
The 1 ms pulse reads the higher slope because the junction heats during it and VBR rises with
temperature. The model in diodes.py takes the 10/1000 us slope, as the tool's other TVS models do: it
reads high for a pulse of microseconds (over 110 V at 258 A, where the data sheet's maximum is 75.06 V).

Ratings: 3000 W peak pulse power at 10/1000 us (single die; non-repetitive, derated above TJ = 25 C per
Fig. 3; repetition rate 0.01 %), mounted on 8.0 mm x 8.0 mm copper pads to each terminal; 6.5 W on an
infinite heat sink at TL = 50 C; TJ -65 .. 150 C; typical thermal resistance 15 C/W junction to lead,
75 C/W junction to ambient. The forward surge rating (300 A, 8.3 ms) and VF (3.5 V at 100 A) are stated
for unidirectional parts only and do not apply to the CA type.

Peak pulse power against pulse width (Fig. 2, single die, TJ initial = ambient; read by eye): about
100 kW at 1 us, 30 kW at 10 us, 9.5 kW at 0.1 ms, 3 kW at 1 ms, 1 kW at 10 ms: a straight line of slope
-1/2, power times the root of the width constant. The 8/20 us column (19.4 kW) lies on it at about 20 us.

Heating (Fig. 6, typical transient thermal impedance, read by eye): 0.1 C/W at 1 ms, the shortest time
drawn; 0.35 C/W at 10 ms. A 1 ms pulse of 3 kW therefore warms the junction by 200 C and more, which at
0.098 % per C is 9 V or more of the 13.9 V between the highest VBR and the 10/1000 us clamping voltage.
Each of the two table points is a pulse at the rating, so each contains about that much heat.

Capacitance (Fig. 5, typical against VBR, read by eye at 42 V): bidirectional about 2 nF at 0 V and
about 0.9 nF at VR.

Package (page 5): DO-214AB (SMC J-bend). Dimensions (mm, min - max): A lead width 2.90 - 3.20, B body
length 6.60 - 7.11, C body width 5.59 - 6.22, D height 2.06 - 2.62, E lead foot 0.76 - 1.52, F stand-off
- 0.203, G over the leads 7.75 - 8.13, H lead thickness 0.152 - 0.305. Solder pads: I pad width 3.3 min,
J and L pad length 2.4 min, K gap between the pads 4.2 max. Weight 0.21 g. "Color band denotes positive
end (cathode) except for bidirectional versions": the CA part has no band.

Not stated: typical VBR, typical clamping voltage, any clamping voltage away from the two table points.
Figures 1, 3, 4, 7 and 8 were not used (7 and 8 are for unidirectional parts).

Download: `cs parts datasheet SMDJ36CA` failed twice on the machine that wrote this record (HTTP 403
from littelfuse.com), and a direct request with browser headers was refused too. The tables were first
read from a web fetch of the URL; the figures and the revision from the PDF in the part dir named above,
whose row SMDJ36A / SMDJ36CA has the same figures.
"""
