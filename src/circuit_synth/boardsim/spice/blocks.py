"""Building blocks of the behavioural part models.

Every IC model in :mod:`circuit_synth.boardsim.parts` is put together from
a handful of blocks, so that they all behave alike numerically:

* **logic nodes** run from 0 to 1 V and are states held on a capacitor
  behind 1 kOhm, so that every decision takes a finite time (``tau``) and
  the simulator always has a continuous function to step through;
* a **comparator** is a steep ``tanh`` of the input difference with its
  hysteresis fed back from its own output;
* a **latch** has two thresholds and holds in between, with no feedback
  from its output to its thresholds: for a comparator whose input rests a
  few millivolts from one threshold of a wide band (see :func:`latch`);
* an **output stage** is a switch to ground (open drain) or a source behind
  the output resistance that follows the supply (push-pull).

Expressions are written with ``{...}`` and ngspice's B sources only; no
XSPICE code model is used, so the decks run on any ngspice build.
"""

from __future__ import annotations

from .deck import Deck

# Comparator with hysteresis.  out -> 1 when v(inp,inn) rises above vr, -> 0 when it falls below vf.
CMP = """
.subckt cs_cmp inp inn out params: vr=1 vf=0.9 tau=1u w=2m
Bx x 0 V = 0.5*(1+tanh((v(inp,inn) - (vr - (vr-vf)*v(out)))/w))
Rx x out 1k
Cx out 0 {tau/1k}
.ends
"""

# Two-threshold latch.  out -> 1 while v(inp,inn) is above vs, -> 0 while it is below vr, and holds in between.
LATCH = """
.subckt cs_latch inp inn out params: vs=1 vr=0 tau=1u w=2m
Bq 0 out I = (0.5*(1+tanh((v(inp,inn) - vs)/w))*(1 - v(out)) - 0.5*(1 - tanh((v(inp,inn) - vr)/w))*v(out))*1e-6/tau
Cq out 0 1u
Rq out 0 1e12
.ends
"""

# Open-drain output: pulls `pin` to `ref` through ron while v(ctl) > 0.5.
OD = """
.subckt cs_od pin ref ctl params: ron=10 roff=100meg
S1 pin ref ctl 0 cs_sw_od
.model cs_sw_od sw(vt=0.5 vh=0.1 ron={ron} roff={roff})
.ends
"""

# Push-pull output: `pin` follows v(ctl) (0..1) times the supply through rout; high impedance while v(on) < 0.5.
PP = """
.subckt cs_pp pin vcc ref ctl on params: rout=25
Bt t ref V = v(vcc,ref) * min(max(v(ctl), 0), 1)
S1 t pin on 0 cs_sw_pp
.model cs_sw_pp sw(vt=0.5 vh=0.1 ron={rout} roff=1g)
.ends
"""


def comparator(
    deck: Deck,
    name: str,
    inp: str,
    inn: str,
    out: str,
    vr: float,
    vf: float,
    tau: float = 1e-6,
    w: float | None = None,
) -> None:
    """A comparator with thresholds ``vr`` (rising) and ``vf`` (falling) on ``v(inp) - v(inn)``."""
    deck.subckt("cs_cmp", CMP)
    if w is None:
        w = max(min(2e-3, abs(vr - vf) / 8), 2e-5)
    deck.add(
        f"X{name} {inp} {inn} {out} cs_cmp vr={vr:.6g} vf={vf:.6g} tau={tau:.6g} w={w:.6g}"
    )


def latch(
    deck: Deck,
    name: str,
    inp: str,
    inn: str,
    out: str,
    v_set: float,
    v_reset: float,
    tau: float = 1e-6,
    w: float | None = None,
) -> None:
    """A two-threshold latch on ``v(inp) - v(inn)``: set above ``v_set``, reset below ``v_reset``.

    ``out`` moves towards 1 with the time constant ``tau`` while the input
    is above ``v_set``, towards 0 while it is below ``v_reset`` (it passes
    0.5 after 0.69 ``tau``), and keeps its value in between.

    The same function as :func:`comparator` with a wide hysteresis, built
    differently on purpose.  The comparator feeds its output back to its
    threshold, so inside its hysteresis band it has two valid states at
    every instant; when ngspice takes a time step longer than ``tau``
    across an abrupt event, its iteration can settle on the other state
    although the input never reached the threshold.  A comparator whose
    input rests millivolts from one threshold of a band a hundred times as
    wide (an ideal-diode controller's reverse comparator: -4.5 mV to trip,
    +177 mV to release) did exactly that, and then again on every cycle.
    Here the state is the charge of a capacitor and the thresholds do not
    depend on it: at any time step there is one solution.

    What it gives up: an input that goes over a threshold for less than
    ``tau`` leaves the state part of the way, and it stays there.
    """
    deck.subckt("cs_latch", LATCH)
    if w is None:
        w = max(min(2e-3, abs(v_set - v_reset) / 8), 2e-5)
    deck.add(
        f"X{name} {inp} {inn} {out} cs_latch vs={v_set:.6g} vr={v_reset:.6g} tau={tau:.6g} w={w:.6g}"
    )


def delay(
    deck: Deck, name: str, inp: str, out: str, rise: float, fall: float = 1e-6
) -> None:
    """A logic delay: ``out`` goes high ``rise`` after ``inp``, low ``fall`` after it.

    A timer, not a filter: a capacitor ramps at a constant rate while the
    input differs from the output, and is put back at once when the input
    returns before the time is up (a counter that starts again).  Because
    the ramp starts from the same level every time, the delays also hold
    when the input changes right after the output has: a fault timer whose
    output removes the fault still stays tripped for the whole ``fall``.
    The output changes at 0.88 and 0.12, which are also the levels the ramp
    rests at, so the ramp always covers 0.76 and both cases take the stated
    time (the output's own edge adds a fiftieth of the shorter delay).
    """
    # puts the ramp back with a time constant of a twentieth of the shorter delay
    fast = 1e-6 * 20 / min(rise, fall)
    up, down = 1e-6 * 0.76 / rise, 1e-6 * 0.76 / fall
    deck.add(
        f"B{name}_c 0 {name}_c I = v({out}) > 0.5 ? (v({inp}) > 0.5 ? (0.88 - v({name}_c))*{fast:.6g} : -{down:.6g}) : (v({inp}) > 0.5 ? {up:.6g} : (0.12 - v({name}_c))*{fast:.6g})",
        f"C{name}_c {name}_c 0 1u",
        f"R{name}_c {name}_c 0 1e12",
        f".ic v({name}_c)=0.12",
        f"B{name}_x {name}_x 0 V = 0.5*(1+tanh((v({name}_c) - 0.5 + 0.38*(2*v({out}) - 1))/0.004))",
        f"R{name}_x {name}_x {out} 1k",
        f"C{name}_x {out} 0 {min(rise, fall) / 50e3 + 1e-12:.6g}",
    )


def open_drain(
    deck: Deck,
    name: str,
    pin: str,
    ctl: str,
    ron: float = 10.0,
    ref: str = "0",
    roff: float = 1e8,
) -> None:
    """An open-drain output that is low while the logic node ``ctl`` is high."""
    deck.subckt("cs_od", OD)
    deck.add(f"X{name} {pin} {ref} {ctl} cs_od ron={ron:.6g} roff={roff:.6g}")


def push_pull(
    deck: Deck,
    name: str,
    pin: str,
    vcc: str,
    ctl: str,
    on: str,
    rout: float = 25.0,
    ref: str = "0",
) -> None:
    """A push-pull output at ``v(ctl)`` x supply, high impedance while the logic node ``on`` is low."""
    deck.subckt("cs_pp", PP)
    deck.add(f"X{name} {pin} {vcc} {ref} {ctl} {on} cs_pp rout={rout:.6g}")


def logic(deck: Deck, name: str, out: str, expr: str, tau: float = 1e-7) -> None:
    """A logic node from an expression of other nodes (true when the expression is > 0.5).

    ``expr`` is an ngspice expression that evaluates to about 0 or 1, e.g.
    ``"v(a)*(1-v(b))"`` for *a and not b*.
    """
    deck.add(
        f"B{name} {name}_x 0 V = ({expr}) > 0.5 ? 1 : 0",
        f"R{name} {name}_x {out} 1k",
        f"C{name} {out} 0 {tau / 1e3:.6g}",
    )


def above(node: str, level: str | float, width: float = 0.02) -> str:
    """Smooth 0..1 expression that is 1 when ``v(node)`` is above ``level``."""
    return f"(0.5*(1+tanh((v({node}) - ({level}))/{width:g})))"
