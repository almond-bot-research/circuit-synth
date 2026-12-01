"""I2C buses: address map, pull-ups, bus capacitance and rise time.

Buses are found from the part models: every model that has an I2C interface
reports its SCL and SDA nets and the addresses its straps select.  Limits
are those of the I2C-bus specification (NXP UM10204 rev. 7, Table 10 and
section 7.1).  The bus capacitance is the sum of the pin capacitances plus a
trace allowance from ``board.toml`` (an estimate until the board is routed).

A bus is followed through **signal switches** that have a model
(``PartModel.switches``) and can be on: the nets on both sides are one bus.
Its pull-ups are those of all its nets, the ones behind a channel with the
channel's on-resistance in series; its capacitance is that of the pins on
all its nets plus the on-capacitance of each channel, and ``trace_pf`` is
then the allowance for the traces of the whole bus.  The rows are those of
the closed bus: a switch that software opens and closes to pick one of
several branches is taken with all of them connected, which is the worst
case for the capacitance but compares addresses that never meet.
"""

from __future__ import annotations

from ..analysis import Analysis
from ..netlist import Part
from ..parts.base import I2CPort, SwitchPath
from ..results import FAIL, INFO, MARGIN, PASS, STOPS, WARN, Result
from . import check

NAME = "i2c"
SPEC = "NXP UM10204 rev. 7 (I2C-bus specification), Table 10"
# speed name -> (bit rate Hz, max rise time s, max bus capacitance F, sink current A at VOL 0.4 V)
MODES = {
    "standard": (100e3, 1000e-9, 400e-12, 3e-3),
    "fast": (400e3, 300e-9, 400e-12, 3e-3),
    "fast-plus": (1e6, 120e-9, 550e-12, 20e-3),
}
DEFAULT_TRACE_PF = 30.0


def ports(an: Analysis) -> dict[tuple[str, str], list[tuple[str, I2CPort]]]:
    """I2C interfaces of all parts, grouped by (SCL net, SDA net)."""
    buses: dict[tuple[str, str], list[tuple[str, I2CPort]]] = {}
    for part in an.board.populated():
        model = an.model(part)
        if model is None:
            continue
        for port in model.i2c(part, an):
            buses.setdefault((port.scl, port.sda), []).append(
                (f"{part.ref} {part.value}", port)
            )
    return buses


def line_nets(an: Analysis, net: str) -> tuple[list[str], list[tuple[Part, SwitchPath]]]:
    """The nets of one bus line: ``net`` and those that signal switches join to it, with the channels between them."""
    nets, hops, stack = [net], [], [net]
    while stack:
        for far, part, path in an.joined(stack.pop()):
            if not any(p is part and q.name == path.name for p, q in hops):
                hops.append((part, path))
            if far not in nets and far not in an.rails and far not in an.internal:
                nets.append(far)
                stack.append(far)
    return nets, hops


def buses(an: Analysis) -> list[dict]:
    """The board's I2C buses: targets on nets that a signal switch joins are on one bus."""
    found: list[dict] = []
    for (scl, sda), members in sorted(ports(an).items()):
        for bus in found:
            if scl in bus["scl_nets"] and sda in bus["sda_nets"]:
                bus["members"] += members
                break
        else:
            scl_nets, scl_hops = line_nets(an, scl)
            sda_nets, sda_hops = line_nets(an, sda)
            found.append(
                {
                    "scl": scl,
                    "sda": sda,
                    "scl_nets": scl_nets,
                    "sda_nets": sda_nets,
                    "hops": {"SCL": scl_hops, "SDA": sda_hops},
                    "members": list(members),
                }
            )
    return found


@check(
    NAME,
    "I2C address conflicts per bus, pull-ups against bus capacitance and rise time",
)
def run(an: Analysis) -> list[Result]:
    out: list[Result] = []
    cfg = an.config
    named = {
        (v.get("scl"), v.get("sda")): (k, v)
        for k, v in (cfg.i2c.items() if cfg else [])
    }
    for found in buses(an):
        scl, sda, members = found["scl"], found["sda"], found["members"]
        # board.toml may name the bus by the nets on either side of a switch.
        key = next(
            (
                (s_net, d_net)
                for s_net in found["scl_nets"]
                for d_net in found["sda_nets"]
                if (s_net, d_net) in named
            ),
            (scl, sda),
        )
        name, settings = named.get(key, (f"{scl}/{sda}", {}))
        mode = settings.get("speed", "fast")
        rate, tr_max, cb_max, i_sink = MODES[mode]
        bus = f"bus {name}"
        # addresses
        seen: dict[int, list[str]] = {}
        for who, port in members:
            for addr in port.addresses:
                seen.setdefault(addr, []).append(who)
        for addr, who in (
            settings.get("also", {}).items()
            if isinstance(settings.get("also"), dict)
            else []
        ):
            seen.setdefault(int(addr, 0), []).append(str(who))
        listing = ", ".join(f"0x{a:02X} {'+'.join(w)}" for a, w in sorted(seen.items()))
        clashes = {a: w for a, w in seen.items() if len(w) > 1}
        if clashes:
            out.append(
                Result(
                    NAME,
                    f"{bus}: address conflict",
                    FAIL,
                    ", ".join(
                        f"0x{a:02X}: {' and '.join(w)}" for a, w in clashes.items()
                    ),
                    "one target per address",
                    SPEC,
                    severity=STOPS,
                )
            )
        else:
            out.append(
                Result(
                    NAME,
                    f"{bus}: addresses",
                    PASS if seen else INFO,
                    listing or "no targets with a model",
                    "one target per address",
                    SPEC,
                    "; ".join(p.why for _, p in members if p.why),
                )
            )
        expected = settings.get("expect")
        if expected:
            want = {int(str(k), 0): v for k, v in expected.items()}
            got = {a for a in seen}
            if set(want) != got:
                out.append(
                    Result(
                        NAME,
                        f"{bus}: address map against the design's intent",
                        FAIL,
                        listing,
                        ", ".join(f"0x{a:02X} {v}" for a, v in sorted(want.items())),
                        settings.get("source", "board.toml"),
                        severity=STOPS,
                    )
                )
            else:
                out.append(
                    Result(
                        NAME,
                        f"{bus}: address map against the design's intent",
                        PASS,
                        listing,
                        ", ".join(f"0x{a:02X} {v}" for a, v in sorted(want.items())),
                        settings.get("source", "board.toml"),
                    )
                )
        # pull-ups, capacitance, rise time (per line)
        trace_pf = float(settings.get("trace_pf", DEFAULT_TRACE_PF))
        for line, net in (("SCL", scl), ("SDA", sda)):
            nets = found["scl_nets"] if line == "SCL" else found["sda_nets"]
            hops = found["hops"][line]
            level = an.level(net)
            pulls = [
                (other, ohms, who)
                for other, ohms, who in an.pulls(net)
                if other in an.rails or other in an.internal
            ]
            if not pulls or level is None:
                out.append(
                    Result(
                        NAME,
                        f"{bus} {line} ({net}): pull-up",
                        FAIL,
                        "none found",
                        "a pull-up to the bus supply",
                        SPEC,
                        severity=STOPS,
                    )
                )
                continue
            r_par = 1.0 / sum(1.0 / ohms for _, ohms, _ in pulls)
            vdd = max(an.rail(o).vmax for o, _, _ in pulls)
            r_min = (vdd - 0.4) / i_sink
            desc = " || ".join(f"{ohms / 1e3:.3g}k ({who})" for _, ohms, who in pulls)
            cap = trace_pf * 1e-12
            # The two pins of a channel that is on count once, as its on-capacitance.
            channel_pins = {
                (part.ref, number) for part, path in hops for number in path.pins
            }
            for bus_net in nets:
                for part, pin in an.board.on_net(bus_net):
                    if (part.ref, pin.number) in channel_pins:
                        continue
                    spec = an.spec(part, pin)
                    if spec is not None and spec.kind in (
                        "io_od",
                        "in",
                        "io",
                        "od",
                        "analog",
                    ):
                        cap += spec.cin if spec.cin is not None else 10e-12
            cap += sum(path.c_on for _part, path in hops)
            t_rise = 0.8473 * r_par * cap
            note = f"Pin capacitances from the data sheets (10 pF where not stated) plus {trace_pf:.0f} pF for traces, an estimate until the board is routed."
            if hops:
                note += (
                    f" The line is {' + '.join(nets)}, joined by "
                    + ", ".join(
                        f"{part.ref} {part.value} {path.name} ({path.r_on:g} Ohm at the most in series with the pull-ups behind it, {path.c_on * 1e12:g} pF at the most)"
                        for part, path in hops
                    )
                    + ": the pins and pull-ups of all these nets are counted, and the trace allowance is for all of them together."
                )
            status = PASS if r_par >= r_min else FAIL
            out.append(
                Result(
                    NAME,
                    f"{bus} {line}: pull-up {r_par / 1e3:.2f} kOhm = {desc}",
                    status,
                    f"sink current {(vdd - 0.4) / r_par * 1e3:.2f} mA",
                    f">= {r_min:.0f} Ohm ({i_sink * 1e3:.0f} mA at 0.4 V)",
                    SPEC,
                    "",
                    STOPS if status == FAIL else "",
                )
            )
            status = PASS if t_rise <= tr_max and cap <= cb_max else FAIL
            if status == PASS and t_rise > 0.7 * tr_max:
                status = WARN
            out.append(
                Result(
                    NAME,
                    f"{bus} {line}: rise time at {rate / 1e3:.0f} kHz",
                    status,
                    f"{t_rise * 1e9:.0f} ns with {cap * 1e12:.0f} pF",
                    f"<= {tr_max * 1e9:.0f} ns, <= {cb_max * 1e12:.0f} pF",
                    SPEC,
                    note,
                    MARGIN if status != PASS else "",
                )
            )
    if not out:
        out.append(
            Result(NAME, "I2C buses", INFO, "no part with an I2C model on this board")
        )
    return out
