"""Abracon ABLS-25.000MHZ-D2YF-T: pin data.

Source: Abracon ABLS Series HC49/US (AT49) SMD microprocessor crystal, Abracon Drawing # 450669,
Revision AD, date of issue Sept. 7th, 2022.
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

DOC = "Abracon drawing 450669 (ABLS series, ABLS-25.000MHZ-D2YF-T), rev AD"

PINS = (
    PinSpec(
        r"1|2",
        ANALOG,
        note="crystal terminals (two-pad HC49/US SMD); no voltage rating, the limit is the drive "
        "level: 100 uW typ, 1000 uW max (1.0 Key Electrical Specifications)",
    ),
)

RATINGS = {
    "frequency": 25.0e6,  # Hz, part number field 25.000MHZ
    "load_capacitance": 18.0e-12,  # F, CL field blank in the part number = standard 18 pF
    "esr_max": 40.0,  # ohm, Table 1: 16.000 - 50.000 MHz (Fund.)
    "c0_max": 7.0e-12,  # F, shunt capacitance max
    "drive_level_max": 1000e-6,  # W
    "drive_level_typ": 100e-6,  # W
    "tolerance_ppm": 20.0,  # +- ppm at 25 C, option code 2
    "stability_ppm": 30.0,  # +- ppm over -40..+85 C (code D), option code Y
    "aging_ppm": 5.0,  # +- ppm first year at 25 C
    "temp_range": (-40.0, 85.0),  # C, option code D
    "mode": "fundamental AT (option F, Fund. AT > 24 MHz)",
    "source": "Abracon drawing 450669 rev AD (ABLS series): 1.0 Key Electrical Specifications, "
    "Table 1 ESR, 4.0 Options and Part Identification",
}

NOTES = """
All numbers from Abracon drawing # 450669 rev AD (ABLS series).

Part number ABLS-25.000MHZ-D2YF-T, decoded with section 4.0 "Options and Part Identification
(left blank if standard)". Field order: frequency - load capacitance - custom ESR - operating
temperature - frequency tolerance - frequency stability - oscillation mode - packaging.
- 25.000MHZ: 25.000 MHz.
- Load capacitance field: blank -> standard 18 pF (otherwise a number 8..33 in pF, or "S" for
  series).
- Custom ESR field: blank -> Table 1: 40 ohm for 16.000 - 50.000 MHz fundamental.
- D: operating temperature -40 C .. +85 C.
- 2: frequency tolerance +-20 ppm at 25 C.
- Y: frequency stability +-30 ppm over the operating temperature (ref. to 25 C).
- F: fundamental AT cut above 24 MHz (standard mode above 24.01 MHz would be 3rd overtone, which
  has ESR 100 ohm; with option F the fundamental row applies).
- T: tape and reel.

Other values
- Shunt capacitance C0 7 pF max.
- Drive level 100 uW typ, 1000 uW max. Drive level dependency tested from 1 uW to 500 uW.
- Aging +-5 ppm first year at 25 C. Insulation resistance 500 Mohm min at 100 Vdc.
- Two terminals, no ground pad. Motional parameters are not stated. Table 1 gives one ESR value
  per range without saying "max"; it is taken as the maximum.
"""
