"""The net-blind copper spacing check of `cs pcb fab` (fab_export.check_copper_spacing).

The check used to compare every island with every other and, inside that,
filter the second island's segments once per segment of the first: hours on
a board with pours and planes. It now looks segments up in a grid. The
answer must not have changed, so the old search is kept here as a reference
copy and both run on the same copper:

- on segment lists, against every-pair-with-every-pair (no pcbnew needed);
- on boards built with pcbnew, against the old function, unchanged (skipped
  where no pcbnew-capable Python is installed): a gap just under the minimum
  and one just over, islands of the same net, a pour with many segments,
  pads with several equally close sides, and a board of random tracks.
"""

import json
import math
import random
import re
import subprocess
import sys
import textwrap
import types
from pathlib import Path

import pytest

from circuit_synth.pcb import scripts
from circuit_synth.pcb.scripts.kicadpcb import find_kicad_python

SCRIPTS = Path(scripts.__path__[0])
MINIMUM, REACH = 0.09, 0.1


@pytest.fixture
def fab_export(monkeypatch):
    """fab_export as `cs pcb fab` imports it (scripts dir on sys.path), with
    a stand-in pcbnew: the search and the measuring function need none."""
    monkeypatch.setitem(sys.modules, "pcbnew", types.SimpleNamespace(FromMM=lambda mm: round(mm * 1e6)))
    monkeypatch.syspath_prepend(str(SCRIPTS))
    for name in ("fab_export", "fab_rules", "design_rules", "kicadpcb"):
        monkeypatch.delitem(sys.modules, name, raising=False)
    import fab_export as module

    return module


# ------------------------------------------------- the search, on segments

def closed(points):
    """Boundary segments of a polygon, the way check_copper_spacing lists them."""
    return [(points[k], points[(k + 1) % len(points)]) for k in range(len(points))]


def rectangle(x0, y0, x1, y1):
    return closed([(x0, y0), (x1, y0), (x1, y1), (x0, y1)])


def polygon(cx, cy, radius, corners, turn=0.0):
    return closed([
        (cx + radius * math.cos(turn + 2 * math.pi * k / corners), cy + radius * math.sin(turn + 2 * math.pi * k / corners))
        for k in range(corners)
    ])


def every_pair(module, islands, limit):
    """The old search without its box filters: every segment of island i
    against every segment of island j, in order, the first smallest wins."""
    gaps = {}
    for i in range(len(islands)):
        for j in range(i + 1, len(islands)):
            best, best_at = 1e9, None
            for a1, a2 in islands[i]:
                for b1, b2 in islands[j]:
                    d = module._segment_distance(a1, a2, b1, b2)
                    if d < best:
                        best = d
                        best_at = ((a1[0] + b1[0]) / 2, (a1[1] + b1[1]) / 2)
            if best < limit:
                gaps[(i, j)] = (best, best_at)
    return gaps


def test_gap_just_under_and_just_over(fab_export):
    islands = [
        rectangle(0, 0, 1, 1),
        rectangle(1.0899, 0, 2, 1),  # 0.0899 from the first
        rectangle(2.0901, 0, 3, 1),  # 0.0901 from the second
    ]
    gaps = fab_export._island_gaps(islands, MINIMUM, REACH)
    assert list(gaps) == [(0, 1)]
    assert gaps[(0, 1)][0] == pytest.approx(0.0899, abs=1e-9)
    assert gaps == every_pair(fab_export, islands, MINIMUM)


def test_first_of_several_equally_close_pairs_wins(fab_export):
    # A square with one beside it and one above it: the facing sides, and
    # each side that ends on a facing corner, are all 0.05 apart. The
    # position reported is that of the first such pair in the islands' own
    # order. The two neighbours are corner to corner, 0.05 each way.
    islands = [rectangle(0, 0, 1, 1), rectangle(1.05, 0, 2, 1), rectangle(0, 1.05, 1, 2)]
    distances = [
        fab_export._segment_distance(*a, *b) for a in islands[0] for b in islands[1]
    ]
    assert distances.count(min(distances)) > 1
    gaps = fab_export._island_gaps(islands, MINIMUM, REACH)
    assert sorted(gaps) == [(0, 1), (0, 2), (1, 2)]
    assert gaps[(0, 1)][0] == pytest.approx(0.05) and gaps[(0, 2)][0] == pytest.approx(0.05)
    assert gaps[(1, 2)][0] == pytest.approx(0.05 * math.sqrt(2))
    assert gaps == every_pair(fab_export, islands, MINIMUM)
    # the same islands in another order: other numbers, other first pairs
    turned = [islands[2], islands[0][::-1], islands[1][2:] + islands[1][:2]]
    assert fab_export._island_gaps(turned, MINIMUM, REACH) == every_pair(fab_export, turned, MINIMUM)


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_same_as_every_pair_on_random_islands(fab_export, seed):
    rng = random.Random(seed)
    islands = []
    # pads on a 1mm pitch, their sizes such that neighbours are anything
    # from touching to 0.3mm apart, at negative coordinates too
    for column in range(6):
        for row in range(5):
            islands.append(polygon(
                column - 2.5 + rng.uniform(-0.03, 0.03), row - 2 + rng.uniform(-0.03, 0.03),
                rng.uniform(0.35, 0.5), rng.choice((4, 6, 8, 12)), rng.uniform(0, math.pi),
            ))
    # a pour: a ring of many short segments around the pads, a knockout
    # around one of them, and long diagonal sides that cross the whole grid
    pour = polygon(0.5, 0, 6.0, 360) + polygon(-2.5, -2, 0.56, 48)
    pour += closed([(-9.0, -7.0), (9.0, 6.5), (9.0, 6.56)])
    islands.insert(rng.randrange(len(islands)), pour)
    islands.append(closed([(-4.0, 3.1), (4.5, -3.2), (4.5, -3.26)]))

    gaps = fab_export._island_gaps(islands, MINIMUM, REACH)
    assert gaps == every_pair(fab_export, islands, MINIMUM)
    assert len(gaps) >= 10
    assert any(0.07 < d < MINIMUM for d, _ in gaps.values())
    # pairs just over the minimum are there too, and are left out
    assert len(fab_export._island_gaps(islands, 0.0999, REACH)) > len(gaps)


def test_a_long_diagonal_takes_cells_along_itself_only(fab_export):
    a, b = (-20.0, -15.0), (60.0, 45.0)
    size = fab_export._GRID_MM
    for pad in (0.0, REACH):
        cells = set(fab_export._grid_cells(a, b, pad))
        box = (80 / size) * (60 / size)
        assert len(cells) < box / 20
        for k in range(2001):
            x, y = a[0] + (b[0] - a[0]) * k / 2000, a[1] + (b[1] - a[1]) * k / 2000
            for dx in (-pad, 0.0, pad):
                for dy in (-pad, 0.0, pad):
                    assert (math.floor((x + dx) / size), math.floor((y + dy) / size)) in cells
    # a short one: its box
    assert sorted(fab_export._grid_cells((0.1, 0.1), (0.3, 0.2), 0.0)) == [(0, 0), (1, 0)]


# ------------------------------------------- the check, on pcbnew's copper

DRIVER = textwrap.dedent("""
    import contextlib, io, json, math, random, sys, time
    from pathlib import Path

    sys.path.insert(0, sys.argv[1])
    work = Path(sys.argv[2])
    import pcbnew
    import fab_export
    from fab_export import MIN_COPPER_SPACING_MM, _segment_distance


    def reference_check_copper_spacing(board) -> list[str]:
        # check_copper_spacing as it was before the grid search (circuit-synth
        # eb558ef), unchanged but for its name and its docstring.
        to_mm = pcbnew.ToMM
        max_error = pcbnew.FromMM(0.001)
        grow = pcbnew.FromMM(MIN_COPPER_SPACING_MM + 0.01)
        violations: list[str] = []

        for layer in board.GetEnabledLayers().CuStack():
            merged = pcbnew.SHAPE_POLY_SET()
            for track in board.GetTracks():
                if track.IsOnLayer(layer):
                    track.TransformShapeToPolygon(merged, layer, 0, max_error, pcbnew.ERROR_INSIDE)
            for fp in board.GetFootprints():
                for pad in fp.Pads():
                    if pad.IsOnLayer(layer):
                        pad.TransformShapeToPolygon(merged, layer, 0, max_error, pcbnew.ERROR_INSIDE)
            for zone in board.Zones():
                if zone.GetIsRuleArea():
                    continue
                if zone.IsOnLayer(layer) and zone.IsFilled():
                    fill = zone.GetFilledPolysList(layer)
                    for i in range(fill.OutlineCount()):
                        merged.AddOutline(fill.Outline(i))
                        for h in range(fill.HoleCount(i)):
                            merged.AddHole(fill.Hole(i, h), merged.OutlineCount() - 1)
            merged.Simplify()

            # Segments of each island's boundary (outline plus any holes, so a
            # feature sitting inside a pour knockout is measured too).
            islands = []
            for i in range(merged.OutlineCount()):
                chains = [merged.Outline(i)]
                chains += [merged.Hole(i, h) for h in range(merged.HoleCount(i))]
                segments = []
                for chain in chains:
                    pts = [
                        (to_mm(chain.CPoint(k).x), to_mm(chain.CPoint(k).y))
                        for k in range(chain.PointCount())
                    ]
                    segments += [(pts[k], pts[(k + 1) % len(pts)]) for k in range(len(pts))]
                islands.append((segments, merged.Outline(i).BBox()))

            layer_name = board.GetLayerName(layer)
            for i in range(len(islands)):
                for j in range(i + 1, len(islands)):
                    box_i = pcbnew.BOX2I(islands[i][1].GetPosition(), islands[i][1].GetSize())
                    box_i.Inflate(grow)
                    if not box_i.Intersects(islands[j][1]):
                        continue

                    # Only compare boundary segments near the other island.
                    def near(segments, bbox):
                        box = pcbnew.BOX2I(bbox.GetPosition(), bbox.GetSize())
                        box.Inflate(grow)
                        x0, y0 = to_mm(box.GetLeft()), to_mm(box.GetTop())
                        x1, y1 = to_mm(box.GetRight()), to_mm(box.GetBottom())
                        return [
                            (a, b)
                            for a, b in segments
                            if max(min(a[0], b[0]), x0) <= min(max(a[0], b[0]), x1)
                            and max(min(a[1], b[1]), y0) <= min(max(a[1], b[1]), y1)
                        ]

                    best, best_at = 1e9, None
                    for a1, a2 in near(islands[i][0], islands[j][1]):
                        for b1, b2 in near(islands[j][0], islands[i][1]):
                            d = _segment_distance(a1, a2, b1, b2)
                            if d < best:
                                best = d
                                best_at = ((a1[0] + b1[0]) / 2, (a1[1] + b1[1]) / 2)
                    if best < MIN_COPPER_SPACING_MM:
                        violations.append(
                            f"{layer_name}: {best:.4f}mm copper gap at "
                            f"({best_at[0]:.3f}, {best_at[1]:.3f})"
                        )
        return violations


    class Sketch:
        # A board to draw copper on.
        def __init__(self, layers=2):
            self.board = pcbnew.CreateEmptyBoard()
            self.board.SetCopperLayerCount(layers)

        def net(self, name):
            found = self.board.FindNet(name)
            if found is None:
                found = pcbnew.NETINFO_ITEM(self.board, name)
                self.board.Add(found)
            return found

        def track(self, net, a, b, width, layer="F.Cu"):
            t = pcbnew.PCB_TRACK(self.board)
            t.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(a[0]), pcbnew.FromMM(a[1])))
            t.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(b[0]), pcbnew.FromMM(b[1])))
            t.SetWidth(pcbnew.FromMM(width))
            t.SetLayer(self.board.GetLayerID(layer))
            t.SetNet(self.net(net))
            self.board.Add(t)

        def via(self, net, at, size=0.45, drill=0.2):
            v = pcbnew.PCB_VIA(self.board)
            v.SetViaType(pcbnew.VIATYPE_THROUGH)
            v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
            v.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(at[0]), pcbnew.FromMM(at[1])))
            v.SetWidth(pcbnew.F_Cu, pcbnew.FromMM(size))
            v.SetDrill(pcbnew.FromMM(drill))
            v.SetNet(self.net(net))
            self.board.Add(v)

        def pad(self, ref, net, at, size):
            fp = pcbnew.FOOTPRINT(self.board)
            fp.SetReference(ref)
            self.board.Add(fp)
            pad = pcbnew.PAD(fp)
            pad.SetNumber("1")
            pad.SetAttribute(pcbnew.PAD_ATTRIB_SMD)
            pad.SetLayerSet(pcbnew.PAD.SMDMask())
            pad.SetShape(pcbnew.F_Cu, pcbnew.PAD_SHAPE_RECT)
            pad.SetSize(pcbnew.F_Cu, pcbnew.VECTOR2I_MM(*size))
            pad.SetPosition(pcbnew.VECTOR2I_MM(*at))
            pad.SetNet(self.net(net))
            fp.Add(pad)

        def zone(self, net, points, layer="F.Cu"):
            z = pcbnew.ZONE(self.board)
            ls = pcbnew.LSET()
            ls.AddLayer(self.board.GetLayerID(layer))
            z.SetLayerSet(ls)
            outline = z.Outline()
            outline.NewOutline()
            for x, y in points:
                outline.Append(pcbnew.FromMM(x), pcbnew.FromMM(y))
            z.SetNet(self.net(net))
            z.SetLocalClearance(pcbnew.FromMM(0.2))
            z.SetMinThickness(pcbnew.FromMM(0.1))
            z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)
            self.board.Add(z)

        def fill(self):
            # pcbnew 9 crashes when it fills a board that was not read from a
            # file, so the board goes through one first
            path = work / "pour.kicad_pcb"
            pcbnew.SaveBoard(str(path), self.board)
            self.board = pcbnew.LoadBoard(str(path))
            pcbnew.ZONE_FILLER(self.board).Fill(self.board.Zones())


    def under_and_over():
        # 0.2mm tracks of four nets: 0.2899mm between centre lines leaves a
        # gap of 0.0899mm, 0.2901mm leaves 0.0901mm.
        s = Sketch()
        s.track("A", (10, 10), (20, 10), 0.2)
        s.track("B", (10, 10.2899), (20, 10.2899), 0.2)
        s.track("C", (10, 20), (20, 20), 0.2)
        s.track("D", (10, 20.2901), (20, 20.2901), 0.2)
        return s.board


    def same_net():
        # What KiCad's own clearance check does not see: two stitching vias
        # of one net with 0.05mm between their rings (on every layer), and
        # two tracks of that net 0.05mm apart on an inner layer.
        s = Sketch(layers=4)
        s.via("GND", (10, 10))
        s.via("GND", (10.5, 10))
        s.track("GND", (5, 20), (15, 20), 0.2, "In1.Cu")
        s.track("GND", (5, 20.25), (15, 20.25), 0.2, "In1.Cu")
        return s.board


    def pour():
        # A pour with one straight side and a long round one of many corners,
        # cut around a field of vias of another net; a second pour of the
        # same net 0.05mm from its straight side. After the fill, a stub is
        # added to one via that ends 0.05mm short of the copper around it:
        # an island inside a knockout of the pour.
        s = Sketch()
        corners = 1500
        s.zone("GND", [
            (15 * math.sin(math.pi * k / corners), 15 + 15 * math.cos(math.pi * k / corners))
            for k in range(corners + 1)
        ])
        s.zone("GND", [(-6, 10), (-0.05, 10), (-0.05, 20), (-6, 20)])
        for column in range(5):
            for row in range(5):
                s.via("SIG", (3 + 1.2 * column, 12 + 1.2 * row))
        s.fill()
        s.track("SIG", (3, 12), (2.725, 12), 0.2)
        return s.board


    def facing_pads():
        # Two rectangular pads 0.08mm apart over their whole height: the
        # facing sides and the sides ending on the facing corners are equally
        # close, so the position reported depends on which pair comes first.
        s = Sketch()
        s.pad("P1", "A", (10, 10), (1.0, 0.6))
        s.pad("P2", "B", (11.08, 10), (1.0, 0.6))
        s.pad("P3", "C", (10, 10.68), (1.0, 0.6))
        return s.board


    def random_tracks():
        rng = random.Random(20261129)
        s = Sketch()
        for k in range(160):
            x, y = rng.uniform(0, 12), rng.uniform(0, 12)
            angle = rng.randrange(8) * math.pi / 4
            length = rng.uniform(0.3, 2.5)
            s.track(
                f"N{rng.randrange(12)}", (x, y), (x + length * math.cos(angle), y + length * math.sin(angle)),
                rng.choice((0.1, 0.15, 0.2, 0.3)), rng.choice(("F.Cu", "F.Cu", "B.Cu")),
            )
        for k in range(30):
            s.via(f"N{rng.randrange(12)}", (rng.uniform(0, 12), rng.uniform(0, 12)))
        return s.board


    def run(board):
        log = io.StringIO()
        started = time.monotonic()
        with contextlib.redirect_stderr(log):
            new = fab_export.check_copper_spacing(board)
        new_s = time.monotonic() - started
        started = time.monotonic()
        old = reference_check_copper_spacing(board)
        return {
            "new": new, "old": old, "progress": log.getvalue().splitlines(),
            "new_s": round(new_s, 2), "old_s": round(time.monotonic() - started, 2),
        }


    cases = [under_and_over, same_net, pour, facing_pads, random_tracks]
    print("RESULT " + json.dumps({case.__name__: run(case()) for case in cases}))
""")

PROGRESS = re.compile(r"  spacing check: (\S+): (\d+) islands, (\d+) segments, \d+\.\d+s")
GAP = re.compile(r"(\S+): (\d+\.\d{4})mm copper gap at \((-?\d+\.\d{3}), (-?\d+\.\d{3})\)")


@pytest.fixture(scope="module")
def checked(tmp_path_factory):
    try:
        python = find_kicad_python()
    except RuntimeError:
        pytest.skip("no pcbnew-capable Python (install KiCad 9 or set KICAD_PYTHON)")
    work = tmp_path_factory.mktemp("spacing")
    driver = work / "driver.py"
    driver.write_text(DRIVER)
    res = subprocess.run([python, str(driver), str(SCRIPTS), str(work)], capture_output=True, text=True)
    lines = [line for line in res.stdout.splitlines() if line.startswith("RESULT ")]
    assert lines, f"driver failed:\n{res.stdout[-2000:]}\n{res.stderr[-4000:]}"
    return json.loads(lines[-1][len("RESULT "):])


def _gaps(case):
    found = [GAP.fullmatch(line) for line in case["new"]]
    assert all(found), case["new"]
    return [(m[1], float(m[2]), float(m[3]), float(m[4])) for m in found]


@pytest.mark.parametrize("name", ["under_and_over", "same_net", "pour", "facing_pads", "random_tracks"])
def test_same_list_as_the_old_search(checked, name):
    case = checked[name]
    assert case["new"] == case["old"]
    assert case["new"]


def test_board_gap_just_under_and_just_over(checked):
    gaps = _gaps(checked["under_and_over"])
    assert [(layer, gap) for layer, gap, _, _ in gaps] == [("F.Cu", 0.0899)]
    # between the first two tracks, not between the two that are 0.0901mm apart
    assert 10.0 < gaps[0][3] < 10.3


def test_board_islands_of_one_net(checked):
    gaps = _gaps(checked["same_net"])
    assert [layer for layer, _, _, _ in gaps] == ["F.Cu", "In1.Cu", "In1.Cu", "In2.Cu", "B.Cu"]
    vias = [gap for _, gap, _, y in gaps if y < 15]
    tracks = [gap for _, gap, _, y in gaps if y > 15]
    assert len(vias) == 4 and all(0.05 <= gap < 0.053 for gap in vias)
    assert tracks == [0.05]


def test_board_pour_with_many_segments(checked):
    case = checked["pour"]
    layers = {m[1]: (int(m[2]), int(m[3])) for m in map(PROGRESS.fullmatch, case["progress"])}
    islands, segments = layers["F.Cu"]
    assert islands == 27  # 25 vias (one with its stub) and the two pours
    assert segments > 2500
    gaps = _gaps(case)
    assert [layer for layer, _, _, _ in gaps] == ["F.Cu", "F.Cu"]
    # the stub in the knockout, and the second pour beside the straight side
    stub, beside = sorted(gaps, key=lambda gap: -gap[2])
    assert 2.5 < stub[2] < 2.7 and 11.8 < stub[3] < 12.2 and 0.045 < stub[1] < 0.06
    assert -0.05 < beside[2] < 0.0 and 10.0 <= beside[3] <= 20.0 and beside[1] == 0.05


def test_board_pads_with_equally_close_sides(checked):
    gaps = _gaps(checked["facing_pads"])
    assert [(layer, gap) for layer, gap, _, _ in gaps] == [("F.Cu", 0.08), ("F.Cu", 0.08)]


def test_board_of_random_tracks_has_many_gaps(checked):
    assert len(checked["random_tracks"]["new"]) >= 10


def test_progress_line_per_layer(checked):
    for name, layers in {"under_and_over": ["F.Cu", "B.Cu"], "same_net": ["F.Cu", "In1.Cu", "In2.Cu", "B.Cu"]}.items():
        lines = checked[name]["progress"]
        assert all(PROGRESS.fullmatch(line) for line in lines), lines
        assert [PROGRESS.fullmatch(line)[1] for line in lines] == layers
    assert PROGRESS.fullmatch(checked["under_and_over"]["progress"][0])[2] == "4"
