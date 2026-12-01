"""Abracon ABM8-25.000MHZ-B2-T: pin data.

Source: Abracon ABM8 ceramic SMD crystal data sheet (3.2 x 2.5 x 0.8 mm), revised 07-29-20
(no document number printed).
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

DOC = "Abracon ABM8 data sheet (ABM8-25.000MHZ-B2-T), revised 07-29-20"

PINS = (
    PinSpec(
        r"1|3",
        ANALOG,
        note="crystal terminals (pads 1 and 3, outline drawing); no voltage rating, the limit is "
        "the drive level: 10 uW typ, 100 uW max",
    ),
    PinSpec(
        "GND",
        GND,
        note="pads 2 and 4, marked GND in the top view of the outline drawing",
    ),
)

RATINGS = {
    "frequency": 25.0e6,  # Hz, part number field 25.000MHZ
    "load_capacitance": 18.0e-12,  # F, CL field blank in the part number = standard 18.0 pF
    "esr_max": 50.0,  # ohm, Table 1: 20.000 - 29.999 MHz fundamental
    "c0_max": 3.0e-12,  # F, shunt capacitance max
    "drive_level_max": 100e-6,  # W
    "drive_level_typ": 10e-6,  # W
    "tolerance_ppm": 20.0,  # +- ppm at 25 C, option code 2
    "stability_ppm": 50.0,  # +- ppm over -20..+70 C (code B), stability field blank = standard
    "aging_ppm": 2.0,  # +- ppm first year at 25 C
    "temp_range": (-20.0, 70.0),  # C, option code B
    "source": "Abracon ABM8 data sheet revised 07-29-20: Standard Specifications, Table 1 Standard "
    "ESR, Options and Part Identification",
}

NOTES = """
All numbers from the Abracon ABM8 data sheet (revised 07-29-20).

Part number ABM8-25.000MHZ-B2-T, decoded with "Options and Part Identification (left blank if
standard)". Field order: frequency - load capacitance - custom ESR - operating temperature -
frequency tolerance - frequency stability - packaging.
- 25.000MHZ: 25.000 MHz, fundamental (8..54 MHz are fundamental).
- Load capacitance field: blank -> standard 18.0 pF (a non-standard CL would appear as a number in
  pF, minimum 6 pF, or "S" for series).
- Custom ESR field: blank -> standard ESR of Table 1: 50 ohm max for 20.000 - 29.999 MHz.
- B: operating temperature -20 C .. +70 C.
- 2: frequency tolerance +-20 ppm at 25 C.
- Frequency stability field: blank -> +-50 ppm over the operating temperature (ref. to 25 C).
- T: tape and reel, 1k pieces.
The reading "B2 = temperature code B + tolerance code 2, stability blank" is the only one that
fits the option tables (stability codes are letters U, G, X, W, Y, H, Q; tolerance codes are digits).

Other values
- Shunt capacitance C0 3.0 pF max.
- Drive level 10 uW typ, 100 uW max.
- Aging +-2 ppm first year at 25 C. Insulation resistance 500 Mohm min at 100 Vdc.
- Pads (outline drawing, top view): the crystal is between pads 1 and 3; pads 2 and 4 are marked
  GND. Motional parameters (C1, L1) are not stated.
"""
