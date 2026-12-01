"""Texas Instruments TPD4E001 (TPD4E001RDBVR): pin data.

Source: Texas Instruments SLLS682P, July 2006, revised January 2025 (TPD4E001, low-capacitance
4-channel ESD protection array). TPD4E001R pinout (SOT-23-6): 1 IO, 2 VCC, 3 IO, 4 IO, 5 GND, 6 IO.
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

DOC = "Texas Instruments SLLS682P (TPD4E001), rev P, January 2025"

PINS = (
    PinSpec(
        r"IO[1-4]",
        ANALOG,
        supply="VCC",
        abs_max=5.5,
        note="ESD-protected channel; abs_max here = VRWM 5.5 V (IO to GND, 5.6). The absolute "
        "maximum rating itself is VCC + 0.3 V (5.1): each IO has a diode to VCC, so a line "
        "above VCC + VF (0.65..0.95 V at 10 mA) conducts into the VCC pin; operating range "
        "0..VCC (5.4); leakage +-1 nA; 1.5 pF typ",
    ),
    PinSpec(
        "VCC",
        POWER_IN,
        op_min=0.9,
        op_max=5.5,
        abs_max=7.0,
        decap=0.1e-6,
        note="abs max -0.3..7 V (5.1); operating 0.9..5.5 V (5.4); bypass to GND with a 0.1 uF "
        "ceramic capacitor (pin functions, 7.2.2); supply current 1 typ / 100 max nA; may "
        "also be left unconnected to a supply with only the 0.1 uF (7.2.2 item 5b)",
    ),
    PinSpec("GND", GND),
)

RATINGS = {
    "vrwm": 5.5,  # V max, IO pin to GND pin
    "vbr_min": 11.0,  # V min at IBR = 10 mA (central clamp)
    "vf": (0.65, None, 0.95),  # V at 10 mA, steering diode forward voltage
    "clamp": {
        "5A_8/20us": 17.0,  # V typ, positive surge on IO, GND grounded
        "15kV_HBM_10A": "VCC+25",  # V max, positive transient (negative: -25 V)
        "8kV_contact_24A": "VCC+60",  # V max, positive transient (negative: -60 V)
        "15kV_air_45A": "VCC+100",  # V max, positive transient (negative: -100 V)
    },
    "ipp": 5.5,  # A, IEC 61000-4-5 8/20 us, abs max (100 W)
    "cap_io": (
        1.5,
        None,
    ),  # pF typ / max (max not stated), VCC = 5 V, bias VCC/2, 10 MHz
    "leakage": 1e-9,  # A max (+-1 nA), VI/O = GND to VCC
    "source": "Texas Instruments SLLS682P (TPD4E001), rev P: 5.1 Absolute Maximum Ratings, "
    "5.4 Recommended Operating Conditions, 5.6 Electrical Characteristics",
}

NOTES = """
All numbers from SLLS682P.

Structure (6.2 block diagram, 6.3)
- Unidirectional. Each IO line has two steering diodes: one from GND up to the IO, one from the IO up
  to the VCC pin. A central ESD clamp (breakdown >= 11 V at 10 mA) sits between VCC and GND and
  also protects the VCC line.

What the VCC pin does (7.2.2 item 5)
- a. VCC connected to the system supply: the device clamps "any signal swing above VCC + VF"
  (VF 0.65..0.95 V at 10 mA). An IO line that is higher than VCC therefore forward biases the
  upper diode and feeds the VCC rail. Absolute maximum IO voltage is VCC + 0.3 V; recommended IO
  operating range is 0..VCC. Consequence of the diode structure (not spelled out in the data
  sheet): if the VCC rail is switched off or at 0 V while a line is driven, the line is clamped
  to about one diode drop above that rail and back-feeds it.
- b. VCC not connected to the system supply (only the 0.1 uF capacitor): the device "can tolerate
  higher signal swing in the range up to 10 V" (the capacitor then floats up to the highest line
  voltage minus a diode drop; this last remark is an inference, not a data sheet statement).
- A 0.1 uF ceramic capacitor close to VCC is recommended in both cases.
- Unused IO pins are left floating (7.2.2 item 4).

Ratings
- Abs max: VCC -0.3..7 V; IO -0.3..VCC+0.3 V; surge 5.5 A / 100 W (8/20 us).
- Operating: VCC 0.9..5.5 V; IO 0..VCC.
- VRWM 5.5 V max (IO to GND); leakage +-1 nA max (IO between GND and VCC); ICC 1 / 100 nA.
- Clamp: 17 V typ at 5 A 8/20 us (positive, GND grounded); VCC+25 / -25 V at +-15 kV HBM (10 A);
  VCC+60 / -60 V at +-8 kV contact (24 A); VCC+100 / -100 V at +-15 kV air gap (45 A).
- Capacitance 1.5 pF typ (VCC = 5 V, bias VCC/2, 10 MHz); max not stated.
- Section 6.4 gives the lower diode forward voltage as about -0.6 V.

abs_max of the IO pins is set to VRWM (5.5 V) as requested for ESD parts; a checker that knows the
VCC net should additionally apply VCC + 0.3 V when VCC is tied to a supply.
"""
