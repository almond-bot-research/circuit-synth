"""The fibre-weave check behind `cs pcb weave` (the analysis needs no pcbnew).

What it does with a real routed board, through KiCad, is in
test_route_zigzag.py.
"""

import json
import math

import pytest
from click.testing import CliRunner

from circuit_synth.pcb.scripts import weave_check
from circuit_synth.pcb.scripts.routing_geometry import expand_path, meander, pair_tracks, skew_bumps, splice, zigzag
from circuit_synth.pcb.scripts.weave_check import (
    arc_chords,
    failures,
    off_axis,
    pair_of,
    print_report,
    select,
    weave_report,
)
from circuit_synth.tools import cs_cli


def _tracks(points, layer="F.Cu"):
    return [(layer, a, b) for a, b in zip(points, points[1:])]


def _at(degrees, length=10.0, start=(0.0, 0.0)):
    """A segment of `length` mm from `start`, `degrees` round from the x axis."""
    return start, (start[0] + length * math.cos(math.radians(degrees)), start[1] + length * math.sin(math.radians(degrees)))


def test_off_axis_is_the_angle_to_the_nearer_board_axis():
    assert off_axis((0, 0), (10, 0)) == (0.0, "x")
    assert off_axis((0, 0), (0, -5)) == (0.0, "y")
    for degrees, expected, axis in ((12, 12, "x"), (-12, 12, "x"), (168, 12, "x"), (78, 12, "y"), (102, 12, "y"),
                                    (258, 12, "y"), (30, 30, "x"), (60, 30, "y")):
        angle, nearest = off_axis(*_at(degrees))
        assert angle == pytest.approx(expected) and nearest == axis
    assert off_axis((0, 0), (3, 3))[0] == pytest.approx(45.0)


def test_a_straight_trace_is_all_on_the_weave():
    report = weave_report(_tracks([(0, 0), (30, 0)]))
    assert report["total"] == report["on_weave"] == report["longest"] == 30.0
    assert report["breakout"] == report["excluded"] == 0.0
    assert report["runs"] == [{"layer": "F.Cu", "axis": "x", "length": 30.0, "start": (0, 0), "end": (30, 0)}]
    # 45 degree routing is on the weave where it runs along an axis, and not on its diagonals
    report = weave_report(_tracks([(0, 0), (10, 0), (15, 5), (15, 12)]))
    assert report["total"] == pytest.approx(17 + 5 * math.sqrt(2))
    assert report["on_weave"] == pytest.approx(17.0) and report["longest"] == pytest.approx(10.0)
    assert [(run["axis"], run["length"]) for run in report["runs"]] == [("x", 10.0), ("y", 7.0)]


def test_track_at_the_angle_or_more_is_off_the_weave():
    for degrees in (10.0, 12.0, 33.0, 45.0, 80.0, 100.0, 170.0):
        report = weave_report(_tracks(list(_at(degrees))), angle=10.0)
        assert report["total"] == pytest.approx(10.0)
        assert report["on_weave"] == 0.0 and report["longest"] == 0.0 and report["runs"] == []
    for degrees in (0.0, 5.0, 9.9, 85.0, 90.0, 175.5):
        report = weave_report(_tracks(list(_at(degrees))), angle=10.0)
        assert report["on_weave"] == pytest.approx(10.0)
    # the limit is the caller's: a 12 degree leg is on the weave for a design that wants 15
    assert weave_report(_tracks(list(_at(12.0))), angle=15.0)["on_weave"] == pytest.approx(10.0)
    # a leg laid out at exactly the angle is off the weave even after the board's 1nm grid moved its ends
    a, b = _at(10.0, 2.0)
    snapped = (round(b[0], 6), round(b[1], 6) - 1e-6)
    assert off_axis(a, snapped)[0] < 10.0
    assert weave_report(_tracks([a, snapped]), angle=10.0)["on_weave"] == 0.0


def test_a_zigzag_is_off_the_weave_whatever_its_period():
    for period in (None, 3.0, 8.0):
        points = zigzag((10.0, 20.0), (60.0, 20.0), 12.0, 0.5, period)[0]
        report = weave_report(_tracks(points), angle=10.0)
        assert report["total"] == pytest.approx(50 / math.cos(math.radians(12.0)))
        assert report["on_weave"] == 0.0 and report["runs"] == []
    # checked against 15 degrees, its legs are one run from end to end
    report = weave_report(_tracks(points), angle=15.0)
    assert report["on_weave"] == pytest.approx(report["total"]) and len(report["runs"]) == 1
    assert report["runs"][0]["start"] == (10.0, 20.0) and report["runs"][0]["end"] == (60.0, 20.0)


def test_a_run_is_track_joined_end_to_end_on_one_layer_along_one_axis():
    tracks = [
        ("F.Cu", (0, 0), (4, 0)), ("F.Cu", (4, 0), (9, 0.2)),      # along x, the second 2.3 degrees off: one run
        ("F.Cu", (9, 0.2), (9, 5)),                                 # turns along y: another
        ("B.Cu", (9, 5), (20, 5)),                                  # another layer
        ("F.Cu", (30, 0), (33, 0)),                                 # along x, not joined to the first
    ]
    report = weave_report(tracks)
    assert [(run["layer"], run["axis"], pytest.approx(run["length"])) for run in report["runs"]] == [
        ("B.Cu", "x", 11.0), ("F.Cu", "x", 4 + math.hypot(5, 0.2)), ("F.Cu", "y", 4.8), ("F.Cu", "x", 3.0),
    ]
    assert report["longest"] == 11.0
    assert report["runs"][1]["start"] == (0, 0) and report["runs"][1]["end"] == (9, 0.2)
    assert report["on_weave"] == pytest.approx(report["total"])
    # a diagonal between two stretches along x ends the run: the longest is one stretch, not their sum
    report = weave_report(_tracks([(0, 0), (6, 0), (8, 2), (12, 2)]))
    assert report["on_weave"] == pytest.approx(10.0) and report["longest"] == pytest.approx(6.0)
    # the order and direction the segments are stored in do not matter
    shuffled = [("F.Cu", (9, 0), (4, 0)), ("F.Cu", (0, 0), (4, 0)), ("F.Cu", (9, 0), (15, 0))]
    assert weave_report(shuffled)["longest"] == pytest.approx(15.0)


def test_breakout_near_the_nets_own_pads_is_reported_and_not_counted():
    tracks = _tracks([(0, 0), (30, 0)])
    report = weave_report(tracks, pads=[(0, 0)], breakout=6.5)
    assert report["breakout"] == pytest.approx(6.5) and report["on_weave"] == pytest.approx(23.5)
    assert report["total"] == 30.0 and report["longest"] == pytest.approx(23.5)
    assert report["runs"][0]["start"] == pytest.approx((6.5, 0)) and report["runs"][0]["end"] == (30, 0)
    # pads at both ends, one of them beside the trace: the chord of its circle
    report = weave_report(tracks, pads=[(0, 0), (30, 2)], breakout=6.5)
    chord = math.sqrt(6.5**2 - 2**2)
    assert report["breakout"] == pytest.approx(6.5 + chord)
    assert report["on_weave"] == report["longest"] == pytest.approx(23.5 - chord)
    # a pad further from the trace than the radius changes nothing
    assert weave_report(tracks, pads=[(15, 7)], breakout=6.5)["breakout"] == 0.0
    # a short link is all breakout; no radius, no breakout
    assert weave_report(_tracks([(0, 0), (5, 0)]), pads=[(0, 0), (5, 0)], breakout=6.5)["on_weave"] == 0.0
    assert weave_report(tracks, pads=[(0, 0)], breakout=0.0)["on_weave"] == 30.0
    # overlapping circles are not counted twice
    report = weave_report(tracks, pads=[(0, 0), (1, 0)], breakout=6.5)
    assert report["breakout"] == pytest.approx(7.5) and report["on_weave"] == pytest.approx(22.5)
    # only what would have been on the weave is breakout: a zig-zag from the pad on has none
    off = weave_report(_tracks(zigzag((0.0, 0.0), (30.0, 0.0), 12.0, 0.5)[0]), pads=[(0, 0)], breakout=6.5)
    assert off["breakout"] == off["on_weave"] == 0.0


def test_excluded_boxes_are_reported_and_not_counted():
    tracks = _tracks([(0, 0), (30, 0)])
    report = weave_report(tracks, exclude=[(10, -1, 20, 1)])
    assert report["excluded"] == pytest.approx(10.0) and report["on_weave"] == pytest.approx(20.0)
    # what is left is two runs: the box ends one
    assert [pytest.approx(run["length"]) for run in report["runs"]] == [10.0, 10.0]
    assert report["longest"] == pytest.approx(10.0)
    # corners in any order, several boxes, a box the trace only clips
    assert weave_report(tracks, exclude=[(20, 1, 10, -1)])["excluded"] == pytest.approx(10.0)
    assert weave_report(tracks, exclude=[(2, -1, 4, 1), (3, -1, 7, 1), (25, -1, 40, 1)])["excluded"] == pytest.approx(10.0)
    assert weave_report(tracks, exclude=[(10, 0.5, 20, 1)])["excluded"] == 0.0
    slanted = _tracks([(0, 0), (30, 3)])                      # 5.7 degrees off x; crosses y = 1..2 over x = 10..20
    assert weave_report(slanted, exclude=[(0, 1, 30, 2)])["excluded"] == pytest.approx(math.hypot(10, 1))
    # near a pad it is breakout, not excluded
    report = weave_report(tracks, pads=[(0, 0)], breakout=6.5, exclude=[(0, -1, 10, 1)])
    assert (report["breakout"], report["excluded"], report["on_weave"]) == pytest.approx((6.5, 3.5, 20.0))


def test_arcs_are_measured_as_chords():
    # a quarter circle of radius 5 round the origin
    k = math.sqrt(0.5)
    points = arc_chords((5, 0), (5 * k, 5 * k), (0, 5))
    assert points[0] == (5, 0) and points[-1] == (0, 5) and len(points) == 46
    assert all(math.hypot(x, y) == pytest.approx(5.0) for x, y in points)
    length = sum(math.dist(a, b) for a, b in zip(points, points[1:]))
    assert length == pytest.approx(5 * math.pi / 2, rel=1e-3)
    # the other way round the circle through the same ends: three quarters
    points = arc_chords((5, 0), (-5 * k, -5 * k), (0, 5))
    assert sum(math.dist(a, b) for a, b in zip(points, points[1:])) == pytest.approx(7.5 * math.pi, rel=1e-3)
    assert arc_chords((0, 0), (5, 0), (10, 0)) == [(0, 0), (10, 0)]
    # the ends of the quarter circle are within 10 degrees of an axis, its middle is not
    report = weave_report(_tracks(arc_chords((5, 0), (5 * k, 5 * k), (0, 5))), angle=10.0)
    assert report["on_weave"] == pytest.approx(2 * 5 * math.radians(10.0), rel=0.03)
    assert len(report["runs"]) == 2


def test_limits():
    report = {"longest": 4.0, "on_weave": 9.0}
    assert failures(report, max_run=5.0, max_total=10.0) == []
    assert failures(report, max_run=3.0, max_total=10.0) == ["run"]
    assert failures(report, max_run=5.0, max_total=8.0) == ["total"]
    assert failures(report, max_run=1.0, max_total=1.0) == ["run", "total"]
    assert failures({"longest": 5.0, "on_weave": 10.0}, max_run=5.0, max_total=10.0) == []   # at the limit is within it
    assert failures(report) == [] and (weave_check.MAX_RUN, weave_check.MAX_TOTAL) == (5.0, 10.0)
    # the angle is the design guides' zig-zag angle, the breakout the PCIe breakout region's 41.9ps
    assert (weave_check.ANGLE, weave_check.BREAKOUT) == (10.0, 6.5)


def test_pair_names():
    assert pair_of("PEX_TX0_P") == ("PEX_TX0", "P") and pair_of("PEX_TX0_N") == ("PEX_TX0", "N")
    assert pair_of("USB_D+") == ("USB_D", "P") and pair_of("USB_D-") == ("USB_D", "N")
    assert pair_of("/nvme/RX_C_N") == ("/nvme/RX_C", "N")
    assert pair_of("CLK") is None and pair_of("_P") is None and pair_of("GPIO_PN") is None


def test_which_nets_are_checked():
    classes = {"TX_P": "DIFF_85R", "TX_N": "DIFF_85R", "/m2/RX_P": "DIFF_85R", "/m2/RX_N": "DIFF_85R",
               "USB_D+": "DIFF_90R", "USB_D-": "DIFF_90R", "CLK": "SE_50R", "LONE_P": "Default", "": "Default"}
    nets = list(classes)

    def class_of(net):
        return classes[net]

    # nothing asked for: every pair with both nets there, its two nets together
    assert select(nets, class_of) == ["/m2/RX_N", "/m2/RX_P", "TX_N", "TX_P", "USB_D+", "USB_D-"]
    # by name: `*` and `?`, with or without the leading "/" of a net inside a sheet
    assert select(nets, class_of, patterns=["TX_?"]) == ["TX_N", "TX_P"]
    assert select(nets, class_of, patterns=["m2/RX_*", "CLK"]) == ["/m2/RX_N", "/m2/RX_P", "CLK"]
    assert select(nets, class_of, patterns=["/m2/*"]) == ["/m2/RX_N", "/m2/RX_P"]
    assert select(nets, class_of, patterns=["LONE_P"]) == ["LONE_P"]          # a single net may be asked for
    assert select(nets, class_of, patterns=["tx_?"]) == []                     # net names are case sensitive
    # by net class, and both
    assert select(nets, class_of, classes=["DIFF_85R"]) == ["/m2/RX_N", "/m2/RX_P", "TX_N", "TX_P"]
    assert select(nets, class_of, classes=["DIFF_*"]) == select(nets, class_of)
    assert select(nets, class_of, patterns=["CLK"], classes=["DIFF_90R"]) == ["CLK", "USB_D+", "USB_D-"]


# ------------------------------------- what `cs pcb route` lays out, checked

PITCH = 0.165 + 0.15


def _pair(centre):
    """Both traces of a pair along a centre-line, as tracks."""
    p, n = pair_tracks(centre, PITCH, 1)
    return _tracks(p), _tracks(n), p, n


def test_a_zigzagged_pair_passes_and_the_same_run_straight_fails():
    lead_in, a, b, lead_out = (20.0, 50.0), (21.0, 50.0), (101.0, 50.0), (102.0, 50.0)
    straight = expand_path([lead_in, a, b, lead_out], ["sd"] * 3)
    hop = zigzag(a, b, 12.0, 0.4)[0]
    zigzagged = expand_path([lead_in, a, b, lead_out], ["sd", hop[1:], "sd"])
    for tracks in _pair(straight)[:2]:
        report = weave_report(tracks)
        assert report["on_weave"] == report["longest"] == pytest.approx(82.0)
        assert failures(report) == ["run", "total"]
    for tracks in _pair(zigzagged)[:2]:
        report = weave_report(tracks)
        # the two 1mm stubs at its ends are all that is left on the weave
        assert report["on_weave"] == pytest.approx(2.0, abs=0.1) and report["longest"] == pytest.approx(1.0, abs=0.05)
        assert report["total"] == pytest.approx(2 + 80 / math.cos(math.radians(12.0)), abs=1e-6)
        assert failures(report) == []


def test_tuning_on_a_zigzag_leg_follows_it_and_stays_off_the_weave():
    a, b = (20.0, 50.0), (100.0, 50.0)
    hop = zigzag(a, b, 12.0, 1.5, 20.0)[0]
    # a meander on the pair's centre-line along one leg, skew bumps on one trace along another
    centre = splice(hop, 3, meander(hop[3], hop[4], 2.0, 0.8, 1.2, "left")[0])
    _, n_tracks, p, n = _pair(centre)
    leg = next(i for i, (s, e) in enumerate(zip(p, p[1:])) if math.dist(s, e) > 9.0)
    p = splice(p, leg, skew_bumps(p[leg], p[leg + 1], 0.15, 0.15, 0.495, "left")[0])
    exact = 80 / math.cos(math.radians(12.0)) + 2.0
    for tracks, bumps in ((_tracks(p), 0.15), (n_tracks, 0.0)):
        report = weave_report(tracks)
        assert report["total"] == pytest.approx(exact + bumps, abs=1e-6)
        assert report["on_weave"] == 0.0 and failures(report) == []


def test_tuning_on_a_hop_along_an_axis_is_on_the_weave_unless_excluded():
    a, b = (20.0, 50.0), (40.0, 50.0)
    centre = meander(a, b, 3.0, 0.8, 1.2, "left")[0]
    for tracks in _pair(centre)[:2]:
        report = weave_report(tracks)
        # the accordion's legs run along y, its tops and the rest along x: only the cut corners are off the weave
        assert report["total"] == pytest.approx(23.0, abs=1e-6)
        assert 14.0 < report["on_weave"] < 16.0 and "total" in failures(report)
        boxed = weave_report(tracks, exclude=[(19, 48, 41, 52)])
        assert boxed["on_weave"] == 0.0 and boxed["excluded"] == pytest.approx(report["on_weave"])
        assert failures(boxed) == []


# ------------------------------------------------------------ report and CLI

def test_the_report_names_what_failed(capsys):
    results = {
        "TX_N": {**weave_report(_tracks([(0, 0), (30, 0)]), pads=[(0, 0)], breakout=6.5), "class": "DIFF_85R",
                 "pair": "TX", "failed": ["run", "total"]},
        "TX_P": {**weave_report(_tracks(zigzag((0.0, 0.0), (30.0, 0.0), 12.0, 0.5)[0])), "class": "DIFF_85R",
                 "pair": "TX", "failed": []},
    }
    limits = {"angle": 10.0, "max_run": 5.0, "max_total": 10.0, "breakout": 6.5, "exclude": []}
    print_report("default", results, limits)
    out = capsys.readouterr().out
    assert "[default] fibre weave: 2 net(s); track less than 10 degrees off the board's x or y axis" in out
    assert "limits (mm): longest run 5, on-weave 10" in out and "within 6.5 of the net's own pads" in out
    rows = {line.split()[0]: line.split() for line in out.splitlines() if line.strip().startswith("TX_")}
    assert rows["TX_N"][:6] == ["TX_N", "DIFF_85R", "30.000", "23.500", "6.500", "0.000"]
    assert rows["TX_N"][6:10] == ["23.500", "F.Cu", "(6.500,", "0.000)->(30.000,"]
    assert rows["TX_N"][-4:] == ["<-", "FAIL", "(run,", "total)"]
    assert rows["TX_P"][2:7] == ["30.670", "0.000", "0.000", "0.000", "none"]
    assert "weave error: TX_N: longest run 23.500mm is over 5mm; 23.500mm on the weave is over 10mm" in out
    assert "1 of 2 net(s) pass" in out


def test_bad_options_are_usage_errors(capsys):
    for argv in (["proj", "default", "--angle", "0"], ["proj", "default", "--angle", "50"],
                 ["proj", "default", "--exclude", "1,2,3"], ["proj", "default", "--exclude", "a,b,c,d"]):
        with pytest.raises(SystemExit) as stop:
            weave_check.main(argv)
        assert stop.value.code == 2
    assert "x0,y0,x1,y1" in capsys.readouterr().err


def test_the_check_from_its_command_line_to_its_exit_status(tmp_path, monkeypatch, capsys):
    """`main` with the board loader stubbed: that is the one part that needs pcbnew, and
    test_route_zigzag.py runs it on real boards."""
    straight = _tracks([(0, 0), (30, 0)])
    zig = _tracks(zigzag((0.0, 5.0), (30.0, 5.0), 12.0, 0.5)[0])
    tracks = {"TX_P": straight, "TX_N": _tracks([(0, 0.3), (30, 0.3)]), "RX_P": zig, "RX_N": zig, "CLK": straight}
    pads = {"TX_P": [(0, 0)], "TX_N": [(0, 0.3)]}
    asked = []
    monkeypatch.setattr(weave_check, "load_board", lambda path: asked.append(path) or (tracks, pads))
    project, report = str(tmp_path), tmp_path / "weave.json"
    # nothing asked for: every pair, the default limits. TX runs 23.5mm along x beyond its breakout
    assert weave_check.main([project, "default", "--json", str(report)]) == 1
    assert asked == [tmp_path / "default.kicad_pcb"]
    out = capsys.readouterr().out
    assert "fibre weave: 4 net(s)" in out and "2 of 4 net(s) pass" in out and "CLK" not in out
    saved = json.loads(report.read_text())
    assert saved["limits"] == {"angle": 10.0, "max_run": 5.0, "max_total": 10.0, "breakout": 6.5, "exclude": []}
    assert list(saved["nets"]) == ["RX_N", "RX_P", "TX_N", "TX_P"]
    entry = saved["nets"]["TX_P"]
    assert (entry["failed"], entry["class"], entry["pair"]) == (["run", "total"], "Default", "TX")
    assert (entry["on_weave"], entry["breakout"]) == pytest.approx((23.5, 6.5))
    assert entry["runs"] == [{"layer": "F.Cu", "axis": "x", "length": pytest.approx(23.5),
                              "start": pytest.approx([6.5, 0.0]), "end": [30, 0]}]
    assert saved["nets"]["RX_P"]["failed"] == [] and saved["nets"]["RX_P"]["runs"] == []
    # the limits and the regions from the command line
    assert weave_check.main([project, "default", "--net", "TX_?", "--max-run", "25", "--max-total", "25"]) == 0
    assert weave_check.main([project, "default", "--net", "TX_?", "--exclude", "5,-1,31,1"]) == 0
    assert weave_check.main([project, "default", "--net", "TX_?", "--breakout", "0", "--max-run", "25",
                             "--max-total", "25"]) == 1
    # one net by name, pair or not; a net class; another angle
    assert weave_check.main([project, "default", "--net", "CLK"]) == 1
    capsys.readouterr()
    assert weave_check.main([project, "default", "--class", "Def*", "--angle", "15"]) == 1
    assert "0 of 5 net(s) pass" in capsys.readouterr().out
    # what was asked for matches nothing: an error. Nothing asked for and nothing routed: nothing to check
    assert weave_check.main([project, "default", "--net", "NOPE", "--class", "FAST"]) == 1
    assert "no routed net matches NOPE, class FAST" in capsys.readouterr().out
    monkeypatch.setattr(weave_check, "load_board", lambda path: ({}, {}))
    assert weave_check.main([project, "default"]) == 0
    assert "no routed differential pair on the board" in capsys.readouterr().out


@pytest.fixture
def cs_weave(tmp_path, monkeypatch):
    """Invoke `cs pcb weave`; returns what the check script would have been started with."""
    calls = []
    monkeypatch.setattr(cs_cli, "_pcb_script", lambda name, args: calls.append((name, args)))

    def invoke(*options: str):
        result = CliRunner().invoke(cs_cli.cli, ["pcb", "weave", str(tmp_path), "default", *options])
        assert result.exit_code == 0, result.output
        return calls[-1]

    return invoke


def test_cs_pcb_weave_starts_the_check(cs_weave, tmp_path):
    project = str(tmp_path.resolve())
    # the limits are the script's own unless given
    assert cs_weave() == ("weave_check.py", [project, "default"])
    assert cs_weave("--net", "PEX*_?", "--net", "USB3_*", "--class", "DIFF_85R") == (
        "weave_check.py", [project, "default", "--net", "PEX*_?", "--net", "USB3_*", "--class", "DIFF_85R"],
    )
    assert cs_weave("--angle", "12", "--max-run", "3", "--max-total", "8.5", "--breakout", "0") == (
        "weave_check.py",
        [project, "default", "--angle", "12.0", "--max-run", "3.0", "--max-total", "8.5", "--breakout", "0.0"],
    )
    report = tmp_path / "weave.json"
    assert cs_weave("--exclude", "150,90,170,96", "--exclude", "10,10,20,20", "--json", str(report)) == (
        "weave_check.py",
        [project, "default", "--exclude", "150,90,170,96", "--exclude", "10,10,20,20", "--json", str(report.resolve())],
    )


def test_cs_pcb_weave_help_says_what_it_checks():
    text = " ".join(CliRunner().invoke(cs_cli.cli, ["pcb", "weave", "--help"]).output.split()).lower()
    for word in ("fibre-weave", "zig-zag", "--net", "--class", "--angle", "--max-run", "--max-total", "--breakout",
                 "--exclude", "--json"):
        assert word in text
    listed = CliRunner().invoke(cs_cli.cli, ["pcb", "--help"]).output
    assert "weave" in listed
