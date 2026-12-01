"""Silicon Labs CP2102N (CP2102N-A02-GQFN24): pin data.

Source: Silicon Labs CP2102N Data Sheet, Rev. 1.5 (USBXpress family), QFN24 pinout Table 5.2.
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

DOC = "Silicon Labs CP2102N Data Sheet (CP2102N-A02-GQFN24), rev 1.5"

PINS = (
    PinSpec(
        "VREGIN",
        POWER_IN,
        op_min=3.0,
        op_max=5.25,
        abs_max=5.8,
        decap=4.7e-6,
        note="5 V regulator input; operating Table 3.1 / 3.6 (>= 4.1 V for the regulated 3.3 V); "
        "abs max Table 3.10; 2.1: 4.7 uF and 0.1 uF bypass capacitors required for each "
        "power pin; tie to VDD when the regulator is not used (Table 3.6 note 1)",
    ),
    PinSpec(
        "VDD",
        POWER_OUT,
        supply="VREGIN",
        op_min=3.0,
        op_max=3.6,
        abs_max=4.2,
        decap=4.7e-6,
        note="supply power input / 5 V regulator output (Table 5.2); used here as the regulator "
        "output: 3.1 / 3.3 / 3.6 V at 1..100 mA total, dropout 0.8 V max (Table 3.6); as an "
        "input 3.0..3.6 V (Table 3.1); abs max Table 3.10; 4.7 uF + 0.1 uF (2.1)",
    ),
    PinSpec(
        "VIO",
        POWER_IN,
        op_min=1.71,
        op_max=3.6,
        abs_max=4.2,
        decap=4.7e-6,
        note="I/O supply, 1.71 V..VDD (Table 3.1: maximum is VDD, 3.6 V is the VDD maximum); "
        "abs max Table 3.10; 4.7 uF + 0.1 uF per power pin (2.1)",
    ),
    PinSpec("GND", GND, note="pin 2 and centre pad"),
    PinSpec(
        r"D\+|D-",
        IO,
        supply="VDD",
        abs_max="VDD+0.3",
        note="USB data; abs max VDD+0.3 (Table 3.10); levels per USB 2.0 full speed, not tabulated",
    ),
    PinSpec(
        "VBUS",
        IN,
        supply="VIO",
        abs_max="min(VIO+2.5, 5.8)",
        vih="VIO-0.6",
        vil=0.6,
        cin=7e-12,
        note="VBUS sense input; abs max 5.8 V if VIO > 3.3 V, VIO+2.5 V if VIO < 3.3 V "
        "(Table 3.10); VIH VIO-0.6, VIL 0.6 (Table 3.7, all GPIO including VBUS); a resistor "
        "divider from VBUS is required (2.3); CIO 7 pF typ",
    ),
    PinSpec(
        "RSTb",
        IN,
        supply="VIO",
        abs_max="min(VIO+2.5, 5.8)",
        vih="VIO-0.6",
        vil=0.6,
        cin=7e-12,
        note="active-low reset; also driven low by the device during power-on and power-fail "
        "resets (2.1); 1 kohm pull-up to VIO recommended (2.1); reset low time 15 us min "
        "(Table 3.3); thresholds Table 3.7; abs max Table 3.10",
    ),
    PinSpec(
        r"TXD|RTS|DTR|SUSPENDb?",
        OUT,
        supply="VIO",
        abs_max="min(VIO+2.5, 5.8)",
        voh="VIO-0.7",
        vol=0.6,
        iol=6.5e-3,
        cin=7e-12,
        note="digital outputs (Table 5.2); VOH VIO-0.7 at -4.75 mA (low drive) / -7 mA (high "
        "drive), VOL 0.6 at 6.5 mA (low drive) / 13.5 mA (high drive), VIO >= 3.0 V "
        "(Table 3.7); SUSPEND high / SUSPENDb low in USB suspend; abs max Table 3.10",
    ),
    PinSpec(
        r"RXD|CTS|DSR|DCD",
        IN,
        supply="VIO",
        abs_max="min(VIO+2.5, 5.8)",
        vih="VIO-0.6",
        vil=0.6,
        cin=7e-12,
        note="digital inputs (Table 5.2); thresholds Table 3.7; weak pull-up current 10..30 uA "
        "(typ 20) at VDD = 3.6 V, VIN = 0, given as a current, not a resistance; "
        "abs max Table 3.10",
    ),
    PinSpec(
        r"RI/CLK|GPIO\.[0-3]/(WAKEUP|RS485|RXT|TXT)",
        IO,
        supply="VIO",
        abs_max="min(VIO+2.5, 5.8)",
        vih="VIO-0.6",
        vil=0.6,
        voh="VIO-0.7",
        vol=0.6,
        iol=6.5e-3,
        cin=7e-12,
        note="RI input or CLK output; GPIO.0-3 with alternate functions (Table 5.2); levels Table "
        "3.7 (VOL / VOH as for the outputs above); push-pull or open-drain by configuration; "
        "abs max Table 3.10",
    ),
    PinSpec("NC", NC, note="pins 10 and 16: no connect, leave floating (Table 5.2)"),
)

NOTES = """
All numbers from the CP2102N Data Sheet Rev. 1.5; QFN24 pins per Table 5.2:
1 RI/CLK, 2 GND, 3 D+, 4 D-, 5 VIO, 6 VDD, 7 VREGIN, 8 VBUS, 9 RSTb, 10 NC, 11 GPIO.3/WAKEUP,
12 GPIO.2/RS485, 13 GPIO.1/RXT, 14 GPIO.0/TXT, 15 SUSPENDb, 16 NC, 17 SUSPEND, 18 CTS, 19 RTS,
20 RXD, 21 TXD, 22 DSR, 23 DTR, 24 DCD, centre pad GND.

Supply configurations (2.1)
- Bus powered, regulator used: USB 5 V -> VREGIN, VDD is the 3.3 V regulator output, VIO to VDD or
  to a separate 1.71 V..VDD supply.
- Self powered, regulator used (Figure 2.2): 3.6..5.25 V to VREGIN (Table 3.6: regulated 3.3 V
  needs VREGIN >= 4.1 V, below that VDD = VREGIN - dropout, dropout <= 0.8 V at 100 mA).
- Regulator not used (Figure 2.3): VREGIN tied to VDD, 3.0..3.6 V supplied to both.
- "4.7 uF and 0.1 uF bypass capacitors required for each power pin placed as close to the pins as
  possible" (figures of 2.1). In this file VDD is declared POWER_OUT because the board uses the
  bus-powered configuration; in the third configuration it is a supply input.
- VREGIN operating maximum is 5.25 V (abs max 5.8 V); USB allows VBUS up to 5.5 V.
- Regulator output 3.1 / 3.3 / 3.6 V, 100 mA total including the device itself (Table 3.6).
- Supply monitor (VDD) 1.95 / 2.05 / 2.15 V (Table 3.3).

VBUS pin (2.3)
- Two restrictions: absolute maximum VIO + 2.5 V (Table 3.10) and VIH = VIO - 0.6 V to detect the
  bus (Table 3.7). "A resistor divider (or functionally-equivalent circuit) on VBUS is required to
  meet these specifications". The figure uses 22.1 kohm from VBUS to the pin and 47.5 kohm from the
  pin to GND.
- While the device is unpowered (VIO = 0) the VIO + 2.5 V limit is "not strictly met" with 5 V on
  the divider; the data sheet accepts this because the divider limits the pin leakage current.

I/O voltage tolerance (Table 3.10, 4.3.3 Output Mode)
- UART, GPIO, VBUS, RSTb and other non-power, non-USB pins: abs max 5.8 V when VIO > 3.3 V,
  VIO + 2.5 V when VIO < 3.3 V (written as min(VIO+2.5, 5.8)); minimum GND - 0.3 V.
  The table does not say which row applies at exactly VIO = 3.3 V; the expression gives 5.8 V
  there. So the pins are 5 V tolerant only while VIO is about 3.3 V or more; with VIO = 0 the
  limit is 2.5 V (tolerant_off is therefore left False).
- Input leakage with VIN above VIO: 0 / 5 / 150 uA for VIO < VIN < VIO + 2.0 V (Table 3.7).
- Open-drain outputs "can be safely pulled to the higher, external voltage through an external
  pull-up resistor" within the absolute maximum ratings (4.3.3).

RSTb (2.1, Table 3.3)
- 1 kohm pull-up to VIO recommended in all cases (to VDD when VIO is tied to VDD). The pin is
  driven low by the device during power-on and power-failure resets; RSTb low time to generate a
  reset 15 us min.

Suspend pins (Table 5.2, 4.1)
- SUSPEND (pin 17) is driven high and SUSPENDb (pin 15) low when the device enters USB suspend;
  both are also asserted after a reset until device configuration during USB enumeration is
  complete. Both temporarily float high during a device reset; "a strong pull-down (10 kohm) can
  be used to ensure SUSPENDb remains low during reset" (4.1; 4.3.1 says the same for all pins).

Other
- GPIO pins are open drain with a weak pull-up and latch = 1 by default and during reset (4.3.1).
- Break signalling needs an external 10 kohm resistor from TXD to ground (4.2.2).

GPIO levels (Table 3.7)
- High drive: VOH VIO-0.7 at -7 mA, VOL 0.6 at 13.5 mA (VIO >= 3.0 V); 0.8 x VIO / 0.2 x VIO at
  -3.3 mA / 7 mA (2.2..3.0 V) and -1.8 mA / 3.6 mA (1.71..2.2 V).
- Low drive: VOH VIO-0.7 at -4.75 mA, VOL 0.6 at 6.5 mA (VIO >= 3.0 V); 0.8 x VIO / 0.2 x VIO at
  -2.25 mA / 3.5 mA and -1.2 mA / 1.8 mA.
- VIH VIO - 0.6 V, VIL 0.6 V for all GPIO including VBUS. Pin capacitance 7 pF typ.
- Weak pull-up current 10..30 uA (typ 20) at VDD = 3.6 V.

Not stated in the data sheet (as far as found): which drive strength (high / low) applies by
default, and the default output mode of the UART and modem-control pins (4.3.1 states open drain
only for the GPIO pins); the weak pull-up as a resistance; D+ / D- logic levels (USB 2.0).
"""
