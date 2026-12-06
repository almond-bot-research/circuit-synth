"""Texas Instruments LM5148: pin data.

Source: Texas Instruments SNVSC01, "LM5148 80-V Synchronous Buck DC/DC Controller",
February 2023 (initial release, no revision letter; text file LM5148RGYR.txt).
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

DOC = "Texas Instruments SNVSC01 (LM5148), initial release, February 2023"

PINS = (
    PinSpec(
        "NC",
        NC,
        note="pins 1, 2, 22, 23, 24: connect to GND at the exposed pad to improve heat spreading (Table 6-1)",
    ),
    PinSpec(
        "CNFG",
        ANALOG,
        abs_max=5.5,
        note="configuration strap: resistor to ground, read and latched after VCC > 3.3 V typ (8.3.15, "
        "Table 8-2; decode in NOTES). Abs max -0.3 V .. 5.5 V to AGND (7.1)",
    ),
    PinSpec(
        "RT",
        ANALOG,
        abs_max=6.5,
        note="frequency programming resistor to AGND, 100 kHz .. 2.2 MHz (8.3.5); pin regulates at "
        "0.5 V typ for 10 kohm < RRT < 100 kohm (7.5). Abs max 6.5 V (7.1), recommended <= 5.25 V (7.3)",
    ),
    PinSpec(
        "EXTCOMP",
        ANALOG,
        abs_max=6.5,
        note="transconductance error amplifier output; external compensation network to AGND, or 10 kohm "
        "to VDDA to select internal compensation (8.3.10). Abs max 6.5 V (7.1); clamp 2.1 V typ (7.5)",
    ),
    PinSpec(
        "FB",
        ANALOG,
        abs_max=6.5,
        note="feedback / output-voltage select: 0.8 V regulation with external divider; FB to VDDA "
        "directly = 3.3 V, via 24.9 kohm = 5 V, via 49.9 kohm = 12 V (Table 8-1, Table 6-1). "
        "Abs max 6.5 V (7.1); input bias <= 75 nA (7.5)",
    ),
    PinSpec(
        "AGND",
        GND,
        note="analog ground (Table 6-1); PGND to AGND -0.3 V .. 0.3 V (7.3)",
    ),
    PinSpec(
        "VDDA",
        POWER_OUT,
        op_min=4.75,
        op_max=5.25,
        abs_max=6.5,
        decap=100e-9,
        note="internal analog bias regulator output; op_min/op_max = regulation 4.75/5/5.25 V (7.5); "
        "regulates at 3.3 V in PFM mode at light or no load (8.3.2). Bypass with 100 nF or higher "
        "ceramic to AGND (8.3.2). Abs max 6.5 V (7.1). Output resistance 5.5 ohm typ",
    ),
    PinSpec(
        "VCC",
        POWER_OUT,
        op_min=4.7,
        op_max=5.3,
        abs_max=6.5,
        decap=2.2e-6,
        note="5 V bias regulator output for gate drivers and control; op_min/op_max = regulation "
        "4.7/5/5.3 V at 0 .. 100 mA (7.5; 7.3 lists 5 V nominal, 5.25 V max). Ceramic capacitor "
        "VCC to PGND, recommended range 2.2 uF .. 10 uF (8.3.2). Abs max 6.5 V (7.1). "
        "Current limit 115 mA min, 170 mA typ",
    ),
    PinSpec(
        "PGND", GND, note="power ground, return of the low-side gate driver (Table 6-1)"
    ),
    PinSpec(
        "LO",
        OUT,
        supply="VCC",
        abs_max="VCC+0.3",
        note="low-side MOSFET gate driver output, swings PGND .. VCC. Abs max LO to PGND -0.3 V .. "
        "VVCC + 0.3 V, -1.5 V for transients < 20 ns (7.1). Typical only: high-state drop 130 mV at "
        "100 mA source, low-state 50 mV at 100 mA sink; 2.2 A peak source, 3.2 A peak sink (7.5); "
        "no min/max VOH/VOL stated",
    ),
    PinSpec(
        "VIN",
        POWER_IN,
        op_min=3.5,
        op_max=80,
        abs_max=85,
        note="supply input of the VCC regulator. Abs max 85 V (7.1); operating 3.5 V .. 80 V (7.3). "
        "No bypass value stated for the pin (layout section only asks for a small loop to its "
        "decoupling capacitor). 8.3.1: add a Schottky diode in series with VIN if VIN can drop more "
        "than 2 V below VOUT (internal ESD diode from VOUT to VIN)",
    ),
    PinSpec(
        "HO",
        ANALOG,
        abs_max=None,
        note="high-side MOSFET gate driver output, swings SW .. CBOOT. Abs max only relative to SW: "
        "HO to SW -0.3 V .. VHB + 0.3 V, -5 V for transients < 20 ns (7.1). Typical only: high-state "
        "drop 106 mV at 100 mA, low-state 50 mV at 100 mA; 2.2 A peak source, 3.2 A peak sink (7.5)",
    ),
    PinSpec(
        "SW",
        ANALOG,
        abs_max=85,
        note="switch node sense and high-side driver return. Abs max SW to PGND -0.3 V .. 85 V, -5 V for "
        "transients < 20 ns (7.1); recommended <= 80 V (7.3)",
    ),
    PinSpec(
        "CBOOT",
        ANALOG,
        abs_max=None,
        note="bootstrap supply of the high-side driver (internal diode from VCC, 0.63 typ / 0.8 max V "
        "drop at 20 mA). Abs max only relative to SW: CBOOT to SW -0.3 V .. 6.5 V (7.1), recommended "
        "5 V nominal, 5.25 V max (7.3). 0.1 uF ceramic between CBOOT and SW (8.3.14). "
        "CBOOT-SW UVLO 2.83 V rising / 2.5 V falling typ",
    ),
    PinSpec(
        "VCCX",
        POWER_IN,
        op_max=5.25,
        abs_max=6.5,
        note="optional external bias input: if VVCCX > 4.3 V (4.1/4.3/4.4 V rising, 130 mV hysteresis) "
        "it is connected to VCC and the internal regulator is disabled (7.5, 8.3.2). Tie to PGND if "
        "unused; never above 6.5 V (8.3.2). No op_min because 0 V (unused) is a valid state",
    ),
    PinSpec(
        "PG/SYNCOUT",
        OD,
        abs_max=6.5,
        vol=0.8,
        iol=2e-3,
        note="open-collector power good; VPG-OL <= 0.8 V at 2 mA (7.5). Abs max 6.5 V (7.1). 100 kohm "
        "pull-up to the logic rail recommended (8.3.4). In dual-phase primary mode (RCNFG 54.9 kohm "
        "or 71.5 kohm) the pin is instead a 180 degree shifted SYNCOUT clock (Table 6-1, 7.5)",
    ),
    PinSpec(
        "PFM/SYNC",
        IN,
        abs_max=6.5,
        vih=2.0,
        vil=0.8,
        note="mode / sync input: VPFM-HI 2.0 V (max column), VPFM-LO 0.8 V (min column) (7.5). Tie to "
        "VDDA = diode emulation (PFM), tie to AGND = forced PWM, logic clock = synchronisation "
        "(8.4.2). Abs max 6.5 V (7.1). No internal pull stated",
    ),
    PinSpec(
        "EN",
        IN,
        abs_max=85,
        vih=1.05,
        vil=0.95,
        note="precision enable: VEN-HIGH rising 0.95/1.0/1.05 V (7.5). vih = 1.05 V. No separate falling "
        "threshold is specified: hysteresis is a 10 uA (8 .. 12 uA) current, so vil is taken as the "
        "threshold minimum 0.95 V (not switching below it; standby with VCC active). Full shutdown "
        "below VSDN 0.5 V typ (no min/max). Abs max 85 V (7.1), recommended <= 80 V (7.3). "
        "Do not leave floating (8.3.3)",
    ),
    PinSpec(
        r"ISNS\+",
        ANALOG,
        abs_max=60,
        note="current sense amplifier input, inductor side of the shunt (Kelvin). Abs max -0.3 V .. 60 V to "
        "AGND; VOUT to ISNS+ -0.3 V .. 0.3 V (7.1); recommended <= 55 V (7.3). Bias 15 nA typ",
    ),
    PinSpec(
        "VOUT",
        ANALOG,
        abs_max=60,
        note="output voltage sense and current sense amplifier reference, output side of the shunt. "
        "Abs max -0.3 V .. 60 V (7.1); recommended 0.8 V .. 55 V output range (7.3)",
    ),
    PinSpec(
        "EP",
        GND,
        note="exposed pad: connect to AGND and PGND on the PCB (pin configuration note, section 6)",
    ),
)

NOTES = """
All values from SNVSC01 table 7.5 unless a section is named. Format min / typ / max.

Reference and output voltage (8.3.8)
- VREF (regulated FB voltage) 795 / 800 / 808 mV.
- Fixed outputs selected by a resistor from FB to VDDA (Table 8-1): 0 ohm = 3.3 V, 24.9 kohm = 5 V,
  49.9 kohm = 12 V, not installed = external divider. Select windows RFB-OPT1 (5 V) 23 / 25 / 27 kohm,
  RFB-OPT2 (12 V) 47 / 50 / 53 kohm. Fixed setpoints: 3.267 / 3.3 / 3.33 V; 4.95 / 5.0 / 5.05 V;
  11.88 / 12 / 12.12 V. (The table 7.5 test condition for 12 V uses 48.7 kohm, the text 49.9 kohm.)
- External divider: RFB1 = (VOUT / VREF - 1) x RFB2 (eq. 6); recommended starting value for RFB2
  10 kohm .. 20 kohm; output range 0.8 V .. 55 V.
- The FB configuration is latched until VCC falls below its UVLO.

Switching frequency (8.3.5)
- RT (kohm) = (10^6 / FSW (kHz) - 53) / 45 (eq. 4); range 100 kHz .. 2.2 MHz.
- Table points: 97.6 kohm -> 0.22 MHz typ; 9.52 kohm -> 1.98 / 2.2 / 2.42 MHz; 220 kohm -> 100 kHz typ.
- RT pin voltage 0.5 V typ.
- Minimum on-time tON(min) 50 ns typ; minimum off-time tOFF(min) 90 ns typ.
  VOUT / VIN > tON(min) x FSW (eq. 7); dropout when VIN = VOUT x tP / (tP - tOFF) (eq. 1), up to ~99 % duty.
- Spread spectrum (DRSS, when enabled by CNFG): frequency change 7 % typ, modulation 8.2 .. 16.2 kHz.

Enable / UVLO (8.3.3)
- VEN-HIGH rising (enable switching) 0.95 / 1.0 / 1.05 V.
- Hysteresis current IEN-HYS -12 / -10 / -8 uA (sourced when enabled, VEN = 1.1 V).
- VSDN shutdown-to-standby threshold 0.5 V typ (rising; no min/max).
- EN < 0.5 V: shutdown, 2.3 typ / 3.8 max uA from VIN. 0.5 V .. 1 V: standby, VCC regulator on,
  not switching, 124 uA typ. EN > 1 V: switching.
- Divider: RUV1 = (VIN(on) - VIN(off)) / IHYS (eq. 2); RUV2 = RUV1 x VEN / (VIN(on) - VEN) (eq. 3).
- EN can be connected to up to 80 V; do not leave it floating.

Current limit and current sense (8.3.12, 8.3.13)
- Current limit threshold VCS-TH (ISNS+ to VOUT) 49 / 60 / 73 mV.
- Current sense amplifier gain GCS 9 / 10 / 10.8 V/V; ISNS+ to output delay 65 ns typ; bias 15 nA typ.
- Shunt: RS = VCS-TH / (IOUT(CL) + delta-IL / 2).
- Hiccup: 512 switching cycles of cycle-by-cycle limiting (counter resets after four consecutive
  cycles without hitting the limit), then HO and LO are disabled and soft start is pulled low for
  16384 cycles, then a new soft start. Hiccup is disabled during soft start until FB > 0.4 V.
- Soft-start voltage is clamped 150 mV above FB during overcurrent, after sixteen overcurrent events.

Slope compensation (8.3.11)
- Internal slope 600 mV/us at RRT = 9.52 kohm; 50 mV/us at RRT = 97.6 kohm.
- Ideal inductance for slope compensation equal to one times the inductor down-slope:
  LO-IDEAL (uH) = VOUT (V) x RS (mohm) / (24 x FSW (MHz)) (eq. 9).

Error amplifier (8.3.10)
- gm, external compensation: 1020 min / 1200 typ uS. gm, internal compensation: 30 uS typ.
- Internal compensation is selected by 10 kohm from EXTCOMP to VDDA (400 kohm, 50 pF, 1 pF internal);
  otherwise external compensation. Latched until VCC drops below its UVLO.
- EA source / sink current 180 uA typ; COMP clamp 2.1 V typ; FB bias <= 75 nA.

Soft start (8.3.7)
- Internal fixed soft-start time tSS-INT 1.9 / 3 / 4.6 ms. No external soft-start pin.

Power good (8.3.4)
- UV trip (VOUT falling) 90 / 92 / 94 % of the regulation voltage; UV hysteresis 3.6 % typ.
- OV trip (VOUT rising) 108 / 110 / 112 %; OV hysteresis 3.4 % typ.
- OV and UV filter (deglitch) time 25 us typ. (The functional block diagram labels the block
  "PG DELAY 25 ms"; table and text both say 25 us.)
- Open collector; VPG-OL <= 0.8 V at 2 mA. Low during soft start, when disabled and in thermal shutdown.
- 100 kohm pull-up recommended.
- 8.3.4 says the pin "becomes a synchronization clock output" when configured as a primary
  controller; Table 6-1 and table 7.5 restrict this to dual-phase (interleaved) primary mode.

CNFG decoding (8.3.15, Table 8-2), resistor from CNFG to ground, latched after VCC > 3.3 V typ
- 29.9 kohm: primary, spread spectrum OFF, dual phase disabled.
- 41.2 kohm: primary, spread spectrum ON, dual phase disabled.
- 54.9 kohm: primary, spread spectrum OFF, dual phase enabled.
- 71.5 kohm: primary, spread spectrum ON, dual phase enabled.
- 90.9 kohm: secondary, dual phase enabled.
- Detection windows (table 7.5): OPT1 28.7 / 29.4 / 31 kohm; OPT2 40.2 / 41.2 / 43.2 kohm;
  OPT3 53.6 / 54.9 / 57.6 kohm; OPT4 69.8 / 71.5 / 73.2 kohm; OPT5 87 / 90.9 / 93.1 kohm.
- INCONSISTENT in the data sheet for the first option: Table 8-2 says 29.9 kohm, table 7.5 says
  29.4 kohm typ (window 28.7 .. 31 kohm), and the application schematic Figure 9-4 shows RCNFG = 24.9 kohm
  (checked on the rendered page), which is outside the 7.5 window.
- With spread spectrum enabled (41.2 kohm or 71.5 kohm) the part cannot be synchronised to an external clock.

Bias regulators (8.3.2)
- VCC 4.7 / 5 / 5.3 V (0 .. 100 mA); current limit 115 min / 170 typ mA; UVLO rising 3.3 / 3.4 / 3.5 V,
  hysteresis 148 mV typ (text: falling 3.1 V typ). Capacitor VCC to PGND 2.2 uF .. 10 uF.
- VDDA 4.75 / 5 / 5.25 V; UVLO rising 3 / 3.2 / 3.3 V, hysteresis 120 mV; 100 nF or higher ceramic.
  VDDA is 3.3 V in PFM mode at light or no load.
- VCCX: on threshold 4.1 / 4.3 / 4.4 V rising, hysteresis 130 mV, switch 2 ohm typ. Tie to PGND if unused.
  With an external supply on VCCX, VIN must stay above it.

Gate drivers (8.3.14)
- HO and LO: peak source 2.2 A typ, peak sink 3.2 A typ; rise / fall 7 ns typ into 2.7 nF.
- HO high-state drop 106 mV, low-state 50 mV; LO high-state drop 130 mV, low-state 50 mV (100 mA, typ).
- Adaptive dead time 20 ns typ each edge. Bootstrap diode drop 0.63 typ / 0.8 max V at 20 mA.
- CBOOT >= QG / delta-VCBOOT with delta-V 100 .. 300 mV (eq. 12), typically 0.1 uF.
- Use MOSFETs with logic-level gate thresholds (gate drive is the 5 V VCC rail).

PFM/SYNC pin (8.4.2)
- Tied to VDDA: diode emulation / PFM with sleep mode (9.5 uA typ sleep current at 3.3 V output).
- Tied to AGND: forced PWM, continuous conduction at light load.
- Clock input: synchronises to +-20 % of the frequency programmed by RT, up to 2.5 MHz; RT is then ignored.
  Thresholds VPFM-LO 0.8 V and VPFM-HI 2.0 V; sync pulse width tSYNC-MIN 20 ns (min column) /
  250 ns (max column); sync range at RRT = 9.52 kohm 1.74 .. 2.7 MHz.
- Diode emulation is always used during a pre-biased start-up: "diode emulation is automatically engaged
  to prevent reverse current flow during a prebias start-up. A gradual change from DCM to CCM operation
  provides monotonic start-up performance."
- Zero-cross comparator on the SW voltage (7.5, typ column only): VZC-SW -5.5 mV; VZC-DIS "zero-cross
  threshold disable" 100 mV at "PFM/SYNC = 0 V, 1000 SW cycles after first HO pulse".
- Not stated: a negative current limit for forced PWM; the shape of the change over those 1000 cycles;
  whether the comparator is switched off after them or still acts at 100 mV; when the first HO pulse of a
  pre-biased start-up comes; the mode while a clock is on the pin.

Other
- VIN shutdown current 2.3 / 3.8 uA; thermal shutdown 175 C typ, hysteresis 15 C.
- Recommended ranges (7.3): VIN 3.5 .. 80 V; VOUT 0.8 .. 55 V; FB, EXTCOMP, RT, CNFG <= 5.25 V.

Not stated in the data sheet: pin capacitances, guaranteed VOH/VOL of HO/LO, a voltage hysteresis or
falling threshold for EN, PG leakage current, GND-referenced abs max of HO and CBOOT.
"""
