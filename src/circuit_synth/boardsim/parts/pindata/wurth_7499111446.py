"""Wurth Elektronik 7499111446 (WE-RJ45LAN, RJ45 jack with integrated 1000BASE-T magnetics): pin data.

Source: Wurth Elektronik eiSos data sheet 7499111446, WE-RJ45LAN, revision 003.000 (2023-07-11).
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

DOC = "Wurth Elektronik 7499111446 (WE-RJ45LAN), rev 003.000"

PINS = (
    PinSpec(
        "CT",
        PASSIVE,
        note="pin 1, named VCC in the data sheet schematic: common centre tap of all four "
        "chip-side transformer windings (the four centre taps are joined inside the part)",
    ),
    PinSpec(
        r"D1\+",
        PASSIVE,
        note="pin 2: chip-side pair 1 positive; couples 1:1 to cable contact J1",
    ),
    PinSpec(
        "D1-",
        PASSIVE,
        note="pin 3: chip-side pair 1 negative; couples 1:1 to cable contact J2",
    ),
    PinSpec(
        r"D2\+",
        PASSIVE,
        note="pin 4: chip-side pair 2 positive; couples 1:1 to cable contact J3",
    ),
    PinSpec(
        "D2-",
        PASSIVE,
        note="pin 5: chip-side pair 2 negative; couples 1:1 to cable contact J6",
    ),
    PinSpec(
        r"D3\+",
        PASSIVE,
        note="pin 6: chip-side pair 3 positive; couples 1:1 to cable contact J4",
    ),
    PinSpec(
        "D3-",
        PASSIVE,
        note="pin 7: chip-side pair 3 negative; couples 1:1 to cable contact J5",
    ),
    PinSpec(
        r"D4\+",
        PASSIVE,
        note="pin 8: chip-side pair 4 positive; couples 1:1 to cable contact J7",
    ),
    PinSpec(
        "D4-",
        PASSIVE,
        note="pin 9: chip-side pair 4 negative; couples 1:1 to cable contact J8",
    ),
    PinSpec(
        "GND",
        PASSIVE,
        note="pin 10, GND in the data sheet: far end of the 0.001 uF / 2 kV capacitor whose other "
        "end is the common node of the four 75 ohm cable-side centre-tap resistors "
        "(Bob Smith termination return); not a DC ground of the magnetics",
    ),
    PinSpec(
        "LED_L1",
        PASSIVE,
        note="pin 11, left LED: anode (+) of the green LED and cathode of the yellow LED",
    ),
    PinSpec(
        "LED_L2",
        PASSIVE,
        note="pin 12, left LED: cathode of the green LED and anode (+) of the yellow LED",
    ),
    PinSpec(
        "LED_R1",
        PASSIVE,
        note="pin 13, right LED: anode (+) of the green LED and cathode of the yellow LED",
    ),
    PinSpec(
        "LED_R2",
        PASSIVE,
        note="pin 14, right LED: cathode of the green LED and anode (+) of the yellow LED",
    ),
    PinSpec("SH", PASSIVE, note="shield / housing tabs; no rating stated"),
)

RATINGS = {
    "current_per_contact": None,  # not stated in the data sheet
    "voltage_rating": None,  # not stated; only the insulation test voltage below
    "insulation_test_voltage": 1500.0,  # V RMS min, 1 min
    "turns_ratio": "1:1 +-2%",
    "inductance_min": 350e-6,  # H, 100 kHz / 100 mV
    "led_vf": {
        "20mA": (1.8, None, 2.4)
    },  # V min / typ / max at 20 mA (green and yellow not separated)
    "led_if_max": None,  # not stated
    "source": "Wurth Elektronik 7499111446 rev 003.000: Schematic (page 2), Electrical Properties and "
    "LED Electrical & Optical Properties tables (page 3)",
}

NOTES = """
All values from the Wurth Elektronik data sheet 7499111446 (WE-RJ45LAN), revision 003.000.
The schematic is a drawing; it was read from a rendering of page 2.

Magnetics schematic
- Four identical channels, data rate 1000BASE-T, "compliant with IEEE 802.3ab".
- Each channel: a 1:1 (+-2 %) transformer with a centre tap on both windings, followed on the cable
  side by a common-mode choke.
- Chip side (PCB pins): D1+ 2 / D1- 3, D2+ 4 / D2- 5, D3+ 6 / D3- 7, D4+ 8 / D4- 9.
- Cable side (RJ45 contacts): channel 1 J1 / J2, channel 2 J3 / J6, channel 3 J4 / J5,
  channel 4 J7 / J8.
- Centre taps, chip side: all four are tied together inside the part and brought out on pin 1.
  The data sheet labels pin 1 "VCC"; the board symbol calls it CT. There is only this one common
  tap, so the four pairs cannot be biased separately.
- Centre taps, cable side: each goes through its own 75 ohm resistor to a common node, and that
  node goes through one 0.001 uF / 2 kV capacitor to pin 10 ("GND").
- Inductance 350 uH min (100 kHz, 100 mV). Insulation test voltage 1500 V RMS min for 1 minute.
  Insertion loss -1 dB max (1-100 MHz); return loss -18 dB (1-30 MHz), -13.5 dB (30-60 MHz),
  -12 dB (60-80 MHz), -10 dB (80-100 MHz); crosstalk -30 dB; CMRR -30 dB.

LEDs
- "LED (Left-Right): green/yellow - green/yellow": each side is a bi-colour pair of two LEDs
  connected antiparallel between two pins.
- Left LED, pins 11 and 12: green anode (+) on pin 11, green cathode on pin 12; yellow anode (+)
  on pin 12, yellow cathode on pin 11. Current from 11 to 12 lights green, from 12 to 11 yellow.
- Right LED, pins 13 and 14: green anode (+) on pin 13, cathode on pin 14; yellow anode (+) on
  pin 14, cathode on pin 13.
- Forward voltage at 20 mA: 1.8 V min, 2.4 V max (one row for both colours; the tolerance column
  of that row prints "min."). Maximum LED current and reverse voltage are not stated; because the
  two LEDs are antiparallel, the reverse voltage of one is clamped by the forward voltage of the
  other. No series resistors are inside the part.

PoE
- The data sheet does not mention PoE, a centre-tap current rating or any DC current rating, so
  PoE capability is not stated (treat as not rated for PoE). The cable-side centre taps are only
  accessible through the 75 ohm / 1 nF network, not on separate pins.

Other
- Operating temperature -40 .. +85 C; 750 mating cycles.
- No contact current rating and no working voltage are given.
"""
