"""The board as the generated KiCad netlist describes it.

Every check and every analogue simulation in :mod:`circuit_synth.boardsim`
starts here: components, their values, manufacturer part numbers and the
net on every pin come from the `.net` file that ``cs build`` writes, never
from a table typed in by hand.  A change in the design therefore changes
what is checked and what is simulated.
"""

from __future__ import annotations

import fnmatch
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Iterator

from circuit_synth.fwsim.netlist import _children, _parse, _value

GROUND_NETS = ("GND", "GNDA", "GNDD", "AGND", "DGND", "PGND")


@dataclass
class Pin:
    """One pin of one component."""

    number: str
    name: str  # pin function from the symbol ("EN/UVLO", "~{RESET}", ...)
    net: str

    @property
    def clean_name(self) -> str:
        """Pin function without KiCad's overbar markup: ``~{MR}/NC`` -> ``MR/NC``."""
        return re.sub(r"~\{([^}]*)\}", r"\1", self.name)


@dataclass
class Part:
    """One component of the netlist."""

    ref: str
    value: str
    footprint: str
    address: str  # hierarchical instance path from the Python source ("buck_12v.ctrl")
    manufacturer: str
    mpn: str
    dnp: bool
    sheet: str
    description: str = ""
    pins: dict[str, Pin] = field(default_factory=dict)  # pin number -> Pin

    @property
    def block(self) -> str:
        """Address of the enclosing block ("buck_12v" for "buck_12v.ctrl", "" at top level)."""
        return self.address.rpartition(".")[0]

    @property
    def prefix(self) -> str:
        """Reference designator letters ("R" for "R12")."""
        return re.match(r"[A-Za-z]+", self.ref).group(0)  # type: ignore[union-attr]

    def pin(self, name: str) -> Pin:
        """The single pin with this function name (overbar markup ignored)."""
        hits = self.pins_named(name)
        if len(hits) != 1:
            raise KeyError(
                f"{self.ref} ({self.value}): {len(hits)} pins named {name!r}"
            )
        return hits[0]

    def pins_named(self, name: str) -> list[Pin]:
        """All pins with this function name; a power pin is often on several pads."""
        return [p for p in self.pins.values() if p.clean_name == name or p.name == name]

    def net(self, name: str) -> str:
        """Net on the pin(s) with this function name; they must agree."""
        nets = {p.net for p in self.pins_named(name)}
        if len(nets) != 1:
            raise KeyError(
                f"{self.ref} ({self.value}): pin {name!r} is on nets {sorted(nets)}"
            )
        return nets.pop()

    def nets(self) -> set[str]:
        return {p.net for p in self.pins.values()}

    def other_net(self, net: str) -> str:
        """For a two-terminal part: the net on the other pin."""
        nets = [p.net for p in self.pins.values()]
        if len(nets) != 2 or net not in nets:
            raise KeyError(f"{self.ref} is not a two-terminal part on {net}")
        return nets[1] if nets[0] == net else nets[0]


class Board:
    """Components and nets of one build, with the questions checks ask of them."""

    def __init__(
        self,
        parts: dict[str, Part],
        nets: dict[str, list[tuple[str, str]]],
        path: Path | None = None,
    ):
        self.parts = parts
        self.nets = nets  # net -> [(ref, pin number)]
        self.path = path
        self._by_address = {p.address: p for p in parts.values() if p.address}

    # ------------------------------------------------------------ loading

    @classmethod
    def load(cls, path: str | Path) -> "Board":
        """Read a KiCad netlist (the ``.net`` file ``cs build`` writes next to a layout)."""
        path = Path(path)
        tree = _parse(path.read_text())
        parts: dict[str, Part] = {}
        for comp in _children(_children(tree, "components")[0], "comp"):
            props = {
                _value(p, "name"): _value(p, "value") or ""
                for p in _children(comp, "property")
            }
            fields: dict[str, str] = {}
            for group in _children(comp, "fields"):
                for item in _children(group, "field"):
                    fields[_value(item, "name") or ""] = (
                        item[2] if len(item) > 2 else ""
                    )
            ref = _value(comp, "ref")
            dnp = any(
                str(props.get(k, "")).lower() in ("true", "1", "yes", "dnp")
                for k in ("dnp", "DNP")
            )
            parts[ref] = Part(
                ref=ref,
                value=(_value(comp, "value") or "").strip(),
                footprint=_value(comp, "footprint") or "",
                address=props.get("address", ""),
                manufacturer=props.get("Manufacturer", ""),
                mpn=props.get("Partnumber", ""),
                dnp=dnp,
                sheet=props.get("Sheetname", ""),
                description=fields.get("Description", ""),
            )
        nets: dict[str, list[tuple[str, str]]] = {}
        for net in _children(_children(tree, "nets")[0], "net"):
            name = _value(net, "name")
            nodes = []
            for node in _children(net, "node"):
                ref, number = _value(node, "ref"), _value(node, "pin")
                nodes.append((ref, number))
                parts[ref].pins[number] = Pin(
                    number, _value(node, "pinfunction") or "", name
                )
            nets[name] = nodes
        return cls(parts, nets, path)

    # ------------------------------------------------------------ lookup

    def at(self, address: str) -> Part:
        """The component at this hierarchical address."""
        try:
            return self._by_address[address]
        except KeyError:
            raise KeyError(f"no component at address {address!r}") from None

    def select(self, *patterns: str, dnp: bool = False) -> list[Part]:
        """Components whose address or reference matches any glob pattern."""
        out = []
        for part in self.parts.values():
            if part.dnp and not dnp:
                continue
            if any(
                fnmatch.fnmatchcase(part.address, pat)
                or fnmatch.fnmatchcase(part.ref, pat)
                for pat in patterns
            ):
                out.append(part)
        return out

    def populated(self) -> Iterator[Part]:
        """Components that are assembled (not marked DNP)."""
        return (p for p in self.parts.values() if not p.dnp)

    def on_net(self, net: str, dnp: bool = False) -> list[tuple[Part, Pin]]:
        """(component, pin) for every pin on ``net``."""
        out = []
        for ref, number in self.nets.get(net, []):
            part = self.parts[ref]
            if part.dnp and not dnp:
                continue
            out.append((part, part.pins[number]))
        return out

    def two_terminal(
        self, net: str, prefixes: Iterable[str] = ("R",)
    ) -> list[tuple[Part, str]]:
        """Two-terminal parts on ``net`` with the net on their other pin."""
        out = []
        for part, _pin in self.on_net(net):
            if part.prefix in prefixes and len(part.pins) == 2:
                nets = [p.net for p in part.pins.values()]
                if nets[0] == nets[1]:
                    continue
                out.append((part, part.other_net(net)))
        return out

    @staticmethod
    def is_ground(net: str) -> bool:
        return net in GROUND_NETS

    @staticmethod
    def is_unconnected(net: str) -> bool:
        return net.startswith("unconnected-")
