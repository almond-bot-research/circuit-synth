"""onsemi MMSZ5266B (68 V, 500 mW zener diode, SOD-123; board MPN SZMMSZ5266BT1G): ratings.

Source: onsemi data sheet MMSZ5221BT1/D, "MMSZ52xxxT1G Series, SZMMSZ52xxxT1G Series Zener Voltage
Regulators", Rev. 17, March 2024 (7 pages), https://www.onsemi.com/pdf/datasheet/mmsz5221bt1-d.pdf
(md5 7e5a2cd4549b578ee2b5fe8ba9670680).  Tables transcribed; figures 2, 4, 5, 6, 7 and 11 read by eye from the
PDF (see NOTES).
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

DOC = "onsemi MMSZ5221BT1/D (MMSZ52xxxT1G, SZMMSZ52xxxT1G series), Rev. 17, March 2024"

PINS = ()

# Units: V, A, ohm, W, C/W. TA = 25 C unless noted.
RATINGS = {
    "type": "zener diode",
    "package": "SOD-123",
    "polarity": "cathode band (pin 1 cathode, pin 2 anode)",
    "marking": "P1",
    # 5 % tolerance electrical characteristics table, row MMSZ5266BT1G
    "vz": (
        64.60,
        68,
        71.40,
    ),  # zener voltage (min, nom, max) at IZT, junction in thermal equilibrium at TL = 30 C
    "izt": 1.8e-3,  # test current
    "zzt_max": 230,  # maximum zener impedance at IZT (AC current 0.1 x IZT, note 5)
    "zzk_max": 1600,  # maximum zener impedance at IZK
    "izk": 0.25e-3,
    "ir_max": 0.1e-6,  # maximum reverse current at VR
    "ir_vr": 52.0,  # VR for the leakage test
    "vf_max": 0.9,  # at IF = 10 mA (table heading)
    "vf_if": 10e-3,
    # Maximum ratings
    "ptot_max": 0.500,  # FR-5 board, TL = 75 C; derated 6.7 mW/C above
    "rth_ja": 340,
    "rth_jl": 150,
    "tj_range": (-55, 150),
    # Fig. 5 (typical dynamic impedance against nominal zener voltage, 1 kHz), read by eye at 68 V
    "zz_curve": ((1e-3, 190), (5e-3, 90), (20e-3, 62)),  # (A, Ohm)
    # Fig. 2 (typical temperature coefficient of VZ at IZT), read by eye at 68 V
    "tempco_typ": 65e-3,  # V/C, about 0.1 %/C
    # Fig. 6 (typical forward voltage, 25 C; drawn for the 75 V and 91 V parts), read by eye
    "vf_curve": ((1e-3, 0.70), (10e-3, 0.77), (100e-3, 0.88)),  # (A, V)
    # Fig. 7 (typical capacitance against nominal zener voltage), read by eye at 68 V
    "c_0v_typ": 35e-12,  # 25 pF at 1 V bias, 9 pF at half the zener voltage
    # Fig. 11 (zener voltage against pulse width, normalised to thermal equilibrium; curves for 47 V and 91 V)
    "vz_pulse_10ms": 0.973,  # a pulse of 10 ms reads 2.7 % under the table's value
    "source": {
        "document": DOC,
        "url": "https://www.onsemi.com/pdf/datasheet/mmsz5221bt1-d.pdf",
        "limits": "Maximum Ratings table, page 1",
        "electrical": "5% Tolerance Electrical Characteristics table, page 3, row MMSZ5266BT1G",
        "curves": "Typical Characteristics, pages 5 and 6 (figures 2, 4, 5, 6, 7 and 11)",
        "file": "downloaded on 2026-12-03, md5 7e5a2cd4549b578ee2b5fe8ba9670680; not kept in this repository",
    },
}

NOTES = """
Board part SZMMSZ5266BT1G: "SZ" prefix = automotive (AEC-Q101, PPAP capable), "T1G" = 3,000 per tape and
reel, lead-free. Electrical data are those of the MMSZ5266BT1G row.

Zener voltage 64.60 / 68 / 71.40 V at IZT = 1.8 mA, measured with the junction in thermal equilibrium at
a lead temperature of 30 C (note 4). Maximum impedance 230 Ohm at IZT and 1600 Ohm at 0.25 mA; no
typical impedance in the table. Fig. 5 (typical, 25 C, 1 kHz, AC current a tenth of the DC current) read
by eye at 68 V: about 190 Ohm at 1 mA, 90 Ohm at 5 mA, 60 to 65 Ohm at 20 mA. The model in diodes.py
follows these three (a soft knee in series with 60 Ohm): 132 Ohm at the test current.

What the model's slope stands for: it is the small-signal impedance of the junction at constant
temperature. With the junction warming under its own dissipation (340 C/W to ambient, about 65 mV/C from
Fig. 2) the DC voltage rises further: at 16 mA and 69 V, 1.1 W, far above the 0.5 W rating, the part
would not survive continuously, and for a surge of milliseconds the junction warms by part of that. The
model does not heat: its voltage at a surge current is the cold junction's.

Leakage 0.1 uA maximum at 52 V. Forward voltage 0.9 V maximum at 10 mA; Fig. 6 (typical, drawn for the
75 V and 91 V parts) has 0.70 V at 1 mA, 0.77 V at 10 mA, 0.88 V at 100 mA at 25 C.

Power: 500 mW at a lead temperature of 75 C, derated by 6.7 mW/C above; 340 C/W junction to ambient,
150 C/W junction to lead. Fig. 4 (maximum non-repetitive surge power, rectangular pulse, 25 C): about
50 W at 0.3 ms, 25 W at 1 ms, 9 W at 10 ms, 4.5 W at 100 ms, 2 W at 1 s.

Pulse against equilibrium (Fig. 11, curves for 47 V and 91 V): the table's voltage is the warm
junction's. With a pulse of 10 ms at the test current the part reads 0.973 of it (1.8 V lower at 68 V),
0.99 at 1 s, and the table's value from about 10 s on. The model has the table's value at any time
scale: for an event of milliseconds it reads up to 2.7 % high.

Capacitance (Fig. 7, typical, read by eye at 68 V): about 35 pF at 0 V, 25 pF at 1 V, 9 pF at half the
zener voltage.

Not stated: typical zener impedance in a table, clamping voltage at surge currents.
Figures 1, 3, 8, 9 and 10 were not used.
"""
