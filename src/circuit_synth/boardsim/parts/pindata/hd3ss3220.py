"""Texas Instruments HD3SS3220: pin data.

Source: Texas Instruments SLLSES1E, December 2015, revised July 2025 (HD3SS3220, HD3SS3220L),
RNH (VQFN-30) package.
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

DOC = "Texas Instruments SLLSES1E (HD3SS3220), rev E, July 2025"

PINS = (
    PinSpec(
        "VDD5",
        POWER_IN,
        op_min=4.5,
        op_max=5.5,
        abs_max=6.0,
        decap=100e-9,
        note="abs max 5.1; operating 5.3 (4.5-5.5 V; >= 5 V recommended for VCONN >= 4.75 V at 200 mA); "
        "100 nF: only drawn in Figures 7-1..7-3, no value in the text; C(BULK) 10-200 uF "
        "on VDD5 is required while VCONN is on (5.3), figures use 100 uF",
    ),
    PinSpec(
        "VCC33",
        POWER_IN,
        op_min=3.0,
        op_max=3.6,
        abs_max=4.0,
        note="abs max 5.1; operating 5.3; decoupling value not stated (no capacitor drawn at VCC33)",
    ),
    PinSpec(
        r"GND|EP", GND, note="pins 13, 28 and thermal pad (must be connected to GND)"
    ),
    PinSpec(
        r"CC[12]",
        ANALOG,
        supply="VDD5",
        abs_max=6.0,
        tolerant_off=True,
        note="abs max 5.1 (6 V, not tied to VDD5); dead-battery Rd 5.1k (4.1-6.1k) present with "
        "VDD5 = 0 (5.5 R(CC_DB)); Rd 5.1k (4.6-5.6k) in UFP/DRP; Rp is a current source "
        "from VDD5 (see NOTES); VCONN (<= 5.5 V) is switched onto the unused CC pin",
    ),
    PinSpec(
        "PORT",
        IN,
        supply="VDD5",
        abs_max="VDD5+0.3",
        vih="VDD5-0.3",
        vil=0.4,
        note="3-level input (5.5): L <= 0.4 V, mid 0.28..0.56 x VDD5 when floating, H >= VDD5-0.3; "
        "internal 588k pull-up AND 1.1M pull-down (typ) set the mid level, so no single pull "
        "is given; non-failsafe (6.3.12)",
    ),
    PinSpec(
        "ADDR",
        IN,
        supply="VDD5",
        abs_max="VDD5+0.3",
        vih="VDD5-0.3",
        vil=0.4,
        note="3-level input (5.5), same thresholds and internal 588k up / 1.1M down as PORT; "
        "non-failsafe (6.3.12)",
    ),
    PinSpec(
        "CURRENT_MODE",
        IN,
        supply="VDD5",
        vih="VDD5-0.3",
        vil=0.4,
        pull="down:275k",
        note="3-level input (5.5); R(pd_CURRENT) 275k typ in 5.5 (pin table says 250K); "
        "abs max not stated (pin missing from table 5.1)",
    ),
    PinSpec(
        "ENn_CC",
        IN,
        supply="VDD5",
        abs_max="VDD5+0.3",
        vih="VDD5-0.3",
        vil=0.4,
        pull="up:1.1M",
        note="active low; listed with the 3-level inputs in 5.5 (VIL 0.4 V, VIH VDD5-0.3); "
        "R(ENn_CC) 1.1M pull-up typ",
    ),
    PinSpec(
        "ENn_MUX",
        IN,
        supply="VCC33",
        abs_max="VCC33+0.3",
        vih="0.7*VCC33",
        vil="0.3*VCC33",
        note="5.5 Input Pins: ENn_MUX; L = normal operation, H = mux shutdown",
    ),
    PinSpec(
        "DIR",
        OD,
        supply="VCC33",
        abs_max="VCC33+0.3",
        vol=0.4,
        iol=1.6e-3,
        note="open drain, VOL at 1.6 mA (5.5); pull-up (200k) required; abs max is VCC33+0.3 (5.1); "
        "non-failsafe (6.3.12)",
    ),
    PinSpec(
        "ID",
        OD,
        supply="VDD5",
        abs_max="VDD5+0.3",
        vol=0.4,
        iol=1.6e-3,
        tolerant_off=True,
        note="open drain, VOL at 1.6 mA (5.5); IID(LKG) <= 10 uA at VDD5 = 0 V, ID = 5 V (5.5) and ID "
        "is not in the non-failsafe list of 6.3.12, although table 5.1 still says VDD5+0.3",
    ),
    PinSpec(
        "INT_N/OUT3",
        OD,
        supply="VDD5",
        abs_max="VDD5+0.3",
        vol=0.4,
        iol=1.6e-3,
        note="open drain, VOL at 1.6 mA (5.5); non-failsafe (6.3.12)",
    ),
    PinSpec(
        "VCONN_FAULT_N",
        OD,
        supply="VDD5",
        vol=0.4,
        iol=1.6e-3,
        note="open drain, VOL at 1.6 mA (5.5); abs max not stated (pin missing from table 5.1); "
        "non-failsafe (6.3.12)",
    ),
    PinSpec(
        "SDA/OUT1",
        IO_OD,
        supply="VDD5",
        abs_max="VDD5+0.3",
        vih=1.05,
        vil=0.4,
        vol=0.4,
        iol=1.6e-3,
        note="I2C thresholds and VOL at 1.6 mA (5.5); I2C pull-up supply 1.65-3.6 V (5.3); "
        "OUT1 open drain in GPIO mode; non-failsafe (6.3.12)",
    ),
    PinSpec(
        "SCL/OUT2",
        IO_OD,
        supply="VDD5",
        abs_max="VDD5+0.3",
        vih=1.05,
        vil=0.4,
        vol=0.4,
        iol=1.6e-3,
        note="I2C thresholds and VOL at 1.6 mA (5.5); OUT2 open drain in GPIO mode; "
        "non-failsafe (6.3.12)",
    ),
    PinSpec(
        "VBUS_DET",
        ANALOG,
        supply="VDD5",
        abs_max=4.0,
        pull="down:95k",
        note="abs max 4 V (5.1); R(VBUS_DET_INT) 95k typ (5.5); needs the external series resistor "
        "to VBUS (see NOTES); threshold is given at VBUS, not at the pin",
    ),
    PinSpec(
        r"[RT]X[12]?[pn]",
        ANALOG,
        supply="VCC33",
        abs_max=2.5,
        note="SuperSpeed mux pins, abs max 2.5 V (5.1); common mode 0-2 V, differential 0-1.8 Vpp (5.3); "
        "the mux provides no bias",
    ),
)

NOTES = """
All numbers from SLLSES1E; "5.x" = section 5 tables, min / typ / max.

Supplies (5.3, 6.3.12)
- VDD5 4.5-5.5 V: CC controller and VCONN source. VCC33 3.0-3.6 V: the 2:1 SuperSpeed mux only.
- VDD5 ramp time <= 25 ms. I2C pull-up supply (VDD) 1.65-3.6 V.
- Non-failsafe pins: PORT, ADDR, SDA/OUT1, SCL/OUT2, INT_N/OUT3, VCONN_FAULT_N, DIR. If any of them is
  pulled up to a supply other than VDD5, VDD5 must be up tVDD5V_PG >= 2 ms before VCC33 (Figure 6-2),
  or ENn_CC must be held high while both supplies ramp and go low >= tENnCC_HI = 2 ms after both are
  stable (Figure 6-3). DIR needs a pull-up and its abs max is VCC33+0.3, so on a board with ENn_CC tied
  low this becomes a supply sequencing requirement (VDD5 first).
- I(ACTIVE) 0.7 typ / 0.9 max mA (CC and mux on); 0.2 mA typ CC only; shutdown 5 uA typ.

PORT (pin 4), 3-level, sampled when ENn_CC goes low with VDD5 present and after I2C_SOFT_RESET
- H (pull-up to VDD5)  -> DFP
- NC (floating, mid)   -> DRP
- L (pull-down / GND)  -> UFP
- Levels (5.5): VIL <= 0.4 V; VM 0.28 x VDD5 .. 0.56 x VDD5; VIH >= VDD5 - 0.3 V.
- Internal R(pu) 588k and R(pd) 1.1M (typ) on PORT and ADDR. External resistor for H or L:
  R(p_TLext) 4.7k nominal (5.3). Figure 7-2 draws 200k on PORT, which with the 1.1M pull-down would
  not reach VDD5 - 0.3 V; use the 4.7k of table 5.3.
- IIH printed as 20 / 20 uA (min / max), IIL -10 .. 10 uA.

CURRENT_MODE (pin 3), 3-level, only used as DFP (or DRP acting as DFP) in GPIO mode
- L (internal pull-down only)              -> default USB current (500 / 900 mA)
- M (500k to VDD5, R(p_15A) 500k nominal)  -> 1.5 A
- H (10k to VDD5, R(p_3A) 10k nominal)     -> 3 A
- Internal pull-down R(pd_CURRENT) 275k typ (pin table: 250K). Resistor tolerances are not stated.
  Computed with the 275k typ: 500k gives 0.355 x VDD5 (inside VM 0.28-0.56); 10k gives 0.965 x VDD5,
  i.e. 0.18 V below VDD5 at 5 V (inside VIH >= VDD5 - 0.3 V).

ADDR (pin 22), 3-level
- H (to VDD5) -> I2C enabled, 7-bit address 0x67
- NC          -> GPIO mode, I2C disabled
- L (GND)     -> I2C enabled, 7-bit address 0x47

CC pins (5.5)
- Rp as current source in DFP/DRP: default 64 / 80 / 96 uA; 1.5 A 166 / 180 / 194 uA;
  3 A "34" / 330 / 356 uA (the 34 uA minimum is as printed; probably a misprint for 304).
- Rd: R(CC_D) 4.6 / 5.1 / 5.6 kohm (UFP or DRP); dead battery R(CC_DB) 4.1 / 5.1 / 6.1 kohm.
- UFP detection windows: default 0.25-0.61 V, 1.5 A 0.7-1.16 V, 3 A 1.31-2.04 V.
- DFP attach thresholds: default and 1.5 A 1.51 / 1.6 / 1.64 V; 3 A 2.46 / 2.6 / 2.74 V.
  Active cable (Ra): 0.15 / 0.2 / 0.25 V, 0.35 / 0.4 / 0.45 V, 0.75 / 0.8 / 0.84 V (the last row is
  labelled V(DFP_CC_HIGH) in the table, a labelling slip).

GPIO mode outputs (ADDR = NC), all open drain, VOL <= 0.4 V at 1.6 mA, pull-up R(p_ODext) 200k nominal
- OUT1 (pin 25), UFP: H = default current detected, L = medium (1.5 A) or high (3 A).
- OUT2 (pin 26), UFP: H = default or medium, L = high (3 A).
- OUT3 (pin 23): L = audio accessory detected.
- INT_N (I2C mode): active-low interrupt.
- DIR (pin 11): plug orientation, open drain, pull-up required (200k). 6.3.4: DIR is high when the
  attach is detected on CC1 and pulled low when it is detected on CC2 (revision history: this
  polarity was reversed in an earlier revision of the text).
- ID (pin 27): low when a device is attached and the port is a source (DFP, or DRP acting as DFP).
- VCONN_FAULT_N (pin 24): low on VCONN overcurrent.

Enables
- ENn_CC (pin 29): active low, 1.1M internal pull-up; high or floating = CC controller off.
- ENn_MUX (pin 12): L = normal, H = mux shutdown; VIL 0.3 x VCC33, VIH 0.7 x VCC33.

VBUS_DET (pin 5)
- One external resistor between system VBUS and the pin is required: "900K" (pin table);
  recommended operating conditions R(VBUS) 880 / 900 / 910 kohm; electrical characteristics
  RVBUS 855 / 887 / 920 kohm. The two tables do not agree (887k is typ in one and below the minimum
  of the other).
- Internal pull-down 95k typ; VBUS threshold V(BUS_THR) 2.95 / 3.3 / 3.8 V (at VBUS); system VBUS
  4 / 5 / 28 V through the resistor (5.3); pin abs max 4 V.

VCONN (5.5)
- Taken from VDD5 and switched to the CC pin that is not used for configuration. RON <= 1.25 ohm,
  V(TOL) and V(pass) 5.5 V, current limit I(VCONN) 225 / 300 / 375 mA (disconnects above it and
  asserts VCONN_FAULT_N).
- C(BULK) 10-200 uF on VDD5, required only while VCONN is on (5.3).

SuperSpeed mux
- No internal bias: host/device must hold the pairs at 0-2 V common mode; 75-200 nF AC coupling
  on the TX pairs (100 nF in the design tables of section 7).

Not stated in the data sheet: abs max of CURRENT_MODE and VCONN_FAULT_N; decoupling at VCC33;
tolerance of the strap resistors.
"""
