"""Which value every toleranced quantity takes in one simulation run.

A :class:`Corner` answers two questions for the deck builder: what is this
resistor, capacitor or inductor inside its tolerance, and what is this model
parameter inside its data sheet spread.  Named corners set them all to one
side; a Monte Carlo corner draws each one independently.

Monte Carlo draws are uniform between the limits.  A data sheet limit is a
guaranteed bound, not a standard deviation, so a uniform draw puts more
weight near the limits than production parts have; the spread of results is
therefore on the wide side.  It is a search for failing combinations, not a
yield prediction.
"""

from __future__ import annotations

import fnmatch
import random
from dataclasses import dataclass, field

from ..parts.base import Param

NOM, LO, HI, MC = "nom", "lo", "hi", "mc"


@dataclass
class Corner:
    """One assignment of tolerances.

    ``passives`` and ``params`` are ``"nom"``, ``"lo"``, ``"hi"`` or ``"mc"``.
    ``overrides`` maps glob patterns to a side or to a number:

    * for a passive the key is its reference or address
      (``"input_protection.c_gate": "hi"``); a number is the value itself in
      SI units;
    * for a model parameter the key is ``"<address>:<parameter>"``
      (``"input_protection.ctrl:i_hgate": "lo"``, ``"*:t_ss": "hi"``).
    """

    name: str = "typ"
    passives: str = NOM
    params: str = NOM
    overrides: dict[str, str | float] = field(default_factory=dict)
    seed: int = 0

    def _override(self, *keys: str) -> str | float | None:
        for pattern, choice in self.overrides.items():
            if any(fnmatch.fnmatchcase(k, pattern) for k in keys if k):
                return choice
        return None

    def _pick(
        self, how: str | float, key: str, lo: float, nom: float, hi: float
    ) -> float:
        if isinstance(how, (int, float)):
            return float(how)
        if how == LO:
            return lo
        if how == HI:
            return hi
        if how == MC:
            return random.Random(f"{self.seed}/{key}").uniform(lo, hi)
        if how in (NOM, "typ"):
            return nom
        raise ValueError(f"corner {self.name}: unknown choice {how!r} for {key}")

    def passive(self, ref: str, address: str, nominal: float, tol: float) -> float:
        """Value of a passive part at this corner."""
        how = self._override(ref, address)
        if how is None:
            how = self.passives
        return self._pick(
            how, address or ref, nominal * (1 - tol), nominal, nominal * (1 + tol)
        )

    def param(self, address: str, key: str, spec: Param) -> float:
        """Value of a model parameter at this corner."""
        how = self._override(f"{address}:{key}")
        if how is None:
            how = self.params
        # a Monte Carlo draw is seeded by the name: a parameter that tracks another shares its draw
        return self._pick(
            how, f"{address}:{spec.tracks or key}", spec.lo, spec.typ, spec.hi
        )

    def describe(self) -> str:
        text = f"{self.name}: passives {self.passives}, model parameters {self.params}"
        if self.overrides:
            text += ", " + ", ".join(f"{k}={v}" for k, v in self.overrides.items())
        if MC in (self.passives, self.params):
            text += f", seed {self.seed}"
        return text


def monte_carlo(runs: int, seed: int = 1, **overrides: str | float) -> list[Corner]:
    """``runs`` corners with every passive and model parameter drawn independently."""
    return [
        Corner(f"mc{i + 1}", MC, MC, dict(overrides), seed * 100003 + i)
        for i in range(runs)
    ]


TYP = Corner("typ")
