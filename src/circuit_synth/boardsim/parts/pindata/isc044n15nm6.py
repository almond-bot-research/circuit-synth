"""Infineon ISC044N15NM6 (150 V, 4.4 mOhm N-channel power MOSFET, PG-TSON-8): ratings.

Source: Infineon "OptiMOS 6 Power-Transistor, 150 V, ISC044N15NM6", Final datasheet, Revision 2.0,
2024-04-23 (the PDF in the part directory of the design repository; see ``source`` below).  Tables
transcribed from the text; diagrams 3, 4, 7, 11 and 12 read from the vector paths of the PDF pages.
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

DOC = "Infineon ISC044N15NM6 Final datasheet, Revision 2.0, 2024-04-23"

PINS = ()

# Units: V, A, ohm, F, C, s, W, K/W. Tj = 25 C unless noted. Tuples are (min, typ, max); None where the
# data sheet has no entry.
RATINGS = {
    "type": "N-channel power MOSFET",
    "package": "PG-TSON-8 (5 x 6 mm)",
    "marking": "04415N6",
    "pinout": {"S": (1, 2, 3), "G": (4,), "D": (5, 6, 7, 8)},  # page 1
    # Table 1, key performance parameters
    "vds_max": 150,
    "rds_on_max": 4.4e-3,
    "id_max": 156,
    "qoss_typ": 163e-9,
    "qg_typ": 55e-9,  # 0 V to 10 V
    "qrr_typ": 137e-9,
    # Table 2, maximum ratings (TA = 25 C unless noted)
    "id_max_tc25": 156,  # VGS = 10 V, TC = 25 C
    "id_max_tc100": 111,  # VGS = 10 V, TC = 100 C
    "id_max_tc100_8v": 103,  # VGS = 8 V, TC = 100 C
    "id_max_board": 17.1,  # VGS = 10 V, TA = 25 C, RthJA = 50 K/W
    "id_pulse_max": 624,  # TC = 25 C (see Diagram 3)
    "ias_max": 50,  # avalanche current, single pulse
    "eas_max": 1050e-3,  # single pulse, ID = 15 A, RGS = 25 ohm
    "vgs_max": 20,  # -20 V to +20 V
    "ptot_max": 250,  # TC = 25 C
    "ptot_max_board": 3.0,  # TA = 25 C, RthJA = 50 K/W
    "tj_range": (-55, 175),
    # Table 3, thermal characteristics
    "rth_jc_bottom": (None, None, 0.59),
    "rth_jc_top": (None, None, 20),
    "rth_ja": (None, None, 50),  # 6 cm2 cooling area
    # Table 4, static characteristics
    "v_br_dss": (150, None, None),  # VGS = 0 V, ID = 1 mA
    "vgs_th": (3.0, 3.5, 4.0),  # VDS = VGS, ID = 140 uA
    "idss_25c": (None, 0.1e-6, 1e-6),  # VDS = 120 V, VGS = 0 V
    "idss_125c": (None, 10e-6, 100e-6),
    "igss": (None, 10e-9, 100e-9),  # VGS = 20 V
    "rds_on_15v": (None, 3.5e-3, 4.2e-3),  # VGS = 15 V, ID = 50 A
    "rds_on_10v": (None, 3.8e-3, 4.4e-3),  # VGS = 10 V, ID = 50 A
    "rds_on_8v": (None, 4.3e-3, 5.1e-3),  # VGS = 8 V, ID = 25 A
    "rg": (None, 0.86, 1.29),
    "gfs": (48, 97, None),  # |VDS| >= 2 |ID| RDS(on)max, ID = 50 A
    # Table 5, dynamic characteristics (VGS = 0 V, VDS = 75 V, f = 1 MHz)
    "ciss": (None, 3900e-12, 5100e-12),
    "coss": (None, 1200e-12, 1600e-12),
    "crss": (None, 16e-12, 24e-12),
    "td_on": 15e-9,  # typ; VDD = 75 V, VGS = 10 V, ID = 25 A, RG,ext = 1.6 ohm
    "tr": 7e-9,
    "td_off": 20e-9,
    "tf": 10e-9,
    # Table 6, gate charge (VDD = 75 V, ID = 25 A, VGS = 0 to 10 V)
    "qgs": (None, 21e-9, 27e-9),
    "qg_th": (None, 13.6e-9, None),
    "qgd": (None, 12.5e-9, 18.8e-9),
    "qsw": (None, 19.5e-9, None),
    "qg": (None, 55e-9, 72e-9),
    "v_plateau": 5.3,
    "qg_sync": (None, 46e-9, None),  # VDS = 0.1 V, VGS = 0 to 10 V
    "qoss": (None, 163e-9, 212e-9),  # VDD = 75 V, VGS = 0 V
    # Table 7, reverse diode
    "is_max": 156,  # TC = 25 C
    "is_pulse_max": 624,
    "vsd": (None, 0.83, 1.0),  # VGS = 0 V, IF = 50 A
    "trr": (None, 33e-9, 66e-9),  # VR = 75 V, IF = 25 A, diF/dt = 500 A/us
    "qrr": (None, 137e-9, 274e-9),
    "source": {
        "document": DOC,
        "limits": "Table 2 (maximum ratings)",
        "electrical": "Tables 4 to 7",
        "soa": "Diagram 3 (TC = 25 C, D = 0, parameter tp: 1 us, 10 us, 100 us, 1 ms, 10 ms, DC)",
        "zth": "Diagram 4 (single pulse and duty cycles 0.01 to 0.5)",
        "file": "packages/input_protection/parts/Infineon_ISC044N15NM6/ISC044N15NM6ATMA1.pdf in the designs repo (md5 66b04031c7a56acbe46086e215c2d5f6)",
    },
}

NOTES = """
Ordering code ISC044N15NM6ATMA1. Pins 1 to 3 source, 4 gate, 5 to 8 drain.

Safe operating area at TC = 25 C (Diagram 3), read from the PDF's vector paths. The frame of the diagram
gives the axes (1 V to 1000 V, 10 mA to 1000 A); each curve is a chain of straight segments on the
log-log axes, and the vertices below reproduce every point of the paths to 0.03 % (VDS V, ID A):
  1 us:    (6.39, 624), (85.7, 624), (92.3, 602), (150, 371)
  10 us:   (6.39, 624), (15.6, 624), (16.8, 615), (115, 89.3), (124, 81.4), (150, 55.8)
  100 us:  (5.12, 500), (5.51, 525), (32.7, 88.6), (35.2, 80.3), (150, 4.42)
  1 ms:    (2.83, 276), (3.04, 287), (9.97, 87.6), (10.7, 80.4), (150, 0.412)
  10 ms:   (1.81, 176), (3.8, 83.6), (4.09, 74.8), (150, 0.0557)
  DC:      (1.56, 153), (1.68, 149), (3.04, 82.2), (3.28, 72.9), (150, 0.0348)
Below each first point the diagram follows the RDS(on) line (97.75 A at 1 V: 10.2 mOhm).

The same diagram as a table (A):
  VDS     10 us    100 us   1 ms     10 ms    DC
  20 V    515      145      23.2     3.14     1.96
  40 V    258      62.2     5.8      0.784    0.49
  60 V    172      27.6     2.58     0.348    0.218
  100 V   103      9.95     0.928    0.125    0.0784

Thermal impedance junction to case, single pulse (Diagram 4; tp s, K/W): 1 us 0.0027, 10 us 0.0146,
100 us 0.0518, 1 ms 0.172, 10 ms 0.471, 20.9 ms 0.569, 47.9 ms 0.599, from 83 ms on 0.6 (Table 3:
0.59 K/W max).

Transfer characteristic (Diagram 7, typical, 25 C; VGS V, ID A): 4.5 0.212, 4.8 1.66, 5.0 6.10,
5.3 19.9, 5.5 33.8, 6.0 85.0, 6.5 157, 7.0 249, 7.5 357. From 5.0 V up the points lie on
sqrt(ID) = 6.75 x (VGS - 4.634). Output characteristic (Diagram 5) at VDS = 5 V: 6 A with a 5 V gate,
83.8 A at 6 V, 245 A at 7 V, 469 A at 8 V, 617 A at 10 V.

Capacitances against VDS (Diagram 11, typical, pF):
  VDS     1 V    5 V    10 V   20 V   40 V   50 V   60 V   75 V   100 V  150 V
  Ciss    4464                                             3898
  Coss    4145          2956   2499          1756          1217   516
  Crss    582    433    301    152    48            22.8   16.5          10.8

Body diode (Diagram 12, typical, 25 C): 0.670 V at 1 A, 0.744 V at 10 A, 0.784 V at 25 A, 0.825 V at
50 A, 0.889 V at 100 A, 1.097 V at 300 A.

Not transcribed: Diagrams 1 and 2 (power dissipation and drain current against the case temperature),
6, 8 and 9 (on resistance), 10 (threshold against temperature), 13 (avalanche), 14 (gate charge; its
values are in Table 6) and 15 (minimum breakdown voltage against temperature).
"""
