"""Build an ngspice deck from the netlist.

The deck's elements and connections come from the board: a testbench names
which blocks take part (by address pattern), and :class:`Deck` writes one
SPICE element per component, with the value from the component's value text
at the chosen :class:`~.corner.Corner` and the node from the net on each
pin.  The testbench adds only what is outside the board: sources, loads and
the analysis.

A component without a SPICE model is an error, not a silent omission.  Pins
of components that are left out of the simulation are recorded in
:attr:`Deck.cuts` so that a report can say what was not simulated.
"""

from __future__ import annotations

import re
from typing import Any, Iterable

from .. import capdata
from ..netlist import Board, Part
from ..values import Value, try_of
from .corner import TYP, Corner

PASSIVE_PREFIXES = ("R", "C", "L", "JP", "FB")


class DeckError(RuntimeError):
    """The deck cannot be built from the netlist as asked."""


class Deck:
    """An ngspice deck under construction."""

    def __init__(
        self,
        board: Board,
        corner: Corner | None = None,
        title: str = "",
        bias: dict[str, float] | None = None,
        temp: float = 27.0,
    ):
        self.board = board
        self.corner = corner or TYP
        self.title = title or "circuit-synth board simulation"
        self.bias = dict(
            bias or {}
        )  # net -> DC voltage, for the DC-bias loss of ceramic capacitors
        self.temp = temp
        self.elements: list[str] = []
        self.subckts: dict[str, str] = {}
        self.models: dict[str, str] = {}
        self.included: dict[str, Part] = {}
        self.opened: set[str] = set()
        self.notes: list[str] = []
        self.values: dict[str, float] = {}  # ref -> value used
        self.params: dict[str, float] = {}  # "address:param" -> value used
        self.nonlinear_caps: set[str] = set()  # nets whose ceramic capacitors get C(V)
        # True: capacitors with their assumed series inductance (capdata.ESL) and inductors with their
        # equivalent circuit over frequency where the data has one; for ripple and impedance decks.
        self.parasitics = False
        self.variants: dict[str, str] = (
            {}
        )  # address pattern -> model variant ("avg", "sw", ...)
        self.absorbed: dict[str, str] = {}  # ref -> ref of the model that represents it
        self.settings: dict[str, float | str] = (
            {}
        )  # scenario switches the part models read (see PartModel docs)
        self._rewired: dict[tuple[str, str], str] = {}  # (ref, pin name) -> node
        self._settings_seen: dict[str, float | str] = (
            {}
        )  # key -> what a part model was told
        self._nodes: dict[str, str] = {}
        self._used_nodes: dict[str, str] = {}
        self.options = [
            "method=gear",
            "maxord=2",
            "reltol=1e-3",
            "abstol=1e-9",
            "vntol=1e-5",
            "chgtol=1e-13",
            "gmin=1e-11",
            "itl4=100",
        ]

    # ------------------------------------------------------------ nodes

    def node(self, net: str) -> str:
        """SPICE node of a net.  Ground nets are node 0."""
        if Board.is_ground(net):
            return "0"
        if net not in self._nodes:
            name = re.sub(r"\W+", "_", net.strip("/")).strip("_").lower() or "n"
            if name[0].isdigit():
                name = "n" + name
            base, i = name, 1
            while self._used_nodes.get(name, net) != net:
                i += 1
                name = f"{base}_{i}"
            self._used_nodes[name] = net
            self._nodes[net] = name
        return self._nodes[net]

    def n(self, part: Part, pin_name: str) -> str:
        """Node on a part's pin, by pin function name."""
        if (part.ref, pin_name) in self._rewired:
            return self._rewired[(part.ref, pin_name)]
        return self.node(part.net(pin_name))

    def rewire(self, part: Part, pin_name: str, node: str) -> None:
        """Connect one pin to a testbench node instead of its net.

        This is how a loop is opened for a loop-gain measurement: the
        feedback pin is taken off its net and driven through an AC source.
        It must be called before the part is included.
        """
        if part.ref in self.included:
            raise DeckError(f"{part.ref} is already in the deck; rewire before include")
        self._rewired[(part.ref, pin_name)] = node

    def variant(self, part: Part, default: str = "") -> str:
        """Model variant chosen for a part (``deck.variants``), e.g. averaged or switching."""
        import fnmatch

        for pattern, choice in self.variants.items():
            if fnmatch.fnmatchcase(part.address, pattern) or fnmatch.fnmatchcase(
                part.ref, pattern
            ):
                return choice
        return default

    def setting(self, key: str, default: float | str) -> float | str:
        """A scenario switch for the part models (e.g. the initial state of a flip-flop).

        Part models read their settings while they are included, so a
        setting has to be made before :meth:`include`; :meth:`text` refuses
        a deck in which one was made too late or never read.
        """
        value = self.settings.get(key, default)
        self._settings_seen[key] = value
        return value

    def nets(self) -> set[str]:
        """Nets that carry at least one included component.

        A model that connects only some of its part's pins (a module
        connector with hundreds of signal pins and a power sequencer behind
        a dozen of them) names those through ``spice_pins``; its other pins
        do not bring their nets into the deck.
        """
        from ..parts import find

        out: set[str] = set()
        for part in self.included.values():
            model = find(part)
            only = (
                model.spice_pins(part)
                if model is not None and hasattr(model, "spice_pins")
                else None
            )
            for pin in part.pins.values():
                if only is None or pin.number in only:
                    out.add(pin.net)
        return out

    # ------------------------------------------------------------ building

    def add(self, *lines: str) -> None:
        self.elements.extend(lines)

    def subckt(self, name: str, body: str) -> str:
        """Define a subcircuit once; returns its name."""
        body = body.strip("\n")
        if self.subckts.setdefault(name, body) != body:
            raise DeckError(f"two different definitions of subcircuit {name}")
        return name

    def model(self, name: str, text: str) -> str:
        """Define a .model once; returns its name."""
        if self.models.setdefault(name, text) != text:
            raise DeckError(f"two different definitions of model {name}")
        return name

    def p(self, part: Part, key: str) -> float:
        """A model parameter of a part at this corner (see ``PartModel.params``)."""
        from ..parts import find

        model = find(part)
        if model is None or key not in model.params:
            raise DeckError(
                f"{part.ref} ({part.value}): model has no parameter {key!r}"
            )
        value = self.corner.param(part.address or part.ref, key, model.params[key])
        self.params[f"{part.address or part.ref}:{key}"] = value
        return value

    def value(self, part: Part) -> tuple[float, Value]:
        """Value of a passive at this corner, before any DC-bias loss."""
        val = try_of(part)
        if val is None:
            raise DeckError(f"{part.ref}: cannot read a value from {part.value!r}")
        tol = val.tol
        if val.unit == "F":
            tol = capdata.tolerance(
                part, val
            )  # the maker's where the value text has none
        elif tol is None:
            tol = 0.2 if val.unit == "H" else 0.01
        x = self.corner.passive(part.ref, part.address, val.nominal, tol)
        return x, val

    def open(self, *patterns: str) -> None:
        """Leave these parts out as open circuits (an open solder jumper, an unfitted option)."""
        for part in self.board.select(*patterns):
            self.opened.add(part.ref)

    def include(self, *patterns: str, passives_on_nets: bool = True) -> list[Part]:
        """Add every populated component matching the address patterns.

        With ``passives_on_nets``, two-terminal passives anywhere on the board
        whose pins are all on nets already in the deck are added too: the
        decoupling capacitors of a rail count wherever they are drawn.
        """
        from ..parts import find

        chosen = [
            p
            for p in self.board.select(*patterns)
            if p.ref not in self.included and p.ref not in self.opened
        ]
        if not chosen:
            raise DeckError(f"no populated component matches {patterns}")
        # A model may stand for neighbouring parts too (an averaged converter for its switches).
        for part in chosen:
            model = find(part)
            if model is not None and model.has_spice():
                for other in model.absorbs(part, self):
                    self.absorbed[other.ref] = part.ref
        for part in chosen:
            if part.ref in self.absorbed:
                self.included[part.ref] = part
                continue
            self._add_part(part)
        if passives_on_nets:
            nets = self.nets() | {"GND"}
            for part in self.board.populated():
                if (
                    part.ref in self.included
                    or part.ref in self.opened
                    or part.ref in self.absorbed
                    or part.prefix not in PASSIVE_PREFIXES
                ):
                    continue
                if len(part.pins) == 2 and all(
                    pin.net in nets or Board.is_ground(pin.net)
                    for pin in part.pins.values()
                ):
                    if len({pin.net for pin in part.pins.values()}) == 2:
                        self._add_part(part)
        return chosen

    def _add_part(self, part: Part) -> None:
        from ..parts import find

        self.included[part.ref] = part
        model = find(part)
        if model is not None and model.has_spice():
            model.spice(part, self)
            return
        if part.prefix in ("R", "C", "L", "JP", "FB") and len(part.pins) == 2:
            self._add_passive(part)
            return
        del self.included[part.ref]
        raise DeckError(
            f"{part.ref} ({part.value}, {part.address}): no SPICE model; add one to circuit_synth.boardsim.parts or leave the part out of the testbench"
        )

    def _add_passive(self, part: Part) -> None:
        a, b = (self.node(pin.net) for pin in part.pins.values())
        ref = part.ref
        if part.prefix == "JP":
            self.add(f"R{ref} {a} {b} 1m")
            return
        x, val = self.value(part)
        self.values[ref] = x
        if val.unit == "ohm" and part.prefix in ("L", "FB"):
            # A ferrite bead, valued by its impedance at 100 MHz: DC resistance in series with L parallel R.
            dcr, henry, ohms = capdata.ferrite(part, val.nominal)
            self.add(
                f"R{ref}_dcr {a} {ref}_f {dcr:.6g}",
                f"L{ref} {ref}_f {b} {henry:.6g}",
                f"R{ref}_z {ref}_f {b} {ohms:.6g}",
            )
        elif val.unit == "ohm":
            self.add(f"R{ref} {a} {b} {max(x, 1e-3):.6g}")
        elif val.unit == "F":
            self._add_capacitor(part, a, b, x, val)
        elif val.unit == "H":
            self._add_inductor(part, a, b, x, val)
        else:
            raise DeckError(f"{ref}: a {val.unit} value is not a passive")

    def _add_inductor(self, part: Part, a: str, b: str, x: float, val: Value) -> None:
        """An inductor: L and DC resistance; with ``parasitics`` its equivalent circuit over frequency.

        The setting ``<address>.idc`` is the DC current through it: the
        inductance is reduced along the part's saturation data.
        """
        ref = part.ref
        data = capdata.inductor(part)
        dcr = capdata.inductor_dcr(part)
        amps = float(self.setting(f"{part.address}.idc", 0.0))
        if amps and data is not None:
            x *= data.derating(amps)
            self.values[ref] = x
        rf = data.rf if data is not None and self.parasitics else None
        if rf is None:
            if self.parasitics:
                self.notes.append(
                    f"{ref}: no impedance data over frequency for {part.mpn or part.value}; ideal inductance and DC resistance"
                )
            self.add(f"L{ref} {a} {ref}_l {x:.6g}", f"R{ref}_dcr {ref}_l {b} {dcr:.6g}")
            return
        k = (
            x / val.nominal
        )  # tolerance and DC current scale both inductances of the typical part
        self.add(
            f"R{ref}_dcr {a} {ref}_l {dcr:.6g}",
            f"L{ref} {ref}_l {ref}_m {rf.la * k:.6g}",
            f"L{ref}_b {ref}_m {b} {rf.lb * k:.6g}",
            f"R{ref}_b {ref}_m {b} {rf.rb:.6g}",
            f"C{ref}_p {ref}_l {b} {rf.cp:.6g}",
            f"R{ref}_p {ref}_l {b} {rf.rp:.6g}",
        )

    def _add_capacitor(self, part: Part, a: str, b: str, x: float, val: Value) -> None:
        ref = part.ref
        nets = [pin.net for pin in part.pins.values()]
        esr = capdata.esr(part, val)
        mid = f"{ref}_c" if esr > 0 else b
        if capdata.is_class2(val) and any(n in self.nonlinear_caps for n in nets):
            # Charge as a function of voltage, from the DC-bias curve of the part.
            volts, charge = capdata.charge_curve(part, val, x)
            pairs = ", ".join(f"{v:.6g},{q:.6g}" for v, q in zip(volts, charge))
            self.add(f"C{ref} {a} {mid} Q = {{pwl(v({a},{mid}), {pairs})}}")
            self.values[ref] = x
        else:
            vdc = abs(self.bias.get(nets[0], 0.0) - self.bias.get(nets[1], 0.0))
            factor, _why = capdata.bias_factor(part, val, vdc)
            self.values[ref] = x * factor
            self.add(f"C{ref} {a} {mid} {x * factor:.6g}")
        if esr > 0 and self.parasitics:
            self.add(
                f"R{ref}_esr {mid} {ref}_l {esr:.6g}",
                f"L{ref}_esl {ref}_l {b} {capdata.esl(val):.6g}",
            )
        elif esr > 0:
            self.add(f"R{ref}_esr {mid} {b} {esr:.6g}")

    # ------------------------------------------------------------ testbench elements

    def vsource(
        self, name: str, net: str, spec: str | float, rs: float = 0.0, neg: str = "GND"
    ) -> str:
        """A voltage source on a net; ``spec`` is a DC value or a SPICE source function."""
        node, ref = self.node(net), self.node(neg)
        spec = f"DC {spec}" if isinstance(spec, (int, float)) else spec
        if rs > 0:
            self.add(
                f"V{name} {name}_src {ref} {spec}",
                f"R{name}_rs {name}_src {node} {rs:.6g}",
            )
        else:
            self.add(f"V{name} {node} {ref} {spec}")
        return f"v{name}".lower()

    def iload(self, name: str, net: str, spec: str | float) -> None:
        """A current drawn from a net to ground; ``spec`` as for :meth:`vsource`."""
        spec = f"DC {spec}" if isinstance(spec, (int, float)) else spec
        self.add(f"I{name} {self.node(net)} 0 {spec}")

    def rload(self, name: str, net: str, ohms: float, to: str = "GND") -> None:
        self.add(f"R{name} {self.node(net)} {self.node(to)} {ohms:.6g}")

    def bload(self, name: str, net: str, expr: str) -> None:
        """A behavioural current drawn from a net to ground (``{v}`` is the net voltage)."""
        node = self.node(net)
        self.add(f"B{name} {node} 0 I = {expr.replace('{v}', f'v({node})')}")

    def power_load(
        self,
        name: str,
        net: str,
        watts: str | float,
        start: float,
        stop: float,
        after: float = 0.0,
        tau: float = 20e-6,
        restart: bool = True,
    ) -> str:
        """A converter's input seen from its supply: constant power between a start and a stop voltage.

        The load turns on when the net rises above ``start`` (not before the
        time ``after``) and off when it falls below ``stop``; ``watts`` may
        be an expression.  With ``restart=False`` a load that has stopped
        stays off (a converter whose soft start takes longer than the
        run).  Returns the node that is 1 while the net is in the window.

        Under the stop voltage the current no longer rises as the voltage
        falls (it is that of the stop voltage, for the ``tau`` the
        converter takes to stop), and it goes to zero with the voltage: a
        converter cannot pull its supply below ground.
        """
        from . import blocks

        node = self.node(net)
        run = f"{name}_run"
        blocks.comparator(self, f"{name}_uv", node, "0", run, start, stop, tau)
        gate = f"*(time > {after:.6g} ? 1 : 0)" if after > 0 else ""
        if not restart:
            # Two latches on capacitors: "has run" and, after it, "has stopped".
            self.add(
                f"B{name}_was 0 {name}_was I = v({run}) > 0.5 ? (1 - v({name}_was))*1m : 0",
                f"C{name}_was {name}_was 0 1n",
                f"R{name}_was {name}_was 0 1e12",
                f"B{name}_dead 0 {name}_dead I = (v({name}_was) > 0.9 && v({run}) < 0.5) ? (1 - v({name}_dead))*1m : 0",
                f"C{name}_dead {name}_dead 0 1n",
                f"R{name}_dead {name}_dead 0 1e12",
            )
            gate += f"*(v({name}_dead) < 0.5 ? 1 : 0)"
        floor = max(stop, 0.5)
        self.add(
            f"B{name} {node} 0 I = v({run}){gate}*({watts})/max(v({node}), {floor:.6g})*min(max(v({node})/{0.2 * floor:.6g}, 0), 1)"
        )
        return run

    def board_loads(
        self, an: Any, scale: float = 1.0, skip: Iterable[str] = ()
    ) -> dict[str, float]:
        """The sustained loads of ``board.toml`` as resistors on the rails of this deck.

        A load on a net that is not in the deck (behind a load switch or a
        fuse that was left out) is put on the nearest rail above it that
        is; through a switching converter its current is scaled by the
        voltage ratio and 90 % efficiency.  Loads whose name starts with
        one of ``skip`` are left out (a part model that draws its own
        current).  Returns the amps added per deck net at its nominal
        voltage.  A resistor draws in proportion to the voltage while a
        rail ramps; a testbench that needs another law adds its own load.
        """
        from ..parts import find

        nets = self.nets()
        added: dict[str, float] = {}
        if an.config is None:
            return added
        for i, load in enumerate(an.config.loads):
            name = str(load.get("name", ""))
            if any(name.startswith(text) for text in skip):
                continue
            net, amps = str(load["rail"]), float(load["amps"]) * scale
            rail = an.rail(net)
            while net not in nets and rail is not None and rail.source_net:
                maker = self.board.parts.get(rail.made_by) if rail.made_by else None
                model = find(maker) if maker is not None else None
                parent = an.rail(rail.source_net)
                if (
                    model is not None
                    and getattr(model, "conversion", "") == "switching"
                    and parent is not None
                    and parent.vnom > 0
                ):
                    amps *= rail.vnom / parent.vnom / 0.9
                net, rail = rail.source_net, parent
            if net not in nets or rail is None or rail.vnom <= 0 or amps <= 0:
                continue
            self.add(f"Rload{i} {self.node(net)} 0 {rail.vnom / amps:.6g}")
            added[net] = added.get(net, 0.0) + amps
        if added:
            self.notes.append(
                "loads of board.toml as resistors: "
                + ", ".join(
                    f"{amps:.3g} A on {net}" for net, amps in sorted(added.items())
                )
            )
        return added

    def cap(self, name: str, net: str, farads: float, to: str = "GND") -> None:
        self.add(f"C{name} {self.node(net)} {self.node(to)} {farads:.6g}")

    # ------------------------------------------------------------ result

    @property
    def cuts(self) -> list[tuple[str, str, str]]:
        """(net, reference, pin) of every pin on a deck net whose component is left out."""
        out = []
        for net in sorted(self.nets()):
            if Board.is_ground(net):
                continue
            for part, pin in self.board.on_net(net):
                if (
                    part.ref not in self.included
                    and part.ref not in self.opened
                    and not part.dnp
                ):
                    out.append((net, part.ref, pin.name or pin.number))
        return out

    def text(self, analyses: Iterable[str], save: Iterable[str] = ()) -> str:
        """The complete deck."""
        late = sorted(
            key
            for key, value in self.settings.items()
            if key in self._settings_seen and self._settings_seen[key] != value
        )
        unread = sorted(key for key in self.settings if key not in self._settings_seen)
        if late or unread:
            raise DeckError(
                (
                    f"settings changed after the part that reads them was included: {', '.join(late)}. "
                    if late
                    else ""
                )
                + (
                    f"settings no part model read: {', '.join(unread)}. "
                    if unread
                    else ""
                )
                + "Set deck.settings before deck.include()."
            )
        lines = [
            f"* {self.title}",
            f"* corner: {self.corner.describe()}",
            f".options {' '.join(self.options)}",
            f".temp {self.temp:g}",
        ]
        lines += [f".model {name} {text}" for name, text in self.models.items()]
        for body in self.subckts.values():
            lines += ["", body]
        lines += [""] + self.elements + [""]
        lines += list(analyses)
        save = list(save)
        if save:
            for i in range(0, len(save), 12):
                lines.append(".save " + " ".join(save[i : i + 12]))
        lines.append(".end")
        return "\n".join(lines) + "\n"
