"""Texas Instruments LM74800-Q1 (LM7480-Q1 family): pin data.

Source: Texas Instruments SNOSD95C, "LM7480-Q1 Ideal Diode Controller with Load Dump Protection",
April 2020, revised December 2020 (text file LM74800QDRRRQ1.txt).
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

DOC = "Texas Instruments SNOSD95C (LM7480-Q1 / LM74800-Q1), rev C, December 2020"

PINS = (
    PinSpec(
        "DGATE",
        ANALOG,
        abs_max=None,
        note="gate drive output for the ideal-diode FET (Table 6-1). Abs max is only given relative "
        "to pin A: DGATE to A -0.3 V .. 15 V (7.1); no GND-referenced rating is stated, and A is "
        "not a supply pin, so no expression is given. Drive: V(DGATE)-V(A) 10/11.5/13 V for "
        "5 V < VS < 65 V, >= 7 V for 3 V < VS < 5 V; peak source 20 mA typ, peak sink 2670 mA typ (7.5)",
    ),
    PinSpec(
        "A",
        ANALOG,
        abs_max=70,
        abs_min=-65,
        note="anode sense input, connect to source of the ideal-diode FET (Table 6-1). A to GND "
        "-65 V .. 70 V abs (7.1), -60 V .. 65 V recommended (7.3). 7.3 asks for 0.1 uF min A to GND. "
        "Not a supply pin in the data sheet (type I), hence ANALOG",
    ),
    PinSpec(
        "VSNS",
        ANALOG,
        abs_max=70,
        note="voltage sensing input of the internal VSNS-SW disconnect switch (Table 6-1). To GND "
        "-0.3 V .. 70 V when V(A) > 0 V; V(A) .. 70 V + V(A) when V(A) <= 0 V; current -1 .. 10 mA (7.1)",
    ),
    PinSpec(
        "SW",
        ANALOG,
        abs_max=70,
        note="other terminal of the VSNS-SW switch, top of the OV / battery-sense divider; switch is off "
        "when EN/UVLO is low; R(SW) 10/19.5/46 ohm (7.5). Same abs max as VSNS (7.1). If the switch "
        "is unused short VSNS and SW together and connect to VS (Table 6-1)",
    ),
    PinSpec(
        "OV",
        ANALOG,
        abs_max=70,
        note="overvoltage comparator input: rising 1.195/1.231/1.267 V turns HGATE off, falling "
        "1.091/1.13/1.159 V turns it on again; I(OV) 53 nA typ, 200 nA max (7.5). Abs max -0.3 V .. 70 V (7.1)",
    ),
    PinSpec(
        "EN/UVLO",
        IN,
        abs_max=70,
        vih=1.267,
        vil=0.3,
        note="vih = V(UVLOR) max 1.267 V (HGATE enabled above it); vil = V(ENF) min 0.3 V (shutdown "
        "guaranteed below it). Between V(ENF) and V(UVLOF) (1.091 V min) only HGATE is off, DGATE "
        "stays on (9.3.4). Table 7.5. Abs max 70 V (7.1), recommended 0 .. 65 V (7.3). May be tied to "
        "VS for always-on (Table 6-1). No internal pull stated; I(EN/UVLO) 52 nA typ, 200 nA max",
    ),
    PinSpec("GND", GND, note="system ground (Table 6-1)"),
    PinSpec(
        "HGATE",
        ANALOG,
        abs_max=None,
        note="gate drive output for the hot-swap / load-disconnect FET (Table 6-1). Abs max is only given "
        "relative to pin OUT: HGATE to OUT -0.3 V .. 15 V (7.1); OUT is not a supply pin, so no "
        "expression is given. Drive: V(HGATE)-V(OUT) 10/11.1/14.5 V for 5 V < VS < 65 V, >= 7 V for "
        "3 V < VS < 5 V; source 39/55/75 uA; sink 168 mA min, 260 mA typ (7.5)",
    ),
    PinSpec(
        "OUT",
        ANALOG,
        supply="VS",
        abs_max="min(70, VS+16.5)",
        note="output rail sense = source of the HGATE FET (Table 6-1). To GND -0.3 V .. 70 V; OUT to VS "
        "-65 V .. 16.5 V (7.1). I(OUT) <= 1 uA in reverse condition (7.5)",
    ),
    PinSpec(
        "VS",
        POWER_IN,
        op_min=3,
        op_max=65,
        abs_max=70,
        abs_min=-1,
        decap=100e-9,
        note="IC supply, connect to the common-drain midpoint (Table 6-1). Abs -1 V .. 70 V (7.1); "
        "operating input voltage 3 V .. 65 V (7.5; 7.3 lists 0 .. 65 V). 100 nF VS to GND: Table 6-1 "
        "and 7.3 (0.1 uF min)",
    ),
    PinSpec(
        "CAP",
        POWER_OUT,
        supply="VS",
        abs_max="VS+15",
        decap=100e-9,
        note="charge pump output. CAP to VS -0.3 V .. 15 V, CAP to A -0.3 V .. 85 V (7.1). The 100 nF "
        "capacitor goes between CAP and VS, NOT to GND (Table 6-1; 7.3 words it as CAP to A, "
        "0.1 uF min). V(CAP)-V(VS) 11/12.2/13.2 V (pump turn-on), 11.9/13.2/14.1 V (turn-off) (7.5)",
    ),
    PinSpec(
        "C",
        ANALOG,
        abs_max=70,
        note="cathode sense input, connect to drain of the ideal-diode FET (Table 6-1). To GND "
        "-0.3 V .. 70 V; C to A -5 V .. 85 V (7.1)",
    ),
    PinSpec(
        "RTN",
        ANALOG,
        abs_max=0.3,
        abs_min=-65,
        note="exposed thermal pad. RTN to GND -65 V .. 0.3 V (7.1). Table 6-1: leave exposed pad "
        "floating, do NOT connect to the GND plane (connecting it to GND disables reverse "
        "polarity protection, section 10.4)",
    ),
)

NOTES = """
LM74800-Q1 = LM7480-Q1 family member with linear forward regulation (V(AC_REG)) of the ideal diode;
all numbers below are from SNOSD95C. Format min / typ / max.

Supply and quiescent current (7.5)
- V(VS) operating 3 V .. 65 V. VS POR rising 2.4 / 2.6 / 2.85 V, falling 1.9 / 2.1 / 2.3 V.
- V(A) POR rising 2.2 / 2.35 / 2.6 V, falling 2 / 2.2 / 2.4 V.
- Shutdown current I(SHDN) (EN/UVLO = 0 V): 2.87 typ / 5 max uA.
- Operating quiescent current I(Q): 397 uA typ (EN/UVLO = 2 V); 413 typ / 495 max uA (A = VS = 24 V).
- Reverse condition: I(A) 19 typ / 112 max uA, I(OUT) <= 1 uA; I(C) (LM74800) 4 / 8.77 / 32 uA
  with A = -14 V, C = 12 V.

EN/UVLO (7.5, 9.3.4)
- V(UVLOR) rising 1.195 / 1.231 / 1.267 V; V(UVLOF) falling 1.091 / 1.132 / 1.159 V.
- V(ENF) falling (enter low-Iq shutdown) 0.3 / 0.67 / 0.93 V; V(EN_Hys) 37 / 72 / 95 mV.
- I(EN/UVLO) 52 typ / 200 max nA.
- V(ENF) < EN/UVLO < V(UVLOF): HGATE is off, DGATE and charge pump stay on.
- The block diagram labels the comparators 1.23 V / 1.13 V (UVLO, OV) and 1 V / 0.3 V (EN).

Overvoltage (7.5)
- V(OVR) rising 1.195 / 1.231 / 1.267 V (HGATE off); V(OVF) falling 1.091 / 1.13 / 1.159 V.
- I(OV) 53 typ / 200 max nA. (The application text assumes 1 uA OV leakage and asks for
  R1 + R2 + R3 < 120 kohm; the electrical table says 200 nA max: inconsistent, table taken as binding.)
- VSNS-SW switch resistance R(SW) 10 / 19.5 / 46 ohm; switch opens when EN/UVLO is low.

Charge pump (7.5, 9.3.1)
- I(CAP) source 1.3 min / 2.7 typ mA at V(CAP)-V(A) = 7 V, 6 V <= VS <= 65 V.
- V(CAP)-V(VS): pump turns on at 11 / 12.2 / 13.2 V and off at 11.9 / 13.2 / 14.1 V.
- V(CAP UVLO) rising 5.4 / 6.6 / 7.9 V, falling 4.4 / 5.5 / 6.6 V (gate drivers enabled above it).
- Enable delay T(DRV_EN) = 175 us + C(CAP) x V(CAP_UVLOR) / 2.7 mA (eq. 1).
- C(CAP) >= 10 x (Ciss of both FETs), minimum 0.1 uF (10.2.3.2). Charge pump sinks 15 uA when disabled.

DGATE, ideal diode (7.5, 7.6)
- V(DGATE)-V(A): 10 / 11.5 / 13 V (5 V < VS < 65 V); >= 7 V (3 V < VS < 5 V).
- I(DGATE): peak source 20 mA typ, peak sink 2670 mA typ, regulation sink 8.4 min / 12.3 typ uA.
- Forward regulation V(AC_REG) (LM74800 only) 6.8 / 10.5 / 13.4 mV.
- Reverse comparator threshold V(AC_REV) -6.4 / -4.5 / -1.3 mV; forward comparator V(AC_FWD) 150 / 177 / 200 mV.
- Turn-off delay on reverse current t(DGATE_OFF(dly)) 0.5 typ / 0.875 max us; turn-on delay
  t(DGATE_ON(dly)) 2.8 typ / 3.8 max us.
- EN to DGATE on t(EN(dly)_DGATE) 98 / 175 / 270 us; EN off deglitch to DGATE 8.1 us typ.

HGATE, load disconnect / inrush (7.5, 7.6, 9.3.3)
- V(HGATE)-V(OUT): 10 / 11.1 / 14.5 V (5 V < VS < 65 V); >= 7 V (3 V < VS < 5 V).
- I(HGATE): source 39 / 55 / 75 uA; sink 168 min / 260 typ mA.
- Inrush limiting with a gate capacitor: C(dVdT) = I(HGATE_DRV) (55 uA) x C(OUT) / I(INRUSH) (eq. 2).
- EN off deglitch to HGATE 3 / 4.6 / 6 us; OV off deglitch (LM74800) 3.98 typ / 5.4 max us;
  OV on deglitch 2.95 us typ.
- 10.2.4: the device can drive up to 14 V VGS, external FETs need a VGS rating of at least 15 V
  (7.3); a gate-source zener clamp may be used for lower-rated FETs but increases the quiescent current.

Absolute maximum of pins relative to each other (7.1)
- CAP to VS -0.3 .. 15 V; CAP to A -0.3 .. 85 V.
- DGATE to A -0.3 .. 15 V. HGATE to OUT -0.3 .. 15 V.
- OUT to VS -65 .. 16.5 V. C to A -5 .. 85 V.
- VSNS, SW, EN/UVLO, C, OV, OUT to GND: -0.3 .. 70 V for V(A) > 0 V; V(A) .. (70 V + V(A)) for V(A) <= 0 V.
- A to GND -65 .. 70 V; VS to GND -1 .. 70 V; RTN to GND -65 .. 0.3 V.
- Recommended (7.3): A -60 .. 65 V, VS 0 .. 65 V, EN/UVLO 0 .. 65 V; capacitance "CAP to A, VS to GND,
  A to GND" 0.1 uF min; external MOSFET max VGS rating 15 V min.

Not stated in the data sheet: pin capacitances, GND-referenced abs max of DGATE / HGATE / CAP.
"""
