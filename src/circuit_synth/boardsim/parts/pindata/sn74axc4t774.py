"""Texas Instruments SN74AXC4T774: pin data.

Source: Texas Instruments SCES898C, July 2019, revised May 2022 (SN74AXC4T774), 4-bit dual-supply
bus transceiver with independent direction control.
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

DOC = "Texas Instruments SCES898C (SN74AXC4T774), rev C, May 2022"

PINS = (
    PinSpec(
        "VCCA",
        POWER_IN,
        op_min=0.65,
        op_max=3.6,
        abs_max=4.2,
        abs_min=-0.5,
        decap=0.1e-6,
        note="abs max 5.1; operating 5.3; 0.1 uF bypass recommended at the supply pins (8.4.1 layout "
        "guidelines; 1 uF + 0.1 uF improves transients)",
    ),
    PinSpec(
        "VCCB",
        POWER_IN,
        op_min=0.65,
        op_max=3.6,
        abs_max=4.2,
        abs_min=-0.5,
        decap=0.1e-6,
        note="abs max 5.1; operating 5.3; 0.1 uF bypass recommended at the supply pins (8.4.1)",
    ),
    PinSpec("GND", GND),
    PinSpec(
        r"A[1-4]",
        IO,
        supply="VCCA",
        abs_max=4.2,
        abs_min=-0.5,
        vih="min(max(1.6, min(2.0, 4*VCCA/3 - 2.0)), max(min(0.7*VCCA, max(0.65*VCCA, 0.7)), 0.95*VCCA - 0.585))",
        vil="min(max(0.3*VCCA, min(0.35*VCCA, 0.85*VCCA - 0.55)), max(0.7, min(0.8, VCCA/3 - 0.2)))",
        voh="VCCA-0.1",
        vol=0.1,
        iol=100e-6,
        pull="down:71k",
        tolerant_off=True,
        cin=6.5e-12,
        note="abs max 4.2 V as input / Hi-Z / power-off (5.1; only VCCA+0.2 while driving); VIH/VIL: "
        "table 5.3 with VCCI = VCCA, the expression equals the table inside each listed range "
        "and interpolates in the gaps (see NOTES); VOH VCCO-0.1 at -100 uA, VOL 0.1 at 100 uA "
        "(5.5); 71k typ pull-down (7.3.9); Ioff +-4 uA with VCCA = 0 and 0..3.6 V applied "
        "(5.5, 7.3.3); Cio 6.5 pF typ at 3.3 V",
    ),
    PinSpec(
        r"B[1-4]",
        IO,
        supply="VCCB",
        abs_max=4.2,
        abs_min=-0.5,
        vih="min(max(1.6, min(2.0, 4*VCCB/3 - 2.0)), max(min(0.7*VCCB, max(0.65*VCCB, 0.7)), 0.95*VCCB - 0.585))",
        vil="min(max(0.3*VCCB, min(0.35*VCCB, 0.85*VCCB - 0.55)), max(0.7, min(0.8, VCCB/3 - 0.2)))",
        voh="VCCB-0.1",
        vol=0.1,
        iol=100e-6,
        pull="down:71k",
        tolerant_off=True,
        cin=6.5e-12,
        note="as the A port with VCCB: abs max 5.1, VIH/VIL 5.3 (VCCI = VCCB), VOH/VOL 5.5, "
        "71k typ pull-down (7.3.9), Ioff with VCCB = 0 (5.5, 7.3.3), Cio 6.5 pF typ",
    ),
    PinSpec(
        r"DIR[1-4]",
        IN,
        supply="VCCA",
        abs_max=4.2,
        abs_min=-0.5,
        vih="min(max(1.6, min(2.0, 4*VCCA/3 - 2.0)), max(min(0.7*VCCA, max(0.65*VCCA, 0.7)), 0.95*VCCA - 0.585))",
        vil="min(max(0.3*VCCA, min(0.35*VCCA, 0.85*VCCA - 0.55)), max(0.7, min(0.8, VCCA/3 - 0.2)))",
        tolerant_off=True,
        cin=4.5e-12,
        note="control input referenced to VCCA (5.3); H = A to B, L = B to A; no internal pull stated "
        "(unused inputs must be held at VCC or GND, 5.3 note 2); may be driven to 3.6 V above "
        "VCCA (7.3.5) and with the supply off (7.3.3); Ci 4.5 pF typ",
    ),
    PinSpec(
        "OE",
        IN,
        supply="VCCA",
        abs_max=4.2,
        abs_min=-0.5,
        vih="min(max(1.6, min(2.0, 4*VCCA/3 - 2.0)), max(min(0.7*VCCA, max(0.65*VCCA, 0.7)), 0.95*VCCA - 0.585))",
        vil="min(max(0.3*VCCA, min(0.35*VCCA, 0.85*VCCA - 0.55)), max(0.7, min(0.8, VCCA/3 - 0.2)))",
        tolerant_off=True,
        cin=4.5e-12,
        note="active-low output enable (OE-bar), referenced to VCCA (5.3); H = all I/O Hi-Z; "
        "no internal pull stated; Ci 4.5 pF typ",
    ),
)

NOTES = """
All numbers from SCES898C; "5.x" = section 5 tables.

Function table (7.4, each transceiver; OE-bar and DIRx referenced to VCCA)
  OE  DIR   A port            B port            operation
  L   L     output (enabled)  input (Hi-Z)      B data to A bus
  L   H     input (Hi-Z)      output (enabled)  A data to B bus
  H   X     input (Hi-Z)      input (Hi-Z)      isolation
Each of the four channels has its own DIRx; OE-bar is common.

Supplies
- VCCA and VCCB each 0.65..3.6 V, independent, any power-up order (7.3.6 glitch-free sequencing,
  7.3.8 fully configurable dual rail).
- Abs max -0.5..4.2 V on both supplies, on inputs and on outputs in Hi-Z or power-off; an output
  that is driving may only see -0.5..VCCO+0.2 V.
- VCC isolation (7.3.4): inputs and outputs are high impedance when either supply is < 100 mV.
- Ioff / partial power down (7.3.3, 5.5): with the supply of a port at 0 V, pins at 0..3.6 V leak
  at most +-4 uA (-40..85 C), +-8 uA (up to 125 C). Tri-state leakage IOZ has the same limits.
- Over-voltage tolerant inputs (7.3.5): inputs may be driven above the supply up to the 3.6 V of 5.3.

Input thresholds (5.3). Data inputs use the supply of their own port (VCCI); DIRx and OE use VCCA.
  VCCI range       VIH min        VIL max
  0.65 - 0.75 V    0.70 x VCCI    0.30 x VCCI
  0.76 - 1 V       0.70 x VCCI    0.30 x VCCI
  1.1 - 1.95 V     0.65 x VCCI    0.35 x VCCI
  2.3 - 2.7 V      1.6 V          0.7 V
  3 - 3.6 V        2 V            0.8 V
  (at 1.8 V: VIH 1.17 V, VIL 0.63 V; at 3.3 V: VIH 2.0 V, VIL 0.8 V)
The vih / vil expressions in PINS are a piecewise form of this table: exact inside each listed
range, linear interpolation in the unlisted gaps (1.0-1.1 V, 1.95-2.3 V, 2.7-3.0 V).

Output levels (5.5), VCCO = supply of the driving port
- VOH >= VCCO - 0.1 V at -100 uA (0.7..3.6 V); 0.85 V at -3 mA (1.1 V); 1.05 V at -6 mA (1.4 V);
  1.2 V at -8 mA (1.65 V); 1.75 V at -9 mA (2.3 V); 2.3 V at -12 mA (3 V).
- VOL <= 0.1 V at 100 uA; 0.25 V at 3 mA (1.1 V); 0.35 V at 6 mA (1.4 V); 0.45 V at 8 mA (1.65 V);
  0.55 V at 9 mA (2.3 V); 0.7 V at 12 mA (3 V).

Pull-downs (7.3.9)
- 71 kohm typ integrated pull-down on every data I/O (A and B), so data pins may be left floating.
  "If an external pull-up is required, it should be no larger than 7 kohm to avoid contention with
  the 71 kohm internal pull-down." A 10k pull-up gives 0.877 x VCC (71 / 81, computed), which still
  exceeds VIH at 1.8 V and 3.3 V but is outside this recommendation.
- No pull is stated for DIRx and OE: unused inputs must be held at VCC or GND (5.3 note 2).

Capacitance (5.5, typ at 3.3 V): control inputs Ci 4.5 pF; data I/O Cio 6.5 pF.
"""
