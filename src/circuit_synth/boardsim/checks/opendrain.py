"""Open-drain nets without a pull-up, pull-ups too strong for the driver, inputs nothing drives."""

from __future__ import annotations

from ..analysis import Analysis
from ..netlist import Board
from ..results import FAIL, MARGIN, PASS, SKIP, STOPS, WARN, Result
from . import check

NAME = "opendrain"


@check(
    NAME, "open-drain nets have a pull-up the driver can sink; no logic input floats"
)
def run(an: Analysis) -> list[Result]:
    out: list[Result] = []
    n_od = bad_od = n_in = bad_in = n_sink = bad_sink = unsure = 0
    for net in sorted(an.board.nets):
        if Board.is_ground(net) or Board.is_unconnected(net) or net in an.rails:
            continue
        if an.switch_node(net):
            continue  # a converter's switching node: a power stage drives it, it is no logic net
        use = an.use(net)
        level = an.level(net)
        if use.open_drain and not use.push_pull:
            listeners = [
                x
                for x in use.readers
                if (x[0].ref, x[1].number)
                not in {(p.ref, pin.number) for p, pin, _ in use.open_drain}
            ]
            n_od += 1
            drivers = ", ".join(
                f"{p.ref}.{pin.clean_name}" for p, pin, _ in use.open_drain
            )
            if level is None or (level.how == "resistors" and not level.rails):
                # A node between two stacked transistors (drain of one on the source of the next) is no output.
                analog = [
                    x
                    for x in use.analog
                    if getattr(an.model(x[0]), "kind", "") not in ("nmos", "pmos")
                ]
                if listeners or use.passive or analog:
                    bad_od += 1
                    heard = (
                        ", ".join(
                            f"{p.ref}.{pin.clean_name}" for p, pin, _ in listeners
                        )
                        or "a connector or test point"
                    )
                    out.append(
                        Result(
                            NAME,
                            f"{net}: open-drain output without pull-up",
                            FAIL,
                            f"driven by {drivers}; read by {heard}",
                            "a pull-up to the reader's supply",
                            "open-drain outputs cannot drive high",
                            severity=STOPS,
                            fix="add a pull-up resistor to the reader's supply",
                        )
                    )
            else:
                # Current the driver must sink at its specified low level.
                for d_part, d_pin, d_spec in use.open_drain:
                    if d_spec.iol is None:
                        continue
                    vol = an.evaluate(d_spec.vol, d_part, "max") or 0.4
                    amps = 0.0
                    for other, ohms, _who in an.pulls(net):
                        rail = an.rails.get(other)
                        if rail is not None and rail.vmax > vol:
                            amps += (rail.vmax - vol) / ohms
                    n_sink += 1
                    if amps > d_spec.iol * 1.0001:
                        bad_sink += 1
                        model = an.model(d_part)
                        out.append(
                            Result(
                                NAME,
                                f"{net}: pull-up current into {d_part.ref}.{d_pin.clean_name}",
                                WARN,
                                f"{amps * 1e3:.2f} mA",
                                f"{d_spec.iol * 1e3:.2f} mA at VOL {vol:.2f} V",
                                model.doc if model else "",
                                "The output still pulls low, but not to the VOL the data sheet guarantees.",
                                MARGIN,
                            )
                        )
        if use.readers and not (use.push_pull or use.open_drain or use.passive):
            # Inputs with no driver at all: fine when a resistor (or internal pull) sets the level.
            n_in += 1
            if level is None:
                pins = ", ".join(
                    f"{p.ref}.{pin.clean_name}" for p, pin, _ in use.readers
                )
                # A pin of a part without a model may well be the driver (an MCU's output): not knowable here.
                maybe = [
                    f"{p.ref}.{pin.clean_name}"
                    for p, pin in use.unknown
                    if p.prefix not in ("D", "Q") and an.model(p) is None
                ]
                if maybe:
                    unsure += 1
                    out.append(
                        Result(
                            NAME,
                            f"{net}: input whose driver may be a part without a model",
                            SKIP,
                            f"{pins}; on the net: {', '.join(maybe)}",
                            "a driver, a pull resistor or an internal pull",
                            "",
                            "the pins of a part without a model are not known to drive or not: a model of it would decide",
                        )
                    )
                    continue
                bad_in += 1
                out.append(
                    Result(
                        NAME,
                        f"{net}: input with nothing driving it",
                        FAIL,
                        pins,
                        "a driver, a pull resistor or an internal pull",
                        "a floating CMOS input has no defined level",
                        severity=MARGIN,
                        fix="tie the input to a rail or ground, through a resistor if it may be driven later",
                    )
                )
    src = "pin types and VOL/IOL from each part's data sheet"
    out.append(
        Result(
            NAME,
            "open-drain nets have a pull-up",
            PASS if not bad_od else FAIL,
            f"{n_od} nets checked, {bad_od} without",
            "",
            src,
            "A pull-up counts when a resistor or an internal pull connects the net to a rail. An internal pull-up ends on "
            "the part's supply pin: where that pin is on no rail, on the net its supply pin is on, and it counts when "
            "resistors connect that net to a rail.",
        )
    )
    out.append(
        Result(
            NAME,
            "pull-up current within the driver's rated sink current",
            PASS if not bad_sink else WARN,
            f"{n_sink} drivers checked, {bad_sink} above",
            "",
            src,
            "Only drivers whose data sheet states the sink current at VOL.",
        )
    )
    out.append(
        Result(
            NAME,
            "inputs without a driver have a defined level",
            PASS if not bad_in else FAIL,
            f"{n_in} nets checked, {bad_in} floating"
            + (
                f", {unsure} with a part without a model on them (not decided)"
                if unsure
                else ""
            ),
            "",
            src,
            "Inputs on nets that go to a connector or test point count as driven.",
        )
    )
    return out
