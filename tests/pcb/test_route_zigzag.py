"""Zig-zag and any-angle pair routing in `cs pcb route`, and the fibre-weave
check `cs pcb weave`, on a real (generated) board.

Skipped where KiCad is not installed. The geometry is unit-tested in
test_routing_geometry.py and the check's arithmetic in test_weave_check.py;
this is what the Router and the check do with them on a 6-layer board with
a declared stack-up and net classes:

- pair A zig-zags on F.Cu, drops to In2.Cu through a via pair, zig-zags
  there and comes back up;
- pair B zig-zags on B.Cu with a given period and is lengthened to pair A
  plus 3mm with meanders on the legs of its zig-zag;
- pair C runs on "direct" hops at whatever angle they come out, with skew
  bumps on one of them;
- pair D is left straight, for the weave check to find.

The copper is read back from the written board file. KiCad's DRC has to
pass with no violations at all.
"""

import collections
import json
import math
import subprocess
import textwrap
from pathlib import Path

import pytest

from circuit_synth.pcb import scripts
from circuit_synth.pcb.scripts.kicadpcb import find_kicad_cli, find_kicad_python, items, one, parse_sexpr

SCRIPTS = Path(scripts.__path__[0])

# The stack-up the board declares: 6 layers, 1oz outside and 0.5oz inside.
OUTER, INNER, PREPREG, CORE = 0.035, 0.0152, 0.1194, 0.2
# Depth of the middle of the copper layers used here, added up by hand.
DEPTH = {
    "F.Cu": OUTER / 2,
    "In2.Cu": OUTER + PREPREG + INNER + CORE + INNER / 2,
    "B.Cu": OUTER + 4 * INNER + 3 * PREPREG + 2 * CORE + OUTER / 2,
}
# The DIFF_90R class: 0.17mm traces outside, 0.115mm inside, 0.15mm apart.
PITCH = {"F.Cu": 0.17 + 0.15, "In2.Cu": 0.115 + 0.15, "B.Cu": 0.17 + 0.15}
ANGLE = 12.0                              # the Router's default zig-zag angle
SEC = 1 / math.cos(math.radians(ANGLE))   # what a mm along the axis costs a leg at that angle

DRIVER = textwrap.dedent('''
    import contextlib, io, json, sys
    from pathlib import Path

    # routing.py is rewritten many times a second here; a cached .pyc of the
    # same age and size would be run in its place
    sys.dont_write_bytecode = True
    sys.path.insert(0, sys.argv[1])
    work = Path(sys.argv[2])
    import pcbnew
    import route_pcb
    import weave_check
    from design_rules import apply_net_classes, net_class, write_board_setup
    from fab_rules import apply_fab_rules
    from stackup import dielectric, stackup, write_stackup

    PREPREG, CORE = dielectric("prepreg", 0.1194), dielectric("core", 0.2)
    STACKUP = stackup([PREPREG, CORE, PREPREG, CORE, PREPREG])
    DEFS = [
        net_class("DIFF_90R", diff_pair_width=0.17, diff_pair_gap=0.15, diff_pair_via_gap=0.3,
                  layers={"inner": {"diff_pair_width": 0.115}}),
    ]
    ASSIGN = {"DIFF_90R": ["A_?", "B_?", "C_?", "D_?"]}
    NETS = ("A_P", "A_N", "B_P", "B_N", "C_P", "C_N", "D_P", "D_N", "E_P")

    def make(project, arc=False):
        project.mkdir()
        board = pcbnew.CreateEmptyBoard()
        board.SetCopperLayerCount(6)
        nets = {}
        for name in NETS:
            nets[name] = pcbnew.NETINFO_ITEM(board, name)
            board.Add(nets[name])
        for a, b in (((2, 2), (78, 2)), ((78, 2), (78, 68)), ((78, 68), (2, 68)), ((2, 68), (2, 2))):
            edge = pcbnew.PCB_SHAPE(board, pcbnew.SHAPE_T_SEGMENT)
            edge.SetStart(pcbnew.VECTOR2I_MM(*a)); edge.SetEnd(pcbnew.VECTOR2I_MM(*b))
            edge.SetLayer(pcbnew.Edge_Cuts); edge.SetWidth(pcbnew.FromMM(0.1))
            board.Add(edge)
        def part(ref, pads):
            fp = pcbnew.FOOTPRINT(board)
            fp.SetReference(ref)
            # bare pads: no silkscreen for DRC to find overlapping
            fp.Reference().SetVisible(False)
            fp.Value().SetVisible(False)
            board.Add(fp)
            for number, x, y, net in pads:
                pad = pcbnew.PAD(fp)
                pad.SetNumber(number)
                pad.SetAttribute(pcbnew.PAD_ATTRIB_SMD)
                pad.SetLayerSet(pcbnew.PAD.SMDMask())
                pad.SetSize(pcbnew.F_Cu, pcbnew.VECTOR2I_MM(0.25, 0.25))
                pad.SetPosition(pcbnew.VECTOR2I_MM(x, y))
                pad.SetNet(nets[net])
                fp.Add(pad)
        # every pair leaves J1 heading east, P on the north side; pair C arrives 4mm further south
        part("J1", [("1", 10, 9.75, "A_P"), ("2", 10, 10.25, "A_N"), ("3", 10, 19.75, "B_P"), ("4", 10, 20.25, "B_N"),
                    ("5", 10, 29.75, "C_P"), ("6", 10, 30.25, "C_N"), ("7", 10, 39.75, "D_P"), ("8", 10, 40.25, "D_N")])
        part("U1", [("1", 70, 9.75, "A_P"), ("2", 70, 10.25, "A_N"), ("3", 70, 19.75, "B_P"), ("4", 70, 20.25, "B_N"),
                    ("5", 70, 33.75, "C_P"), ("6", 70, 34.25, "C_N"), ("7", 70, 39.75, "D_P"), ("8", 70, 40.25, "D_N")])
        if arc:
            # hand-placed copper with an arc in it: 10mm east, a quarter circle of radius 5 to the south, 5mm south
            def track(kind, start, end, mid=None):
                item = kind(board)
                item.SetStart(pcbnew.VECTOR2I_MM(*start)); item.SetEnd(pcbnew.VECTOR2I_MM(*end))
                if mid:
                    item.SetMid(pcbnew.VECTOR2I_MM(*mid))
                item.SetLayer(pcbnew.F_Cu); item.SetWidth(pcbnew.FromMM(0.17)); item.SetNet(nets["E_P"])
                board.Add(item)
            k = 5 * (1 - 0.5 ** 0.5)
            track(pcbnew.PCB_TRACK, (20, 50), (30, 50))
            track(pcbnew.PCB_ARC, (30, 50), (35, 55), mid=(35 - k, 50 + k))
            track(pcbnew.PCB_TRACK, (35, 55), (35, 60))
        pcb = project / "default.kicad_pcb"
        pcbnew.SaveBoard(str(pcb), board)
        write_stackup(pcb, STACKUP)
        apply_net_classes(project / "default.kicad_pro", ASSIGN, DEFS)
        write_board_setup(project, "default", {"copper_layers": 6, "net_classes": DEFS, "stackup": STACKUP})
        apply_fab_rules(project, "default")

    def run(project, routing):
        (project / "routing.py").write_text(routing)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = route_pcb.main([str(project), "default", "--no-fill"])
        return {"code": code, "out": out.getvalue()}

    def weave(project, *options):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = weave_check.main([str(project), "default", *options])
        return {"code": code, "out": out.getvalue()}

    PAIR_A = """
        a = r.pair(("A_P", "A_N"), ("J1.1", "J1.2"), (11, 10), (12, 10), ZIG_F (23, 10), (24, 10), "via:In2.Cu",
                   (25, 10), ZIG_IN (55, 10), (56, 10), "via:F.Cu", (57, 10), ZIG_F (68, 10), (69, 10),
                   ("U1.1", "U1.2"), skew=0.02)
        print("PAIR_A", a.p_length, a.n_length, a.skew, a.length, a.via_pairs)
    """
    REST = """
        b = r.pair(("B_P", "B_N"), ("J1.3", "J1.4"), (11, 20), (13, 20), "via:B.Cu", (15, 20),
                   "zigzag:right:0.5:6", "meander:left:0.8", (63, 20), (65, 20), "via:F.Cu", (67, 20), (69, 20),
                   ("U1.3", "U1.4"), skew=0.02, length=a.length + 3.0)
        print("PAIR_B", b.p_length, b.n_length, b.skew, b.length, b.via_pairs)
        r.pad_lengths({"J1.5": 0.3})
        c = r.pair(("C_P", "C_N"), ("J1.5", "J1.6"), (11, 30), (14, 30), "direct", "skew", (40, 36), "direct",
                   (60, 32), "zigzag:0.3", (68, 34), (69, 34), ("U1.5", "U1.6"), skew=0.02)
        print("PAIR_C", c.p_length, c.n_length, c.skew, c.length, c.via_pairs)
        d = r.pair(("D_P", "D_N"), ("J1.7", "J1.8"), (11, 40), (69, 40), ("U1.7", "U1.8"))
        print("PAIR_D", d.p_length, d.n_length, d.skew, d.length, d.via_pairs)
    """

    def routing(zigzag=True, rest=REST):
        text = "def route(r):\\n" + PAIR_A + rest
        for key, value in {"ZIG_F": '"zigzag:0.3",', "ZIG_IN": '"zigzag:0.4",'}.items():
            text = text.replace(key, value if zigzag else "")
        return text

    result = {}
    zigzagged, plain, bumped, arcs, scratch = (work / name for name in ("zigzagged", "plain", "bumped", "arcs", "scratch"))
    if sys.argv[3] == "make":
        # The boards are made in a process of their own, as `cs pcb sync` and `cs pcb route` are:
        # pcbnew keeps the project of a board it saved, without the net classes stamped into the
        # file afterwards, and would write that back over them on the next save.
        make(zigzagged)
        make(plain)
        make(bumped)
        make(arcs, arc=True)
        make(scratch)
        sys.exit(0)
    result["zigzagged"] = run(zigzagged, routing())
    # pair A through the same waypoints without the "zigzag" markers
    result["plain"] = run(plain, routing(zigzag=False, rest=""))
    # two bends the same way and a longer pin on N, then a zig-zag: the bumps go on its legs, with
    # 1.5 x their length of plain trace between two
    result["bumped"] = run(bumped, """
    def route(r):
        r.skew_spacing = 1.5
        r.pad_lengths({"J1.2": 0.4})
        a = r.pair(("A_P", "A_N"), ("J1.1", "J1.2"), (11, 10), (14, 10), (15, 11), (15, 14), (16, 15),
                   "zigzag:0.3:3", "skew", (40, 15), "zigzag:right:0.3:3", (64, 15), (65, 14), (65, 11), (66, 10),
                   (69, 10), ("U1.1", "U1.2"), skew=0.02)
        print("PAIR_A", a.p_length, a.n_length, a.skew, a.length, a.via_pairs)
    """)
    # the fibre-weave check of the zig-zagged board, as `cs pcb weave` runs it
    report = work / "weave.json"
    result["weave"] = weave(zigzagged, "--json", str(report))
    result["weave"]["json"] = json.loads(report.read_text())
    result["weave_zigzagged"] = weave(zigzagged, "--net", "A_?", "--net", "B_?", "--net", "C_?")
    result["weave_loose"] = weave(zigzagged, "--class", "DIFF_9*", "--max-run", "50", "--max-total", "50")
    result["weave_excluded"] = weave(zigzagged, "--net", "D_?", "--exclude", "15,39,65,41", "--json", str(report))
    result["weave_excluded"]["json"] = json.loads(report.read_text())
    result["weave_no_breakout"] = weave(zigzagged, "--net", "D_P", "--breakout", "0", "--json", str(report))
    result["weave_no_breakout"]["json"] = json.loads(report.read_text())
    result["weave_15_degrees"] = weave(zigzagged, "--net", "A_?", "--angle", "15")
    result["weave_no_match"] = weave(zigzagged, "--net", "NOPE_*")
    result["weave_plain"] = weave(plain)
    result["weave_arc"] = weave(arcs, "--net", "E_P", "--breakout", "0", "--json", str(report))
    result["weave_arc"]["json"] = json.loads(report.read_text())
    result["weave_unrouted"] = weave(scratch)

    pair = 'r.pair(("A_P", "A_N"), ("J1.1", "J1.2"), (11, 10), %s ("U1.1", "U1.2")%s)'
    for name, line in {
        "angle_below_the_rule": "r.zigzag_angle = 8\\n    " + pair % ('(12, 10), "zigzag", (68, 10), (69, 10),', ""),
        "angle_over_45": "r.zigzag_angle = 50\\n    " + pair % ('(12, 10), "zigzag", (68, 10), (69, 10),', ""),
        "zigzag_on_a_single_trace": 'r.route("A_P", "J1.1", "zigzag", (30, 9.75))',
        "zigzag_before_a_via": pair % ('(12, 10), "zigzag", "via:In2.Cu", (69, 10),', ""),
        "zigzag_before_the_pads": pair % ('(69, 10), "zigzag",', ""),
        "zigzag_from_the_pads": pair % ('"zigzag", (68, 10), (69, 10),', ""),
        "zigzag_into_the_pads": pair % ('(12, 10), "zigzag:0.3", (69, 10),', ""),
        "zigzag_out_of_a_via": pair % ('(13, 10), "via:In2.Cu", "zigzag", (67, 10), (68, 10), "via:F.Cu", (69, 10),', ""),
        "zigzag_into_a_via": pair % ('(12, 10), "zigzag", (40, 10), "via:In2.Cu", (41, 10), (67, 10), "via:F.Cu", '
                                     '(69, 10),', ""),
        "zigzag_bad_token": pair % ('(12, 10), "zigzag:up", (68, 10), (69, 10),', ""),
        "zigzag_bad_number": pair % ('(12, 10), "zigzag:0.3:0", (68, 10), (69, 10),', ""),
        "turn_too_sharp": pair % ('(30, 10), "direct", (20, 12), "sd", (30, 14), (69, 14), (69.5, 13.5),', ""),
        "two_tunings_on_one_hop": pair % ('(12, 10), "zigzag", "skew", "meander:0.5", (68, 10), (69, 10),',
                                          ", skew=0.1, length=70"),
        "bumps_too_many_for_the_legs": 'r.pad_lengths({"J1.2": 8.0})\\n    '
                                       + pair % ('(12, 10), "zigzag:0.3:3", "skew", (68, 10), (69, 10),', ", skew=0.02"),
    }.items():
        result[name] = run(scratch, "def route(r):\\n    " + line + "\\n")["out"]
    # a single trace on a "direct" hop, lengthened on it; an exact polyline off the 45s still gets its note
    result["direct_route"] = run(scratch, """
    def route(r):
        r.route("A_P", "J1.1", (12, 9.75), "direct", (30, 14), "meander:0.5", (50, 20), "sd", (60, 20), length=60)
        r.track("A_N", [(12, 10.25), (30, 15)])
    """)
    print("RESULT " + json.dumps(result))
''')


def _copper(pcb: Path) -> dict:
    """What is on a saved board, read from its text: per net the segments
    (layer, start, end) and via positions."""
    tree = parse_sexpr(pcb.read_text())
    names = {net[1]: net[2] for net in items(tree, "net")}
    found: dict[str, dict] = {}
    for kind in ("segment", "via"):
        for item in items(tree, kind):
            entry = found.setdefault(names[one(item, "net")[1]], {"segments": [], "vias": []})
            if kind == "via":
                entry["vias"].append(tuple(float(v) for v in one(item, "at")[1:3]))
            else:
                start, end = (tuple(float(v) for v in one(item, key)[1:3]) for key in ("start", "end"))
                entry["segments"].append((one(item, "layer")[1], start, end))
    return found


def _polylines(copper: dict, net: str, layer: str) -> list[list]:
    """A net's track on one layer as polylines, each from its western end."""
    joined = collections.defaultdict(list)
    for on, start, end in copper[net]["segments"]:
        if on == layer:
            joined[start].append(end)
            joined[end].append(start)
    lines, seen = [], set()
    for start in sorted(point for point, others in joined.items() if len(others) == 1):
        if start in seen:
            continue
        line, before = [start], None
        while True:
            seen.add(line[-1])
            onward = [point for point in joined[line[-1]] if point != before]
            if not onward:
                break
            before = line[-1]
            line.append(onward[0])
        lines.append(line)
    return lines


def _measured(copper: dict, net: str, pads: float = 0.0) -> float:
    """Length of a net worked out from the board text: its segments, and for
    each via the height between the layers of the segments that end on it."""
    total = pads + sum(math.dist(start, end) for _, start, end in copper[net]["segments"])
    for at in copper[net]["vias"]:
        joined = {layer for layer, start, end in copper[net]["segments"] if at in (start, end)}
        assert len(joined) == 2, f"{net}: via at {at} joins {joined}"
        total += abs(DEPTH[joined.pop()] - DEPTH[joined.pop()])
    return total


def _off_axis(a, b) -> float:
    dx, dy = abs(b[0] - a[0]), abs(b[1] - a[1])
    return math.degrees(math.atan2(min(dx, dy), max(dx, dy)))


def _line_distance(a, b, p) -> float:
    """Perpendicular distance from p to the infinite line a-b."""
    length = math.dist(a, b)
    return abs((p[0] - a[0]) * (b[1] - a[1]) - (p[1] - a[1]) * (b[0] - a[0])) / length


def _between(a, b, c, d) -> float:
    """Smallest distance between segments a-b and c-d (they do not cross)."""

    def to_segment(p, s, e):
        length = math.dist(s, e)
        t = max(0.0, min(length, ((p[0] - s[0]) * (e[0] - s[0]) + (p[1] - s[1]) * (e[1] - s[1])) / length))
        return math.dist(p, (s[0] + (e[0] - s[0]) * t / length, s[1] + (e[1] - s[1]) * t / length))

    return min(to_segment(a, c, d), to_segment(b, c, d), to_segment(c, a, b), to_segment(d, a, b))


def _cross(a, b, c, d) -> bool:
    """True when segments a-b and c-d properly cross."""

    def turn(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])

    return (turn(c, d, a) > 0) != (turn(c, d, b) > 0) and (turn(a, b, c) > 0) != (turn(a, b, d) > 0)


def _drc(project: Path) -> dict:
    report = project / "drc.json"
    subprocess.run([find_kicad_cli(), "pcb", "drc", "--format", "json", "--severity-all", "-o", str(report),
                    str(project / "default.kicad_pcb")], capture_output=True)
    return json.loads(report.read_text())


@pytest.fixture(scope="module")
def routed(tmp_path_factory):
    try:
        python = find_kicad_python()
        find_kicad_cli()
    except RuntimeError:
        pytest.skip("KiCad (kicad-cli and a pcbnew-capable Python) is not installed")
    work = tmp_path_factory.mktemp("zigzag")
    driver = work / "driver.py"
    driver.write_text(DRIVER)
    made = subprocess.run([python, str(driver), str(SCRIPTS), str(work), "make"], capture_output=True, text=True)
    assert made.returncode == 0, f"driver failed:\n{made.stdout[-2000:]}\n{made.stderr[-4000:]}"
    res = subprocess.run([python, str(driver), str(SCRIPTS), str(work), "route"], capture_output=True, text=True)
    lines = [line for line in res.stdout.splitlines() if line.startswith("RESULT ")]
    assert lines, f"driver failed:\n{res.stdout[-2000:]}\n{res.stderr[-4000:]}"
    result = json.loads(lines[-1][len("RESULT "):])
    result["work"] = work
    for name in ("zigzagged", "plain", "bumped"):
        result[name]["copper"] = _copper(work / name / "default.kicad_pcb")
    return result


def _printed(run, tag):
    """The floats a routing file printed after `tag`."""
    line = next(line for line in run["out"].splitlines() if line.startswith(tag + " "))
    return [float(v) for v in line.split()[1:]]


def _block(run, header):
    """The lines of the output block that starts with `header`, up to the next block."""
    lines = run["out"].splitlines()
    start = next(i for i, line in enumerate(lines) if line.strip().startswith(header))
    rows = []
    for line in lines[start + 1:]:
        if len(line) - len(line.lstrip()) <= len(lines[start]) - len(lines[start].lstrip()):
            break
        rows.append(line.strip())
    return rows


# ------------------------------------------------------------- the zig-zag

def test_the_run_routes_everything_and_says_what_each_zigzag_came_out_as(routed):
    run = routed["zigzagged"]
    assert run["code"] == 0, run["out"]
    assert "note:" not in run["out"]              # legs off the 45s are what was asked for, not worth a note
    assert _block(run, "zig-zag (mm):") == [
        "A_P / A_N: F.Cu (12.0, 10.0)->(23.0, 10.0): 2 period(s) of 5.500, 0.292 either side, legs 12 degrees off the axis",
        "A_P / A_N: In2.Cu (25.0, 10.0)->(55.0, 10.0): 4 period(s) of 7.500, 0.399 either side, legs 12 degrees off the axis",
        "A_P / A_N: F.Cu (57.0, 10.0)->(68.0, 10.0): 2 period(s) of 5.500, 0.292 either side, legs 12 degrees off the axis",
        "B_P / B_N: B.Cu (15.0, 20.0)->(63.0, 20.0): 8 period(s) of 6.000, 0.319 either side, legs 12 degrees off the axis",
        # 14 degrees off the x axis already: nothing to zig-zag
        "C_P / C_N: F.Cu (60.0, 32.0)->(68.0, 34.0): one segment, 14.0 degrees off the axes as it is",
    ]


def test_kicad_drc_passes_on_the_zigzagged_board(routed):
    report = _drc(routed["work"] / "zigzagged")
    assert [f"{v['type']}: {v['description']}" for v in report["violations"]] == []
    assert report["unconnected_items"] == []
    # the board with bumps on the legs of a zig-zag: only pair A is routed there
    report = _drc(routed["work"] / "bumped")
    assert [f"{v['type']}: {v['description']}" for v in report["violations"]] == []
    open_pads = [item["description"] for entry in report["unconnected_items"] for item in entry["items"]]
    assert len(open_pads) == 12 and not any("[A_" in pad for pad in open_pads)


def test_every_leg_is_at_the_angle_and_the_period_is_what_was_asked_for(routed):
    copper = routed["zigzagged"]["copper"]
    (p,), (n,) = _polylines(copper, "A_P", "In2.Cu"), _polylines(copper, "A_N", "In2.Cu")
    # via, where the fan-in ends, the waypoint, 8 corners, the waypoint, where the fan-out starts, via
    assert len(p) == len(n) == 14
    assert p[0] in copper["A_P"]["vias"] and p[-1] in copper["A_P"]["vias"]
    centre = [((a[0] + b[0]) / 2, (a[1] + b[1]) / 2) for a, b in zip(p, n)]
    # the zig-zag starts and ends exactly on its two waypoints
    assert centre[2] == pytest.approx((25.0, 10.0), abs=2e-6) and centre[-3] == pytest.approx((55.0, 10.0), abs=2e-6)
    # 4 periods of 7.5mm: a corner every 3.75mm from 1.875mm on, 0.3986mm either side, the first to the left (north)
    height = 1.875 * math.tan(math.radians(ANGLE))
    for k, corner in enumerate(centre[3:-3]):
        assert corner == pytest.approx((25 + 1.875 + 3.75 * k, 10 + (-height if k % 2 == 0 else height)), abs=2e-6)
    # every leg of both traces is 12 degrees off the x axis: at least the 10 the design guide asks for
    for trace in (p, n):
        legs = list(zip(trace[2:], trace[3:-2]))
        assert len(legs) == 9
        assert all(_off_axis(a, b) == pytest.approx(ANGLE, abs=1e-3) for a, b in legs)
        assert min(_off_axis(a, b) for a, b in legs) >= 10.0
    # the same on the outer layer either side, and on the bottom for pair B (whose legs carry meanders)
    for net in ("A_P", "A_N"):
        west, east = _polylines(copper, net, "F.Cu")
        for trace in (west, east):
            corners = [q for q in trace if 12.5 < q[0] < 22.5 or 57.5 < q[0] < 67.5]
            assert len(corners) == 4                    # 2 periods of 5.5mm
            assert all(_off_axis(a, b) == pytest.approx(ANGLE, abs=1e-3) for a, b in zip(corners, corners[1:]))
    for net in ("B_P", "B_N"):
        (bottom,) = _polylines(copper, net, "B.Cu")
        inside = [(a, b) for a, b in zip(bottom, bottom[1:]) if 15.2 < a[0] < 62.8 and 15.2 < b[0] < 62.8]
        assert len(inside) > 16 and min(_off_axis(a, b) for a, b in inside) == pytest.approx(ANGLE, abs=1e-3)


def test_the_gap_holds_through_every_bend_and_nothing_crosses(routed):
    copper = routed["zigzagged"]["copper"]
    for pair, layers in (("A", ("F.Cu", "In2.Cu")), ("B", ("F.Cu", "B.Cu")), ("C", ("F.Cu",)), ("D", ("F.Cu",))):
        for layer in layers:
            p_lines, n_lines = _polylines(copper, f"{pair}_P", layer), _polylines(copper, f"{pair}_N", layer)
            p_segments = [s for line in p_lines for s in zip(line, line[1:])]
            n_segments = [s for line in n_lines for s in zip(line, line[1:])]
            # centre to centre the traces are never closer than width + gap, and are exactly that along the legs
            closest = min(_between(*s, *t) for s in p_segments for t in n_segments)
            assert closest == pytest.approx(PITCH[layer], abs=5e-6)
            assert not any(_cross(*s, *t) for s in p_segments for t in n_segments)
            for segments in (p_segments, n_segments):
                assert not any(_cross(*s, *t) for i, s in enumerate(segments) for t in segments[i + 2:])
    # along the zig-zag on the inner layer each leg of P has its leg of N beside it, parallel, the pitch away
    (p,), (n,) = _polylines(copper, "A_P", "In2.Cu"), _polylines(copper, "A_N", "In2.Cu")
    for (pa, pb), (na, nb) in zip(zip(p[1:], p[2:-1]), zip(n[1:], n[2:-1])):
        assert _line_distance(pa, pb, na) == pytest.approx(PITCH["In2.Cu"], abs=5e-6)
        assert _line_distance(pa, pb, nb) == pytest.approx(PITCH["In2.Cu"], abs=5e-6)


def test_lengths_are_exact_and_the_zigzag_adds_no_skew(routed):
    run, plain = routed["zigzagged"], routed["plain"]
    p, n, skew, length, vias = _printed(run, "PAIR_A")
    # what the run reports is what is on the board
    assert p == pytest.approx(_measured(run["copper"], "A_P"), abs=1e-6)
    assert n == pytest.approx(_measured(run["copper"], "A_N"), abs=1e-6)
    assert vias == 2 and skew == pytest.approx(p - n) and length == pytest.approx((p + n) / 2)
    # the same waypoints without the markers: the 11 + 30 + 11mm of zig-zag hops are 1 / cos(12 degrees)
    # times as long, on both traces alike
    straight_p, straight_n, straight_skew, straight_length, _ = _printed(plain, "PAIR_A")
    assert length - straight_length == pytest.approx(52 * (SEC - 1), abs=1e-5)          # 1.162mm
    assert p - straight_p == pytest.approx(52 * (SEC - 1), abs=1e-5)
    assert n - straight_n == pytest.approx(52 * (SEC - 1), abs=1e-5)
    assert abs(skew) < 1e-4 and abs(straight_skew) < 1e-4
    assert "A_P / A_N: skew -0.000 -> -0.000 (allowed 0.02): nothing to add" in run["out"]


def test_tuning_goes_on_the_legs_of_a_zigzag(routed):
    run = routed["zigzagged"]
    a_length = _printed(run, "PAIR_A")[3]
    p, n, skew, length, vias = _printed(run, "PAIR_B")
    # pair B is on the bottom and 3mm longer than pair A, to 0.001mm, without skew
    assert vias == 2 and length == pytest.approx(a_length + 3.0, abs=2e-3) and abs(skew) < 1e-3
    assert p == pytest.approx(_measured(run["copper"], "B_P"), abs=1e-6)
    tuning = _block(run, "tuning (mm):")
    line = next(row for row in tuning if row.startswith("B_P / B_N: length"))
    # the meanders fill whole legs of the zig-zag in order: full height on the first ones, the rest on the last
    legs = line.split(": ", 2)[2].split("; ")
    assert len(legs) >= 2 and all("meander(s) of" in leg and "(left), B.Cu (" in leg for leg in legs)
    assert legs[0] == "1 meander(s) of 0.800 (left), B.Cu (16.5, 20.319)->(19.5, 19.681)"
    assert legs[1].endswith("B.Cu (19.5, 19.681)->(22.5, 20.319)")
    # pair C: 0.3mm more pin on P, taken out with bumps on N along the slanted "direct" hop
    line = next(row for row in tuning if row.startswith("C_P / C_N: skew"))
    assert line.startswith("C_P / C_N: skew +0.300 -> ") and "(allowed 0.02): 3 bump(s) of 0.12" in line
    assert line.endswith("on C_N, F.Cu (14.0, 30.0)->(40.0, 36.0)")
    cp, cn, c_skew, _, _ = _printed(run, "PAIR_C")
    assert abs(c_skew) < 1e-3
    assert cp == pytest.approx(_measured(run["copper"], "C_P", pads=0.3), abs=1e-6)
    assert cn == pytest.approx(_measured(run["copper"], "C_N"), abs=1e-6)


def test_skew_bumps_spill_over_the_legs_of_a_zigzag(routed):
    run = routed["bumped"]
    assert run["code"] == 0, run["out"]
    p, n, skew, length, vias = _printed(run, "PAIR_A")
    assert abs(skew) < 1e-3
    line = next(row for row in _block(run, "tuning (mm):") if row.startswith("A_P / A_N: skew"))
    # N has 0.4mm more pin and the outside of two bends: P gets the bumps, more than one 1.5mm leg holds
    assert line.startswith("A_P / A_N: skew -0.429 -> ") and "(allowed 0.02)" in line
    spots = line.split("(allowed 0.02): ")[1].split("; ")
    assert len(spots) >= 3 and all(" bump(s) of 0." in spot and " on A_P, F.Cu (" in spot for spot in spots)
    # leg after leg from the start of the hop, each named by its own ends
    assert spots[0].endswith("F.Cu (16.75, 14.841)->(18.25, 15.159)")
    assert spots[1].endswith("F.Cu (18.25, 15.159)->(19.75, 14.841)")
    # bumps and legs alike stay off the board's axes
    (trace,) = _polylines(run["copper"], "A_P", "F.Cu")
    inside = [(a, b) for a, b in zip(trace, trace[1:]) if 16.2 < a[0] < 63.8 and 16.2 < b[0] < 63.8]
    assert min(_off_axis(a, b) for a, b in inside) == pytest.approx(ANGLE, abs=1e-3)
    assert len(inside) > 31 + 4 * 3       # the 31 legs of the two zig-zags, and four segments per bump


# ------------------------------------------------------ what cannot be done

def test_zigzag_errors_say_what_is_wrong(routed):
    assert "A_P/A_N: r.zigzag_angle is 8; a zig-zag leg has to be 10 degrees or more off the board's axes" \
        in routed["angle_below_the_rule"]
    assert "A_P/A_N: 'zigzag' hop (12.0, 10.0)->(68.0, 10.0): a zig-zag angle is over 0 and at most 45 degrees, " \
        "not 50" in routed["angle_over_45"]
    assert "A_P: 'zigzag' is for differential pairs" in routed["zigzag_on_a_single_trace"]
    for name in ("zigzag_before_a_via", "zigzag_before_the_pads"):
        assert "A_P/A_N: 'zigzag' goes between the two waypoints of the hop it marks" in routed[name]
    # pads and vias are joined from a cut square across the pair: a zig-zag starts and ends a waypoint away
    wants = "; add a waypoint so that a little straight track lies between them and the zig-zag"
    assert "A_P/A_N: 'zigzag' hop (11.0, 10.0)->(68.0, 10.0) starts at the pair's pads" + wants \
        in routed["zigzag_from_the_pads"]
    assert "A_P/A_N: 'zigzag:0.3' hop (12.0, 10.0)->(69.0, 10.0) ends at the pair's pads" + wants \
        in routed["zigzag_into_the_pads"]
    assert "A_P/A_N: 'zigzag' hop (13.0, 10.0)->(67.0, 10.0) starts at the pair's vias" + wants \
        in routed["zigzag_out_of_a_via"]
    assert "A_P/A_N: 'zigzag' hop (12.0, 10.0)->(40.0, 10.0) ends at the pair's vias" + wants \
        in routed["zigzag_into_a_via"]
    for name in ("zigzag_bad_token", "zigzag_bad_number"):
        assert "is not 'zigzag', 'zigzag:<half-width mm>', 'zigzag:<half-width mm>:<period mm>'" in routed[name]
    assert "A_P/A_N: path turns 168.7 degrees at (30.0, 10.0); a corner can be mitred up to 135 degrees" \
        in routed["turn_too_sharp"]
    assert "A_P/A_N: 'meander:0.5' goes between the two waypoints of the hop it marks" in routed["two_tunings_on_one_hop"]
    assert "A_P/A_N: 'skew' hop (12.0, 10.0)->(68.0, 10.0): +8.000mm of bumps does not fit on the 37 legs of its " \
        "zig-zag, which hold +" in routed["bumps_too_many_for_the_legs"]
    for name in ("angle_below_the_rule", "zigzag_before_a_via", "zigzag_into_the_pads", "turn_too_sharp",
                 "bumps_too_many_for_the_legs"):
        assert "routing error:" in routed[name]


def test_a_single_trace_takes_direct_hops_too(routed):
    run = routed["direct_route"]
    assert run["code"] == 0, run["out"]
    assert "A_P: length " in run["out"] and "-> 60.000: " in run["out"]
    assert "meander(s) of" in run["out"] and "(both), F.Cu (30.0, 14.0)->(50.0, 20.0)" in run["out"]
    # no note for the route that asked for its angle; one for the exact polyline that just has it
    notes = [line.strip() for line in run["out"].splitlines() if "note:" in line]
    assert notes == ["note: A_N segment (12.0, 10.25)->(30.0, 15.0) is not on a 45 degree angle"]


# ---------------------------------------------------------- the weave check

def test_weave_check_passes_the_zigzagged_pairs_and_fails_the_straight_one(routed):
    run = routed["weave"]
    assert run["code"] == 1
    nets = run["json"]["nets"]
    assert list(nets) == ["A_N", "A_P", "B_N", "B_P", "C_N", "C_P", "D_N", "D_P"]
    assert run["json"]["limits"] == {"angle": 10.0, "max_run": 5.0, "max_total": 10.0, "breakout": 6.5, "exclude": []}
    for net in ("A_N", "A_P", "B_N", "B_P", "C_N", "C_P"):
        assert nets[net]["failed"] == [] and nets[net]["class"] == "DIFF_90R"
    assert nets["A_P"]["pair"] == nets["A_N"]["pair"] == "A"
    # pair A: the track on the board (via heights are not track); only the stubs at its four vias are on the weave
    copper = routed["zigzagged"]["copper"]
    for net in ("A_N", "A_P"):
        assert nets[net]["total"] == pytest.approx(sum(math.dist(a, b) for _, a, b in copper[net]["segments"]), abs=1e-3)
        assert 2.0 < nets[net]["on_weave"] < 3.5 and 0.5 < nets[net]["longest"] < 1.0
        assert 3.5 < nets[net]["breakout"] < 4.0          # the two straight millimetres out of each pad
    # pair B's meanders are on legs of its zig-zag: they add length and nothing on the weave
    for net in ("B_N", "B_P"):
        assert nets[net]["total"] > nets["A_P"]["total"] + 1.5
        assert nets[net]["on_weave"] < 1.0 and nets[net]["longest"] < 1.0
    # pair C runs on "direct" hops from where it couples, bumps included: nothing at all
    for net in ("C_N", "C_P"):
        assert nets[net]["on_weave"] == 0.0 and nets[net]["runs"] == []
    # pair D: straight from pad to pad; all of it outside the breakout radius is one run
    beyond = 60 - 2 * math.sqrt(6.5**2 - 0.09**2)        # the traces run 0.09mm beside their pads' centres
    for net, y in (("D_N", 40.16), ("D_P", 39.84)):
        assert nets[net]["failed"] == ["run", "total"]
        assert nets[net]["on_weave"] == nets[net]["longest"] == pytest.approx(beyond, abs=1e-3)   # 47.001mm
        # the rest is breakout, but for the two 45 degree steps from the pads onto the pair's pitch
        assert nets[net]["breakout"] == pytest.approx(nets[net]["total"] - beyond - 2 * 0.09 * math.sqrt(2), abs=1e-3)
        longest = nets[net]["runs"][0]
        assert (longest["layer"], longest["axis"]) == ("F.Cu", "x")
        assert longest["start"] == pytest.approx((40 - beyond / 2, y), abs=1e-3)
        assert longest["end"] == pytest.approx((40 + beyond / 2, y), abs=1e-3)
    out = run["out"]
    assert "[default] fibre weave: 8 net(s); track less than 10 degrees off the board's x or y axis is on the weave" in out
    assert "weave error: D_P: longest run 47.001mm is over 5mm; 47.001mm on the weave is over 10mm" in out
    assert "6 of 8 net(s) pass" in out and out.count("<- FAIL (run, total)") == 2


def test_weave_check_selects_nets_and_takes_its_limits_from_the_command_line(routed):
    # by name: the three zig-zagged pairs pass on their own
    run = routed["weave_zigzagged"]
    assert run["code"] == 0 and "6 of 6 net(s) pass" in run["out"] and "D_P" not in run["out"]
    # by net class, with limits a straight 47mm run is within
    run = routed["weave_loose"]
    assert run["code"] == 0 and "8 of 8 net(s) pass" in run["out"]
    assert "limits (mm): longest run 50, on-weave 50" in run["out"]
    # a box round pair D's run: reported as excluded, not counted
    run = routed["weave_excluded"]
    assert run["code"] == 0 and "1 excluded box(es)" in run["out"]
    for net in ("D_N", "D_P"):
        entry = run["json"]["nets"][net]
        assert entry["excluded"] == pytest.approx(47.001, abs=1e-3) and entry["on_weave"] == 0.0
    # no breakout allowance: the whole trace counts, the pad stubs included
    entry = routed["weave_no_breakout"]["json"]["nets"]["D_P"]
    # (all of it but the two 45 degree steps from the pads onto the pair's pitch)
    assert entry["breakout"] == 0.0 and entry["on_weave"] == pytest.approx(entry["total"] - 2 * 0.09 * math.sqrt(2), abs=1e-3)
    # a design that wants 15 degrees: the 12 degree legs are on the weave
    run = routed["weave_15_degrees"]
    assert run["code"] == 1 and "track less than 15 degrees off" in run["out"] and "0 of 2 net(s) pass" in run["out"]
    # a pattern that matches nothing routed is an error, not a pass
    run = routed["weave_no_match"]
    assert run["code"] == 1 and "no routed net matches NOPE_*" in run["out"]
    # nothing asked for and nothing routed: nothing to check
    run = routed["weave_unrouted"]
    assert run["code"] == 0 and "no routed differential pair on the board" in run["out"]
    # the same route without the markers fails
    run = routed["weave_plain"]
    assert run["code"] == 1 and "0 of 2 net(s) pass" in run["out"]


def test_weave_check_measures_arcs(routed):
    run = routed["weave_arc"]
    entry = run["json"]["nets"]["E_P"]
    quarter = 5 * math.pi / 2
    assert entry["total"] == pytest.approx(15 + quarter, abs=2e-3)
    # the first and last 10 degrees of the quarter circle are within 10 degrees of an axis
    near = 5 * math.radians(10.0)
    assert entry["on_weave"] == pytest.approx(15 + 2 * near, abs=0.01)
    assert [(r["axis"], pytest.approx(r["length"], abs=0.01)) for r in entry["runs"]] == [("x", 10 + near), ("y", 5 + near)]
    assert entry["failed"] == ["run", "total"] and run["code"] == 1
