"""Texas Instruments SN74LVC1G74: pin data.

Source: Texas Instruments SCES794G, "SN74LVC1G74 Single Positive-Edge-Triggered D-Type Flip-Flop with
Clear and Preset", October 2009, revised September 2021 (text file SN74LVC1G74.txt).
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

DOC = "Texas Instruments SCES794G (SN74LVC1G74), rev G, September 2021"

_IN_NOTE = (
    "vih / vil are the limits for VCC = 3 V .. 3.6 V (VIH min 2 V, VIL max 0.8 V, 6.3); other VCC "
    "ranges in NOTES. Abs max -0.5 V .. 6.5 V independent of VCC (6.1; may be exceeded if the clamp "
    "current rating is observed); operating 0 .. 5.5 V (6.3). Ioff +-10 uA at 5.5 V with VCC = 0 (6.5), "
    "so the pin may be driven while unpowered. Input current +-5 uA max; Ci 5 pF typ at 3.3 V. "
    "No internal pull: an unused input must be tied to VCC or GND (6.3 note 1). "
    "Input edge rate <= 10 ns/V at 3.3 V (6.3)"
)

PINS = (
    PinSpec(
        "CLK",
        IN,
        supply="VCC",
        abs_max=6.5,
        abs_min=-0.5,
        vih=2.0,
        vil=0.8,
        tolerant_off=True,
        cin=5e-12,
        note="clock input, rising-edge triggered (pin 1). " + _IN_NOTE,
    ),
    PinSpec(
        "D",
        IN,
        supply="VCC",
        abs_max=6.5,
        abs_min=-0.5,
        vih=2.0,
        vil=0.8,
        tolerant_off=True,
        cin=5e-12,
        note="data input (pin 2). " + _IN_NOTE,
    ),
    PinSpec(
        "Q",
        OUT,
        supply="VCC",
        abs_max="VCC+0.5",
        abs_min=-0.5,
        voh=2.4,
        vol=0.4,
        iol=16e-3,
        tolerant_off=True,
        note="covers both Q (pin 5) and the inverted output (pin 3, overbar removed). Push-pull. Abs max "
        "-0.5 V .. VCC + 0.5 V in the high or low state, -0.5 V .. 6.5 V in the power-off state (6.1); "
        "Ioff +-10 uA at VO = 5.5 V, VCC = 0 (6.5). voh / vol at VCC = 3 V: VOH >= 2.4 V at -16 mA "
        "(2.3 V at -24 mA), VOL <= 0.4 V at 16 mA (0.55 V at 24 mA); other VCC in NOTES",
    ),
    PinSpec("GND", GND, abs_min=-0.5, note="ground (pin 4)"),
    PinSpec(
        "CLR",
        IN,
        supply="VCC",
        abs_max=6.5,
        abs_min=-0.5,
        vih=2.0,
        vil=0.8,
        tolerant_off=True,
        cin=5e-12,
        note="asynchronous clear, active low: low sets Q low (pin 6). " + _IN_NOTE,
    ),
    PinSpec(
        "PRE",
        IN,
        supply="VCC",
        abs_max=6.5,
        abs_min=-0.5,
        vih=2.0,
        vil=0.8,
        tolerant_off=True,
        cin=5e-12,
        note="asynchronous preset, active low: low sets Q high (pin 7). " + _IN_NOTE,
    ),
    PinSpec(
        "VCC",
        POWER_IN,
        op_min=1.65,
        op_max=5.5,
        abs_max=6.5,
        abs_min=-0.5,
        decap=100e-9,
        note="supply (pin 8). Abs max -0.5 V .. 6.5 V (6.1); operating 1.65 V .. 5.5 V, data retention "
        "from 1.5 V (6.3). 0.1 uF bypass capacitor recommended for a single-supply device, close to "
        "the pin (section 10). ICC 10 uA max",
    ),
)

NOTES = """
All values from SCES794G. Format min / typ / max.

Function table (Table 8-1); PRE and CLR are active low, CLK is rising-edge triggered
  PRE  CLR  CLK     D  |  Q    Q-bar
  L    H    X       X  |  H    L
  H    L    X       X  |  L    H
  L    L    X       X  |  H    H     (nonstable: does not persist when PRE or CLR returns high)
  H    H    rising  H  |  H    L
  H    H    rising  L  |  L    H
  H    H    L       X  |  Q0   Q0-bar (hold)

Supply (6.3)
- VCC operating 1.65 V .. 5.5 V; data retention only: 1.5 V min. Abs max -0.5 V .. 6.5 V.
- ICC 10 uA max (VI = 5.5 V or GND, IO = 0). Delta-ICC 500 uA max per input at VCC - 0.6 V (VCC 3 V .. 5.5 V).
- Bypass: 0.1 uF for a single-supply device (section 10).

Input thresholds per VCC (6.3)
- VIH min: 0.65 x VCC (VCC 1.65 .. 1.95 V); 1.7 V (2.3 .. 2.7 V); 2 V (3 .. 3.6 V); 0.7 x VCC (4.5 .. 5.5 V).
- VIL max: 0.35 x VCC (VCC 1.65 .. 1.95 V); 0.7 V (2.3 .. 2.7 V); 0.8 V (3 .. 3.6 V); 0.3 x VCC (4.5 .. 5.5 V).
- No limits are given for VCC between these ranges (1.95 .. 2.3 V, 2.7 .. 3 V, 3.6 .. 4.5 V).
- Input voltage 0 .. 5.5 V at any VCC (inputs accept up to 5.5 V: down-translation, 8.3).
- Input current II +-5 uA max (VI = 5.5 V or GND, VCC 0 .. 5.5 V). Ci 5 pF typ (VCC = 3.3 V).
- Input transition rise or fall rate, max: 20 ns/V (VCC 1.8 V +- 0.15 V and 2.5 V +- 0.2 V);
  10 ns/V (3.3 V +- 0.3 V); 5 ns/V (5 V +- 0.5 V).
- All unused inputs must be held at VCC or GND (6.3 note 1).

Ioff (6.5, 8.3)
- Ioff +-10 uA max with VI or VO = 5.5 V and VCC = 0 V. Partial-power-down capable: inputs and outputs
  may be driven up to 5.5 V while VCC is 0 V (abs max of an output in the power-off state 6.5 V).

Output levels (6.5)
- VOH min: VCC - 0.1 V at -100 uA (1.65 .. 5.5 V); 1.2 V at -4 mA (1.65 V); 1.9 V at -8 mA (2.3 V);
  2.4 V at -16 mA and 2.3 V at -24 mA (3 V); 3.8 V at -32 mA (4.5 V).
- VOL max: 0.1 V at 100 uA (1.65 .. 5.5 V); 0.45 V at 4 mA (1.65 V); 0.3 V at 8 mA (2.3 V);
  0.4 V at 16 mA and 0.55 V at 24 mA (3 V); 0.55 V at 32 mA (4.5 V).
- Recommended IOH / IOL max: 4 mA (1.65 V), 8 mA (2.3 V), 16 mA and 24 mA (3 V), 32 mA (4.5 V).
- Abs max continuous output current +-50 mA; through VCC or GND +-100 mA.

Timing requirements at VCC = 3.3 V +- 0.3 V (6.6); identical for -40 .. 85 C and -40 .. 125 C
- fclock max 175 MHz.
- Pulse width tw: CLK 2.7 ns min; PRE or CLR low 2.7 ns min.
- Setup tsu: data before CLK rising 1.3 ns min; PRE or CLR inactive (recovery) before CLK rising 1.2 ns min.
- Hold th: data after CLK rising 1.2 ns min.
- Other VCC (-40 .. 85 C): 1.8 V: 80 MHz, tw 6.2 ns, tsu 2.9 / 1.9 ns, th 0 ns.
  2.5 V: 175 MHz, tw 2.7 ns, tsu 1.7 / 1.4 ns, th 0.3 ns.  5 V: 200 MHz, tw 2 ns, tsu 1.1 / 1 ns
  (1.1 / 1.2 ns at -40 .. 125 C), th 0.5 ns.

Switching characteristics at VCC = 3.3 V +- 0.3 V (6.7), min / max
- CLK to Q: 2.2 / 5.9 ns (-40 .. 85 C), 2.2 / 7.9 ns (-40 .. 125 C).
- CLK to Q-bar: 2.6 / 6.2 ns, 2.6 / 8.2 ns (125 C).
- PRE or CLR low to Q or Q-bar: 1.7 / 5.9 ns, 1.7 / 7.9 ns (125 C).
- Load for these: 50 pF, 500 ohm at 3.3 V (parameter measurement information).
- Cpd 37 pF typ at 3.3 V (35 pF at 1.8 V and 2.5 V, 40 pF at 5 V; f = 10 MHz).

Temperature: -40 .. 125 C for DCT and DCU packages, -40 .. 85 C for RSE and DQE.

Not stated in the data sheet: input hysteresis, power-up state of Q without PRE / CLR,
thresholds for VCC between the listed ranges.
"""
