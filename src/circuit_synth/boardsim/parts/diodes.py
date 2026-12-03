"""Diodes, the LED, the bipolar transistor and the resettable fuse of the boards built so far.

The SPICE parameters are fits through the data sheet points quoted in each
``ratings`` table (:func:`.discrete.fit_diode`); ``tests/boardsim/test_models.py``
runs each model at one or more of those points.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from ..netlist import Part
from ..results import FAIL, MARGIN, PASS, STOPS, WARN, Result
from .base import register
from .discrete import DISCRETE_FIDELITY, Bjt, Diode, Led, Passive, fit_diode


@register
class B5819W(Diode):
    name = "B5819W"
    mpn = ("B5819W*",)
    doc = "Good-Ark Semiconductor Doc.USB581xWxSX5.2 (B5817W thru B5819W), Oct. 2022"
    summary = "40 V, 1 A Schottky rectifier (SOD-123)"
    fidelity = DISCRETE_FIDELITY
    ratings = {
        "vr_max": 40,  # VRRM
        "if_max": 1.0,  # average rectified current
        "ifsm": 9.0,  # 8.3 ms half sine
        "vf": [
            (0.1, 0.30, None),
            (1.0, 0.45, 0.55),
            (3.0, None, 0.90),
        ],  # (A, typ from Figure 1 read by eye +/-0.05 V, max from the table)
        "cj": 120e-12,  # typ at VR = 4 V
        "ptot_max": 0.5,
        "rth_ja": 250.0,
        # Reverse leakage: Figure 2 (typical, read by eye) shows about 15 uA at 30 V, 25 degC and
        # 1.5 mA at 30 V, 100 degC; the table's maximum is 1 mA at 40 V, 25 degC.
        "leak": (15e-6, 15e-6, 1e-3),
        "leak_v": 30.0,
    }
    pairs = (("A", "K"),)
    diode = fit_diode([(0.1, 0.30), (1.0, 0.45)], cj=120e-12 * 2.4, bv=45.0, ibv=1e-3)


@register
class BAT46W(Diode):
    name = "BAT46W"
    mpn = ("BAT46W*",)
    doc = "Vishay document 86406 (BAT46W), Rev. 1.1, 20-Nov-2025"
    summary = "100 V, 150 mA small-signal Schottky diode (SOD-123)"
    fidelity = DISCRETE_FIDELITY
    ratings = {
        "vr_max": 100,  # VRRM
        "if_max": 0.2,  # continuous, on an infinite heat sink; 270 mW on a board
        "ifrm": 0.35,  # repetitive peak
        "ifsm": 0.75,
        "vf": [
            (10e-3, None, 0.45),
            (0.1e-3, None, 0.25),
            (250e-3, None, 1.0),
        ],  # maxima only; the 10 mA point first: it is the drop a supply path sees
        "cj": 10e-12,  # typ at 0 V
        "ptot_max": 0.27,
        "rth_ja": 370.0,
        # Reverse leakage, maxima: 0.8 uA at 10 V, 2 uA at 50 V, 5 uA at 75 V (25 degC); 15 uA at 50 V and
        # Tj = 60 degC.  No typical values in the table: a quarter of the maximum is assumed.
        "leak": (0.2e-6, 0.5e-6, 2e-6),
        "leak_v": 50.0,
        "leak_hot": (60.0, 15e-6),
    }
    pairs = (("A", "K"),)
    # Through the data sheet's three maximum forward voltages exactly (saturation current, ideality factor and
    # series resistance solved from the three points): the model's drop is on the high side.
    diode = {
        **fit_diode([(0.1e-3, 0.25), (250e-3, 1.0)], cj=10e-12, bv=110.0, ibv=1e-4),
        "is": 1.836e-7,
        "n": 1.534,
        "rs": 1.76,
    }


@register
class BAT54C(Diode):
    name = "BAT54C"
    mpn = ("BAT54C*",)
    doc = "Nexperia BAT54 series product data sheet (BAT54C: dual Schottky, common cathode, SOT23)"
    summary = "30 V, 200 mA dual Schottky diode, common cathode"
    fidelity = DISCRETE_FIDELITY
    ratings = {
        "vr_max": 30,
        "if_max": 0.2,
        "vf": [
            (0.1e-3, None, 0.24),
            (1e-3, 0.218, 0.32),
            (10e-3, 0.302, 0.40),
            (30e-3, 0.38, 0.50),
            (100e-3, 0.589, 0.80),
        ],  # (A, typ Fig. 1 at 25 degC, max table)
        "cj": 10e-12,  # max at VR = 1 V
        # Fig. 2 (typical): 0.25 uA at 1 V rising to 1.6 uA at 25 V at 25 degC; 19 uA at 1 V and 56 uA at 25 V
        # at 85 degC; 190 uA at 1 V at 125 degC.  Table: 2 uA max at 25 V, 25 degC.
        "leak": (0.3e-6, 0.4e-6, 2e-6),
        "leak_v": 3.3,
        "leak_hot": (85.0, 19e-6),
    }
    pairs = (("1", "3"), ("2", "3"))
    diode = fit_diode(
        [(1e-3, 0.218), (10e-3, 0.302), (100e-3, 0.589)], cj=10e-12, bv=35.0, ibv=1e-4
    )


@register
class BAV70(Diode):
    name = "BAV70"
    mpn = ("BAV70*",)
    doc = "onsemi BAV70LT1G data sheet (dual switching diode, common cathode, SOT-23)"
    summary = "100 V, 200 mA dual switching diode, common cathode"
    fidelity = DISCRETE_FIDELITY
    ratings = {
        "vr_max": 100,
        "if_max": 0.2,
        "vf": [
            (1e-3, None, 0.715),
            (10e-3, None, 0.855),
            (50e-3, None, 1.0),
            (150e-3, None, 1.25),
        ],  # maxima only: the data sheet gives no typical values
        "cj": 1.5e-12,
        "leak": (
            5e-9,
            25e-9,
            1e-6,
        ),  # 1 uA max at 100 V, 25 degC; typical not given (25 nA assumed)
        "leak_v": 3.3,
    }
    pairs = (("1", "3"), ("2", "3"))
    # Through the data sheet's maximum forward voltages: the model's drop is on the high side.
    diode = fit_diode(
        [(1e-3, 0.715), (10e-3, 0.855), (150e-3, 1.25)],
        cj=1.5e-12,
        bv=110.0,
        ibv=1e-4,
        tt=6e-9,
    )


@register
class BAV21W(Diode):
    name = "BAV21W"
    mpn = ("BAV21W*",)
    doc = "Micro Commercial Components BAV19W, BAV20W, BAV21W data sheet, Rev. 3-6 (06/17/2021)"
    summary = "250 V, 200 mA switching diode (SOD-123)"
    fidelity = DISCRETE_FIDELITY
    ratings = {
        "vr_max": 200,  # continuous reverse voltage; 250 V repetitive peak, 141 V RMS
        "vrrm": 250,
        "if_max": 0.2,  # average rectified current; 250 mA DC, 625 mA repetitive peak
        "ifsm": 1.0,  # t < 1 s
        "vf": [
            (100e-3, 0.95, 1.0),
            (200e-3, None, 1.25),
        ],  # (A, typ from Fig. 1 read by eye +/-0.03 V, max from the table)
        "cj": 1.5e-12,  # typ at VR = 0 V
        "ptot_max": 0.41,
        "rth_ja": 305.0,
        # Reverse leakage: Fig. 2 (typical, read by eye) rises from 2.5 nA at 10 % of the rated voltage to
        # 7 nA at 100 % at 25 degC, and from 60 nA to 120 nA at 100 degC; the table's maxima are 100 nA at
        # 200 V, 25 degC and 15 uA at 200 V, Tj = 100 degC.
        "leak": (2.5e-9, 7e-9, 100e-9),
        "leak_v": 200.0,
        "leak_hot": (100.0, 100e-9),
    }
    pairs = (("A", "K"),)
    # Fig. 1 (typical, 25 degC, read by eye): 1 mA at 0.62 V, 10 mA at 0.75 V, 100 mA at 0.95 V.  The slope
    # between the first two is 5.6 Ohm at 10 mA; the table has 5 Ohm typical there.  At 200 mA the model
    # reads 1.06 V (1.25 V maximum).  Recovery: 50 ns maximum, taken as the transit time.  The fitted
    # saturation current is 17 nA, more than the typical leakage: at the high corner the model leaks
    # 119 nA at 200 V (the 100 nA resistor beside the junction, plus the junction, plus gmin).
    diode = fit_diode(
        [(1e-3, 0.62), (10e-3, 0.75), (100e-3, 0.95)],
        cj=1.5e-12,
        bv=275.0,
        ibv=1e-4,
        tt=50e-9,
    )


@register
class BZT52C12(Diode):
    name = "BZT52C12"
    mpn = ("BZT52C12*",)
    doc = (
        "Diodes Incorporated DS18004 (BZT52C2V0 - BZT52C51), Rev. 38 - 2, October 2017"
    )
    summary = "12 V, 500 mW zener diode (SOD-123)"
    fidelity = DISCRETE_FIDELITY
    ratings = {
        "vz": (11.4, 12.0, 12.7),  # at IZT = 5 mA
        "izt": 5e-3,
        "zzt_max": 25.0,
        "ir_max": 0.1e-6,  # at 8 V
        "ptot_max": 0.37,  # TA = 25 degC on FR-4
    }
    pairs = (("A", "K"),)
    # Knee: below the test current the voltage follows the diode law (nbv) rather than the 25 Ohm
    # maximum impedance; 10 Ohm is used above it.  At tens of microamps the model sits about 0.15 V
    # under VZ, which is what the gate clamp of a 55 uA gate driver sees.
    diode = {
        **fit_diode(
            [(1e-3, 0.70), (10e-3, 0.80)], cj=60e-12, bv=12.0, ibv=5e-3, r_bv=10.0
        ),
        "nbv": 1.2,
    }

    def spice(self, part: Part, deck: Any) -> None:
        params = dict(self.diode)
        params["bv"] = deck.p(part, "vz") - 5e-3 * params["rs"]
        from .discrete import _fmt_model, _pin_net

        name = f"{self.name}_{part.ref}".lower()
        deck.model(name, _fmt_model("d", params))
        deck.add(
            f"D{part.ref} {deck.node(_pin_net(part, 'A'))} {deck.node(_pin_net(part, 'K'))} {name}"
        )


@register
class MMSZ5266B(Diode):
    name = "MMSZ5266B"
    mpn = ("MMSZ5266B*", "SZMMSZ5266B*")
    doc = "onsemi MMSZ5221BT1/D (MMSZ52xxxT1G, SZMMSZ52xxxT1G series), Rev. 17, March 2024"
    summary = "68 V, 500 mW zener diode (SOD-123)"
    fidelity = DISCRETE_FIDELITY
    ratings = {
        "vz": (
            64.6,
            68.0,
            71.4,
        ),  # at IZT = 1.8 mA, junction in thermal equilibrium at TL = 30 degC
        "izt": 1.8e-3,
        "zzt_max": 230.0,  # at IZT; 1600 Ohm max at 0.25 mA
        "ir_max": 0.1e-6,  # at 52 V
        "vf_max": 0.9,  # at 10 mA
        "ptot_max": 0.5,  # TL = 75 degC; 6.7 mW/degC above
        "rth_ja": 340.0,
    }
    pairs = (("A", "K"),)
    # Two branches, because one SPICE diode has one series resistance for both directions.
    # Breakdown: Fig. 5 (typical dynamic impedance, read by eye at 68 V) has 190 Ohm at 1 mA, 90 Ohm at
    # 5 mA and 60 to 65 Ohm at 20 mA.  A knee of nbv = 5 (129 mV / I) in series with 60 Ohm gives 189,
    # 86 and 66 Ohm there, and 132 Ohm at the 1.8 mA test current (230 Ohm maximum).  At 16 mA the model
    # stands 1.1 V above VZ.  Capacitance: Fig. 7, about 35 pF at 0 V for this voltage.
    # VZ is the table's, taken with the junction in thermal equilibrium; a pulse of 10 ms reads 2.7 %
    # lower on the part (Fig. 11), and the model does not warm (pindata/mmsz5266b.py).
    # Forward: Fig. 6 (typical, 25 degC, the 75 V part): 1 mA at 0.70 V, 10 mA at 0.77 V, 100 mA at 0.88 V.
    diode = fit_diode([(1e-3, 0.70), (10e-3, 0.77), (100e-3, 0.88)], cj=35e-12)
    breakdown = {
        "is": 1e-30,
        "n": 1.0,
        "rs": 60.0,
        "bv": 68.0,
        "ibv": 1.8e-3,
        "nbv": 5.0,
    }

    def spice(self, part: Part, deck: Any) -> None:
        from .discrete import _fmt_model, _pin_net

        z = dict(self.breakdown)
        z["bv"] = deck.p(part, "vz") - z["ibv"] * z["rs"]  # VZ at the test current
        name = f"{self.name}_{part.ref}".lower()
        deck.model(name, _fmt_model("d", self.diode))
        deck.model(f"{name}_z", _fmt_model("d", z))
        a, k = (deck.node(_pin_net(part, pin)) for pin in ("A", "K"))
        deck.add(f"D{part.ref} {a} {k} {name}", f"D{part.ref}_z {a} {k} {name}_z")


@register
class SMCJ30CA(Diode):
    name = "SMCJ30CA"
    mpn = ("SMCJ30CA*",)
    doc = "Littelfuse SMCJ Series TVS Diodes Datasheet (SMCJ30CA), revised 02/27/25"
    summary = "30 V stand-off, 1500 W bidirectional TVS (SMC)"
    fidelity = DISCRETE_FIDELITY
    ratings = {
        "vrwm": 30.0,
        "vz": (33.3, 35.05, 36.8),  # VBR at 1 mA; no typical stated, the middle is used
        "vclamp": 48.4,  # max at IPP
        "ipp": 31.0,  # 10/1000 us
        "ppp": 1500.0,
        "pd_max": 6.5,  # steady state on an infinite heat sink, TL = 50 degC
        "ir_max": 1e-6,  # at 30 V
    }
    bidirectional = True
    pairs = (("A", "K"),)
    # Two junctions back to back: one breaks down, the other adds a forward drop of about 0.7 V.
    # Slope: (48.4 V - 36.8 V) / 31 A = 0.37 Ohm from the maximum figures, split over the two junctions.
    diode = fit_diode(
        [(1e-3, 0.60), (1.0, 0.85)], cj=1.2e-9, bv=35.05 - 0.6, ibv=1e-3, r_bv=0.185
    )


@register
class SMCJ36CA(Diode):
    name = "SMCJ36CA"
    mpn = ("SMCJ36CA*",)
    doc = "Bourns SMCJ Transient Voltage Suppressor Diode Series (SMCJ36CA), REV. 09/20"
    summary = "36 V stand-off, 1500 W bidirectional TVS (SMC)"
    fidelity = DISCRETE_FIDELITY
    ratings = {
        "vrwm": 36.0,
        "vz": (40.0, 42.1, 44.2),  # VBR at 1 mA; no typical stated, the middle is used
        "vclamp": 58.1,  # max at IPP
        "ipp": 25.9,  # 10/1000 us
        "ppp": 1500.0,
        "pd_max": 5.0,  # steady state, TL = 75 degC
        "ir_max": 1e-6,  # at 36 V
    }
    bidirectional = True
    pairs = (("A", "K"),)
    # Two junctions back to back, as the SMCJ30CA.  Slope: (58.1 V - 44.2 V) / 25.9 A = 0.54 Ohm from the
    # maximum figures, split over the two junctions.  Capacitance: only a typical curve in the data sheet;
    # 1 nF is an estimate (the SMCJ30CA's 1.2 nF scaled with the breakdown voltage).
    diode = fit_diode(
        [(1e-3, 0.60), (1.0, 0.85)], cj=1.0e-9, bv=42.1 - 0.6, ibv=1e-3, r_bv=0.268
    )


@register
class SMDJ36CA(Diode):
    name = "SMDJ36CA"
    mpn = ("SMDJ36CA*",)
    doc = "Littelfuse SMDJ Series TVS Diodes data sheet (SMDJ36CA), revised 10/29/20"
    summary = "36 V stand-off, 3000 W bidirectional TVS (SMC)"
    fidelity = DISCRETE_FIDELITY
    ratings = {
        "vrwm": 36.0,
        "vz": (40.0, 42.1, 44.2),  # VBR at 1 mA; no typical stated, the middle is used
        "vclamp": 58.1,  # max at IPP, 10/1000 us
        "ipp": 51.6,  # 10/1000 us
        "ppp": 3000.0,  # 10/1000 us, single die
        "vclamp_8_20": 75.06,  # max at IPP, 8/20 us
        "ipp_8_20": 258.0,  # 8/20 us
        "pd_max": 6.5,  # steady state on an infinite heat sink, TL = 50 degC
        "ir_max": 2e-6,  # at 36 V
    }
    bidirectional = True
    pairs = (("A", "K"),)
    # Two junctions back to back, as the SMCJ36CA, and the slope taken the same way, so that the two parts
    # compare like for like: (58.1 V - 44.2 V) / 51.6 A = 0.269 Ohm from the 10/1000 us maxima, split over
    # the two junctions (half the SMCJ36CA's: twice the pulse current at the same voltages).
    #
    # What that slope is good for: most of the 10/1000 us clamp voltage is heat, not resistance.  Fig. 6
    # (typical) has 0.1 degC/W at 1 ms, so a 1 ms pulse of 3 kW warms the junction by 200 degC and more,
    # and VBR rises by up to 0.098 % per degC.  For a pulse of microseconds the model therefore reads
    # high.  The data sheet's point for short pulses is 75.06 V at 258 A (8/20 us): 0.120 Ohm from the
    # highest breakdown voltage, less than half, and that point is at the part's pulse rating as well
    # (Fig. 2: about 30 kW at 10 us, 3 kW at 1 ms).  At 258 A this model reads over 110 V.  A row that
    # passes with it passes with margin; a row that fails on a pulse of microseconds needs the 8/20 us
    # point before it is believed.  (pindata/smdj36ca.py has the figures.)
    #
    # Capacitance: Fig. 5 (typical, read by eye) has about 2 nF at 0 V and about 0.9 nF at the stand-off
    # voltage for a bidirectional part of this breakdown voltage.  Two junctions of 4 nF in series are
    # 2 nF at 0 V and 0.6 nF at 36 V.
    diode = fit_diode(
        [(1e-3, 0.60), (1.0, 0.85)], cj=4.0e-9, bv=42.1 - 0.6, ibv=1e-3, r_bv=0.135
    )


@register
class SMDJ64CA(Diode):
    name = "SMDJ64CA"
    mpn = ("SMDJ64CA*",)
    doc = "Littelfuse SMDJ Series TVS Diodes data sheet (SMDJ64CA), revised 10/29/20"
    summary = "64 V stand-off, 3000 W bidirectional TVS (SMC)"
    fidelity = DISCRETE_FIDELITY
    ratings = {
        "vrwm": 64.0,
        "vz": (71.1, 74.85, 78.6),  # VBR at 1 mA; no typical stated, the middle is used
        "vclamp": 103.0,  # max at IPP, 10/1000 us
        "ipp": 29.1,  # 10/1000 us
        "ppp": 3000.0,  # 10/1000 us, single die
        "vclamp_8_20": 133.07,  # max at IPP, 8/20 us
        "ipp_8_20": 145.5,  # 8/20 us
        "pd_max": 6.5,  # steady state on an infinite heat sink, TL = 50 degC
        "ir_max": 2e-6,  # at 64 V
        "vbr_tempco_max": 1.04e-3,  # per degC: the table's maximum, 0.104 %/degC
    }
    bidirectional = True
    pairs = (("A", "K"),)
    # Two junctions back to back and the slope from the 10/1000 us maxima, as the SMDJ36CA and for the
    # reasons given there: (103.0 V - 78.6 V) / 29.1 A = 0.838 Ohm, split over the two junctions.  Most
    # of that rise is heat (a 1 ms pulse at the rating warms the junction by 200 degC and more), so for
    # a pulse of microseconds the model reads high: the data sheet's 8/20 us point is 133.07 V at
    # 145.5 A, 0.374 Ohm from the highest breakdown voltage, and at 145.5 A this model reads about
    # 200 V.  A row that passes with it passes with margin.
    #
    # Temperature: the breakdown voltage moves with the deck's temperature by the table's maximum
    # coefficient, 0.104 %/degC (ratings["vbr_tempco_max"], applied by Diode.spice): 71.1 V becomes
    # 66.1 V at -40 degC and 78.6 V becomes 86.6 V at 125 degC, both counted from the simulator's 27 degC
    # (the table is at 25 degC: 0.2 % apart).  The junction's own heating during a pulse is not modelled.
    #
    # Capacitance: Fig. 5 (typical, read by eye) has about 1.1 nF at 0 V and about 0.45 nF at the
    # stand-off voltage for a bidirectional part of this breakdown voltage.  Two junctions of 2.2 nF in
    # series are 1.1 nF at 0 V and 0.28 nF at 64 V.
    diode = fit_diode(
        [(1e-3, 0.60), (1.0, 0.85)], cj=2.2e-9, bv=74.85 - 0.6, ibv=1e-3, r_bv=0.419
    )


@register
class LTST_C190GKT(Led):
    name = "LTST-C190GKT"
    mpn = ("LTST-C190GKT*",)
    doc = "Lite-On LTST-C190GKT data sheet (BNS-OD-C131/A4)"
    summary = "green LED, 0603"
    ratings = {
        # Forward voltage 2.1 V typ / 2.6 V max at 20 mA; no minimum is given: 1.8 V is assumed for
        # the few milliamps an indicator runs at.
        "vf": (1.8, 2.0, 2.6),
        "if_max": 0.030,  # at 25 degC, derating 0.6 mA/degC above 50 degC
        "vr_max": 5.0,
        "iv_test": 0.010,  # luminous intensity 1.8 mcd min / 6 mcd typ at 10 mA
    }


@register
class MMBT3904(Bjt):
    name = "MMBT3904"
    mpn = ("MMBT3904*",)
    doc = "onsemi MMBT3904LT1G data sheet (NPN general purpose transistor, SOT-23)"
    summary = "40 V, 200 mA NPN transistor"
    fidelity = DISCRETE_FIDELITY
    pinout = {"B": "1", "E": "2", "C": "3"}
    ratings = {
        "vceo": 40,
        "vebo": 6.0,
        "ic_max": 0.2,
        "hfe": (70.0, 150.0, 300.0),  # 70 min at 1 mA; 100 to 300 at 10 mA (VCE = 1 V)
        "vce_sat": 0.2,  # max at IC = 10 mA, IB = 1 mA
        "vbe_sat": (0.65, 0.85),  # at IC = 10 mA, IB = 1 mA
        "vbe_on": 0.5,  # below this base-emitter voltage the transistor is taken as off (collector current well under 1 uA)
    }
    # IS from VBE = 0.70 V at 10 mA; capacitances are the data sheet maxima (Cibo 8 pF, Cobo 4 pF); fT 300 MHz min.
    bjt = {
        "is": 1.7e-14,
        "bf": 150.0,
        "br": 1.0,
        "vaf": 100.0,
        "rb": 10.0,
        "rc": 1.0,
        "cje": 8e-12,
        "cjc": 4e-12,
        "tf": 0.53e-9,
        "tr": 50e-9,
    }


@register
class PTC_1812L200(Passive):
    name = "1812L200/16"
    mpn = ("1812L200/16*",)
    doc = "Littelfuse 1812L Series PolySwitch PPTC data sheet (1812L200/16), revised 06/10/24"
    summary = "2 A hold, 16 V resettable fuse (1812)"
    kind = "fuse"
    ratings = {
        "i_hold": 2.0,  # at 20 degC
        "i_trip": 3.5,
        "v_max": 16.0,
        "r_min": 0.020,
        "r_1max": 0.070,
        "i_hold_vs_temp": {
            -40: 2.60,
            -20: 2.44,
            0: 2.22,
            20: 2.00,
            40: 1.78,
            50: 1.67,
            60: 1.50,
            70: 1.45,
            85: 1.29,
        },
    }

    def checks(self, part: Part, an: Any) -> list[Result]:
        out: list[Result] = []
        r = self.ratings
        nets = [p.net for p in part.pins.values()]
        levels = [an.level(n) for n in nets]
        vmax = max((lv.vmax for lv in levels if lv is not None), default=None)
        who = f"{part.ref} {part.value} ({part.address})"
        if vmax is not None:
            ok = vmax <= r["v_max"]
            out.append(
                Result(
                    "",
                    f"{who}: voltage",
                    PASS if ok else FAIL,
                    f"up to {vmax:.2f} V",
                    f"<= {r['v_max']:g} V (maximum voltage the tripped device withstands)",
                    self.doc,
                    "",
                    "" if ok else STOPS,
                )
            )
        # The side the fuse feeds: the net whose rail comes "through" this part.
        downstream = [
            n for n in nets if n in an.rails and an.rails[n].made_by == part.ref
        ]
        items = [
            x
            for x in (an.config.loads if an.config else [])
            if x.get("rail") in downstream
        ]
        if downstream and items:
            sus = sum(float(x["amps"]) for x in items)
            peak = sum(float(x.get("peak", x["amps"])) for x in items)
            hot = float(an.config.raw.get("ambient_max", 60)) if an.config else 60.0
            temps = sorted(r["i_hold_vs_temp"])
            hold = float(np.interp(hot, temps, [r["i_hold_vs_temp"][t] for t in temps]))
            status = PASS if sus <= hold else FAIL
            if status == PASS and peak > hold:
                status = WARN
            out.append(
                Result(
                    "",
                    f"{who}: load on {downstream[0]} against the hold current",
                    status,
                    f"{sus:.2f} A sustained, {peak:.2f} A peak",
                    f"<= {hold:.2f} A hold current at {hot:g} degC ambient (2.00 A at 20 degC); trips from {r['i_trip']:g} A at 20 degC",
                    self.doc + ", temperature rerating table",
                    f"Voltage drop at the sustained load: {sus * r['r_1max'] * 1e3:.0f} mV at the 70 mOhm post-reflow maximum. Loads: "
                    + "; ".join(
                        f"{x.get('name', '?')} ({x.get('source', 'no source')})"
                        for x in items
                    ),
                    "" if status == PASS else MARGIN,
                )
            )
        return out
