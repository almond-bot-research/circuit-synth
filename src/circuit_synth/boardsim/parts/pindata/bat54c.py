"""Nexperia BAT54C (dual Schottky barrier diode, common cathode, SOT23): ratings.

Source: Nexperia "BAT54C Schottky barrier diode", Product data sheet, 1 July 2022
(no revision number printed; text file BAT54C.txt).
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

DOC = "Nexperia BAT54C Product data sheet, 1 July 2022"

PINS = ()

# Units: V, A, F, s, W, K/W. Tuples are (min, typ, max) unless stated otherwise.
RATINGS = {
    "type": "dual Schottky diode, common cathode",
    "package": "SOT23 (TO-236AB)",
    # Table 2: pin 1 = A1 anode of diode 1, pin 2 = A2 anode of diode 2, pin 3 = K1, K2 common cathode.
    "pinout": {"A1": (1,), "A2": (2,), "K": (3,)},
    "anodes": (1, 2),
    "common_cathode": 3,
    # Limiting values (Table 5), per diode unless stated
    "vr_max": 30,
    "if_max": 0.200,  # Tamb = 25 C
    "ifrm_max": 0.300,  # tp <= 1 s, duty <= 0.5, Tamb = 25 C
    "ifsm_max": 0.600,  # tp < 10 ms, Tj(init) = 25 C
    "ptot_max": 0.250,  # per device, one diode loaded, Tamb <= 25 C, FR4 standard footprint
    "tj_max": 150,
    "tamb_range": (-55, 150),
    # Thermal (Table 6)
    "rth_ja": (None, None, 500),  # free air, FR4 standard footprint
    # Characteristics (Table 7), Tamb = 25 C, pulsed tp <= 300 us, duty <= 0.02. Only MAX is specified.
    "vf": {
        "0.1mA": (None, None, 0.240),
        "1mA": (None, None, 0.320),
        "10mA": (None, None, 0.400),
        "30mA": (None, None, 0.500),
        "100mA": (None, None, 0.800),
    },
    "ir": {"25V": (None, None, 2e-6)},  # VR = 25 V, Tamb = 25 C
    "cd": (None, None, 10e-12),  # VR = 1 V, f = 1 MHz
    "trr": (None, None, 5e-9),  # IF = 10 mA, IR = 10 mA, IR(meas) = 1 mA, RL = 100 ohm
    # Fig. 1: forward current as a function of forward voltage; TYPICAL values. Points are
    # (IF in A, VF in V), taken from the vector paths of the PDF page; about +-5 % (log current axis).
    # Above roughly 50 mA the three curves cross and run close together, so only the part up to 30 mA
    # is given for 85 C and 125 C, and up to 100 mA for 25 C.
    "vf_typ_curve": {
        "conditions": "typical values, Fig. 1",
        "uncertainty": "+-5 % (vector data); curves cross above about 50 mA, high-current part not transcribed",
        "25C": [(1e-3, 0.218), (10e-3, 0.302), (30e-3, 0.38), (100e-3, 0.589)],
        "85C": [(1e-3, 0.13), (10e-3, 0.233), (30e-3, 0.335)],
        "125C": [(1e-3, 0.075), (10e-3, 0.189), (30e-3, 0.31)],
    },
    # Fig. 2: reverse current as a function of reverse voltage; TYPICAL values. Points are
    # (VR in V, IR in A), from the vector paths; about +-5 % (log current axis).
    "ir_typ_curve": {
        "conditions": "typical values, Fig. 2",
        "uncertainty": "+-5 % (vector data)",
        "25C": [
            (1, 0.246e-6),
            (2, 0.311e-6),
            (3, 0.37e-6),
            (5, 0.481e-6),
            (10, 0.695e-6),
            (15, 0.973e-6),
            (20, 1.28e-6),
            (25, 1.57e-6),
        ],
        "85C": [
            (1, 19.1e-6),
            (2, 21.5e-6),
            (3, 23.4e-6),
            (5, 27.4e-6),
            (10, 36.3e-6),
            (15, 42.6e-6),
            (20, 48.9e-6),
            (25, 55.9e-6),
        ],
        "125C": [
            (1, 185e-6),
            (2, 207e-6),
            (3, 224e-6),
            (5, 251e-6),
            (10, 307e-6),
            (15, 356e-6),
            (20, 404e-6),
            (25, 458e-6),
        ],
    },
    "source": {
        "document": DOC,
        "pinout": "Table 2 Pinning information",
        "limits": "Table 5 Limiting values",
        "thermal": "Table 6 Thermal characteristics",
        "electrical": "Table 7 Characteristics",
        "vf_typ_curve": "Fig. 1 (page 3), from PDF vector paths",
        "ir_typ_curve": "Fig. 2 (page 3), from PDF vector paths",
    },
}

NOTES = """
Pin arrangement (Table 2): pin 1 = anode of diode 1 (A1), pin 2 = anode of diode 2 (A2),
pin 3 = common cathode (K1, K2). Current can flow from pin 1 to pin 3 and from pin 2 to pin 3.

Table 7 specifies maximum values only (25 C): VF 240 mV at 0.1 mA, 320 mV at 1 mA, 400 mV at 10 mA,
500 mV at 30 mA, 800 mV at 100 mA; IR 2 uA at VR = 25 V. There are no minimum or typical values in the
table, and no maximum for IR at any other voltage or at elevated temperature.

Reverse current versus temperature is given only as typical curves (Fig. 2). Transcribed from the vector
data of the PDF: about 0.25 uA at 1 V and 1.6 uA at 25 V at 25 C; about 19 uA at 1 V and 56 uA at 25 V at
85 C; about 185 uA at 1 V and 460 uA at 25 V at 125 C. So the typical leakage grows by roughly a factor
of 80 from 25 C to 85 C and by another factor of about 10 to 125 C. Because these are typical curves,
actual parts can be higher; the only guaranteed figure is 2 uA at 25 V and 25 C.

Table 6 footnote: for Schottky barrier diodes thermal runaway has to be considered, as the reverse power
losses can be a significant part of the total power losses.

Not stated: VF minimum, maximum IR over temperature, typical values in the table.
"""
