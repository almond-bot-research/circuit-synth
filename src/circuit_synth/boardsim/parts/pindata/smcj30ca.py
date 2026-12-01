"""Littelfuse SMCJ30CA (1500 W bidirectional TVS diode, DO-214AB / SMC): ratings.

Source: Littelfuse "TVS Diodes Datasheet, SMCJ Series, Surface Mount - 1500W", copyright 2025,
footer "Revised: JC. 02/27/25 v.2".

Provenance (please read): three attempts to download the PDF from littelfuse.com for this task were
refused by the server ("Access Denied"). The values below were therefore taken from a copy of the same
Littelfuse data sheet that an earlier session had already saved in the scratchpad
(scratchpad/verify/power_bb/dl_smcj/a.pdf, 746568 bytes; text in work_power/smcj_local_copy.txt) and
that carries the Littelfuse copyright and revision footer quoted above. It was not re-fetched from the
manufacturer by me.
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

DOC = "Littelfuse SMCJ Series TVS Diodes Datasheet (SMCJ30CA), revised 02/27/25 v.2"

PINS = ()

# Units: V, A, W, C/W. TA = 25 C unless noted.
RATINGS = {
    "type": "TVS diode, bidirectional",
    "package": "DO-214AB (SMC)",
    "marking": "BFK",  # bidirectional marking code (unidirectional SMCJ30A: GFK)
    "polarity": "bidirectional: no polarity",
    # Electrical characteristics table, row SMCJ30A / SMCJ30CA
    "v_standoff": 30.0,  # reverse stand-off voltage VR
    "v_br": (
        33.30,
        None,
        36.80,
    ),  # breakdown voltage VBR (min, typ, max) at IT; typ not stated
    "i_test": 1e-3,  # test current IT for VBR
    "v_clamp_max": 48.4,  # maximum clamping voltage VC at Ipp
    "i_pp": 31.0,  # maximum peak pulse current Ipp, 10/1000 us waveform
    "ir_max": 1e-6,  # maximum reverse leakage IR at VR (30 V)
    "v_br_tempco_typ": 0.001,  # per C: VBR(TJ) = VBR(25 C) x (1 + aT x (TJ - 25)), aT typ 0.1 %
    # Maximum ratings and thermal characteristics
    "p_pp_max": 1500,  # peak pulse power, 10/1000 us, single-die parts, non-repetitive
    "p_d_max": 6.5,  # power dissipation on infinite heat sink at TL = 50 C
    "tj_range": (-65, 150),
    "tstg_range": (-65, 175),
    "rth_jl_typ": 15,  # typical, junction to lead
    "rth_ja_typ": 75,  # typical, junction to ambient
    "ifsm_max": None,  # 200 A / 8.3 ms and VF 3.5 V at 100 A apply to unidirectional parts only
    "capacitance": None,  # only a typical curve versus VBR (not transcribed)
    "source": {
        "document": DOC,
        "file": "local copy scratchpad/verify/power_bb/dl_smcj/a.pdf (my own downloads were refused 3 times)",
        "limits": "Maximum Ratings and Thermal Characteristics table, page 1",
        "electrical": "Electrical Characteristics table, page 2, row SMCJ30A / SMCJ30CA",
        "tempco": "Features & Benefits list, page 1",
    },
}

NOTES = """
SMCJ30CA = bidirectional version of the SMCJ30A (suffix CA), marking BFK.

Row of the electrical characteristics table (TA = 25 C):
stand-off VR 30.0 V; breakdown VBR 33.30 V min / 36.80 V max at IT = 1 mA; maximum clamping voltage
VC 48.4 V at Ipp 31.0 A; maximum reverse leakage 1 uA at VR. The Ipp / VC pair is for the 10/1000 us
waveform (1500 W peak pulse power: 48.4 V x 31.0 A = 1500 W).

Ratings: 1500 W peak pulse power at 10/1000 us (non-repetitive, derated above TJ = 25 C per Fig. 3; duty
cycle 0.01 %), mounted on 8.0 mm x 8.0 mm copper pads; 6.5 W on an infinite heat sink at TL = 50 C;
TJ -65 .. 150 C. The forward surge rating (200 A) and VF (3.5 V at 100 A) are stated for
unidirectional parts only and do not apply to the CA type.

Breakdown voltage rises with temperature: VBR(TJ) = VBR(25 C) x (1 + aT x (TJ - 25)), aT typically 0.1 %
per C (features list).

The clamping voltage of 48.4 V is the maximum at the full 31 A pulse current. The data sheet gives no
clamping voltage at lower currents; between 1 mA and 31 A the voltage lies between VBR and VC.

Download: three attempts on littelfuse.com (plain request, browser-like headers with referer, alternate
URL form) all returned an "Access Denied" page, so the file was not fetched by me. The numbers were read
from the local copy named above and agree with the excerpt of the Littelfuse product page that a web
search returned (30 V stand-off, 33.3 V minimum breakdown, 48.4 V clamp, 31 A).

Not stated / not transcribed: junction capacitance (typical curve only), clamping voltage for other
waveforms such as 8/20 us, typical VBR.
"""
