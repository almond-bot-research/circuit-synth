"""CTS Model 625 (625L3C040M00000): pin data.

Source: CTS Corporation "Model 625 HCMOS Clock Oscillator", DOC# 008-0329-0 Rev. F.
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

DOC = "CTS 008-0329-0 (Model 625, 625L3C040M00000), rev F"

PINS = (
    PinSpec(
        "VDD",
        POWER_IN,
        op_min=2.97,
        op_max=3.63,
        abs_max=4.0,
        abs_min=-0.5,
        note="data sheet pin 4 VCC (symbol pin name VDD); supply code L = +3.3 Vdc +-10 %: "
        "2.97 / 3.3 / 3.63 V; maximum supply voltage -0.5..4.0 V (operating conditions); "
        "no bypass capacitor is recommended in the text, the test circuit drawing shows "
        "0.01 uF from VCC to GND (decap therefore left unset)",
    ),
    PinSpec("GND", GND, note="pin 2: circuit and package ground"),
    PinSpec(
        "OUT",
        OUT,
        supply="VDD",
        voh="0.9*VDD",
        vol="0.1*VDD",
        iol=8e-3,
        note="pin 3 Output; HCMOS; VOH >= 0.9 VCC, VOL <= 0.1 VCC with CMOS load; IOH -8 mA / "
        "IOL +8 mA at 90 % / 10 % VCC for +3.3 V (4 mA for 1.8 V and 2.5 V parts); load "
        "15 pF max; high impedance when disabled; absolute maximum not stated",
    ),
    PinSpec(
        "EOH",
        IN,
        supply="VDD",
        vih="0.7*VDD",
        vil="0.3*VDD",
        note="pin 1 Enable; logic 1 (>= 0.7 VCC) or open = output enabled, logic 0 (<= 0.3 VCC) = "
        "output disabled, high impedance (standby); internal pull implied by the open = "
        "enabled row, value not stated; absolute maximum not stated",
    ),
)

NOTES = """
All numbers from CTS DOC# 008-0329-0 Rev. F.

Part number 625 L 3 C 040M00000 (ordering information, page 1)
- L = +3.3 Vdc supply (M = +1.8 Vdc, N = +2.5 Vdc).
- 3 = +-50 ppm frequency stability (6 = +-20, 5 = +-25, 4 = +-30 ppm), inclusive of initial
  tolerance, supply, load, temperature and first-year aging.
- C = -20 C to +70 C operating temperature (D = -30..+85 C, I = -40..+85 C, G = -40..+105 C).
- 040M00000 = 40.000000 MHz.

Electrical (3.3 V rows)
- Supply voltage 2.97 / 3.3 / 3.63 V. Maximum supply voltage -0.5 .. 4.0 V.
- Supply current at +3.3 V, 1.0 MHz to < 60 MHz: 3 typ / 15 max mA (CL = 15 pF, 25 C).
- Output type HCMOS; output load 15 pF max.
- VOH >= 0.9 VCC, VOL <= 0.1 VCC (CMOS load); IOH -8 mA at VOH = 90 % VCC, IOL +8 mA at
  VOL = 10 % VCC (3.3 V).
- Duty cycle 45..55 % at the 50 % level; rise / fall time 4 ns max (3.3 V, 20 MHz to < 125 MHz,
  10 % / 90 %, CL = 15 pF).
- Start-up time 2 typ / 5 max ms after application of VCC.
- Enable function ("Standby"): pin 1 VIH >= 0.7 VCC output enabled; VIL <= 0.3 VCC output standby;
  standby current 10 uA max; enable time 5 ms max.
- Enable truth table: logic 1 -> output enabled; open -> output enabled; logic 0 -> output
  disabled, high impedance. (The second column of that table is headed "Pin 4" although the
  output is pin 3 in the pin assignment table; taken as a data sheet typo.) The value of the
  internal pull that makes an open pin read as enabled is not stated.
- Pin assignments: 1 EOH (Enable), 2 GND, 3 Output, 4 VCC.
- Phase jitter 0.5 typ / < 1 ps RMS (12 kHz - 5 MHz for 10..40 MHz parts).

Bypass capacitor
- The text contains no recommendation. The HCMOS test circuit drawing shows a 0.01 uF capacitor
  from VCC (pin 4) to GND at the device.

Not stated: absolute maximum voltage of the enable and output pins, enable pin pull value,
disable time.
"""
