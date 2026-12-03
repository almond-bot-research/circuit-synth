"""Analog Devices LTC4364-1 / LTC4364-2 (surge stopper with ideal diode): pin data and table figures.

Source: Analog Devices data sheet "LTC4364-1/LTC4364-2 Surge Stopper with Ideal Diode", Rev. A, 02/22
(28 pages).  Absolute Maximum Ratings, Pin Configuration, Electrical Characteristics and Pin Functions
transcribed from the text of the PDF; typical curves and the block diagram read from the rendered pages
(see NOTES).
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

DOC = "Analog Devices LTC4364-1/LTC4364-2 data sheet, Rev. A (02/22)"
EC = f"{DOC}, Electrical Characteristics"
AMR = f"{DOC}, Absolute Maximum Ratings"

# Internal level the open SHDN pin is pulled to: "SHDN Pin Float Voltage" 2.3 / 4 / 6.5 V (VCC = 12 V to 80 V).
INTERNAL_RAILS = {"SHDN_FLOAT": (2.3, 4.0, 6.5)}

PINS = (
    PinSpec(
        "OUT",
        ANALOG,
        abs_max=100,
        abs_min=-20,
        note="output voltage sense and low side of the current-sense resistor; -20 V to 100 V (Absolute "
        "Maximum Ratings); input current 40 uA typ, 80 uA max at 12 V; bypass with 22 uF or more "
        "(Output Bypassing)",
    ),
    PinSpec(
        "SENSE",
        ANALOG,
        abs_max=100,
        abs_min=-20,
        note="high side of the current-sense resistor and cathode sense of the ideal diode; -20 V to 100 V, "
        "SENSE to OUT within +/-30 V; input current 55 uA typ, 110 uA max at 12 V",
    ),
    PinSpec(
        "DGATE",
        ANALOG,
        note="gate drive of the ideal-diode FET; rated against SOURCE only (SOURCE - 0.3 V to SOURCE + 10 V, "
        "note 3: internal clamps limit the pin to a minimum of 10 V above SOURCE); 10 / 12 / 16 V above "
        "SOURCE for VCC from 8 V; a 15 V zener to SOURCE is recommended for supplies of 24 V or more",
    ),
    PinSpec(
        "SOURCE",
        ANALOG,
        abs_max=100,
        abs_min=-40,
        note="common source of the two FETs and gate drive return, anode sense of the ideal diode; -40 V to "
        "100 V; less than 10 Ohm to the FET sources (Layout Considerations)",
    ),
    PinSpec(
        "HGATE",
        ANALOG,
        note="gate drive of the pass FET; rated against SOURCE only (as DGATE); 10 / 12 / 16 V above SOURCE "
        "for VCC from 8 V, 5 / 7 / 9 V at VCC = 4 V; pull-up 10 / 20 / 30 uA",
    ),
    PinSpec(
        "VCC",
        POWER_IN,
        op_min=4,
        op_max=80,
        abs_max=100,
        abs_min=-40,
        note="supply, 4 V to 80 V operating, -40 V to 100 V (Absolute Maximum Ratings); 370 uA typ, 750 uA "
        "max; above 80 V a series resistor and a zener to ground clamp the pin (Supply Transient Protection)",
    ),
    PinSpec(
        "SHDN",
        IN,
        supply="SHDN_FLOAT",
        pull="up:1.2M",
        vih=2.2,
        vil=0.5,
        abs_max=100,
        abs_min=-40,
        note="shutdown input, low below 0.5 V, on above 2.2 V or open: an internal current source (3.3 uA "
        "typ at 0.5 V, 1 uA min) pulls the open pin to about 4 V (2.3 to 6.5 V); leakage to ground at "
        "the pin 1 uA at most; -40 V to 100 V",
    ),
    PinSpec(
        "UV",
        ANALOG,
        abs_max=100,
        abs_min=-40,
        note="under-voltage comparator, 1.22 / 1.25 / 1.28 V falling with 25 / 50 / 80 mV hysteresis; below it "
        "HGATE is pulled down with 1 mA; LTC4364-1: below 0.6 V resets the latch; connect to SHDN if unused",
    ),
    PinSpec(
        "OV",
        ANALOG,
        abs_max=100,
        abs_min=-40,
        note="over-voltage comparator, 1.22 / 1.25 / 1.28 V rising with 12 mV typ hysteresis; above it the "
        "retry after a fault and the turn-on at power-up are held off; connect to GND if unused",
    ),
    PinSpec("GND", GND, note="device ground"),
    PinSpec(
        "FLT",
        OD,
        abs_max=100,
        vol=0.3,
        iol=0.25e-3,
        note="fault output, open drain, low from TMR = 1.25 V; 0.1 V typ / 0.3 V max at 0.25 mA, 0.5 / 1.3 V "
        "at 2 mA; -0.3 V to 100 V, leakage 2.5 uA max at 80 V; GND or open if unused",
    ),
    PinSpec(
        "ENOUT",
        OD,
        abs_max=100,
        vol=0.3,
        iol=0.25e-3,
        note="enable output, open drain, released when OUT is within 0.4 / 0.7 / 1 V of VCC, latched until "
        "OUT is under 1.4 / 2.2 / 3 V; pull up to OUT with 100 kOhm or more; GND or open if unused",
    ),
    PinSpec(
        "TMR",
        ANALOG,
        abs_max=5.5,
        note="fault timer capacitor to ground; thresholds 1.25 V (warning), 1.35 V (gate off), 0.15 V "
        "(retry); -0.3 V to 5.5 V",
    ),
    PinSpec(
        "FB",
        ANALOG,
        abs_max=5.5,
        note="feedback of the output clamp, 1.22 / 1.25 / 1.28 V, input current +/-1 uA max; GND disables "
        "the clamp; -0.3 V to 5.5 V",
    ),
    PinSpec(
        "NC", NC, note="not internally connected (MS and S packages, pins 3 and 7)"
    ),
    PinSpec(
        "EP|EPAD|PAD",
        PASSIVE,
        note="exposed pad (DE package): may be left open or connected to GND",
    ),
)

# Units: V, A, s, Ohm, C/W.  (min, typ, max); None where the table has no figure.
RATINGS = {
    "type": "surge stopper (over-voltage and over-current protection controller) with ideal diode controller",
    "variants": {
        "LTC4364-1": "latches off after a fault",
        "LTC4364-2": "retries after a cool-down",
    },
    "packages": {
        "DE": "14-lead 4 mm x 3 mm DFN, 45 C/W",
        "MS": "16-lead MSOP, 120 C/W",
        "S": "16-lead SO, 100 C/W",
    },
    "pinout_ms_s": {
        1: "OUT",
        2: "SENSE",
        3: "NC",
        4: "DGATE",
        5: "SOURCE",
        6: "HGATE",
        7: "NC",
        8: "VCC",
        9: "SHDN",
        10: "UV",
        11: "OV",
        12: "GND",
        13: "FLT",
        14: "ENOUT",
        15: "TMR",
        16: "FB",
    },
    "tj_max": 150,
    # Electrical Characteristics, VCC = 12 V; limits over the operating temperature range
    "vcc": (4, None, 80),
    "icc": (None, 370e-6, 750e-6),
    "icc_shdn": (None, 10e-6, 50e-6),
    "icc_rev": (None, 0.0, -10e-6),  # VCC = -30 V
    "dv_hgate_4v": (5, 7, 9),  # VCC = 4 V, IHGATE = 0, -1 uA
    "dv_hgate": (10, 12, 16),  # VCC = 8 V to 80 V
    "i_hgate_up": (10e-6, 20e-6, 30e-6),
    "i_hgate_dn_ov": (60e-3, 130e-3, None),  # FB = 1.5 V, dVHGATE = 5 V
    "i_hgate_dn_oc": (60e-3, 130e-3, None),  # dVSNS = 100 mV, dVHGATE = 5 V
    "i_hgate_dn_off": (0.4e-3, 1e-3, None),  # shutdown / fault turn-off, dVHGATE = 5 V
    "i_src": (None, 18e-6, 40e-6),
    "i_src_shdn": (None, 32e-6, 90e-6),
    "i_src_m30v": (None, -2.0e-3, -3.5e-3),
    "v_fb": (1.22, 1.25, 1.28),  # VCC = 12 V to 80 V
    "i_fb": (None, 0.0, 1e-6),  # +/-
    "dv_sns": (45e-3, 50e-3, 55e-3),  # OUT = 2.5 V to VCC, 0 to 125 C
    "dv_sns_m40": (43e-3, 50e-3, 57e-3),  # OUT = 2.5 V to VCC, -40 to 125 C
    "dv_sns_low": (18e-3, 25e-3, 32e-3),  # OUT = 0 V to 1.5 V
    "i_sns": (None, 55e-6, 110e-6),
    "i_sns_m15v": (None, -2e-3, -4e-3),
    "i_tmr_ov_0v5": (1.3e-6, 2.2e-6, 3e-6),  # TMR = 1 V, FB = 1.5 V, VCC - OUT = 0.5 V
    "i_tmr_ov_75v": (40e-6, 50e-6, 60e-6),  # VCC - OUT = 75 V
    "i_tmr_oc_0v5": (6e-6, 10e-6, 14e-6),  # TMR = 1 V, dVSNS = 60 mV, VCC - OUT = 0.5 V
    "i_tmr_oc_75v": (210e-6, 260e-6, 310e-6),
    "i_tmr_warning": (3e-6, 5e-6, 7e-6),  # TMR = 1.3 V, FB = 1.5 V
    "i_tmr_retry_up": (1.3e-6, 2e-6, 3e-6),
    "i_tmr_retry_dn": (1.1e-6, 2e-6, 2.7e-6),
    "i_tmr_dn_shdn": (0.3e-3, 0.75e-3, 1.5e-3),
    "v_tmr_f": (1.22, 1.25, 1.28),
    "v_tmr_g": (1.32, 1.35, 1.38),
    "v_tmr_r": (0.125, 0.15, 0.175),
    "dv_tmr": (75e-3, 100e-3, 125e-3),
    "v_uv": (1.22, 1.25, 1.28),  # falling
    "v_uv_hyst": (25e-3, 50e-3, 80e-3),
    "v_uv_rst": (0.5, 0.6, 0.7),  # LTC4364-1 only
    "v_ov": (1.22, 1.25, 1.28),  # rising
    "v_ov_hyst": (None, 12e-3, None),
    "i_in_uv_ov": (None, 0.0, 1e-6),  # +/-, at 1.25 V
    "i_in_uv_ov_m30v": (None, -0.3e-3, -0.6e-3),
    "vol_0ma25": (None, 0.1, 0.3),
    "vol_2ma": (None, 0.5, 1.3),
    "i_leak_od": (None, 0.0, 2.5e-6),  # +/-, at 80 V
    "dv_out_th": (0.4, 0.7, 1.0),  # VCC - OUT, ENOUT low to high
    "v_out_rst": (1.4, 2.2, 3.0),
    "i_out": (None, 40e-6, 80e-6),
    "i_out_m15v": (None, -4e-3, -8e-3),
    "i_sns_out_shdn": (None, 12e-6, 40e-6),
    "v_shdn": (0.5, 1.6, 2.2),
    "v_shdn_float": (2.3, 4, 6.5),
    "i_shdn": (-1e-6, -3.3e-6, None),  # at 0.5 V
    "i_shdn_m30v": (None, -120e-6, -300e-6),
    "duty_ov": (None, 0.125e-2, 0.2e-2),  # FB = 1.5 V, VCC = 80 V, OUT = 16 V
    "duty_short": (None, 0.075e-2, 0.12e-2),  # dVSNS = 60 mV, VCC - OUT = 12 V
    "t_off_hgate_uv": (None, 1.3e-6, 4e-6),
    "t_off_hgate_ov": (None, 0.25e-6, 1e-6),
    "t_off_hgate_oc": (None, 0.5e-6, 2e-6),
    "dv_dgate_4v": (5, 8.5, 12),
    "dv_dgate": (10, 12, 16),
    "i_dgate_up": (5e-6, 10e-6, 15e-6),  # dVSD = 0.1 V
    "i_dgate_dn": (60e-3, 130e-3, None),  # dVDGATE = 5 V, dVSD = -0.2 V
    "i_dgate_dn_off": (0.4e-3, 1e-3, None),
    "dv_sd": (10e-3, 30e-3, 45e-3),  # dVDGATE = 2.5 V, VCC = SOURCE = 12 V
    "dv_sd_4v": (24e-3, 48e-3, 72e-3),
    "t_off_dgate": (None, 0.35e-6, 1.5e-6),  # dVSD steps from 0.1 V to -1 V
    "source": {
        "document": DOC,
        "limits": "Absolute Maximum Ratings (page 2)",
        "electrical": "Electrical Characteristics (pages 3 and 4)",
        "pins": "Pin Configuration (page 2) and Pin Functions (pages 7 and 8)",
        "behaviour": "Block Diagram (page 9), Operation (page 10), Applications Information (pages 11 to 19)",
        "file": "packages/input_protection/parts/ADI_LTC4364IMS_2/LTC4364.pdf in the designs repo "
        "(md5 b0e7dddda6a2f7a297adb2fe711cc1f2)",
    },
}

NOTES = """
Order codes: LTC4364{C,I,H}{DE,MS,S}-{1,2}#[W][TR]PBF. "-1" latches off after a fault, "-2" retries.

What the text adds to the table (section names of Applications Information unless noted):

Timer currents (Fault Timer, Figure 3):
  over-voltage:  ITMR = 2 uA + 0.644 uA/V x (VCC - VOUT - 0.5 V): "around 2 uA with 0.5 V or less", 50 uA at 75 V
  over-current:  ITMR = 10 uA + 3.36 uA/V x (VCC - VOUT - 0.5 V): 260 uA at 75 V
  tOV = CTMR x 1.25 V / ITMR(OV) + CTMR x 100 mV / 5 uA      (5 uA from 1.25 V to 1.35 V: the warning)
  tOC = CTMR x 1.35 V / ITMR(OC)                             (no change of current at 1.25 V)
  The table has 2.2 uA typical at 0.5 V for the over-voltage current, the formula 2 uA; the model takes the
  straight line through the table's two points.
  Design Example: VCC = 14 V, OUT = 0 V gives 55 uA and tOC = 1.15 ms with 47 nF.

Fault turn-off: at TMR = 1.35 V "the HGATE pin is pulled down to the SOURCE pin by a 1mA current"
(Overvoltage Fault; the same in Overcurrent Fault), and DGATE pulls low whenever HGATE does (Operation).
The 130 mA pull-down belongs to the two amplifiers (table rows "Overvoltage" and "Overcurrent"), 1 mA
(0.4 mA min) to "Shutdown/Fault Turn-Off".

Cool-down (Cool Down Period and Restart, Figure 4): from 1.35 V the pin discharges with 2 uA to 0.15 V,
charges with 2 uA to 1.35 V, and so on; at the 32nd arrival at 0.15 V the OV pin is checked.
tCOOL = 63 x CTMR x 1.2 V / 2 uA.  Above 1.25 V on OV the retry is held off; below 1.25 V less the
hysteresis the LTC4364-2 turns HGATE on again and FLT goes high.  The LTC4364-1 keeps HGATE and FLT low
and still makes the 32 cycles; it restarts with UV below 0.6 V for more than 10 us (a pulse during the
cool-down counts when the cool-down ends) or with SHDN low for more than 200 us (during the cool-down:
TMR is discharged with 1 mA and the part restarts when TMR is below 0.15 V).  A UV pulse does nothing on
the LTC4364-2; a SHDN pulse restarts both.  OV above 1.25 V holds every restart off.
The table's retry duty cycles agree with these formulas: 0.13 % for FB = 1.5 V, VCC = 80 V, OUT = 16 V
(table 0.125 % typ) and 0.073 % for VCC - OUT = 12 V in current limit (table 0.075 % typ).

A fault that ends between 1.25 V and 1.35 V: TMR is discharged with 2 uA and FLT is released at 0.15 V.
What the pin does when a fault ends below 1.25 V is not stated.

Start (Input Overvoltage Comparator): OV above 1.25 V before the 100 us power-on reset has expired, or
before UV has cleared, holds HGATE low until OV drops.  "Once the HGATE pin begins pulling high, an
input overvoltage condition detected by OV will not turn off the pass device."

Under-voltage: HGATE is pulled down with 1 mA and HGATE and DGATE stay low; no FLT, and no timer cycle
on recovery.

Ideal diode (Operation, Pin Functions): DGATE is driven to keep 30 mV from SOURCE to SENSE; "If the
reverse voltage exceeds -30mV" the 130 mA pull-down connects DGATE to SOURCE.  The -30 mV has no limits
(block diagram: comparator FD with a 30 mV offset).  "DGATE is held low even when VCC is not powered or
drops below GND if output is held high."  With SOURCE below ground both gates are pulled to SOURCE.

Current limit: 50 mV from SENSE to OUT with OUT above 2.5 V, 25 mV with OUT below 1.5 V.  The curve
"Overcurrent Threshold vs OUT Voltage" has 25 mV up to about 1.7 V and 50 mV from about 2.2 V.

Typical curves read from the rendered pages (by eye):
  gate pull-up current against VCC: HGATE about 12 uA at 4 V and 19 uA from 6 V; DGATE about 6 uA and 9.5 uA
  HGATE drive against its load current (VCC = 12 V): 12.5 V at 0, 12.0 V at 10 uA, 11.6 V at 15 uA,
    10.5 V at 18 uA, collapsing at 18.5 uA; DGATE: 12.5 V at 0, 12.2 V at 6 uA, collapsing at 8.7 uA
  ideal diode regulation voltage against VCC: 48 mV at 4 V, 30 mV from 6 V
  ENOUT / FLT low level: about 0.25 V per mA
  supply current 370 uA at 12 V rising to 400 uA at 80 V

Block diagram: charge pump (620 kHz) with 20 uA to HGATE and 10 uA to DGATE; from each gate a 12 V zener
with 150 kOhm to SOURCE; amplifiers VA (FB against 1.25 V) and IA (SENSE - OUT against 50 mV / 25 mV)
pull HGATE to SOURCE; separate HGATE OFF and DGATE OFF switches from the control logic; comparator FD
(SENSE against SOURCE + 30 mV) and amplifier DA (SOURCE against SENSE + 30 mV) for DGATE.

Supply (Supply Transient Protection, Design Example): the part has no clamp on VCC.  Above 100 V the pin
is protected by a series resistor and a zener (R4 = 2.2 kOhm and a 68 V zener in Figure 1); 2.2 kOhm
"adds about 1V to the minimum operating voltage".  With 0.1 uF the pair filters spikes up to 250 V
shorter than 20 us.

Gate capacitor (Limiting Inrush Current and HGATE Pin Compensation): CHG = IHGATE(UP) x CL / IINRUSH from
HGATE to ground; 6.8 nF is recommended for loop compensation; the capacitor "slows down the turn-off time
during fault conditions and allows higher peak currents to build up during an output short event", and a
resistor in series with it (R6, 100 Ohm in Figure 1, with a diode across it, cathode to the capacitor)
"can restore the turn-off time".

Not stated: a supply lock-out threshold (only the 4 V operating minimum), hysteresis of SHDN, limits of
the OV hysteresis and of the -30 mV reverse threshold, gain and bandwidth of the three amplifiers, how
regulation is detected for the timer, the strength of the DGATE regulation sink, the level at which
SOURCE below ground shorts the gates, the charge pump's start-up time.
"""
