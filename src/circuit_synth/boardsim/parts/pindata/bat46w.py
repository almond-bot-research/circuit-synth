"""Vishay BAT46W (100 V, 150 mA small-signal Schottky diode, SOD-123): ratings.

Source: Vishay Semiconductors "BAT46W Small Signal Schottky Diode", document number 86406,
Rev. 1.1, 20-Nov-2025, fetched from https://www.vishay.com/docs/86406/bat46w.pdf with
`cs parts datasheet BAT46W-E3-18`.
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

DOC = "Vishay document 86406 (BAT46W), Rev. 1.1, 20-Nov-2025"

PINS = ()

# Units: V, A, F, W, C/W. Tamb = 25 C unless noted.
RATINGS = {
    "type": "small-signal Schottky diode with a PN guard ring",
    "package": "SOD-123",
    "marking": "LH",
    "polarity": "pin 1 = cathode (band), pin 2 = anode",
    # Absolute maximum ratings
    "vr_max": 100,  # VRRM, repetitive peak reverse voltage
    "if_max": 0.2,  # forward continuous current, on an infinite heat sink
    "ifrm_max": 0.35,  # repetitive peak forward current, on an infinite heat sink
    "ifsm_max": 0.75,  # surge forward current, duty cycle tp / T < 0.5, on an infinite heat sink
    "ptot_max": 0.27,  # on an FR-4 board with the recommended footprint (0.37 W on an infinite heat sink)
    "tj_max": 125,
    "rth_ja": 370,  # JEDEC 51-3 on FR-4 with the recommended footprint
    # Electrical characteristics (pulse test, tp <= 300 us)
    "v_br_min": 100,  # at IR = 100 uA
    "ir_max": {  # VR -> (25 C, Tj = 60 C)
        1.5: (0.5e-6, 5e-6),
        10: (0.8e-6, 7.5e-6),
        50: (2e-6, 15e-6),
        75: (5e-6, 20e-6),
    },
    "vf_max": {0.1e-3: 0.25, 10e-3: 0.45, 250e-3: 1.0},
    "cd_typ": {0: 10e-12, 1: 6e-12},  # at 1 MHz
    "source": {
        "document": DOC,
        "url": "https://www.vishay.com/docs/86406/bat46w.pdf",
        "limits": "Absolute Maximum Ratings, page 1",
        "electrical": "Electrical Characteristics, page 2",
    },
}

NOTES = """
Ordering codes: BAT46W-E3-08 (3000 on a 7 inch reel), BAT46W-E3-18 (10 000 on a 13 inch reel); -HE3_A
are the AEC-Q101 versions.

The table gives maxima only: VF 250 mV at 0.1 mA, 450 mV at 10 mA, 1000 mV at 250 mA; IR 0.5 uA at
1.5 V, 0.8 uA at 10 V, 2 uA at 50 V, 5 uA at 75 V (25 C) and 5 / 7.5 / 15 / 20 uA at Tj = 60 C.
Typical curves exist (Fig. 1 forward, Fig. 2 reverse) but were not read off: the model is fitted through
the maxima, so its forward drop is on the high side.

Current ratings are "on an infinite heat sink"; on a board the power rating is 270 mW (370 K/W), which
at the maximum forward voltage is about 0.25 A. A part for tens of milliamps.

Not stated: reverse recovery, a surge rating for a single short pulse (IFSM 750 mA is given with a duty
cycle below 0.5), typical forward voltage and leakage in the table.
"""
