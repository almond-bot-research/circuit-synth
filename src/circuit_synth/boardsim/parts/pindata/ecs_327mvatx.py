"""ECS Inc. ECS-327MVATX (ECS-327MVATX-2-CN-TR): pin data.

Source: ECS Inc. International data sheet "ECS-327MVATX 32.768 kHz SMD MultiVolt Crystal Oscillator",
Rev. 2022 (no document number printed).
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

DOC = "ECS Inc. ECS-327MVATX data sheet (ECS-327MVATX-2-CN-TR), rev 2022"

PINS = (
    PinSpec(
        "Vdd",
        POWER_IN,
        op_min=1.6,
        op_max=3.6,
        decap=0.01e-6,
        note="pad 4; supply voltage 1.6..3.6 V (electrical characteristics); absolute maximum "
        "not stated; the suggested land drawing (Figure 2) shows a 0.01 uF ~ 0.1 uF bypass "
        "capacitor between Vdd and Gnd (decap = lower end of that range)",
    ),
    PinSpec("Gnd", GND, note="pad 2"),
    PinSpec(
        "Output",
        OUT,
        supply="Vdd",
        voh="0.9*Vdd",
        vol="0.1*Vdd",
        note="pad 3; CMOS output, VOH >= 0.9 Vdd, VOL <= 0.1 Vdd, load 15 pF max; output current "
        "not stated; high impedance when Tri-state is low; absolute maximum not stated",
    ),
    PinSpec(
        "Tri-state",
        IN,
        supply="Vdd",
        vih="0.7*Vdd",
        vil="0.3*Vdd",
        note="pad 1; high (>= 0.7 Vdd) or not connected = oscillation, low (<= 0.3 Vdd) = output "
        "high impedance; internal pull-up resistor present, value not stated (so no pull "
        "field); absolute maximum not stated",
    ),
)

NOTES = """
All numbers from the ECS-327MVATX data sheet, Rev. 2022 (the data sheet has no document number).

Part number ECS-327MVATX-2-CN-TR
- 2 = 2.5 x 2.0 mm package; C = +-25 ppm stability; N = -40..+85 C; TR = 1k reel.
- There is no supply-voltage code: the part is "MultiVolt", one device for 1.6..3.6 V
  (compatible with 1.8 V, 2.5 V or 3.3 V supplies).

Electrical
- Frequency 32.768 kHz; stability +-25 ppm (CN option, includes initial tolerance, temperature,
  supply voltage and load change, reflow shift); aging +-3 ppm at 25 C.
- Supply voltage 1.6 min / 3.6 max V. Supply current 200 uA max. Standby current 10 uA max.
- Output: CMOS, load 15 pF max; VOH 0.9 Vdd min; VOL 0.1 Vdd max; rise / fall 30 ns max
  (10 % - 90 % Vdd); duty cycle 45/55 % at 1/2 Vdd.
- Start-up time 5 ms max.
- Tri-state (pad 1): "1" VIH >= 0.7 x Vdd or NC = oscillation; "0" VIL <= 0.3 x Vdd = high
  impedance. "Internal pullup resistor allows active output if pin 1 is NC"; the resistor value is
  not stated. The standby current row (10 uA max) is not explicitly tied to the tri-state pin.
- Pads: 1 Tri-state, 2 Gnd, 3 Output, 4 Vdd.
- Bypass capacitor: only shown in the suggested land drawing of the 2.5 x 2.0 package as
  "0.01 uF ~ 0.1 uF" between Vdd and Gnd (read from the drawing image; not in the text layer).

Not stated: absolute maximum ratings (supply or pins), output drive current, pull-up value,
tri-state enable / disable times.
"""
