"""A design's simulation settings (``sim/board.toml``).

The file holds only what the netlist cannot know: the range of the input
supply, what the outside world can put on a connector pin, the order in
which the rails come up, the load each consumer draws, and what the design
intends (an I2C address, a current limit), each with the document it comes
from.  Component values and connections are never repeated here.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class External:
    """What can drive a net from outside the board."""

    net: str
    vmax: float
    vmin: float = 0.0
    source: str = ""
    drives: bool = True  # False: the pin only loads the net
    seq: str = ""  # sequencing group; empty: can be present at any time
    supply: bool = (
        False  # True: a supply arriving on a connector (USB VBUS from a host), treated as a rail
    )
    vnom: float | None = None


@dataclass
class Config:
    """Parsed ``board.toml``."""

    path: Path
    netlist: Path
    title: str = ""
    inputs: dict[str, dict[str, Any]] = field(
        default_factory=dict
    )  # net -> {min, nom, max, source}
    externals: dict[str, External] = field(default_factory=dict)
    sequence: list[str] = field(default_factory=list)  # groups, first up first
    sequence_rails: dict[str, str] = field(default_factory=dict)  # rail net -> group
    loads: list[dict[str, Any]] = field(default_factory=list)
    expect: dict[str, dict[str, Any]] = field(
        default_factory=dict
    )  # address -> {fact: value, source: text}
    waive: list[dict[str, Any]] = field(default_factory=list)  # {check, match, reason}
    i2c: dict[str, dict[str, Any]] = field(
        default_factory=dict
    )  # bus name -> {scl, sda, speed, trace_pf, ...}
    rails: dict[str, dict[str, Any]] = field(
        default_factory=dict
    )  # net -> {min, nom, max, source, made_by, from, ...}: rails of parts without a model
    raw: dict[str, Any] = field(default_factory=dict)

    @property
    def design_dir(self) -> Path:
        return self.path.parent.parent

    def group_index(self, group: str) -> int:
        """Position of a sequencing group; unknown groups count as always on."""
        return self.sequence.index(group) if group in self.sequence else -1

    def waiver(self, check: str, text: str) -> str | None:
        """Reason of the waiver that covers this result, if any."""
        for item in self.waive:
            if item.get("check") in (check, "*") and item.get("match", "") in text:
                return item.get("reason", "waived")
        return None


def _rails(path: Path, table: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """``[rails.<net>]``: what a part without a model makes, each with min, max and a source."""
    for net, item in table.items():
        missing = [k for k in ("min", "max", "source") if k not in item]
        if missing:
            raise ValueError(f"{path}: [rails.{net}] needs {', '.join(missing)}")
        if float(item["min"]) > float(item.get("nom", item["min"])) or float(
            item.get("nom", item["max"])
        ) > float(item["max"]):
            raise ValueError(f"{path}: [rails.{net}] needs min <= nom <= max")
    return dict(table)


def find(design_dir: str | Path) -> Path:
    """The ``board.toml`` of a design directory (or the file itself)."""
    path = Path(design_dir)
    if path.is_file():
        return path
    for candidate in (path / "sim" / "board.toml", path / "board.toml"):
        if candidate.exists():
            return candidate
    raise FileNotFoundError(f"no sim/board.toml in {path}; see docs/BOARD_SIM.md")


def load(design_dir: str | Path) -> Config:
    """Read a design's ``sim/board.toml``."""
    path = find(design_dir)
    raw = tomllib.loads(path.read_text())
    netlist = (path.parent / raw.get("netlist", "")).resolve()
    if not netlist.is_file():
        raise FileNotFoundError(
            f"{path}: netlist {netlist} not found; run `cs build` first"
        )
    externals = {}
    for net, item in raw.get("externals", {}).items():
        externals[net] = External(
            net,
            float(item["max"]),
            float(item.get("min", 0.0)),
            item.get("source", ""),
            bool(item.get("drives", True)),
            item.get("seq", ""),
            bool(item.get("supply", False)),
            float(item["nom"]) if "nom" in item else None,
        )
    seq = raw.get("sequence", {})
    return Config(
        path=path,
        netlist=netlist,
        title=raw.get("title", ""),
        inputs=raw.get("inputs", {}),
        externals=externals,
        sequence=list(seq.get("order", [])),
        sequence_rails=dict(seq.get("rails", {})),
        loads=list(raw.get("loads", [])),
        expect=raw.get("expect", {}),
        waive=list(raw.get("waive", [])),
        i2c=raw.get("i2c", {}),
        rails=_rails(path, raw.get("rails", {})),
        raw=raw,
    )
