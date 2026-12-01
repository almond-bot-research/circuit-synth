"""Part models that ship with circuit-synth.

One module per part or part family.  A module registers its models with
:func:`~.base.register`; :func:`find` returns the model for a component of a
netlist by matching the manufacturer part number (or, failing that, the
value) against the model's patterns.
"""

from __future__ import annotations

import importlib
import pkgutil

from ..netlist import Part
from .base import (
    REGISTRY,
    Fidelity,
    HighSide,
    I2CPort,
    Param,
    PartModel,
    PinSpec,
    RailOut,
    SwitchPath,
    register,
)

_loaded = False


def load_all() -> None:
    """Import every model module once."""
    global _loaded
    if _loaded:
        return
    _loaded = True
    for info in pkgutil.iter_modules(__path__):
        if info.name not in ("base",):
            importlib.import_module(f"{__name__}.{info.name}")


def find(part: Part) -> PartModel | None:
    """The model for a component, or None when circuit-synth has none."""
    load_all()
    return REGISTRY.find(part)


def all_models() -> list[PartModel]:
    load_all()
    return list(REGISTRY.models)


__all__ = [
    "Fidelity",
    "HighSide",
    "I2CPort",
    "Param",
    "PartModel",
    "PinSpec",
    "RailOut",
    "SwitchPath",
    "all_models",
    "find",
    "register",
]
