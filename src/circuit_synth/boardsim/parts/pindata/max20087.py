"""Analog Devices MAX20087 (MAX20086-MAX20089 dual/quad camera power protectors): pin data.

Source: Analog Devices 19-100154; Rev 7; 7/23 (as printed on page 1), part MAX20087ATPA/VY+ (20 SWTQFN-EP,
package code T2044Y+4C, 4 outputs, ASIL option).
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

DOC = "Analog Devices 19-100154 (MAX20086-MAX20089), rev 7 (7/23)"

PINS = (
    PinSpec(
        "IN",
        POWER_IN,
        op_min=3.0,
        op_max=15.0,
        abs_max=20.0,
        note='camera supply input, pins 2-4: "Connect to the output of the DC-DC converter feeding the '
        'cameras" (Pin Description p.8). abs max "IN to PGND -0.3V to +20V" (p.2); Input Voltage Range '
        "3.0..15 V (Electrical Characteristics p.3). Outputs are forced off below the input UVLO (2.5/2.7/"
        "2.9 V falling) and above the input overvoltage threshold (15.8/16.5/17.1 V rising). decap: the "
        "pin description names no value (not stated); the Typical Application Circuit p.21 draws 1 uF",
    ),
    PinSpec(
        "VDD",
        POWER_IN,
        op_min=3.0,
        op_max=5.5,
        abs_max=6.0,
        decap=100e-9,
        note='device supply, pin 11: "Connect a 100nF or larger ceramic capacitor from VDD to GND" (Pin '
        'Description p.8). abs max "VDD to GND -0.3V to +6V" (p.2); Supply Voltage Range 3.0..5.5 V (p.2). '
        "UVLO 2.5/2.7/2.9 V falling, OVLO 5.5/5.7/5.9 V rising: outputs forced off outside (p.2, Table 10)",
    ),
    PinSpec(
        r"OUT[1-4]",
        POWER_OUT,
        supply="IN",
        abs_max=26.0,
        decap=1e-6,
        note='protected camera supply outputs: "Connect a 1uF or larger ceramic capacitor from OUT_ to PGND" '
        '(Pin Description p.8). abs max "OUT_ to PGND -0.3V to +26V", "OUT_ to IN -20V to +26V" (p.2). '
        "On-resistance 400 typ / 700 max mohm; current limit set by ISET; reverse-blocking for "
        'short-to-battery; "Maximum Continuous Output Current 1A" (p.2-3)',
    ),
    PinSpec(
        "PGND",
        GND,
        note='power ground, pins 1 and 5: "Connect GND and PGND together to the exposed pad (EP)" '
        '(Pin Description p.8). "GND to PGND -0.3V to +0.3V" (p.2)',
    ),
    PinSpec("GND", GND, note="analog ground, pins 9 and 12 (Pin Description p.8)"),
    PinSpec(
        "EP",
        GND,
        note='"Exposed Pad. Connect EP to multiple ground planes with a grid of vias for effective '
        'thermal dissipation." (Pin Description p.8)',
    ),
    PinSpec(
        "NC",
        NC,
        note='pins 8 and 18 of the T2044Y+4C package: "Not Connected. Leave unconnected or connect to '
        'ground." (Pin Description p.8)',
    ),
    PinSpec(
        "ISET",
        ANALOG,
        supply="VDD",
        abs_max="VDD+0.3",
        note='"Output Current-Limit Setting. Connect a resistor from ISET to GND to set the per-channel current '
        'limit." (Pin Description p.8). abs max "EN, ISET to GND -0.3V to VDD + 0.3V" (p.2). ISET pullup '
        "current 11.9/12.5/13.1 uA at VISET = 1.25 V (p.3); ILIM = 600 mA x RISET / 100 kohm (Equation 1 p.17)",
    ),
    PinSpec(
        "SDA",
        IO_OD,
        supply="VDD",
        abs_max=6.0,
        vih=1.3,
        vil=0.5,
        vol=0.4,
        iol=13e-3,
        note='"I2C Data I/O", open-drain output. abs max "SDA, SCL, ADDR, INT to GND -0.3V to +6.0V", not '
        "referenced to VDD (p.2). DIGITAL INPUTS (EN, SDA, SCL, ADDR): Input High Level 1.3 V min (rising), "
        "Input Low Level 0.5 V max (falling), hysteresis 0.1 V typ, fixed thresholds, not ratios of VDD "
        '(p.4). SDA Output Low 0.4 V max at ISINK = 13 mA (p.4). "A pullup resistor greater than 500ohm is '
        'required on the SDA bus." (p.10). No internal pull. Behaviour with VDD = 0 V: not stated',
    ),
    PinSpec(
        "SCL",
        IN,
        supply="VDD",
        abs_max=6.0,
        vih=1.3,
        vil=0.5,
        note='"I2C Clock Input": the "SCL line operates as an input only", no clock stretching (p.10-11). '
        "abs max +6.0 V (p.2); thresholds as SDA (p.4); fSCL 1.1 MHz max (p.4). Pullup > 500 ohm required "
        '"if there are multiple controllers on the bus, or if the controller in a single-controller system '
        'has an open-drain SCL output" (p.10)',
    ),
    PinSpec(
        "EN",
        IN,
        supply="VDD",
        abs_max="VDD+0.3",
        vih=1.3,
        vil=0.5,
        note='"Active-High Enable Input. Drive EN high for normal operation. On the rising edge, the enabled '
        'channels (in the CONFIG register) enter soft-start and on the falling edge, the channels turn off." '
        '(Pin Description p.8). abs max "EN, ISET to GND -0.3V to VDD + 0.3V" (p.2): must not be driven '
        "above VDD, in particular not while VDD is off. Input High Level 1.3 V min (rising), Input Low Level "
        '0.5 V max (falling), hysteresis 0.1 V typ (p.4). Internal pulldown is a CURRENT, "EN Pulldown '
        'Current" 1 uA typ at VEN = 5.0 V (p.4), so `pull` is left empty; "Open EN Pin: All channels are '
        'forced off" (Table 11 p.19)',
    ),
    PinSpec(
        "ADDR",
        IN,
        supply="VDD",
        abs_max=6.0,
        vih=1.3,
        vil=0.5,
        note='"I2C Address Select. Connect to ground or VDD to select between two different I2C addresses." '
        "(Pin Description p.8; Table 1 p.11-12). abs max +6.0 V (p.2); thresholds as EN (p.4). Internal "
        'pulldown is a CURRENT, "ADDR Pulldown Current" 3 uA typ at VADDR = 5.0 V (p.4), so `pull` is left '
        'empty; "Open ADDR Pin: Internal pulldown puts it into a known state" (Table 11 p.19)',
    ),
    PinSpec(
        "INT",
        OD,
        supply="VDD",
        abs_max=6.0,
        vol=0.2,
        iol=2e-3,
        note='"Active-Low, Open-Drain Interrupt Output. External pullup resistor required, if used." (Pin '
        "Description p.8). abs max +6.0 V (p.2). Digital Output Low Level 0.2 V max at VDD = 3.0 V, ISINK "
        '= 2 mA; leakage 1 uA max at 5.5 V (p.4). "The pullup resistance should normally be >= 2kohm" '
        "(p.13)",
    ),
)

NOTES = """
MAX20087ATPA/VY+: 4 outputs, ASIL option, 20 SWTQFN-EP (T2044Y+4C pinout: PGND 1,5; IN 2-4; OUT1 6; OUT3 7; N.C. 8,18;
GND 9,12; ISET 10; VDD 11; SDA 13; SCL 14; EN 15; ADDR 16; INT 17; OUT4 19; OUT2 20). The MAX20087B (T2044Y+5C)
has a DIFFERENT pinout. All quotes: 19-100154 Rev 7, 7/23; page numbers are the printed "Analog Devices | N" numbers.
Electrical Characteristics conditions: VDD = 5 V, VIN = 6.5 V, TA = TJ = -40..+125 degC.

SUPPLIES (p.2-3)
  VDD: Supply Voltage Range 3.0..5.5 V. Shutdown supply current 3 typ / 6.5 max uA (VEN = 0 V, 25 degC); supply
       current 2 mA typ (VEN = 5 V). VDD undervoltage lockout 2.5 / 2.7 / 2.9 V (falling), hysteresis 150 mV typ.
       VDD overvoltage lockout 5.5 / 5.7 / 5.9 V (rising), hysteresis 100 mV typ.
  IN:  Input Voltage Range 3.0..15 V. Input undervoltage lockout 2.5 / 2.7 / 2.9 V (falling), hysteresis 150 mV typ.
       Input overvoltage threshold 15.8 / 16.5 / 17.1 V (rising), hysteresis 170 mV typ. Input current 0.4 uA typ
       (VEN = 0 V, 25 degC), 1.0 mA typ (all switches enabled, no load).
  Table 10: UVIN "below 2.7V", OVIN "above 16.5V", UVDD "below 2.7V", OVDD "above 5.7V": "The outputs are forced off
  in this condition."
  Absolute maximum (p.2): IN to PGND -0.3..+20 V; OUT_ to IN -20..+26 V; OUT_ to PGND -0.3..+26 V; VDD to GND
  -0.3..+6 V; EN, ISET to GND -0.3 V to VDD + 0.3 V; SDA, SCL, ADDR, INT to GND -0.3..+6.0 V; GND to PGND -0.3..+0.3 V;
  "Output Short-Circuit Duration, Continuous"; "Maximum Continuous Output Current 1A"; 2424 mW at +70 degC (derate
  30.3 mW/degC).
  No supply sequencing requirement between IN and VDD is stated.

CURRENT LIMIT (p.3, p.17)
  Equation 1: ILIM = 600 mA x RISET / 100 kohm "(valid between 100mA and 600mA)".
  Forward Current Limit ILIM: RISET = 25 kohm: 150 mA typ (no tolerance given);
                              RISET = 50 kohm, VIN - VOUT = 2 V: 300 mA, -8 % / +8 %;
                              RISET = 100 kohm: 600 mA, -8 % / +8 %.
  "ISET Operating Range" 72 (min) .. 672 (max) mA.  "OUT_ Default Current" 600 mA typ when "ISET out of operating
  range".  ISET pullup current 11.9 / 12.5 / 13.1 uA at VISET = 1.25 V (so RISET = 100 kohm gives VISET = 1.25 V).
  Data sheet inconsistency: Equation 1 says valid 100..600 mA, the table says operating range 72..672 mA.
  "Two or more channels can be connected in parallel ... about 10% margin should be provided for mismatch".
  STAT1.ISET = 1 "indicates the ISET pin does not have the expected resistance range connected to it. This can be a
  short-to-ground, open, or incorrect resistance value." (Table 10)

SWITCH (p.3)
  On-resistance 400 typ / 700 max mohm (no min).
  Soft-start ramp time 0.5 ms typ ("0mA to ILIM").  Soft-shutdown ramp time 0.25 ms typ.
  "Each output acts as a current source during the power-up phase. This means that each switch is in current limit
  ... To protect the FETs, they can only be in current limit for a specific amount of time. It is important that the
  output capacitance is fully charged before this time expires. See Table 10." (p.17) - Table 10 is the status
  register table and contains no capacitance or time. MAXIMUM OUTPUT (LOAD) CAPACITANCE IS NOT STATED in this
  revision. What can be derived (derivation, not a data sheet number): the output has to rise above the hard-short
  comparator threshold (1.8 / 1.9 / 2.0 V) within 10 ms and to within the undervoltage threshold of VIN (VIN - VOUT
  < 0.45 / 0.55 / 0.65 V) within 20 ms while charging at ILIM minus the load current.
  Minimum output capacitor: "1uF or larger ceramic capacitor" on each OUT_ (Pin Description).

OVERCURRENT / SHORT CIRCUIT (p.3-4, p.17)
  "In the event of a short-circuit or overload condition, the current is limited to the current set by RISET. When a
  channel has been in current limit for 20ms (10ms when the output voltage is < 2V), the channel turns off to prevent
  excessive power dissipation. The channel is reenabled after 250ms, entering soft-start."
  Hard short-detection comparator threshold 1.8 / 1.9 / 2.0 V.  Hard short-detection time 10 ms typ ("Output in
  current limit, hard short detected").  Shorted output-detection time 20 ms typ ("Output in current limit, UV
  detected").  Shorted output-retry time 225 / 250 / 275 ms.
  Undervoltage threshold (VIN - VOUT, VOUT falling) 0.45 / 0.55 / 0.65 V, hysteresis 40 mV typ, filter time 1 us typ
  ("1V below threshold").
  A response time of the current-limit loop to a sudden short (peak current before the limit acts) is NOT stated.

SHORT TO BATTERY / REVERSE (p.3, p.17-18)
  Overvoltage threshold (VOUT - VIN, VOUT rising, output disabled) 0.09 / 0.15 / 0.25 V; overvoltage filter time 1 us
  typ ("1V above threshold, for short to VBAT detection").
  "If a short-to-battery event occurs before an output is enabled, the output does not turn on, regardless of the
  enable status."  "If the short-to-battery event occurs after an output has been enabled, the reverse-blocking FET is
  forced off, regardless of the enable state. ... After the 100us (typ) timeout, if the OV fault is not present, the
  reverse-blocking FET is reenabled."  "In short-to-battery condition, the reverse current is limited below 1mA."
  "the output can tolerate up to 26V" (p.10); OUT_ to IN -20 V..+26 V absolute maximum.

THERMAL (p.3, p.18): thermal-shutdown temperature 165 degC typ (TJ rising), hysteresis 15 degC typ, per channel
  ("the output switch is turned off ... All other output channels remain enabled").

ADDR / I2C ADDRESS (Table 1 p.11-12, Ordering Information p.21)
  ADDR PIN  7-BIT   WRITE  READ          (A2, A1 "can be customized at the factory")
     0      0x28    0x50   0x51     }  MAX20087ATPA/VY+  ("I2C (ADDR = 0)" 0x28)
     1      0x29    0x52   0x53     }
     0      0x2A    0x54   0x55     }  MAX20087ATPB/VY+
     1      0x2B    0x56   0x57     }
     0      0x2C    0x58   0x59     }  MAX20087ATPC/VY+
     1      0x2D    0x5A   0x5B     }
     0      0x2E    0x5C   0x5D
     1      0x2F    0x5E   0x5F
  "Connect to ground or VDD to select between two different I2C addresses."  ADDR pulldown current 3 uA typ.
  I2C: clock rates up to 1 MHz (fSCL 1.1 MHz max), no clock stretching, no general call. "A pullup resistor greater
  than 500ohm is required on the SDA bus."  Input thresholds are fixed: high 1.3 V min (rising), low 0.5 V max
  (falling), hysteresis 0.1 V typ.

EN (p.8, p.13): active high. "The EN input activates the device from the low-power shutdown state. The I2C interface
  to the device is active when VDD is present, even with the EN pin low. When the the EN input goes high, channels
  with CONFIG.EN[4:1] bits set are enabled."  CONFIG (0x01) power-on reset value 0x1F: EN4..EN1 = 1 and CLR = 1, so
  all four channels turn on as soon as EN goes high.  "The EN pin should be high for the diagnostics (STAT1, STAT2,
  and ADC) to update."  EN pulldown current 1 uA typ at VEN = 5.0 V.  Thresholds: 1.3 V min rising / 0.5 V max
  falling (min / typ of the rising and max / typ of the falling threshold are not given).

INT (p.4, p.8, p.13): active-low open drain; "External pullup resistor required, if used"; "The pullup resistance
  should normally be >= 2kohm"; low level 0.2 V max at VDD = 3.0 V, 2 mA.  "The INT pin is high when the EN pin is
  low, and then goes low as soon as EN goes high. If there are no faults, INT goes high after all four outputs are up
  and running." (Table 11)

DIAGNOSTICS THAT NEED I2C (p.4, p.13-19; MUX selection is "FOR MAX20087/MAX20089 ONLY")
  CONFIG.MUX[1:0] = 00: ADC1-ADC4 = output current of each channel, 3 mA / LSB (output-current reading 0.616 A/V
                        -9 % / +9 % at 300 mA);
                    01: ADC1-ADC4 = output voltage of each channel, 70 mV / LSB;
                    10: ADC1-ADC3 = VIN (70 mV / LSB), VDD (25 mV / LSB), VISET (5 mV / LSB).
  8-bit ADC, conversion time 1 ms typ, reference 1.25 V.
  STAT1 (0x03): ISET, ACC, OVIN, UVIN, OVDD, UVDD.  STAT2 (0x04, 0x05): TS, OC, OV, UV per channel.
  MASK (0x00, POR 0x00): OVTST, ACCM, TSM, VDDM, VINM, OCM, OVM, UVM.
  OV comparator test: EN low, CONFIG.EN[4:1] = 0, EN high, IN above UV threshold, MASK.OVTST = 1, read STAT1/STAT2
  and verify OVIN, OVDD, OV[4:1] = 1, then MASK.OVTST = 0 (p.18).
  Table 11 "Faults and Diagnostic Coverage": open OUT pins "detected by the ADC current readings"; open / shorted
  ISET "detected by the ADC reading of the ISET pin"; incorrect IN voltage by the ADC reading; open VDD and open
  SDA/SCL "detected by loss of I2C communications"; open EN "All channels are forced off"; open ADDR "Internal
  pulldown puts it into a known state".  "The MAX20087/MAX20089 ICs are ASIL B compliant at the hardware level ...
  For ASIL D compliance ... the MCU may need to use the ADC readings".
  Without I2C and without INT the host has no fault information at all (no fault pin other than INT).
"""
