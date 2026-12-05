"""Bipolar transistors added after the first set (the NPN MMBT3904 is in ``diodes.py``).

The netlist checks know a PNP with its emitter on a rail as a switch from
that rail (``Bjt.high_side``): the saturation test point, the highest
base-emitter voltage and the cut-off currents in ``ratings`` are what they use.

Each ``bjt`` table is a Gummel-Poon parameter set written from the data
sheet numbers quoted next to it; ``tests/boardsim/test_models_80v_fet_pnp.py``
(BC856B) and ``tests/boardsim/test_models_mmbt5401.py`` run the models at
the data sheet's test conditions and compare.
"""

from __future__ import annotations

from .base import Fidelity, register
from .discrete import DISCRETE_FIDELITY, FIT, Bjt
from .pindata import mmbt5401


@register
class BC856B(Bjt):
    name = "BC856B"
    mpn = ("BC856B*", "SBC856B*")
    doc = "onsemi BC856ALT1/D (BC856ALT1G Series, PNP general purpose transistors, SOT-23), Rev. 18, November 2026"
    summary = "65 V, 100 mA PNP transistor, gain group B"
    fidelity = DISCRETE_FIDELITY
    kind = "pnp"
    pinout = {"B": "1", "E": "2", "C": "3"}
    ratings = {
        "vceo": 65,  # collector to emitter, base open (V(BR)CEO at 10 mA)
        "vces": 80,  # collector to emitter with the base at the emitter (V(BR)CES at 10 uA)
        "vcbo": 80,
        "vebo": 5.0,
        "ic_max": 0.1,  # continuous; 0.2 A peak
        "hfe": (220.0, 290.0, 475.0),  # group B at IC = 2 mA, VCE = 5 V (150 typ at 10 uA)
        "vce_sat": 0.3,  # max at IC = 10 mA, IB = 0.5 mA (0.65 V max at 100 mA, 5 mA)
        "vce_sat_ic": 0.010,  # the collector current of that figure
        "vce_sat_gain": 20.0,  # and its IC/IB
        "vbe_max": 0.82,  # VBE(on) max at IC = 10 mA, VCE = 5 V: the highest base-emitter voltage stated up to 10 mA
        "vbe_sat": (0.6, 0.8),  # 0.7 V typ at IC = 10 mA, IB = 0.5 mA; the data sheet gives no limits
        "vbe_on_2ma": (0.6, 0.75),  # at IC = 2 mA, VCE = 5 V (0.82 V max at 10 mA)
        "vbe_on": 0.4,  # below this base-emitter voltage the transistor is taken as off (collector current well under 1 uA)
        "icbo_max": 15e-9,  # collector cut-off current at VCB = 30 V, 25 degC
        "icbo_max_150c": 4e-6,  # the same at TA = 150 degC
        "ptot_max": 0.225,  # FR-5 board, TA = 25 degC
        "tj_max": 150.0,
    }
    # IS from VBE = 0.675 V at 2 mA (the middle of the data sheet's 0.6 to 0.75 V), which puts 10 mA at
    # 0.72 V (0.82 V max); CJC is the data sheet's maximum output capacitance (4.5 pF at 10 V); TF from
    # fT = 100 MHz (minimum).  The data sheet gives no input capacitance and no Early voltage: CJE, VAF,
    # RB, RC and TR are typical values for a small-signal PNP and do not come from it.  The collector
    # cut-off current is not in the model: a transistor that is off conducts nothing here.
    bjt = {
        "is": 9.1e-15,
        "bf": 290.0,
        "br": 4.0,
        "vaf": 50.0,
        "rb": 10.0,
        "rc": 1.0,
        "cje": 10e-12,
        "cjc": 4.5e-12,
        "tf": 1.6e-9,
        "tr": 100e-9,
    }


@register
class MMBT5401(Bjt):
    """150 V PNP: the follower that empties the surge stopper's gate capacitor, the interlock's level shifter.

    The parameter set is a least-squares fit to the 25 degC typical curves
    of the data sheet (``pindata/mmbt5401.py`` has the points), with ngspice
    running the model at each figure's conditions.  ``fidelity`` says which
    figures are fitted and how far off each is; the tests hold every one of
    those numbers.
    """

    name = "MMBT5401"
    mpn = ("MMBT5401*", "SMMBT5401*", "NSVMMBT5401*")
    doc = mmbt5401.DOC
    summary = "150 V, 500 mA PNP transistor"
    fidelity = Fidelity(
        FIT,
        captures=(
            "hFE over IC at VCE = 5 V (Figure 1): fitted from 0.2 mA to 100 mA, within 2 %",
            "hFE at VCE = 1 V (Figure 1): fitted up to 10 mA, within 2.5 %",
            "VCE(sat) at IC/IB = 10 (Figure 4): fitted from 0.1 mA to 100 mA, within 5 mV",
            "VBE(sat) at IC/IB = 10 (Figure 5): fitted from 0.1 mA to 100 mA, within 9 mV",
            "VBE(on) at VCE = 10 V (Figure 6): fitted from 0.1 mA to 100 mA, within 7 mV (4.5 mV from 0.2 mA up)",
            "Cibo over voltage (Figure 9): fitted, within 2 %",
            "Cobo over voltage (Figure 9): fitted to the curve times 0.85, within 7 %; the factor puts it on the "
            "table's 6.0 pF maximum at 10 V, where the figure reads 7.1 pF",
            "fT at VCE = 1 V (Figure 12): fitted from 1 mA to 9 mA, within 16 %; 118 MHz at the table's point "
            "(10 mA, 10 V: 100 to 300 MHz)",
            "storage time (Figure 11): fitted, 210 ns at 10 mA with IC/IB = 10",
            "gain spread as the corner parameter hfe: the table's 60 and 240 at 10 mA, 5 V; the low corner then "
            "has 52 at 1 mA and 60 at 50 mA (table: 50 minimum at both)",
            "cut-off current as the corner parameter icbo: 4.8 nA typical (Figure 3, base on the emitter, 30 V), "
            "50 nA maximum (table, VCB = 120 V); it does not depend on the voltage",
        ),
        omits=(
            "not fitted, Figure 3 (IC over VBE at VCE = 30 V): the model carries 0.85 to 0.91 times the figure's "
            "current, 4 mV of base-emitter voltage",
            "not fitted, Figure 2 (VCE over IB): the model has 0.45 to 0.66 times the figure's voltage; the data "
            "sheet's Figures 2 and 4 differ by that much, and the model follows Figure 4",
            "gain and fT above 10 mA at VCE = 1 V: the figures fall, the model does not (gain 5 % high at 20 mA, "
            "27 % at 50 mA; fT 3 times Figure 12 at 20 mA)",
            "gain above VCE = 30 V: no data sheet figure. The Early voltage that its curves at 1, 5, 10 and 30 V "
            "give (29 V) makes the gain at 60 V 2.4 times that at 5 V",
            "temperature: everything is at 25 degC. The table's 50 uA of cut-off current at 100 degC is in the "
            "ratings and the netlist checks; a deck takes it as a number for icbo",
            "breakdown (VCEO 150 V, VEBO 5 V), reverse operation, safe operating area (Figure 13)",
        ),
        figures=(
            "Figures 1, 4, 5, 6, 9, 11, 12 (typical curves at 25 degC, pages 3 to 5)",
            "Electrical Characteristics (limits, page 2)",
        ),
    )
    kind = "pnp"
    pinout = {"B": "1", "E": "2", "C": "3"}
    ratings = {
        "vceo": 150,  # Maximum Ratings; V(BR)CEO at IC = 1 mA
        "vcbo": 160,
        "vebo": 5.0,
        "ic_max": 0.5,  # continuous
        # hFE at IC = 10 mA, VCE = 5 V: 60 min, 240 max (table); 101 typical (Figure 1, 25 degC, the 5 V curve)
        "hfe": (60.0, 101.0, 240.0),
        "vce_sat": 0.5,  # max at IC = 50 mA, IB = 5 mA (0.2 V max at 10 mA, 1 mA)
        "vce_sat_ic": 0.050,  # the collector current of that figure
        "vce_sat_gain": 10.0,  # and its IC/IB
        "vbe_max": 1.0,  # VBE(sat) max at 10 mA / 1 mA and at 50 mA / 5 mA: the highest base-emitter voltage stated
        # Below this base-emitter voltage the transistor is taken as off: Figure 3 has 45 nA there at 25 degC
        # (0.26 uA at 0.40 V, 1 uA at 0.43 V).
        "vbe_on": 0.35,
        "icbo_max": 50e-9,  # collector-base cut-off current at VCB = 120 V, 25 degC
        "icbo_max_hot": (100.0, 50e-6),  # the same at TA = 100 degC
        # The model's cut-off current: none / Figure 3's level with the base on the emitter at 30 V / the table's maximum
        "icbo": (0.0, 4.8e-9, 50e-9),
        "ptot_max": 0.225,  # FR-5 board, TA = 25 degC
        "tj_max": 150.0,
    }
    param_notes = {
        "hfe": "DC current gain at IC = 10 mA, VCE = 5 V: table minimum / Figure 1 at 25 degC / table maximum",
        "icbo": "collector-base cut-off current at 25 degC, A: none / Figure 3 (ICES at 30 V) / table maximum at "
        "VCB = 120 V; the table's maximum at 100 degC is 50e-6",
    }
    # The fit (least squares, ngspice in the loop, all at 25 degC):
    #   IS, NF, BF, ISE, NE, IKF, VAF, RB, RE, RC, BR, ISC, NC  to Figures 1 (5 V; 1 V up to 10 mA), 4, 5 and 6 together
    #   CJC, VJC, MJC   to Figure 9's Cobo curve times 0.85 (see fidelity)
    #   CJE, VJE, MJE   to Figure 9's Cibo curve
    #   TF              to Figure 12 from 1 mA to 9 mA
    #   TR              to the storage time of Figure 11
    # Three parameters ended on a limit set for the fit: BR on 10 (the saturation curves ask for more reverse
    # gain than a high-voltage transistor has), RE on 0.01 Ohm (the series resistance is in RB and RC), MJC on
    # 0.7 (Figure 9's Cobo falls faster above 10 V than a junction does).  ISC is fitted to the rise of VCE(sat)
    # towards low current, not to a leakage: the cut-off current is the parameter icbo.
    bjt = {
        "is": 3.315e-14,
        "nf": 1.025,
        "bf": 141.1,
        "ise": 1.101e-13,
        "ne": 1.376,
        "ikf": 0.432,
        "vaf": 29.36,
        "rb": 5.945,
        "re": 0.01,
        "rc": 0.7686,
        "br": 10.0,
        "isc": 6.2e-11,
        "nc": 1.637,
        "cjc": 24.16e-12,
        "vjc": 1.484,
        "mjc": 0.7,
        "cje": 61.52e-12,
        "vje": 0.6652,
        "mje": 0.3978,
        "tf": 1.015e-9,
        "tr": 29.75e-9,
    }

    def gain_parameter(self, hfe: float) -> float:
        """BF for a gain of ``hfe`` at IC = 10 mA, VCE = 5 V.

        The base current there has an ideal part, IC / (1.1235 x BF) (the
        factor is the Early voltage and the knee current at this point), and
        a recombination part, which stays as fitted: 1/BF is linear in
        1/hFE, and BF = 141.1 gives the typical 101.  The table's 60 and 240
        are BF = 68 and 1550.
        """
        inverse = 1.0 / self.bjt["bf"] + 1.1235 * (1.0 / hfe - 1.0 / 101.0)
        return 1.0 / max(inverse, 1e-4)
