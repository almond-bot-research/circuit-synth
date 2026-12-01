"""Lite-On LTST-C190GKT (0603 green chip LED): ratings.

Source: Lite-On Technology Corporation data sheet "Part No.: LTST-C190GKT", 11 pages, form number
BNS-OD-C131/A4 (no specification number or revision printed). There is no PDF for this part in
the repository; the data sheet was downloaded from a distributor mirror into
pindata/work_io/dl/LTST-C190GKT_xon.pdf (see NOTES).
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

DOC = "Lite-On LTST-C190GKT data sheet (form BNS-OD-C131/A4, 11 pages), revision not printed"

PINS = ()

RATINGS = {
    "vf": {
        "20mA": (None, 2.1, 2.6)
    },  # V min / typ / max at IF = 20 mA (min not stated)
    "if_max": 0.030,  # A, DC forward current at Ta = 25 C
    "if_derating": 0.6e-3,  # A per C, linear derating from 50 C
    "if_peak": 0.120,  # A, 1/10 duty cycle, 0.1 ms pulse width
    "vr_max": 5.0,  # V, reverse voltage
    "ir": 10e-6,  # A max at VR = 5 V
    "pd_max": 0.100,  # W
    "iv_mcd": {"10mA": (1.8, 6.0, None)},  # mcd min / typ / max at IF = 10 mA
    "capacitance": 35e-12,  # F typ at VF = 0, 1 MHz
    "source": "Lite-On LTST-C190GKT data sheet (BNS-OD-C131/A4): Absolute Maximum Ratings at "
    "Ta = 25 C (page 2), Electrical / Optical Characteristics at Ta = 25 C (page 4)",
}

NOTES = """
Data sheet origin
- No data sheet for the LTST-C190GKT is stored in the repository. A copy was fetched from the web
  (search by part number only) from
  https://xonstorage.z8.web.core.windows.net/pdf/liteon_ltstc190gkt_apr22_xonlink.pdf
  and saved as pindata/work_io/dl/LTST-C190GKT_xon.pdf
  (sha256 451534c3c7be0f3be6c8fe6a4897002f2992941bd3c8bfb3a1ef6e5fa1136362). It is a third-party
  mirror of the Lite-On document, not the manufacturer site (the manufacturer site and one
  distributor rejected the download). The file was only converted to text, never executed.
  The numbers below should be re-checked against a manufacturer copy before they are relied on.

Values (Ta = 25 C)
- Lens water clear, source GaP on GaP green; peak wavelength 565 nm, dominant 569 nm typ.
- Absolute maximum: power dissipation 100 mW; DC forward current 30 mA, derating linearly
  0.6 mA/C from 50 C; peak forward current 120 mA (1/10 duty cycle, 0.1 ms pulse); reverse
  voltage 5 V; operating -55..+85 C.
- Forward voltage at IF = 20 mA: typ 2.1 V, max 2.6 V; minimum not stated.
- Reverse current 10 uA max at VR = 5 V. Capacitance 35 pF typ (VF = 0, 1 MHz).
- Luminous intensity at IF = 10 mA: 1.8 min / 6.0 typ mcd (bins G..L: 1.8 .. 18 mcd);
  viewing angle 130 degrees.
- VF at currents other than 20 mA is only available from the typical curves (not read).
- Cathode marking is shown in the package drawing (image), not in the text.
"""
