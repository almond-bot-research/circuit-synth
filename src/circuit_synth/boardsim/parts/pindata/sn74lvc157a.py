"""Texas Instruments SN74LVC157A (quadruple 2-line to 1-line data selector / multiplexer, PW TSSOP-16): pin data.

Source: Texas Instruments SCAS292S - January 1993 - Revised December 2024 (SN54LVC157A, SN74LVC157A).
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

DOC = "Texas Instruments SCAS292S (SNx4LVC157A), rev S (December 2024)"

PINS = (
    PinSpec(
        "VCC",
        POWER_IN,
        op_min=1.65,
        op_max=3.6,
        abs_max=6.5,
        abs_min=-0.5,
        decap=100e-9,
        note='pin 16, "Positive supply" (Table 3-1). abs max -0.5..6.5 V (section 4.1). Operating 1.65..3.6 V, '
        'data retention only 1.5 V (section 4.4). decap: "Each VCC pin should have a good bypass capacitor '
        '... For devices with a single supply, 0.1uf is recommended" (section 7.1; 0.1 uF is meant)',
    ),
    PinSpec("GND", GND, note='pin 8, "Ground" (Table 3-1)'),
    PinSpec(
        "A/B",
        IN,
        supply="VCC",
        abs_max=6.5,
        abs_min=-0.5,
        vih=2.0,
        vil=0.8,
        cin=5e-12,
        note='pin 1, "Address select" (Table 3-1): L selects the A inputs, H selects the B inputs (function '
        "table, section 6.3). abs max VI -0.5..6.5 V (section 4.1); recommended VI 0..5.5 V independent of "
        'VCC, "Inputs accept voltages to 5.5V". VIH 2 V min / VIL 0.8 V max are the values for VCC = 2.7 V '
        "to 3.6 V; 1.7 V / 0.7 V for 2.3 V to 2.7 V; 0.65 x VCC / 0.35 x VCC for 1.65 V to 1.95 V (section "
        "4.4). Input current +/-20 uA max at VI = 5.5 V or GND (-40 to 125 degC), Ci 5 pF typ at 3.3 V "
        '(section 4.7). No internal pull: "All unused inputs of the device must be held at VCC or GND" '
        "(section 4.4 footnote). Behaviour with VCC = 0 V (Ioff): not stated",
    ),
    PinSpec(
        "G",
        IN,
        supply="VCC",
        abs_max=6.5,
        abs_min=-0.5,
        vih=2.0,
        vil=0.8,
        cin=5e-12,
        note='pin 15, "Output strobe, active low" (Table 3-1): "When G is high, all outputs are low." '
        "(section 6.1). Levels and ratings as A/B (sections 4.1, 4.4, 4.7)",
    ),
    PinSpec(
        r"[1-4][AB]",
        IN,
        supply="VCC",
        abs_max=6.5,
        abs_min=-0.5,
        vih=2.0,
        vil=0.8,
        cin=5e-12,
        note="data inputs A and B of channels 1..4 (pins 2, 3, 5, 6, 11, 10, 14, 13; Table 3-1). Levels and "
        "ratings as A/B (sections 4.1, 4.4, 4.7); the VIH / VIL numbers are those for VCC = 2.7 V to 3.6 V",
    ),
    PinSpec(
        r"[1-4]Y",
        OUT,
        supply="VCC",
        abs_max="VCC+0.5",
        abs_min=-0.5,
        voh=2.25,
        vol=0.6,
        iol=12e-3,
        note="data outputs (pins 4, 7, 9, 12; Table 3-1), push-pull, never high-Z (G high forces them low). abs "
        "max VO -0.5 V..VCC + 0.5 V (section 4.1), so an output must not be pulled above VCC and there is "
        "no Ioff / partial-power-down specification. voh = 2.25 V min at IOH = -12 mA, VCC = 3 V; vol = "
        "0.6 V max at IOL = 12 mA, VCC = 2.7 V (both -40 to 125 degC, section 4.7). Other points (-40 to "
        "125 degC): VOH VCC - 0.3 V at -100 uA (1.65 V to 3.6 V), 2.05 V at -12 mA / 2.7 V, 2 V at -24 mA / "
        "3 V; VOL 0.3 V at 100 uA, 0.8 V at 24 mA / 3 V. Recommended IOH / IOL max 24 mA at VCC = 3 V "
        "(section 4.4)",
    ),
)

NOTES = """
SN74LVC157APWR: PW (TSSOP-16).  Pins (Table 3-1): A/B 1, 1A 2, 1B 3, 1Y 4, 2A 5, 2B 6, 2Y 7, GND 8, 3Y 9, 3B 10,
3A 11, 4Y 12, 4B 13, 4A 14, G 15, VCC 16.

FUNCTION TABLE (section 6.3)
    G   A/B   A   B  |  Y
    H    X    X   X  |  L
    L    L    L   X  |  L
    L    L    H   X  |  H
    L    H    X   L  |  L
    L    H    X   H  |  H
  "When G is high, all outputs are low. When G is low, a 4-bit word is selected from one of two sources and is routed
  to the four outputs."  The devices "provide true data" (not inverted).  (section 6.1)
  So: G = L and A/B = L -> Y = A;  G = L and A/B = H -> Y = B.  The outputs are never high-impedance.

VCC RANGE (section 4.4, SN74LVC157A): operating 1.65 V to 3.6 V; data retention only 1.5 V.

ABSOLUTE MAXIMUM (section 4.1): VCC -0.5..6.5 V; VI -0.5..6.5 V; VO -0.5 V..VCC + 0.5 V; input clamp current -50 mA
  (VI < 0); output clamp current -50 mA (VO < 0); continuous output current +/-50 mA; continuous current through VCC
  or GND +/-100 mA.  "The input and output negative-voltage ratings may be exceeded if the input and output current
  ratings are observed."

5 V TOLERANT INPUTS: yes for the INPUTS.  "Inputs accept voltages to 5.5V" (Features); recommended VI 0..5.5 V at
  any VCC (section 4.4); "Inputs can be driven from either 3.3V or 5V devices. This feature allows the use of these
  devices as translators in a mixed 3.3V/5V system environment." (section 6.1).  The OUTPUTS are limited to VCC +
  0.5 V.

Ioff: NOT specified.  The data sheet has no Ioff parameter, no "partial power down" text and no statement about
  inputs or outputs being driven while VCC = 0 V (searched for Ioff, partial, power-down).  The input rating VI up to
  5.5 V is given without a VCC condition, but that is not an explicit unpowered guarantee, so tolerant_off is not
  set on any pin.

INPUT LEVELS (section 4.4): VIH 0.65 x VCC (1.65 V to 1.95 V), 1.7 V (2.3 V to 2.7 V), 2 V (2.7 V to 3.6 V); VIL
  0.35 x VCC, 0.7 V, 0.8 V for the same ranges.  Input transition rate 10 ns/V max.  "All unused inputs of the device
  must be held at VCC or GND to ensure proper device operation."

OUTPUT LEVELS (section 4.7, SN74LVC157A; TA = 25 degC / -40 to 85 degC / -40 to 125 degC)
  VOH min: IOH -100 uA (1.65 V to 3.6 V) VCC - 0.2 / VCC - 0.2 / VCC - 0.3;  -4 mA (1.65 V) 1.29 / 1.2 / 1.05;
           -8 mA (2.3 V) 1.9 / 1.7 / 1.55;  -12 mA (2.7 V) 2.2 / 2.2 / 2.05;  -12 mA (3 V) 2.4 / 2.4 / 2.25;
           -24 mA (3 V) 2.3 / 2.2 / 2.
  VOL max: IOL 100 uA 0.1 / 0.2 / 0.3;  4 mA (1.65 V) 0.24 / 0.45 / 0.6;  8 mA (2.3 V) 0.3 / 0.7 / 0.75;
           12 mA (2.7 V) 0.4 / 0.4 / 0.6;  24 mA (3 V) 0.55 / 0.55 / 0.8.
  II +/-1 / +/-5 / +/-20 uA at VI = 5.5 V or GND (VCC 3.6 V); ICC 1 / 10 / 40 uA; delta ICC 500 / 500 / 5000 uA (one
  input at VCC - 0.6 V); Ci 5 pF typ (3.3 V); Cpd 16 pF typ at 3.3 V.  tpd max 5.2 ns at 3.3 V (Features).

BYPASS (section 7.1): "For devices with a single supply, 0.1uf is recommended" (unit as printed, 0.1 uF is meant);
  "The bypass capacitor should be installed as close to the power pin as possible for best results."
"""
