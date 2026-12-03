"""Micro Commercial Components BAV21W (250 V, 200 mA switching diode, SOD-123; board MPN BAV21W-TP): ratings.

Source: MCC data sheet "BAV19W, BAV20W, BAV21W", Rev. 3-6, 06/17/2021 (4 pages),
https://www.mccsemi.com/pdf/Products/BAV19W-BAV21W(SOD-123).pdf (md5 982019da3c4f49b397ccfd7137e11756).
Tables transcribed; figures 1 and 2 read by eye from the PDF (see NOTES).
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

DOC = "Micro Commercial Components BAV19W, BAV20W, BAV21W data sheet, Rev. 3-6 (06/17/2021)"

PINS = ()

# Units: V, A, F, s, W, C/W. TA = 25 C unless noted.
RATINGS = {
    "type": "switching diode",
    "package": "SOD-123",
    "polarity": "cathode band",
    "marking": "T3",
    # Maximum ratings table, row BAV21W
    "vrrm": 250,  # peak repetitive reverse voltage
    "vr_rms": 141,
    "vr_max": 200,  # continuous reverse voltage
    "if_max": 0.250,  # forward current
    "if_av_max": 0.200,  # average rectified forward current
    "ifrm_max": 0.625,  # repetitive peak forward current, f > 50 Hz
    "ifsm_max": 1.0,  # non-repetitive peak forward surge current, t < 1 s
    "ptot_max": 0.410,  # TA = 25 C
    "rth_ja": 305,
    "tj_range": (-55, 150),
    # Electrical characteristics table
    "vf_max": (
        (0.1, 1.0),
        (0.2, 1.25),
    ),  # (A, V): maximum forward voltage; no typical column
    "rf_typ": 5.0,  # dynamic forward resistance at IF = 10 mA
    "ir_max": 100e-9,  # at VR = 200 V
    "ir_max_tj100": 15e-6,  # at VR = 200 V, TJ = 100 C
    "cj_typ": 1.5e-12,  # VR = 0 V, f = 1 MHz
    "trr_max": 50e-9,  # IF = IR = 30 mA, Irr = 0.1 x IR, RL = 100 Ohm
    # Fig. 1 (typical instantaneous forward characteristics, 25 C), read by eye, +/-0.03 V
    "vf_curve": ((1e-3, 0.62), (10e-3, 0.75), (100e-3, 0.95)),  # (A, V)
    # Fig. 2 (typical reverse leakage against percent of rated reverse voltage), read by eye
    "ir_curve_25c": ((10, 2.5e-9), (40, 4.8e-9), (100, 7e-9)),  # (% of rated VR, A)
    "ir_curve_100c": ((10, 60e-9), (40, 100e-9), (100, 120e-9)),
    "source": {
        "document": DOC,
        "url": "https://www.mccsemi.com/pdf/Products/BAV19W-BAV21W(SOD-123).pdf",
        "limits": "Maximum Ratings table, page 1",
        "electrical": "Electrical Characteristics table, page 2",
        "curves": "Curve Characteristics, page 3 (figures 1 and 2)",
        "file": "downloaded on 2026-12-03, md5 982019da3c4f49b397ccfd7137e11756; not kept in this repository",
    },
}

NOTES = """
Board part BAV21W-TP: "-TP" = tape and reel (ordering information). Electrical data are those of the
BAV21W row: 250 V repetitive peak, 141 V RMS, 200 V continuous reverse voltage.

Forward voltage: the table has maxima only (1.0 V at 100 mA, 1.25 V at 200 mA). The model in diodes.py
is fitted to the typical curve of Fig. 1 at 25 C: 1 mA at 0.62 V, 10 mA at 0.75 V, 100 mA at 0.95 V,
each read by eye from a logarithmic plot (+/-0.03 V). Its slope at 10 mA is 5.6 Ohm against the table's
5 Ohm typical.

Leakage: 100 nA maximum at 200 V and 25 C, 15 uA maximum at 200 V and TJ = 100 C. Fig. 2 (typical) has
2.5 nA at 10 % of the rated voltage rising to 7 nA at 100 % at 25 C, and 60 nA to 120 nA at 100 C.

Reverse recovery: 50 ns maximum (IF = IR = 30 mA, Irr = 0.1 x IR, RL = 100 Ohm); the model uses it as
the transit time. Capacitance 1.5 pF typical at 0 V (Fig. 5 falls to about 0.6 pF at 100 V).

Not stated: a breakdown voltage (the model breaks down at 275 V, a tenth above the repetitive peak
rating: an assumption, and no circuit should rely on it), typical forward voltage in a table.
Figures 3, 4 and 5 were not used.
"""
