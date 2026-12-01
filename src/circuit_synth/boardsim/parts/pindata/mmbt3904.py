"""onsemi MMBT3904L (general purpose NPN transistor, SOT-23): ratings.

Source: onsemi data sheet MMBT3904LT1/D, "MMBT3904L, SMMBT3904L General Purpose Transistor NPN Silicon",
Rev. 15, dated "September, 2026" as printed in the page footer (text file MMBT3904LT1G.txt).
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

DOC = "onsemi MMBT3904LT1/D (MMBT3904L), Rev. 15, September 2026"

PINS = ()

# Units: V, A, ohm, F, s, W, C/W, Hz. Tuples are (min, max) where the data sheet has only Min and Max
# columns (there is no Typ column in this data sheet).
RATINGS = {
    "type": "NPN bipolar transistor",
    "package": "SOT-23 (TO-236), case 318, style 6",
    "pinout": {
        "B": (1,),
        "E": (2,),
        "C": (3,),
    },  # page 1: 1 base, 2 emitter, 3 collector
    # Maximum ratings
    "vceo_max": 40,
    "vcbo_max": 60,
    "vebo_max": 6.0,
    "ic_max": 0.200,  # continuous
    "ic_peak_max": 0.900,  # ICM, "reference SOA curve" (note 3)
    "ptot_max": 0.225,  # FR-5 board, TA = 25 C; derate 1.8 mW/C above 25 C
    "ptot_max_alumina": 0.300,  # alumina substrate, TA = 25 C; derate 2.4 mW/C
    "tj_max": 150,
    "tj_min": -55,
    # Thermal
    "rth_ja": 556,  # FR-5 board 1.0 x 0.75 x 0.062 in
    "rth_ja_alumina": 417,
    # Off characteristics (TA = 25 C), (min, max)
    "v_br_ceo": (40, None),  # IC = 1.0 mA, IB = 0
    "v_br_cbo": (60, None),  # IC = 10 uA, IE = 0
    "v_br_ebo": (6.0, None),  # IE = 10 uA, IC = 0
    "ibl": (None, 50e-9),  # base cutoff, VCE = 30 V, VEB = 3.0 V
    "icex": (None, 50e-9),  # collector cutoff, VCE = 30 V, VEB = 3.0 V
    # On characteristics (pulse test: width <= 300 us, duty cycle <= 2 %), (min, max)
    "hfe": {  # DC current gain at VCE = 1.0 V
        "0.1mA": (40, None),
        "1mA": (70, None),
        "10mA": (100, 300),
        "50mA": (60, None),
        "100mA": (30, None),
    },
    "vce_sat": {
        "10mA": (None, 0.2),  # IC = 10 mA, IB = 1.0 mA
        "50mA": (None, 0.3),  # IC = 50 mA, IB = 5.0 mA
    },
    "vbe_sat": {
        "10mA": (0.65, 0.85),  # IC = 10 mA, IB = 1.0 mA
        "50mA": (None, 0.95),  # IC = 50 mA, IB = 5.0 mA
    },
    # Small-signal characteristics, (min, max)
    "ft": (300e6, None),  # IC = 10 mA, VCE = 20 V, f = 100 MHz
    "cobo": (None, 4.0e-12),  # VCB = 5.0 V, IE = 0, f = 1.0 MHz
    "cibo": (None, 8.0e-12),  # VEB = 0.5 V, IC = 0, f = 1.0 MHz
    "hie": (1.0e3, 10e3),  # VCE = 10 V, IC = 1.0 mA, f = 1.0 kHz
    "hfe_small_signal": (100, 400),  # VCE = 10 V, IC = 1.0 mA, f = 1.0 kHz
    "nf_db": (None, 5.0),  # VCE = 5.0 V, IC = 100 uA, RS = 1.0 kohm, f = 1.0 kHz
    # Switching characteristics, (min, max)
    "td": (None, 35e-9),  # VCC = 3.0 V, VBE = -0.5 V, IC = 10 mA, IB1 = 1.0 mA
    "tr": (None, 35e-9),
    "ts": (None, 200e-9),  # VCC = 3.0 V, IC = 10 mA, IB1 = IB2 = 1.0 mA
    "tf": (None, 50e-9),
    "source": {
        "document": DOC,
        "limits": "MAXIMUM RATINGS and THERMAL CHARACTERISTICS tables, page 1",
        "electrical": "ELECTRICAL CHARACTERISTICS table, page 2",
        "pinout": "page 1 device symbol and SOT-23 case 318 style 6 outline",
    },
}

NOTES = """
Pinout (page 1, SOT-23 style 6): pin 1 base, pin 2 emitter, pin 3 collector.

The electrical characteristics table has only Min and Max columns (no typical values).

hFE minimum at VCE = 1.0 V: 40 at 0.1 mA, 70 at 1 mA, 100 (max 300) at 10 mA, 60 at 50 mA, 30 at 100 mA.
The gain is specified at VCE = 1.0 V, i.e. out of saturation. The saturation voltages are specified
at a forced gain of 10 (IC / IB = 10): VCE(sat) 0.2 V max at 10 mA / 1 mA, 0.3 V max at 50 mA / 5 mA;
VBE(sat) 0.65 .. 0.85 V at 10 mA / 1 mA, 0.95 V max at 50 mA / 5 mA.

VEBO is 6.0 V: a base pulled more than 6 V below the emitter breaks down the base-emitter junction.

Units: the text extraction of this PDF renders the Greek mu as "m" (for example "IC = 10 mAdc" for
V(BR)CBO). Checked on the rendered page: V(BR)CBO and V(BR)EBO are specified at 10 uA, the noise figure
at IC = 100 uA, the pulse test width is 300 us.

The printed date "September, 2026 - Rev. 15" is transcribed as it appears in the page footer.

Not stated: typical values in the table, hFE below 0.1 mA, leakage at elevated temperature,
VBE(on) outside saturation (only typical curves, not transcribed).
"""
