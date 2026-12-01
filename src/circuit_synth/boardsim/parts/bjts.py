"""Bipolar transistors added after the first set (the NPN MMBT3904 is in ``diodes.py``).

The netlist checks know a PNP with its emitter on a rail as a switch from
that rail (``Bjt.high_side``): the saturation test point, the highest
base-emitter voltage and the cut-off currents in ``ratings`` are what they use.

Each ``bjt`` table is a Gummel-Poon parameter set written from the data
sheet numbers quoted next to it; ``tests/boardsim/test_models_80v_fet_pnp.py``
runs the model at the data sheet's test conditions and compares.
"""

from __future__ import annotations

from .base import register
from .discrete import DISCRETE_FIDELITY, Bjt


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
