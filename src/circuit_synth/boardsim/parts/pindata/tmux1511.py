"""Texas Instruments TMUX1511 (four 1:1 SPST signal switches, powered-off protection, 1.8 V logic): pin data.

Source: Texas Instruments SCDS390B - September 2018 - Revised March 2025 (TMUX1511). Pin numbers are those of the
PW package (TSSOP-14), figure 4-1; the RSV (UQFN-16) and RWB (X2QFN-12) packages have the same pin names (the
X2QFN has SEL1 and SEL2 only: SEL1 controls channels 1 and 2 there, SEL2 channels 3 and 4, section 7.2).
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

DOC = "Texas Instruments SCDS390B (TMUX1511), rev B (March 2025)"

# Section 5.5 (electrical characteristics, VDD 1.5 V to 5.5 V, -40 to +125 degC) and 5.6 (dynamic characteristics).
R_ON_TYP = 2.0  # ohms, at VDD 3.3 V and 25 degC
R_ON_MAX = 4.5  # ohms, VS 0 V to 2 x VDD, 8 mA
C_ON_TYP = 3.3e-12  # F, source and drain on capacitance (switch on, 1 MHz)
C_ON_MAX = 6e-12
C_OFF_TYP = 2.5e-12  # F, source and drain off capacitance (switch off, 1 MHz)
C_OFF_MAX = 4e-12
I_POFF_MAX = 2e-6  # A, powered-off I/O pin leakage: VDD 0 V, VS 0 V to 3.6 V, VD 0 V (10 nA at 25 degC to 3 V)
I_OFF_MAX = 100e-9  # A, off leakage with the supply up (switch off)
V_POFF_MAX = 3.6  # V, highest signal voltage with VDD below 1.5 V (section 5.3)
V_SIGNAL_MAX = 5.5  # V, highest signal voltage with VDD up: 2 x VDD, 5.5 V at most (section 5.3)
T_ON_VDD_MAX = 60e-6  # s, VDD to output, 20 us typ (section 5.7)
T_OFF_VDD_MAX = 4e-6  # s, 1.2 us typ
T_TRAN_MAX = 80e-9  # s, from the control input, VDD < 2.5 V (55 ns at 2.5 V to 5.5 V)

PINS = (
    PinSpec(
        "VDD",
        POWER_IN,
        op_min=1.5,
        op_max=5.5,
        abs_max=6.0,
        abs_min=-0.5,
        decap=100e-9,
        note='pin 14 (PW), "Positive power supply ... For reliable operation, connect a decoupling capacitor '
        'ranging from 0.1uF to 10uF between VDD and GND" (pin functions). abs max -0.5..6 V (section 5.1). '
        "Operating 1.5..5.5 V (section 5.3). Supply current 37 uA typ, 70 uA max (section 5.5)",
    ),
    PinSpec("GND", GND, note='pin 7 (PW), "Ground (0V) reference" (pin functions)'),
    PinSpec(
        "SEL[1-4]",
        IN,
        supply="VDD",
        abs_max=6.0,
        abs_min=-0.5,
        vih=1.2,
        vil=0.45,
        pull="down:6M",
        tolerant_off=True,
        cin=3e-12,
        note='pins 1, 4, 10, 13 (PW), "Select pin x: controls state of switch #x (logic low = OFF, logic high = '
        'ON). Internal 6MOhm pull-down to GND" (pin functions; truth table 7-1). abs max -0.5..6 V, not '
        "referenced to VDD (section 5.1); recommended 0..5.5 V (section 5.3). VIH 1.2 V min, VIL 0.45 V max "
        'at any VDD from 1.5 V to 5.5 V: "Regardless of the VDD voltage, the control input thresholds remain '
        'fixed" (sections 5.5, 7.3.3). Input leakage +/-2 uA max, RPD 6 MOhm typ, CI 3 pF typ (section 5.5). '
        'tolerant_off: Fail-Safe Logic, "allows voltages on the control pins to be applied before the supply '
        'pin ... the select pins of the TMUX1511 to be ramped to 5.5V while VDD = 0V" (section 7.3.5)',
    ),
    PinSpec(
        "[SD][1-4]",
        ANALOG,
        supply="VDD",
        abs_max=6.0,
        abs_min=-0.5,
        tolerant_off=True,
        cin=C_OFF_MAX,
        note='pins 2, 3, 5, 6, 8, 9, 11, 12 (PW), "Source pin x / Drain pin x. Can be an input or output" (pin '
        "functions); the channel conducts equally in both directions (section 7.3.1). abs max -0.5..6 V, not "
        "referenced to VDD; continuous current +/-25 mA (section 5.1). Recommended signal range: 0 V to 2 x VDD, "
        "5.5 V at most, with VDD >= 1.5 V; 0 V to 3.6 V with VDD < 1.5 V (section 5.3): the part's check holds "
        'the nets against both. tolerant_off: powered-off protection, "When the TMUX1511 is powered-off, the '
        'I/Os of the device remain in a high-Z state" (section 7.3.4), leakage 2 uA max with VDD = 0 V and 0 V '
        "to 3.6 V on the pin (section 5.5). cin is COFF, 4 pF max (2.5 pF typ): the capacitance of a pin whose "
        "channel is off. A channel that is on is 6 pF max (3.3 pF typ) for both pins together (CON, section 5.6)",
    ),
)
