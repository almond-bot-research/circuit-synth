"""Texas Instruments SN74LVC1G74: D-type flip-flop with clear and preset."""

from __future__ import annotations

from typing import Any

from ..netlist import Board, Part
from ..results import FAIL, INFO, PASS, STOPS, Result
from ..spice import blocks
from .base import Fidelity, Param, PartModel, register
from .pindata import sn74lvc1g74 as data

DOC = data.DOC

# Maximum input transition time per volt (6.3), by supply voltage
EDGE_RATE = ((1.65, 20e-9), (2.3, 20e-9), (3.0, 10e-9), (4.5, 5e-9))


def edge_rate_limit(vcc: float) -> float:
    """Slowest allowed input edge in s/V at a supply voltage."""
    limit = EDGE_RATE[0][1]
    for v, t in EDGE_RATE:
        if vcc >= v - 0.3:
            limit = t
    return limit


def _raw(part: Part, name: str) -> str:
    """Net of the pin whose symbol name is exactly ``name`` (``Q`` and ``~{Q}`` differ only in the overbar)."""
    for pin in part.pins.values():
        if pin.name == name:
            return pin.net
    raise KeyError(f"{part.ref}: no pin {name}")


@register
class SN74LVC1G74(PartModel):
    name = "SN74LVC1G74"
    mpn = ("SN74LVC1G74*",)
    doc = DOC
    summary = "single positive-edge-triggered D-type flip-flop with asynchronous clear and preset, 1.65 V to 5.5 V"
    pins = data.PINS
    ratings = {"edge_rate": EDGE_RATE}
    params = {
        "vth": Param.of(
            0.25,
            0.45,
            0.60,
            "input threshold as a fraction of VCC: between VIL 0.8 V and VIH 2.0 V at 3.0 V to 3.6 V",
        ),
        "vcc_min": Param.of(
            0.8,
            1.2,
            1.5,
            "supply above which the logic works: data retention is guaranteed from 1.5 V; below that the state is not defined",
        ),
        "rout": Param.of(
            10.0,
            17.0,
            25.0,
            "output resistance: VOL 0.4 V at 16 mA, VOH 2.4 V at -16 mA with VCC = 3 V",
        ),
    }
    fidelity = Fidelity(
        "behavioural",
        captures=(
            "the function table: preset and clear (asynchronous, active low, both low gives both outputs high), data taken on the rising clock edge",
            "master and slave latch as level-sensitive stages, so a slow clock edge is followed, not skipped",
            "input thresholds as a fraction of VCC with their spread; push-pull outputs from VCC through the output resistance, high impedance without a supply",
            'the state after power-up as a scenario setting ("<address>.init" = 0 or 1), because the data sheet does not define it',
        ),
        omits=(
            "propagation delays and setup / hold times (nanoseconds; the model's stages settle in about 1 us)",
            "what the real part does on a clock edge slower than the data sheet allows (oscillation, several clock events): the model clocks once",
            "supply current while an input sits between the logic levels",
        ),
        figures=(
            "table 8-1 function table",
            "6.3 recommended operating conditions",
            "6.5 electrical characteristics",
        ),
    )

    def facts(self, part: Part, an: Any) -> dict[str, Any]:
        f: dict[str, Any] = {}
        for name in ("CLK", "D", "~{CLR}", "~{PRE}", "Q", "~{Q}"):
            try:
                f[name] = _raw(part, name)
            except KeyError:
                pass
        return f

    def checks(self, part: Part, an: Any) -> list[Result]:
        f = an.facts(part)
        who = f"{part.ref} {part.value} ({part.address})"
        out: list[Result] = []
        d = f.get("D")
        if d and (Board.is_ground(d) or an.rail(d) is not None):
            what = "low" if Board.is_ground(d) else "high"
            out.append(
                Result(
                    "",
                    f"{who}: function as wired",
                    INFO,
                    f"D tied {what}: a rising edge on {f.get('CLK')} sets Q {what}; preset on {f.get('~{PRE}')}, clear on {f.get('~{CLR}')}",
                    "",
                    f"{DOC}, table 8-1",
                )
            )
        rail = an.supply_rail(part, "VCC")
        if rail is not None:
            limit = edge_rate_limit(rail.vnom)
            out.append(
                Result(
                    "",
                    f"{who}: clock edge rate",
                    INFO,
                    f"limit {limit * 1e9:g} ns/V at {rail.vnom:g} V",
                    "",
                    f"{DOC}, 6.3",
                    "Not checkable from the netlist: the edge on CLK comes out of the transient simulation (see the power-on testbench).",
                )
            )
            ok = 1.65 <= rail.vmin and rail.vmax <= 5.5
            out.append(
                Result(
                    "",
                    f"{who}: supply range",
                    PASS if ok else FAIL,
                    f"{rail.vmin:.2f} V to {rail.vmax:.2f} V",
                    "1.65 V to 5.5 V",
                    f"{DOC}, 6.3",
                    "",
                    "" if ok else STOPS,
                )
            )
        return out

    def spice(self, part: Part, deck: Any) -> None:
        x = part.ref.lower()
        p = lambda key: deck.p(part, key)  # noqa: E731
        vcc = deck.n(part, "VCC")
        node = {
            name: deck.node(_raw(part, name))
            for name in ("CLK", "D", "~{CLR}", "~{PRE}", "Q", "~{Q}")
        }
        clk, d, clr, pre, q, qn = (
            node[k] for k in ("CLK", "D", "~{CLR}", "~{PRE}", "Q", "~{Q}")
        )
        th = p("vth")
        init = float(deck.setting(f"{part.address}.init", 0))
        blocks.comparator(
            deck, f"{x}_pw", vcc, "0", f"{x}_pw", p("vcc_min"), p("vcc_min") - 0.1, 1e-6
        )
        # logic inputs: 1 when the pin is above the threshold (a fraction of VCC)
        for name, pin in (("c", clk), ("d", d), ("clr", clr), ("pre", pre)):
            if pin == "0":
                deck.add(f"V{x}_{name} {x}_{name} 0 0")
                continue
            deck.add(
                f"B{x}_{name}x {x}_{name}x 0 V = 0.5*(1+tanh((v({pin}) - {th:.6g}*v({vcc}) + 0.02*(v({x}_{name})-0.5))/0.004))",
                f"R{x}_{name}x {x}_{name}x {x}_{name} 1k",
                f"C{x}_{name}x {x}_{name} 0 0.2n",
                f"R{x}_{name}l {pin} 0 1g",
            )
        g = 1e-6 / 0.3e-6  # state capacitors are 1 uF: 0.3 us time constant
        a_set = f"(v({x}_pre) < 0.5)"
        a_clr = f"(v({x}_clr) < 0.5)"
        deck.add(
            # master follows D while the clock is low, slave follows the master while it is high;
            # preset and clear override both; without a supply the state goes to the scenario's initial value
            f"B{x}_m 0 {x}_m I = v({x}_pw) < 0.5 ? ({init:g} - v({x}_m))*{g:.6g} : ({a_set} ? (1 - v({x}_m))*{g:.6g} : ({a_clr} ? (0 - v({x}_m))*{g:.6g} : (v({x}_c) < 0.5 ? (v({x}_d) - v({x}_m))*{g:.6g} : 0)))",
            f"C{x}_m {x}_m 0 1u",
            f"R{x}_m {x}_m 0 1e12",
            f"B{x}_s 0 {x}_s I = v({x}_pw) < 0.5 ? ({init:g} - v({x}_s))*{g:.6g} : ({a_set} ? (1 - v({x}_s))*{g:.6g} : ({a_clr} ? (0 - v({x}_s))*{g:.6g} : (v({x}_c) > 0.5 ? ((v({x}_m) > 0.5 ? 1 : 0) - v({x}_s))*{g:.6g} : 0)))",
            f"C{x}_s {x}_s 0 1u",
            f"R{x}_s {x}_s 0 1e12",
            f"B{x}_q {x}_q 0 V = v({x}_pre) < 0.5 ? 1 : (v({x}_clr) < 0.5 ? 0 : (v({x}_s) > 0.5 ? 1 : 0))",
            f"B{x}_qn {x}_qn 0 V = v({x}_clr) < 0.5 ? 1 : (v({x}_pre) < 0.5 ? 0 : (v({x}_s) > 0.5 ? 0 : 1))",
            f"R{x}_ql {x}_q 0 1meg",
            f"R{x}_qnl {x}_qn 0 1meg",
            f"B{x}_icc {vcc} 0 I = 1u*min(max(v({vcc}), 0), 1)",
        )
        rout = p("rout")
        blocks.push_pull(deck, f"{x}_oq", q, vcc, f"{x}_q", f"{x}_pw", rout)
        blocks.push_pull(deck, f"{x}_oqn", qn, vcc, f"{x}_qn", f"{x}_pw", rout)
        deck.add(f"C{x}_oq {q} 0 4p", f"C{x}_oqn {qn} 0 4p")


__all__ = ["SN74LVC1G74", "edge_rate_limit"]
