"""Voltage domains: every net's level against every pin's ratings and thresholds.

Three questions per signal pin:

1. **Absolute maximum.**  Can the net sit higher than the pin's rating?  The
   net's level is the supply of its push-pull driver or the solution of the
   resistor network between the rails, at the top of the rails' tolerance;
   the rating is taken at the bottom of the pin's own supply tolerance.  A
   net and a rating that hang on the same rail track each other and are
   compared at nominal.
2. **Logic levels.**  Is the net's high level above the input's VIH and the
   driver's low level below its VIL?
3. **Sequencing.**  Is the pin driven, or pulled up, from a rail that is up
   before the pin's own supply?  The rating is then the one with that
   supply at 0 V.

A **signal switch** with a model (``PartModel.switches``) is followed: the
level of a net includes what a channel that can be on joins to it, and a
source behind a channel counts for the sequencing question from the group
on in which the channel can be on (its supply up and its control input
high).  A source that is up earlier but stays behind an open channel until
the pin's supply is up gets its own row: PASS when the leakage of the open
channel leaves the pin inside its rating, WARN when it does not or when
nothing on the pin's side holds the net.  A switch without powered-off
protection is given no credit while its own supply is off.

What this cannot see: levels during transitions, anything set by another
semiconductor path (a level shifter FET, a clamp diode), and pins whose part
has no model; the last are listed.
"""

from __future__ import annotations

from ..analysis import Analysis, Level
from ..netlist import Board, Part
from ..parts.base import GND, NC, POWER_IN, POWER_OUT
from ..results import FAIL, MARGIN, PASS, SKIP, STOPS, WARN, Result
from . import check

NAME = "domains"
# Parts whose pins need data to be checked (K: relay coils).
SEMICONDUCTOR_PREFIXES = ("U", "Q", "D", "Y", "J", "K")
HARD_OHMS = 1000.0  # a source stiffer than this can damage an unpowered pin


def _tracking(an: Analysis, level: Level, expr: float | str | None, part: Part) -> bool:
    """True when the net level and the limit come from the same rail and move together."""
    rails = an.rails_in(expr, part)
    return bool(level.rails) and bool(rails) and level.rails <= rails


def _highest(an: Analysis, level: Level, expr: float | str | None, part: Part) -> float:
    """Highest level of a net against a limit that depends on some of the same rails.

    A net fed from several rails (a pull-up on the board and one inside
    the part) can only exceed a limit through the rails the limit does not
    track: the level is then the highest of those, never more than the net's
    own maximum.
    """
    own = an.rails_in(expr, part)
    foreign = [an.rail(n) for n in level.rails if n not in own]
    foreign = [r for r in foreign if r is not None]
    if not own or not foreign or len(foreign) == len(level.rails):
        return level.vmax
    return min(level.vmax, max(r.vmax for r in foreign))


def _sources(an: Analysis, net: str) -> list[tuple[str, float, str, str]]:
    """What can pull a net high without passing a signal switch: (rail net, source resistance, description, sequencing group if not the rail's)."""
    return [
        (src.rail, src.ohms, src.text, src.group)
        for src in an.sources(net, through=False)
    ]


def _gate(
    an: Analysis, via: tuple, src_index: int
) -> tuple[int, bool, str, float | None]:
    """The switch channels between a source and a pin, as one gate.

    Returns the position of the sequencing group from which all of them can
    be on; whether they are a dependable open circuit until then (a channel
    whose own supply is still off while the source is up must have
    powered-off protection); a description; and the largest leakage of an
    open channel (None when a model does not give one).
    """
    index, sound, texts, leaks = -1, True, [], []
    for part, path in via:
        on, why = an.on_from(part, path)
        index = max(index, on)
        rail = an.supply_rail(part, path.supply) if path.supply else None
        supply_index = an.config.group_index(rail.seq) if rail is not None else -1
        if supply_index > src_index and not path.off_protected:
            sound = False
            why += "; it has no powered-off protection, so it is no open circuit while its own supply is off"
        texts.append(f"{part.ref} {part.value} {path.name}: {why}")
        leaks.append(path.leak_off)
    leak = None if any(x is None for x in leaks) else max(leaks, default=None)
    return index, sound, "; ".join(texts), leak


def _held(an: Analysis, net: str, own_index: int) -> float | None:
    """Resistance that holds a net near 0 V while the rails from ``own_index`` on are off; None when nothing does."""
    cond = 0.0
    for other, ohms, _who in an.pulls(net, through=False):
        rail = an.rail(other)
        if rail is None or ohms <= 0:
            continue
        if rail.vmax == 0.0 or an.config.group_index(rail.seq) >= own_index:
            cond += 1.0 / ohms
    return 1.0 / cond if cond else None


@check(
    NAME,
    "every net's level against every pin's absolute maximum, logic thresholds and supply sequencing",
)
def run(an: Analysis) -> list[Result]:
    out: list[Result] = []
    n_abs = bad_abs = n_logic = bad_logic = n_seq = bad_seq = n_iso = 0
    no_data: dict[str, list[str]] = {}
    cfg = an.config
    for part in an.board.populated():
        model = an.model(part)
        if model is None or not model.pins and not hasattr(model, "pin_spec_table"):
            if model is None and part.prefix in SEMICONDUCTOR_PREFIXES:
                no_data.setdefault(f"{part.value} ({part.mpn or 'no MPN'})", []).append(
                    part.ref
                )
            if model is None:
                continue
        divider_ok = getattr(model, "divider_ok", ())
        for pin in part.pins.values():
            if Board.is_unconnected(pin.net) or Board.is_ground(pin.net):
                continue
            spec = model.pin_spec(pin, part)
            if spec is None:
                if model.pins:
                    out.append(
                        Result(
                            NAME,
                            f"{part.ref} {part.value} pin {pin.clean_name}",
                            SKIP,
                            "no pin data in the model",
                            "",
                            model.doc,
                        )
                    )
                continue
            if spec.kind in (POWER_IN, GND, NC, POWER_OUT):
                continue
            level = an.level(pin.net)
            if level is None:
                continue
            who = f"{part.ref} {part.value} {pin.clean_name} on {pin.net}"
            # 1. absolute maximum
            if spec.abs_max is not None:
                track = _tracking(an, level, spec.abs_max, part)
                rating = an.evaluate(spec.abs_max, part, "nom" if track else "min")
                volts = level.vnom if track else _highest(an, level, spec.abs_max, part)
                if rating is not None:
                    n_abs += 1
                    if volts > rating + 1e-9:
                        bad_abs += 1
                        out.append(
                            Result(
                                NAME,
                                who,
                                FAIL,
                                f"net up to {volts:.2f} V ({level.how})",
                                f"absolute maximum {rating:.2f} V ({spec.abs_max})",
                                model.doc,
                                spec.note,
                                STOPS,
                            )
                        )
            # 2. logic levels
            if (
                spec.kind in ("in", "io", "io_od")
                and spec.vih is not None
                and pin.clean_name not in divider_ok
            ):
                track = _tracking(an, level, spec.vih, part)
                vih = an.evaluate(spec.vih, part, "nom" if track else "max")
                vil = an.evaluate(spec.vil, part, "nom" if track else "min")
                high = (
                    (level.high_nom if track else level.high_min)
                    if level.high_min is not None
                    else (level.vnom if track else level.vmin)
                )
                if vih is not None and high is not None:
                    n_logic += 1
                    use = an.use(pin.net)
                    driven_low = bool(use.push_pull or use.open_drain or use.passive)
                    is_low_strap = (
                        vil is not None and (level.vnom if track else level.vmax) <= vil
                    )
                    if high < vih - 1e-9 and not is_low_strap:
                        bad_logic += 1
                        if vil is not None and not driven_low:
                            text = f"sits at {level.vmin:.2f} to {level.vmax:.2f} V ({level.how}): neither high nor low"
                        else:
                            text = f"high level {high:.2f} V ({level.how})"
                        out.append(
                            Result(
                                NAME,
                                who,
                                FAIL,
                                text,
                                f"VIH {vih:.2f} V"
                                + (f", VIL {vil:.2f} V" if vil is not None else ""),
                                model.doc,
                                spec.note,
                                STOPS,
                            )
                        )
                    # drivers' low level against this input's VIL
                    if vil is not None:
                        for d_part, d_pin, d_spec in use.push_pull + use.open_drain:
                            vol = an.low_level(d_part, d_spec, pin.net)
                            if (
                                vol is not None
                                and d_part.ref != part.ref
                                and vol > vil + 1e-9
                            ):
                                bad_logic += 1
                                out.append(
                                    Result(
                                        NAME,
                                        who,
                                        FAIL,
                                        f"low level of {d_part.ref}.{d_pin.clean_name} up to {vol:.2f} V at the current of this net's pull-ups",
                                        f"VIL {vil:.2f} V",
                                        model.doc,
                                        spec.note,
                                        MARGIN,
                                    )
                                )
            # 3. sequencing
            if (
                cfg
                and cfg.sequence
                and spec.abs_max is not None
                and not spec.tolerant_off
            ):
                own = an.rails_in(spec.abs_max, part)
                if not own and spec.supply:
                    rail = an.supply_rail(part, spec.supply)
                    own = {rail.net} if rail else set()
                own_rails = [
                    r
                    for r in (
                        an.rails.get(n)
                        or (an.supply_rail(part, spec.supply) if spec.supply else None)
                        for n in own
                    )
                    if r is not None
                ]
                own_index = max((cfg.group_index(r.seq) for r in own_rails), default=-1)
                if own_index > 0:
                    for source in an.sources(pin.net):
                        src_net, ohms, text, group = (
                            source.rail,
                            source.ohms,
                            source.text,
                            source.group,
                        )
                        src = an.rail(src_net)
                        if src is None:
                            continue
                        src_index = cfg.group_index(group or src.seq)
                        if src_index < 0 or src_index >= own_index:
                            continue
                        # Behind signal switches the source reaches the pin only once every channel can be on.
                        gate_index, sound, gate_text, leak = (
                            _gate(an, source.via, src_index)
                            if source.via
                            else (-1, True, "", None)
                        )
                        reach_index = max(src_index, gate_index) if sound else src_index
                        rating_off = an.evaluate(
                            spec.abs_max, part, "min", off_after=src_index
                        )
                        if rating_off is None:
                            continue
                        n_seq += 1
                        if src.vmax <= rating_off + 1e-9:
                            continue
                        if reach_index >= own_index:
                            # Isolated until the pin's own supply is up: what is left is the open channel's leakage.
                            n_iso += 1
                            held = _held(an, pin.net, own_index)
                            known = leak is not None
                            volts = leak * held if known and held is not None else None
                            ok = (
                                volts is not None
                                and volts <= max(rating_off, 0.0) + 1e-9
                            )
                            if not ok:
                                bad_seq += 1
                            if volts is not None:
                                left = f"leakage of the open channel at most {leak * 1e6:.3g} uA, {volts * 1e3:.3g} mV across the {held / 1e3:.3g} kOhm that hold the net"
                            elif known:
                                left = f"leakage of the open channel at most {leak * 1e6:.3g} uA, and no resistor holds the net: it flows into the pin"
                            else:
                                left = "the model gives no leakage for the open channel"
                            out.append(
                                Result(
                                    NAME,
                                    f"{who}: driven before its supply",
                                    PASS if ok else WARN,
                                    f"no: {src.vmax:.2f} V from {text} (group {group or src.seq}) stays behind an open switch until group {an.group_name(reach_index)}, "
                                    f"and the pin's supply is in group {own_rails[0].seq}; {left}",
                                    f"{rating_off:.2f} V with the supply at 0 V ({spec.abs_max})",
                                    f"{model.doc}; {'; '.join(path.source for _p, path in source.via)}",
                                    f"Order of the rails from board.toml [sequence]. {gate_text}. Rails in the same sequencing group are taken to rise together; "
                                    "what holds a control input low after its pull-up's rail is up is not looked at.",
                                    "" if ok else MARGIN,
                                )
                            )
                            continue
                        if source.via and reach_index > src_index:
                            # The channel closes before the pin's supply: rate the pin with the rails that are up by then.
                            rating_off = an.evaluate(
                                spec.abs_max, part, "min", off_after=reach_index
                            )
                            if rating_off is None or src.vmax <= rating_off + 1e-9:
                                continue
                        bad_seq += 1
                        hard = ohms < HARD_OHMS
                        amps = (src.vmax - max(rating_off, 0.0)) / max(ohms, 1.0)
                        switch_note = f" {gate_text}." if source.via else ""
                        out.append(
                            Result(
                                NAME,
                                f"{who}: driven before its supply",
                                FAIL if hard else WARN,
                                f"{src.vmax:.2f} V from {text} (group {group or src.seq}) while the pin's supply (group {own_rails[0].seq}) is off"
                                + (
                                    ""
                                    if hard
                                    else f"; {amps * 1e3:.2g} mA through {ohms / 1e3:.3g} kOhm"
                                ),
                                f"{rating_off:.2f} V with the supply at 0 V ({spec.abs_max})",
                                model.doc,
                                (
                                    "Order of the rails from board.toml [sequence]. A resistor limits the current into the pin's protection diode; whether that is acceptable is the part maker's call."
                                    if not hard
                                    else "Order of the rails from board.toml [sequence]."
                                )
                                + switch_note,
                                STOPS if hard else MARGIN,
                            )
                        )
    src = "absolute maximum ratings and DC characteristics of each part's data sheet"
    note = "DC levels only; nets set through a transistor or a clamp diode are not followed."
    out.append(
        Result(
            NAME,
            "signal pins inside absolute maximum",
            PASS if n_abs and not bad_abs else (FAIL if bad_abs else SKIP),
            f"{n_abs} pins checked, {bad_abs} outside",
            "",
            src,
            note,
        )
    )
    out.append(
        Result(
            NAME,
            "logic inputs see valid high and low levels",
            PASS if n_logic and not bad_logic else (FAIL if bad_logic else SKIP),
            f"{n_logic} inputs checked, {bad_logic} findings",
            "",
            src,
            note,
        )
    )
    if cfg and cfg.sequence:
        out.append(
            Result(
                NAME,
                "no pin driven from a rail that is up before the pin's supply",
                PASS if not bad_seq else WARN,
                f"{n_seq} pin/source pairs checked, {bad_seq} findings"
                + (
                    f"; {n_iso} of the pairs are kept apart by a signal switch until the pin's supply is up"
                    if n_iso
                    else ""
                ),
                "",
                src + "; rail order from board.toml",
                "Rails in the same sequencing group are taken to rise together.",
            )
        )
    if no_data:
        listing = "; ".join(
            f"{len(refs)}x {name}: {', '.join(refs)}"
            for name, refs in sorted(no_data.items())
        )
        out.append(
            Result(
                NAME,
                "parts without a model",
                SKIP,
                listing,
                "",
                "",
                "pins of these parts were not checked (`cs sim models` lists the parts that have a model; "
                "CS_SIM_MODEL_PATH adds models kept outside circuit-synth)",
            )
        )
    return out
