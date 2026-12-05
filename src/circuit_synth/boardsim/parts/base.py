"""What a part model is.

A part model is the data sheet of one part in a form the tools can use:

* **pin data** (:class:`PinSpec`): what kind of pin it is, which supply it
  runs from, its absolute maximum rating, its input thresholds and output
  levels, internal pulls, and the decoupling the data sheet asks for.  The
  netlist checks (``cs sim check``) work from this.
* **calculations** (:meth:`PartModel.facts`, :meth:`PartModel.checks`): what
  the external parts in the netlist configure: an output voltage from a
  feedback divider, a switching frequency from RT, an I2C address from a
  strap level, a current limit from a programming resistor.
* **a SPICE model** (:meth:`PartModel.spice`): a behavioural subcircuit for
  ngspice written from the data sheet.  :class:`Fidelity` states what the
  model captures, what it leaves out and which data sheet figures it uses.

Models live in circuit-synth, not in a design, so that every board using
the part gets the same model.
"""

from __future__ import annotations

import fnmatch
import re
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from ..netlist import Part, Pin

if TYPE_CHECKING:  # pragma: no cover
    from ..analysis import Analysis
    from ..results import Result
    from ..spice.deck import Deck

# Pin kinds.
POWER_IN = "power_in"  # supply input
POWER_OUT = "power_out"  # regulator output, internal LDO output, switched supply output
GND = "gnd"
IN = "in"  # logic input
OUT = "out"  # push-pull output
OD = "od"  # open-drain (or open-collector) output
IO = "io"  # bidirectional, push-pull when driving
IO_OD = "io_od"  # bidirectional open-drain (I2C)
ANALOG = "analog"  # analogue pin: feedback, compensation, sense, timing, crystal
PASSIVE = "passive"  # no semiconductor junction to a supply (connector contact, relay)
NC = "nc"  # not connected inside the part

KINDS = (POWER_IN, POWER_OUT, GND, IN, OUT, OD, IO, IO_OD, ANALOG, PASSIVE, NC)
DRIVES_HIGH = (OUT, IO)
DRIVES_LOW = (OUT, OD, IO, IO_OD)
READS = (IN, IO, IO_OD)

Level = float | str | None  # volts, or an expression of supply pin names: "0.7*VCC"


@dataclass(frozen=True)
class PinSpec:
    """Electrical data of one pin (or a group of like pins) from the data sheet.

    ``name`` is a regular expression matched in full against the pin function
    in the netlist, with KiCad's overbar markup removed.  Voltage levels are
    volts, or text expressions of the part's supply pin names
    (``"VCC+0.3"``, ``"0.7*VDDIO"``, ``"min(VCCA+0.5, 4.2)"``).
    """

    name: str
    kind: str
    supply: str = ""  # supply pin (or internal rail) this pin's circuit runs from
    abs_max: Level = None  # absolute maximum voltage on the pin
    abs_min: float = -0.3
    op_min: float | None = None  # power pins: recommended operating range
    op_max: float | None = None
    vih: Level = None  # lowest input voltage guaranteed to read high
    vil: Level = None  # highest input voltage guaranteed to read low
    voh: Level = None  # lowest high output level (at the data sheet's load)
    vol: Level = None  # highest low output level
    iol: float | None = None  # sink current at which ``vol`` is specified, A
    pull: str = ""  # internal pull: "up:100k" (to ``supply``) or "down:1M"
    tolerant_off: bool = False  # may be driven while its supply is at 0 V
    cin: float | None = None  # pin capacitance, F
    decap: float | None = (
        None  # power pins: capacitance the data sheet asks for at the pin, F
    )
    decap_rail: bool = (
        False  # ``decap`` is asked for the rail as a whole (all pads of this supply together), not per pad
    )
    note: str = ""

    def matches(self, pin_name: str) -> bool:
        return re.fullmatch(self.name, pin_name, re.IGNORECASE) is not None

    def pull_ohms(self) -> tuple[str, float] | None:
        """Internal pull as (direction, ohms)."""
        if not self.pull:
            return None
        direction, _, text = self.pull.partition(":")
        from ..values import parse

        return direction, parse(text + "Ω").nominal


@dataclass(frozen=True)
class Fidelity:
    """What a model is good for.  Printed by ``cs sim models``.

    Written for SPICE models; a model without one may state the same about
    its pin data (kind "pin data").
    """

    kind: str  # "behavioural", "averaged", "switching", "vendor", "data sheet fit", "pin data"
    captures: tuple[str, ...]
    omits: tuple[str, ...]
    figures: tuple[str, ...] = ()  # data sheet tables/figures the numbers come from
    origin: str = (
        "written from the data sheet"  # for a vendor model: where it came from
    )
    licence: str = ""  # for a vendor model: the licence that allows shipping it


@dataclass(frozen=True)
class RailOut:
    """A supply a part makes: a regulator output or a switched copy of its input."""

    net: str
    vmin: float
    vnom: float
    vmax: float
    source_net: str | None  # the net it is made from
    why: str  # e.g. "0.8 V x (1 + 71.5k/5.1k)"
    enable_net: str | None = None
    current_limit: tuple[float, float, float] | None = None  # (min, typ, max) A


@dataclass(frozen=True)
class I2CPort:
    """One I2C target (or controller) interface of a part."""

    scl: str  # net
    sda: str  # net
    addresses: tuple[
        int, ...
    ]  # 7-bit addresses the part answers to; empty for a controller
    cin: float = 10e-12  # capacitance of each pin
    role: str = "target"  # or "controller"
    why: str = ""  # how the address follows from the straps


@dataclass(frozen=True)
class SwitchPath:
    """One channel of a signal switch (analogue switch, bus switch): two pins joined while it is on.

    The checks follow a net through a channel that can be on: the pull-ups
    and the pins of the far side count on the near side, with ``r_on`` in
    series and ``c_on`` added once (I2C rise time, levels, sink currents).
    A channel is open while its supply or its control input is low; the
    sequencing check uses that to tell from which sequencing group on a
    source on one side reaches a pin on the other.
    """

    a: str  # net on one pin
    b: str  # net on the other pin
    name: str  # pin names of the channel, for texts: "S1-D1"
    pins: tuple[str, str]  # pin numbers of the two ends (``a``, ``b``)
    r_on: float  # on-resistance, ohms: data sheet maximum
    c_on: float  # capacitance to ground of the channel while on (both pins together), F: data sheet maximum
    c_off: float  # capacitance to ground of each pin while off, F: data sheet maximum
    supply: str  # supply pin of the part
    enable: str | None = None  # net of the control input; None: on whenever powered
    enable_name: str = ""  # pin name of the control input
    enable_high: bool = True  # on while the control input is high (False: while it is low)
    off_protected: bool = (
        False  # stays open with the supply at 0 V and a voltage on its pins (powered-off protection)
    )
    leak_off: float | None = (
        None  # highest current through a pin of the open channel, powered or not, A
    )
    source: str = ""  # where the figures are in the data sheet

    def other(self, net: str) -> str:
        return self.b if net == self.a else self.a


@dataclass(frozen=True)
class HighSide:
    """A transistor between a supply and a net, used as a switch: a PNP with its emitter on the rail.

    While it is on, the net sits at the supply less ``drop``; while it is
    off, ``leak`` flows into whatever holds the net low.  The checks take
    the on level as the net's level (a net's level is the one it has when
    nothing pulls it low), count the supply as a source of the net, and
    work out the off level of the nets behind it from ``leak``.
    """

    net: str  # the net it pulls up (the collector's)
    supply: str  # net of the supply (the emitter's)
    pin: str  # name of the pin on ``net``, for texts
    drop: float  # highest voltage across the transistor while on, V: data sheet maximum (VCE(sat))
    i_max: float  # current up to which ``drop`` is stated, A
    control: str = ""  # net of the control terminal (the base)
    leak: float | None = (
        None  # highest current through the transistor while off, A: the largest figure the data sheet states
    )
    leak_at: str = ""  # the condition of ``leak``, for texts: "ICBO at 150 degC"
    source: str = ""  # where the figures are in the data sheet


@dataclass(frozen=True)
class Param:
    """A model parameter with its data sheet spread, for corners and Monte Carlo."""

    typ: float
    lo: float
    hi: float
    source: str = ""
    # Another parameter of the same model whose Monte Carlo draw this one follows (same place in its own range).
    # For the two thresholds of one comparator: they come from one reference and move together, so the
    # hysteresis keeps its sign and about its size. Drawn apart, a falling threshold can end above its rising one.
    tracks: str = ""

    @classmethod
    def of(
        cls, lo: float, typ: float, hi: float, source: str = "", tracks: str = ""
    ) -> "Param":
        return cls(typ, lo, hi, source, tracks)

    @classmethod
    def pct(cls, typ: float, percent: float, source: str = "") -> "Param":
        return cls(typ, typ * (1 - percent / 100), typ * (1 + percent / 100), source)


class PartModel:
    """Base class of every part model.  Subclasses fill in what they know."""

    name: str = ""
    mpn: tuple[
        str, ...
    ] = ()  # glob patterns on the manufacturer part number or the value
    doc: str = ""  # data sheet: maker, document number, revision
    summary: str = ""
    pins: tuple[PinSpec, ...] = ()
    internal_rails: dict[str, tuple[float, float, float]] = (
        {}
    )  # name -> (min, nom, max) V
    fidelity: Fidelity | None = None
    params: dict[str, Param] = {}
    kind: str = (
        ""  # for discretes and clock sources: "led", "diode", "nmos", "crystal", "oscillator", ...
    )
    ratings: dict[str, Any] = (
        {}
    )  # data sheet numbers the checks use (see the kind's check)
    conversion: str = (
        ""  # "switching", "linear" or "switch" for parts that make a rail from another
    )
    efficiency: float = 0.9  # switching converters: efficiency used by the power budget
    divider_ok: tuple[
        str, ...
    ] = ()  # input pins meant to sit between logic levels (handled by ``checks``)

    # ------------------------------------------------------------ pin data

    def pin_spec(self, pin: Pin, part: Part | None = None) -> PinSpec | None:
        """Data for one pin of the netlist, or None when the model has none.

        ``part`` is given so that a model can answer by how the pin is used
        (a transistor's gate is a logic input only when its source is grounded).
        """
        name = pin.clean_name
        for spec in self.pins:
            if spec.matches(name):
                return spec
        return None

    # ------------------------------------------------------------ calculations

    def rails(self, part: Part, an: "Analysis") -> list[RailOut]:
        """Supplies this part makes."""
        return []

    def facts(self, part: Part, an: "Analysis") -> dict[str, Any]:
        """What the external parts configure (address, frequency, limit, ...)."""
        return {}

    def checks(self, part: Part, an: "Analysis") -> list["Result"]:
        """Checks of the part's configuration against its own data sheet."""
        return []

    def i2c(self, part: Part, an: "Analysis") -> list[I2CPort]:
        return []

    def switches(self, part: Part, an: "Analysis") -> list[SwitchPath]:
        """Signal paths this part opens and closes between two of its pins."""
        return []

    def high_side(self, part: Part, an: "Analysis") -> list[HighSide]:
        """Nets this part switches a supply onto (a transistor from the rail).

        Called while the net levels are being worked out: an answer may use
        the netlist and the rails (``an.rails``, ``an.root``), not the
        levels or ``an.pulls``.
        """
        return []

    # ------------------------------------------------------------ SPICE

    def spice(self, part: Part, deck: "Deck") -> None:
        """Add this part to a SPICE deck.  The default says there is no model."""
        raise NotImplementedError(f"no SPICE model for {self.name or part.value}")

    def has_spice(self) -> bool:
        return type(self).spice is not PartModel.spice

    def absorbs(self, part: Part, deck: "Deck") -> list[Part]:
        """Other parts this model stands for in a deck (the switches of an averaged converter)."""
        return []

    # ------------------------------------------------------------ helpers

    def matches(self, part: Part) -> bool:
        return any(
            fnmatch.fnmatchcase(part.mpn, pat) or fnmatch.fnmatchcase(part.value, pat)
            for pat in self.mpn
        )


def normalise(name: str) -> str:
    """A supply pin name as an identifier for level expressions: ``V+`` -> ``V_``."""
    return re.sub(r"\W", "_", name)


@dataclass
class _Registry:
    models: list[PartModel] = field(default_factory=list)

    def add(self, model: PartModel) -> PartModel:
        self.models.append(model)
        return model

    def find(self, part: Part) -> PartModel | None:
        for model in self.models:
            if model.matches(part):
                return model
        return None


REGISTRY = _Registry()


def register(cls: type[PartModel]) -> type[PartModel]:
    """Class decorator: make one instance of the model known to :func:`find`."""
    REGISTRY.add(cls())
    return cls
