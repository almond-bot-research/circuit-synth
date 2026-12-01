"""Wurth Elektronik 685119134923 (WR-COM HDMI horizontal SMT receptacle, Type A, 19 pins): pin data.

Source: Wurth Elektronik eiSos data sheet 685119134923, "WR-COM HDMI Horizontal SMT, Type A",
revision 001.002, 2022-09-13.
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

DOC = "Wurth Elektronik 685119134923 (WR-COM HDMI Type A receptacle), rev 001.002"

PINS = (
    PinSpec(
        r"TMDSDATA2\+",
        PASSIVE,
        abs_max=40.0,
        abs_min=-40.0,
        note="pin 1: TMDS 2+ (TMDS data 2 positive)",
    ),
    PinSpec(
        "TMDSDATA2SHIELD",
        PASSIVE,
        abs_max=40.0,
        abs_min=-40.0,
        note="pin 2: TMDS 2 Shield",
    ),
    PinSpec(
        "TMDSDATA2-",
        PASSIVE,
        abs_max=40.0,
        abs_min=-40.0,
        note="pin 3: TMDS 2- (TMDS data 2 negative)",
    ),
    PinSpec(
        r"TMDSDATA1\+",
        PASSIVE,
        abs_max=40.0,
        abs_min=-40.0,
        note="pin 4: TMDS 1+ (TMDS data 1 positive)",
    ),
    PinSpec(
        "TMDSDATA1SHIELD",
        PASSIVE,
        abs_max=40.0,
        abs_min=-40.0,
        note="pin 5: TMDS 1 Shield",
    ),
    PinSpec(
        "TMDSDATA1-",
        PASSIVE,
        abs_max=40.0,
        abs_min=-40.0,
        note="pin 6: TMDS 1- (TMDS data 1 negative)",
    ),
    PinSpec(
        r"TMDSDATA0\+",
        PASSIVE,
        abs_max=40.0,
        abs_min=-40.0,
        note="pin 7: TMDS 0+ (TMDS data 0 positive)",
    ),
    PinSpec(
        "TMDSDATA0SHIELD",
        PASSIVE,
        abs_max=40.0,
        abs_min=-40.0,
        note="pin 8: TMDS 0 Shield",
    ),
    PinSpec(
        "TMDSDATA0-",
        PASSIVE,
        abs_max=40.0,
        abs_min=-40.0,
        note="pin 9: TMDS 0- (TMDS data 0 negative)",
    ),
    PinSpec(
        r"TMDSCLOCK\+",
        PASSIVE,
        abs_max=40.0,
        abs_min=-40.0,
        note="pin 10: TMDS Clock +",
    ),
    PinSpec(
        "TMDSCLOCKSHIELD",
        PASSIVE,
        abs_max=40.0,
        abs_min=-40.0,
        note="pin 11: TMDS Clock Shield",
    ),
    PinSpec(
        "TMDSCLOCK-", PASSIVE, abs_max=40.0, abs_min=-40.0, note="pin 12: TMDS Clock -"
    ),
    PinSpec(
        "CEC",
        PASSIVE,
        abs_max=40.0,
        abs_min=-40.0,
        note="pin 13: CEC (consumer electronics control)",
    ),
    PinSpec(
        r"RESERVED\(N\.C\.ONDEVICE\)",
        PASSIVE,
        abs_max=40.0,
        abs_min=-40.0,
        note="pin 14: HEC- in the data sheet (HDMI Ethernet channel / utility); the board symbol "
        "calls it reserved (N.C. on device)",
    ),
    PinSpec(
        "SCL", PASSIVE, abs_max=40.0, abs_min=-40.0, note="pin 15: SCL (DDC clock)"
    ),
    PinSpec("SDA", PASSIVE, abs_max=40.0, abs_min=-40.0, note="pin 16: SDA (DDC data)"),
    PinSpec(
        "DDCCECGROUND",
        PASSIVE,
        abs_max=40.0,
        abs_min=-40.0,
        note="pin 17: Ground (DDC / CEC ground)",
    ),
    PinSpec(
        r"\+5VPOWER",
        PASSIVE,
        abs_max=40.0,
        abs_min=-40.0,
        note="pin 18: Power (+5 V from the source); rated current 0.5 A per contact",
    ),
    PinSpec(
        "HOTPLUGDETECT",
        PASSIVE,
        abs_max=40.0,
        abs_min=-40.0,
        note="pin 19: Hot Plug / HEC+ (hot plug detect)",
    ),
    PinSpec("EP", PASSIVE, note="shell: Shield (symbol pin name EP); no rating stated"),
)

RATINGS = {
    "current_per_contact": 0.5,  # A, "Rated Current IR 0.5 A"
    "voltage_rating": 40.0,  # V (AC), "Working Voltage"
    "withstanding_voltage": 300.0,  # V (AC), 1 min
    "contact_resistance_max": 0.030,  # ohm
    "insulation_resistance_min": 10e6,  # ohm
    "source": "Wurth Elektronik 685119134923 rev 001.002: Electrical Properties and Pin Assignment "
    "tables (page 1)",
}

NOTES = """
All values from the Wurth Elektronik data sheet 685119134923, revision 001.002 (2022-09-13).

Pin assignment (data sheet signal names)
   1 TMDS 2+          2 TMDS 2 Shield     3 TMDS 2-
   4 TMDS 1+          5 TMDS 1 Shield     6 TMDS 1-
   7 TMDS 0+          8 TMDS 0 Shield     9 TMDS 0-
  10 TMDS Clock +    11 TMDS Clock Shield 12 TMDS Clock -
  13 CEC             14 HEC-             15 SCL
  16 SDA             17 Ground           18 Power
  19 Hot Plug/HEC+   Shell: Shield
The board symbol uses the HDMI 1.3 names (pin 14 "reserved, N.C. on device", pin 17 "DDC/CEC
ground", pin 18 "+5 V power", pin 19 "hot plug detect"); the positions are the same.

Electrical properties
- Rated current 0.5 A (per contact; no separate rating for the power pin or shell).
- Working voltage 40 V (AC). abs_max / abs_min of the contacts are set to +-40 V from this.
- Withstanding voltage 300 V (AC) for 1 min.
- Contact resistance 30 mohm max; insulation resistance 10 Mohm min.
- Durability 10 000 mating cycles; operating temperature -25 .. +85 C.
- Signal levels are those of the HDMI specification and are not part of this data sheet.
"""
