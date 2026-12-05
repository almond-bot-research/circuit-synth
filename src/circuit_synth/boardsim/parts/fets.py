"""MOSFETs: ratings from the data sheets and VDMOS fits to them.

Each ``vdmos`` table below is computed by :func:`.discrete.fit_vdmos` from
the numbers quoted next to it; ``tests/boardsim/test_models.py`` runs
every model at the data sheet's test conditions for the threshold and for
RDS(on) and compares.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from ..netlist import Board, Part
from .base import RailOut, register
from .discrete import DISCRETE_FIDELITY, Mosfet, fit_vdmos


@register
class BSC028N06NS(Mosfet):
    name = "BSC028N06NS"
    mpn = ("BSC028N06NS*",)
    doc = "Infineon BSC028N06NS Final datasheet, Revision 2.6, 2024-05-11"
    summary = "60 V, 2.8 mOhm N-channel power MOSFET (PG-TDSON-8)"
    fidelity = DISCRETE_FIDELITY
    ratings = {
        "vds_max": 60,  # Table 1; V(BR)DSS min at 1 mA
        "vgs_max": 20,  # Table 2
        "vgs_th": (2.1, 2.8, 3.3),  # Table 4: VDS = VGS, ID = 50 uA
        "vgs_th_id": 50e-6,
        "vgs_drive": 6.0,  # lowest VGS with a specified RDS(on) (Table 4: 4.2 mOhm max at 6 V)
        "rds_on": 2.3e-3,  # typ at VGS = 10 V, ID = 50 A; 2.8 mOhm max
        "rds_on_max": 2.8e-3,
        "ciss": 2700e-12,  # Table 5, VDS = 30 V; 3375 pF max
        "ciss_max": 3375e-12,
        "coss": 660e-12,
        "crss": 28e-12,
        "qg": 37e-9,  # Table 6
        "v_plateau": 4.6,
        "gfs": 100.0,  # typ at ID = 50 A (50 S min)
        "ptot_max": 100.0,  # TC = 25 degC
        "tj_max": 175.0,
        "rth_jc": 1.5,  # K/W max (0.9 typ), Table 3
        "eas_max": 100e-3,  # ID = 50 A
        "id_pulse_max": 548.0,
        # Diagram 3, safe operating area: TC = 25 degC, single pulse.  (VDS V, ID A) from the vector
        # paths of the data sheet's PDF page, about +/-2 %; log-log interpolation between points.
        "soa": {
            "tc": 25.0,
            "source": "Diagram 3 (safe operating area), TC = 25 degC, single pulse; points taken from the PDF's vector paths, +/-2 %",
            "curves": {
                1e-6: [
                    (5, 548),
                    (10, 548),
                    (20, 548),
                    (28.1, 548),
                    (30, 542),
                    (40, 417),
                    (50, 333),
                    (60, 278),
                ],
                1e-5: [
                    (2.95, 548),
                    (6.25, 548),
                    (10, 368),
                    (20, 184),
                    (30, 123),
                    (40, 91.9),
                    (50, 73.4),
                    (60, 54.6),
                ],
                1e-4: [
                    (2.44, 432),
                    (5, 211),
                    (10, 106),
                    (20, 40.7),
                    (30, 18.1),
                    (40, 10.2),
                    (50, 6.51),
                    (60, 4.52),
                ],
                1e-3: [
                    (1.27, 237),
                    (2, 151),
                    (5, 53.8),
                    (10, 13.4),
                    (20, 3.36),
                    (30, 1.49),
                    (40, 0.84),
                    (50, 0.538),
                    (60, 0.374),
                ],
                1e-2: [
                    (0.87, 162),
                    (1, 141),
                    (2, 70.5),
                    (5, 12.0),
                    (10, 3.0),
                    (20, 0.751),
                    (30, 0.334),
                    (40, 0.188),
                    (50, 0.12),
                    (60, 0.0834),
                ],
                "dc": [
                    (0.72, 135),
                    (1, 100),
                    (2, 37.7),
                    (5, 6.03),
                    (10, 1.51),
                    (20, 0.377),
                    (30, 0.167),
                    (40, 0.0942),
                    (50, 0.0603),
                    (60, 0.0419),
                ],
            },
        },
        # Diagram 4, maximum transient thermal impedance junction to case, single pulse: (tp s, ZthJC K/W)
        "zth_jc": [
            (1e-6, 0.009),
            (1e-5, 0.0408),
            (1e-4, 0.142),
            (1e-3, 0.496),
            (1e-2, 1.06),
            (1e-1, 1.5),
        ],
    }
    # Fit: kp and vto from the typical transfer curve (Diagram 7, 25 degC): 5.0 A at 4.0 V, 41.8 A at
    # 4.6 V, 86.1 A at 5.0 V lie on sqrt(ID) = 7.05 x (VGS - 3.68), i.e. kp = 99.4 A/V^2 (gfs 91.2 S at
    # 41.8 A; Diagram 8 shows 90.4 S at 40 A); ksubthres from 50 uA at 2.8 V.
    vdmos = fit_vdmos(
        vth=2.8,
        i_th=50e-6,
        gfs=91.2,
        i_gfs=41.8,
        v_plateau=4.6,
        rds_on=2.3e-3,
        vgs_on=10,
        ciss=2700e-12,
        coss=660e-12,
        crss=28e-12,
        v_cap=30,
        rg=1.3,
        vsd=(0.9, 50),
    )


@register
class BSC030N08NS5(Mosfet):
    name = "BSC030N08NS5"
    mpn = ("BSC030N08NS5*",)
    doc = "Infineon BSC030N08NS5 Final datasheet, Revision 2.5, 2024-06-21"
    summary = "80 V, 3.0 mOhm N-channel power MOSFET (PG-TDSON-8)"
    fidelity = DISCRETE_FIDELITY
    ratings = {
        "vds_max": 80,  # Table 1; V(BR)DSS min at 1 mA (Table 4)
        "vgs_max": 20,  # Table 2
        "vgs_th": (2.2, 3.0, 3.8),  # Table 4: VDS = VGS, ID = 95 uA
        "vgs_th_id": 95e-6,
        "vgs_drive": 6.0,  # lowest VGS with a specified RDS(on) (Table 4: 3.4 mOhm typ, 4.5 mOhm max at 6 V, 25 A)
        "rds_on": 2.6e-3,  # typ at VGS = 10 V, ID = 50 A; 3.0 mOhm max
        "rds_on_max": 3.0e-3,
        "ciss": 4300e-12,  # Table 5, VDS = 40 V; 5600 pF max
        "ciss_max": 5600e-12,
        "coss": 700e-12,  # 910 pF max
        "crss": 32e-12,  # 56 pF max
        "qg": 61e-9,  # Table 6: 0 to 10 V at 40 V, 50 A; 76 nC max
        "v_plateau": 4.6,
        "gfs": 110.0,  # typ at ID = 50 A (55 S min)
        "ptot_max": 139.0,  # TC = 25 degC
        "tj_max": 150.0,  # Table 2 (the 60 V BSC028N06NS: 175 degC)
        "rth_jc": 0.9,  # K/W max (0.5 typ), Table 3
        "eas_max": 250e-3,  # ID = 50 A, RGS = 25 Ohm
        "id_pulse_max": 644.0,
        # Diagram 3, safe operating area: TC = 25 degC, single pulse.  (VDS V, ID A): the vertices of the
        # curves in the vector paths of the data sheet's PDF page, about +/-2 %; the curves are straight
        # lines between them on the diagram's log-log axes, which is how they are interpolated.  Read with
        # the same frame as the BSC028N06NS page, where it returns that model's points (DC: 1.507 A at
        # 10 V, 0.1675 A at 30 V; plateau 548 A).  Below each first point the diagram follows its RDS(on)
        # line (5.35 mOhm).
        "soa": {
            "tc": 25.0,
            "source": "Diagram 3 (safe operating area), TC = 25 degC, single pulse; points taken from the PDF's vector paths, +/-2 %",
            "curves": {
                1e-6: [(3.45, 644), (43.8, 644), (53.3, 539), (80, 359)],
                1e-5: [(3.45, 644), (8.26, 644), (9.12, 633), (43.8, 132), (80, 39.6)],
                1e-4: [(2.55, 476), (2.81, 498), (10.1, 139), (11.1, 123), (80, 2.36)],
                1e-3: [(1.41, 264), (1.56, 273), (3.1, 137), (3.42, 121), (80, 0.222)],
                1e-2: [(1.05, 197), (1.16, 191), (1.72, 129), (1.9, 111), (80, 0.0622)],
                "dc": [(0.866, 160), (1.16, 120), (1.56, 67.6), (80, 0.0257)],
            },
        },
        # Diagram 4, maximum transient thermal impedance junction to case, single pulse: (tp s, ZthJC K/W).
        # The diagram starts at 10 us.
        "zth_jc": [
            (1e-5, 0.0217),
            (1e-4, 0.0894),
            (1e-3, 0.294),
            (1e-2, 0.562),
            (1e-1, 0.896),
            (1.0, 0.9),
        ],
    }
    # Fit: kp and vto from the typical transfer curve (Diagram 7, 25 degC): 4.63 A at 4.0 V, 44.8 A at
    # 4.6 V, 93.2 A at 5.0 V, 158 A at 5.4 V lie on sqrt(ID) = 7.45 x (VGS - 3.70), i.e. kp = 111 A/V^2
    # (gfs 99.9 S at 44.8 A; Diagram 8 shows 106 S at 50 A, Table 4 110 S typ); ksubthres from 95 uA at
    # 3.0 V.  At a 6 V gate the square law gives more than the data sheet's 4.5 mOhm maximum: the model
    # is for gates driven to 10 V and for the linear region, not for RDS(on) at a low gate voltage.
    vdmos = fit_vdmos(
        vth=3.0,
        i_th=95e-6,
        gfs=99.9,
        i_gfs=44.8,
        v_plateau=4.6,
        rds_on=2.6e-3,
        vgs_on=10,
        ciss=4300e-12,
        coss=700e-12,
        crss=32e-12,
        v_cap=40,
        rg=1.6,
        vsd=(0.9, 50),
    )


@register
class NTMFS6H818NL(Mosfet):
    name = "NTMFS6H818NL"
    mpn = ("NTMFS6H818NL*",)
    doc = "onsemi NTMFS6H818NL data sheet (ELECTRICAL CHARACTERISTICS, page 2)"
    summary = "80 V, 3.2 mOhm logic-level N-channel power MOSFET (DFN5)"
    fidelity = DISCRETE_FIDELITY
    ratings = {
        "vds_max": 80,
        "vgs_max": 20,
        "vgs_th": (
            1.2,
            1.6,
            2.0,
        ),  # VGS = VDS, ID = 190 uA; no typical stated, the middle is used
        "vgs_th_id": 190e-6,
        "vgs_drive": 4.5,  # RDS(on) 4.1 mOhm max at 4.5 V
        "rds_on": 3.3e-3,  # typ at 4.5 V, 20 A (2.7 mOhm typ at 10 V)
        "rds_on_max": 4.1e-3,
        "ciss": 3844e-12,  # VDS = 40 V, typ only
        "coss": 484e-12,
        "crss": 21e-12,
        "qg": 31e-9,  # at VGS = 4.5 V, VDS = 40 V, ID = 50 A (64 nC at 10 V)
        "qgd": 11.2e-9,
        "v_plateau": 3.0,
        "gfs": 200.0,  # VDS = 8 V, ID = 50 A
        "rth_jc": 1.1,
        "tj_max": 175.0,
    }
    vdmos = fit_vdmos(
        vth=1.6,
        i_th=190e-6,
        gfs=200,
        i_gfs=50,
        v_plateau=3.0,
        rds_on=3.3e-3,
        vgs_on=4.5,
        ciss=3844e-12,
        coss=484e-12,
        crss=21e-12,
        v_cap=40,
        rg=1.0,
        vsd=(0.77, 20),
    )


@register
class BSS138P(Mosfet):
    name = "BSS138P"
    mpn = ("BSS138P*",)
    doc = "Nexperia BSS138P Product data sheet, Rev. 1, 2 November 2010"
    summary = "60 V, 360 mA N-channel MOSFET (SOT23)"
    fidelity = DISCRETE_FIDELITY
    ratings = {
        "vds_max": 60,  # Table 5
        "vgs_max": 20,
        "vgs_th": (0.9, 1.2, 1.5),  # Table 7: ID = 250 uA, VDS = VGS, 25 degC
        "vgs_th_id": 250e-6,
        "vgs_drive": 5.0,  # lowest VGS with a guaranteed RDS(on): 2 Ohm max at 5 V, 50 mA
        "vgs_off": 0.6,  # 0.3 V under the lowest threshold: three decades below the threshold current
        "rds_on": 1.0,  # typ at 5 V (0.9 Ohm typ at 10 V, 300 mA)
        "rds_on_max": 2.0,
        "ciss": 38e-12,  # VDS = 10 V; 50 pF max
        "coss": 7e-12,
        "crss": 4e-12,
        "gfs": 0.7,  # VDS = 10 V, ID = 200 mA
        "id_max": 0.36,
        "ptot_max": 0.35,
    }
    # No plateau voltage in the data sheet: kp from gfs at 200 mA (gfs^2 / 2 ID = 1.2 A/V^2), vto so
    # that the square law carries 200 mA at vto + 0.57 V, ksubthres from 250 uA at 1.2 V.
    vdmos = fit_vdmos(
        vth=1.2,
        i_th=250e-6,
        gfs=0.7,
        i_gfs=0.2,
        v_plateau=2.0,
        rds_on=1.0,
        vgs_on=5.0,
        ciss=38e-12,
        coss=7e-12,
        crss=4e-12,
        v_cap=10,
        rg=10,
        vsd=(0.75, 0.115),
    )


@register
class DMG1012T(Mosfet):
    name = "DMG1012T"
    mpn = ("DMG1012T*",)
    doc = "Diodes Incorporated DS31783 (DMG1012T), Rev. 8 - 2, February 2022"
    summary = "20 V, 630 mA N-channel MOSFET with a +/-6 V gate (SOT523)"
    fidelity = DISCRETE_FIDELITY
    ratings = {
        "vds_max": 20,
        "vgs_max": 6,  # VGSS +/-6 V; the gate's ESD diode is no clamp (note 5)
        "vgs_th": (
            0.5,
            0.75,
            1.0,
        ),  # VDS = VGS, ID = 250 uA; no typical stated, the middle is used
        "vgs_th_id": 250e-6,
        "vgs_drive": 1.8,  # RDS(on) 0.7 Ohm max at 1.8 V, 350 mA
        "vgs_off": 0.2,
        "rds_on": 0.4,  # typ at 2.5 V, 500 mA
        "rds_on_max": 0.5,
        "ciss": 60.67e-12,  # VDS = 16 V
        "coss": 9.68e-12,
        "crss": 5.37e-12,
        "gfs": 1.4,  # VDS = 10 V, ID = 400 mA
        "id_max": 0.63,
        "ptot_max": 0.28,
    }
    vdmos = fit_vdmos(
        vth=0.75,
        i_th=250e-6,
        gfs=1.4,
        i_gfs=0.4,
        v_plateau=1.6,
        rds_on=0.4,
        vgs_on=2.5,
        ciss=60.67e-12,
        coss=9.68e-12,
        crss=5.37e-12,
        v_cap=16,
        rg=10,
        vsd=(0.7, 0.15),
    )


@register
class AO3400A(Mosfet):
    name = "AO3400A"
    mpn = ("AO3400A*",)
    doc = "Alpha & Omega Semiconductor AO3400A data sheet, Rev 3, December 2011"
    summary = "30 V, 5.7 A N-channel MOSFET with RDS(on) stated at a 2.5 V gate (SOT23)"
    fidelity = DISCRETE_FIDELITY
    ratings = {
        "vds_max": 30,  # Absolute Maximum Ratings
        "vgs_max": 12,
        "vgs_th": (0.65, 1.05, 1.45),  # VDS = VGS, ID = 250 uA
        "vgs_th_id": 250e-6,
        "vgs_drive": 2.5,  # lowest VGS with a guaranteed RDS(on): 48 mOhm max at 2.5 V, 3 A
        "vgs_off": 0.35,  # 0.3 V under the lowest threshold
        "rds_on": 24e-3,  # typ at 2.5 V, 3 A (19 mOhm typ / 32 max at 4.5 V, 5 A)
        "rds_on_max": 48e-3,
        "ciss": 630e-12,  # VDS = 15 V
        "coss": 75e-12,
        "crss": 50e-12,
        "qg": 6e-9,  # VGS = 4.5 V, VDS = 15 V, ID = 5.7 A; 7 nC max
        "qgd": 1.8e-9,
        "v_plateau": 2.0,  # Figure 7, ID = 5.7 A
        "gfs": 33.0,  # VDS = 5 V, ID = 5.7 A
        "id_max": 5.7,  # TA = 25 degC; 4.7 A at 70 degC
        "id_pulse_max": 30.0,  # repetitive rating, limited by TJ(max) (note C)
        "ptot_max": 1.4,  # TA = 25 degC, t <= 10 s (note B)
        "tj_max": 150.0,
        "rth_ja": 125.0,  # steady state, maximum
    }
    # kp from gfs at 5.7 A (95.5 A/V^2), vto so that the square law carries 5.7 A at the 2.0 V plateau
    # of Figure 7: 34 A at a 2.5 V gate (Figure 1 shows 29 A). rd + rs make RDS(on) 24 mOhm at 2.5 V.
    vdmos = fit_vdmos(
        vth=1.05,
        i_th=250e-6,
        gfs=33.0,
        i_gfs=5.7,
        v_plateau=2.0,
        rds_on=24e-3,
        vgs_on=2.5,
        ciss=630e-12,
        coss=75e-12,
        crss=50e-12,
        v_cap=15,
        rg=3.0,
        vsd=(0.7, 1.0),
    )


@register
class ISC044N15NM6(Mosfet):
    name = "ISC044N15NM6"
    mpn = ("ISC044N15NM6*",)
    doc = "Infineon ISC044N15NM6 Final datasheet, Revision 2.0, 2024-04-23"
    summary = "150 V, 4.4 mOhm N-channel power MOSFET (PG-TSON-8)"
    fidelity = DISCRETE_FIDELITY
    ratings = {
        "vds_max": 150,  # Table 1; V(BR)DSS min at 1 mA (Table 4)
        "vgs_max": 20,  # Table 2
        "vgs_th": (3.0, 3.5, 4.0),  # Table 4: VDS = VGS, ID = 140 uA
        "vgs_th_id": 140e-6,
        "vgs_drive": 8.0,  # lowest VGS with a specified RDS(on) (Table 4: 4.3 mOhm typ, 5.1 mOhm max at 8 V, 25 A)
        "rds_on": 3.8e-3,  # typ at VGS = 10 V, ID = 50 A; 4.4 mOhm max
        "rds_on_max": 4.4e-3,
        "ciss": 3900e-12,  # Table 5, VDS = 75 V; 5100 pF max
        "ciss_max": 5100e-12,
        "coss": 1200e-12,  # 1600 pF max
        "crss": 16e-12,  # 24 pF max
        "qg": 55e-9,  # Table 6: 0 to 10 V at 75 V, 25 A; 72 nC max
        "v_plateau": 5.3,  # Table 6, at 25 A
        "gfs": 97.0,  # typ at ID = 50 A (48 S min)
        "ptot_max": 250.0,  # TC = 25 degC
        "tj_max": 175.0,  # Table 2
        "rth_jc": 0.59,  # K/W max, Table 3 (no typical stated)
        "eas_max": 1050e-3,  # ID = 15 A, RGS = 25 Ohm
        "id_pulse_max": 624.0,
        # Diagram 3, safe operating area: TC = 25 degC, single pulse.  (VDS V, ID A): the vertices of the
        # curves in the vector paths of the data sheet's PDF page; the curves are straight lines between
        # them on the diagram's log-log axes (worst deviation of these points from the paths 0.03 %; the
        # axes were calibrated on the frame, 1 V to 1000 V and 10 mA to 1000 A).  Below each first point
        # the diagram follows its RDS(on) line (10.2 mOhm).
        "soa": {
            "tc": 25.0,
            "source": "Diagram 3 (safe operating area), TC = 25 degC, single pulse; points taken from the PDF's vector paths, +/-2 %",
            "curves": {
                1e-6: [(6.39, 624), (85.7, 624), (92.3, 602), (150, 371)],
                1e-5: [
                    (6.39, 624),
                    (15.6, 624),
                    (16.8, 615),
                    (115, 89.3),
                    (124, 81.4),
                    (150, 55.8),
                ],
                1e-4: [
                    (5.12, 500),
                    (5.51, 525),
                    (32.7, 88.6),
                    (35.2, 80.3),
                    (150, 4.42),
                ],
                1e-3: [
                    (2.83, 276),
                    (3.04, 287),
                    (9.97, 87.6),
                    (10.7, 80.4),
                    (150, 0.412),
                ],
                1e-2: [(1.81, 176), (3.8, 83.6), (4.09, 74.8), (150, 0.0557)],
                "dc": [
                    (1.56, 153),
                    (1.68, 149),
                    (3.04, 82.2),
                    (3.28, 72.9),
                    (150, 0.0348),
                ],
            },
        },
        # Diagram 4, maximum transient thermal impedance junction to case, single pulse: (tp s, ZthJC K/W),
        # from the same vector paths.  The curve is flat from 48 ms on.
        "zth_jc": [
            (1e-6, 0.0027),
            (1e-5, 0.0146),
            (1e-4, 0.0518),
            (1e-3, 0.172),
            (1e-2, 0.471),
            (4.79e-2, 0.599),
            (1e-1, 0.6),
            (1.0, 0.6),
        ],
    }
    # Fit: kp and vto from the typical transfer curve (Diagram 7, 25 degC): 19.9 A at 5.3 V, 33.8 A at
    # 5.5 V, 85.0 A at 6.0 V, 157 A at 6.5 V, 249 A at 7.0 V lie on sqrt(ID) = 6.75 x (VGS - 4.63), i.e.
    # kp = 91 A/V^2 (gfs 60 S at 19.9 A; Table 4 has 97 S typ at 50 A, where the square law has 95 S);
    # ksubthres from 140 uA at 3.5 V.  Between the threshold and 5 V the model carries more than the
    # typical curve (0.48 A at 4.5 V where the curve has 0.21 A, 3.0 A at 4.8 V where it has 1.66 A):
    # the gate voltage it needs for a current of amps is up to 0.15 V low there.  At an 8 V gate the
    # model has 5.0 mOhm where the data sheet has 4.3 mOhm typ and 5.1 mOhm max: the model is for gates
    # driven to 10 V and for the linear region, not for RDS(on) at a low gate voltage.  The gate-drain
    # capacitance is that of fit_vdmos (16 pF, rising to 160 pF at no drain voltage); Diagram 11 has
    # 16.5 pF at 75 V, 48 pF at 40 V, 152 pF at 20 V and 582 pF at 1 V, so what a fast edge on the
    # drain couples into the gate at a low drain voltage is understated.
    vdmos = fit_vdmos(
        vth=3.5,
        i_th=140e-6,
        gfs=60.2,
        i_gfs=19.9,
        v_plateau=5.3,
        rds_on=3.8e-3,
        vgs_on=10,
        ciss=3900e-12,
        coss=1200e-12,
        crss=16e-12,
        v_cap=75,
        rg=0.86,
        vsd=(0.83, 50),
    )


@register
class BSC030P03NS3(Mosfet):
    name = "BSC030P03NS3"
    mpn = ("BSC030P03NS3*",)
    doc = "Infineon BSC030P03NS3 G data sheet, Rev. 2.1, 2009-11-16"
    summary = "-30 V, 3.0 mOhm P-channel power MOSFET (PG-TDSON-8)"
    fidelity = replace(
        DISCRETE_FIDELITY,
        captures=DISCRETE_FIDELITY.captures
        + (
            "in the netlist checks, the drain as a supply when the source is on one (a high-side switch): "
            "the source's range, with 0.1 V allowed at the low end",
        ),
        omits=DISCRETE_FIDELITY.omits
        + (
            "in the netlist checks, whether and when the gate turns the part on: the drain is a supply "
            "whenever the source is one",
        ),
    )
    kind = "pmos"
    channel = "p"
    # Magnitudes: the model is a P-channel VDMOS, voltages and currents are negative in the data sheet.
    ratings = {
        "vds_max": 30,  # V(BR)DSS min at -250 uA
        "vgs_max": 25,
        "vgs_th": (1.9, 2.5, 3.1),  # VDS = VGS, ID = -345 uA
        "vgs_th_id": 345e-6,
        "vgs_drive": 6.0,  # lowest VGS with a specified RDS(on): 4.6 mOhm max at -6 V, -50 A
        "rds_on": 2.3e-3,  # typ at -10 V, -50 A; 3.0 mOhm max
        "rds_on_max": 3.0e-3,
        "ciss": 10500e-12,  # VDS = -15 V; 14000 pF max
        "ciss_max": 14000e-12,
        "coss": 4690e-12,
        "crss": 350e-12,
        "qg": 140e-9,  # 0 to -10 V; 186 nC max
        "qgd": 19e-9,
        "v_plateau": 4.1,  # at -50 A
        "gfs": 93.0,  # typ at -30 A (47 S min)
        "ptot_max": 125.0,  # TC = 25 degC
        "tj_max": 150.0,
        "rth_jc": 1.0,  # K/W max
        "eas_max": 345e-3,
        "id_pulse_max": 200.0,
        # Diagram 3, safe operating area: TC = 25 degC, D = 0.  (|VDS| V, |ID| A) from the vector paths of the
        # data sheet's PDF page 4 (axes from its grid lines); log-log interpolation between points.
        "soa": {
            "tc": 25.0,
            "source": "Diagram 3 (safe operating area), TC = 25 degC, single pulse; points taken from the PDF's vector paths, +/-2 %",
            "curves": {
                1e-5: [(1.0, 200), (10, 200), (20, 200), (30, 200)],
                1e-4: [
                    (1.0, 200),
                    (10, 200),
                    (11.2, 182),
                    (12.6, 161),
                    (15.8, 109),
                    (17.8, 90.2),
                    (25.2, 49.7),
                    (28.2, 41.1),
                    (30, 36.9),
                ],
                1e-3: [
                    (1.0, 200),
                    (2.51, 200),
                    (2.83, 195),
                    (3.17, 174),
                    (3.55, 150),
                    (5.01, 83),
                    (5.61, 68.6),
                    (7.93, 38.1),
                    (8.93, 31.3),
                    (12.6, 17.4),
                    (14.1, 14.4),
                    (20, 7.97),
                    (22.4, 6.55),
                    (28.2, 4.42),
                    (30, 3.97),
                ],
                1e-2: [
                    (0.563, 120),
                    (1.59, 120),
                    (1.78, 104),
                    (2.0, 85.1),
                    (2.24, 70.4),
                    (3.55, 31.9),
                    (3.97, 26.4),
                    (5.61, 14.6),
                    (6.32, 12.1),
                    (8.93, 6.68),
                    (10, 5.52),
                    (14.1, 3.06),
                    (15.8, 2.53),
                    (22.4, 1.4),
                    (25.2, 1.16),
                    (28.2, 0.949),
                    (30, 0.853),
                ],
                "dc": [
                    (0.502, 99.7),
                    (1.12, 99.7),
                    (1.26, 88.4),
                    (1.42, 72.7),
                    (1.59, 60.1),
                    (2.24, 33.1),
                    (2.51, 27.4),
                    (3.55, 15.2),
                    (3.97, 12.6),
                    (5.61, 6.94),
                    (6.32, 5.73),
                    (8.93, 3.18),
                    (10, 2.63),
                    (14.1, 1.45),
                    (15.8, 1.2),
                    (25.2, 0.547),
                    (28.2, 0.45),
                    (30, 0.404),
                ],
            },
        },
        # Diagram 4, maximum transient thermal impedance, single pulse: (tp s, Zth K/W), from the PDF's vector paths
        "zth_jc": [
            (1e-5, 0.0177),
            (1e-4, 0.0615),
            (1e-3, 0.226),
            (1e-2, 0.584),
            (1e-1, 0.985),
            (1.0, 1.0),
        ],
    }
    # Fit: kp from the transconductance (93 S at 30 A: 144 A/V^2, which is 120 S at 50 A), vto from the gate
    # plateau (4.1 V at 50 A), ksubthres from 345 uA at 2.5 V, rd + rs from 2.3 mOhm at 10 V.
    vdmos = fit_vdmos(
        vth=2.5,
        i_th=345e-6,
        gfs=120.0,
        i_gfs=50.0,
        v_plateau=4.1,
        rds_on=2.3e-3,
        vgs_on=10,
        ciss=10500e-12,
        coss=4690e-12,
        crss=350e-12,
        v_cap=15,
        rg=3.1,
        vsd=(0.8, 50),  # 1.1 V max at 50 A; no typical stated
    )
    # P-channel: ngspice's VDMOS takes a negative threshold with "pchan"
    vdmos["vto"] = -vdmos["vto"]

    conversion = "switch"

    def rails(self, part: Part, an: Any) -> list[RailOut]:
        """The drain as a supply, when the source is on one: the part as a high-side switch.

        Without it the netlist checks do not know the net behind the switch as a rail, and every level and
        load on it is skipped.  Nothing is claimed when gate, drain or source is on more than one net, when
        the source is on no known rail, or when the drain is ground or a rail already.
        """
        nets = {
            name: {p.net for p in part.pins.values() if p.clean_name == name}
            for name in ("G", "D", "S")
        }
        if any(len(v) != 1 for v in nets.values()):
            return []
        src_net, out_net, gate = (next(iter(nets[k])) for k in ("S", "D", "G"))
        src = an.rails.get(src_net)
        if src is None or Board.is_ground(out_net) or out_net in an.rails:
            return []
        drop = 0.1  # 3 mOhm at the board's currents is millivolts; 0.1 V allowed at the low end
        return [
            RailOut(
                out_net,
                src.vmin - drop,
                src.vnom,
                src.vmax,
                src_net,
                f"{src_net} switched by {part.ref} {part.value} (P-channel, source on {src_net})",
                gate,
            )
        ]
