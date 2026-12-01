"""ngspice decks built from the netlist, run in batch mode, and measured."""

from .corner import TYP, Corner, monte_carlo
from .deck import Deck, DeckError
from .runner import Plot, Run, SpiceError, find_ngspice, read_raw, run

__all__ = [
    "TYP",
    "Corner",
    "Deck",
    "DeckError",
    "Plot",
    "Run",
    "SpiceError",
    "find_ngspice",
    "monte_carlo",
    "read_raw",
    "run",
]
