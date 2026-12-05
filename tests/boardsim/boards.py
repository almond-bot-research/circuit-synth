"""Small boards for the model tests: blocks of a real design's netlist, as tables.

Each list is one block as a schematic generator wrote it (references, value
texts, part numbers, pin names), so the models are tested on the netlist
they will meet: a controller with its FETs, dividers and capacitors.
"""

from __future__ import annotations

from . import helpers as h

# fmt: off

# LM74800-Q1 with two back-to-back FETs: ideal diode (Q1) and soft-start / over-voltage switch (Q2); two capacitors on its output
INPUT_PROTECTION = [
    h.part("C1", "100nF ±10% 50V X7R", "input_protection.c_in", {"2": "GND", "1": "VIN"}, mpn="CC0603KRX7R9BB104"),
    h.part("C2", "100nF ±10% 50V X7R", "input_protection.c_vs", {"1": "/input_protection/MID", "2": "GND"}, mpn="CC0603KRX7R9BB104"),
    h.part("C3", "1µF ±10% 25V X7R", "input_protection.c_vcap", {"2": "/input_protection/MID", "1": "/input_protection/VCAP"}, mpn="CGA3E1X7R1E105K080AC"),
    h.part("C4", "100nF ±10% 50V X7R", "input_protection.c_ov", {"1": "/input_protection/OV", "2": "GND"}, mpn="CC0603KRX7R9BB104"),
    h.part("C5", "470nF ±10% 100V X7R", "input_protection.c_gate", {"1": "/input_protection/GATE_SLEW", "2": "GND"}, mpn="C1206C474K1RACTU"),
    h.part("D1", "SMCJ30CA", "input_protection.tvs_in", {"2": ("A", "GND"), "1": ("K", "VIN")}, mpn="SMCJ30CA"),
    h.part("D2", "BZT52C12", "input_protection.d_gate", {"1": ("K", "/input_protection/HGATE"), "2": ("A", "VIN_PROT")}, mpn="BZT52C12Q-13-F"),
    h.part("Q1", "BSC028N06NS", "input_protection.fet_a", {"4": ("G", "/input_protection/DGATE"), "5": ("D", "/input_protection/MID"), "6": ("D", "/input_protection/MID"), "7": ("D", "/input_protection/MID"), "8": ("D", "/input_protection/MID"), "9": ("D", "/input_protection/MID"), "1": ("S", "VIN"), "2": ("S", "VIN"), "3": ("S", "VIN")}, mpn="BSC028N06NSATMA1"),
    h.part("Q2", "BSC028N06NS", "input_protection.fet_b", {"4": ("G", "/input_protection/HGATE"), "5": ("D", "/input_protection/MID"), "6": ("D", "/input_protection/MID"), "7": ("D", "/input_protection/MID"), "8": ("D", "/input_protection/MID"), "9": ("D", "/input_protection/MID"), "1": ("S", "VIN_PROT"), "2": ("S", "VIN_PROT"), "3": ("S", "VIN_PROT")}, mpn="BSC028N06NSATMA1"),
    h.part("R1", "100kΩ ±1% 100mW", "input_protection.r_ov_top", {"2": "/input_protection/OV", "1": "/input_protection/OV_TOP"}, mpn="RMCF0603FT100K"),
    h.part("R2", "3.92kΩ ±1% 100mW", "input_protection.r_ov_bottom", {"1": "/input_protection/OV", "2": "GND"}, mpn="RC0603FR-073K92L"),
    h.part("R3", "10kΩ ±1% 100mW", "input_protection.r_gate", {"2": "/input_protection/GATE_SLEW", "1": "/input_protection/HGATE"}, mpn="ERJ-3EKF1002V"),
    h.part("U1", "LM74800-Q1", "input_protection.ctrl", {"1": ("DGATE", "/input_protection/DGATE"), "8": ("HGATE", "/input_protection/HGATE"), "10": ("VS", "/input_protection/MID"), "12": ("C", "/input_protection/MID"), "6": ("EN/UVLO", "/input_protection/MID"), "5": ("OV", "/input_protection/OV"), "4": ("SW", "/input_protection/OV_TOP"), "11": ("CAP", "/input_protection/VCAP"), "7": ("GND", "GND"), "2": ("A", "VIN"), "3": ("VSNS", "VIN"), "9": ("OUT", "VIN_PROT"), "13": ("RTN", "NC_U1-RTN-Pad13")}, mpn="LM74800QDRRRQ1"),
    h.part("C34", "220µF 50V", "buck_12v.c_in_bulk_1", {"2": "GND", "1": "VIN_PROT"}, mpn="EEE-FK1H221P"),
    h.part("C22", "10µF 50V X7R", "buck_12v.c_in_a_1", {"2": "GND", "1": "VIN_PROT"}, mpn="CL32B106KBJNNNE"),
]

# TPS3840DL30 (open drain, 3.0 V) with a 1 uF delay capacitor, and the flip-flop its reset presets
SUPERVISOR = [
    h.part("U8", "TPS3840DL30", "power_control.sup_aon", {"1": ("~{RESET}", "AON_RST_N"), "5": ("CT", "CT"), "4": ("~{MR}/NC", "MR"), "3": ("GND", "GND"), "2": ("VDD", "V3V3_AON")}, mpn="TPS3840DL30DBVR"),
    h.part("C86", "1µF ±10% 25V X7R", "power_control.c_ct_aon_1", {"1": "CT", "2": "GND"}, mpn="CGA3E1X7R1E105K080AC"),
    h.part("R29", "10kΩ ±1% 100mW", "power_control.r_aon_rst_pu", {"1": "AON_RST_N", "2": "V3V3_AON"}, mpn="ERJ-3EKF1002V"),
    h.part("U9", "SN74LVC1G74", "power_control.latch", {"7": ("~{PRE}", "AON_RST_N"), "1": ("CLK", "CLK"), "3": ("~{Q}", "HALT"), "5": ("Q", "RUN"), "2": ("D", "GND"), "4": ("GND", "GND"), "6": ("~{CLR}", "V3V3_AON"), "8": ("VCC", "V3V3_AON")}, mpn="SN74LVC1G74DCUT"),
    h.part("R38", "10kΩ ±1% 100mW", "power_control.r_cpo_n_pu", {"1": "CLK", "2": "V3V3_AON"}, mpn="ERJ-3EKF1002V"),
]

# TPS560430 (fixed 3.3 V) from the protected input
BUCK_AON = [
    h.part("C6", "100nF ±10% 50V X7R", "buck_aon.c_boot", {"1": "/buck_aon/CB", "2": "/buck_aon/SW"}, mpn="CC0603KRX7R9BB104"),
    h.part("C7", "2.2µF ±10% 50V X7R", "buck_aon.c_in_1", {"2": "GND", "1": "VIN_AON"}, mpn="UMK212BB7225KG-T"),
    h.part("C8", "100nF ±10% 50V X7R", "buck_aon.c_in_2", {"2": "GND", "1": "VIN_AON"}, mpn="CC0603KRX7R9BB104"),
    h.part("C9", "22µF ±20% 10V X7S", "buck_aon.c_out", {"2": "GND", "1": "V3V3_AON"}, mpn="GMC21X7S226M10NT"),
    h.part("L1", "10uH", "buck_aon.inductor", {"1": "/buck_aon/SW", "2": "V3V3_AON"}, mpn="SDCL1V4030-100M-R"),
    h.part("U2", "TPS560430X3FDBVR", "buck_aon.regulator", {"1": ("CB", "/buck_aon/CB"), "6": ("SW", "/buck_aon/SW"), "4": ("EN", "VIN_AON"), "2": ("GND", "GND"), "3": ("FB", "V3V3_AON"), "5": ("VIN", "VIN_AON")}, mpn="TPS560430X3FDBVR"),
]

# LMR51606YF (adjustable, 3.3 V) in the same place: feedback divider, and three resistors on EN (up to the input behind a
# jumper, down to ground, and to its own output as hysteresis)
BUCK_AON_65V = [
    h.part("C6", "100nF ±10% 50V X7R", "buck_aon.c_boot", {"1": "/buck_aon/CB", "2": "/buck_aon/SW"}, mpn="CC0603KRX7R9BB104"),
    h.part("C7", "10µF 50V X7R", "buck_aon.c_in_1", {"2": "GND", "1": "VIN_AON"}, mpn="CL32B106KBJNNNE"),
    h.part("C8", "100nF ±10% 50V X7R", "buck_aon.c_in_2", {"2": "GND", "1": "VIN_AON"}, mpn="CC0603KRX7R9BB104"),
    h.part("C9", "22µF ±20% 10V X7S", "buck_aon.c_out", {"2": "GND", "1": "V3V3_AON"}, mpn="GMC21X7S226M10NT"),
    h.part("L1", "10uH", "buck_aon.inductor", {"1": "/buck_aon/SW", "2": "V3V3_AON"}, mpn="SDCL1V4030-100M-R"),
    h.part("R200", "75kΩ ±1%", "buck_aon.r_fb_top", {"1": "/buck_aon/FB", "2": "V3V3_AON"}, mpn="RC0603FR-0775KL"),
    h.part("R201", "24kΩ ±1%", "buck_aon.r_fb_bot", {"1": "/buck_aon/FB", "2": "GND"}, mpn="RC0603FR-0724KL"),
    h.part("U2", "LMR51606YFDBVR", "buck_aon.regulator", {"1": ("CB", "/buck_aon/CB"), "6": ("SW", "/buck_aon/SW"), "4": ("EN", "AON_EN"), "2": ("GND", "GND"), "3": ("FB", "/buck_aon/FB"), "5": ("VIN", "VIN_AON")}, mpn="LMR51606YFDBVR"),
    h.part("JP1", "SolderJumper_2_Bridged", "jp_aon_en", {"1": ("A", "VIN_AON"), "2": ("B", "AON_EN_TOP")}),
    h.part("R202", "887kΩ ±1%", "r_aon_en_top", {"1": "AON_EN", "2": "AON_EN_TOP"}, mpn="RC0603FR-07887KL"),
    h.part("R203", "182kΩ ±1%", "r_aon_en_pd", {"1": "AON_EN", "2": "GND"}, mpn="RC0603FR-07182KL"),
    h.part("R204", "200kΩ ±1%", "r_aon_en_hys", {"1": "AON_EN", "2": "V3V3_AON"}, mpn="RC0603FR-07200KL"),
]

# TPS56C215 (5 V, 12 A) from a 12 V bus, enabled by a divider from that bus
BUCK_5V = [
    h.part("C50", "100nF ±10% 50V X7R", "buck_5v.c_boot", {"1": "/buck_5v/BOOT", "2": "/buck_5v/SW"}, mpn="CC0603KRX7R9BB104"),
    h.part("C51", "22µF 25V X5R", "buck_5v.c_in_1", {"2": "GND", "1": "V12"}, mpn="CL31A226KAHNNNE"),
    h.part("C52", "22µF 25V X5R", "buck_5v.c_in_2", {"2": "GND", "1": "V12"}, mpn="CL31A226KAHNNNE"),
    h.part("C53", "22µF 25V X5R", "buck_5v.c_in_3", {"2": "GND", "1": "V12"}, mpn="CL31A226KAHNNNE"),
    h.part("C54", "22µF 25V X5R", "buck_5v.c_in_4", {"2": "GND", "1": "V12"}, mpn="CL31A226KAHNNNE"),
    h.part("C55", "100nF ±10% 50V X7R", "buck_5v.c_in_hf_1", {"2": "GND", "1": "V12"}, mpn="CC0603KRX7R9BB104"),
    h.part("C56", "47µF 10V X5R", "buck_5v.c_out_1", {"2": "GND", "1": "V5V"}, mpn="GRM31CR61A476ME15L"),
    h.part("C57", "47µF 10V X5R", "buck_5v.c_out_2", {"2": "GND", "1": "V5V"}, mpn="GRM31CR61A476ME15L"),
    h.part("C58", "47µF 10V X5R", "buck_5v.c_out_3", {"2": "GND", "1": "V5V"}, mpn="GRM31CR61A476ME15L"),
    h.part("C59", "47µF 10V X5R", "buck_5v.c_out_4", {"2": "GND", "1": "V5V"}, mpn="GRM31CR61A476ME15L"),
    h.part("C60", "22µF 10V X5R", "buck_5v.c_out_b_1", {"2": "GND", "1": "V5V"}, mpn="CC0805MKX5R6BB226"),
    h.part("C61", "22µF 10V X5R", "buck_5v.c_out_b_2", {"2": "GND", "1": "V5V"}, mpn="CC0805MKX5R6BB226"),
    h.part("C62", "4.7µF 16V X5R", "buck_5v.c_vreg5_1", {"1": "/buck_5v/VREG5", "2": "GND"}, mpn="EMK107ABJ475KA-T"),
    h.part("C63", "47nF ±10% 100V X7R", "buck_5v.c_ss_1", {"1": "/buck_5v/SS", "2": "GND"}, mpn="C0603C473K1RACTU"),
    h.part("C64", "180pF 50V C0G", "buck_5v.c_ff", {"2": "/buck_5v/FB", "1": "V5V"}, mpn="CC0603JRNPO9BN181"),
    h.part("L3", "2.2µH 12A", "buck_5v.inductor", {"1": "/buck_5v/SW", "2": "V5V"}, mpn="IHLP4040DZER2R2M01"),
    h.part("R17", "73.2kΩ ±1%", "buck_5v.r_fb_top", {"1": "/buck_5v/FB", "2": "V5V"}, mpn="RC0603FR-0773K2L"),
    h.part("R18", "10kΩ ±1% 100mW", "buck_5v.r_fb_bot", {"1": "/buck_5v/FB", "2": "GND"}, mpn="ERJ-3EKF1002V"),
    h.part("R19", "120kΩ ±1%", "buck_5v.r_mode_top", {"1": "/buck_5v/MODE", "2": "/buck_5v/VREG5"}, mpn="RC0603FR-07120KL"),
    h.part("R20", "20kΩ ±1%", "buck_5v.r_mode_bot", {"1": "/buck_5v/MODE", "2": "GND"}, mpn="RC0603FR-0720KL"),
    h.part("U4", "TPS56C215", "buck_5v.regulator", {"1": ("BOOT", "/buck_5v/BOOT"), "13": ("FB", "/buck_5v/FB"), "18": ("MODE", "/buck_5v/MODE"), "14": ("SS", "/buck_5v/SS"), "6": ("SW", "/buck_5v/SW"), "7": ("SW", "/buck_5v/SW"), "17": ("VREG5", "/buck_5v/VREG5"), "10": ("PGND", "GND"), "12": ("AGND", "GND"), "3": ("PGND", "GND"), "4": ("PGND", "GND"), "5": ("PGND", "GND"), "8": ("PGND", "GND"), "9": ("PGND", "GND"), "16": ("PGOOD", "PG"), "15": ("EN", "V5V_EN"), "11": ("VIN", "V12"), "2": ("VIN", "V12")}, mpn="TPS56C215RNNR"),
    h.part("R179", "1MΩ ±1% 100mW", "r_v5v_en_top", {"2": "V12", "1": "V5V_EN"}, mpn="RC0603FR-071ML"),
    h.part("R180", "113kΩ ±1%", "r_v5v_en_bot", {"2": "GND", "1": "V5V_EN"}, mpn="RC0603FR-07113KL"),
    h.part("R31", "10kΩ ±1% 100mW", "power_control.r_pg_pu", {"1": "PG", "2": "V5V"}, mpn="ERJ-3EKF1002V"),
]

# LM5148 controller (12 V, two FETs, shunt current sense), enabled by a divider from its input
BUCK_12V = [
    h.part("C10", "100nF ±10% 50V X7R", "buck_12v.c_boot_1", {"1": "/buck_12v/BOOT", "2": "/buck_12v/SW"}, mpn="CC0603KRX7R9BB104"),
    h.part("C11", "100nF ±10% 50V X7R", "buck_12v.c_boot_2", {"1": "/buck_12v/BOOT", "2": "/buck_12v/SW"}, mpn="CC0603KRX7R9BB104"),
    h.part("C13", "100nF ±10% 50V X7R", "buck_12v.c_isns", {"1": "/buck_12v/ISNS", "2": "V12"}, mpn="CC0603KRX7R9BB104"),
    h.part("C14", "100nF ±10% 50V X7R", "buck_12v.c_vin_ctrl_1", {"1": "/buck_12v/VIN_CTRL", "2": "GND"}, mpn="CC0603KRX7R9BB104"),
    h.part("C15", "10µF 10V X5R", "buck_12v.c_vcc_1", {"1": "/buck_12v/VCC_DRV", "2": "GND"}, mpn="CL10A106KP8NNNC"),
    h.part("C16", "100nF ±10% 50V X7R", "buck_12v.c_vcc_hf_1", {"1": "/buck_12v/VCC_DRV", "2": "GND"}, mpn="CC0603KRX7R9BB104"),
    h.part("C17", "100nF ±10% 50V X7R", "buck_12v.c_vdda_1", {"1": "/buck_12v/VDDA_CTRL", "2": "GND"}, mpn="CC0603KRX7R9BB104"),
    h.part("C18", "100nF ±10% 50V X7R", "buck_12v.c_hf_1", {"2": "GND", "1": "VIN_PROT"}, mpn="CC0603KRX7R9BB104"),
    h.part("C19", "100nF ±10% 50V X7R", "buck_12v.c_hf_2", {"2": "GND", "1": "VIN_PROT"}, mpn="CC0603KRX7R9BB104"),
    h.part("C20", "100nF ±10% 50V X7R", "buck_12v.c_hf_3", {"2": "GND", "1": "VIN_PROT"}, mpn="CC0603KRX7R9BB104"),
    h.part("C21", "100nF ±10% 50V X7R", "buck_12v.c_hf_4", {"2": "GND", "1": "VIN_PROT"}, mpn="CC0603KRX7R9BB104"),
    h.part("C22", "10µF 50V X7R", "buck_12v.c_in_a_1", {"2": "GND", "1": "VIN_PROT"}, mpn="CL32B106KBJNNNE"),
    h.part("C23", "10µF 50V X7R", "buck_12v.c_in_a_2", {"2": "GND", "1": "VIN_PROT"}, mpn="CL32B106KBJNNNE"),
    h.part("C24", "10µF 50V X7R", "buck_12v.c_in_a_3", {"2": "GND", "1": "VIN_PROT"}, mpn="CL32B106KBJNNNE"),
    h.part("C25", "10µF 50V X7R", "buck_12v.c_in_a_4", {"2": "GND", "1": "VIN_PROT"}, mpn="CL32B106KBJNNNE"),
    h.part("C26", "10µF 50V X7R", "buck_12v.c_in_a_5", {"2": "GND", "1": "VIN_PROT"}, mpn="CL32B106KBJNNNE"),
    h.part("C27", "10µF 50V X7R", "buck_12v.c_in_a_6", {"2": "GND", "1": "VIN_PROT"}, mpn="CL32B106KBJNNNE"),
    h.part("C28", "10µF 50V X7R", "buck_12v.c_in_a_7", {"2": "GND", "1": "VIN_PROT"}, mpn="CL32B106KBJNNNE"),
    h.part("C29", "10µF 50V X7R", "buck_12v.c_in_a_8", {"2": "GND", "1": "VIN_PROT"}, mpn="CL32B106KBJNNNE"),
    h.part("C30", "10µF 50V X7R", "buck_12v.c_in_a_9", {"2": "GND", "1": "VIN_PROT"}, mpn="CL32B106KBJNNNE"),
    h.part("C31", "10µF 50V X7R", "buck_12v.c_in_a_10", {"2": "GND", "1": "VIN_PROT"}, mpn="CL32B106KBJNNNE"),
    h.part("C32", "10µF 50V X7R", "buck_12v.c_in_a_11", {"2": "GND", "1": "VIN_PROT"}, mpn="CL32B106KBJNNNE"),
    h.part("C33", "10µF 50V X7R", "buck_12v.c_in_a_12", {"2": "GND", "1": "VIN_PROT"}, mpn="CL32B106KBJNNNE"),
    h.part("C34", "220µF 50V", "buck_12v.c_in_bulk_1", {"2": "GND", "1": "VIN_PROT"}, mpn="EEE-FK1H221P"),
    h.part("C35", "220µF 50V", "buck_12v.c_in_bulk_2", {"2": "GND", "1": "VIN_PROT"}, mpn="EEE-FK1H221P"),
    h.part("C36", "22µF 25V X5R", "buck_12v.c_out_1", {"2": "GND", "1": "V12"}, mpn="CL31A226KAHNNNE"),
    h.part("C37", "22µF 25V X5R", "buck_12v.c_out_2", {"2": "GND", "1": "V12"}, mpn="CL31A226KAHNNNE"),
    h.part("C38", "22µF 25V X5R", "buck_12v.c_out_3", {"2": "GND", "1": "V12"}, mpn="CL31A226KAHNNNE"),
    h.part("C39", "22µF 25V X5R", "buck_12v.c_out_4", {"2": "GND", "1": "V12"}, mpn="CL31A226KAHNNNE"),
    h.part("C40", "22µF 25V X5R", "buck_12v.c_out_5", {"2": "GND", "1": "V12"}, mpn="CL31A226KAHNNNE"),
    h.part("C41", "22µF 25V X5R", "buck_12v.c_out_6", {"2": "GND", "1": "V12"}, mpn="CL31A226KAHNNNE"),
    h.part("C42", "22µF 25V X5R", "buck_12v.c_out_7", {"2": "GND", "1": "V12"}, mpn="CL31A226KAHNNNE"),
    h.part("C43", "22µF 25V X5R", "buck_12v.c_out_8", {"2": "GND", "1": "V12"}, mpn="CL31A226KAHNNNE"),
    h.part("C44", "330µF 25V polymer", "buck_12v.c_out_bulk_1", {"2": "GND", "1": "V12"}, mpn="25SVPF330M"),
    h.part("C45", "330µF 25V polymer", "buck_12v.c_out_bulk_2", {"2": "GND", "1": "V12"}, mpn="25SVPF330M"),
    h.part("C46", "330µF 25V polymer", "buck_12v.c_out_bulk_3", {"2": "GND", "1": "V12"}, mpn="25SVPF330M"),
    h.part("C47", "100nF ±10% 50V X7R", "buck_12v.c_en_1", {"2": "GND", "1": "MAIN_EN"}, mpn="CC0603KRX7R9BB104"),
    h.part("C48", "10nF 50V X7R", "buck_12v.c_comp_1", {"1": "/buck_12v/COMP_RC", "2": "GND"}, mpn="CC0402KRX7R9BB103"),
    h.part("C49", "180pF 50V C0G", "buck_12v.c_comp_hf_1", {"1": "/buck_12v/COMP", "2": "GND"}, mpn="CC0603JRNPO9BN181"),
    h.part("D3", "B5819W", "buck_12v.d_vin", {"1": ("K", "/buck_12v/VIN_CTRL"), "2": ("A", "VIN_PROT")}, mpn="B5819W"),
    h.part("JP1", "SolderJumper_2_Bridged", "buck_12v.jp_en", {"2": ("B", "/buck_12v/UVLO_TOP"), "1": ("A", "VIN_PROT")}),
    h.part("L2", "2.2µH 36A", "buck_12v.inductor", {"2": "/buck_12v/IND", "1": "/buck_12v/SW"}, mpn="74436410220"),
    h.part("Q3", "NTMFS6H818NL", "buck_12v.q_hs", {"4": ("G", "/buck_12v/G_HO"), "1": ("S", "/buck_12v/SW"), "2": ("S", "/buck_12v/SW"), "3": ("S", "/buck_12v/SW"), "5": ("D", "VIN_PROT")}, mpn="NTMFS6H818NLT1G"),
    h.part("Q4", "NTMFS6H818NL", "buck_12v.q_ls", {"4": ("G", "/buck_12v/LO"), "5": ("D", "/buck_12v/SW"), "1": ("S", "GND"), "2": ("S", "GND"), "3": ("S", "GND")}, mpn="NTMFS6H818NLT1G"),
    h.part("R4", "0Ω jumper", "buck_12v.r_g_ho", {"2": "/buck_12v/G_HO", "1": "/buck_12v/HO"}, mpn="RC0603JR-070RL"),
    h.part("R6", "2mΩ 1% 3W", "buck_12v.rcs_1", {"1": "/buck_12v/IND", "2": "V12"}, mpn="WSLP25122L000FEA"),
    h.part("R7", "2mΩ 1% 3W", "buck_12v.rcs_2", {"1": "/buck_12v/IND", "2": "V12"}, mpn="WSLP25122L000FEA"),
    h.part("R8", "10Ω ±1%", "buck_12v.r_isns", {"1": "/buck_12v/IND", "2": "/buck_12v/ISNS"}, mpn="RC0603FR-0710RL"),
    h.part("R9", "200kΩ ±1%", "buck_12v.r_uvlo_top", {"2": "/buck_12v/UVLO_TOP", "1": "MAIN_EN"}, mpn="RC0603FR-07200KL"),
    h.part("R10", "13.3kΩ ±1%", "buck_12v.r_uvlo_bot", {"2": "GND", "1": "MAIN_EN"}, mpn="RC0603FR-0713K3L"),
    h.part("R11", "71.5kΩ ±1%", "buck_12v.r_fb_top", {"1": "/buck_12v/FB", "2": "V12"}, mpn="RC0603FR-0771K5L"),
    h.part("R12", "5.1kΩ ±1%", "buck_12v.r_fb_bot", {"1": "/buck_12v/FB", "2": "GND"}, mpn="RC0603FR-075K1L"),
    h.part("R13", "73.2kΩ ±1%", "buck_12v.r_rt", {"1": "/buck_12v/RT", "2": "GND"}, mpn="RC0603FR-0773K2L"),
    h.part("R14", "20kΩ ±1%", "buck_12v.r_cnfg_1", {"1": "/buck_12v/CNFG", "2": "/buck_12v/CNFG_MID"}, mpn="RC0603FR-0720KL"),
    h.part("R15", "10kΩ ±1% 100mW", "buck_12v.r_cnfg_2", {"1": "/buck_12v/CNFG_MID", "2": "GND"}, mpn="ERJ-3EKF1002V"),
    h.part("R16", "13.3kΩ ±1%", "buck_12v.r_comp", {"1": "/buck_12v/COMP", "2": "/buck_12v/COMP_RC"}, mpn="RC0603FR-0713K3L"),
    h.part("U3", "LM5148", "buck_12v.ctrl", {"15": ("CBOOT", "/buck_12v/BOOT"), "3": ("CNFG", "/buck_12v/CNFG"), "5": ("EXTCOMP", "/buck_12v/COMP"), "6": ("FB", "/buck_12v/FB"), "13": ("HO", "/buck_12v/HO"), "20": ("ISNS+", "/buck_12v/ISNS"), "11": ("LO", "/buck_12v/LO"), "4": ("RT", "/buck_12v/RT"), "14": ("SW", "/buck_12v/SW"), "9": ("VCC", "/buck_12v/VCC_DRV"), "8": ("VDDA", "/buck_12v/VDDA_CTRL"), "12": ("VIN", "/buck_12v/VIN_CTRL"), "1": ("NC", "GND"), "10": ("PGND", "GND"), "16": ("VCCX", "GND"), "18": ("PFM/SYNC", "GND"), "2": ("NC", "GND"), "22": ("NC", "GND"), "23": ("NC", "GND"), "24": ("NC", "GND"), "25": ("EP", "GND"), "7": ("AGND", "GND"), "19": ("EN", "MAIN_EN"), "21": ("VOUT", "V12"), "17": ("PG/SYNCOUT", "V12_NFLT")}, mpn="LM5148RGYR"),
]
# LTC4364-2 surge stopper with ideal diode for an 18 to 60 V input, as merged in circuits-py
# (input_protection_60v_surge_stopper, stage C14b): reverse-polarity FET (Q33) with its NPN / zener turn-off, pass FET
# (Q35), ideal-diode FET (Q36), 1 mOhm shunt, 68 V zener on VCC behind a diode and 2.2 kOhm.  The soft-start capacitor
# (C5, 470 nF) is charged from HGATE through a diode (D33) and emptied by a PNP follower (Q37 MMBT5401, base on HGATE
# through 1 kOhm, 10 kOhm in its emitter): HGATE is not held up by it.  UV watches the output through 137 kOhm /
# 100 kOhm and SHDN is open; D37 and 2 x 7.5 kOhm from VIN_MID charge the output to the UV threshold before the gate is
# released.  C336 (6.8 nF on HGATE, the data sheet's loop capacitor) is a place that is not fitted.
SURGE_STOPPER = [
    h.part("C1", "100nF ±10% 250V X7R", "input_protection.c_in", {"2": "GND", "1": "VIN"}, mpn="C1206C104KARACTU"),
    h.part("C5", "470nF ±10% 100V X7R", "input_protection.c_gate", {"1": "/input_protection/GATE_SLEW", "2": "GND"}, mpn="C1206C474K1RACTU"),
    h.part("C331", "1nF ±10% 250V X7R", "input_protection.c_vcc", {"1": "/input_protection/VCC", "2": "GND"}, mpn="CC0603KRX7RYBB102"),
    h.part("C332", "330pF ±5% 50V C0G", "input_protection.c_tmr", {"1": "/input_protection/TMR", "2": "GND"}, mpn="CC0603JRNPO9BN331"),
    h.part("C335", "1nF ±10% 250V X7R", "input_protection.c_rev_b", {"1": "/input_protection/REV_BASE_R", "2": "GND"}, mpn="CC0603KRX7RYBB102"),
    h.part("C336", "6.8nF ±10% 100V X7R", "input_protection.c_hg", {"1": "/input_protection/HGATE", "2": "GND"}, mpn="CC0603KRX7R0BB682", dnp=True),
    h.part("D1", "SMDJ64CA", "input_protection.tvs_in", {"2": ("A", "GND"), "1": ("K", "VIN")}, mpn="SMDJ64CA"),
    h.part("D2", "BZT52C12", "input_protection.d_gate", {"1": ("K", "/input_protection/HGATE"), "2": ("A", "/input_protection/SOURCE")}, mpn="BZT52C12Q-13-F"),
    h.part("D28", "BZT52C12", "input_protection.d_rev_gs", {"1": ("K", "/input_protection/REV_GATE"), "2": ("A", "VIN")}, mpn="BZT52C12Q-13-F"),
    h.part("D29", "BAV21W", "input_protection.d_rev_g", {"1": ("K", "/input_protection/REV_GATE_R"), "2": ("A", "/input_protection/HGATE")}, mpn="BAV21W-TP"),
    h.part("D30", "BAV21W", "input_protection.d_hgate_gnd", {"1": ("K", "/input_protection/HGATE"), "2": ("A", "GND")}, mpn="BAV21W-TP"),
    h.part("D31", "BAV21W", "input_protection.d_rev_b", {"1": ("K", "/input_protection/REV_BASE"), "2": ("A", "/input_protection/REV_BASE_R")}, mpn="BAV21W-TP"),
    h.part("D32", "MMSZ5266B 68V", "input_protection.d_vcc", {"1": ("K", "/input_protection/VCC"), "2": ("A", "GND")}, mpn="SZMMSZ5266BT1G"),
    h.part("D33", "BAV21W", "input_protection.d_slew", {"1": ("K", "/input_protection/GATE_SLEW"), "2": ("A", "/input_protection/HGATE")}, mpn="BAV21W-TP"),
    h.part("D34", "BZT52C12", "input_protection.d_dgate", {"1": ("K", "/input_protection/DGATE"), "2": ("A", "/input_protection/SOURCE")}, mpn="BZT52C12Q-13-F"),
    h.part("D37", "BAV21W", "input_protection.d_pre", {"1": ("K", "/input_protection/PRE"), "2": ("A", "VIN_MID")}, mpn="BAV21W-TP"),
    h.part("D38", "BAV21W", "input_protection.d_vcc_in", {"1": ("K", "/input_protection/VCC_A"), "2": ("A", "VIN_MID")}, mpn="BAV21W-TP"),
    h.part("Q33", "ISC044N15NM6", "input_protection.q_rev", {"4": ("G", "/input_protection/REV_GATE"), "5": ("D", "VIN_MID"), "6": ("D", "VIN_MID"), "7": ("D", "VIN_MID"), "8": ("D", "VIN_MID"), "1": ("S", "VIN"), "2": ("S", "VIN"), "3": ("S", "VIN")}, mpn="ISC044N15NM6ATMA1"),
    h.part("Q34", "MMBT3904", "input_protection.q_rev_off", {"1": ("1", "/input_protection/REV_BASE"), "2": ("2", "VIN"), "3": ("3", "/input_protection/REV_GATE")}, mpn="MMBT3904LT1G"),
    h.part("Q35", "ISC044N15NM6", "input_protection.q_pass", {"4": ("G", "/input_protection/PASS_GATE"), "5": ("D", "VIN_MID"), "6": ("D", "VIN_MID"), "7": ("D", "VIN_MID"), "8": ("D", "VIN_MID"), "1": ("S", "/input_protection/SOURCE"), "2": ("S", "/input_protection/SOURCE"), "3": ("S", "/input_protection/SOURCE")}, mpn="ISC044N15NM6ATMA1"),
    h.part("Q36", "ISC044N15NM6", "input_protection.q_diode", {"4": ("G", "/input_protection/DGATE"), "5": ("D", "/input_protection/SENSE"), "6": ("D", "/input_protection/SENSE"), "7": ("D", "/input_protection/SENSE"), "8": ("D", "/input_protection/SENSE"), "1": ("S", "/input_protection/SOURCE"), "2": ("S", "/input_protection/SOURCE"), "3": ("S", "/input_protection/SOURCE")}, mpn="ISC044N15NM6ATMA1"),
    h.part("Q37", "MMBT5401", "input_protection.q_slew", {"1": ("B", "/input_protection/SLEW_B"), "2": ("E", "/input_protection/SLEW_E"), "3": ("C", "GND")}, mpn="MMBT5401LT1G"),
    h.part("R1", "140kΩ ±0.1% 250mW", "input_protection.r_ov_top", {"1": "VIN_MID", "2": "/input_protection/OV"}, mpn="ERA-8AEB1403V"),
    h.part("R2", "2.8kΩ ±0.1% 100mW", "input_protection.r_ov_bottom", {"1": "/input_protection/OV", "2": "GND"}, mpn="ERA-3AEB2801V"),
    h.part("R3", "10Ω ±1% 100mW", "input_protection.r_gate", {"1": "/input_protection/HGATE", "2": "/input_protection/PASS_GATE"}, mpn="RC0603FR-0710RL"),
    h.part("R199", "1MΩ ±1% 250mW", "input_protection.r_rev_g", {"1": "/input_protection/REV_GATE_R", "2": "/input_protection/REV_GATE"}, mpn="RC1206FR-071ML"),
    h.part("R200", "100kΩ ±1% 100mW", "input_protection.r_rev_be", {"1": "/input_protection/REV_BASE", "2": "VIN"}, mpn="RMCF0603FT100K"),
    h.part("R201", "47kΩ ±1% 250mW", "input_protection.r_rev_bb", {"1": "/input_protection/REV_BASE_R", "2": "GND"}, mpn="RC1206FR-0747KL"),
    h.part("R202", "1mΩ 1% 3W", "input_protection.r_sense", {"1": "/input_protection/SENSE", "2": "VIN_PROT"}, mpn="WSLP25121L000FEA"),
    h.part("R203", "2.2kΩ ±1% 250mW", "input_protection.r_vcc", {"1": "/input_protection/VCC_A", "2": "/input_protection/VCC"}, mpn="CRCW12062K20FKEA"),
    h.part("R205", "137kΩ ±0.1% 100mW", "input_protection.r_fb_top", {"1": "VIN_PROT", "2": "/input_protection/FB"}, mpn="ERA-3AEB1373V"),
    h.part("R206", "2.8kΩ ±0.1% 100mW", "input_protection.r_fb_bottom", {"1": "/input_protection/FB", "2": "GND"}, mpn="ERA-3AEB2801V"),
    h.part("R211", "10kΩ ±1% 100mW", "input_protection.r_slew_e", {"1": "/input_protection/GATE_SLEW", "2": "/input_protection/SLEW_E"}, mpn="ERJ-3EKF1002V"),
    h.part("R212", "137kΩ ±0.1% 100mW", "input_protection.r_uv_top", {"1": "VIN_PROT", "2": "/input_protection/UV"}, mpn="ERA-3AEB1373V"),
    h.part("R213", "100kΩ ±1% 100mW", "input_protection.r_uv_bottom", {"1": "/input_protection/UV", "2": "GND"}, mpn="RMCF0603FT100K"),
    h.part("R214", "7.5kΩ ±1%", "input_protection.r_pre_1", {"1": "/input_protection/PRE", "2": "/input_protection/PRE_M"}, mpn="CRCW12067K50FKEA"),
    h.part("R215", "7.5kΩ ±1%", "input_protection.r_pre_2", {"1": "/input_protection/PRE_M", "2": "VIN_PROT"}, mpn="CRCW12067K50FKEA"),
    h.part("R216", "1kΩ ±1% 100mW", "input_protection.r_slew_b", {"1": "/input_protection/HGATE", "2": "/input_protection/SLEW_B"}, mpn="RC0603FR-071KL"),
    h.part("U1", "LTC4364-2", "input_protection.ctrl", {"1": ("OUT", "VIN_PROT"), "2": ("SENSE", "/input_protection/SENSE"), "3": ("NC", "unconnected-(U1-NC-Pad3)"), "4": ("DGATE", "/input_protection/DGATE"), "5": ("SOURCE", "/input_protection/SOURCE"), "6": ("HGATE", "/input_protection/HGATE"), "7": ("NC", "unconnected-(U1-NC-Pad7)"), "8": ("VCC", "/input_protection/VCC"), "9": ("~{SHDN}", "unconnected-(U1-~{SHDN}-Pad9)"), "10": ("UV", "/input_protection/UV"), "11": ("OV", "/input_protection/OV"), "12": ("GND", "GND"), "13": ("~{FLT}", "unconnected-(U1-~{FLT}-Pad13)"), "14": ("ENOUT", "unconnected-(U1-ENOUT-Pad14)"), "15": ("TMR", "/input_protection/TMR"), "16": ("FB", "/input_protection/FB")}, mpn="LTC4364IMS-2#TRPBF"),
]
# fmt: on


def surge_stopper(variant: str = "2") -> list[dict]:
    """The surge stopper block with the LTC4364-2 (retries) or the LTC4364-1 (latches off)."""
    out = [dict(p) for p in SURGE_STOPPER]
    for p in out:
        if p["ref"] == "U1":
            p["value"] = f"LTC4364-{variant}"
            p["mpn"] = f"LTC4364IMS-{variant}#TRPBF"
    return out
