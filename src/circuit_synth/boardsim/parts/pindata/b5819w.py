"""Good-Ark Semiconductor B5819W (1 A, 40 V surface-mount Schottky rectifier, SOD-123): ratings.

Source: Good-Ark Semiconductor "B5817W thru B5819W Surface Mount Schottky Rectifiers", document
Doc.USB581xWxSX5.2, Oct. 2022. Downloaded from the manufacturer:
https://goodarksemi.com/docs/datasheets/schottky_rectifiers/B581xW.pdf
(saved as work_power/dl/goodark_B581xW.pdf, text in work_power/goodark_B581xW.txt).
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

DOC = "Good-Ark Semiconductor Doc.USB581xWxSX5.2 (B5817W thru B5819W), Oct. 2022"

PINS = ()

# Units: V, A, F, W, C/W. Values are for the B5819W column of the data sheet.
RATINGS = {
    "type": "Schottky rectifier",
    "package": "SOD-123",
    "polarity": "marking band denotes cathode",
    # Maximum ratings and thermal characteristics (TA = 25 C)
    "vr_max": 40,  # VRRM, maximum repetitive peak reverse voltage
    "vrms_max": 28,  # maximum RMS voltage
    "vdc_max": 40,  # maximum DC blocking voltage
    "if_avg_max": 1.0,  # maximum average forward rectified current (symbol printed "IFM")
    "ifsm_max": 9,  # 8.3 ms single half sine-wave
    "ptot_max": 0.500,  # power dissipation; Figure 4 derates linearly from 25 C to 0 at 150 C
    "tstg_range": (-50, 150),  # "operating and storage temperature range", symbol TSTG
    "rth_ja_typ": 250,  # typical, junction to ambient
    "rth_jc_typ": 350,  # typical, junction to case, AS PRINTED (larger than RthJA: see NOTES)
    # Electrical characteristics (TA = 25 C)
    "vf": {  # (typ, max); typ not stated in the table
        "1A": (None, 0.550),
        "3A": (None, 0.900),
    },
    "v_br": {
        "1mA": 40
    },  # printed as "Maximum Reverse Breakdown Voltage", VR at IR = 1 mA
    "ir": {"40V": (None, 1.0e-3)},  # (typ, max) at VR = 40 V, TA = 25 C
    "cj_typ": 120e-12,  # VR = 4.0 V, f = 1 MHz
    # Typical curves, Figure 1 and Figure 2. The figures are bitmap images in the PDF, so these points
    # were READ BY EYE from the rendered page: reverse current within about +-30 %, forward voltage
    # within about +-0.05 V. The curves are for the B5817W..B5819W family (no per-type curves).
    "ir_typ_curve": {
        "conditions": "typical, Figure 2 Reverse Characteristics",
        "uncertainty": "+-30 % (read by eye from a bitmap, log axis)",
        "25C": [(1, 5e-6), (20, 10e-6), (30, 15e-6), (40, 30e-6)],  # (VR in V, IR in A)
        "100C": [(1, 0.4e-3), (10, 0.8e-3), (20, 1.0e-3), (30, 1.5e-3), (40, 2.5e-3)],
    },
    "vf_typ_curve": {
        "conditions": "typical, Figure 1 Forward Characteristics",
        "uncertainty": "+-0.05 V (read by eye from a bitmap)",
        "25C": [(0.1, 0.30), (1.0, 0.45)],  # (IF in A, VF in V)
        "100C": [(0.1, 0.24), (1.0, 0.40)],
    },
    "source": {
        "document": DOC,
        "url": "https://goodarksemi.com/docs/datasheets/schottky_rectifiers/B581xW.pdf",
        "limits": "Maximum Ratings and Thermal Characteristics table, page 1",
        "electrical": "Electrical Characteristics table, page 1",
        "ir_typ_curve": "Figure 2 Reverse Characteristics, page 2 (read by eye)",
        "vf_typ_curve": "Figure 1 Forward Characteristics, page 2 (read by eye)",
    },
}

NOTES = """
Source: fetched from the manufacturer web site (goodarksemi.com) on the first attempt; 3 pages.

Polarity: marking band denotes cathode. The data sheet does not number the pins.

Table values for the B5819W: VRRM 40 V, VRMS 28 V, VDC 40 V, average forward current 1.0 A, surge 9 A
(8.3 ms half sine), VF max 0.550 V at 1.0 A and 0.900 V at 3.0 A, reverse current max 1.0 mA at 40 V
(all at TA = 25 C), junction capacitance 120 pF typ at 4.0 V.

Leakage: the guaranteed reverse current is 1.0 mA at 40 V and 25 C, which is high for a Schottky of this
size; the typical curve is far lower at 25 C (about 30 uA at 40 V) but reaches about 1 mA at 20 V and
2.5 mA at 40 V at TA = 100 C (typical, read by eye). No maximum is given at elevated temperature.

Oddities in the data sheet, transcribed as printed:
- "Typical thermal resistance, junction to case" 350 C/W is LARGER than junction to ambient 250 C/W.
  One of the two is probably wrong; neither is used as a limit here.
- The breakdown row is titled "Maximum Reverse Breakdown Voltage" (40 V at IR = 1 mA); it reads as the
  voltage reached at 1 mA, i.e. the same point as the 1.0 mA maximum reverse current at 40 V.
- The average forward current symbol is printed "IFM".
- The temperature range row is labelled "Operating and Storage Temperature Range" with the symbol TSTG
  only (-50 to +150 C); no separate maximum junction temperature is given.

Not stated: typical VF in the table, IR maximum at temperature, reverse recovery, pin numbering.
"""
