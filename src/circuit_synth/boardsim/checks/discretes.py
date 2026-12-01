"""Passive parts against their own ratings: capacitor voltage, resistor power.

The rating is what the design's value text states (``"100nF 50V X7R"``,
``"10kΩ 1% 100mW"``).  The stress is the DC level of the nets on both pins
at the top of the rail tolerances.  For a resistor the worst case is taken:
the full level of its higher end across it, as when the other end is pulled
to ground.  Ratings of diodes, transistors and inductors are checked by the
models of the circuits they sit in (group ``config``).
"""

from __future__ import annotations

from .. import capdata
from ..analysis import LINK_OHMS, Analysis
from ..netlist import Board
from ..results import FAIL, INFO, MARGIN, PASS, SKIP, STOPS, WARN, Result
from ..values import fmt, try_of
from . import check

NAME = "ratings"
DERATE_WARN = {
    "polymer": 0.9,
    None: 0.8,
}  # fraction of the rated voltage above which a warning is raised


def _top(an: Analysis, net: str) -> float | None:
    if Board.is_ground(net):
        return 0.0
    level = an.level(net)
    return level.vmax if level is not None else None


@check(NAME, "capacitor voltage ratings and resistor power ratings")
def run(an: Analysis) -> list[Result]:
    out: list[Result] = []
    n_cap = bad_cap = n_res = bad_res = cond_res = n_mpn = 0
    # What could not be checked, per kind: no rating in the value text, no known level on either net.
    skipped = {"C": [0, 0], "R": [0, 0]}
    bad_mpn: dict[tuple, list] = {}
    worst_cap: tuple[float, str] = (0.0, "")
    worst_res: tuple[float, str] = (0.0, "")
    for part in an.board.populated():
        if len(part.pins) != 2 or part.prefix not in ("C", "R"):
            continue
        val = try_of(part)
        if val is None:
            continue
        a, b = (_top(an, pin.net) for pin in part.pins.values())
        nets = " / ".join(pin.net for pin in part.pins.values())
        who = f"{part.ref} {part.value} ({part.address}) on {nets}"
        if part.prefix == "C":
            data = capdata.lookup(part)
            if data is not None and data.nominal is not None:
                n_mpn += 1
                same = abs(data.nominal - val.nominal) <= 0.01 * val.nominal and (
                    val.voltage is None
                    or data.rated is None
                    or abs(data.rated - val.voltage) < 0.5
                )
                if not same:
                    bad_mpn.setdefault((part.value, part.mpn, data), []).append(part)
            if val.voltage is None:
                skipped["C"][0] += 1
                continue
            if a is None and b is None:
                skipped["C"][1] += 1
                continue
            volts = max(a or 0.0, b or 0.0)
            pin_nets = [pin.net for pin in part.pins.values()]
            floating = not any(Board.is_ground(n) for n in pin_nets)
            told = an.across.get(frozenset(pin_nets)) if floating else None
            if told is not None:
                volts = told[0]
            n_cap += 1
            frac = volts / val.voltage
            if frac > worst_cap[0] and not (floating and told is None):
                worst_cap = (frac, f"{who}: {volts:.2f} V of {val.voltage:g} V")
            if volts > val.voltage and floating and told is None:
                out.append(
                    Result(
                        NAME,
                        who,
                        WARN,
                        f"up to {volts:.2f} V on its higher net",
                        f"<= {val.voltage:g} V rated",
                        "rated voltage in the part's value",
                        "Neither end is on ground and no model states the voltage between the two nets: the level of the higher net is an upper bound, not the voltage across the capacitor.",
                        MARGIN,
                    )
                )
            elif volts > val.voltage:
                bad_cap += 1
                out.append(
                    Result(
                        NAME,
                        who,
                        FAIL,
                        f"{volts:.2f} V" + (f" ({told[1]})" if told else ""),
                        f"<= {val.voltage:g} V rated",
                        "rated voltage in the part's value",
                        "",
                        STOPS,
                        "use a capacitor with a higher voltage rating",
                    )
                )
            elif (
                val.dielectric in ("polymer", None)
                and val.nominal >= 10e-6
                and frac > DERATE_WARN.get(val.dielectric, 0.8)
            ):
                out.append(
                    Result(
                        NAME,
                        who,
                        WARN,
                        f"{volts:.2f} V = {frac * 100:.0f} % of the rating",
                        f"<= {val.voltage:g} V rated",
                        "rated voltage in the part's value",
                        "Electrolytic and polymer capacitors are usually run with some voltage margin; the rating itself is not exceeded.",
                        MARGIN,
                    )
                )
        else:
            if val.unit != "ohm" or val.nominal <= LINK_OHMS:
                continue
            if val.power is None:
                skipped["R"][0] += 1
                continue
            if a is None and b is None:
                skipped["R"][1] += 1
                continue
            volts = max(a or 0.0, b or 0.0)
            power = volts**2 / (val.nominal * (1 - val.tol))
            n_res += 1
            frac = power / val.power
            if frac > worst_res[0]:
                worst_res = (
                    frac,
                    f"{who}: {power * 1e3:.1f} mW of {val.power * 1e3:g} mW",
                )
            if power > val.power:
                # Worst case assumed the other end at ground: check whether that can happen.
                lo = min(x for x in (a, b) if x is not None)
                real = (
                    (volts - lo) ** 2 / (val.nominal * (1 - val.tol))
                    if a is not None and b is not None
                    else power
                )
                if real > val.power:
                    bad_res += 1
                    out.append(
                        Result(
                            NAME,
                            who,
                            FAIL,
                            f"{real * 1e3:.0f} mW in steady state",
                            f"<= {val.power * 1e3:g} mW rated",
                            "rated power in the part's value",
                            "",
                            STOPS,
                            "use a larger resistor or a higher value",
                        )
                    )
                else:
                    cond_res += 1
                    out.append(
                        Result(
                            NAME,
                            who,
                            WARN,
                            f"{power * 1e3:.0f} mW if its low end is held at ground ({real * 1e3:.1f} mW with both ends at their resting level)",
                            f"<= {val.power * 1e3:g} mW rated",
                            "rated power in the part's value",
                            "Only matters if the low end can be pulled to ground for longer than the resistor's thermal time constant.",
                            MARGIN,
                        )
                    )
    src = "ratings in the parts' value texts (from the design's parts.py)"
    out.append(
        Result(
            NAME,
            "capacitor DC voltage within rating",
            PASS if n_cap and not bad_cap else (FAIL if bad_cap else SKIP),
            f"{n_cap} capacitors checked, {bad_cap} above; highest: {worst_cap[1] or 'none'}",
            "",
            src,
            f"{skipped['C'][0]} capacitors without a voltage rating in their value and {skipped['C'][1]} on nets of unknown level were not checked. DC level only: ripple and surge are not included.",
        )
    )
    out.append(
        Result(
            NAME,
            "resistor power within rating",
            # Never PASS beside a figure above the rating: a resistor that is over only with its other end at ground
            # has its own WARN row, and this row says so too.
            FAIL if bad_res else WARN if cond_res else PASS if n_res else SKIP,
            f"{n_res} resistors checked, {bad_res} above in steady state, {cond_res} above only if the other end is held at ground; highest: {worst_res[1] or 'none'}",
            "",
            src,
            f"{skipped['R'][0]} resistors without a power rating in their value and {skipped['R'][1]} on nets of unknown level were not checked. The highest is the worst case: the level of the higher end across the resistor. Resistors of 1 Ohm and less (links, current sense) are checked by their circuit's model.",
        )
    )
    for (value, mpn, data), parts in bad_mpn.items():
        refs = ", ".join(f"{x.ref} ({x.address})" for x in parts)
        out.append(
            Result(
                NAME,
                f'part number {mpn} against its value "{value}"',
                FAIL,
                f"the manufacturer's part is {fmt(data.nominal, 'F')} {data.rated:g} V: {refs}",
                "value text and part number name the same capacitor",
                data.note or "manufacturer's data for the part number",
                "The assembler places the part number, not the value text.",
                STOPS,
                "correct the part number (or the value) in the design's parts.py",
            )
        )
    if n_mpn:
        out.append(
            Result(
                NAME,
                "capacitor part numbers match their value texts",
                PASS if not bad_mpn else FAIL,
                f"{n_mpn} capacitors with manufacturer data checked, {sum(len(v) for v in bad_mpn.values())} differ",
                "",
                "manufacturers' data in circuit_synth.boardsim.capdata",
                "Only part numbers with an entry in the capacitor table are checked.",
            )
        )
    if not n_cap and not n_res:
        out.append(Result(NAME, "passive ratings", INFO, "nothing to check"))
    return out
