"""Static analysis of a board: which net is a supply, and what level every net sits at.

The netlist checks need two things that no single part knows:

* the **rails**: the input supply, what every regulator makes of it (from the
  feedback parts in the netlist), and where a rail goes through a fuse, a
  ferrite, a diode or a load switch;
* the **level of every signal net** when nothing pulls it low: the supply of
  a push-pull driver, or the solution of the resistor network (pull-ups,
  dividers, internal pulls) between the rails.

Both are worked out from the netlist and the part models.  The result is a
steady-state, DC picture: it knows nothing of timing, and it treats every
semiconductor path as open other than a diode from a higher to a lower net,
a signal switch that can be on, and a transistor that switches a rail onto a
net (``PartModel.high_side``): such a net has the level with the transistor on.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np

from .config import Config
from .netlist import Board, Part, Pin
from .parts import find
from .parts.base import (
    DRIVES_HIGH,
    GND,
    NC,
    PASSIVE,
    POWER_IN,
    POWER_OUT,
    HighSide,
    PartModel,
    PinSpec,
    RailOut,
    SwitchPath,
    normalise,
)
from .values import try_of

SERIES_PREFIXES = ("L", "FB", "F", "JP")  # parts a rail passes through unchanged
LINK_OHMS = 1.0  # resistors up to this value are links, not pulls
# Pin names of a converter's switching node: an inductor on such a net is a power stage, not a link.
SWITCH_NODE_PINS = frozenset(
    {"SW", "SW1", "SW2", "LX", "LX1", "LX2", "PH", "VSW", "VREG_LX"}
)
ANODE_PINS = frozenset({"A", "ANODE"})
CATHODE_PINS = frozenset({"K", "C", "KA", "CATHODE"})
# A rectifier without a model: the forward drop the analysis assumes, (lowest, nominal, highest) volts.
BARE_DIODE_DROP = (0.0, 0.5, 1.0)


@dataclass
class Rail:
    """A supply net and its voltage range."""

    net: str
    vmin: float
    vnom: float
    vmax: float
    origin: str  # how it comes about
    source_net: str | None = None
    made_by: str = ""  # reference of the regulator or switch
    seq: str = ""  # sequencing group
    current_limit: tuple[float, float, float] | None = None
    # Paths into this net whose source level is not known (a diode OR with an unknown leg): "D7 from NET".
    missing: list[str] = field(default_factory=list)
    # Set for a rail stated in board.toml ([rails.<net>]) because the part that makes it has no model.
    stated: dict[str, Any] | None = None

    def at(self, how: str) -> float:
        return {"min": self.vmin, "nom": self.vnom, "max": self.vmax}[how]


@dataclass
class Level:
    """The level a net sits at when nothing pulls it low."""

    vmin: float
    vnom: float
    vmax: float
    rails: frozenset[str]  # rails it derives from
    how: str  # "rail", "driver U3.PG", "resistors", "external", "declared"
    weak: float | None = None  # source resistance when set by resistors, ohms
    high_min: float | None = (
        None  # lowest high level: the driver's VOH where the data sheet gives one
    )
    high_nom: float | None = None

    def at(self, how: str) -> float:
        return {"min": self.vmin, "nom": self.vnom, "max": self.vmax}[how]


@dataclass(frozen=True)
class Source:
    """What can pull a net high: a rail, through a driver or a resistor, perhaps behind signal switches."""

    rail: str  # the rail (or a part's internal rail)
    ohms: float  # source resistance; a push-pull driver counts as 50 ohms, a transistor switch as its drop over its current
    text: str
    group: str = (
        ""  # sequencing group from which it drives, when that is not the rail's own
    )
    via: tuple[
        tuple[Part, SwitchPath], ...
    ] = ()  # switch channels between the net and the source, nearest first


@dataclass
class NetUse:
    """Who is on a net, by role."""

    push_pull: list[tuple[Part, Pin, PinSpec]] = field(default_factory=list)
    open_drain: list[tuple[Part, Pin, PinSpec]] = field(default_factory=list)
    readers: list[tuple[Part, Pin, PinSpec]] = field(default_factory=list)
    analog: list[tuple[Part, Pin, PinSpec]] = field(default_factory=list)
    passive: list[tuple[Part, Pin]] = field(
        default_factory=list
    )  # connector contacts, test points, switches
    unknown: list[tuple[Part, Pin]] = field(
        default_factory=list
    )  # semiconductor pins without data


class Analysis:
    """Rails and net levels of a board."""

    def __init__(self, board: Board, config: Config | None = None):
        self.board = board
        self.config = config
        self.rails: dict[str, Rail] = {}
        self.declared: dict[str, tuple[float, float, str]] = (
            {}
        )  # net -> (vmin, vmax, who says so)
        self.notes: list[str] = []
        self._models: dict[str, PartModel | None] = {}
        self._levels: dict[str, Level | None] | None = None
        self._facts: dict[str, dict[str, Any]] = {}
        self._loads: dict[str, tuple[float, float]] = {}
        self._switches: list[tuple[Part, SwitchPath]] | None = None
        self._joined: dict[str, list[tuple[str, Part, SwitchPath]]] | None = None
        self._high: dict[str, list[tuple[Part, HighSide]]] | None = None
        self._off: dict[str, tuple[float | None, list[tuple[Part, HighSide]]]] = {}
        self.internal: dict[str, Rail] = (
            {}
        )  # rails inside parts ("J20:VDD_1V8"), as they are met
        self._makers: dict[str, set[str]] = (
            {}
        )  # rail net -> references of the parts that feed it
        self.across: dict[frozenset[str], tuple[float, str]] = (
            {}
        )  # two nets -> (highest voltage between them, why)
        # Rails stated in board.toml that a part model makes after all: (net, statement, the model's rail).
        self.stated_vs_model: list[tuple[str, dict[str, Any], Rail]] = []
        self._find_rails()

    # ------------------------------------------------------------ parts

    def model(self, part: Part) -> PartModel | None:
        if part.ref not in self._models:
            self._models[part.ref] = find(part)
        return self._models[part.ref]

    def spec(self, part: Part, pin: Pin) -> PinSpec | None:
        model = self.model(part)
        return model.pin_spec(pin, part) if model else None

    def facts(self, part: Part) -> dict[str, Any]:
        """What the netlist configures on this part (cached)."""
        if part.ref not in self._facts:
            model = self.model(part)
            self._facts[part.ref] = model.facts(part, self) if model else {}
        return self._facts[part.ref]

    # ------------------------------------------------------------ rails

    def rail(self, net: str) -> Rail | None:
        if Board.is_ground(net):
            return Rail(net, 0.0, 0.0, 0.0, "ground", seq="")
        return self.rails.get(net) or self.internal.get(net)

    def config_inputs(self) -> set[str]:
        """Nets that board.toml declares as inputs (never remade by a part)."""
        if not self.config:
            return set()
        return set(self.config.inputs) | {
            n for n, e in self.config.externals.items() if e.supply
        }

    def _seq_of(self, net: str, source_net: str | None) -> str:
        if self.config and net in self.config.sequence_rails:
            return self.config.sequence_rails[net]
        if source_net and source_net in self.rails:
            return self.rails[source_net].seq
        return ""

    def _add_rail(self, out: RailOut, made_by: str) -> bool:
        if Board.is_ground(out.net) or Board.is_unconnected(out.net):
            return False
        makers = self._makers.setdefault(out.net, set())
        if made_by in makers:
            return False
        new = Rail(
            out.net,
            out.vmin,
            out.vnom,
            out.vmax,
            out.why,
            out.source_net,
            made_by,
            self._seq_of(out.net, out.source_net),
            out.current_limit,
        )
        old = self.rails.get(out.net)
        if old is None:
            makers.add(made_by)
            self.rails[out.net] = new
            return True
        if old.origin.startswith("input"):
            return False
        if old.stated is not None:
            # A model makes what board.toml stated: the model wins, the statement is compared with it.
            makers.discard(old.made_by or "board.toml")
            makers.add(made_by)
            self.rails[out.net] = new
            self.stated_vs_model.append((out.net, old.stated, new))
            return True
        # Two sources on one net (a diode OR): the higher one wins at every corner and carries the load.
        makers.add(made_by)
        first = new if new.vnom > old.vnom else old
        self.rails[out.net] = Rail(
            out.net,
            max(old.vmin, new.vmin),
            max(old.vnom, new.vnom),
            max(old.vmax, new.vmax),
            f"{old.origin}; or {new.origin}",
            first.source_net,
            first.made_by,
            old.seq or new.seq,
            first.current_limit,
        )
        return True

    def _find_rails(self) -> None:
        if self.config:
            for net, item in self.config.inputs.items():
                if net not in self.board.nets:
                    continue  # a name the netlist does not have: the rails check reports it
                self.rails[net] = Rail(
                    net,
                    float(item["min"]),
                    float(item.get("nom", item["max"])),
                    float(item["max"]),
                    f"input: {item.get('source', 'board.toml')}",
                    seq=self._seq_of(net, None),
                )
            for net, ext in self.config.externals.items():
                # A supply that arrives on a connector (USB VBUS from a host): a rail with its own sequencing group.
                if ext.drives and ext.supply and net in self.board.nets:
                    self.rails[net] = Rail(
                        net,
                        ext.vmin,
                        ext.vnom if ext.vnom is not None else ext.vmax,
                        ext.vmax,
                        f"input from outside: {ext.source}",
                        seq=ext.seq,
                    )
        self._propagate()
        if self.config and self.config.rails:
            # Rails made by parts without a model, as board.toml states them: only where no model made the net.
            added = False
            for net, item in self.config.rails.items():
                if net in self.rails:
                    if self.rails[net].stated is None:
                        self.stated_vs_model.append((net, item, self.rails[net]))
                    continue
                if net not in self.board.nets:
                    continue
                self.rails[net] = self._stated_rail(net, item)
                self._makers.setdefault(net, set()).add(
                    item.get("made_by", "") or "board.toml"
                )
                added = True
            if added:
                self._propagate()
        self._find_missing_legs()

    def _stated_rail(self, net: str, item: dict[str, Any]) -> Rail:
        maker = item.get("made_by", "")
        part = self.board.parts.get(maker) if maker else None
        who = f" (no model of {maker} {part.mpn or part.value})" if part else ""
        rated = item.get("amps_max")
        return Rail(
            net,
            float(item["min"]),
            float(item.get("nom", (float(item["min"]) + float(item["max"])) / 2)),
            float(item["max"]),
            f"stated in board.toml{who}: {item.get('source', '')}",
            item.get("from") or None,
            maker,
            self._seq_of(net, item.get("from")),
            None,
            stated=dict(item),
        )

    def _propagate(self) -> None:
        for _ in range(12):
            changed = False
            for part in self.board.populated():
                model = self.model(part)
                if model is not None:
                    for out in model.rails(part, self):
                        changed |= self._add_rail(out, part.ref)
                    for pair, (volts, why) in getattr(model, "across", lambda p, a: {})(
                        part, self
                    ).items():
                        self.across.setdefault(
                            frozenset(pair), (volts, f"{part.ref} {why}")
                        )
                    for net, (lo, hi, why) in getattr(
                        model, "declared", lambda p, a: {}
                    )(part, self).items():
                        if net not in self.declared and not Board.is_ground(net):
                            self.declared[net] = (lo, hi, f"{part.ref} {why}")
                            changed = True
                else:
                    for out in self._bare_rectifier_rails(part):
                        changed |= self._add_rail(out, part.ref)
                if self._is_link(part):
                    a, b = (pin.net for pin in part.pins.values())
                    for src, dst in ((a, b), (b, a)):
                        if (
                            src in self.rails
                            and dst not in self.rails
                            and dst not in self.declared
                            and not Board.is_ground(dst)
                        ):
                            r = self.rails[src]
                            changed |= self._add_rail(
                                RailOut(
                                    dst,
                                    r.vmin,
                                    r.vnom,
                                    r.vmax,
                                    src,
                                    f"{src} through {part.ref}",
                                ),
                                part.ref,
                            )
            if not changed:
                break

    def _switch_node(self, net: str) -> bool:
        """A converter's switching node: a pin named SW, LX, PH ... of a part other than a passive."""
        for part, pin in self.board.on_net(net):
            if part.prefix in ("R", "C", "L", "FB", "TP", "J") or len(part.pins) <= 2:
                continue
            if pin.clean_name.upper() in SWITCH_NODE_PINS:
                return True
        return False

    @staticmethod
    def _rectifier_pins(part: Part) -> tuple[str, str] | None:
        """(anode net, cathode net) of a two-terminal diode whose pins are named A and K (or C)."""
        if part.prefix != "D" or len(part.pins) != 2:
            return None
        text = f"{part.value} {part.mpn} {part.description} {part.footprint}".upper()
        if "LED" in text:
            return None
        anode = [
            p.net for p in part.pins.values() if p.clean_name.upper() in ANODE_PINS
        ]
        cathode = [
            p.net for p in part.pins.values() if p.clean_name.upper() in CATHODE_PINS
        ]
        if len(anode) != 1 or len(cathode) != 1 or anode[0] == cathode[0]:
            return None
        return anode[0], cathode[0]

    def _across_another_part(self, part: Part, a_net: str, b_net: str) -> bool:
        """Another part has pins on both nets: the diode is a clamp across it (a relay coil's flyback), no supply path."""
        on_a = {p.ref for p, _pin in self.board.on_net(a_net) if p.ref != part.ref}
        on_b = {p.ref for p, _pin in self.board.on_net(b_net) if p.ref != part.ref}
        return bool(on_a & on_b)

    def _bare_rectifier_rails(self, part: Part) -> list[RailOut]:
        """A diode without a model with its anode on a rail: its cathode net is the rail less an unknown drop.

        The drop is taken as anything from 0 V to 1 V (BARE_DIODE_DROP), which
        covers a Schottky or a silicon rectifier at its rated current.  Without
        this a diode OR with one unmodelled leg would read as the other leg
        alone.
        """
        pins = self._rectifier_pins(part)
        if pins is None:
            return []
        a_net, k_net = pins
        src = self.rails.get(a_net)
        if (
            src is None
            or self._across_another_part(part, a_net, k_net)
            or Board.is_ground(a_net)
            or Board.is_ground(k_net)
            or Board.is_unconnected(k_net)
            or k_net in self.config_inputs()
        ):
            return []
        lo, nom, hi = BARE_DIODE_DROP
        name = part.mpn or part.value
        return [
            RailOut(
                k_net,
                src.vmin - hi,
                src.vnom - nom,
                src.vmax - lo,
                a_net,
                f"{a_net} through {part.ref} ({name}, no model: forward drop taken as {lo:g} to {hi:g} V)",
            )
        ]

    def _find_missing_legs(self) -> None:
        """Note the legs of a diode OR whose source has no known level: the rail's range leaves them out."""
        for part in self.board.populated():
            pins = self._rectifier_pins(part)
            if pins is None:
                continue
            a_net, k_net = pins
            rail = self.rails.get(k_net)
            if rail is None or rail.origin.startswith("input"):
                continue
            if a_net in self.rails or a_net in self.declared or Board.is_ground(a_net):
                continue
            if Board.is_unconnected(a_net) or self._across_another_part(
                part, a_net, k_net
            ):
                continue
            rail.missing.append(f"{part.ref} ({part.mpn or part.value}) from {a_net}")

    def _is_link(self, part: Part) -> bool:
        """A two-terminal part that a DC voltage passes through unchanged."""
        if len(part.pins) != 2 or len(part.nets()) != 2:
            return False
        if part.prefix in SERIES_PREFIXES:
            # An inductor on a converter's switching node is its power stage: the node switches, it is no rail.
            if part.prefix == "L" and any(
                self._switch_node(p.net) for p in part.pins.values()
            ):
                return False
            return True
        if part.prefix == "R":
            val = try_of(part)
            return val is not None and val.unit == "ohm" and val.nominal <= LINK_OHMS
        return False

    # ------------------------------------------------------------ level expressions

    def supply_rail(self, part: Part, supply: str) -> Rail | None:
        """Rail on the supply pin (or internal rail) named ``supply`` of a part."""
        model = self.model(part)
        if model and supply in model.internal_rails:
            lo, nom, hi = model.internal_rails[supply]
            seq = getattr(model, "internal_seq", {}).get(supply, "")
            name = f"{part.ref}:{supply}"
            if name not in self.internal:
                self.internal[name] = Rail(
                    name, lo, nom, hi, f"inside {part.ref}", seq=seq
                )
            return self.internal[name]
        nets = {p.net for p in part.pins.values() if p.clean_name == supply}
        if len(nets) != 1:
            return None
        return self.rail(nets.pop())

    def _supplies_in(self, expr: str, part: Part) -> dict[str, Rail | None]:
        """Supply pins (and internal rails) of a part that an expression names."""
        import re

        model = self.model(part)
        candidates = {p.clean_name for p in part.pins.values()}
        if model:
            candidates |= set(model.internal_rails)
        words = set(re.findall(r"[A-Za-z_]\w*", expr))
        return {
            normalise(name): self.supply_rail(part, name)
            for name in candidates
            if normalise(name) in words
        }

    def rails_in(self, expr: float | str | None, part: Part) -> set[str]:
        """Nets of the rails a level expression depends on."""
        if not isinstance(expr, str):
            return set()
        return {
            self.root(rail.net)
            for rail in self._supplies_in(expr, part).values()
            if rail is not None
        }

    def evaluate(
        self,
        expr: float | str | None,
        part: Part,
        how: str = "nom",
        off_after: int | None = None,
    ) -> float | None:
        """Value of a pin level: a number, or an expression of the part's supply pins.

        ``how`` picks the corner of the supplies ("min", "nom", "max").  With
        ``off_after`` the supplies that come up later than that sequencing
        group are taken as 0 V: the rating while the part is not yet powered.
        """
        if expr is None or isinstance(expr, (int, float)):
            return expr
        names: dict[str, float] = {}
        for ident, rail in self._supplies_in(expr, part).items():
            if rail is None:
                return None
            names[ident] = rail.at(how)
            if (
                off_after is not None
                and self.config
                and self.config.group_index(rail.seq) > off_after
            ):
                names[ident] = 0.0
        try:
            return float(
                eval(expr, {"__builtins__": {}}, {"min": min, "max": max, **names})
            )  # noqa: S307 - model data, not user input
        except (NameError, SyntaxError, TypeError):
            return None

    # ------------------------------------------------------------ who is on a net

    def use(self, net: str) -> NetUse:
        out = NetUse()
        for part, pin in self.board.on_net(net):
            spec = self.spec(part, pin)
            if spec is None:
                if part.prefix in (
                    "R",
                    "C",
                    "L",
                    "FB",
                    "JP",
                    "F",
                    "TP",
                    "H",
                    "M",
                    "FID",
                    "SW",
                    "J",
                    "BT",
                ):
                    if part.prefix in ("J", "TP", "SW", "BT"):
                        out.passive.append((part, pin))
                    continue
                out.unknown.append((part, pin))
                continue
            if spec.kind in DRIVES_HIGH:
                out.push_pull.append((part, pin, spec))
            if spec.kind in ("od", "io_od"):
                out.open_drain.append((part, pin, spec))
            if spec.kind in ("in", "io", "io_od"):
                out.readers.append((part, pin, spec))
            if spec.kind == "analog":
                out.analog.append((part, pin, spec))
            if spec.kind == PASSIVE:
                out.passive.append((part, pin))
        return out

    # ------------------------------------------------------------ net levels

    def level(self, net: str) -> Level | None:
        """The level a net sits at when nothing pulls it low; None when nothing sets it."""
        if self._levels is None:
            self._solve_levels()
        assert self._levels is not None
        return self._levels.get(net)

    def _solve_levels(self) -> None:
        board = self.board
        levels: dict[str, Level | None] = {}
        fixed: dict[str, Level] = {}
        for net, rail in self.rails.items():
            fixed[net] = Level(
                rail.vmin, rail.vnom, rail.vmax, frozenset([self.root(net)]), "rail"
            )
        for g in ("GND",):
            fixed[g] = Level(0.0, 0.0, 0.0, frozenset(), "ground")
        for net, (lo, hi, why) in self.declared.items():
            if net not in fixed:
                fixed[net] = Level(lo, hi, hi, frozenset(), f"declared by {why}")
        if self.config:
            for net, ext in self.config.externals.items():
                if ext.drives and net not in fixed and net in board.nets:
                    fixed[net] = Level(
                        ext.vmin,
                        ext.vmax,
                        ext.vmax,
                        frozenset([f"external:{net}"]),
                        "external",
                    )
        # Push-pull drivers set their net to their supply.
        for net in board.nets:
            if net in fixed or Board.is_ground(net):
                continue
            best: Level | None = None
            for part, pin, spec in self.use(net).push_pull:
                rail = self.supply_rail(part, spec.supply) if spec.supply else None
                if rail is None:
                    continue
                cand = Level(
                    rail.vmin,
                    rail.vnom,
                    rail.vmax,
                    frozenset([self.root(rail.net)]),
                    f"driver {part.ref}.{pin.clean_name}",
                )
                cand.high_min = self.evaluate(spec.voh, part, "min")
                cand.high_nom = self.evaluate(spec.voh, part, "nom")
                if best is None or cand.vmax > best.vmax:
                    best = cand
            if best is not None:
                fixed[net] = best
        # A transistor that switches a rail onto a net (a PNP from the rail): the net's level is the one with the
        # transistor on, the rail less the highest voltage the data sheet states across it.
        switched: dict[str, list[tuple[Part, HighSide]]] = {}
        for net, items in self.high_sides().items():
            if net in fixed:
                continue
            part, hs = max(items, key=lambda item: self.rails[item[1].supply].vmax)
            rail = self.rails[hs.supply]
            fixed[net] = Level(
                rail.vmin - hs.drop,
                rail.vnom,
                rail.vmax,
                frozenset([self.root(rail.net)]),
                f"switch {part.ref}.{hs.pin} from {rail.net}",
            )
            switched[net] = items
        # Resistor network between the fixed nets.
        edges: dict[str, list[tuple[str, float, str]]] = {}

        def add_edge(a: str, b: str, ohms: float, who: str) -> None:
            a = "GND" if Board.is_ground(a) else a
            b = "GND" if Board.is_ground(b) else b
            if a == b:
                return
            edges.setdefault(a, []).append((b, ohms, who))
            edges.setdefault(b, []).append((a, ohms, who))

        for part in board.populated():
            if len(part.pins) == 2 and part.prefix == "R":
                val = try_of(part)
                if val is not None and val.unit == "ohm":
                    a, b = (pin.net for pin in part.pins.values())
                    add_edge(a, b, max(val.nominal, 1e-3), part.ref)
            elif self._is_link(part):
                a, b = (pin.net for pin in part.pins.values())
                add_edge(a, b, 1e-3, part.ref)
            model = self.model(part)
            if model is None:
                continue
            for pin in part.pins.values():
                spec = model.pin_spec(pin, part)
                pull = spec.pull_ohms() if spec else None
                if not pull or Board.is_unconnected(pin.net):
                    continue
                direction, ohms = pull
                if direction == "down":
                    add_edge(
                        pin.net, "GND", ohms, f"{part.ref}.{pin.clean_name} internal"
                    )
                else:
                    rail = self.supply_rail(part, spec.supply) if spec.supply else None
                    if rail is None:
                        # The supply pin is on no rail (on a divider, say): the pull-up ends on whatever net that
                        # pin is on, and the resistors of that net decide the level.
                        nets = {
                            p.net
                            for p in part.pins.values()
                            if p.clean_name == spec.supply
                        }
                        end = nets.pop() if len(nets) == 1 else ""
                        if (
                            end
                            and not Board.is_ground(end)
                            and not Board.is_unconnected(end)
                        ):
                            add_edge(
                                pin.net,
                                end,
                                ohms,
                                f"{part.ref}.{pin.clean_name} internal",
                            )
                        continue
                    if rail.net not in fixed:
                        fixed[rail.net] = Level(
                            rail.vmin,
                            rail.vnom,
                            rail.vmax,
                            frozenset([rail.net]),
                            "rail",
                        )
                    add_edge(
                        pin.net, rail.net, ohms, f"{part.ref}.{pin.clean_name} internal"
                    )
        # A signal switch that can be on joins its two nets through its on-resistance.  These edges
        # are for the levels only: ``pulls`` reports the resistors behind a switch itself.
        plain = {n: list(items) for n, items in edges.items()}
        for part, path in self.switch_paths():
            add_edge(path.a, path.b, path.r_on, f"{part.ref} {path.name}")
        levels.update(self._network(edges, fixed))
        # The same network with the transistor switches off: their cut-off current into what holds their nets.
        self._off = {}
        if switched:
            released = {n: lev for n, lev in fixed.items() if n not in switched}
            leak = {
                n: sum(hs.leak or 0.0 for _part, hs in items)
                for n, items in switched.items()
            }
            off = self._network(edges, released, leak)
            for net, items in switched.items():
                seen, stack = {net}, [net]
                while stack:
                    for other, _ohms, _who in edges.get(stack.pop(), []):
                        if other not in released and other not in seen:
                            seen.add(other)
                            stack.append(other)
                for n in seen:
                    lev = off.get(n)
                    before = self._off.get(n, (None, []))[1]
                    self._off[n] = (
                        lev.vmax if lev is not None else None,
                        before + items,
                    )
        for net, lev in fixed.items():
            levels[net] = lev
        self._levels = levels
        self._edges = plain
        # A push-pull output's high level at the net's own DC load, not at the data sheet's test current.
        for net, lev in fixed.items():
            if lev.high_min is None or not lev.how.startswith("driver "):
                continue
            ref, _, pin_name = lev.how[len("driver ") :].partition(".")
            part = board.parts.get(ref)
            spec = next(
                (
                    sp
                    for prt, pin, sp in self.use(net).push_pull
                    if prt.ref == ref and pin.clean_name == pin_name
                ),
                None,
            )
            if part is None or spec is None or not spec.iol:
                continue
            amps = sum(
                lev.vmax / ohms
                for other, ohms, _who in plain.get(net, [])
                if other == "GND"
            )
            if amps < spec.iol:
                k = amps / spec.iol
                lev.high_min = lev.vmin - (lev.vmin - lev.high_min) * k
                if lev.high_nom is not None:
                    lev.high_nom = lev.vnom - (lev.vnom - lev.high_nom) * k
                lev.how += f", {amps * 1e6:.0f} uA load"

    def _network(
        self,
        edges: dict[str, list[tuple[str, float, str]]],
        fixed: dict[str, Level],
        inject: dict[str, float] | None = None,
    ) -> dict[str, Level | None]:
        """Levels of the nets that resistors join to the fixed ones; ``inject`` is a current into a net, A."""
        levels: dict[str, Level | None] = {}
        unknown = [n for n in edges if n not in fixed]
        index = {n: i for i, n in enumerate(unknown)}
        if unknown:
            size = len(unknown)
            g = np.zeros((size, size))
            rhs = {how: np.zeros(size) for how in ("min", "nom", "max")}
            for n in unknown:
                i = index[n]
                if inject and n in inject:
                    for how in rhs:
                        rhs[how][i] += inject[n]
                for other, ohms, _who in edges[n]:
                    cond = 1.0 / ohms
                    g[i, i] += cond
                    if other in index:
                        g[i, index[other]] -= cond
                    else:
                        for how in rhs:
                            rhs[how][i] += cond * fixed[other].at(how)
            # Which rails reach each unknown net through resistors (and so set its level)?
            reach: dict[str, set[str]] = {}
            grounded: dict[str, bool] = {}
            for n in unknown:
                seen, stack, rails, gnd = {n}, [n], set(), False
                while stack:
                    cur = stack.pop()
                    for other, _ohms, _who in edges[cur]:
                        if other in fixed:
                            if other == "GND":
                                gnd = True
                            else:
                                rails |= set(fixed[other].rails) or {other}
                        elif other not in seen:
                            seen.add(other)
                            stack.append(other)
                reach[n], grounded[n] = rails, gnd
            connected = [n for n in unknown if reach[n] or grounded[n]]
            if connected:
                idx = [index[n] for n in connected]
                sub = g[np.ix_(idx, idx)]
                sol = {how: np.linalg.solve(sub, rhs[how][idx]) for how in rhs}
                inv_diag = np.diag(np.linalg.inv(sub))
                for k, n in enumerate(connected):
                    levels[n] = Level(
                        float(sol["min"][k]),
                        float(sol["nom"][k]),
                        float(sol["max"][k]),
                        frozenset(reach[n]),
                        "resistors",
                        weak=float(inv_diag[k]),
                    )
        return levels

    def low_level(self, part: Part, spec: PinSpec, net: str) -> float | None:
        """Highest low level of an output on a net, at the current the net's pull-ups feed it.

        The data sheet states VOL at a test current; an output transistor
        that is on is a resistance, so at a smaller current the level is
        lower in proportion.  At a larger current the data sheet's figure is
        returned unchanged (the open-drain check reports the overload).
        """
        vol = self.evaluate(spec.vol, part, "max")
        if vol is None or not spec.iol:
            return vol
        amps = 0.0
        for other, ohms, _who in self.pulls(net):
            rail = self.rail(other)
            if rail is not None and rail.vmax > 0:
                amps += rail.vmax / ohms
        return vol * min(1.0, amps / spec.iol)

    # ------------------------------------------------------------ loads

    def root(self, net: str) -> str:
        """The rail a net is a copy of (through fuses, ferrites, jumpers, links)."""
        seen: set[str] = set()
        while net in self.rails and net not in seen:
            seen.add(net)
            rail = self.rails[net]
            if (
                rail.source_net
                and " through " in rail.origin
                and rail.source_net in self.rails
            ):
                net = rail.source_net
            else:
                break
        return net

    def direct_loads(self) -> dict[str, list[tuple[str, float, float, str]]]:
        """Loads from ``board.toml`` per rail: (name, sustained A, peak A, source)."""
        out: dict[str, list[tuple[str, float, float, str]]] = {}
        if not self.config:
            return out
        for item in self.config.loads:
            net = item.get("rail", "")
            if net not in self.rails:
                continue
            amps = float(item["amps"])
            out.setdefault(self.root(net), []).append(
                (
                    item.get("name", "?"),
                    amps,
                    float(item.get("peak", amps)),
                    item.get("source", ""),
                )
            )
        return out

    def converters(self) -> dict[str, list[Rail]]:
        """Rails made from each rail by a converter or switch (not a plain link)."""
        out: dict[str, list[Rail]] = {}
        for rail in self.rails.values():
            if (
                rail.source_net
                and " through " not in rail.origin
                and rail.source_net in self.rails
            ):
                out.setdefault(self.root(rail.source_net), []).append(rail)
        return out

    def load(self, net: str, _depth: int = 0) -> tuple[float, float]:
        """(sustained, peak) current drawn from a rail: its own loads plus what its converters draw.

        A switching converter passes power (output power over its model's
        efficiency, at the lowest input voltage); anything else passes
        current.  Peaks of different loads are added, which is the worst case.
        """
        net = self.root(net)
        if net in self._loads:
            return self._loads[net]
        direct = self.direct_loads().get(net, [])
        sus = sum(x[1] for x in direct)
        peak = sum(x[2] for x in direct)
        if _depth < 12:
            for child in self.converters().get(net, []):
                c_sus, c_peak = self.load(child.net, _depth + 1)
                part = self.board.parts.get(child.made_by)
                model = self.model(part) if part else None
                efficiency = None
                if model is not None and model.conversion == "switching":
                    efficiency = model.efficiency
                elif model is None and child.stated and child.stated.get("efficiency"):
                    efficiency = float(child.stated["efficiency"])
                if efficiency is not None:
                    vin = self.rails[net].vmin
                    scale = child.vmax / (efficiency * vin) if vin > 0 else 0.0
                    sus += c_sus * scale
                    peak += c_peak * scale
                else:
                    sus += c_sus
                    peak += c_peak
        self._loads[net] = (sus, peak)
        return self._loads[net]

    def pulls(self, net: str, through: bool = True) -> list[tuple[str, float, str]]:
        """Resistors (and internal pulls) on a net: (other net, ohms, which part).

        With ``through`` (the default) the resistors on the far side of a
        signal switch that can be on are included, with the switch's
        on-resistance in series: a pull-up behind a closed bus switch pulls
        this net up as well.
        """
        if not through:
            if self._levels is None:
                self._solve_levels()
            return list(self._edges.get(net, []))
        return [(other, ohms, who) for other, ohms, who, _via in self.pulls_via(net)]

    # ------------------------------------------------------------ transistor switches from a rail

    def high_sides(self) -> dict[str, list[tuple[Part, HighSide]]]:
        """Transistors that switch a rail onto a net, by that net (``PartModel.high_side``).

        Left out: one whose supply pin is on no rail, and one whose net is
        itself a rail, ground or open.
        """
        if self._high is None:
            found: dict[str, list[tuple[Part, HighSide]]] = {}
            for part in self.board.populated():
                model = self.model(part)
                if model is None:
                    continue
                for hs in model.high_side(part, self):
                    if (
                        hs.supply in self.rails
                        and hs.net not in self.rails
                        and not Board.is_ground(hs.net)
                        and not Board.is_unconnected(hs.net)
                    ):
                        found.setdefault(hs.net, []).append((part, hs))
            self._high = found
        return self._high

    def off_level(
        self, net: str
    ) -> tuple[float | None, list[tuple[Part, HighSide]]] | None:
        """A net behind transistor switches while they are off: (highest level, the switches).

        The level of such a net (:meth:`level`) is the one with the switch
        on.  With it off, its cut-off current flows into the resistors
        that hold the net; the level is None when none does and the net
        floats.  The result is None for a net that no such switch feeds.
        """
        if self._levels is None:
            self._solve_levels()
        return self._off.get(net)

    # ------------------------------------------------------------ signal switches

    def switch_paths(self) -> list[tuple[Part, SwitchPath]]:
        """Channels of the board's signal switches that can be on, with their part.

        Left out: a channel whose control input is tied to its inactive
        level (it never closes), one with a pin on ground (it pulls a net
        low, as an open-drain output does), and one with an open pin.
        """
        if self._switches is None:
            found: list[tuple[Part, SwitchPath]] = []
            for part in self.board.populated():
                model = self.model(part)
                if model is None:
                    continue
                for path in model.switches(part, self):
                    nets = (path.a, path.b)
                    if path.a == path.b or any(
                        Board.is_unconnected(n) or Board.is_ground(n) for n in nets
                    ):
                        continue
                    if path.enable is not None:
                        low = Board.is_ground(path.enable) or Board.is_unconnected(
                            path.enable
                        )
                        if (path.enable_high and low) or (
                            not path.enable_high and path.enable in self.rails
                        ):
                            continue
                    found.append((part, path))
            self._switches = found
        return self._switches

    def joined(self, net: str) -> list[tuple[str, Part, SwitchPath]]:
        """Nets a signal switch joins to ``net`` while it is on: (far net, the switch, its channel)."""
        if self._joined is None:
            table: dict[str, list[tuple[str, Part, SwitchPath]]] = {}
            for part, path in self.switch_paths():
                table.setdefault(path.a, []).append((path.b, part, path))
                table.setdefault(path.b, []).append((path.a, part, path))
            self._joined = table
        return list(self._joined.get(net, []))

    def pulls_via(
        self, net: str, _seen: frozenset[str] | None = None
    ) -> list[tuple[str, float, str, tuple[tuple[Part, SwitchPath], ...]]]:
        """As :meth:`pulls`, with the switch channels each resistor is reached through (nearest first)."""
        if self._levels is None:
            self._solve_levels()
        seen = _seen or frozenset([net])
        out: list[tuple[str, float, str, tuple[tuple[Part, SwitchPath], ...]]] = [
            (other, ohms, who, ()) for other, ohms, who in self._edges.get(net, [])
        ]
        for far, part, path in self.joined(net):
            if far in seen:
                continue
            hop = (part, path)
            label = f"{part.ref} {path.name}"
            if far in self.rails or far in self.internal:
                # The switch connects the net to a supply: its on-resistance is the pull.
                out.append((far, path.r_on, label, (hop,)))
                continue
            for other, ohms, who, via in self.pulls_via(far, seen | {far}):
                if other in seen:
                    continue  # a resistor across the switch
                out.append(
                    (other, ohms + path.r_on, f"{who} through {label}", (hop,) + via)
                )
        return out

    def sources(
        self, net: str, through: bool = True, _seen: frozenset[str] | None = None
    ) -> list[Source]:
        """What can pull a net high: the rail itself, push-pull drivers, resistors to rails.

        With ``through`` the sources on the far side of signal switches are
        included, with the on-resistance in series and the channels in
        ``via``: whether such a source reaches the net at a given moment
        depends on the switch (:meth:`on_from`).
        """
        out: list[Source] = []
        if net in self.rails:
            return [Source(net, 0.0, f"{net} directly")]
        for part, pin, spec in self.use(net).push_pull:
            rail = self.supply_rail(part, spec.supply) if spec.supply else None
            if rail is None:
                continue
            model = self.model(part)
            later = getattr(model, "output_seq", "")
            if later and pin.clean_name not in getattr(model, "por_driven_high", ()):
                out.append(
                    Source(
                        rail.net,
                        50.0,
                        f"driver {part.ref}.{pin.clean_name} on {rail.net}, driving from group {later} on",
                        later,
                    )
                )
            else:
                out.append(
                    Source(
                        rail.net,
                        50.0,
                        f"driver {part.ref}.{pin.clean_name} on {rail.net}",
                    )
                )
        for part, hs in self.high_sides().get(net, []):
            out.append(
                Source(
                    hs.supply,
                    hs.drop / hs.i_max,
                    f"switch {part.ref}.{hs.pin} ({part.value}) from {hs.supply}",
                )
            )
        for other, ohms, who in self.pulls(net, through=False):
            if other in self.rails or other in self.internal:
                out.append(Source(other, ohms, f"{who} to {other}"))
        if through:
            seen = _seen or frozenset([net])
            for far, part, path in self.joined(net):
                if far in seen:
                    continue
                label = f"{part.ref} {part.value} {path.name}"
                for src in self.sources(far, True, seen | {far}):
                    out.append(
                        Source(
                            src.rail,
                            src.ohms + path.r_on,
                            f"{src.text} through {label}",
                            src.group,
                            ((part, path),) + src.via,
                        )
                    )
        return out

    def group_name(self, index: int) -> str:
        """Name of a sequencing group by its position; -1 is before the first, past the end is never."""
        order = self.config.sequence if self.config else []
        if index < 0:
            return "the start"
        return order[index] if index < len(order) else "never"

    def on_from(
        self,
        part: Part,
        path: SwitchPath,
        _busy: frozenset[tuple[str, str]] = frozenset(),
    ) -> tuple[int, str]:
        """From which sequencing group a switch channel can be on: (position of the group, why).

        A channel is open while its supply is off or its control input is
        inactive.  The supply is up from its rail's group.  An active-high
        control input can be high from the earliest group of the sources
        that drive or pull its net high; what holds the net low after that
        (an open-drain power-good, software) is not looked at, so the
        channel is taken to close as early as it could.  An active-low
        control input is taken as active whenever the part is powered.
        -1: from the start; past the last group: never.
        """
        cfg = self.config
        if cfg is None or not cfg.sequence:
            return -1, ""
        rail = self.supply_rail(part, path.supply) if path.supply else None
        supply_index = cfg.group_index(rail.seq) if rail is not None else -1
        why = [
            (
                f"supply {rail.net} in group {rail.seq or self.group_name(-1)}"
                if rail is not None
                else f"supply pin {path.supply} is on no known rail"
            )
        ]
        enable_index = -1
        if path.enable is not None and path.enable_high:
            best: tuple[int, Source] | None = None
            busy = _busy | {(part.ref, path.name)}
            for src in self.sources(path.enable):
                src_rail = self.rail(src.rail)
                index = cfg.group_index(src.group or (src_rail.seq if src_rail else ""))
                for hop_part, hop in src.via:
                    if (hop_part.ref, hop.name) not in busy:
                        index = max(index, self.on_from(hop_part, hop, busy)[0])
                if best is None or index < best[0]:
                    best = (index, src)
            if best is None:
                enable_index = len(cfg.sequence)
                why.append(f"nothing pulls {path.enable_name} ({path.enable}) high")
            else:
                enable_index = best[0]
                why.append(
                    f"{path.enable_name} on {path.enable} can be high from group {self.group_name(enable_index)} ({best[1].text})"
                )
        elif path.enable is not None:
            why.append(
                f"{path.enable_name} on {path.enable} is active low: taken as active whenever powered"
            )
        return max(supply_index, enable_index), "; ".join(why)


def power_pins(an: Analysis, part: Part) -> list[tuple[Pin, PinSpec]]:
    """Supply input pins of a part that has pin data."""
    out = []
    model = an.model(part)
    if model is None:
        return out
    for pin in part.pins.values():
        spec = model.pin_spec(pin, part)
        if spec is not None and spec.kind == POWER_IN:
            out.append((pin, spec))
    return out


__all__ = [
    "Analysis",
    "Level",
    "NetUse",
    "Rail",
    "power_pins",
    "GND",
    "NC",
    "POWER_OUT",
]
