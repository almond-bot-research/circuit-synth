"""Component values as the netlist states them.

``cs build`` writes a part's value as text, e.g. ``"10kΩ ±1% 100mW"``,
``"100nF ±10% 50V X7R"``, ``"2.2µH 36A"`` or ``"2mΩ 1% 3W"``.  This module
turns that text into numbers (value, tolerance, ratings) so that checks and
simulations take the values from the design.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .netlist import Part

_SI = {
    "f": 1e-15,
    "p": 1e-12,
    "n": 1e-9,
    "u": 1e-6,
    "µ": 1e-6,
    "μ": 1e-6,
    "m": 1e-3,
    "": 1.0,
    "k": 1e3,
    "K": 1e3,
    "M": 1e6,
    "G": 1e9,
}
_NUM = r"(\d+(?:\.\d+)?)"
_MAIN = re.compile(rf"^{_NUM}\s*([fpnuµμmkKMG]?)\s*(Ω|R|ohm|F|H|Hz)\b", re.IGNORECASE)
_TOL = re.compile(rf"(?:±\s*)?{_NUM}\s*%")
_RATING = re.compile(rf"{_NUM}\s*([fpnuµμmkKMG]?)(V|W|A)\b")
_DIELECTRIC = re.compile(
    r"\b(C0G|NP0|X5R|X6S|X7R|X7S|X7T|X8R|Y5V|polymer)\b", re.IGNORECASE
)
_LOAD_C = re.compile(rf"{_NUM}\s*pF")

UNIT_OF_PREFIX = {"R": "ohm", "C": "F", "L": "H", "Y": "Hz"}

# Tolerance letters used in manufacturer part numbers of capacitors.
_TOL_LETTER = {"F": 0.01, "G": 0.02, "J": 0.05, "K": 0.10, "M": 0.20}


@dataclass(frozen=True)
class Value:
    """A parsed component value.

    ``tol`` is the fractional tolerance (0.01 for 1 %); ``tol_source`` says
    where it came from: the value text, the part number, or an assumption.
    """

    nominal: float
    unit: str  # "ohm", "F", "H" or "Hz"
    tol: float
    tol_source: str
    voltage: float | None = None
    power: float | None = None
    current: float | None = None
    dielectric: str | None = None
    load_c: float | None = None  # crystals: specified load capacitance
    text: str = ""

    @property
    def lo(self) -> float:
        return self.nominal * (1 - self.tol)

    @property
    def hi(self) -> float:
        return self.nominal * (1 + self.tol)


class ValueError_(ValueError):
    """A value text that cannot be read."""


def _mpn_tolerance(mpn: str, nominal: float) -> float | None:
    """Capacitance tolerance from the letter after the capacitance code in an MPN."""
    if not mpn or nominal <= 0:
        return None
    pf = nominal * 1e12
    exp = 0
    while pf >= 100:
        pf /= 10
        exp += 1
    code = f"{round(pf):02d}{exp}"
    m = re.search(rf"{code}([FGJKM])", mpn)
    if m:
        return _TOL_LETTER[m.group(1)]
    m = re.match(
        r"CC\d{4}([FGJKM])", mpn
    )  # YAGEO: tolerance letter follows the case size
    if m and mpn.endswith(code):
        return _TOL_LETTER[m.group(1)]
    return None


def parse(text: str, prefix: str = "", mpn: str = "") -> Value:
    """Parse a value text.  ``prefix`` (R, C, L, Y) names the unit when the text does not."""
    text = text.strip()
    m = _MAIN.match(text)
    if not m:
        raise ValueError_(f"cannot read a value from {text!r}")
    unit = {"ω": "ohm", "r": "ohm", "ohm": "ohm", "f": "F", "h": "H", "hz": "Hz"}[
        m.group(3).lower()
    ]
    scale = m.group(2)
    if scale == "M" and unit == "F":
        scale = "m"
    nominal = float(m.group(1)) * _SI[scale]
    if prefix and UNIT_OF_PREFIX.get(prefix[:1]) not in (None, unit):
        raise ValueError_(f"{text!r} is not a value for a {prefix} part")
    rest = text[m.end() :]
    ratings: dict[str, float] = {}
    for r in _RATING.finditer(rest):
        ratings.setdefault(r.group(3), float(r.group(1)) * _SI[r.group(2)])
    diel = _DIELECTRIC.search(rest)
    dielectric = diel.group(1).upper().replace("NP0", "C0G") if diel else None
    if dielectric == "POLYMER":
        dielectric = "polymer"
    tol_m = _TOL.search(rest)
    if tol_m:
        tol, source = float(tol_m.group(1)) / 100, "value text"
    elif unit == "F" and _mpn_tolerance(mpn, nominal) is not None:
        tol, source = _mpn_tolerance(mpn, nominal), "part number"  # type: ignore[assignment]
    elif unit == "ohm":
        tol, source = (0.0, "0 ohm link") if nominal == 0 else (0.01, "assumed 1 %")
    elif unit == "F":
        tol = 0.05 if dielectric == "C0G" else 0.20
        source = f"assumed {tol * 100:.0f} %"
    elif unit == "H":
        tol, source = 0.20, "assumed 20 %"
    else:
        tol, source = 0.0, "not stated"
    load = _LOAD_C.search(rest) if unit == "Hz" else None
    return Value(
        nominal=nominal,
        unit=unit,
        tol=tol,
        tol_source=source,
        voltage=ratings.get("V"),
        power=ratings.get("W"),
        current=ratings.get("A"),
        dielectric=dielectric,
        load_c=float(load.group(1)) * 1e-12 if load else None,
        text=text,
    )


def of(part: Part) -> Value:
    """Value of a passive component of the netlist."""
    return parse(part.value, part.prefix, part.mpn)


def try_of(part: Part) -> Value | None:
    """Value of a component, or None when its text is not a value (ICs, connectors)."""
    try:
        return of(part)
    except ValueError_:
        return None


def fmt(x: float, unit: str = "", digits: int = 3) -> str:
    """Engineering notation: ``fmt(4.7e-9, "F")`` -> ``"4.7 nF"``."""
    if x == 0:
        return f"0 {unit}".strip()
    for scale, sym in (
        (1e9, "G"),
        (1e6, "M"),
        (1e3, "k"),
        (1.0, ""),
        (1e-3, "m"),
        (1e-6, "µ"),
        (1e-9, "n"),
        (1e-12, "p"),
        (1e-15, "f"),
    ):
        if abs(x) >= scale * 0.9995:
            return f"{x / scale:.{digits}g} {sym}{unit}".strip()
    return f"{x:.{digits}g} {unit}".strip()
