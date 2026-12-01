"""Infineon BSC030N08NS5 (80 V, 3.0 mOhm N-channel power MOSFET, PG-TDSON-8): ratings.

Source: Infineon "OptiMOS 5 Power-Transistor, 80 V, BSC030N08NS5", Final datasheet, Revision 2.5,
2024-06-21 (revision history: 2024-07-09), fetched from infineon.com (the URL `cs parts search
N08NS5ATMA1` printed for BSC030N08NS5ATMA1).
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

DOC = "Infineon BSC030N08NS5 Final datasheet, Revision 2.5, 2024-06-21"

PINS = ()

# Units: V, A, ohm, F, C, s, W, K/W. Tj = 25 C unless noted. Tuples are (min, typ, max); None where the
# data sheet has no entry.
RATINGS = {
    "type": "N-channel power MOSFET",
    "package": "PG-TDSON-8 (SuperSO8, 5 x 6 mm), package group PG-TDSON-8-U08",
    "marking": "030N08NS",
    "pinout": {"S": (1, 2, 3), "G": (4,), "D": (5, 6, 7, 8)},  # page 1; the exposed pad is the drain
    # Table 1, key performance parameters
    "vds_max": 80,
    "rds_on_max": 3.0e-3,
    "id_max": 161,
    "qoss_typ": 73e-9,
    "qg_typ": 61e-9,  # 0 V to 10 V
    # Table 2, maximum ratings (TA = 25 C unless noted)
    "id_max_tc25": 161,  # VGS = 10 V, TC = 25 C
    "id_max_tc100": 100,  # VGS = 10 V, TC = 100 C
    "id_max_board": 22,  # VGS = 10 V, TC = 25 C, RthJA = 50 K/W
    "id_pulse_max": 644,  # TC = 25 C (see Diagram 3)
    "eas_max": 250e-3,  # single pulse, ID = 50 A, RGS = 25 ohm (see Diagram 13)
    "vgs_max": 20,  # -20 V to +20 V
    "ptot_max": 139,  # TC = 25 C
    "ptot_max_board": 2.5,  # TA = 25 C, RthJA = 50 K/W
    "tj_range": (-55, 150),
    # Table 3, thermal characteristics
    "rth_jc_bottom": (None, 0.5, 0.9),
    "rth_jc_top": (None, None, 20),
    "rth_ja": (None, None, 50),  # 40 x 40 x 1.5 mm FR4 with 6 cm2 of 70 um copper for the drain, vertical, still air
    # Table 4, static characteristics
    "v_br_dss": (80, None, None),  # VGS = 0 V, ID = 1 mA
    "vgs_th": (2.2, 3.0, 3.8),  # VDS = VGS, ID = 95 uA
    "idss_25c": (None, 0.1e-6, 1e-6),  # VDS = 80 V, VGS = 0 V
    "idss_125c": (None, 10e-6, 100e-6),
    "igss": (None, 10e-9, 100e-9),  # VGS = 20 V
    "rds_on_10v": (None, 2.6e-3, 3.0e-3),  # VGS = 10 V, ID = 50 A
    "rds_on_6v": (None, 3.4e-3, 4.5e-3),  # VGS = 6 V, ID = 25 A
    "rg": (None, 1.6, 2.4),  # defined by design
    "gfs": (55, 110, None),  # |VDS| > 2 |ID| RDS(on)max, ID = 50 A
    # Table 5, dynamic characteristics (VGS = 0 V, VDS = 40 V, f = 1 MHz; defined by design)
    "ciss": (None, 4300e-12, 5600e-12),
    "coss": (None, 700e-12, 910e-12),
    "crss": (None, 32e-12, 56e-12),
    "td_on": 20e-9,  # typ; VDD = 40 V, VGS = 10 V, ID = 50 A, RG,ext = 3 ohm
    "tr": 12e-9,
    "td_off": 43e-9,
    "tf": 13e-9,
    # Table 6, gate charge (VDD = 40 V, ID = 50 A, VGS = 0 to 10 V)
    "qgs": (None, 20e-9, None),
    "qg_th": (None, 12e-9, None),
    "qgd": (None, 13e-9, 19.5e-9),
    "qsw": (None, 21e-9, None),
    "qg": (None, 61e-9, 76e-9),
    "v_plateau": 4.6,
    "qg_sync": (None, 52e-9, None),  # VDS = 0.1 V, VGS = 0 to 10 V
    "qoss": (None, 73e-9, 97e-9),  # VDD = 40 V, VGS = 0 V
    # Table 7, reverse diode
    "is_max": 126,  # TC = 25 C
    "is_pulse_max": 644,
    "vsd": (None, 0.9, 1.1),  # VGS = 0 V, IF = 50 A
    "trr": (None, 54e-9, 108e-9),  # VR = 40 V, IF = 50 A, diF/dt = 100 A/us
    "source": {
        "document": DOC,
        "limits": "Table 2 (maximum ratings), page 3",
        "electrical": "Tables 4 to 7, pages 5 and 6",
        "soa": "Diagram 3, page 7 (TC = 25 C, D = 0, parameter tp: 1 us, 10 us, 100 us, 1 ms, 10 ms, DC)",
        "zth": "Diagram 4, page 7 (single pulse and duty cycles 0.01 to 0.5; the time axis starts at 10 us)",
    },
}

NOTES = """
Same package outline and recommended land as the 60 V BSC028N06NS (both data sheets carry the outline
PG-TDSON-8-U08 and the same "recommended boardpads and apertures" figure): the pages agree word for word.

Against the BSC028N06NS (Revision 2.6): 80 V instead of 60 V; RDS(on) 2.6 / 3.0 mOhm instead of
2.3 / 2.8 mOhm; threshold 2.2 / 3.0 / 3.8 V at 95 uA instead of 2.1 / 2.8 / 3.3 V at 50 uA; Ciss
4300 / 5600 pF instead of 2700 / 3375 pF; Qg 61 nC instead of 37 nC; the same 4.6 V plateau; RthJC
0.9 K/W max instead of 1.5; Ptot 139 W instead of 100 W; ID,pulse 644 A instead of 548 A; EAS 250 mJ
instead of 100 mJ; and a junction limit of 150 C where the 60 V part has 175 C, so the diagram's
currents derate faster with the case temperature.

Safe operating area at TC = 25 C, read from the PDF's vector paths (A; BSC028N06NS / BSC030N08NS5):
  VDS    10 us        100 us       1 ms          10 ms          DC
  10 V   368 / 577    106 / 140    13.4 / 14.2   3.00 / 3.99    1.51 / 1.65
  20 V   184 / 288    40.7 / 37.7  3.36 / 3.54   0.751 / 0.995  0.377 / 0.411
  30 V   123 / 192    18.1 / 16.8  1.49 / 1.58   0.334 / 0.442  0.167 / 0.183
  58 V   58.5 / 75.4  4.84 / 4.49  0.400 / 0.421 0.0893 / 0.118 0.0448 / 0.0489
The 100 us line is 7 % lower above 12 V; every other line is higher. At a 60 C case the factors are
0.767 (175 C part) and 0.72 (150 C part): DC +2 %, 10 ms +24 %, 1 ms -1 %, 100 us -13 %, 10 us +47 %.

Diagram 7 (typical transfer characteristic, 25 C): 4.63 A at 4.0 V, 13.6 A at 4.2 V, 27.0 A at 4.4 V,
44.8 A at 4.6 V, 66.9 A at 4.8 V, 93.2 A at 5.0 V, 124 A at 5.2 V, 158 A at 5.4 V, 283 A at 6.0 V.
Diagram 8 (transconductance): 58 S at 14 A, 81 S at 28 A, 106 S at 50 A, 125 S at 70 A, 146 S at 98 A.
"""
