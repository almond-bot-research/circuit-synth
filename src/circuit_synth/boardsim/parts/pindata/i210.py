"""Intel I210-AT (Ethernet Controller I210, 64-pin 9 x 9 QFN): pin data.

Source: Intel Ethernet Controller I210 Datasheet, Order No. 333016-011, Revision 3.7, January 2021.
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

DOC = "Intel 333016-011 (Ethernet Controller I210 Datasheet), rev 3.7"

PINS = (
    # ---- supplies (Table 2-10, section 11.3.1, section 12.7) ------------------------------------
    PinSpec(
        "VDD3p3",
        POWER_IN,
        op_min=2.97,
        op_max=3.465,
        abs_max=4.0,
        abs_min=-0.5,
        decap=15e-6,
        decap_rail=True,
        note='3.3 V supply for I/O, pins 10, 27, 41, 51, 64; pin 51 = "In BASE-T, 3.3V analog power supply to '
        'GPHY" (Table 2-10). abs max VCC3P3 "Vss - 0.5" .. 4.0 V (Table 11-1). Operational range '
        '2.97..3.465 V, ripple 70 mV p-p max, rise time 0.1..50 ms (section 11.3.1). decap = "Decoupling '
        'Capacitance" 15 uF MIN for the whole rail, ESR 50 mohm max (section 11.3.1; the unit is printed '
        '"MOhm"); Figure 12-22 draws 15 uF plus "One decoupling capacitor per VDD pin (distributed)", '
        "value of the per-pin capacitor not stated. Source of the internal switched-capacitor regulator",
    ),
    PinSpec(
        "VDD1p5",
        POWER_IN,
        op_min=1.425,
        op_max=1.575,
        decap=15e-6,
        decap_rail=True,
        note='1.5 V supply, pins 47 and 56: "Pin 47: 1.5V power supply to the crystal oscillator and bandgap. '
        'Pin 56: In BASE-T, 1.5V analog power supply to GPHY" (Table 2-10). Operational range 1.425..1.575 V, '
        "ripple 40 mV p-p max (section 11.3.1). abs max: not stated (Table 11-1 only lists the 3.3 V supply "
        "and 3.3 V I/Os). decap = 15 uF MIN for the rail, ESR 50 mohm max (section 11.3.1). Fed from "
        "VDD1p5_OUT (Figure 12-22 option A) or an external regulator (option B)",
    ),
    PinSpec(
        "VDD0p9",
        POWER_IN,
        op_min=0.855,
        op_max=0.945,
        decap=15e-6,
        decap_rail=True,
        note='"0.9V digital power supply", pins 11, 32, 42, 59 (Table 2-10). Operational range 0.855..0.945 V, '
        "ripple 40 mV p-p max (section 11.3.1). abs max: not stated. decap = 15 uF MIN for the rail "
        "(section 11.3.1). Fed from VDD0p9_OUT (Figure 12-22 option A) or an external regulator (option B)",
    ),
    PinSpec(
        "VDD1p5_OUT",
        POWER_OUT,
        supply="VDD3p3",
        decap=20e-6,
        decap_rail=True,
        note='pin 39, "1.5V power supply output of the switching cap regulator" (Table 2-10). SVR: input '
        '2.97/3.3/3.465 V, output 1.5 V, accuracy 5 % typ "Not including line and load regulation errors", '
        'load current 0..175 mA, startup 4/5/6 ms, "Load Capacitor" 20 uF typ "Ceramic bulk capacitors" '
        "(section 11.6.6) = decap; Figure 12-22 draws 15 uF. Optional (may be left open) with external "
        "regulators (Figure 12-22 option B). abs max: not stated",
    ),
    PinSpec(
        "VDD0p9_OUT",
        POWER_OUT,
        supply="VDD3p3",
        decap=20e-6,
        decap_rail=True,
        note='pin 38, "0.9V power supply output of the switching cap regulator" (Table 2-10). SVR data as '
        "VDD1p5_OUT: 0.9 V, 5 % typ accuracy, 0..175 mA, load capacitor 20 uF typ (section 11.6.6); "
        "Figure 12-22 draws 15 uF. abs max: not stated",
    ),
    PinSpec(
        "CTOP",
        ANALOG,
        supply="VDD3p3",
        note='pin 40, "Capacitor top connection" of the switched-capacitor regulator. "These pins must be '
        'connected together by a 39 nF capacitor (refer to capacitor part # GRM155R61A393KA01)" (Table 2-9 '
        'note); "Flying Capacitor" 39 nF typ "Located close to package related pins" (section 11.6.6); '
        'Figure 12-22: 0.039 uF, "Keep close to I210. Use short wide traces." abs max: not stated',
    ),
    PinSpec(
        "CBOT",
        ANALOG,
        supply="VDD3p3",
        note='pin 37, "Capacitor bottom connection" of the switched-capacitor regulator; see CTOP',
    ),
    PinSpec(
        "EP",
        GND,
        note='"The e-Pad metal connection on the bottom of the package. Should be connected to '
        'ground." (Table 2-10)',
    ),
    PinSpec(
        "NC",
        NC,
        note="pin 22, named NC on the symbol and to be left open in a normal design, but it is NOT unconnected "
        'inside the part: "Optional pin used to connect an external power supply to the PCIe block in order '
        'to replace the internal LDO." (Table 2-8, type "Voltage", input). Voltage, current and decoupling '
        "for that option are not stated",
    ),
    # ---- PCIe (Table 2-2) -----------------------------------------------------------------------
    PinSpec(
        r"PECLK[pn]",
        ANALOG,
        note='A-in, "PCIe Differential Reference Clock In ... 100 MHz differential clock input" (Table 2-2); '
        '"The frequency tolerance for the PCIe reference clock is +/- 300 ppm." (section 12.1.2). Input '
        "levels / AC-coupling of the clock: not stated in the sections read. abs max: not stated",
    ),
    PinSpec(
        r"PE_T[pn]",
        ANALOG,
        note='A-out, PCIe serial data output, 2.5 Gb/s (Table 2-2). "The lane is AC-coupled between its '
        "corresponding transmitter and receiver. The AC-coupling capacitor is located on the board close to "
        "transmitter side. Each end of the link is terminated on the die into nominal 100 ohm differential "
        'DC impedance. Board termination is not required." (section 12.1.1). Capacitor value not stated '
        "there. abs max: not stated",
    ),
    PinSpec(
        r"PE_R[pn]",
        ANALOG,
        note="A-in, PCIe serial data input, 2.5 Gb/s (Table 2-2); AC-coupled at the far-end transmitter, "
        "terminated on die (section 12.1.1). abs max: not stated",
    ),
    PinSpec(
        "PE_WAKE_N",
        IO_OD,
        supply="VDD3p3",
        abs_max=4.0,
        abs_min=-0.5,
        vih=2.0,
        vil=0.7,
        vol=0.4,
        iol=6e-3,
        tolerant_off=True,
        cin=5e-12,
        note='"Wake. The I210 drives this signal to zero when it detects a wake-up event"; in OBFF mode it is '
        "also an input (Table 2-2 lists it T/s, bi-dir; Table 11-6 lists it as an open-drain pad). No "
        "internal pull in any state, external pull-up required (Table 2-1). Open drain: Vih 2.0 V min "
        '(5.5 V max), Vil 0.7 V max, Vol 0.4 V max, "VOL max=0.4V at 6 mA, VOL max=0.2V at 0.1 mA" '
        "(note 4; the Iol row says 16 mA min at Vol = 0.4 V), Cin 5 pF max, leakage +/-10 uA with "
        '"VCC3P3 off or floating", "Device meets this whether powered or not" (Table 11-6). abs max '
        '4.0 V for "3.3V Compatible I/Os" (Table 11-1), which conflicts with the 5.5 V Vih max',
    ),
    PinSpec(
        "PE_RST_N",
        IN,
        supply="VDD3p3",
        abs_max=4.0,
        abs_min=-0.5,
        vih="0.7*VDD3p3",
        vil="0.3*VDD3p3",
        cin=5e-12,
        note='"Power and Clock Good Indication" (Table 2-2). No internal pull; external "10 Kohm to 100 Kohm '
        'pull up can be used" (Table 2-1 note 3). VIH 0.7 x VCC3P3 min (max VCC3P3 + 0.4), VIL 0.3 x VCC3P3 '
        "max (min -0.4), input current +/-10 uA, hysteresis 150 mV min, Cin 5 pF max (Table 11-4, note 1 "
        "names this pin). abs max Vss - 0.5 .. 4.0 V (Table 11-1). Tm-per: 3.3 V supply to PE_RST_N "
        "de-assertion 100 ms min (Table 11-2)",
    ),
    # ---- NVM / flash (Table 2-3) ----------------------------------------------------------------
    PinSpec(
        "NVM_SI",
        IO,
        supply="VDD3p3",
        abs_max=4.0,
        abs_min=-0.5,
        vih="0.7*VDD3p3",
        vil="0.3*VDD3p3",
        voh=2.4,
        vol=0.4,
        iol=6e-3,
        cin=5e-12,
        note='"Serial Data Output. Connect this lead to the input of the Flash." (Table 2-3, T/s). Also the '
        'SECURITY_EN strap, latched at LAN_PWR_GOOD: 1 = flash security enabled, "Flash security is '
        'disabled when the pin is pulled low" (Table 2-11). Internal pull-up: Table 2-11 says "PU (until '
        'LPG)", Table 2-1 says none at power-up / active and a pull-up only in the disable state, external '
        '"PD/PU" (the two tables disagree; `pull` left empty). VOH 2.4 V min at -6 mA, VOL 0.4 V max at '
        "6 mA (Table 11-4 notes 3, 4). VIH/VIL are the Table 11-4 digital I/O values; note 1 of that table "
        "does not name NVM_SI, so the strap threshold is not stated explicitly",
    ),
    PinSpec(
        "NVM_SO",
        IN,
        supply="VDD3p3",
        abs_max=4.0,
        abs_min=-0.5,
        pull="up:30k",
        cin=5e-12,
        note='"Serial Data Input. Connect to the output of the Flash." (Table 2-3). Internal pull-up in all '
        'three states, no external resistor needed (Table 2-1). Pull value: "the internal Pull-Up/'
        'Pull-Down (PU/PD) resistor values are 30 K +/- 50%" (section 2.2), but Table 11-4 gives the '
        "internal pull-up as 40..150 kohm; 30k is the section 2.2 nominal. VIH/VIL: not stated for this "
        "pin (Table 11-4 note 1 does not list it)",
    ),
    PinSpec(
        "NVM_SK",
        OUT,
        supply="VDD3p3",
        abs_max=4.0,
        abs_min=-0.5,
        voh=2.4,
        vol=0.4,
        iol=6e-3,
        note='"Non-Volatile Memory Serial Clock" (Table 2-3). Internal pull-up at power-up and in the disable '
        "state, not when active (Table 2-1). VOH 2.4 V min at -6 mA, VOL 0.4 V max at 6 mA (Table 11-4 notes "
        "3, 4). fSCK 3.125 MHz typ after power-on, 12.5 MHz or more after NVM load (Table 11-11)",
    ),
    PinSpec(
        "NVM_CS_N",
        OUT,
        supply="VDD3p3",
        abs_max=4.0,
        abs_min=-0.5,
        voh=2.4,
        vol=0.4,
        iol=6e-3,
        note='"Non-Volatile Memory Chip Select Output" (Table 2-3). Internal pull-up at power-up and in the '
        "disable state, not when active (Table 2-1). VOH/VOL as NVM_SK (Table 11-4 notes 3, 4)",
    ),
    # ---- SMBus (Table 2-4) ----------------------------------------------------------------------
    PinSpec(
        r"SMB_(CLK|DAT)",
        IO_OD,
        supply="VDD3p3",
        abs_max=4.0,
        abs_min=-0.5,
        vih=2.0,
        vil=0.7,
        vol=0.4,
        iol=6e-3,
        tolerant_off=True,
        cin=5e-12,
        note='SMBus clock / data, "T/s, o/d" (Table 2-4; the data pin is named SMB_DATA there). No internal '
        'pull; external pull-up: "If the SMBus is disconnected, an external pull-up should be used for '
        'these pins, unless it is guaranteed that manageability is disabled" (Table 2-4 note, Table 2-1). '
        "Levels and off-state leakage as PE_WAKE_N (Table 11-6)",
    ),
    PinSpec(
        "SMB_ALRT_N",
        OD,
        supply="VDD3p3",
        abs_max=4.0,
        abs_min=-0.5,
        vol=0.4,
        iol=6e-3,
        tolerant_off=True,
        cin=5e-12,
        note='"SMBus Alert. Acts as an interrupt pin of a slave device on the SMBus in pass-through mode." '
        "(Table 2-4, T/s o/d, output). External pull-up as SMB_CLK. Levels: Table 11-6",
    ),
    # ---- NC-SI (Table 2-5, Table 11-7) ----------------------------------------------------------
    PinSpec(
        r"NC_SI_(CLK_IN|TX_EN|TXD[01])",
        IN,
        supply="VDD3p3",
        abs_max=3.765,
        vih="0.7*VDD3p3",
        vil="0.3*VDD3p3",
        cin=5e-12,
        note="NC-SI inputs (Table 2-5). HiZ, no internal pull in any state; external: NCSI_CLK_IN pull-down, "
        'NCSI_TX_EN pull-down, NCSI_TXD[1:0] pull-up (Table 2-1). NC-SI pads: "Vabs Signal Voltage Range" '
        "-0.3..3.765 V (used as abs max; Table 11-1 says 4.0 V for 3.3 V I/Os), VIH 0.7 x VCC3P3 min, VIL "
        "0.3 x VCC3P3 max, hysteresis 100 mV min, Cin 5 pF max (Table 11-7)",
    ),
    PinSpec(
        "NC_SI_ARB_IN",
        IN,
        supply="VDD3p3",
        abs_max=3.765,
        vih="0.7*VDD3p3",
        vil="0.3*VDD3p3",
        pull="up:30k",
        cin=5e-12,
        note="NC-SI hardware arbitration token input (Table 2-5, type NC-SI-in, Input; the description text of the "
        'table reads "token output pin" on this row and "token input pin" on the ARB_OUT row). No '
        'external resistor (Table 2-1); "If NC-SI hardware arbitration is disabled via the NC-SI ARB Enable '
        'Flash bit ..., NCSI_ARB_IN pin is pulled-up internally" (Table 2-1 note 5; the Flash bit default '
        "is 0b = not used, section 6.2.22). Pull value: 30 K +/- 50% nominal (section 2.2). Levels: "
        "Table 11-7",
    ),
    PinSpec(
        r"NC_SI_(CRS_DV|RXD[01])",
        OUT,
        supply="VDD3p3",
        abs_max=3.765,
        voh="VDD3p3-0.4",
        vol=0.4,
        iol=4e-3,
        note="NC-SI outputs (Table 2-5). HiZ at power-up, no internal pull; external: NCSI_CRS_DV pull-down, "
        "NCSI_RXD[1:0] pull-up (Table 2-1). VOH VCC3P3 - 0.4 V min at -4 mA, VOL 0.4 V max at 4 mA, Vabs "
        "-0.3..3.765 V (Table 11-7)",
    ),
    PinSpec(
        "NC_SI_ARB_OUT",
        OUT,
        supply="VDD3p3",
        abs_max=3.765,
        voh="VDD3p3-0.65",
        vol=0.4,
        iol=4e-3,
        note="NC-SI hardware arbitration token output (Table 2-5). No internal pull, no external resistor, "
        '"Stable high output" in the disable state (Table 2-1). VOH min = VCC3P3 - 0.65 V (Table 11-7 '
        "note 2), VOL 0.4 V max at 4 mA",
    ),
    # ---- JTAG (Table 2-5) -----------------------------------------------------------------------
    PinSpec(
        r"JTAG_(TDI|CLK|TMS)",
        IN,
        supply="VDD3p3",
        abs_max=4.0,
        abs_min=-0.5,
        vih="0.7*VDD3p3",
        vil="0.3*VDD3p3",
        cin=5e-12,
        note="JTAG inputs (Table 2-5). No internal pull in any state; external resistor required (Table 2-1: "
        '"Y"; note 6: "These pins can be pulled up or pulled down (design dependent) when no clock device '
        'is connected to it" for JTAG_CLK, JTAG_TDO, JTAG_TMS). Levels: Table 11-4 (note 1 names them)',
    ),
    PinSpec(
        "JTAG_TDO",
        OD,
        supply="VDD3p3",
        abs_max=4.0,
        abs_min=-0.5,
        vih="0.7*VDD3p3",
        vil="0.3*VDD3p3",
        vol=0.4,
        iol=6e-3,
        cin=5e-12,
        note='"JTAG TDO", type O/D in Table 2-5; Table 11-4 nevertheless gives it IOH = -6 mA (VOH 2.4 V min) '
        "and IOL = 6 mA (VOL 0.4 V max) like a push-pull pad, and lists it among the pins with input "
        "thresholds (the data sheet is not consistent). No internal pull; external pull-up or pull-down "
        "(Table 2-1, note 6)",
    ),
    # ---- LEDs (Table 2-6, Table 11-5) -----------------------------------------------------------
    PinSpec(
        r"LED[0-2]",
        OUT,
        supply="VDD3p3",
        abs_max=4.0,
        abs_min=-0.5,
        voh=2.4,
        vol=0.45,
        iol=20e-3,
        note='"Programmable LED number n" (Table 2-6): "three programmable high-current push-pull (default '
        'active low) outputs to directly drive LEDs" (section 12.5.6.14). VOH 2.4 V min at -20 mA, VOL '
        "0.45 V max at 20 mA (Table 11-5). Internal pull-up at power-up only, HiZ in the disable state "
        "(Table 2-1). Defaults (LEDCTL, section 8.2.8): LED0 LINK100#, LED1 LINK/ACTIVITY (blink), LED2 "
        "LINK1000#, all not inverted = active low",
    ),
    # ---- PHY (Table 2-7) ------------------------------------------------------------------------
    PinSpec(
        r"MDI_(PLUS|MINUS)\[[0-3]\]",
        ANALOG,
        note='media dependent interface, analog bi-directional (Table 2-7). "The I210 has built in termination '
        'resistors. As a result, external termination resistors should not be used." (section 2.3.6); '
        '"The I210 includes a voltage mode driver so it does not require an analog powered center tap" '
        "(section 12.5.6.9, wording shortened). abs max: not stated",
    ),
    PinSpec(
        "XTAL1",
        ANALOG,
        supply="VDD1p5",
        note='pin 46, crystal oscillator input (A-In), "can be driven by an external 25 MHz crystal or driven '
        'by an external MOS level 25 MHz oscillator" (Table 2-7); the oscillator runs from VDD1p5 pin 47 '
        "(Table 2-10). With an external oscillator (through the capacitive divider of Figure 11-9): VIH "
        "1.4 V min, 2.0 V max, 1.7 V target, VIL 200 mV max (Table 11-16). Pin capacitance and abs max: "
        "not stated",
    ),
    PinSpec(
        "XTAL2",
        ANALOG,
        supply="VDD1p5",
        note="pin 45, crystal oscillator output (A-Out) (Table 2-7). Pin capacitance and abs max: not stated",
    ),
    PinSpec(
        "RSET",
        ANALOG,
        note='"PHY Termination. This pin should be connected through a 4.99 K +/-1% resister to ground." '
        "(Table 2-7, type A / bias). abs max: not stated",
    ),
    # ---- miscellaneous (Table 2-8) --------------------------------------------------------------
    PinSpec(
        "DEV_OFF_N",
        IN,
        supply="VDD3p3",
        abs_max=4.0,
        abs_min=-0.5,
        vih="0.7*VDD3p3",
        vil="0.3*VDD3p3",
        pull="up:30k",
        cin=5e-12,
        note='"This is a 3.3V input signal. Asserting DEV_OFF_N puts the I210 in device disable mode. Note that '
        'this pin is asynchronous." (Table 2-8). Only acts when NVM bit 0x1E.15 (Device Off Enable) = 1 '
        '(Table 2-11); "During power-up, the DEV_OFF_N pin is ignored until the NVM is read" (section '
        '12.8). Internal pull-up: Table 2-1 shows it at power-up only (not active / disable), external "PU '
        'optional if NC-SI is not used"; section 12.8: "has an internal pull-up resistor, so that it can '
        'be left not connected". Pull value 30 K +/- 50% (section 2.2; Table 11-4: 40..150 kohm). '
        "Levels: Table 11-4 (note 1 names it)",
    ),
    PinSpec(
        r"SDP[023]",
        IO,
        supply="VDD3p3",
        abs_max=4.0,
        abs_min=-0.5,
        vih="0.7*VDD3p3",
        vil="0.3*VDD3p3",
        voh=2.4,
        vol=0.4,
        iol=6e-3,
        pull="up:30k",
        cin=5e-12,
        note="software defined pins, T/s (Table 2-8); inputs by default (SDPDIR NVM bits default 0). SDP3 = 1 is "
        "the AUX_PWR option 2 strap when nvm_alt_aux_pwr_en (0x29.13) = 1 (Table 2-11). Internal pull-up at "
        'power-up, when active "Until Flash auto-load done", and in the disable state; no external '
        "resistor (Table 2-1). VOH 2.4 V min at -6 mA, VOL 0.4 V max at 6 mA; VIH/VIL per note 1 "
        "(Table 11-4). Pull value 30 K +/- 50% (section 2.2; Table 11-4: 40..150 kohm)",
    ),
    PinSpec(
        r"SDP1\[PCIe_DIS\]",
        IO,
        supply="VDD3p3",
        abs_max=4.0,
        abs_min=-0.5,
        vih="0.7*VDD3p3",
        vil="0.3*VDD3p3",
        voh=2.4,
        vol=0.4,
        iol=6e-3,
        pull="up:30k",
        cin=5e-12,
        note="software defined pin 1 (Table 2-8). PCIE_DIS_N strap: SDP1 = 0 disables the PCIe function, only "
        'when NVM bit en_pin_pcie_func_dis (0x29.15) = 1; "Active low, valid on Flash load complete" '
        "(Table 2-11). Pulls and levels as the other SDP pins (Table 2-1, Table 11-4)",
    ),
    PinSpec(
        "LAN_PWR_GOOD",
        IN,
        supply="VDD3p3",
        abs_max=4.0,
        abs_min=-0.5,
        vih="0.7*VDD3p3",
        vil="0.3*VDD3p3",
        cin=5e-12,
        note='"LAN Power Good: A 3.3V input signal. A transition from low to high initializes the device into '
        "operation. If the internal Power-on-Reset (POR) circuit is used to trigger device power-up, this "
        'signal should be connected to VDDO." (Table 2-8). No internal pull, external connection required '
        "(Table 2-1). Levels: Table 11-4 (note 1 names it). External use: Tlpg 0 ms min, Tlpg-per 100 ms "
        "min, Tlpgw 1 ms min (Table 11-2)",
    ),
)

NOTES = """
I210-AT: 64-pin 9 x 9 QFN, copper (BASE-T) SKU. All references are to the Intel Ethernet Controller I210 Datasheet
rev 3.7 (January 2021, order number 333016-011) by section / table / figure number (the PDF page index differs from
the printed page number by a few pages, so no page numbers are given).
The data sheet calls the rails VCC3P3 / VCC1P5 / VCC0P9; the pins are VDD3p3 / VDD1p5 / VDD0p9.

ABSOLUTE MAXIMUM (Table 11-1) - only two electrical rows exist:
  "3.3V Compatible I/Os Voltage" Vi/Vo: Vss - 0.5 .. 4.0 V;  "3.3V DC Supply Voltage" VCC3P3: Vss - 0.5 .. 4.0 V.
  No absolute maximum is given for the 1.5 V and 0.9 V rails, the regulator pins, XTAL, RSET, MDI or the PCIe pins.
  Table 11-7 (NC-SI pads) adds "Vabs Signal Voltage Range" -0.3 .. 3.765 V.
  Table 11-6 (open-drain pads) gives Vih max 5.5 V, which is above the 4.0 V of Table 11-1 (unresolved conflict; the
  pin data use 4.0 V).

SUPPLY RAILS (section 11.3.1 "Power Supply Specification"; min / max)
  VCC3P3: 2.97 .. 3.465 V; rise time (10 % to 90 %) 0.1 .. 50 ms; monotonic (0 mV dip); slope 47.5 .. 27,720 V/s;
          ripple 70 mV p-p max; overshoot 100 mV max, settling 0.05 ms; decoupling capacitance 15 uF min; capacitance
          ESR 50 max (unit printed "MOhm", milliohm is obviously meant).
  VCC1P5: 1.425 .. 1.575 V; rise time 0.1 .. 85 ms; ripple 40 mV p-p max; overshoot 100 mV max; decoupling
          capacitance 15 uF min; ESR 50 mohm max.
  VCC0P9: 0.855 .. 0.945 V; rise time 0.1 .. 80 ms; ripple 40 mV p-p max; overshoot 100 mV max; decoupling
          capacitance 15 uF min; ESR 50 max (printed "MOhm").
  "Power supply voltage with ripple should not be below minimum power supply operating range."
  Table 11-4 rows: VCC3P3 2.97 .. 3.465 V "3.3V + 5%/3.3V -10%"; core supply 0.855 .. 0.945 V "0.9V +/- 5%".

REGULATOR OPTIONS (section 12.7, Figure 12-22 "Power Delivery Solutions")
  "The I210 requires three power rails: 3.3 Vdc, 1.5 Vdc, and 0.9 Vdc. Intel recommends that board designers use the
  integrated switching voltage regulators derived from a single 3.3 Vdc supply".
  Option A "Fully Integrated 0.9 Vdc and 1.5 Vdc Regulator" (printed "0.09 Vdc"): VDD1p5_OUT (39) -> VDD1p5 (47) with
  15 uF; VDD0p9_OUT (38) -> VDD0p9 (11, 32, 42, 59) with 15 uF; VDD3p3 (10, 27, 41, 64) from V3p3_LAN with 15 uF;
  0.039 uF between CTOP (40) and CBOT (37), "Keep close to I210. Use short wide traces."; "One decoupling capacitor
  per VDD pin (distributed)" (value not stated); "Use multiple vias to connect output to sub layer shape to feed VDD
  input."  The regulator is a switched-capacitor type: NO inductor.
  Option B "External 0.9 Vdc and 1.5 Vdc Regulator": external rails with 15 uF each; VDD1p5_OUT / VDD0p9_OUT marked
  "OPT"; the 0.039 uF capacitor between CTOP and CBOT is still drawn.
  Pins 51 (VDD3p3) and 56 (VDD1p5) are the BASE-T GPHY analog 3.3 V / 1.5 V supplies (Table 2-10, Table 12-22); the
  figure does not show them.
  SVR electrical data (section 11.6.6): input 2.97 / 3.3 / 3.465 V; outputs 0.9 V and 1.5 V; output voltage accuracy
  5 % typ "Not including line and load regulation errors"; load current 0 .. 175 mA "for each 0.9V and 1.5V rail";
  startup time 4 / 5 / 6 ms; load capacitor 20 uF typ "Ceramic bulk capacitors"; flying capacitor 39 nF typ "Located
  close to package related pins" (Table 2-9 note: part GRM155R61A393KA01).
  The data sheet therefore names 15 uF (minimum, section 11.3.1 and Figure 12-22) AND 20 uF (typical, section 11.6.6)
  for the regulator output capacitors.

POWER SEQUENCING (sections 11.3.1.1, 12.7.2; Table 11-2; Figure 11-1)
  "On power-on, after 3.3V reaches 90% of its final value, all voltage rails (1.5V and 0.9V) are allowed 20 ms
  maximum to reach their final operating values. However, to keep leakage current at a minimum, it is recommended
  to turn on power supplies almost simultaneously (with delay between supplies at most a few milliseconds)."
  "For power-down, it is recommended to turn off all power rails at the same time and let power supply voltage
  decay."
  Table 11-2 (min / max): T3_09 3.3 V stable to 0.9 V stable 13 / 20 ms; T3_15 3.3 V stable to 1.5 V stable 13 / 20
  ms; Tm-per 3.3 V supply to PE_RST_N de-assertion 100 ms min; Tlpg supplies stable to LAN_PWR_GOOD assertion 0 ms
  min; Tlpg-per LAN_PWR_GOOD assertion to PE_RST_N de-assertion 100 ms min; Tper-m PE_RST_N off before 3.3 V down
  0 ms min; Tlpgw LAN_PWR_GOOD de-assertion time 1 ms min ("relevant only if external LAN_PWR_GOOD used").
  Figure 11-1: internal power-on reset "Typ 6.5 ms; Max 7.5 ms".
  Section 12.7.2: "1. Power up the 3.3 Vdc rail. 2. Power up the 1.5 Vdc next. 3. Power up the 0.9 Vdc rail last.
  For power down, there is no requirement".  External regulators: "1.5 Vdc must not exceed 3.3 Vdc by more than 0.3
  Vdc. 0.9 Vdc must not exceed 1.5 Vdc by more than 0.3 Vdc. 0.9 Vdc must not exceed 3.3 Vdc by more than 0.3 Vdc."
  Internal SVR: "The I210 controls the power-up sequence internally and automatically ... 3.3 Vdc must be the source
  for the internal LVR."
  Power-on reset thresholds (Table 11-3, min / typ / max): 3.3 V 0.96 / 1.2 / 1.44 V; 0.9 V 0.52 / 0.66 / 0.8 V;
  1.5 V 0.88 / 1.1 / 1.32 V.  "The POR circuit only generates a reset during the power up but does not monitor the
  power levels after power is stable."

LAN_PWR_GOOD (Table 2-8, section 11.6.2.1.1): "The I210 uses an internal power on detection circuit in order to
  generate the LAN_PWR_GOOD signal. Reset can also be implemented when the external power on detection circuit ...
  asserts the LAN_PWR_GOOD signal".  With the internal POR "this signal should be connected to VDDO" (= 3.3 V).

STRAPS (Table 2-11 "Strapping Options"; columns read from the rendered page)
  Function            Latch event    Pin state       NVM condition                                  Comment
  DEV_OFF_N           N/A            DEV_OFF_N = 0   0x1E.15 Device Off Enable = 1                  "Device off mode when the pin is pulled low."
  AUX_PWR (option 1)  N/A            DEV_OFF_N = 1   Device Off Enable = 0, nvm_aux_pwr_en          "AUX power mode when the pin is pulled high."
                                                     (0x29.10) = 1
  AUX_PWR (option 2)  N/A            SDP3 = 1        Device Off Enable = 0, nvm_aux_pwr_en = 0,     "AUX power mode when the pin is pulled high."
                                                     nvm_alt_aux_pwr_en (0x29.13) = 1
  SECURITY_EN         LAN_PWR_GOOD   NVM_SI = 1      -            internal "PU (until LPG)"         "Flash security is disabled when the pin is pulled low."
  PCIE_DIS_N          N/A            SDP1 = 0        en_pin_pcie_func_dis (0x29.15) = 1             "Active low, valid on Flash load complete. Strap logic that
                                                                                                    requires a dedicated SDP."
  Note under the table: "nvm_aux_pwr_en and nvm_alt_aux_pwr_en bits are read as 0b from NVM, AUX_PWR mode is enabled."
  (The NVM_SK column of the table carries no strap.)
  There is NO strap pin for "flash present" and NO LAN-disable strap other than DEV_OFF_N / PCIE_DIS_N, and both of
  those only work after the corresponding NVM (flash or iNVM) bit has been set; the hardware defaults are 0
  (Device Off Enable 0b, en_pin_pcie_func_dis 0b, SDPDIR[3:0] 0b = inputs).
  JTAG pins are not straps; they need a defined level (Table 2-1).

FLASH-LESS / iNVM (sections 1.4.4, 3.3.1.2, 3.4)
  "The I210 can operate with no Flash attached (Flash-less mode). The I210 incorporates an on-die internal NVM (iNVM)
  memory (size 2 Kb) ... iNVM is similar to One Time Programmable (OTP) memory except that it allows for a limited
  number of modifications".  "The I210 supports detection of Flash existence following power-up"; non-secure mode is
  entered when "No Flash device is detected", ... or "The SECURITY_ENABLE strap is off"; "In cases of an invalid NVM
  Validity field contents, or no Flash detection, auto-load from Flash by hardware or firmware after power-up or
  reset is not performed."  The iNVM lock-out "is active as long as the SECURITY-EN strapping option is enabled";
  "By disabling the SECURITY_EN strapping option, the iNVM lines left blank become writable again".
  "Flash-less I210 operation is supported (with no support for manageability related functionalities)."
  Pin states without a flash (Table 2-1): NVM_SO has an internal pull-up in every state; NVM_SK / NVM_CS_N are
  outputs with pull-ups at power-up; NVM_SI needs the external pull-down or pull-up that selects SECURITY_EN.
  Flash parts (section 11.8, 11.8.1): "Minimum Flash size required is 8 Mb or 16 Mb"; the "Supported Flash Parts"
  list has "Adesto Validated: DS-AT25SF081, DS-AT25SF321" (and Atmel AT25DF041A / AT25DF081A / AT25DF321A); the
  16 Mbit AT25SF161B is not in the list.  NVM_SK: 3.125 MHz typ after power-on, 12.5 MHz with flash word 0x11
  loaded, 62.5 MHz with the LAN PLL operational, depending on the flash speed fields (Table 11-11).

INTERNAL PULLS (section 2.2, Table 2-1; PU in the states power-up / active / disable; external resistor)
  "the internal Pull-Up/Pull-Down (PU/PD) resistor values are 30 K +/- 50%"; Table 11-4: "PU Internal Pull Up"
  40 kohm min, 150 kohm max (the two statements do not agree).
  LAN_PWR_GOOD N/N/N, ext Y.  PE_WAKE_N N/N/N, ext Y.  PE_RST_N N/N/N, ext PU ("10 Kohm to 100 Kohm pull up can be
  used").  NVM_SI N/N/Y, ext PD/PU ("When pulled up, Flash security features are enabled").  NVM_SO Y/Y/Y, ext N.
  NVM_SK Y/N/Y, ext N.  NVM_CS_N Y/N/Y, ext N.  SMBD, SMBCLK, SMBALRT_N N/N/N, ext Y.  NCSI_CLK_IN N (HiZ), ext PD.
  NCSI_CRS_DV N (HiZ), ext PD.  NCSI_RXD[1:0] N (HiZ), ext PU.  NCSI_TX_EN N (HiZ), ext PD.  NCSI_TXD[1:0] N (HiZ),
  ext PU.  NCSI_ARB_OUT N, ext N ("Stable high output" in disable).  NCSI_ARB_IN N (HiZ), ext N (pulled up internally
  when NC-SI hardware arbitration is disabled).  SDP0..SDP3 Y/Y ("Until Flash auto-load done")/Y ("Might keep state
  by Flash control"), ext N.  DEV_OFF_N Y/N/N, ext "PU optional if NC-SI is not used."  LED0..LED2 Y/N/N (HiZ in
  disable).  JTAG_CLK, JTAG_TDI, JTAG_TDO, JTAG_TMS N/N/N, ext Y ("can be pulled up or pulled down").

DIGITAL LEVELS
  Table 11-4 (digital I/O): VOH 2.4 V min at IOH = -8 mA (VCC3P3 - 0.2 V at -100 uA); VOL 0.4 V max at 8 mA (0.2 V at
  100 uA); VIH 0.7 x VCC3P3 min, VCC3P3 + 0.4 max; VIL -0.4 min, 0.3 x VCC3P3 max; input current +/-10 uA; hysteresis
  150 mV min; Cin 5 pF max.  Note 1 (VIH/VIL): "Applies to PE_RST_N, LAN_PWR_GOOD, DEV_OFF_N, JTAG_CLK, JTAG_TDI,
  JTAG_TDO, JTAG_TMS, SDP0, SDP1, SDP2, and SDP3."  Notes 3, 4: "JTAG_TDO, NVM_CS_N, NVM_SI, NVM_SK, SDP[0], SDP[1],
  SDP[2], SDP[3], SFP_I2C_DATA - IOH = -6 mA" / "IOL = 6 mA".
  Table 11-5 (LED): VOH 2.4 V min at -20 mA; VOL 0.45 V max at 20 mA; input current +/-20 uA.
  Table 11-6 (open drain: "SMB_DAT, SMB_CLK, SMB_ALRT_N, PE_WAKE_N and VR_EN pads"): Vih 2.0 min / 5.5 max; Vil 0.7
  max; leakage +/-10 uA (0 < Vin < VCC3P3); Vol 0.4 V max "@ Ipullup"; Iol 16 mA min at Vol = 0.4 V; Cin 5 pF max;
  Ioffsmb +/-10 uA "VCC3P3 off or floating"; "Device meets this whether powered or not."; "OD no high output drive.
  VOL max=0.4V at 6 mA, VOL max=0.2V at 0.1 mA."  (16 mA and 6 mA are both printed; the pin data use 6 mA.)
  Table 11-7 (NC-SI): VOH VCC3P3 - 0.4 V min at -4 mA (NC_SI_ARB_OUT: VCC3P3 - 0.65 V); VOL 0.4 V max at 4 mA; VIH
  0.7 x VCC3P3 min; VIL 0.3 x VCC3P3 max; hysteresis 100 mV min; input current 20 uA max; Cin 5 pF max.

RSET (Table 2-7): "This pin should be connected through a 4.99 K +/-1% resister to ground."

CRYSTAL (Table 11-15, sections 12.3.1.x)
  Frequency 25.000 MHz at 25 degC; vibration mode fundamental; cut AT; parallel; frequency tolerance at 25 degC
  +/-30 ppm; temperature tolerance +/-30 ppm; ESR 50 ohm maximum at 25 MHz; shunt capacitance Co 6 pF maximum; load
  capacitance 16 to 18 pF; max drive level 0.5 mW; aging +/-5 ppm/year; external capacitors C1, C2 27 pF.
  Section 12.3.1.6: CL = (C1 x C2) / (C1 + C2) + Cstray; "total Cstray is typically 3 pF to 7 pF"; "C1 = C2 = 2 *
  [Cload - Cstray]"; example Cstray 4.0 pF, Cload 18 pF -> 28 pF -> "use 27 pF capacitors"; "Intel recommends COG or
  NPO capacitors with a tolerance of +/-5%".
  Section 12.3.1.9: "Intel Ethernet controllers drive crystals to a level less than the suggested 0.3 mW value."
  XTAL1 / XTAL2 pin capacitance: NOT stated (it is inside the 3..7 pF "Cstray").
  External oscillator (section 11.6.5.2, Figure 11-9, Tables 11-16, 11-17): 2.5 V or 3.3 V oscillator through C1 =
  100 pF or 51 pF in series and C2 = 47 pF to ground at XTAL1; XTAL1 VIH 1.4 V min, 2.0 V max, 1.7 V target, VIL
  200 mV max; 25.0 MHz +/-50 ppm; jitter 1.5 ps RMS max (12 kHz .. 20 MHz).

LEDS (Table 2-6, Table 11-5, sections 7.5, 8.2.8, 12.5.6.14)
  "three programmable high-current push-pull (default active low) outputs to directly drive LEDs".
  "LED outputs are assumed to normally be connected to the negative side (cathode) of an external LED."
  LEDCTL defaults: LED0_MODE 0110b "selects the LINK100# indication"; LED1_MODE 0100b "LINK/ACTIVITY" with
  LED1_BLINK = 1; LED2_MODE 0111b "LINK1000#"; LEDx_IVRT 0b = "Do not invert LED source (LED active low)"; "In mode
  0100b (link/activity) this field must be 0."  Drive: 20 mA at VOL 0.45 V max / VOH 2.4 V min.

SDP PINS (Table 2-8, Table 2-1): four T/s pins, inputs with internal pull-ups by default; SDP1 doubles as the
  PCIE_DIS_N strap and SDP3 as the AUX_PWR option 2 strap, both only when enabled in the NVM.

PE_WAKE_N (Table 2-2, Table 2-1, Table 11-6): open drain, driven low on a wake event when PME_en or APME is set; no
  internal pull-up, external pull-up required; leakage specified with VCC3P3 off.

PCIe CLOCK AND LANES (sections 12.1.1, 12.1.2): PECLKp/n 100 MHz differential, +/-300 ppm; lanes AC-coupled at the
  transmitter, 100 ohm differential termination on die, "Board termination is not required."  AC-coupling capacitor
  value and reference-clock levels were not found in the sections read (the data sheet refers to the PCI Express
  Base / CEM specifications).

DEV_OFF_N (Table 2-8, section 12.8): "The DEV_OFF_N pin has an internal pull-up resistor, so that it can be left not
  connected to enable device operation."  "The DEV_OFF_N pin should maintain its state during system reset and system
  sleep states."
"""
