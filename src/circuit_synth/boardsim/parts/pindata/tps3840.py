"""Texas Instruments TPS3840 (TPS3840DL30 and TPS3840PL45): pin data.

Source: Texas Instruments SNVSB03E, "TPS3840 Nano Power, High Input Voltage Supervisor With MR and
Programmable Delay", December 2018, revised May 2026 as printed (text file TPS3840.txt).

One file covers two output types. PINS describes the open-drain variant (TPS3840DLxx). The push-pull
active-low variant (TPS3840PLxx) differs only in the RESET pin: see PINS_PL and VARIANTS at the end.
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

DOC = "Texas Instruments SNVSB03E (TPS3840), rev E, May 2026"

_COMMON = (
    PinSpec(
        "VDD",
        POWER_IN,
        op_min=1.5,
        op_max=10,
        abs_max=12,
        decap=100e-9,
        note="supply and monitored input. Abs max 12 V (6.1); operating 1.5 V .. 10 V (6.3). Input "
        "capacitor recommended (8.3): minimum 0.1 uF ceramic close to the pin (8.4.1), 0.1 uF .. 1 uF "
        "for noisy applications (7.3.1). Supply current 300 nA typ / 700 nA max",
    ),
    PinSpec("GND", GND, note="ground (Table 5-1)"),
    PinSpec(
        "MR/NC",
        IN,
        supply="VDD",
        abs_max="min(VDD, 12)",
        vih="0.7*VDD",
        vil=0.6,
        pull="up:100k",
        note="manual reset, active low: V_MR_L max 600 mV, V_MR_H min 0.7 x VDD (6.5). Internal pull-up "
        "to VDD 100 kohm typ (RMR; no min/max); may be left floating. Abs max table value is 12 V, "
        "but footnote 2 of 6.1 and 7.3.3 say VMR must not be higher than VDD, hence the expression. "
        "A level between the thresholds draws extra current from VDD. Pulse >= 300 ns typ to reset",
    ),
    PinSpec(
        "CT",
        ANALOG,
        abs_max=5.5,
        note="reset delay capacitor to GND, <= 10 uF recommended; leave floating for the shortest delay "
        "(keep parasitic capacitance < 5 pF then). Internal resistance RCT 350/500/650 kohm. "
        "Abs max -0.3 V .. 5.5 V (6.1). Delay equation in NOTES (7.3.2)",
    ),
)

PINS = (
    PinSpec(
        "RESET",
        OD,
        abs_max=12,
        vol=0.2,
        iol=2e-3,
        note="TPS3840DL: open-drain, active-low reset; needs a pull-up, to any voltage up to 10 V "
        "independent of VDD (7.3.4.1; recommended 0 .. 10 V, +-5 mA, 6.3). Abs max 12 V, +-70 mA (6.1). "
        "VOL <= 200 mV at 2 mA sink for 1.5 V < VDD < 5 V and VDD < VIT- (6.5). Leakage <= 90 nA at "
        "VDD = VRESET = 5.5 V. Output undefined below VPOR (950 mV max for DL)",
    ),
) + _COMMON

PINS_PL = (
    PinSpec(
        "RESET",
        OUT,
        supply="VDD",
        abs_max="VDD+0.3",
        voh="0.8*VDD",
        vol=0.2,
        iol=2e-3,
        note="TPS3840PL: push-pull, active-low reset, no pull-up needed. Abs max VDD + 0.3 V, +-70 mA (6.1). "
        "VOL <= 200 mV at 2 mA sink (1.5 V < VDD < 5 V, VDD < VIT-); VOH >= 0.8 x VDD at 2 mA source "
        "(1.5 V < VDD < 5 V) and at 5 mA source (5 V < VDD < 10 V), VDD > VIT+ (6.5). Recommended "
        "current +-5 mA (6.3). Output undefined below VPOR (300 mV max for PL)",
    ),
) + _COMMON

# Part-number prefix -> pin tuple. PINS (above) is the DL tuple.
VARIANTS = {
    "TPS3840DL": PINS,
    "TPS3840PL": PINS_PL,
}

NOTES = """
All values from SNVSB03E table 6.5 / 6.6 unless a section is named. Format min / typ / max.
Conditions of 6.5 / 6.6: 1.5 V <= VDD <= 10 V, CT = MR = open, 100 kohm pull-up to VDD, 10 pF load,
-40 C .. 125 C; typical at 25 C.

Part-number decoding (Figure 4-1, 7.3.4, Table 9-2): TPS3840 <output type> <threshold> <package>
- DL = open-drain, active-low RESET (needs a pull-up resistor, may be pulled up to 10 V).
- PL = push-pull, active-low RESET.
- PH = push-pull, active-high RESET.
- Two digits = negative-going threshold VIT- in units of 0.1 V (16 = 1.6 V ... 49 = 4.9 V).
- DBV = SOT-23-5.
- TPS3840DL30: open-drain active-low, VIT- = 3.0 V, hysteresis 0.100 V nominal (Table 9-2).
- TPS3840PL45: push-pull active-low, VIT- = 4.5 V, hysteresis 0.200 V nominal (Table 9-2).
- This file: PINS = DL variant; PINS_PL = PL variant; VARIANTS maps the part-number prefix to the tuple.
  The PH variant is not modelled (not on the board).

Threshold
- VIT- accuracy -1.5 % / 1 % typ / +1.5 % (-40 C .. 125 C).
  (The 1 % in the TYP column is printed as is; it reads as a typical accuracy figure.)
- Hysteresis VHYS: 175 / 200 / 225 mV for VIT- = 3.1 V .. 4.9 V; 75 / 100 / 125 mV for VIT- = 1.6 V .. 3.0 V.
- VIT+ = VIT- + VHYS.
- Derived for DL30: VIT- 2.955 .. 3.045 V; VIT+ 3.03 .. 3.17 V.
- Derived for PL45: VIT- 4.4325 .. 4.5675 V; VIT+ 4.6075 .. 4.7925 V.

Reset delay with CT (7.3.2)
- tD = -ln(0.29) x RCT x CCT_EXT + tD(no cap) (eq. 3), simplified: tD = 618937 x CCT_EXT + 50 us (eq. 4)
  (CCT_EXT in F, tD in s).
- tD minimum = -ln(0.36) x RCT(min) x CCT(min) + tD(no cap, min) (eq. 6).
- tD maximum = -ln(0.26) x RCT(max) x CCT(max) + tD(no cap, max) (eq. 7).
- RCT 350 / 500 / 650 kohm.
- Table 6.6: tD with CT open 50 us (printed in the MAX column; no min given, so tD(no cap, min) is not
  stated); 6.2 ms typ with 10 nF; 619 ms typ with 1 uF.
- Capacitor no larger than 10 uF (about 6.2 s) so that it can discharge fully during a fault.
- After MR is released the same delay tD applies (tMR_tD = tD).

Manual reset (7.3.3)
- V_MR_L 600 mV max; V_MR_H 0.7 x VDD min.
- Internal pull-up RMR 100 kohm typ to VDD; MR may float.
- tMR_PW (pulse to initiate reset) 300 ns typ; tMR_RES (MR low to reset) 700 ns typ at VDD = 4.5 V.
- VMR must not be higher than VDD; a logic level below VDD draws additional current from VDD.

Power-on reset voltage VPOR (minimum VDD for a controlled output; VDD slew rate <= 100 mV/us)
- PL: 300 mV max (VOL(max) = 200 mV, sink 200 nA).
- DL: 950 mV max (VOL(max) = 0.2 V, sink 5.6 uA).
- PH: 950 mV max (VOH, source 500 nA).
- Below VPOR the output is undefined (Table 7-1, 7.4.3).

Output drive
- DL and PL: VOL <= 200 mV at 2 mA sink (1.5 V < VDD < 5 V, VDD < VIT-).
- PL: VOH >= 0.8 x VDD at 2 mA source (1.5 V < VDD < 5 V) and at 5 mA source (5 V < VDD < 10 V).
- DL: open-drain leakage <= 90 nA (VDD = VRESET = 5.5 V, output high-Z).
- Recommended RESET current +-5 mA, voltage 0 .. 10 V (6.3); abs max +-70 mA.

Timing
- Start-up delay tSTRT 100 / 220 / 350 us (CT open; a CT capacitor adds tD).
- Propagation delay VDD falling below VIT-: tP_HL 15 typ / 30 max us (VDD from VIT+ to VIT- minus 10 %).
- Glitch immunity tGI_VIT- 10 us typ at 5 % overdrive below VIT-.

Truth table (Table 7-1), active-low RESET
- VDD < VPOR: undefined.  VPOR < VDD < VIT-: low (MR ignored).
- VDD >= VIT-, MR low: low.  VDD >= VIT-, MR high or floating: high (after tD).

Other
- Supply current 300 nA typ / 700 nA max (VDD > VIT+).
- Supply: 12 V abs max on VDD; input capacitor between VDD and GND recommended (8.3).

Not stated in the data sheet: pin capacitances, min / max of the MR pull-up resistance, minimum of the
no-capacitor delay, output drive above the listed conditions.
"""
