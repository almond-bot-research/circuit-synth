"""Board-level simulation and checks from the generated netlist.

Where :mod:`circuit_synth.fwsim` runs a board's firmware against models of
its parts, this package looks at the board itself, before it is built:

* **netlist checks** (``cs sim check``): voltage domains, open-drain nets,
  I2C buses, straps and programming resistors with their tolerances, rail
  voltages and budgets, LED currents, crystal loads, decoupling, ratings;
* **analogue simulation** (``cs sim analog``): ngspice testbenches whose
  circuit is written from the netlist, with behavioural part models from the
  data sheets, run over corners and Monte Carlo draws;
* **channel estimates** (``cs sim channel``): loss of the high-speed
  channels from the stack-up and estimated lengths, before routing.

Everything a check or simulation knows about the circuit comes from the
netlist ``cs build`` writes and from the part models in
:mod:`circuit_synth.boardsim.parts`; a design supplies only its scenario
(``sim/board.toml`` and ``sim/tb_*.py``).  See ``docs/BOARD_SIM.md``.
"""

from .analysis import Analysis
from .config import Config
from .config import load as load_config
from .netlist import Board, Part, Pin
from .results import FAIL, INFO, PASS, SKIP, WARN, Report, Result

__all__ = [
    "Analysis",
    "Board",
    "Config",
    "FAIL",
    "INFO",
    "PASS",
    "Part",
    "Pin",
    "Report",
    "Result",
    "SKIP",
    "WARN",
    "load_config",
]
