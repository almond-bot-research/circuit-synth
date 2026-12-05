"""What a capacitor or inductor is besides its nominal value.

A class II ceramic capacitor (X5R, X7R, X7S) loses capacitance under DC
bias; a regulator's loop and a rail's ramp see the capacitance that is left,
not the printed value.  This module holds, per manufacturer part number, the
DC-bias curve and ESR from the manufacturer's data, and the DC resistance of
inductors.  A part without data gets a generic curve for its dielectric and
is reported as an estimate.

Every table entry names its source.  ``kind`` is ``"maker"`` for the
manufacturer's data for the exact part, ``"chart"`` for values read off a
published chart, ``"family"`` for a typical curve of the series.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from .netlist import Part
from .values import Value


@dataclass(frozen=True)
class BiasCurve:
    """Capacitance left (fraction of the zero-bias value) versus DC voltage."""

    volts: tuple[float, ...]
    fraction: tuple[float, ...]
    source: str
    kind: str = "maker"

    def at(self, vdc: float) -> float:
        return float(np.interp(abs(vdc), self.volts, self.fraction))


@dataclass(frozen=True)
class CapData:
    """Data of one capacitor part number."""

    bias: BiasCurve | None = None
    esr: float | None = (
        None  # ohms, near 500 kHz (ceramics) or at 100 kHz (electrolytic, polymer)
    )
    esr_max: float | None = None  # ohms, the data sheet's limit where it has one
    esr_source: str = ""
    tol: float | None = None  # fraction
    nominal: float | None = (
        None  # farads, what the manufacturer says this part number is
    )
    rated: float | None = None  # volts
    ripple: float | None = None  # A rms the data sheet allows
    note: str = ""


@dataclass(frozen=True)
class RfInductor:
    """An inductor over frequency: ``Rs + ((La + Lb || Rb) || Cp || Rp)``.

    ``La + Lb`` is the inductance at low frequency; ``Rb`` takes ``Lb`` out
    as the core's permeability falls, ``Cp`` is the winding capacitance and
    ``Rp`` the loss at resonance.  The five values are fitted to points read
    off the impedance chart of the data sheet (``chart``: Hz, Ohm); the
    worst deviation of the fit from those points is ``fit``.  A typical
    part at 25 degC without DC current, on the maker's fixture: the pads and
    planes of a board add capacitance that this does not have.
    """

    la: float
    lb: float
    rb: float
    cp: float
    rp: float
    chart: tuple[tuple[float, float], ...]
    fit: float

    def impedance(
        self, f: np.ndarray | float, rs: float = 0.0, scale: float = 1.0
    ) -> np.ndarray:
        """Complex impedance at ``f``; ``scale`` multiplies both inductances (tolerance, DC current)."""
        w = 2j * np.pi * np.asarray(f, dtype=float)
        zl = w * self.la * scale + w * self.lb * scale * self.rb / (
            w * self.lb * scale + self.rb
        )
        return rs + 1.0 / (1.0 / zl + w * self.cp + 1.0 / self.rp)


@dataclass(frozen=True)
class InductorData:
    """Data of one inductor part number."""

    dcr: float  # ohms, typical
    dcr_max: float | None = None
    isat: float | None = None  # A, at the inductance drop the maker states
    irms: float | None = None  # A, at the temperature rise the maker states
    srf: float | None = None  # Hz, self-resonant frequency (typ)
    tol: float | None = None  # fraction
    source: str = ""
    isat_drop: float = 0.3  # the inductance drop at which ``isat`` is stated
    rf: RfInductor | None = (
        None  # equivalent circuit over frequency, where the data sheet has an impedance chart
    )

    def derating(self, amps: float) -> float:
        """Inductance left at a DC current, as a fraction.

        A parabola through the maker's saturation point (``isat_drop`` at
        ``isat``).  It follows TDK's saturation chart of the ADL32VHC
        within 2 points up to the rated current; for other parts it is an
        estimate.
        """
        if not self.isat or amps <= 0:
            return 1.0
        return max(1.0 - self.isat_drop * (amps / self.isat) ** 2, 0.2)


def _curve(source: str, kind: str, *points: tuple[float, float]) -> BiasCurve:
    """Bias curve from (volts, percent change) pairs as the manufacturers print them."""
    return BiasCurve(
        tuple(v for v, _ in points),
        tuple(1 + pct / 100 for _, pct in points),
        source,
        kind,
    )


_SAMSUNG = "Samsung Electro-Mechanics product page (typical characteristic data of the part, 25 degC)"
_MURATA = (
    "Murata product page / SimSurfing data of the part (typical, 25 degC, AC 0.5 Vrms)"
)
_TY = "Taiyo Yuden TY-COMPAS data of the part (typical)"
_TDK = "TDK product page characteristic data of the part (typical, for reference)"
_KEMET = "KEMET K-SIM model output for the part (typical)"
_YAGEO = "YAGEO per-part characteristic sheet, read off the chart (+/-1.5 points)"

# Manufacturer data per part number.  ESR is at 0 V bias, 25 degC, 500 kHz unless said otherwise.
# The curves give the change against the zero-bias value at the maker's AC test level; tolerance,
# temperature and ageing come on top.  See docs/BOARD_SIM.md for how to add a part.
CAPS: dict[str, CapData] = {
    "CL32B106KBJNNNE": CapData(
        _curve(
            _SAMSUNG,
            "maker",
            (0, 0),
            (5, -6.07),
            (10, -20.08),
            (15, -34.47),
            (18, -42.57),
            (20, -47.35),
            (24, -55.78),
            (25, -57.67),
            (30, -65.64),
            (34, -70.61),
            (35, -71.71),
            (40, -76.50),
            (45, -79.87),
            (50, -83.06),
        ),
        esr=2.83e-3,
        esr_source=_SAMSUNG + ": 4.43 mOhm at 100 kHz, 2.83 mOhm at 500 kHz and 1 MHz",
        tol=0.10,
        nominal=10e-6,
        rated=50,
    ),
    "CL31A226KAHNNNE": CapData(
        _curve(
            _SAMSUNG,
            "maker",
            (0, 0),
            (2.5, -11.83),
            (5, -37.96),
            (7.5, -56.65),
            (10, -68.36),
            (12, -73.96),
            (12.5, -75.25),
            (15, -80.68),
            (17.5, -84.21),
            (20, -86.60),
            (22.5, -88.44),
            (25, -89.97),
        ),
        esr=3.15e-3,
        esr_source=_SAMSUNG
        + ": 4.13 mOhm at 100 kHz, 3.15 mOhm at 500 kHz, 3.89 mOhm at 1 MHz",
        tol=0.10,
        nominal=22e-6,
        rated=25,
    ),
    "GRM31CR61A476ME15L": CapData(
        _curve(
            _MURATA,
            "maker",
            (0, 0),
            (1, -7.13),
            (2, -23.71),
            (2.5, -32.06),
            (3.3, -43.93),
            (4, -52.53),
            (5, -62.18),
            (6, -69.39),
            (6.3, -71.18),
            (7.5, -77.01),
            (8, -78.94),
            (10, -84.56),
        ),
        esr=2.2e-3,
        esr_source=_MURATA + ": 2.26 / 2.25 / 3.90 mOhm at 100 kHz / 500 kHz / 1 MHz",
        tol=0.20,
        nominal=47e-6,
        rated=10,
    ),
    "CC0805MKX5R6BB226": CapData(
        _curve(
            _YAGEO,
            "chart",
            (0, 0),
            (1.0, 1),
            (1.2, -1),
            (1.5, -6),
            (1.8, -11),
            (2, -15),
            (2.5, -24),
            (3, -33),
            (3.3, -38),
            (4, -48),
            (5, -59),
            (6, -67),
            (6.3, -69),
            (7, -73),
            (8, -77),
            (9, -80),
            (10, -82),
        ),
        esr=3.5e-3,
        esr_source=_YAGEO.replace("+/-1.5 points", "+/-15 %")
        + ": about 4.6 / 3.5 / 3.4 mOhm at 100 kHz / 500 kHz / 1 MHz",
        tol=0.20,
        nominal=22e-6,
        rated=10,
    ),
    "CL10A106KP8NNNC": CapData(
        _curve(
            _SAMSUNG,
            "maker",
            (0, 0),
            (1, -10.88),
            (1.2, -15.21),
            (1.8, -28.86),
            (2, -33.04),
            (2.5, -42.51),
            (3, -51.15),
            (3.3, -55.71),
            (4, -63.55),
            (5, -71.71),
            (6, -77.48),
            (7, -81.60),
            (8, -84.71),
            (9, -86.90),
            (10, -88.79),
        ),
        esr=3.58e-3,
        esr_source=_SAMSUNG + ": 8.09 / 3.58 / 3.17 mOhm at 100 kHz / 500 kHz / 1 MHz",
        tol=0.10,
        nominal=10e-6,
        rated=10,
    ),
    # The +/-20 % part of the same series.  Its own product page (read 2026-11-30) carries the
    # characteristic data under its own part number, and every figure of it (DC bias, |Z|, R) is the
    # K part's to the last printed digit: the two differ in the tolerance of the zero-bias value only.
    "CL10A106MP8NNNC": CapData(
        _curve(
            _SAMSUNG,
            "maker",
            (0, 0),
            (1, -10.88),
            (1.2, -15.21),
            (1.8, -28.86),
            (2, -33.04),
            (2.5, -42.51),
            (3, -51.15),
            (3.3, -55.71),
            (4, -63.55),
            (5, -71.71),
            (6, -77.48),
            (7, -81.60),
            (8, -84.71),
            (9, -86.90),
            (10, -88.79),
        ),
        esr=3.58e-3,
        esr_source=_SAMSUNG + ": 8.09 / 3.58 / 3.17 mOhm at 100 kHz / 500 kHz / 1 MHz",
        tol=0.20,
        nominal=10e-6,
        rated=10,
    ),
    "CL21B106KOQNNNE": CapData(
        _curve(
            _SAMSUNG,
            "maker",
            (0, 0),
            (1.6, -7.49),
            (3.2, -28.02),
            (4, -37.98),
            (4.8, -46.55),
            (5.5, -52.79),
            (6.4, -59.44),
            (8, -68.25),
            (9.6, -74.70),
            (11.2, -78.12),
            (12.8, -81.01),
            (14.4, -83.79),
            (16, -86.62),
        ),
        esr=3.47e-3,
        esr_source=_SAMSUNG + ": 7.03 / 3.47 / 3.24 mOhm at 100 kHz / 500 kHz / 1 MHz",
        tol=0.10,
        nominal=10e-6,
        rated=16,
    ),
    "CL10A106MA8NRNC": CapData(
        _curve(
            _SAMSUNG,
            "maker",
            (0, 0),
            (1.2, -5.76),
            (1.8, -12.95),
            (2.5, -22.59),
            (3.3, -33.98),
            (5, -52.85),
            (6.25, -62.39),
            (7.5, -69.27),
            (10, -78.32),
            (12, -82.33),
            (12.5, -83.24),
            (15, -87.03),
            (17.5, -89.38),
            (20, -90.79),
            (22.5, -91.90),
            (25, -93.10),
        ),
        esr=2.73e-3,
        esr_source=_SAMSUNG + ": 5.85 / 2.73 / 2.60 mOhm at 100 kHz / 500 kHz / 1 MHz",
        tol=0.20,
        nominal=10e-6,
        rated=25,
    ),
    "CL10A226MP8NUNE": CapData(
        _curve(
            _SAMSUNG,
            "maker",
            (0, 0),
            (1, -8.79),
            (1.2, -12.97),
            (1.8, -26.30),
            (2, -30.37),
            (2.5, -39.58),
            (3, -47.99),
            (3.3, -52.47),
            (4, -60.37),
            (5, -68.69),
            (6, -74.61),
            (7, -78.96),
            (7.5, -80.76),
            (8, -82.34),
            (9, -84.81),
            (10, -86.98),
        ),
        esr=2.97e-3,
        esr_source=_SAMSUNG + ": 5.01 / 2.97 / 2.97 mOhm at 100 kHz / 500 kHz / 1 MHz",
        tol=0.20,
        nominal=22e-6,
        rated=10,
    ),
    # Read 2026-12-04 from the JSON behind SimSurfing's "C-DC bias > Cap Change" chart ("Precise"
    # model, 201 points 0 to 10 V; data update 11/27/2026).  SimSurfing's own 0 V figure is 22.68 uF,
    # so its absolute values (9.19 uF at 3.3 V, 5.72 uF at 5 V) sit 3 % above nominal times this curve.
    "GRM187R61A226ME15D": CapData(
        _curve(
            _MURATA.replace("AC 0.5 Vrms", "AC 0.5 Vrms, 120 Hz"),
            "maker",
            (0, 0),
            (1, -12.14),
            (1.2, -16.79),
            (1.8, -31.39),
            (2.5, -46.53),
            (3.3, -59.48),
            (4, -67.36),
            (5, -74.77),
            (6, -79.53),
            (8, -85.82),
            (10, -89.13),
        ),
        tol=0.20,
        nominal=22e-6,
        rated=10,
        note="no ESR read; the ceramic default is used",
    ),
    # YAGEO publishes whole-volt points only (the product page's chart plots these 11).  The
    # +/-20 % CC0603MRX5R6BB106 returns the same 11 figures to the last digit.
    "CC0603KRX5R6BB106": CapData(
        _curve(
            "YAGEO Group product page data of the part (vbias_values from search.kemet.com/sim/plot/<part>;"
            " typical, simulated from measured samples, 25 degC, 1 Vrms reference)",
            "maker",
            (0, 0),
            (1, -4.74),
            (2, -21.95),
            (3, -40.00),
            (4, -53.24),
            (5, -62.61),
            (6, -69.44),
            (7, -74.56),
            (8, -79.28),
            (9, -81.93),
            (10, -84.05),
        ),
        tol=0.10,
        nominal=10e-6,
        rated=10,
        note="no ESR read; the ceramic default is used",
    ),
    "GMC21X7S226M10NT": CapData(
        None,
        tol=0.20,
        nominal=22e-6,
        rated=10,
        note="Cal-Chip publishes no DC-bias or ESR data for the GMC series: the generic curve is used",
    ),
    "UMK212BB7225KG-T": CapData(
        _curve(
            _TY,
            "maker",
            (0, 0),
            (5, -23.27),
            (10, -58.53),
            (15, -74.53),
            (20, -81.93),
            (24, -85.08),
            (25, -85.72),
            (30, -88.23),
            (35, -89.97),
            (40, -91.21),
            (45, -92.13),
            (50, -92.85),
        ),
        esr=7.26e-3,
        esr_source=_TY + ": 12.3 / 7.26 / 6.88 mOhm at 100 kHz / 500 kHz / 1 MHz",
        tol=0.10,
        nominal=2.2e-6,
        rated=50,
    ),
    "C1206C474K1RACTU": CapData(
        _curve(
            _KEMET,
            "maker",
            (0, 0),
            (5, -0.36),
            (10, -1.43),
            (15, -3.22),
            (20, -5.72),
            (25, -8.94),
            (30, -12.87),
            (40, -25.20),
            (50, -40.16),
            (60, -50.13),
            (70, -57.26),
            (80, -62.60),
            (90, -66.76),
            (99, -69.78),
        ),
        esr=16.8e-3,
        esr_source=_KEMET + ": 50.1 / 16.8 / 12.6 mOhm at 100 kHz / 500 kHz / 1 MHz",
        tol=0.10,
        nominal=470e-9,
        rated=100,
    ),
    "EMK107ABJ475KA-T": CapData(
        _curve(
            _TY,
            "maker",
            (0, 0),
            (1, -2.66),
            (2, -16.60),
            (3.3, -37.13),
            (4, -45.99),
            (5, -57.25),
            (6.3, -66.50),
            (8, -74.62),
            (10, -80.87),
            (12, -85.06),
            (16, -89.92),
        ),
        esr=5.89e-3,
        esr_source=_TY + ": 9.46 / 5.89 / 5.67 mOhm at 100 kHz / 500 kHz / 1 MHz",
        tol=0.10,
        nominal=4.7e-6,
        rated=16,
    ),
    "CGA3E1X7R1E105K080AC": CapData(
        _curve(
            _TDK,
            "maker",
            (0, 0),
            (1.25, 0.6),
            (2.0, -0.3),
            (2.5, -1.8),
            (3.15, -4.2),
            (4.0, -7.6),
            (5.0, -12.5),
            (6.3, -19.4),
            (8.0, -28.7),
            (10, -39.0),
            (12.5, -50.0),
            (16, -61.5),
            (25, -77.3),
        ),
        esr=8.84e-3,
        esr_source=_TDK + ": 26.6 / 8.84 / 6.33 mOhm at 100 kHz / 500 kHz / 1 MHz",
        tol=0.10,
        nominal=1e-6,
        rated=25,
    ),
    "885012207092": CapData(
        None,
        tol=0.10,
        nominal=10e-9,
        rated=50,
        note="Wurth data sheet 885012207092 (WCAP-CSGP, X7R0805103K050DFCT10000): 10 nF +/-10 % 50 V X7R 0805",
    ),
    "EEE-FK1H221P": CapData(
        None,
        esr=0.18,
        esr_max=0.18,
        esr_source="Panasonic FK series data sheet ABA0000C1181: impedance 0.18 Ohm max at 100 kHz, +20 degC (no ESR and no typical value given; the limit is used)",
        tol=0.20,
        nominal=220e-6,
        rated=50,
        ripple=0.67,
        note="ripple current 670 mA rms at 100 kHz, 105 degC; impedance ratio Z(-25 degC)/Z(20 degC) = 2 at 120 Hz",
    ),
    "25SVPF330M": CapData(
        None,
        esr=8.5e-3,
        esr_max=14e-3,
        esr_source="Panasonic SVPF data sheet AAB8000C177: ESR 14 mOhm max (100 kHz to 300 kHz, 20 degC); typical 8.5 / 8.1 / 8.5 mOhm at 100 kHz / 500 kHz / 1 MHz from Panasonic's characteristic viewer",
        tol=0.20,
        nominal=330e-6,
        rated=25,
        ripple=5.0,
        note="ripple current 5 A rms at 100 kHz, 105 degC; ESL about 5.7 nH",
    ),
}

INDUCTORS: dict[str, InductorData] = {
    "74436410220": InductorData(
        1.31e-3,
        1.44e-3,
        isat=85.0,
        irms=36.0,
        srf=32.8e6,
        tol=0.15,
        isat_drop=0.1,
        source="Wurth 74436410220 (WE-HCF 2815) data sheet: 2.2 uH +/-15 %, RDC 1.31 mOhm typ / 1.44 max, IR 36 A (50 K rise), ISAT 85 A (10 % drop), fres 32.8 MHz",
    ),
    "IHLP4040DZER2R2M01": InductorData(
        8.2e-3,
        9.0e-3,
        isat=25.6,
        irms=12.0,
        tol=0.20,
        isat_drop=0.2,
        source="Vishay IHLP-4040DZ-01 data sheet: 2.2 uH +/-20 %, DCR 8.2 mOhm typ / 9.0 max, heat rating current 12 A, saturation current 25.6 A; saturation current: about 20 % inductance drop (the data sheet's note)",
    ),
    "IHLP4040DZER1R5M01": InductorData(
        5.3e-3,
        5.8e-3,
        isat=27.5,
        irms=15.0,
        tol=0.20,
        isat_drop=0.2,
        source="Vishay IHLP-4040DZ-01 data sheet: 1.5 uH +/-20 %, DCR 5.3 mOhm typ / 5.8 max, heat rating current 15 A, saturation current 27.5 A; saturation current: about 20 % inductance drop (the data sheet's note)",
    ),
    # Same case, two series: the -01 keeps its inductance to twice the current, the -11 has the lower resistance.
    "IHLP6767GZER3R3M01": InductorData(
        3.68e-3,
        3.88e-3,
        isat=54.0,
        irms=28.0,
        tol=0.20,
        isat_drop=0.2,
        source="Vishay IHLP-6767GZ-01 data sheet (document 34000): 3.3 uH +/-20 %, DCR 3.68 mOhm typ / 3.88 max, heat rating current 28 A (40 K rise), saturation current 54 A (inductance down 20 %); no SRF in the table",
    ),
    "IHLP6767GZER3R3M11": InductorData(
        2.79e-3,
        2.93e-3,
        isat=27.0,
        irms=35.0,
        srf=16e6,
        tol=0.20,
        isat_drop=0.2,
        source="Vishay IHLP-6767GZ-11 data sheet (document 34282): 3.3 uH +/-20 %, DCR 2.79 mOhm typ / 2.93 max, heat rating current 35 A (40 K rise), saturation current 27 A (inductance down 20 %), SRF 16 MHz",
    ),
    "74438356010": InductorData(
        12e-3,
        15e-3,
        isat=5.3,
        irms=7.2,
        srf=55e6,
        tol=0.20,
        isat_drop=0.1,
        source="Wurth 74438356010 (WE-MAPI 4020) data sheet: 1 uH +/-20 %, RDC 12 mOhm typ / 15 max, ISAT 5.3 A (10 % drop) / 11.5 A (30 % drop), fres 55 MHz",
    ),
    "74438357010": InductorData(
        11.6e-3,
        13.5e-3,
        isat=6.2,
        irms=10.25,
        srf=59e6,
        tol=0.20,
        isat_drop=0.1,
        source="Wurth 74438357010 (WE-MAPI 4030) data sheet rev 003.002: 1 uH +/-20 %, RDC 11.6 mOhm typ / 13.5 max, IRP 10.25 A (40 K rise), ISAT 6.2 A (10 % drop) / 12.5 A (30 % drop), fres 59 MHz",
    ),
    "ADL32VHC-150M": InductorData(
        0.5,
        0.63,
        isat=0.75,
        irms=0.62,
        srf=90e6,
        tol=0.20,
        source="TDK ADL32VHC (B82782L) data sheet: 15 uH +/-20 % at 100 kHz, RDC 0.63 Ohm max (typical not given; 0.5 Ohm assumed), fres 90 MHz typ, "
        "Isat 750 mA (30 % drop), Itemp 700 / 620 / 500 mA at 25 / 105 / 125 degC ambient; impedance chart IND2026-5 read by eye (+/-10 %), it ends at 1 GHz",
        rf=RfInductor(
            7.174e-6,
            7.92e-6,
            2208.0,
            0.307e-12,
            1e9,
            (
                (1e6, 92.5),
                (1e7, 940.0),
                (3e7, 3100.0),
                (5e7, 5050.0),
                (7e7, 9070.0),
                (9.05e7, 15700.0),
                (2e8, 3770.0),
                (5e8, 1020.0),
                (1e9, 505.0),
            ),
            0.075,
        ),
    ),
    "ADL2012-1R5M-T01": InductorData(
        0.17,
        0.21,
        isat=1.2,
        irms=0.88,
        srf=450e6,
        tol=0.20,
        source="TDK ADL2012 data sheet (inductor_automotive_decoupling_adl2012_en, 2021-08-23): 1.5 uH +/-20 % at 1 MHz, DC resistance 0.21 Ohm max "
        "(typical not given; 0.17 Ohm assumed), self-resonance 450 MHz typ, Isat 1200 mA (30 % drop), Itemp 880 / 620 mA at 85 / 105 degC; "
        "impedance chart taken from the page's vector data, it ends at 3 GHz",
        rf=RfInductor(
            0.9745e-6,
            0.4409e-6,
            385.1,
            0.1197e-12,
            4945.0,
            (
                (1e6, 9.0),
                (2e6, 17.9),
                (5e6, 44.2),
                (1e7, 88.2),
                (2e7, 178.7),
                (5e7, 432.0),
                (1e8, 797.0),
                (2e8, 1593.0),
                (3e8, 2672.0),
                (4e8, 3706.0),
                (4.79e8, 4069.0),
                (7e8, 2720.0),
                (1e9, 1653.0),
                (1.5e9, 969.0),
                (2e9, 694.0),
                (2.9e9, 446.0),
            ),
            0.051,
        ),
    ),
}

# Generic curves, used only when a part number has no entry: (V / V rated) -> fraction.
_GENERIC_X = (0.0, 0.25, 0.5, 0.75, 1.0)
_GENERIC_HIGH_CV = (1.0, 0.82, 0.58, 0.40, 0.28)  # >= 1 uF class II in 1210 and smaller
_GENERIC_LOW_CV = (1.0, 0.97, 0.90, 0.82, 0.75)  # < 1 uF class II


def is_class2(val: Value) -> bool:
    """True for ceramic dielectrics that lose capacitance with DC bias."""
    return val.unit == "F" and (val.dielectric or "").upper() in (
        "X5R",
        "X6S",
        "X7R",
        "X7S",
        "X7T",
        "Y5V",
    )


def lookup(part: Part) -> CapData | None:
    return CAPS.get(part.mpn)


def tolerance(part: Part, val: Value) -> float:
    """Tolerance of a capacitor as a fraction: the manufacturer's where known, else the value text's."""
    data = lookup(part)
    if data and data.tol is not None:
        return data.tol
    return val.tol if val.tol is not None else 0.2


def bias_curve(part: Part, val: Value) -> BiasCurve | None:
    """DC-bias curve of a capacitor, the generic one when the part has no data."""
    if not is_class2(val):
        return None
    data = lookup(part)
    if data and data.bias:
        return data.bias
    rated = val.voltage or 0.0
    if rated <= 0:
        return None
    shape = _GENERIC_HIGH_CV if val.nominal >= 1e-6 else _GENERIC_LOW_CV
    return BiasCurve(
        tuple(x * rated for x in _GENERIC_X),
        shape,
        f"generic {val.dielectric} curve, no data for {part.mpn or part.value}",
        "generic",
    )


def bias_factor(part: Part, val: Value, vdc: float) -> tuple[float, str]:
    """Fraction of the capacitance left at ``vdc`` and where the number comes from."""
    curve = bias_curve(part, val)
    if curve is None or vdc == 0:
        return 1.0, "no DC-bias loss"
    return curve.at(vdc), f"{curve.source} ({curve.kind})"


def charge_curve(
    part: Part, val: Value, c0: float, points: int = 25
) -> tuple[list[float], list[float]]:
    """Charge versus voltage for a capacitor of zero-bias value ``c0``, both polarities.

    The integral of C(V) dV, for a behavioural capacitor ``Q = pwl(v, ...)``.
    """
    curve = bias_curve(part, val)
    vmax = (val.voltage or 50.0) * 1.3
    v = np.linspace(0.0, vmax, points)
    frac = (
        np.ones_like(v) if curve is None else np.interp(v, curve.volts, curve.fraction)
    )
    q = (
        np.concatenate(([0.0], np.cumsum(0.5 * (frac[1:] + frac[:-1]) * np.diff(v))))
        * c0
    )
    volts = [-x for x in v[:0:-1]] + list(v)
    charge = [-x for x in q[:0:-1]] + list(q)
    return [float(x) for x in volts], [float(x) for x in charge]


# Series inductance per capacitor.  Assumed: neither value is from a data sheet of the parts on a board.
# 0.5 nH is a usual figure for an 0402 to 0805 ceramic on its pads; 5.7 nH for a polymer or electrolytic can.
ESL = {"ceramic": 0.5e-9, "polymer": 5.7e-9, "electrolytic": 5e-9}


def esl(val: Value) -> float:
    """Assumed series inductance of a capacitor, by its kind (``ESL``)."""
    return ESL[
        (
            "polymer"
            if val.dielectric == "polymer"
            else ("ceramic" if val.dielectric else "electrolytic")
        )
    ]


def esr(part: Part, val: Value) -> float:
    """Series resistance used for a capacitor.

    From the part's data when there is any.  Otherwise typical figures:
    3 mOhm for ceramics of 1 uF and more (near the regulators' switching
    frequencies), 30 mOhm from 10 nF up (near their own resonance), none
    below that, where the ESR does not matter in these simulations.
    """
    data = lookup(part)
    if data and data.esr is not None:
        return data.esr
    if val.dielectric == "polymer":
        return 0.015
    if val.dielectric is None and val.nominal >= 47e-6:
        return 0.2  # aluminium electrolytic without data
    if val.nominal >= 1e-6:
        return 0.003
    return 0.03 if val.nominal >= 10e-9 else 0.0


def inductor(part: Part) -> InductorData | None:
    return INDUCTORS.get(part.mpn)


def inductor_dcr(part: Part) -> float:
    """DC resistance used for an inductor (1 mOhm when the part has no data)."""
    data = inductor(part)
    return data.dcr if data else 1e-3


# Ferrite beads: (DC resistance max, rated current) by part number prefix.
_FERRITES = {
    "BLM18KG601SN1": (
        0.15,
        1.3,
        "Murata BLM18KG601SN1: 600 Ohm at 100 MHz, 0.15 Ohm max DC resistance, 1.3 A",
    ),
}


def ferrite(part: Part, z100: float) -> tuple[float, float, float]:
    """A ferrite bead as (DC resistance, inductance, parallel resistance).

    The value text gives the impedance at 100 MHz, where a bead is mostly
    resistive: R = that impedance, with an inductance whose reactance equals
    it at 30 MHz (the usual shape of a wide-band bead).  Good for the DC
    drop and for damping estimates below 100 MHz, not for EMI predictions.
    """
    dcr = 0.2
    for prefix, (r, _amps, _doc) in _FERRITES.items():
        if (part.mpn or "").upper().startswith(prefix):
            dcr = r
    return dcr, z100 / (2 * math.pi * 30e6), z100
