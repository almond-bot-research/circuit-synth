"""Texas Instruments TCA9546A (4-channel I2C switch with reset): pin data.

Source: Texas Instruments SCPS205B - April 2014 - Revised November 2019 (TCA9546A). Pin names and numbers are
those of the data sheet's pin functions table (D and PW packages, 16 pins).
"""

from ..base import ANALOG, GND, IN, IO_OD, POWER_IN, PinSpec

DOC = "Texas Instruments SCPS205B (TCA9546A), rev B (November 2019)"

# Section 6.5 (electrical characteristics, over the recommended operating free-air temperature range).
R_ON_MAX = (
    70.0  # ohms, VCC 1.65 V to 1.95 V, VO 0.4 V, 10 mA (25 typ); 20 at 3 V to 3.6 V
)
C_UPSTREAM_MAX = 19e-12  # F, Cio(OFF) of SCL, SDA (15 typ)
C_CHANNEL_MAX = 8e-12  # F, Cio(OFF) of SCn, SDn (6 typ)
V_PASS_1V8 = (0.5, 0.8, 1.1)  # V, VCC 1.65 V to 1.95 V, 100 uA out of the switch

PINS = (
    PinSpec(
        "VCC",
        POWER_IN,
        op_min=1.65,
        op_max=5.5,
        abs_max=7.0,
        abs_min=-0.5,
        note="pin 16 (PW). abs max -0.5..7 V (section 6.1). Operating 1.65..5.5 V (section 6.3). Power-on reset "
        "released at 1.2 V typ, 1.5 V max rising (section 6.5)",
    ),
    PinSpec("GND", GND, note="pin 8 (PW)"),
    PinSpec(
        "A[0-2]",
        IN,
        supply="VCC",
        abs_max=7.0,
        abs_min=-0.5,
        vih="0.7*VCC",
        vil="0.3*VCC",
        cin=6e-12,
        note='pins 1, 2, 13 (PW), address inputs. "no internal pullup resistors are incorporated on the '
        'hardware-selectable address pins, and they must be pulled high or low" (section 8.6.1). abs max VI '
        "-0.5..7 V (section 6.1); recommended up to VCC + 0.5 V (section 6.3). Ci 6 pF max (section 6.5)",
    ),
    PinSpec(
        "RESET",
        IN,
        supply="VCC",
        abs_max=7.0,
        abs_min=-0.5,
        vih="0.7*VCC",
        vil="0.3*VCC",
        cin=5.5e-12,
        note='pin 3 (PW), active low. "The RESET input must be connected to VCC through a pull-up resistor" '
        "(section 8.4.1). abs max VI -0.5..7 V (section 6.1); recommended up to VCC + 0.5 V (section 6.3)",
    ),
    PinSpec(
        "SCL",
        IN,
        supply="VCC",
        abs_max=7.0,
        abs_min=-0.5,
        vih="0.7*VCC",
        vil="0.3*VCC",
        cin=C_UPSTREAM_MAX,
        note="pin 14 (PW). abs max VI -0.5..7 V (section 6.1); VIH 0.7 x VCC to 6 V, VIL up to 0.3 x VCC "
        "(section 6.3). Cio(OFF) 19 pF max. Leakage 1 uA max, given for VCC 1.65 V to 5.5 V only (section 6.5): "
        "no figure with VCC at 0 V, so tolerant_off is not claimed",
    ),
    PinSpec(
        "SDA",
        IO_OD,
        supply="VCC",
        abs_max=7.0,
        abs_min=-0.5,
        vih="0.7*VCC",
        vil="0.3*VCC",
        vol=0.4,
        iol=3e-3,
        cin=C_UPSTREAM_MAX,
        note="pin 15 (PW). abs max VI -0.5..7 V (section 6.1); VIH 0.7 x VCC to 6 V, VIL up to 0.3 x VCC "
        "(section 6.3). IOL 3 mA min at VOL 0.4 V, 6 mA min at 0.6 V. Cio(OFF) 19 pF max. Leakage 1 uA max, given "
        "for VCC 1.65 V to 5.5 V only (section 6.5)",
    ),
    PinSpec(
        "S[CD][0-3]",
        ANALOG,
        supply="VCC",
        abs_max=7.0,
        abs_min=-0.5,
        cin=C_CHANNEL_MAX,
        note="pins 4, 5, 6, 7, 9, 10, 11, 12 (PW), channel 0 to 3 data and clock. abs max VI -0.5..7 V "
        "(section 6.1). Cio(OFF) 8 pF max. Leakage 1 uA max, given for VCC 1.65 V to 5.5 V only (section 6.5)",
    ),
)
