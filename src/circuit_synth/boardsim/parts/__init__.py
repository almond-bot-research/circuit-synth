"""Part models that ship with circuit-synth.

One module per part or part family.  A module registers its models with
:func:`~.base.register`; :func:`find` returns the model for a component of a
netlist by matching the manufacturer part number (or, failing that, the
value) against the model's patterns.

Models from outside circuit-synth (a model repository, a design's own folder)
are loaded from the directories in ``CS_SIM_MODEL_PATH`` (``os.pathsep``
separated) and from any directory passed to :func:`load_path`. Every
``model.py`` under such a directory is imported as the module ``model`` of a
package made of its folder, so it can import a sibling ``pins.py`` with
``from . import pins``; it imports circuit-synth by absolute name
(``from circuit_synth.boardsim.parts.base import PartModel, register``). The
models that ship with circuit-synth are registered first and win when both
match a part.
"""

from __future__ import annotations

import hashlib
import importlib
import importlib.util
import os
import pkgutil
import sys
import types
from pathlib import Path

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
_external: dict[Path, str] = {}  # model.py -> module name, for every external model imported
EXTERNAL_PACKAGE = "cs_sim_models"


def load_all() -> None:
    """Import every model module once (built-in, then ``CS_SIM_MODEL_PATH``)."""
    global _loaded
    if _loaded:
        return
    _loaded = True
    for info in pkgutil.iter_modules(__path__):
        if info.name not in ("base",):
            importlib.import_module(f"{__name__}.{info.name}")
    for entry in os.environ.get("CS_SIM_MODEL_PATH", "").split(os.pathsep):
        if entry.strip():
            load_path(entry.strip())


def load_path(path: str | os.PathLike) -> list[str]:
    """Import every ``model.py`` under ``path`` (once each); returns the module names imported."""
    load_all()
    root = Path(path).expanduser().resolve()
    if not root.exists():
        raise FileNotFoundError(f"sim model path does not exist: {root}")
    files = [root] if root.is_file() else sorted(root.rglob("model.py"))
    if EXTERNAL_PACKAGE not in sys.modules:
        top = types.ModuleType(EXTERNAL_PACKAGE)
        top.__path__ = []  # namespace for external model packages
        sys.modules[EXTERNAL_PACKAGE] = top
    out = []
    for f in files:
        if f in _external or any(part.startswith((".", "_")) for part in f.relative_to(root.parent).parts[:-1]):
            continue
        slug = "m_" + hashlib.sha1(str(f.parent).encode()).hexdigest()[:12]
        pkg_name = f"{EXTERNAL_PACKAGE}.{slug}"
        pkg = types.ModuleType(pkg_name)
        pkg.__path__ = [str(f.parent)]
        pkg.__file__ = str(f.parent / "__init__.py")
        sys.modules[pkg_name] = pkg
        name = f"{pkg_name}.model"
        spec = importlib.util.spec_from_file_location(name, f)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        try:
            spec.loader.exec_module(mod)
        except Exception as e:
            sys.modules.pop(name, None)
            raise ImportError(f"sim model {f}: {e}") from e
        _external[f] = name
        out.append(name)
    return out


def external_models() -> dict[str, str]:
    """``{model.py path: module name}`` of the external models imported so far."""
    return {str(k): v for k, v in _external.items()}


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
    "external_models",
    "find",
    "load_path",
    "register",
]
