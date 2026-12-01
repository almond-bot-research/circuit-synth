"""Crystals: the load the board presents against the load the crystal is cut for.

A crystal runs at its marked frequency only into its specified load
capacitance CL.  The board's load is the two capacitors in series, each in
parallel with its oscillator pin and the trace:

    CL = (C1 + Cpin + Cstray) (C2 + Cpin + Cstray) / (sum)

The frequency error from a wrong load follows from the crystal's motional
capacitance C1 and shunt capacitance C0 (pulling formula), and is added to
the crystal's tolerance, temperature stability and ageing, then held
against what the IC's data sheet (or the interface standard) allows.
Oscillation margin is the oscillator's transconductance over the critical
one, ``gm_crit = 4 ESR (2 pi f)^2 (C0 + CL)^2``, where the data sheet gives
gm.

Stray capacitance is an estimate before layout (``crystal_stray_pf`` in
``board.toml``, default 1 to 3 pF per pin); the span of results covers it.
"""

from __future__ import annotations

import math

from ..analysis import Analysis
from ..netlist import Board, Part
from ..results import FAIL, INFO, MARGIN, PASS, SKIP, WARN, Result
from ..values import try_of
from . import check

NAME = "crystals"


def _consumer(an: Analysis, crystal: Part, nets: list[str]) -> tuple[Part, dict] | None:
    """The oscillator the crystal hangs on, with its data (``xtal`` attribute of its model)."""
    for net in nets:
        for part, _pin in an.board.on_net(net):
            if part.ref == crystal.ref:
                continue
            model = an.model(part)
            if model is not None and getattr(model, "xtal", None):
                return part, model.xtal
    return None


@check(NAME, "crystal load capacitance, frequency error and oscillation margin")
def run(an: Analysis) -> list[Result]:
    out: list[Result] = []
    cfg = an.config
    stray = cfg.raw.get("crystal_stray_pf", [1.0, 3.0]) if cfg else [1.0, 3.0]
    stray_lo, stray_hi = float(stray[0]) * 1e-12, float(stray[1]) * 1e-12
    for part in an.board.populated():
        model = an.model(part)
        kind = getattr(model, "kind", "") if model else ""
        if kind not in ("crystal", "oscillator"):
            continue
        data = getattr(model, "ratings", {})
        who = f"{part.ref} {part.value} ({part.address})"
        if kind == "oscillator":
            # Frequency error of an oscillator against what its consumer needs.
            total = data.get("ppm_total")
            net = next(
                (
                    p.net
                    for p in part.pins.values()
                    if p.clean_name in ("OUT", "OUTPUT", "CLK")
                ),
                None,
            )
            user = None
            if net:
                for other, _pin in an.board.on_net(net):
                    m = an.model(other)
                    if (
                        other.ref != part.ref
                        and m is not None
                        and getattr(m, "clock_ppm", None)
                    ):
                        user = (other, m)
            if total is None:
                out.append(
                    Result(
                        NAME,
                        f"{who}: frequency error",
                        SKIP,
                        "the model has no tolerance data",
                        "",
                        model.doc,
                    )
                )
            elif user is None:
                out.append(
                    Result(
                        NAME,
                        f"{who}: frequency error",
                        INFO,
                        f"+/-{total:g} ppm all-in",
                        "",
                        model.doc,
                        "No consumer with a stated clock accuracy on its output.",
                    )
                )
            else:
                limit, source = user[1].clock_ppm
                ok = total <= limit
                out.append(
                    Result(
                        NAME,
                        f"{who}: frequency error into {user[0].ref} {user[0].value}",
                        PASS if ok else FAIL,
                        f"+/-{total:g} ppm all-in",
                        f"<= +/-{limit:g} ppm",
                        source,
                        data.get("ppm_note", ""),
                        "" if ok else MARGIN,
                    )
                )
            continue
        nets = [
            p.net
            for p in part.pins.values()
            if not Board.is_ground(p.net) and not Board.is_unconnected(p.net)
        ]
        nets = sorted(set(nets))
        if len(nets) != 2:
            out.append(
                Result(
                    NAME,
                    who,
                    SKIP,
                    f"expected two signal pins, found {len(nets)}",
                    "",
                    model.doc,
                )
            )
            continue
        cl_spec = data.get("cl") or (try_of(part).load_c if try_of(part) else None)
        if cl_spec is None:
            out.append(
                Result(
                    NAME,
                    who,
                    SKIP,
                    "no load capacitance in the model or the value",
                    "",
                    model.doc,
                )
            )
            continue
        used = _consumer(an, part, nets)
        cpin = used[1].get("cin", 0.0) if used else 0.0
        caps = []
        for net in nets:
            c = 0.0
            names = []
            for cap, far in an.board.two_terminal(net, ("C",)):
                val = try_of(cap)
                if val is not None and Board.is_ground(far):
                    c += val.nominal
                    names.append((cap.ref, val))
            caps.append((c, names))
        if not all(c for c, _ in caps):
            out.append(
                Result(
                    NAME,
                    f"{who}: load capacitors",
                    FAIL,
                    "no capacitor to ground on "
                    + " or ".join(n for n, (c, _) in zip(nets, caps) if not c),
                    f"CL {cl_spec * 1e12:g} pF",
                    model.doc,
                    "",
                    MARGIN,
                )
            )
            continue
        tol = max(v.tol for _c, names in caps for _r, v in names)

        def load(scale: float, s: float) -> float:
            a, b = (caps[0][0] * scale + cpin + s), (caps[1][0] * scale + cpin + s)
            return a * b / (a + b)

        cl_lo, cl_typ, cl_hi = (
            load(1 - tol, stray_lo),
            load(1.0, 0.5 * (stray_lo + stray_hi)),
            load(1 + tol, stray_hi),
        )
        desc = " + ".join(
            f"{r} {v.text.split()[0]}" for _c, names in caps for r, v in names
        )
        note = (
            f"{desc}; oscillator pin {cpin * 1e12:.1f} pF"
            + (
                f" ({used[0].ref} {used[0].value})"
                if used
                else " (no oscillator model)"
            )
            + f"; stray {stray_lo * 1e12:g} to {stray_hi * 1e12:g} pF per pin, an estimate before layout."
        )
        c0, c1 = data.get("c0"), data.get("c1")
        ppm_limit = used[1].get("ppm") if used else None
        source = used[1].get("source", "") if used else ""
        if c0 is not None and c1 is not None:

            def pull(cl: float) -> float:
                return 1e6 * 0.5 * c1 * (1 / (c0 + cl) - 1 / (c0 + cl_spec))

            p_lo, p_typ, p_hi = pull(cl_hi), pull(cl_typ), pull(cl_lo)
            own = data.get("ppm_total", 0.0)
            worst = own + max(abs(p_lo), abs(p_hi))
            value = f"CL {cl_typ * 1e12:.1f} pF ({cl_lo * 1e12:.1f} to {cl_hi * 1e12:.1f}) for a {cl_spec * 1e12:g} pF crystal: pulled {p_typ:+.0f} ppm ({p_lo:+.0f} to {p_hi:+.0f}); with the crystal's own +/-{own:g} ppm: +/-{worst:.0f} ppm"
            if ppm_limit is None:
                out.append(
                    Result(
                        NAME,
                        f"{who}: frequency error",
                        INFO,
                        value,
                        "",
                        model.doc,
                        note + " No accuracy requirement known for the consumer.",
                    )
                )
            else:
                ok = worst <= ppm_limit
                out.append(
                    Result(
                        NAME,
                        f"{who}: frequency error",
                        PASS if ok else FAIL,
                        value,
                        f"<= +/-{ppm_limit:g} ppm",
                        source,
                        note
                        + f" Pulling from C0 {c0 * 1e12:g} pF, C1 {c1 * 1e15:g} fF ({data.get('c1_source', model.doc)}). "
                        + data.get("ppm_note", ""),
                        "" if ok else MARGIN,
                        (
                            ""
                            if ok
                            else "choose load capacitors that bring CL to the crystal's value"
                        ),
                    )
                )
        else:
            err = max(abs(cl_lo - cl_spec), abs(cl_hi - cl_spec)) / cl_spec
            status = PASS if err <= 0.15 else WARN
            out.append(
                Result(
                    NAME,
                    f"{who}: load capacitance",
                    status,
                    f"{cl_typ * 1e12:.1f} pF ({cl_lo * 1e12:.1f} to {cl_hi * 1e12:.1f})",
                    f"{cl_spec * 1e12:g} pF (the crystal's CL)",
                    model.doc,
                    note
                    + " The crystal's motional capacitance is not in its model, so the error is not converted to ppm; within 15 % counts as matched.",
                    MARGIN if status == WARN else "",
                )
            )
        esr, gm = data.get("esr"), (used[1].get("gm") if used else None)
        f = data.get("f") or (try_of(part).nominal if try_of(part) else None)
        if esr and f and c0 is not None:
            gm_crit = 4 * esr * (2 * math.pi * f) ** 2 * (c0 + cl_hi) ** 2
            if gm:
                margin = gm / gm_crit
                ok = margin >= 5
                out.append(
                    Result(
                        NAME,
                        f"{who}: oscillation margin",
                        PASS if ok else FAIL,
                        f"gm {gm * 1e3:.2f} mA/V over critical {gm_crit * 1e3:.3f} mA/V = {margin:.1f}",
                        ">= 5",
                        f"{source}; margin of 5 is the usual rule (e.g. ST AN2867 section 3.4)",
                        f"ESR {esr:g} Ohm max, C0 {c0 * 1e12:g} pF, CL {cl_hi * 1e12:.1f} pF",
                        "" if ok else MARGIN,
                    )
                )
            else:
                out.append(
                    Result(
                        NAME,
                        f"{who}: oscillation margin",
                        SKIP,
                        f"critical gm {gm_crit * 1e3:.3f} mA/V",
                        "",
                        model.doc,
                        "The oscillator's transconductance is not in its data sheet, so the margin cannot be computed.",
                    )
                )
        drive_max = data.get("drive_max")
        if drive_max and esr and f and used and used[1].get("vpp"):
            # Power in the crystal for a given swing across it: P = ESR * (pi f (C0+CL) Vpp)^2 / 2
            vpp = used[1]["vpp"]
            power = (
                0.5 * esr * (math.pi * f * (c0 + cl_hi) * vpp) ** 2
                if c0 is not None
                else None
            )
            if power is not None:
                ok = power <= drive_max
                out.append(
                    Result(
                        NAME,
                        f"{who}: drive level",
                        PASS if ok else WARN,
                        f"{power * 1e6:.0f} uW at {vpp:g} Vpp",
                        f"<= {drive_max * 1e6:.0f} uW",
                        model.doc,
                        "Upper bound: full swing across the crystal with no series resistor.",
                        "" if ok else MARGIN,
                    )
                )
    if not out:
        out.append(
            Result(
                NAME,
                "crystals",
                INFO,
                "no crystal or oscillator with a model on this board",
            )
        )
    return out
