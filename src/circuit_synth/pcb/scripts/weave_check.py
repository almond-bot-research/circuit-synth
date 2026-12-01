"""Fibre-weave check of routed nets (`cs pcb weave`).

The glass cloth of a laminate lies along the board's x and y axes. A trace
that runs along an axis can stay over one glass bundle, or over the resin
between two, for its whole length; the two traces of a differential pair
then see different dielectric constants and arrive apart (intra-pair
skew). The module makers' design guides therefore want fast pairs routed
off the axes, as a zig-zag: NVIDIA's Jetson AGX Orin design guide
(DG-10653-001) asks for a zig-zag angle of 10 degrees or more and makes
zig-zag routing mandatory for PCIe Gen4. `cs pcb route` lays one out for a
pair hop marked "zigzag"; this check measures, on the finished board, what
is left on the weave. Per net:

- total: its track length, all layers (vias are not track);
- on-weave: the length of its track that runs less than `--angle` degrees
  off the x or the y axis, outside the two regions below;
- longest run: the most on-weave track joined end to end on one layer
  along one axis, with where it is;
- breakout: on-weave track within `--breakout` mm (straight-line) of one
  of the net's own pads. A pair leaves a pin field square to it; that is
  reported, and not counted;
- excluded: on-weave track inside an `--exclude` box, for a stretch the
  designer accepts as it is (a tuning section built on a hop along an
  axis, a connector field). Reported, and not counted.

A net fails when its longest run is over `--max-run` or its on-weave
length over `--max-total`. The design guide gives the angle and no length
below which straight routing is acceptable: the two limits are this tool's
defaults and a design sets its own. The default breakout radius is the
guide's PCIe breakout region (41.9 ps, 6.5 mm at its 6.4 ps/mm).

Tuning sections are measured like any other track. The skew bumps and
meanders `cs pcb route` builds follow the segment they sit on (parallel,
square and 45 degrees to it), so on the legs of a zig-zag at the default
12 degrees none of their copper is within 10 degrees of an axis. Built on
a hop along an axis they are track along the axes like any other, and are
counted unless their region is excluded.

Without `--net` / `--class` every differential pair on the board is
checked: nets named ..._P / ..._N or ...+ / ...-, both routed. The two nets
of a pair are listed together and each has its own verdict.

Usage: weave_check.py <project_dir> <build> [--net PATTERN ...] [--class NAME ...] [--angle DEG]
           [--max-run MM] [--max-total MM] [--breakout MM] [--exclude x0,y0,x1,y1 ...] [--json PATH]
Exit status: 0 all nets pass, 1 a net fails or nothing matches what was asked for, 2 usage.
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import math
import sys
from collections.abc import Callable, Iterable
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from design_rules import NetRules  # noqa: E402

Point = tuple[float, float]
Box = tuple[float, float, float, float]

# Defaults of the check (see the module docstring).
ANGLE = 10.0      # degrees off an axis below which track is on the weave: the design guides' zig-zag angle
MAX_RUN = 5.0     # mm
MAX_TOTAL = 10.0  # mm
BREAKOUT = 6.5    # mm round a net's own pads
# A leg laid out at exactly the angle asked for is off the weave wherever
# the board's 1 nm grid put its ends (degrees).
TOLERANCE = 0.01
_EPS = 1e-9


def off_axis(a: Point, b: Point) -> tuple[float, str]:
    """(degrees between the segment a-b and the board axis it is nearest
    to, 0 to 45; that axis, "x" or "y")."""
    dx, dy = abs(b[0] - a[0]), abs(b[1] - a[1])
    return math.degrees(math.atan2(min(dx, dy), max(dx, dy))), "x" if dx >= dy else "y"


def arc_chords(start: Point, mid: Point, end: Point, step: float = 2.0) -> list[Point]:
    """An arc through three points as a polyline from `start` to `end`,
    one chord per `step` degrees of the arc at most."""
    (ax, ay), (bx, by), (cx, cy) = start, mid, end
    d = 2 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by))
    if abs(d) < 1e-12:
        return [start, end]
    ux = ((ax * ax + ay * ay) * (by - cy) + (bx * bx + by * by) * (cy - ay) + (cx * cx + cy * cy) * (ay - by)) / d
    uy = ((ax * ax + ay * ay) * (cx - bx) + (bx * bx + by * by) * (ax - cx) + (cx * cx + cy * cy) * (bx - ax)) / d
    radius = math.hypot(ax - ux, ay - uy)
    a0, a1, a2 = (math.atan2(y - uy, x - ux) for x, y in (start, mid, end))
    turn = 2 * math.pi
    sweep = (a2 - a0) % turn
    if (a1 - a0) % turn > sweep:     # the arc runs the other way round
        sweep -= turn
    count = max(1, math.ceil(abs(math.degrees(sweep)) / step - 1e-9))
    inner = [(ux + radius * math.cos(a0 + sweep * i / count), uy + radius * math.sin(a0 + sweep * i / count))
             for i in range(1, count)]
    return [start, *inner, end]


def _in_circle(a: Point, b: Point, centre: Point, radius: float) -> tuple[float, float] | None:
    """The part of the segment a-b within `radius` of `centre`, as (from, to)
    in 0..1 along it; None when it stays outside."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    fx, fy = a[0] - centre[0], a[1] - centre[1]
    qa, qb, qc = dx * dx + dy * dy, 2 * (fx * dx + fy * dy), fx * fx + fy * fy - radius * radius
    disc = qb * qb - 4 * qa * qc
    if qa < _EPS or disc <= 0:
        return None
    root = math.sqrt(disc)
    low, high = max((-qb - root) / (2 * qa), 0.0), min((-qb + root) / (2 * qa), 1.0)
    return (low, high) if high - low > _EPS else None


def _in_box(a: Point, b: Point, box: Box) -> tuple[float, float] | None:
    """The part of the segment a-b inside the box (x0, y0, x1, y1), as
    (from, to) in 0..1 along it; None when it stays outside."""
    low, high = 0.0, 1.0
    for start, delta, lo, hi in ((a[0], b[0] - a[0], box[0], box[2]), (a[1], b[1] - a[1], box[1], box[3])):
        if abs(delta) < _EPS:
            if not lo <= start <= hi:
                return None
            continue
        t0, t1 = sorted(((lo - start) / delta, (hi - start) / delta))
        low, high = max(low, t0), min(high, t1)
    return (low, high) if high - low > _EPS else None


def weave_report(
    tracks: Iterable[tuple[str, Point, Point]], pads: Iterable[Point] = (), angle: float = ANGLE,
    breakout: float = 0.0, exclude: Iterable[Box] = (),
) -> dict:
    """What one net's track has on the weave:

        {"total": mm, "on_weave": mm, "breakout": mm, "excluded": mm,
         "longest": mm, "runs": [{"layer", "axis", "length", "start", "end"}]}

    `tracks` are (layer, start, end) per straight segment (an arc as its
    chords, see arc_chords), `pads` the centres of the net's own pads,
    `exclude` boxes (x0, y0, x1, y1), all in board mm. See the module
    docstring for what each figure is. Where a pad's surroundings and a box
    overlap the track is breakout. "runs" are longest first; "start" and
    "end" are the two ends of a run along its axis.
    """
    pads = list(pads)
    boxes = [(min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)) for x0, y0, x1, y1 in exclude]
    report: dict = {"total": 0.0, "on_weave": 0.0, "breakout": 0.0, "excluded": 0.0}
    pieces: list[tuple] = []   # (layer, axis, start, end) of the on-weave track that counts
    for layer, a, b in tracks:
        length = math.dist(a, b)
        report["total"] += length
        off, axis = off_axis(a, b)
        if length < _EPS or off >= angle - TOLERANCE:
            continue
        near = [part for part in (_in_circle(a, b, pad, breakout) for pad in pads) if part] if breakout > 0 else []
        boxed = [part for part in (_in_box(a, b, box) for box in boxes) if part]
        cuts = sorted({0.0, 1.0, *(t for part in near + boxed for t in part)})
        for t0, t1 in zip(cuts, cuts[1:]):
            if t1 - t0 < _EPS:
                continue
            middle = (t0 + t1) / 2
            if any(low <= middle <= high for low, high in near):
                report["breakout"] += (t1 - t0) * length
            elif any(low <= middle <= high for low, high in boxed):
                report["excluded"] += (t1 - t0) * length
            else:
                report["on_weave"] += (t1 - t0) * length
                ends = (a if t == 0.0 else b if t == 1.0 else (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))
                        for t in (t0, t1))
                pieces.append((layer, axis, *ends))
    # Runs: pieces on one layer along one axis that share an end.
    parent = list(range(len(pieces)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    ends_at: dict[tuple, int] = {}
    for i, (layer, axis, a, b) in enumerate(pieces):
        for x, y in (a, b):
            j = ends_at.setdefault((layer, axis, round(x, 6), round(y, 6)), i)
            parent[find(i)] = find(j)
    runs: dict[int, dict] = {}
    for i, (layer, axis, a, b) in enumerate(pieces):
        run = runs.setdefault(find(i), {"layer": layer, "axis": axis, "length": 0.0, "points": []})
        run["length"] += math.dist(a, b)
        run["points"] += [a, b]
    along = {"x": 0, "y": 1}
    report["runs"] = sorted(
        ({"layer": run["layer"], "axis": run["axis"], "length": run["length"],
          "start": min(run["points"], key=lambda p: p[along[run["axis"]]]),
          "end": max(run["points"], key=lambda p: p[along[run["axis"]]])} for run in runs.values()),
        key=lambda run: (-run["length"], run["layer"], run["start"]),
    )
    report["longest"] = report["runs"][0]["length"] if report["runs"] else 0.0
    return report


def failures(report: dict, max_run: float = MAX_RUN, max_total: float = MAX_TOTAL) -> list[str]:
    """The limits a net's report breaks: "run" (its longest run is over
    `max_run` mm), "total" (its on-weave length is over `max_total` mm)."""
    broken = []
    if report["longest"] > max_run + 1e-6:
        broken.append("run")
    if report["on_weave"] > max_total + 1e-6:
        broken.append("total")
    return broken


def pair_of(net: str) -> tuple[str, str] | None:
    """(the pair's name, "P" or "N") for a net named as one side of a
    differential pair the way KiCad pairs them: ..._P / ..._N or ...+ / ...-."""
    for suffix, side in (("_P", "P"), ("_N", "N"), ("+", "P"), ("-", "N")):
        if net.endswith(suffix) and len(net) > len(suffix):
            return net[: -len(suffix)], side
    return None


def _matches(text: str, pattern: str) -> bool:
    """Whether a full board net name matches a `*`/`?` pattern; a pattern
    without the leading "/" of a net inside a sheet matches too."""
    return fnmatch.fnmatchcase(text, pattern) or fnmatch.fnmatchcase(text.lstrip("/"), pattern)


def select(
    nets: Iterable[str], class_of: Callable[[str], str], patterns: Iterable[str] = (), classes: Iterable[str] = (),
) -> list[str]:
    """The nets to check, sorted so the two of a pair stand together:
    those matching a net-name pattern or in a net class matching a class
    pattern (`class_of(net)` names a net's class); every differential pair
    with both nets present when neither is given."""
    names = sorted(net for net in nets if net)
    patterns, classes = list(patterns), list(classes)
    if patterns or classes:
        chosen = [net for net in names if any(_matches(net, pattern) for pattern in patterns)
                  or any(fnmatch.fnmatchcase(class_of(net), name) for name in classes)]
    else:
        sides: dict[str, set] = {}
        for net in names:
            pair = pair_of(net)
            if pair:
                sides.setdefault(pair[0], set()).add(pair[1])
        chosen = [net for net in names if pair_of(net) and sides[pair_of(net)[0]] == {"P", "N"}]
    return sorted(chosen, key=lambda net: (pair_of(net) or (net, ""))[0] + "\0" + net)


def load_board(pcb_path: Path) -> tuple[dict[str, list], dict[str, list]]:
    """({net: [(layer, start, end)]} for every track and arc on the board,
    {net: [pad centre]}), in mm. Needs pcbnew."""
    import pcbnew

    def mm(point: "pcbnew.VECTOR2I") -> Point:
        return (pcbnew.ToMM(point.x), pcbnew.ToMM(point.y))

    board = pcbnew.LoadBoard(str(pcb_path))
    tracks: dict[str, list] = {}
    for item in board.GetTracks():
        kind = item.GetClass()
        if kind == "PCB_VIA":
            continue
        points = [mm(item.GetStart()), mm(item.GetEnd())]
        if kind == "PCB_ARC":
            points = arc_chords(points[0], mm(item.Cast().GetMid()), points[1])
        layer = board.GetLayerName(item.GetLayer())
        tracks.setdefault(item.GetNetname(), []).extend((layer, a, b) for a, b in zip(points, points[1:]))
    pads: dict[str, list] = {}
    for footprint in board.GetFootprints():
        for pad in footprint.Pads():
            pads.setdefault(pad.GetNetname(), []).append(mm(pad.GetPosition()))
    return tracks, pads


def check(
    project_dir: Path, build: str, patterns: Iterable[str] = (), classes: Iterable[str] = (), angle: float = ANGLE,
    max_run: float = MAX_RUN, max_total: float = MAX_TOTAL, breakout: float = BREAKOUT, exclude: Iterable[Box] = (),
) -> tuple[dict[str, dict], dict]:
    """Check a build's board: ({net: its weave_report plus "class", "pair"
    (the pair's name or None) and "failed" (see failures)}, the limits
    used), for the nets `select` picks. Needs pcbnew."""
    exclude = [tuple(box) for box in exclude]
    tracks, pads = load_board(Path(project_dir) / f"{build}.kicad_pcb")
    rules = NetRules.load(Path(project_dir), build)
    results = {}
    for net in select(tracks, rules.class_of, patterns, classes):
        report = weave_report(tracks[net], pads.get(net, ()), angle, breakout, exclude)
        pair = pair_of(net)
        report.update({"class": rules.class_of(net), "pair": pair[0] if pair else None,
                       "failed": failures(report, max_run, max_total)})
        results[net] = report
    limits = {"angle": angle, "max_run": max_run, "max_total": max_total, "breakout": breakout,
              "exclude": [list(box) for box in exclude]}
    return results, limits


def _point(point: Point) -> str:
    return f"({point[0]:.3f}, {point[1]:.3f})"


def print_report(build: str, results: dict[str, dict], limits: dict) -> None:
    """The table of the checked nets and, below it, what failed."""
    print(
        f"[{build}] fibre weave: {len(results)} net(s); track less than {limits['angle']:g} degrees off the "
        "board's x or y axis is on the weave"
    )
    print(
        f"  limits (mm): longest run {limits['max_run']:g}, on-weave {limits['max_total']:g}; not counted: "
        f"within {limits['breakout']:g} of the net's own pads (breakout), {len(limits['exclude'])} excluded box(es)"
    )
    wide = max([len(net) for net in results] + [3])
    classes = max([len(entry["class"]) for entry in results.values()] + [5])
    print(f"  {'net':{wide}s}  {'class':{classes}s} {'total':>9s} {'on-weave':>9s} {'breakout':>9s} {'excluded':>9s}  "
          "longest run")
    for net, entry in results.items():
        run = entry["runs"][0] if entry["runs"] else None
        where = f"{run['length']:.3f} {run['layer']} {_point(run['start'])}->{_point(run['end'])}" if run else "none"
        verdict = f"  <- FAIL ({', '.join(entry['failed'])})" if entry["failed"] else ""
        print(f"  {net:{wide}s}  {entry['class']:{classes}s} {entry['total']:9.3f} {entry['on_weave']:9.3f} "
              f"{entry['breakout']:9.3f} {entry['excluded']:9.3f}  {where}{verdict}")
    failed = [net for net, entry in results.items() if entry["failed"]]
    for net in failed:
        entry = results[net]
        said = []
        if "run" in entry["failed"]:
            said.append(f"longest run {entry['longest']:.3f}mm is over {limits['max_run']:g}mm")
        if "total" in entry["failed"]:
            said.append(f"{entry['on_weave']:.3f}mm on the weave is over {limits['max_total']:g}mm")
        print(f"weave error: {net}: {'; '.join(said)}")
    print(f"  {len(results) - len(failed)} of {len(results)} net(s) pass")


def _box(text: str) -> Box:
    try:
        x0, y0, x1, y1 = (float(value) for value in text.split(","))
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r} is not x0,y0,x1,y1") from None
    return (x0, y0, x1, y1)


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="weave_check.py", description="Fibre-weave check of routed nets.")
    parser.add_argument("project_dir", type=Path)
    parser.add_argument("build")
    parser.add_argument("--net", dest="patterns", action="append", default=[], metavar="PATTERN")
    parser.add_argument("--class", dest="classes", action="append", default=[], metavar="NAME")
    parser.add_argument("--angle", type=float, default=ANGLE)
    parser.add_argument("--max-run", type=float, default=MAX_RUN)
    parser.add_argument("--max-total", type=float, default=MAX_TOTAL)
    parser.add_argument("--breakout", type=float, default=BREAKOUT)
    parser.add_argument("--exclude", type=_box, action="append", default=[], metavar="x0,y0,x1,y1")
    parser.add_argument("--json", dest="json_path", type=Path, default=None)
    args = parser.parse_args(argv)
    if not 0 < args.angle <= 45:
        parser.error("--angle is over 0 and at most 45 degrees")
    results, limits = check(args.project_dir, args.build, args.patterns, args.classes, args.angle, args.max_run,
                            args.max_total, args.breakout, args.exclude)
    if args.json_path:
        args.json_path.write_text(json.dumps({"limits": limits, "nets": results}, indent=2) + "\n")
    if not results:
        asked = ", ".join(args.patterns + [f"class {name}" for name in args.classes])
        print(f"[{args.build}] fibre weave: no routed net matches {asked}" if asked
              else f"[{args.build}] fibre weave: no routed differential pair on the board")
        return 1 if asked else 0
    print_report(args.build, results, limits)
    return 1 if any(entry["failed"] for entry in results.values()) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
