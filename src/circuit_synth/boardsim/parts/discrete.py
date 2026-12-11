"""Base classes for discrete semiconductors: MOSFETs, diodes, zeners, TVS, LEDs, BJTs.

A discrete part's model is a ``ratings`` table (the data sheet's numbers,
each with where it stands) and a SPICE ``.model`` fitted to them.  No
vendor SPICE file is shipped: the terms under which Infineon, onsemi,
Nexperia, Diodes Inc., Littelfuse, Vishay, TDK and Wurth publish their
models do not allow redistribution, so every model here is a fit to data
sheet numbers, and each class says which.  ``tests/boardsim`` runs each
fitted model at the data sheet's test conditions and compares.

What the fits are good for: DC levels, switching thresholds, conduction
losses, gate charge to within the data sheet's typical curves.  What they
are not: temperature dependence (everything is at 25 degC), avalanche
energy, reverse recovery, safe operating area.  SOA is checked outside
SPICE, from the simulated voltage and current (:mod:`..soa`).
"""

from __future__ import annotations

import math
from typing import Any, NamedTuple

from ..netlist import Board, Part, Pin
from ..results import FAIL, MARGIN, PASS, SKIP, STOPS, WARN, Result
from ..values import fmt, try_of
from .base import (
    ANALOG,
    IN,
    OD,
    PASSIVE,
    Fidelity,
    HighSide,
    Param,
    PartModel,
    PinSpec,
    RailOut,
)

FIT = "data sheet fit"


def _fmt_model(kind: str, params: dict[str, float]) -> str:
    return f"{kind}(" + " ".join(f"{k}={v:.6g}" for k, v in params.items()) + ")"


class Mosfet(PartModel):
    """N- or P-channel MOSFET as an ngspice VDMOS model.

    ``ratings`` keys used: ``vds_max``, ``vgs_max``, ``vgs_th`` (min, typ,
    max), ``vgs_th_id`` (test current), ``vgs_drive`` (lowest gate voltage
    with a specified RDS(on)).  ``vdmos`` holds the fitted model parameters
    at typical threshold; the threshold spread is the model parameter
    ``vth`` and shifts ``vto`` with it.

    The fit (see :func:`fit_vdmos`): ``kp`` from the transconductance,
    ``vto`` from the gate plateau (or a transfer-curve point), ``ksubthres``
    so that the drain current at the typical threshold voltage is the data
    sheet's test current, ``rd + rs`` so that RDS(on) at the stated gate
    voltage is the typical value, capacitances from Ciss / Coss / Crss.
    """

    kind = "nmos"
    channel = "n"
    vdmos: dict[str, float] = {}

    def __init__(self) -> None:
        lo, typ, hi = self.ratings.get("vgs_th", (0.0, 0.0, 0.0))
        self.params = {
            "vth": Param.of(
                lo, typ, hi, "gate threshold voltage, data sheet min / typ / max"
            )
        }

    # ------------------------------------------------------------ pin data

    def pin_spec(self, pin: Pin, part: Part | None = None) -> PinSpec | None:
        name = pin.clean_name
        if part is None or self.channel != "n":
            return PinSpec(name, ANALOG)
        source_grounded = all(
            Board.is_ground(p.net) for p in part.pins.values() if p.clean_name == "S"
        )
        r = self.ratings
        if not source_grounded:
            return PinSpec(
                name,
                ANALOG,
                note="source not on ground: levels are checked by the circuit's model",
            )
        if name == "G":
            # No fixed logic thresholds: what gate voltage is enough depends on the drain current (see checks).
            return PinSpec(
                "G",
                IN,
                abs_max=r.get("vgs_max"),
                abs_min=-r.get("vgs_max", 0.3),
                tolerant_off=True,
                cin=r.get("ciss"),
                note="gate of a grounded-source switch; on and off levels are checked against the drain load",
            )
        if name == "D":
            return PinSpec(
                "D",
                OD,
                abs_max=r.get("vds_max"),
                vol=r.get("vol", 0.1),
                tolerant_off=True,
                note="drain of a grounded-source switch: an open-drain output",
            )
        return PinSpec(name, ANALOG)

    # ------------------------------------------------------------ checks

    def checks(self, part: Part, an: Any) -> list[Result]:
        out: list[Result] = []
        r = self.ratings
        nets = {
            name: {p.net for p in part.pins.values() if p.clean_name == name}
            for name in ("G", "D", "S")
        }
        if any(len(v) != 1 for v in nets.values()):
            return out

        def top(net: str) -> float | None:
            if Board.is_ground(net):
                return 0.0
            level = an.level(net)
            return level.vmax if level else None

        d, s, g = (top(next(iter(nets[k]))) for k in ("D", "S", "G"))
        who = f"{part.ref} {part.value} ({part.address})"
        d_net, s_net = next(iter(nets["D"])), next(iter(nets["S"]))
        if "vds_max" in r and (
            (d is None and s is not None and s <= 0.0)
            or (s is None and d is not None and d <= 0.0)
        ):
            # One end is at 0 V and the other has no known level (a relay coil without a model in the drain):
            # nothing is known about the voltage across the transistor.
            unknown = d_net if d is None else s_net
            what = (
                "a converter's switching node: it swings up to the converter's input"
                if an.switch_node(unknown)
                else "not known"
            )
            out.append(
                Result(
                    "",
                    f"{who}: drain-source voltage",
                    SKIP,
                    f"the level of {unknown} is {what} (the other end is at 0 V)",
                    f"<= {r['vds_max']:g} V",
                    self.doc,
                    "Nothing with a model or a board.toml entry sets that net (a relay coil or a load without a "
                    "model, say), so the voltage across the transistor is not known.",
                )
            )
        elif "vds_max" in r and (d is not None or s is not None):
            vds = max(d or 0.0, s or 0.0)
            unknown = [n for n, v in ((d_net, d), (s_net, s)) if v is None]
            ok = vds <= r["vds_max"]
            out.append(
                Result(
                    "",
                    f"{who}: drain-source voltage",
                    PASS if ok else FAIL,
                    f"up to {vds:.1f} V (highest DC level on drain or source)",
                    f"<= {r['vds_max']:g} V",
                    self.doc,
                    "DC levels only: clamp voltages during surges are in the input-protection simulation."
                    + (
                        f" The level of {unknown[0]} is not known; it is taken to stay below the other end's."
                        if unknown
                        else ""
                    ),
                    "" if ok else STOPS,
                )
            )
        if (
            "vgs_max" in r
            and g is not None
            and s is not None
            and Board.is_ground(next(iter(nets["S"])))
        ):
            ok = g <= r["vgs_max"]
            out.append(
                Result(
                    "",
                    f"{who}: gate-source voltage",
                    PASS if ok else FAIL,
                    f"up to {g:.1f} V",
                    f"<= {r['vgs_max']:g} V",
                    self.doc,
                    "",
                    "" if ok else STOPS,
                )
            )
        if (
            self.channel == "n"
            and Board.is_ground(next(iter(nets["S"])))
            and "vgs_drive" in r
        ):
            out += self._switch_checks(
                part, an, who, next(iter(nets["G"])), next(iter(nets["D"]))
            )
        return out

    def _switch_checks(
        self, part: Part, an: Any, who: str, g_net: str, d_net: str
    ) -> list[Result]:
        """A grounded-source switch: is the gate's high level enough for the drain current, its low level off?

        Guaranteed on: the gate reaches the lowest voltage at which the data
        sheet states RDS(on), or the drain current is no more than the
        threshold's test current with the gate above the highest threshold.
        Anything else is outside what the data sheet guarantees; the row
        then carries an estimate (highest threshold, typical
        transconductance of the fitted model) and is a warning.
        """
        out: list[Result] = []
        r = self.ratings
        level = an.level(g_net)
        if level is None:
            return out
        high = level.high_min if level.high_min is not None else level.vmin
        amps = 0.0
        feeds = []
        for other, ohms, who_r in an.pulls(d_net):
            rail = an.rail(other)
            if rail is not None and rail.vmax > 0:
                amps += rail.vmax / ohms
                feeds.append(f"{who_r} {fmt(ohms, 'Ω')} to {other}")
        _lo, vth_typ, vth_max = r["vgs_th"]
        i_th = r.get("vgs_th_id", 250e-6)
        v_drive, rds_max = r["vgs_drive"], r.get("rds_on_max", r.get("rds_on", 0.0))
        load = f"drain current {fmt(amps, 'A')}" + (
            f" ({', '.join(feeds[:3])})"
            if feeds
            else " (no resistor from the drain to a rail)"
        )
        name = f"{who}: gate drive when on"
        if high >= v_drive:
            out.append(
                Result(
                    "",
                    name,
                    PASS,
                    f"gate at {high:.2f} V or more; {load}: {fmt(amps * rds_max, 'V')} across the switch",
                    f"gate >= {v_drive:g} V, where RDS(on) <= {rds_max:g} Ohm is guaranteed",
                    self.doc,
                    f"Gate level: {level.how}.",
                )
            )
        elif amps <= i_th and high >= vth_max:
            out.append(
                Result(
                    "",
                    name,
                    PASS,
                    f"gate at {high:.2f} V or more; {load}",
                    f"gate >= {vth_max:g} V, the highest threshold, for up to {fmt(i_th, 'A')}",
                    self.doc,
                    f"Gate level: {level.how}. Guaranteed by the threshold voltage's test point; the threshold falls with temperature.",
                )
            )
        else:
            v = self.vdmos
            over = high - (v.get("vto", vth_typ) + (vth_max - vth_typ))
            if over <= 0.05 or not v.get("kp"):
                out.append(
                    Result(
                        "",
                        name,
                        FAIL,
                        f"gate at {high:.2f} V at the least; {load}",
                        f"gate >= {v_drive:g} V (RDS(on) guaranteed) or >= {vth_max:g} V up to {fmt(i_th, 'A')}",
                        self.doc,
                        f"Gate level: {level.how}. With the highest threshold the transistor does not carry this current.",
                        STOPS,
                        "drive the gate higher or use a transistor specified at this gate voltage",
                    )
                )
            else:
                i_sat = v["kp"] / 2 * over**2
                r_est = v.get("rd", 0.0) + v.get("rs", 0.0) + 1.0 / (v["kp"] * over)
                enough = i_sat >= 2 * amps
                ample = i_sat >= 10 * amps and over >= 1.0
                out.append(
                    Result(
                        "",
                        name,
                        PASS if ample else WARN if enough else FAIL,
                        f"gate at {high:.2f} V at the least; {load}; estimated {fmt(r_est, 'Ω')} on, {fmt(min(amps * r_est, 99.0), 'V')} across the switch, saturation at {fmt(i_sat, 'A')}",
                        f"guaranteed: gate >= {v_drive:g} V (RDS(on) stated) or >= {vth_max:g} V up to {fmt(i_th, 'A')}; estimate: saturation current >= 10 x the load with the gate 1 V above the highest threshold",
                        self.doc,
                        f"Gate level: {level.how}. Not a data sheet guarantee: RDS(on) is only stated from {v_drive:g} V up. The estimate takes the highest threshold and the typical transconductance of the fitted model; it passes with ten times the load current in hand, warns with two times.",
                        "" if ample else MARGIN if enough else STOPS,
                        (
                            ""
                            if ample
                            else f"a transistor with RDS(on) specified at {high:.1f} V gate drive, or accept the typical-curve margin"
                        ),
                    )
                )
        # Off: the lowest level the gate is driven or pulled to.
        use = an.use(g_net)
        lows = []
        for d_part, d_pin, d_spec in use.push_pull + use.open_drain:
            if d_part.ref == part.ref:
                continue
            vol = an.low_level(d_part, d_spec, g_net)
            if vol is not None:
                lows.append((vol, f"{d_part.ref}.{d_pin.clean_name}"))
        if lows and "vgs_off" in r:
            vol, by = max(lows)
            ok = vol <= r["vgs_off"]
            out.append(
                Result(
                    "",
                    f"{who}: gate level when off",
                    PASS if ok else FAIL,
                    f"up to {vol:.2f} V (low level of {by} at this net's load)",
                    f"<= {r['vgs_off']:g} V ({r['vgs_th'][0]:g} V lowest threshold less 0.3 V)",
                    self.doc,
                    "",
                    "" if ok else MARGIN,
                )
            )
        elif "vgs_off" in r and an.off_level(g_net) is not None:
            # No output on the gate's net: its high level comes from a transistor that switches a rail onto the
            # resistors there.  With that transistor off its cut-off current still flows into them.
            volts, switches = an.off_level(g_net)
            by = ", ".join(f"{p.ref} {p.value}" for p, _hs in switches)
            leaks = "; ".join(
                f"{fmt(hs.leak, 'A')} {hs.leak_at}".strip()
                for _p, hs in switches
                if hs.leak
            )
            limit = f"<= {r['vgs_off']:g} V ({r['vgs_th'][0]:g} V lowest threshold less 0.3 V)"
            if volts is None:
                out.append(
                    Result(
                        "",
                        f"{who}: gate level when off",
                        FAIL,
                        f"nothing holds the gate low while {by} is off",
                        limit,
                        self.doc,
                        "The gate is driven high through a transistor from a rail; no resistor takes it to ground when that transistor is off.",
                        STOPS,
                        "a resistor from the gate to ground",
                    )
                )
            else:
                ok = volts <= r["vgs_off"]
                out.append(
                    Result(
                        "",
                        f"{who}: gate level when off",
                        PASS if ok else FAIL,
                        f"up to {volts:.2f} V (cut-off current of {by}{', ' + leaks if leaks else ''}, into the resistors that hold the net)",
                        limit,
                        self.doc,
                        "The gate's high level comes from a transistor that switches a rail; this is the level with that transistor off. The leakage is the largest figure its data sheet states; what its own base resistor adds is in that transistor's row.",
                        "" if ok else MARGIN,
                    )
                )
        return out

    # ------------------------------------------------------------ SPICE

    def spice(self, part: Part, deck: Any) -> None:
        vth = deck.p(part, "vth")
        params = dict(self.vdmos)
        params["vto"] = params["vto"] + (vth - self.params["vth"].typ) * (
            1 if self.channel == "n" else -1
        )
        name = f"{self.name}_{part.ref}".lower().replace("-", "_")
        kind = "vdmos" if self.channel == "n" else "vdmos pchan"
        deck.model(name, _fmt_model(kind, params))
        deck.add(
            f"M{part.ref} {deck.n(part, 'D')} {deck.n(part, 'G')} {deck.n(part, 'S')} {name}"
        )


def fit_vdmos(
    *,
    vth: float,
    i_th: float,
    gfs: float | None = None,
    i_gfs: float | None = None,
    v_plateau: float | None = None,
    point: tuple[float, float] | None = None,
    rds_on: float,
    vgs_on: float,
    ciss: float,
    coss: float,
    crss: float,
    v_cap: float,
    rg: float = 1.0,
    vsd: tuple[float, float] = (0.8, 1.0),
    lam: float = 0.01,
) -> dict[str, float]:
    """VDMOS parameters from data sheet numbers.

    The drain current is ``kp / 2 * vgst**2`` with
    ``vgst = ksubthres * ln(1 + exp((vgs - vto) / ksubthres))``.  ``kp`` and
    ``vto`` come from the transconductance ``gfs`` at ``i_gfs`` and the gate
    plateau voltage at that current, or from one transfer-curve ``point``
    (vgs, id) with ``kp`` from RDS(on); ``ksubthres`` makes the current at
    ``vth`` equal ``i_th``.  The capacitances are those at ``v_cap``; the
    gate-drain capacitance rises towards low drain voltage (``cgdmax`` =
    10 x Crss, a typical ratio where the data sheet shows no curve).
    """
    if gfs is not None and i_gfs is not None and v_plateau is not None:
        kp = gfs**2 / (2 * i_gfs)
        vto = v_plateau - math.sqrt(2 * i_gfs / kp)
    elif point is not None:
        vgs_p, id_p = point
        # kp from RDS(on): take two thirds of it as channel resistance at vgs_on, then vto from the point.
        vto = vth + 0.35
        kp = 1.0 / (0.67 * rds_on * (vgs_on - vto))
        vto = vgs_p - math.sqrt(2 * id_p / kp)
    else:
        raise ValueError(
            "fit_vdmos needs gfs, i_gfs and v_plateau, or a transfer-curve point"
        )
    # ksubthres: kp/2 * (k ln(1 + exp((vth - vto)/k)))^2 = i_th, by bisection.
    lo, hi = 0.01, 1.0
    for _ in range(80):
        k = 0.5 * (lo + hi)
        cur = kp / 2 * (k * math.log1p(math.exp((vth - vto) / k))) ** 2
        if cur > i_th:
            hi = k
        else:
            lo = k
    k = 0.5 * (lo + hi)
    r_channel = 1.0 / (kp * (vgs_on - vto))
    r_par = max(rds_on - r_channel, 0.05 * rds_on)
    i_sd, v_sd = vsd[1], vsd[0]
    n_diode = 1.1
    rb = 0.3 * rds_on
    is_ = i_sd / math.exp((v_sd - i_sd * rb) / (n_diode * 0.02585))
    cds = coss - crss
    return {
        "vto": vto,
        "kp": kp,
        "ksubthres": k,
        "lambda": lam,
        "rd": 0.67 * r_par,
        "rs": 0.33 * r_par,
        "rg": rg,
        "cgs": ciss - crss,
        "cgdmin": crss,
        "cgdmax": 10 * crss,
        "a": 0.5,
        "cjo": cds * math.sqrt(1 + v_cap / 0.7),
        "m": 0.5,
        "vj": 0.7,
        "is": is_,
        "n": n_diode,
        "rb": rb,
    }


class Diode(PartModel):
    """Rectifier, Schottky, zener or TVS as a SPICE diode.

    ``ratings``: ``vr_max`` (reverse voltage), ``if_max``, ``vf`` (list of
    (current, typ, max) points), ``cj``, and for zeners and TVS ``vz``
    (min, typ, max) at ``izt`` plus ``vclamp`` at ``ipp``, and optionally
    ``vbr_tempco_max`` (per degC: the breakdown voltage then follows the
    deck's temperature).  ``pairs`` lists the (anode pin, cathode pin) of
    every junction in the package.
    """

    kind = "diode"
    pairs: tuple[tuple[str, str], ...] = (("A", "K"),)
    bidirectional = False
    diode: dict[str, float] = {}

    def __init__(self) -> None:
        params: dict[str, Param] = {}
        if "vz" in self.ratings:
            lo, typ, hi = self.ratings["vz"]
            params["vz"] = Param.of(
                lo, typ, hi, "breakdown / zener voltage, data sheet min / typ / max"
            )
        if "leak" in self.ratings:
            lo, typ, hi = self.ratings["leak"]
            params["leak"] = Param.of(
                lo,
                typ,
                hi,
                f"reverse leakage at {self.ratings.get('leak_v', 0):g} V, A: typical curve / data sheet maximum",
            )
        if params:
            self.params = params

    def pin_spec(self, pin: Pin, part: Part | None = None) -> PinSpec | None:
        return PinSpec(pin.clean_name, ANALOG)

    def forward_max(self, amps: float) -> float | None:
        """The highest forward voltage of a rectifier that carries up to ``amps``; None when the data sheet has none.

        The figure of the lowest current the data sheet lists at or above
        ``amps`` (of the highest listed current above them all): the
        forward voltage rises with the current, so that figure is not
        exceeded.  A point with a typical value only counts 0.3 V more
        than it, as in :meth:`rails`.  None as well for a zener, a TVS and
        a bidirectional part: not a rectifier.
        """
        r = self.ratings
        points = r.get("vf")
        if (
            not isinstance(points, list)
            or "vz" in r
            or "vrwm" in r
            or self.bidirectional
        ):
            return None
        listed = sorted(
            (p[0], p[2] if p[2] is not None else p[1] + 0.3)
            for p in points
            if p[2] is not None or p[1] is not None
        )
        if not listed:
            return None
        return next((v for i, v in listed if i >= amps), listed[-1][1])

    conversion = (
        "linear"  # a rail made through a diode draws its current from the anode's rail
    )

    def rails(self, part: Part, an: Any) -> list[RailOut]:
        """A rectifier with its anode on a rail makes its cathode net a rail, one forward drop lower.

        The drop is taken between 0.1 V (no load) and the data sheet's
        maximum at the highest listed current; several diodes onto one net
        are a diode OR, which the analysis merges.
        """
        r = self.ratings
        points = r.get("vf")
        if (
            not isinstance(points, list)
            or "vz" in r
            or "vrwm" in r
            or self.bidirectional
        ):
            return []
        typ = [p[1] for p in points if p[1] is not None]
        top = [p[2] for p in points if p[2] is not None]
        drop_typ = typ[0] if typ else (top[0] if top else 0.5)
        drop_max = (
            top[0] if top else drop_typ + 0.3
        )  # at the lowest current the data sheet gives a maximum for
        out: list[RailOut] = []
        for anode, cathode in self.pairs:
            try:
                a_net, k_net = _pin_net(part, anode), _pin_net(part, cathode)
            except KeyError:
                continue
            src = an.rails.get(a_net)
            if src is None or Board.is_ground(k_net) or k_net in an.config_inputs():
                continue
            out.append(
                RailOut(
                    k_net,
                    src.vmin - drop_max,
                    src.vnom - drop_typ,
                    src.vmax - 0.1,
                    a_net,
                    f"{a_net} through {part.ref} ({self.name}, {drop_typ:.2f} V typ, {drop_max:.2f} V max drop)",
                )
            )
        return out

    def checks(self, part: Part, an: Any) -> list[Result]:
        out: list[Result] = []
        r = self.ratings
        limit = r.get("vr_max") or r.get("vrwm")
        if limit is None:
            return out
        for anode, cathode in self.pairs:
            try:
                a_net, k_net = _pin_net(part, anode), _pin_net(part, cathode)
            except KeyError:
                continue
            k_level = (
                0.0
                if Board.is_ground(k_net)
                else (an.level(k_net).vmax if an.level(k_net) else None)
            )
            a_level = (
                0.0
                if Board.is_ground(a_net)
                else (an.level(a_net).vmin if an.level(a_net) else None)
            )
            if k_level is None:
                continue
            reverse = k_level - (
                a_level if a_level is not None and not self.bidirectional else 0.0
            )
            who = f"{part.ref} {part.value} ({part.address}) {anode}-{cathode}"
            what = "stand-off voltage" if "vrwm" in r else "reverse voltage"
            ok = reverse <= limit
            out.append(
                Result(
                    "",
                    f"{who}: {what}",
                    PASS if ok else FAIL,
                    f"up to {reverse:.1f} V",
                    f"<= {limit:g} V",
                    self.doc,
                    "Highest DC level of the cathode net against the lowest of the anode net."
                    + (
                        " Above the stand-off voltage a TVS starts to leak and warm up."
                        if "vrwm" in r
                        else ""
                    ),
                    "" if ok else MARGIN,
                )
            )
        out.extend(self._leakage(part, an))
        return out

    LEAK_STIFF = 5e3  # Ohm: below this a node does not notice microamps
    LEAK_SHARE = 0.05  # of the node's level: above this the leakage is reported

    def _leakage(self, part: Part, an: Any) -> list[Result]:
        """What the reverse leakage of a blocking junction does to a node that only resistors hold.

        A diode that blocks in normal operation still passes its leakage
        current from the cathode's net into the anode's.  Where the anode
        sits on a resistor divider (an enable pin's threshold divider), the
        current times the divider's resistance adds to the node's voltage,
        and Schottky leakage roughly doubles every 10 K.
        """
        r = self.ratings
        if "leak" not in r or self.bidirectional or "vz" in r or "vrwm" in r:
            return []
        out: list[Result] = []
        _lo, typ, top = r["leak"]
        hot = r.get(
            "leak_hot"
        )  # (degC, A): typical at that temperature and a low reverse voltage
        for anode, cathode in self.pairs:
            try:
                a_net, k_net = _pin_net(part, anode), _pin_net(part, cathode)
            except KeyError:
                continue
            if Board.is_ground(a_net) or an.rail(a_net) is not None:
                continue
            a_level, k_level = an.level(a_net), an.level(k_net)
            if a_level is None or k_level is None or k_level.vnom <= a_level.vnom:
                continue
            pulls = [ohms for _other, ohms, _who in an.pulls(a_net) if ohms > 0]
            if not pulls:
                continue
            r_par = 1 / sum(1 / ohms for ohms in pulls)
            if r_par < self.LEAK_STIFF:
                continue
            room = (
                k_level.vnom - a_level.vnom
            )  # the leakage stops when the node has risen to the cathode
            shifts = [min(i * r_par, room) for i in (typ, top)]
            text = f"+{fmt(shifts[0], 'V')} typical, +{fmt(shifts[1], 'V')} at the data sheet maximum (25 degC)"
            worst = shifts[1]
            if hot:
                at_hot = min(hot[1] * r_par, room)
                worst = max(worst, at_hot)
                text += f", +{fmt(at_hot, 'V')} typical at {hot[0]:g} degC" + (
                    " (the node is carried up to the cathode's level)"
                    if at_hot >= room
                    else ""
                )
            ok = worst <= self.LEAK_SHARE * max(a_level.vnom, 0.1)
            who = f"{part.ref} {part.value} ({part.address}) {anode}-{cathode}"
            out.append(
                Result(
                    "",
                    f"{who}: leakage into {a_net}",
                    PASS if ok else WARN,
                    f"{text} on {a_net} ({a_level.vnom:.2f} V nominal, held by {fmt(r_par, 'Ohm')})",
                    f"<= {self.LEAK_SHARE * 100:g} % of the node's level",
                    self.doc,
                    f"The diode blocks in normal operation ({k_net} at {k_level.vnom:.2f} V on its cathode) and its reverse current, {fmt(typ, 'A')} typical / {fmt(top, 'A')} maximum at 25 degC"
                    + (
                        f", {fmt(hot[1], 'A')} typical at {hot[0]:g} degC"
                        if hot
                        else ""
                    )
                    + ", flows into the resistors on the anode's net. A threshold set by those resistors moves by the same share.",
                    "" if ok else MARGIN,
                    (
                        ""
                        if ok
                        else "lower the resistance on the node (a divider of a tenth of the value), or use a diode with less leakage where its forward drop allows"
                    ),
                )
            )
        return out

    def spice(self, part: Part, deck: Any) -> None:
        params = dict(self.diode)
        if "vz" in self.ratings:
            vz = deck.p(part, "vz")
            params["bv"] = params["bv"] + (vz - self.params["vz"].typ)
        tempco = self.ratings.get("vbr_tempco_max")
        if tempco and "bv" in params:
            # The breakdown voltage follows the deck's temperature.  ngspice: BV(T) = BV - tcv x (T - Tnom),
            # in V/degC, so a breakdown voltage that rises with temperature has a negative tcv.
            params["tcv"] = -tempco * params["bv"]
        name = f"{self.name}_{part.ref}".lower().replace("-", "_")
        deck.model(name, _fmt_model("d", params))
        leak = deck.p(part, "leak") if "leak" in self.ratings else 0.0
        sat = params.get("is", 0.0)
        for i, (anode, cathode) in enumerate(self.pairs):
            a, k = deck.node(_pin_net(part, anode)), deck.node(_pin_net(part, cathode))
            if leak > sat and not self.bidirectional:
                # Leakage beyond the junction's saturation current, as a resistance (it rises with reverse voltage).
                deck.add(
                    f"R{part.ref}_lk{i + 1} {a} {k} {self.ratings['leak_v'] / leak:.6g}"
                )
            elif 0 < leak < sat and not self.bidirectional:
                # A Schottky's saturation current, fitted to its forward curve, is more than the reverse
                # current the data sheet shows: take the difference back while the junction blocks.
                nvt = params.get("n", 1.0) * 0.025852 * (deck.temp + 273.15) / 300.15
                deck.add(
                    f"B{part.ref}_lk{i + 1} {a} {k} I = {sat - leak:.6g}*(1 - exp(min(v({a},{k}), 0)/{nvt:.6g}))"
                )
            if self.bidirectional:
                # Two junctions back to back: each direction breaks down at bv plus one forward drop.
                mid = f"{part.ref}_m".lower()
                deck.add(
                    f"D{part.ref}a {mid} {k} {name}", f"D{part.ref}b {mid} {a} {name}"
                )
            else:
                deck.add(
                    f"D{part.ref}{'' if len(self.pairs) == 1 else i + 1} {a} {k} {name}"
                )


def _pin_net(part: Part, name: str) -> str:
    """Net of a pin given as a function name, or as ``name#n`` for the n-th pin of that name."""
    if "#" in name:
        base, _, idx = name.partition("#")
        pins = sorted(
            (p for p in part.pins.values() if p.clean_name == base),
            key=lambda p: p.number,
        )
        return pins[int(idx) - 1].net
    pins = [p for p in part.pins.values() if p.clean_name == name or p.number == name]
    if not pins:
        raise KeyError(f"{part.ref}: no pin {name}")
    return pins[0].net


def fit_diode(
    points: list[tuple[float, float]],
    cj: float = 0.0,
    bv: float | None = None,
    ibv: float = 1e-3,
    r_bv: float | None = None,
    tt: float = 0.0,
) -> dict[str, float]:
    """Diode parameters through forward (current, voltage) points, lowest current first.

    With three or more points the ideality factor comes from the first two
    (where the series resistance does not matter yet) and the series
    resistance from the last.  With two points the slope between them is
    split: 60 % to the junction, the rest to the series resistance.
    """
    vt = 0.02585
    (i1, v1), (i2, v2) = points[0], points[-1]
    if len(points) >= 3:
        ia, va = points[1]
        n = (va - v1) / (vt * math.log(ia / i1))
    else:
        n = (v2 - v1) / (vt * math.log(i2 / i1)) * 0.6
    n = max(1.0, min(4.0, n))
    is_ = i1 / math.exp(v1 / (n * vt))
    v2_ideal = n * vt * math.log(i2 / is_)
    rs = max((v2 - v2_ideal) / i2, 0.0)
    out = {"is": is_, "n": n, "rs": rs}
    if cj:
        out.update({"cjo": cj, "m": 0.4, "vj": 0.5})
    if tt:
        out["tt"] = tt
    if bv is not None:
        out.update({"bv": bv, "ibv": ibv, "nbv": 1.0})
        if r_bv is not None:
            out["rs"] = (
                r_bv  # the clamp's slope matters more than the forward drop for a zener or TVS
            )
    return out


class Led(PartModel):
    """LED: forward voltage and rated current for the LED-current check."""

    kind = "led"

    def pin_spec(self, pin: Pin, part: Part | None = None) -> PinSpec | None:
        return PinSpec(pin.clean_name, ANALOG)


class BasePath(NamedTuple):
    """What a transistor's base is pulled through: resistors in series, behind a diode or not."""

    far: str  # the net the path ends on
    ohms: float  # the resistors of the path, added
    refs: str  # their references, "R1" or "R1 + R2"
    diode: str = ""  # "D1 BAT46W" when a diode is in series, anode on the base
    drop: float = 0.0  # that diode's highest forward voltage at the path's current

    @property
    def name(self) -> str:
        """The path as a row names it: "R1 100 kΩ", or "R1 100 kΩ behind D1 BAT46W, 0.45 V"."""
        text = f"{self.refs} {fmt(self.ohms, 'Ω')}"
        return f"{text} behind {self.diode}, {self.drop:g} V" if self.diode else text


class Bjt(PartModel):
    """Small-signal bipolar transistor as a Gummel-Poon model from the data sheet's hFE, VBE and capacitances.

    ``pinout`` maps base, collector, emitter to pin numbers or names.

    Used as a switch, the netlist checks know two cases.  An NPN with its
    emitter on ground: the collector is an open-collector output.  A PNP
    with its emitter on a rail (:meth:`high_side`): while it is on, the
    collector's net sits at that rail less VCE(sat).  ``ratings`` keys for
    the second: ``vce_sat`` with its test point ``vce_sat_ic`` and
    ``vce_sat_gain`` (IC and IC/IB), ``vbe_max`` (the highest base-emitter
    voltage stated up to that current), ``vbe_on`` (off below it),
    ``icbo_max`` and the same hot, as ``icbo_max_hot`` = (degC, A) or as
    ``icbo_max_150c``, ``vceo``.

    Model parameters: ``hfe`` (min, typ, max) is the gain at the data
    sheet's test point and sets BF (:meth:`gain_parameter`).  ``icbo``
    (min, typ, max), where a model has it, is the collector-base cut-off
    current at 25 degC: a current from base to collector while that
    junction blocks, which the base resistor has to carry away.  Without
    it a transistor that is off conducts nothing.
    """

    kind = "npn"
    pinout: dict[str, str] = {"B": "1", "E": "2", "C": "3"}
    bjt: dict[str, float] = {}
    param_notes: dict[str, str] = {}  # parameter -> where its three values come from

    def __init__(self) -> None:
        params: dict[str, Param] = {}
        if "hfe" in self.ratings:
            lo, typ, hi = self.ratings["hfe"]
            params["hfe"] = Param.of(
                lo,
                typ,
                hi,
                self.param_notes.get(
                    "hfe", "DC current gain, data sheet min / typ / max"
                ),
            )
        if "icbo" in self.ratings:
            lo, typ, hi = self.ratings["icbo"]
            params["icbo"] = Param.of(
                lo,
                typ,
                hi,
                self.param_notes.get(
                    "icbo",
                    "collector-base cut-off current at 25 degC, A: data sheet min / typ / max",
                ),
            )
        if params:
            self.params = params

    def gain_parameter(self, hfe: float) -> float:
        """BF of the model for a gain of ``hfe`` at the data sheet's test point.

        The gain itself, for a parameter set with no recombination current
        and no Early voltage to speak of; a set fitted to a gain curve
        states its own relation.
        """
        return hfe

    def _icbo_hot(self) -> tuple[float, float] | None:
        """The hot collector-base cut-off current of the data sheet as (degC, A)."""
        r = self.ratings
        if "icbo_max_hot" in r:
            return r["icbo_max_hot"]
        if "icbo_max_150c" in r:
            return (150.0, r["icbo_max_150c"])
        return None

    def pin_spec(self, pin: Pin, part: Part | None = None) -> PinSpec | None:
        role = next(
            (k for k, v in self.pinout.items() if v in (pin.number, pin.clean_name)), ""
        )
        if part is not None and role:
            emitter = _pin_net(part, self.pinout["E"])
            if Board.is_ground(emitter) and self.kind == "npn":
                if role == "C":
                    return PinSpec(
                        pin.clean_name,
                        OD,
                        abs_max=self.ratings.get("vceo"),
                        vol=self.ratings.get("vce_sat", 0.3),
                        tolerant_off=True,
                        note="collector of a grounded-emitter switch",
                    )
                if role == "B":
                    return PinSpec(
                        pin.clean_name,
                        ANALOG,
                        note="base: driven through a resistor; the current, not the voltage, is what counts",
                    )
        return PinSpec(pin.clean_name, ANALOG)

    # ------------------------------------------------------------ a PNP that switches a rail

    @staticmethod
    def _series(an: Any, net: str) -> list[tuple[str, float, str]]:
        """Resistors on a net, each followed through the resistors in series with it: (far net, ohms, references).

        A net with nothing on it but two resistors joins them in series.
        The path ends on the first net that is a rail, ground, or has
        anything else on it.
        """
        out = []
        for first, _pin in an.board.on_net(net):
            ohms, refs, seen, here, part = 0.0, [], {net}, net, first
            while True:
                plain = part.prefix == "R" and len(part.pins) == 2
                val = try_of(part) if plain else None
                if val is None or val.unit != "ohm" or val.nominal <= 0:
                    break
                far = part.other_net(here)
                if far in seen:
                    break
                ohms, here = ohms + val.nominal, far
                refs.append(part.ref)
                seen.add(far)
                on = an.board.on_net(far)
                if far in an.rails or Board.is_ground(far) or len(on) != 2:
                    break
                part = next(p for p, _pin in on if p.ref != part.ref)
            if refs and here != net:
                out.append((here, ohms, " + ".join(refs)))
        return out

    def _base_paths(
        self, part: Part, an: Any, base: str, emitter: str
    ) -> tuple[list[BasePath], list[BasePath]]:
        """What is on the base net of a PNP: the paths that can pull the base below the emitter, and the resistors that cannot.

        A path is a resistor on the base net with the resistors in series
        with it, or the same behind a rectifier diode whose anode is on
        the base net: the diode takes its forward voltage
        (:meth:`Diode.forward_max` at the emitter rail's highest voltage
        across the path's resistors) out of the base drive.

        The resistors that cannot end on the emitter's own rail, or on a
        copy of it through a fuse, a ferrite or a link: that end is never
        below the emitter.  A path behind a diode that ends there is left
        out: the diode blocks the current from that rail into the base.
        """
        down, up = [], []
        own = an.root(emitter)
        for far, ohms, refs in self._series(an, base):
            (up if an.root(far) == own else down).append(BasePath(far, ohms, refs))
        v_top = an.rails[emitter].vmax if emitter in an.rails else 0.0
        for other, _pin in an.board.on_net(base):
            model = an.model(other)
            if not isinstance(model, Diode):
                continue
            for anode, cathode in model.pairs:
                try:
                    a_net, k_net = _pin_net(other, anode), _pin_net(other, cathode)
                except KeyError:
                    continue
                if a_net != base or k_net in (base, emitter):
                    continue
                for far, ohms, refs in self._series(an, k_net):
                    drop = model.forward_max(v_top / ohms)
                    if drop is None or far == base or an.root(far) == own:
                        continue
                    down.append(
                        BasePath(far, ohms, refs, f"{other.ref} {other.value}", drop)
                    )
        return down, up

    def high_side(self, part: Part, an: Any) -> list[HighSide]:
        """A PNP with its emitter on a rail switches that rail onto its collector's net.

        The mirror image of the grounded-emitter NPN.  It counts when
        the data sheet's saturation figures are in ``ratings`` and a
        resistor can pull the base below the emitter, directly or behind
        a series diode (:meth:`_base_paths`).  Left out: a transistor
        whose base is on its emitter or its collector, and one whose base
        resistors all end on the emitter's own rail (it never turns on).
        """
        r = self.ratings
        if self.kind != "pnp" or not {"vce_sat", "vce_sat_ic"} <= set(r):
            return []
        try:
            e, b, c = (_pin_net(part, self.pinout[k]) for k in ("E", "B", "C"))
        except KeyError:
            return []
        if len({e, b, c}) != 3 or e not in an.rails:
            return []
        if not self._base_paths(part, an, b, e)[0]:
            return []
        pin = next(
            p
            for p in part.pins.values()
            if self.pinout["C"] in (p.number, p.clean_name)
        )
        hot = self._icbo_hot()
        return [
            HighSide(
                net=c,
                supply=e,
                pin=pin.clean_name,
                drop=r["vce_sat"],
                i_max=r["vce_sat_ic"],
                control=b,
                leak=hot[1] if hot else r.get("icbo_max"),
                leak_at=(
                    f"(ICBO at {hot[0]:g} °C)"
                    if hot
                    else "(ICBO at 25 °C)" if "icbo_max" in r else ""
                ),
                source=self.doc,
            )
        ]

    def checks(self, part: Part, an: Any) -> list[Result]:
        """A PNP that switches a rail: its voltage rating, its saturation while on, its leakage while off."""
        out: list[Result] = []
        mine = [
            hs
            for items in an.high_sides().values()
            for owner, hs in items
            if owner.ref == part.ref
        ]
        level = an.level(mine[0].net) if mine else None
        if not mine or level is None:
            return out
        hs, r = mine[0], self.ratings
        who = f"{part.ref} {part.value} ({part.address})"
        rail = an.rails[hs.supply]
        down, up = self._base_paths(part, an, hs.control, hs.supply)
        if "vceo" in r:
            ok = rail.vmax <= r["vceo"]
            out.append(
                Result(
                    "",
                    f"{who}: collector-emitter voltage",
                    PASS if ok else FAIL,
                    f"up to {rail.vmax:.1f} V ({hs.supply}, with the collector at 0 V while off)",
                    f"<= {r['vceo']:g} V",
                    self.doc,
                    "DC levels only: clamp voltages during surges are in the input-protection simulation.",
                    "" if ok else STOPS,
                )
            )
        # On: the collector current the resistors on its net take, against the base current the base resistors allow.
        ic = {"min": 0.0, "max": 0.0}
        loads = []
        for other, ohms, who_r in an.pulls(hs.net, through=False):
            far = an.level(other)
            if far is None:
                continue
            for how in ic:
                ic[how] += max(level.at(how) - far.at(how), 0.0) / ohms
            loads.append(f"{who_r} {fmt(ohms, 'Ω')}")
        vbe = r.get("vbe_max", 0.8)
        gain_max, ic_max = r.get("vce_sat_gain"), r["vce_sat_ic"]
        if gain_max:
            ib = sum((rail.vmin - vbe - p.drop) / p.ohms for p in down) - sum(
                vbe / p.ohms for p in up
            )
            gain = ic["min"] / ib if ib > 0 else math.inf
            ok = ic["max"] <= ic_max and gain <= gain_max
            soft = ic["max"] <= ic_max and gain <= r.get("hfe", (0.0,))[0]
            base = ", ".join(
                f"{p.name}{',' if p.diode else ''} "
                + ("to ground" if Board.is_ground(p.far) else f"with {p.far} at 0 V")
                for p in down
            )
            detail = f"The level of {hs.net} is taken as {hs.supply} less {hs.drop:g} V while the transistor is on. "
            if len(down) == 1 and not up and not Board.is_ground(down[0].far):
                one = down[0]
                need = vbe + one.drop + ic["max"] / gain_max * one.ohms
                parts = (
                    f"VBE up to {vbe:g} V, up to {one.drop:g} V across {one.diode.split()[0]}, plus"
                    if one.diode
                    else f"VBE up to {vbe:g} V plus"
                )
                detail += (
                    f"It is on while {one.far} is below {hs.supply}: IC/IB = {gain_max:g} is reached with {need:.2f} V between the two "
                    f"({parts} IC/{gain_max:g} across {one.refs}); with less the transistor is in its active region and the level is lower. "
                )
            detail += "The base current is taken with the far end of the base resistor at 0 V. Not checked here: the base above the emitter (VEBO), and anything during a transition."
            out.append(
                Result(
                    "",
                    f"{who}: saturation when on",
                    PASS if ok else WARN if soft else FAIL,
                    f"collector current {fmt(ic['max'], 'A')} ({', '.join(loads[:3]) or 'no resistor on the collector net'}); "
                    f"base current {fmt(max(ib, 0.0), 'A')} ({base}): IC/IB = {gain:.2g}",
                    f"IC <= {fmt(ic_max, 'A')} and IC/IB <= {gain_max:g}, where VCE(sat) <= {r['vce_sat']:g} V is stated",
                    self.doc,
                    detail
                    + (
                        ""
                        if ok
                        else (
                            " Outside the data sheet's saturation test point: the lowest current gain still saturates the transistor, but the saturation voltage is not stated."
                            if soft
                            else " The transistor does not saturate: the level behind it is lower than the checks take it."
                        )
                    ),
                    "" if ok else MARGIN if soft else STOPS,
                    "" if ok else "a smaller base resistor",
                )
            )
        # Off: the collector-base leakage leaves through the base resistors and biases the transistor on.  It flows
        # into the base: against a diode whose anode is on the base, so the resistors behind one carry none of it.
        resistors = [p for p in down + up if not p.diode]
        blocked = sorted({p.diode.split()[0] for p in down if p.diode})
        if (
            "icbo_max" in r
            and "vbe_on" in r
            and not resistors
            and blocked
            and not any(Board.is_ground(p.far) for p in down)
        ):
            out.append(
                Result(
                    "",
                    f"{who}: off while its base is not pulled",
                    FAIL,
                    f"cut-off current up to {fmt(r['icbo_max'], 'A')} at 25 °C has no way out of the base but the base-emitter junction: "
                    f"{', '.join(blocked)} blocks it",
                    f"base-emitter voltage <= {r['vbe_on']:g} V at 25 °C (below that the collector current is well under 1 µA)",
                    self.doc,
                    "The collector-base leakage flows into the base. Every resistor on the base is behind a diode that blocks this direction, "
                    "so the current comes through the emitter and the transistor multiplies it by its current gain.",
                    MARGIN,
                    "a resistor from the base to the emitter",
                )
            )
        elif (
            "icbo_max" in r
            and "vbe_on" in r
            and resistors
            and not any(Board.is_ground(p.far) for p in down + up)
        ):
            r_par = 1.0 / sum(1.0 / p.ohms for p in resistors)
            names = ", ".join(p.name for p in resistors)
            cold = r["icbo_max"] * r_par
            hot_at, hot = self._icbo_hot() or (None, None)
            ok = cold <= r["vbe_on"]
            out.append(
                Result(
                    "",
                    f"{who}: off while its base is not pulled",
                    PASS if ok else FAIL,
                    f"cut-off current up to {fmt(r['icbo_max'], 'A')} at 25 °C: {fmt(cold, 'V')} across {names} at the base"
                    + (
                        f"; with the {fmt(hot, 'A')} of {hot_at:g} °C: {fmt(hot * r_par, 'V')}"
                        if hot
                        else ""
                    ),
                    f"base-emitter voltage <= {r['vbe_on']:g} V at 25 °C (below that the collector current is well under 1 µA)",
                    self.doc,
                    "With the far end of the base resistor at the emitter's level, the collector-base leakage flows through it and biases the transistor on. "
                    "Judged at 25 °C, like every model here."
                    + (
                        f" {', '.join(blocked)} blocks this current: the resistors behind it carry none of it."
                        if blocked
                        else ""
                    )
                    + (
                        f" The {hot_at:g} °C figure is given for a transistor that runs hot: it then conducts at a lower base-emitter voltage than at 25 °C, "
                        "and the data sheet states no leakage between the two temperatures."
                        if hot
                        else ""
                    ),
                    "" if ok else MARGIN,
                    "" if ok else "a smaller base resistor",
                )
            )
        return out

    def spice(self, part: Part, deck: Any) -> None:
        name = f"{self.name}_{part.ref}".lower().replace("-", "_")
        params = dict(self.bjt)
        if "hfe" in self.ratings:
            params["bf"] = self.gain_parameter(deck.p(part, "hfe"))
        deck.model(name, _fmt_model(self.kind, params))
        c, b, e = (deck.node(_pin_net(part, self.pinout[k])) for k in ("C", "B", "E"))
        deck.add(f"Q{part.ref} {c} {b} {e} {name}")
        if "icbo" in self.ratings:
            # The cut-off current beyond what the junction of the parameter set leaks by itself (ISC, IS/BR):
            # from base to collector in a PNP, the other way in an NPN, and only while the junction blocks.
            own = params.get("isc", 0.0) + params.get("is", 0.0) / params.get("br", 1.0)
            leak = deck.p(part, "icbo") - own
            if leak > 0:
                n, p = (b, c) if self.kind == "pnp" else (c, b)
                vt = 0.025852 * (deck.temp + 273.15) / 300.15
                deck.add(
                    f"B{part.ref}_lk {n} {p} I = {leak:.6g}*(1 - exp(-max(v({n},{p}), 0)/{vt:.6g}))"
                )


class Passive(PartModel):
    """A part with no semiconductor junction: connector, switch, test point, fuse, mounting hardware."""

    kind = "passive"

    def pin_spec(self, pin: Pin, part: Part | None = None) -> PinSpec | None:
        return PinSpec(pin.clean_name, PASSIVE)


DISCRETE_FIDELITY = Fidelity(
    FIT,
    captures=(
        "DC characteristic at 25 degC through the data sheet's typical points",
        "junction and gate capacitances at the data sheet's test voltage",
        "threshold / breakdown spread as a corner parameter",
    ),
    omits=(
        "temperature dependence",
        "reverse recovery and avalanche",
        "safe operating area (checked separately from the simulated waveforms)",
    ),
)

__all__ = [
    "Bjt",
    "DISCRETE_FIDELITY",
    "Diode",
    "FIT",
    "Led",
    "Mosfet",
    "Passive",
    "fit_diode",
    "fit_vdmos",
    "SKIP",
]
