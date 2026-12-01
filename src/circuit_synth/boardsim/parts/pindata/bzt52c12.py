"""Diodes Incorporated BZT52C12 (12 V surface-mount zener diode, SOD123; board MPN BZT52C12Q-13-F): ratings.

Source: Diodes Incorporated "BZT52C2V0 - BZT52C51 Surface Mount Zener Diode", document number DS18004
Rev. 38 - 2, October 2017 (PDF in the part directory of the design repository; text in
work_power/BZT52C12Q-13-F.txt).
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

DOC = "Diodes Incorporated DS18004 (BZT52C2V0 - BZT52C51), Rev. 38 - 2, October 2017"

PINS = ()

# Units: V, A, ohm, W, C/W. TA = 25 C unless noted.
RATINGS = {
    "type": "zener diode",
    "package": "SOD123",
    "polarity": "cathode band",
    "marking": "WH",
    # Electrical characteristics table, row BZT52C12 (short-duration pulse test, note 10)
    "vz": (11.4, 12, 12.7),  # zener voltage (min, nom, max) at IZT
    "izt": 5e-3,  # test current
    "zzt_max": 25,  # maximum zener impedance at IZT, f = 1 kHz
    "zzk_max": 150,  # maximum zener impedance at IZK
    "izk": 1.0e-3,
    "ir_max": 0.1e-6,  # maximum reverse current at VR
    "ir_vr": 8.0,  # VR for the leakage test
    "tempco": (6.0e-3, 10.0e-3),  # temperature coefficient (min, max) in V/C at IZTC
    "iztc": 5e-3,
    # Maximum ratings / thermal
    "vf_max": 0.9,  # forward voltage at IF = 10 mA (listed under Maximum Ratings)
    "vf_if": 10e-3,
    "ptot_max": 0.500,  # at TL = 75 C (note 7)
    "ptot_max_ta25": 0.370,  # at TA = 25 C, FR-4 PCB with 1 inch copper pad layout (note 8)
    "rth_ja": 338,  # note 8
    "rth_jl": 150,  # thermal characteristics table (note 9); note 7 says 132 C/W: see NOTES
    "tj_range": (-65, 150),
    "source": {
        "document": DOC,
        "electrical": "Electrical Characteristics table, page 2, row BZT52C12",
        "limits": "Maximum Ratings and Thermal Characteristics tables, page 2",
    },
}

NOTES = """
Board part BZT52C12Q-13-F: "Q" = automotive qualification, "-13" = 10,000 per tape and reel, "-F" lead-free
(ordering information, page 1). Electrical data are those of the BZT52C12 row.

Zener voltage: 11.4 V min / 12 V nominal / 12.7 V max at IZT = 5 mA (pulse test, 25 C).
Zener impedance: 25 ohm max at 5 mA; 150 ohm max at IZK = 1.0 mA. Leakage: 0.1 uA max at VR = 8.0 V.
Temperature coefficient 6.0 .. 10.0 mV/C at 5 mA.

The data sheet does not specify the zener voltage at currents below 1 mA. Between the leakage point
(0.1 uA at 8.0 V) and the knee test point (1 mA) the characteristic is not defined: at a few tens of
microamperes the voltage is lower than at 5 mA, by an amount the data sheet does not give
(Fig. 2 to Fig. 4 show typical breakdown characteristics only and were not transcribed).

Inconsistency in the data sheet: the thermal characteristics table lists RthJL = 150 C/W, while note 7
(attached to the 500 mW rating at TL = 75 C) says "RthJL = 132 C/W". (150 C/W x 0.5 W = 75 K matches
150 C - 75 C exactly, so the table value fits the rating.)

Package: the data sheet package is SOD123 (not SOD-123F / FL).

Not stated: VZ at low current, typical zener impedance, capacitance value for the 12 V type
(Fig. 5 typical curve only).
"""
