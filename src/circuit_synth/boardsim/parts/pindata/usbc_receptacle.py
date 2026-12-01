"""Kycon KUSBX-SL2-CS1N24-B (upright USB 3.2 Gen 2 Type-C receptacle, 24 pins): pin data.

Source: Kycon product drawing KUSBX-SL2-CS1N24-B, revision A0.2 (12/23/19). The PDF has no text
layer; pin table and ratings were read from a rendering of the drawing.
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

DOC = "Kycon drawing KUSBX-SL2-CS1N24-B (USB Type-C receptacle, 24 pins), rev A0.2"

PINS = (
    PinSpec(
        r"A1|A12|B1|B12",
        PASSIVE,
        abs_max=30.0,
        abs_min=-30.0,
        note="GND (drawing pin table); 5.0 A collectively for A1, A12, B1 and B12",
    ),
    PinSpec(
        r"A4|A9|B4|B9",
        PASSIVE,
        abs_max=30.0,
        abs_min=-30.0,
        note="Vbus (drawing pin table); 5.0 A collectively for A4, A9, B4 and B9",
    ),
    PinSpec(
        "A5",
        PASSIVE,
        abs_max=30.0,
        abs_min=-30.0,
        note="CC1: configuration channel (or VCONN, depending on plug orientation); 0.25 A "
        "(the drawing lists 1.25 A only for B5)",
    ),
    PinSpec(
        "B5",
        PASSIVE,
        abs_max=30.0,
        abs_min=-30.0,
        note="CC2: configuration channel / VCONN; 1.25 A (drawing: 1.25 A for pin B5 (VCONN))",
    ),
    PinSpec(
        "A6",
        PASSIVE,
        abs_max=30.0,
        abs_min=-30.0,
        note="Dp1: USB 2.0 D+ (A side); 0.25 A",
    ),
    PinSpec(
        "A7",
        PASSIVE,
        abs_max=30.0,
        abs_min=-30.0,
        note="Dn1: USB 2.0 D- (A side); 0.25 A",
    ),
    PinSpec(
        "B6",
        PASSIVE,
        abs_max=30.0,
        abs_min=-30.0,
        note="DP2: USB 2.0 D+ (B side); 0.25 A",
    ),
    PinSpec(
        "B7",
        PASSIVE,
        abs_max=30.0,
        abs_min=-30.0,
        note="DN2: USB 2.0 D- (B side); 0.25 A",
    ),
    PinSpec(
        "A8", PASSIVE, abs_max=30.0, abs_min=-30.0, note="SBU1: sideband use; 0.25 A"
    ),
    PinSpec(
        "B8", PASSIVE, abs_max=30.0, abs_min=-30.0, note="SBU2: sideband use; 0.25 A"
    ),
    PinSpec(
        "A2",
        PASSIVE,
        abs_max=30.0,
        abs_min=-30.0,
        note="SSTXp1: SuperSpeed transmit pair 1, positive; 0.25 A",
    ),
    PinSpec(
        "A3",
        PASSIVE,
        abs_max=30.0,
        abs_min=-30.0,
        note="SSTXn1: SuperSpeed transmit pair 1, negative; 0.25 A",
    ),
    PinSpec(
        "B11",
        PASSIVE,
        abs_max=30.0,
        abs_min=-30.0,
        note="SSRXp1: SuperSpeed receive pair 1, positive; 0.25 A",
    ),
    PinSpec(
        "B10",
        PASSIVE,
        abs_max=30.0,
        abs_min=-30.0,
        note="SSRXn1: SuperSpeed receive pair 1, negative; 0.25 A",
    ),
    PinSpec(
        "B2",
        PASSIVE,
        abs_max=30.0,
        abs_min=-30.0,
        note="SSTXp2: SuperSpeed transmit pair 2, positive; 0.25 A",
    ),
    PinSpec(
        "B3",
        PASSIVE,
        abs_max=30.0,
        abs_min=-30.0,
        note="SSTXn2: SuperSpeed transmit pair 2, negative; 0.25 A",
    ),
    PinSpec(
        "A11",
        PASSIVE,
        abs_max=30.0,
        abs_min=-30.0,
        note="SSRXp2: SuperSpeed receive pair 2, positive; 0.25 A",
    ),
    PinSpec(
        "A10",
        PASSIVE,
        abs_max=30.0,
        abs_min=-30.0,
        note="SSRXn2: SuperSpeed receive pair 2, negative; 0.25 A",
    ),
    PinSpec(
        "SH",
        PASSIVE,
        note="shell / shield (stainless steel, nickel plated); no electrical rating stated",
    ),
)

RATINGS = {
    "current_per_contact": {
        "vbus_A4_A9_B4_B9_collectively": 5.0,  # A
        "gnd_A1_A12_B1_B12_collectively": 5.0,  # A
        "B5_vconn": 1.25,  # A
        "all_other_pins": 0.25,  # A
    },
    "voltage_rating": 30.0,  # V, "Rated Voltage: 30V"
    "contact_resistance_max": 0.040,  # ohm
    "source": "Kycon drawing KUSBX-SL2-CS1N24-B rev A0.2: Electrical Specifications block and pin table",
}

NOTES = """
All values from Kycon drawing KUSBX-SL2-CS1N24-B rev A0.2 (title: upright USB 3.2 Gen 2 Type C,
24 pins). The PDF contains no extractable text, so the numbers were read from a 200 dpi rendering.

Pin table of the drawing (signal names as printed)
  A1 GND     A2 SSTXp1  A3 SSTXn1  A4 Vbus   A5 CC1   A6 Dp1
  A7 Dn1     A8 SBU1    A9 Vbus    A10 SSRXn2  A11 SSRXp2  A12 GND
  B1 GND     B2 SSTXp2  B3 SSTXn2  B4 Vbus   B5 CC2   B6 DP2
  B7 DN2     B8 SBU2    B9 Vbus    B10 SSRXn1  B11 SSRXp1  B12 GND
  Shell: shield.
This is the standard USB Type-C receptacle assignment (A2/A3 TX1, B11/B10 RX1, B2/B3 TX2,
A11/A10 RX2).

Electrical specifications
- Current rating: 5.0 A collectively for pins A4, A9, B4 and B9 (VBUS); 5.0 A collectively for
  pins A1, A12, B1 and B12 (GND); 1.25 A for pin B5 (VCONN); 0.25 A for all other pins.
  The drawing names only B5 for the 1.25 A VCONN rating, so A5 (CC1) formally falls under
  "all other pins" (0.25 A), although either CC pin carries VCONN depending on plug orientation.
- Rated voltage 30 V. abs_max / abs_min of the contacts are set to +-30 V from this rating.
- Contact resistance 40 mohm max; insulation resistance 100 Mohm min; dielectric withstanding
  voltage 100 V AC RMS for 1 minute.
- Durability 10,000 cycles; operating temperature -40 C to 85 C.
- No rating is given for the shell.
"""
