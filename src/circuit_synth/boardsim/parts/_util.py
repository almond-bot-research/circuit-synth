"""What part models ask of the netlist: the divider on a pin, the capacitor on a pin, a value with its tolerance."""

from __future__ import annotations

from dataclasses import dataclass

from ..netlist import Board, Part
from ..values import Value, fmt, try_of


@dataclass
class Span:
    """A quantity over tolerances."""

    lo: float
    nom: float
    hi: float

    def __iter__(self):
        return iter((self.lo, self.nom, self.hi))

    def text(self, unit: str = "", digits: int = 3) -> str:
        return f"{fmt(self.nom, unit, digits)} ({fmt(self.lo, unit, digits)} to {fmt(self.hi, unit, digits)})"

    def scaled(self, k: float) -> "Span":
        return Span(self.lo * k, self.nom * k, self.hi * k)


def span(val: Value) -> Span:
    return Span(val.lo, val.nominal, val.hi)


def resistors(board: Board, net: str) -> list[tuple[Part, Value, str]]:
    """Resistors on a net: (part, value, net on the other pin)."""
    out = []
    for part, other in board.two_terminal(net, ("R",)):
        val = try_of(part)
        if val is not None and val.unit == "ohm":
            out.append((part, val, other))
    return out


def resistor_to_ground(board: Board, net: str) -> tuple[Part, Value] | None:
    """The single resistor from a net to ground (a programming resistor); None when there is not exactly one."""
    hits = [(p, v) for p, v, other in resistors(board, net) if Board.is_ground(other)]
    return hits[0] if len(hits) == 1 else None


def series_to_ground(
    board: Board, net: str, depth: int = 3
) -> tuple[Span, list[Part]] | None:
    """Resistance from a net to ground through a chain of resistors (20k + 10k); None when there is no single chain."""
    total = Span(0.0, 0.0, 0.0)
    chain: list[Part] = []
    cur = net
    for _ in range(depth):
        nxt = [(p, v, o) for p, v, o in resistors(board, cur) if p not in chain]
        if len(nxt) != 1:
            return None
        part, val, other = nxt[0]
        chain.append(part)
        total = Span(total.lo + val.lo, total.nom + val.nominal, total.hi + val.hi)
        if Board.is_ground(other):
            return total, chain
        cur = other
    return None


@dataclass
class Divider:
    """A resistor divider with its tap on a pin."""

    top: Part
    top_val: Value
    bottom: Part
    bottom_val: Value
    top_net: str  # net at the upper end

    def ratio(self) -> Span:
        """Upper-end voltage per volt at the tap: 1 + Rtop / Rbottom."""
        t, b = self.top_val, self.bottom_val
        return Span(1 + t.lo / b.hi, 1 + t.nominal / b.nominal, 1 + t.hi / b.lo)

    def parallel(self) -> float:
        t, b = self.top_val.nominal, self.bottom_val.nominal
        return t * b / (t + b)

    def describe(self) -> str:
        return f"{self.top.ref} {self.top.value.split()[0]} / {self.bottom.ref} {self.bottom.value.split()[0]}"


def divider(board: Board, tap: str, top_net: str | None = None) -> Divider | None:
    """The divider whose tap is ``tap``: one resistor to ground, one to another net.

    With ``top_net`` the upper resistor must go there; otherwise the tap
    must carry exactly one resistor that does not go to ground.
    """
    res = resistors(board, tap)
    bottoms = [(p, v) for p, v, o in res if Board.is_ground(o)]
    tops = [
        (p, v, o)
        for p, v, o in res
        if not Board.is_ground(o) and (top_net is None or o == top_net)
    ]
    if len(bottoms) != 1 or len(tops) != 1:
        return None
    return Divider(tops[0][0], tops[0][1], bottoms[0][0], bottoms[0][1], tops[0][2])


def caps(
    board: Board, net: str, to: str | None = None
) -> list[tuple[Part, Value, str]]:
    """Capacitors on a net: (part, value, net on the other pin); ``to`` filters on that net ("GND" for ground)."""
    out = []
    for part, other in board.two_terminal(net, ("C",)):
        val = try_of(part)
        if val is None or val.unit != "F":
            continue
        if to is None or other == to or (to == "GND" and Board.is_ground(other)):
            out.append((part, val, other))
    return out


def cap_total(board: Board, net: str, to: str | None = "GND") -> Span:
    """Total capacitance from a net (to ground by default), over the parts' tolerances."""
    items = caps(board, net, to)
    return Span(
        sum(v.lo for _p, v, _o in items),
        sum(v.nominal for _p, v, _o in items),
        sum(v.hi for _p, v, _o in items),
    )


def through(
    board: Board, net: str, prefixes: tuple[str, ...] = ("R", "JP", "L", "FB")
) -> list[tuple[Part, str]]:
    """Two-terminal series parts on a net with the net behind each."""
    return [
        (p, o) for p, o in board.two_terminal(net, prefixes) if not Board.is_ground(o)
    ]


def pin_net(part: Part, name: str) -> str | None:
    """Net on a pin by function name, None when the part has no such pin or it is unconnected."""
    try:
        net = part.net(name)
    except KeyError:
        return None
    return None if Board.is_unconnected(net) else net


def partner(board: Board, net: str, pin_name: str, prefix: str = "Q") -> list[Part]:
    """Parts with a pin of this function on a net (the FET whose gate is on a driver's output)."""
    return [
        p
        for p, pin in board.on_net(net)
        if p.prefix == prefix and pin.clean_name == pin_name
    ]
