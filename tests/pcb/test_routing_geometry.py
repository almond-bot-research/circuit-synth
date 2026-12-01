"""Geometry helpers behind `cs pcb route` (no pcbnew needed)."""

import math

import pytest

from circuit_synth.pcb.scripts.routing_geometry import dogleg, expand_path, is_45, path_length


def test_aligned_points_are_one_segment():
    assert dogleg((0, 0), (5, 0)) == [(5, 0)]
    assert dogleg((0, 0), (0, -3)) == [(0, -3)]
    assert dogleg((0, 0), (2, -2)) == [(2, -2)]


def test_straight_then_diagonal():
    assert dogleg((0, 0), (5, 2), "sd") == [(3, 0), (5, 2)]
    assert dogleg((0, 0), (-2, 5), "sd") == [(0, 3), (-2, 5)]


def test_diagonal_then_straight():
    assert dogleg((0, 0), (5, 2), "ds") == [(2, 2), (5, 2)]
    assert dogleg((0, 0), (-2, -5), "ds") == [(-2, -2), (-2, -5)]


def test_bad_bend_mode():
    with pytest.raises(ValueError):
        dogleg((0, 0), (1, 2), "zz")


def test_expand_path_is_all_45_and_merges_collinear():
    pts = expand_path([(0, 0), (2, 0), (5, 0), (9, 3), (9, 3)], ["sd", "sd", "ds", "sd"])
    assert pts == [(0, 0), (5, 0), (8, 3), (9, 3)]
    assert all(is_45(a, b) for a, b in zip(pts, pts[1:]))


def test_expand_path_needs_one_bend_per_hop():
    with pytest.raises(ValueError):
        expand_path([(0, 0), (1, 1)], [])


def test_path_length():
    assert math.isclose(path_length([(0, 0), (3, 0), (4, 1)]), 3 + math.sqrt(2))


# ------------------------------------------------------- differential pairs

from circuit_synth.pcb.scripts.routing_geometry import (  # noqa: E402
    heading,
    left_normal,
    offset_path,
    pair_tracks,
    pair_via_setback,
    pair_vias,
    side_of,
    via_span,
)

T22 = math.tan(math.radians(22.5))  # what a 45 degree corner costs per unit of offset


def _approx(points):
    return [pytest.approx(p, abs=1e-9) for p in points]


def _seg_distance(a, b, p):
    """Perpendicular distance from p to the infinite line a-b."""
    ux, uy = heading(a, b)
    return abs((p[0] - a[0]) * uy - (p[1] - a[1]) * ux)


def test_left_is_left_on_screen():
    # y grows downward on a board: heading east, the left hand points north (-y)
    assert left_normal((0, 0), (5, 0)) == pytest.approx((0, -1))
    assert left_normal((0, 0), (0, 5)) == pytest.approx((1, 0))   # heading south: east
    assert heading((1, 1), (4, 5)) == pytest.approx((0.6, 0.8))
    with pytest.raises(ValueError):
        heading((1, 1), (1, 1))


def test_offset_straight_path():
    assert offset_path([(0, 0), (10, 0)], 0.17) == _approx([(0, -0.17), (10, -0.17)])
    assert offset_path([(0, 0), (10, 0)], -0.17) == _approx([(0, 0.17), (10, 0.17)])


def test_offset_around_a_45_degree_corner():
    # east, then south-east: the left-hand trace is on the outside of the bend
    centre = [(0, 0), (10, 0), (15, 5)]
    d = 0.17
    outer, inner = offset_path(centre, d), offset_path(centre, -d)
    # the corner moves along the bisector: d across the first segment and
    # d * tan(22.5) along it, forwards on the outside and back on the inside
    assert outer[1] == pytest.approx((10 + d * T22, -d))
    assert inner[1] == pytest.approx((10 - d * T22, d))
    # ends stay square to the centre-line
    assert outer[0] == pytest.approx((0, -d)) and inner[0] == pytest.approx((0, d))
    assert outer[2] == pytest.approx((15 + d / math.sqrt(2), 5 - d / math.sqrt(2)))
    # both traces are still on 45 degree angles and exactly d from the centre-line
    for trace in (outer, inner):
        assert all(is_45(a, b) for a, b in zip(trace, trace[1:]))
        for (a, b), (ta, tb) in zip(zip(centre, centre[1:]), zip(trace, trace[1:])):
            assert _seg_distance(a, b, ta) == pytest.approx(d)
            assert _seg_distance(a, b, tb) == pytest.approx(d)
    # lengths: each of the two segments at the corner gains/loses d * tan(22.5)
    assert path_length(outer) == pytest.approx(path_length(centre) + 2 * d * T22)
    assert path_length(inner) == pytest.approx(path_length(centre) - 2 * d * T22)


def test_offset_around_a_90_degree_corner():
    assert offset_path([(0, 0), (5, 0), (5, 5)], -0.2) == _approx([(0, 0.2), (4.8, 0.2), (4.8, 5)])
    assert offset_path([(0, 0), (5, 0), (5, 5)], 0.2) == _approx([(0, -0.2), (5.2, -0.2), (5.2, 5)])


def test_offset_rejects_paths_it_cannot_follow():
    with pytest.raises(ValueError, match="doubles back"):
        offset_path([(0, 0), (5, 0), (0, 0)], 0.1)
    # a 0.05mm jog between two 45 degree corners cannot hold a 0.3mm offset on the inside
    with pytest.raises(ValueError, match="too short"):
        offset_path([(0, 0), (2, 0), (2.05, 0.05), (2.05, 3)], -0.3)
    with pytest.raises(ValueError):
        offset_path([(0, 0)], 0.1)


def test_pair_gap_is_constant_and_skew_is_what_the_corner_costs():
    centre = [(0, 0), (10, 0), (15, 5)]
    pitch = 0.19 + 0.15
    p, n = pair_tracks(centre, pitch, 1)   # P on the left: outside of this bend
    for (pa, pb), (na, nb) in zip(zip(p, p[1:]), zip(n, n[1:])):
        assert _seg_distance(pa, pb, na) == pytest.approx(pitch)
        assert _seg_distance(pa, pb, nb) == pytest.approx(pitch)
    assert path_length(p) - path_length(n) == pytest.approx(2 * pitch * T22)   # 0.2817mm
    # the other way round, N is the longer one by the same amount
    p, n = pair_tracks(centre, pitch, -1)
    assert path_length(p) - path_length(n) == pytest.approx(-2 * pitch * T22)


def test_pair_skew_cancels_over_opposite_bends_and_adds_over_equal_ones():
    pitch = 0.3
    jog = [(0, 0), (10, 0), (15, 5), (25, 5)]            # right then left
    p, n = pair_tracks(jog, pitch, 1)
    assert path_length(p) == pytest.approx(path_length(n))
    assert path_length(p) == pytest.approx(path_length(jog))
    turn = [(0, 0), (10, 0), (15, 5), (15, 15)]          # right twice: a 90 degree turn
    p, n = pair_tracks(turn, pitch, 1)
    assert path_length(p) - path_length(n) == pytest.approx(4 * pitch * T22)
    assert (path_length(p) + path_length(n)) / 2 == pytest.approx(path_length(turn))


def test_pair_fans_in_from_pads_symmetrically():
    # pads 0.5mm apart either side of the centre-line, pair 0.34mm apart
    pads = ((0.0, -0.25), (0.0, 0.25))
    p, n = pair_tracks([(1.0, 0), (6.0, 0)], 0.34, 1, start=pads)
    # "sd": straight out of each pad, then a 45 degree jog onto its trace
    assert p == _approx([(0, -0.25), (0.92, -0.25), (1.0, -0.17), (6.0, -0.17)])
    assert n == _approx([(0, 0.25), (0.92, 0.25), (1.0, 0.17), (6.0, 0.17)])
    assert path_length(p) == pytest.approx(path_length(n))
    # "ds": jog first, then straight (collinear with the coupled run, so one segment)
    p, n = pair_tracks([(1.0, 0), (6.0, 0)], 0.34, 1, start=pads, start_bend="ds")
    assert p == _approx([(0, -0.25), (0.08, -0.17), (6.0, -0.17)])
    assert n == _approx([(0, 0.25), (0.08, 0.17), (6.0, 0.17)])


def test_pair_ends_on_its_pads_and_reports_the_fan_out_skew():
    # end pads staggered along the route: the far pad's trace is longer by the stagger
    centre = [(0, 0), (5, 0)]
    p, n = pair_tracks(centre, 0.3, 1, end=((6.0, -0.15), (6.4, 0.15)))
    assert p[0] == pytest.approx((0, -0.15)) and n[0] == pytest.approx((0, 0.15))
    assert p[-1] == pytest.approx((6.0, -0.15)) and n[-1] == pytest.approx((6.4, 0.15))
    assert all(is_45(a, b) for trace in (p, n) for a, b in zip(trace, trace[1:]))
    assert path_length(n) - path_length(p) == pytest.approx(0.4)


def test_pair_side_must_be_plus_or_minus_one():
    with pytest.raises(ValueError):
        pair_tracks([(0, 0), (5, 0)], 0.3, 0)


def test_side_of():
    assert side_of((0, -1), (0, 1), (0, 0), (5, 0)) == 1     # north of an eastward route: left
    assert side_of((0, 1), (0, -1), (0, 0), (5, 0)) == -1
    assert side_of((1, 0), (3, 0), (0, 0), (5, 0)) == 0      # in line with the route
    assert side_of((-1, 0), (1, 0), (0, 5), (0, 0)) == 1     # heading north, west is left


def test_pair_vias_sit_across_the_route_and_the_fan_out_is_a_45():
    pitch, via_pitch = 0.34, 0.9
    setback = pair_via_setback(pitch, via_pitch)
    assert setback == pytest.approx(0.28)
    at = (10.0, 0.0)
    p_via, n_via = pair_vias(at, (1, 0), via_pitch, 1)
    assert p_via == pytest.approx((10, -0.45)) and n_via == pytest.approx((10, 0.45))
    assert pair_vias(at, (1, 0), via_pitch, -1) == (n_via, p_via)
    # the coupled run stops `setback` short of the vias; each trace then
    # reaches its via on one exact diagonal, the two the same length
    p, n = pair_tracks([(0, 0), (at[0] - setback, 0)], pitch, 1, end=(p_via, n_via))
    assert p == _approx([(0, -0.17), (9.72, -0.17), (10, -0.45)])
    assert n == _approx([(0, 0.17), (9.72, 0.17), (10, 0.45)])
    assert path_length(p) == pytest.approx(path_length(n))
    # heading north-west, the vias sit on the other diagonal
    k = math.sqrt(0.5)
    p_via, n_via = pair_vias((0, 0), (-k, -k), 1.0, 1)
    assert p_via == pytest.approx((-0.5 * k, 0.5 * k)) and n_via == pytest.approx((0.5 * k, -0.5 * k))


def test_through_via_spans_the_board_whatever_it_joins():
    layers = ["F.Cu", "In1.Cu", "In2.Cu", "In3.Cu", "In4.Cu", "B.Cu"]
    assert via_span("through", layers, "F.Cu", "In3.Cu") == ("F.Cu", "B.Cu")
    assert via_span("through", layers, "In2.Cu", "In4.Cu") == ("F.Cu", "B.Cu")
    with pytest.raises(ValueError, match="through vias only"):
        via_span("blind", layers, "F.Cu", "In1.Cu")
    with pytest.raises(ValueError, match="In7.Cu.*valid: F.Cu, In1.Cu, In2.Cu, In3.Cu, In4.Cu, B.Cu"):
        via_span("through", layers, "F.Cu", "In7.Cu")


# ------------------------------------------------------------ length tuning

from circuit_synth.pcb.scripts.routing_geometry import (  # noqa: E402
    locate,
    meander,
    meander_capacity,
    net_length,
    skew_bumps,
    splice,
)


def _local(points, a, b):
    """Points as (along a->b, to the left of it)."""
    (ux, uy), (nx, ny) = heading(a, b), left_normal(a, b)
    return [((p[0] - a[0]) * ux + (p[1] - a[1]) * uy, (p[0] - a[0]) * nx + (p[1] - a[1]) * ny) for p in points]


def _legs(points, a, b):
    """Where along a->b the path has a segment square to it (a meander leg)."""
    local = _local(points, a, b)
    return sorted(p[0] for p, q in zip(local, local[1:]) if abs(p[0] - q[0]) < 1e-9 and abs(p[1] - q[1]) > 1e-9)


def _between(a, b, c, d):
    """Smallest distance between segments a-b and c-d (they do not cross)."""

    def to_segment(p, s, e):
        length = math.dist(s, e)
        t = max(0.0, min(length, ((p[0] - s[0]) * (e[0] - s[0]) + (p[1] - s[1]) * (e[1] - s[1])) / length))
        return math.dist(p, (s[0] + (e[0] - s[0]) * t / length, s[1] + (e[1] - s[1]) * t / length))

    return min(to_segment(a, c, d), to_segment(b, c, d), to_segment(c, a, b), to_segment(d, a, b))


def _side_by_side(a, b, c, d):
    """True when segments a-b and c-d are parallel and overlap along their direction."""
    (ux, uy), (vx, vy) = heading(a, b), heading(c, d)
    if abs(ux * vy - uy * vx) > 1e-9:
        return False
    start, end = sorted(((p[0] - a[0]) * ux + (p[1] - a[1]) * uy) for p in (c, d))
    return min(end, math.dist(a, b)) - max(start, 0.0) > 1e-9


MEANDER_EXTRAS = [0.004, 0.05, 0.3, 0.7, 1.0, 2.5, 6.0, 11.3]


@pytest.mark.parametrize("side", ["left", "right", "both"])
@pytest.mark.parametrize("extra", MEANDER_EXTRAS)
def test_meander_adds_the_length_asked_for(extra, side):
    a, b = (10.0, 20.0), (30.0, 20.0)
    amplitude, pitch = 1.2, 0.44
    points, count, height = meander(a, b, extra, amplitude, pitch, side)
    # the requirement is 0.01mm; the geometry is exact
    assert path_length(points) == pytest.approx(20.0 + extra, abs=1e-9)
    assert points[0] == a and points[-1] == b
    assert all(is_45(p, q) for p, q in zip(points, points[1:]))
    assert count >= 1 and 0 < height <= amplitude + 1e-12
    # it goes as far out as it says, on the side asked for, and never further than allowed
    across = [v for _, v in _local(points, a, b)]
    assert max(abs(v) for v in across) == pytest.approx(height)
    if side == "left":
        assert min(across) > -1e-9
    if side == "right":
        assert max(across) < 1e-9
    # and stays on the segment: the ends keep a straight piece
    assert min(u for u, v in _local(points, a, b) if abs(v) > 1e-9) >= pitch / 2
    assert max(u for u, v in _local(points, a, b) if abs(v) > 1e-9) <= 20.0 - pitch / 2


@pytest.mark.parametrize("side", ["left", "right", "both"])
@pytest.mark.parametrize("extra", MEANDER_EXTRAS)
def test_meander_legs_are_a_leg_pitch_apart(extra, side):
    a, b = (10.0, 20.0), (30.0, 20.0)
    pitch = 0.44   # 0.11mm trace: 0.11 + 3 x 0.11
    points, count, height = meander(a, b, extra, 1.2, pitch, side)
    legs = _legs(points, a, b)
    # low meanders are trapezoids without a leg square to the route; the others have two per meander
    # (one-sided) or one more than there are meanders (alternating sides)
    assert len(legs) in (0, 2 * count if side != "both" else count + 1)
    assert all(q - p == pytest.approx(pitch) for p, q in zip(legs, legs[1:]))
    # and no two stretches of it run side by side any closer than that: the copper of a 0.11mm
    # trace keeps 0.33mm (3 x its width) of clear space
    segments = list(zip(points, points[1:]))
    beside = [(p, q, r, s) for i, (p, q) in enumerate(segments) for r, s in segments[i + 2:] if _side_by_side(p, q, r, s)]
    assert len(beside) >= len(legs) - 1
    assert all(_between(p, q, r, s) >= pitch - 1e-9 for p, q, r, s in beside)


def test_meander_uses_the_fewest_meanders_that_reach_the_length():
    a, b = (0.0, 0.0), (20.0, 0.0)
    assert meander(a, b, 1.0, 1.2, 0.44)[1] == 1
    points, count, height = meander(a, b, 6.0, 1.2, 0.44)
    assert count == 3 and height == pytest.approx(1.151, abs=1e-3)   # 2 would need 1.65mm: over the 1.2mm limit
    assert meander(a, b, 6.0, 1.2, 0.44, "both")[1] == 3
    assert meander(a, b, 6.0, 3.2, 0.44)[1] == 1                    # with the room, one tall meander


def test_meander_on_a_diagonal_segment_stays_on_45_degree_angles():
    a, b = (5.0, 5.0), (15.0, 15.0)
    points, count, height = meander(a, b, 3.0, 0.8, 0.5, "right")
    assert path_length(points) == pytest.approx(math.dist(a, b) + 3.0, abs=1e-9)
    assert all(is_45(p, q) for p, q in zip(points, points[1:]))
    assert max(abs(v) for _, v in _local(points, a, b)) == pytest.approx(height)
    assert max(v for _, v in _local(points, a, b)) < 1e-9          # right of travel only


def test_meander_of_nothing_is_the_segment_itself():
    assert meander((0, 0), (5, 0), 0.0, 1.0, 0.4) == ([(0, 0), (5, 0)], 0, 0.0)


def test_meander_that_cannot_fit_says_what_would():
    a, b = (0.0, 0.0), (5.0, 0.0)
    # 5mm of segment at a 0.44mm leg pitch: 5 one-sided meanders of 0.5mm
    assert meander_capacity(5.0, 0.5, 0.44) == pytest.approx(5 * (2 * 0.5 - 4 * (2 - math.sqrt(2)) * 0.44 / (2 + math.sqrt(2))))
    assert meander_capacity(5.0, 0.5, 0.44, "both") > meander_capacity(5.0, 0.5, 0.44)   # twice the legs
    with pytest.raises(ValueError, match=r"holds at most 5 meander\(s\) of 0.500mm: \+3.490mm"):
        meander(a, b, 4.0, 0.5, 0.44)
    assert path_length(meander(a, b, 3.49, 0.5, 0.44)[0]) == pytest.approx(8.49, abs=1e-9)
    with pytest.raises(ValueError, match="too short for a meander"):
        meander((0, 0), (0.9, 0), 0.2, 0.5, 0.44)
    assert meander_capacity(0.9, 0.5, 0.44) == 0
    with pytest.raises(ValueError, match="'left', 'right' or 'both'"):
        meander(a, b, 1.0, 0.5, 0.44, "up")


@pytest.mark.parametrize("extra", [0.1, 1.7, 4.2])
@pytest.mark.parametrize("side", ["left", "both"])
def test_pair_meanders_together_and_keeps_its_gap(extra, side):
    # 0.115mm traces 0.15mm apart; the legs' facing traces 3 x the gap apart
    width, gap = 0.115, 0.15
    pitch = width + gap
    leg_pitch = pitch + width + 3 * gap
    a, b = (10.0, 20.0), (30.0, 20.0)
    centre, count, height = meander(a, b, extra, 1.5, leg_pitch, side)
    p, n = pair_tracks(centre, pitch, 1)
    # both traces gain exactly what the centre-line gained: the meander adds no skew
    assert path_length(p) == pytest.approx(20.0 + extra, abs=1e-9)
    assert path_length(n) == pytest.approx(20.0 + extra, abs=1e-9)
    # the gap holds along every segment, corners included
    for (pa, pb), (na, nb) in zip(zip(p, p[1:]), zip(n, n[1:])):
        assert _seg_distance(pa, pb, na) == pytest.approx(pitch)
        assert _seg_distance(pa, pb, nb) == pytest.approx(pitch)
    assert min(_between(pa, pb, na, nb) for pa, pb in zip(p, p[1:]) for na, nb in zip(n, n[1:])) == pytest.approx(pitch)
    # legs of the two traces alternate: a pair's own pitch inside a leg, then no less than
    # width + 3 x gap (centre to centre) to the next leg's nearest trace: 3 x gap of clear space
    legs = sorted(_legs(p, a, b) + _legs(n, a, b))
    spacings = [q - r for r, q in zip(legs, legs[1:])]
    assert all(s == pytest.approx(pitch) or s >= width + 3 * gap - 1e-9 for s in spacings)
    if legs:
        assert min(s for s in spacings if s > pitch + 1e-9) == pytest.approx(width + 3 * gap)
    # the outer trace goes pitch / 2 beyond the centre-line's amplitude
    assert max(abs(v) for _, v in _local(p + n, a, b)) == pytest.approx(height + pitch / 2)


@pytest.mark.parametrize("extra", [0.01, 0.124, 0.2, 0.53, 1.0])
def test_skew_bumps_add_the_length_within_their_amplitude(extra):
    a, b = (10.0, 5.0), (25.0, 5.0)
    amplitude, top = 0.15, 0.345   # the pair's gap, 3 x its 0.115mm trace
    points, count, height = skew_bumps(a, b, extra, amplitude, top, "left")
    assert path_length(points) == pytest.approx(15.0 + extra, abs=1e-9)
    assert points[0] == a and points[-1] == b
    assert all(is_45(p, q) for p, q in zip(points, points[1:]))
    # as few bumps as the amplitude limit allows, all the same height
    per_bump = 2 * (math.sqrt(2) - 1)
    assert count == math.ceil(extra / (per_bump * amplitude) - 1e-9)
    assert height == pytest.approx(extra / (per_bump * count)) and height <= amplitude + 1e-12
    local = _local(points, a, b)
    assert max(v for _, v in local) == pytest.approx(height)
    assert min(v for _, v in local) > -1e-9                       # only ever away from the other trace
    # each bump: up on a diagonal, `top` along, down on a diagonal; `top` of plain trace between two
    tops = [(p, q) for p, q in zip(local, local[1:]) if abs(p[1] - height) < 1e-9 and abs(q[1] - height) < 1e-9]
    assert len(tops) == count and all(q[0] - p[0] == pytest.approx(top) for p, q in tops)
    flats = [(p, q) for p, q in zip(local, local[1:]) if abs(p[1]) < 1e-9 and abs(q[1]) < 1e-9]
    assert len(flats) == count + 1 and all(q[0] - p[0] >= top - 1e-9 for p, q in flats[1:-1])


def test_skew_bumps_go_to_the_side_asked_for_and_must_fit():
    points, count, height = skew_bumps((0, 0), (0, 10), 0.2, 0.15, 0.3, "right")
    assert min(x for x, _ in points) == pytest.approx(-height)    # heading south, right is west
    assert max(x for x, _ in points) == pytest.approx(0)
    with pytest.raises(ValueError, match=r"5 bump\(s\) of 0.128mm need 6.380mm; the segment has 5.000mm"):
        skew_bumps((0, 0), (5, 0), 0.53, 0.15, 0.51, "left")
    assert skew_bumps((0, 0), (5, 0), 0.0, 0.15, 0.3, "left") == ([(0, 0), (5, 0)], 0, 0.0)


def test_locate_finds_the_segment_a_hop_runs_along():
    path = [(0, 0), (10, 0), (15, 5), (15, 12)]
    assert locate(path, (2, 0), (8, 0)) == (0, pytest.approx((2, 0)), pytest.approx((8, 0)))
    # clipped to what the path covers: here the hop reaches past the corner
    assert locate(path, (6, 0), (12, 0)) == (0, pytest.approx((6, 0)), pytest.approx((10, 0)))
    assert locate(path, (15, 6), (15, 11))[0] == 2
    with pytest.raises(ValueError, match="no segment"):
        locate(path, (2, 1), (8, 1))                               # parallel, but beside the path
    with pytest.raises(ValueError, match="no segment"):
        locate(path, (8, 0), (2, 0))                               # against the direction of travel


def test_splice_replaces_part_of_a_segment():
    path = [(0, 0), (10, 0), (15, 5)]
    detour = [(2, 0), (3, 1), (5, 1), (6, 0)]
    assert splice(path, 0, detour) == [(0, 0), (2, 0), (3, 1), (5, 1), (6, 0), (10, 0), (15, 5)]
    # a detour that starts or ends on the segment's own ends adds no zero-length hop
    assert splice(path, 0, [(0, 0), (1, 1), (9, 1), (10, 0)]) == [(0, 0), (1, 1), (9, 1), (10, 0), (15, 5)]


DEPTHS = {"F.Cu": 0.0175, "In1.Cu": 0.162, "In2.Cu": 0.3772, "B.Cu": 0.5118}


def test_net_length_is_track_plus_via_height_plus_pad_length():
    tracks = [("F.Cu", (0, 0), (10, 0), 10.0), ("In2.Cu", (10, 0), (30, 0), 20.0), ("F.Cu", (30, 0), (35, 0), 5.0)]
    vias = [((10, 0), 0.3), ((30, 0), 0.3)]
    pads = [((-0.2, -0.2, 0.2, 0.2), "F.Cu", 1.25), ((34.8, -0.2, 35.2, 0.2), "F.Cu", 0.0)]
    got = net_length(tracks, vias, pads, DEPTHS)
    assert got["layers"] == {"F.Cu": 15.0, "In2.Cu": 20.0} and got["vias"] == 2
    # each via counts the height between the layers it joins there, not the board's thickness
    assert got["via_length"] == pytest.approx(2 * (0.3772 - 0.0175))
    assert got["pad_length"] == 1.25
    assert got["total"] == pytest.approx(35.0 + 2 * 0.3597 + 1.25)


def test_net_length_without_a_stack_up_counts_no_via_height():
    tracks = [("F.Cu", (0, 0), (10, 0), 10.0), ("B.Cu", (10, 0), (30, 0), 20.0)]
    got = net_length(tracks, [((10, 0), 0.3)])
    assert (got["vias"], got["via_length"], got["pad_length"], got["total"]) == (1, 0.0, 0.0, 30.0)


def test_via_height_follows_what_the_via_joins():
    here = ((10, 0), 0.3)
    # a track that ends inside the via's pad counts as joined, one that ends elsewhere does not
    near = [("F.Cu", (0, 0), (9.8, 0), 9.8), ("B.Cu", (10.1, 0.1), (20, 0), 9.9), ("In1.Cu", (10.5, 0), (20, 0), 9.5)]
    assert net_length(near, [here], (), DEPTHS)["via_length"] == pytest.approx(0.5118 - 0.0175)
    # three layers at one via: the outermost two
    tee = [("F.Cu", (0, 0), (10, 0), 10.0), ("In1.Cu", (10, 0), (20, 0), 10.0), ("In2.Cu", (10, 0), (10, 9), 9.0)]
    assert net_length(tee, [here], (), DEPTHS)["via_length"] == pytest.approx(0.3772 - 0.0175)
    # tracks on one layer only (a stitch to a plane): no length
    assert net_length([("F.Cu", (0, 0), (10, 0), 10.0)], [here], (), DEPTHS)["via_length"] == 0
    # a via in an SMD pad joins the pad's layer; a through-hole pad (no layer) says nothing
    inner = [("In2.Cu", (10, 0), (20, 0), 10.0)]
    assert net_length(inner, [here], [((9.5, -0.5, 10.5, 0.5), "F.Cu", 0.0)], DEPTHS)["via_length"] == pytest.approx(0.3597)
    assert net_length(inner, [here], [((9.5, -0.5, 10.5, 0.5), None, 0.0)], DEPTHS)["via_length"] == 0
    assert net_length(inner, [here], [((11.5, -0.5, 12.5, 0.5), "F.Cu", 0.0)], DEPTHS)["via_length"] == 0


# ------------------------------------------------------ any-angle segments

from circuit_synth.pcb.scripts.routing_geometry import BENDS, skew_capacity, zigzag  # noqa: E402


def _off_axis(a, b):
    """Degrees between segment a-b and the board axis it is nearest to (0 to 45)."""
    dx, dy = abs(b[0] - a[0]), abs(b[1] - a[1])
    return math.degrees(math.atan2(min(dx, dy), max(dx, dy)))


def _cross(a, b, c, d):
    """True when segments a-b and c-d cross or touch."""

    def turn(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])

    d1, d2, d3, d4 = turn(c, d, a), turn(c, d, b), turn(a, b, c), turn(a, b, d)
    if ((d1 > 0) != (d2 > 0)) and ((d3 > 0) != (d4 > 0)):
        return True
    return _between(a, b, c, d) < 1e-9


def _crossings(first, second=None):
    """How often a polyline meets itself (joints aside), or another polyline."""
    one = list(zip(first, first[1:]))
    if second is None:
        return sum(_cross(*s, *t) for i, s in enumerate(one) for t in one[i + 2:])
    return sum(_cross(*s, *t) for s in one for t in zip(second, second[1:]))


def _turns(points):
    """The signed turn (degrees, + to the left of travel) at each inner point."""
    out = []
    for a, b, c in zip(points, points[1:], points[2:]):
        (ux, uy), (vx, vy) = heading(a, b), heading(b, c)
        out.append(math.degrees(math.atan2(uy * vx - ux * vy, ux * vx + uy * vy)))
    return out


def test_direct_hop_is_one_segment_at_any_angle():
    assert BENDS == ("sd", "ds", "direct")
    assert dogleg((0, 0), (5, 2), "direct") == [(5, 2)]
    assert dogleg((0, 0), (-3, 7), "direct") == [(-3, 7)]
    assert dogleg((0, 0), (5, 0), "direct") == [(5, 0)]
    # mixed with 45 degree hops; direct hops in line with each other merge like any others
    pts = expand_path([(0, 0), (4, 0), (14, 3), (24, 6), (30, 6), (33, 9)], ["sd", "direct", "direct", "sd", "sd"])
    assert pts == [(0, 0), (4, 0), (24, 6), (30, 6), (33, 9)]


def test_expand_path_takes_a_hop_as_its_own_polyline():
    hop = [(2, 0.5), (4, -0.5), (5, 0)]
    assert expand_path([(0, 0), (1, 0), (5, 0), (8, 0)], ["sd", hop, "sd"]) == [(0, 0), (1, 0), *hop, (8, 0)]
    with pytest.raises(ValueError, match="ends on"):
        expand_path([(0, 0), (5, 0)], [[(2, 0.5), (4, 0)]])


@pytest.mark.parametrize("turn", [3.0, 10.0, 24.0, 33.3, 45.0, 77.7, 90.0, 120.0, 135.0])
@pytest.mark.parametrize("start", [0.0, 12.0, 101.5, 250.0])
def test_offset_around_a_corner_at_any_angle(start, turn):
    # two 10mm segments: the first heads `start` degrees round from east, the second turns right by `turn`
    d = 0.17
    first, second = math.radians(start), math.radians(start + turn)
    centre = [(0.0, 0.0), (10 * math.cos(first), 10 * math.sin(first))]
    centre.append((centre[1][0] + 10 * math.cos(second), centre[1][1] + 10 * math.sin(second)))
    outer, inner = offset_path(centre, d), offset_path(centre, -d)
    cost = d * math.tan(math.radians(turn) / 2)
    for trace, sign in ((outer, 1), (inner, -1)):
        # one joint per corner, d from both segments it joins: the mitre
        assert len(trace) == 3
        for (a, b), (ta, tb) in zip(zip(centre, centre[1:]), zip(trace, trace[1:])):
            assert _seg_distance(a, b, ta) == pytest.approx(d)
            assert _seg_distance(a, b, tb) == pytest.approx(d)
            assert heading(ta, tb) == pytest.approx(heading(a, b))
        # each segment at the corner is longer (outside) or shorter (inside) by d * tan(turn / 2)
        assert path_length(trace) == pytest.approx(20 + 2 * sign * cost, abs=1e-9)
    # the ends stay square to the centre-line
    assert math.dist(outer[0], inner[0]) == pytest.approx(2 * d)
    assert math.dist(outer[2], inner[2]) == pytest.approx(2 * d)
    # the two never come closer than their spacing, the corner included
    gaps = [_between(pa, pb, na, nb) for pa, pb in zip(outer, outer[1:]) for na, nb in zip(inner, inner[1:])]
    assert min(gaps) == pytest.approx(2 * d)


def test_offset_rejects_a_corner_too_sharp_to_mitre():
    # 135 degrees is what 45 degree routing can turn by, and still is a corner
    assert len(offset_path([(0, 0), (10, 0), (5, 5)], 0.1)) == 3
    with pytest.raises(ValueError, match=r"turns 168.7 degrees at \(10, 0\); a corner can be mitred up to 135"):
        offset_path([(0, 0), (10, 0), (0, 2)], 0.1)
    with pytest.raises(ValueError, match="turns 150.0 degrees"):
        offset_path([(0, 0), (10, 0), (10 - 5 * math.cos(math.radians(30)), 2.5)], 0.1)


ANY_ANGLE = [(0.0, 0.0), (6.0, 0.0), (16.0, 2.5), (24.0, -1.0), (29.0, 4.0), (30.5, 13.0), (41.0, 15.2), (50.0, 15.2)]


@pytest.mark.parametrize("side", [1, -1])
def test_any_angle_pair_keeps_its_gap_and_its_length_is_exact(side):
    pitch = 0.165 + 0.15
    centre = expand_path(ANY_ANGLE, ["direct"] * (len(ANY_ANGLE) - 1))
    assert centre == ANY_ANGLE
    p, n = pair_tracks(centre, pitch, side)
    assert len(p) == len(n) == len(centre)
    # parallel to the centre-line and to each other, the gap the same along every segment
    for (ca, cb), (pa, pb), (na, nb) in zip(zip(centre, centre[1:]), zip(p, p[1:]), zip(n, n[1:])):
        assert heading(pa, pb) == pytest.approx(heading(ca, cb))
        assert heading(na, nb) == pytest.approx(heading(ca, cb))
        assert _seg_distance(pa, pb, na) == pytest.approx(pitch)
        assert _seg_distance(pa, pb, nb) == pytest.approx(pitch)
        assert _seg_distance(ca, cb, pa) == pytest.approx(pitch / 2)
    # through the bends too: nowhere are the traces closer than that, and neither meets itself or the other
    assert min(_between(pa, pb, na, nb) for pa, pb in zip(p, p[1:]) for na, nb in zip(n, n[1:])) == pytest.approx(pitch)
    assert _crossings(p) == _crossings(n) == _crossings(p, n) == 0
    # lengths: P is `side` x pitch / 2 to the left, so a turn to the left (+) shortens it
    cost = sum(math.tan(math.radians(turn) / 2) for turn in _turns(centre))
    assert path_length(p) == pytest.approx(path_length(centre) - side * pitch * cost, abs=1e-9)
    assert path_length(n) == pytest.approx(path_length(centre) + side * pitch * cost, abs=1e-9)
    assert (path_length(p) + path_length(n)) / 2 == pytest.approx(path_length(centre), abs=1e-9)


def test_pair_fans_out_to_its_vias_at_any_heading():
    pitch, via_pitch = 0.315, 0.75
    setback = pair_via_setback(pitch, via_pitch)
    for degrees in (0.0, 12.0, -33.0, 97.0, 200.0):
        along = (math.cos(math.radians(degrees)), math.sin(math.radians(degrees)))
        at = (20.0, 10.0)
        start = (at[0] - 8 * along[0], at[1] - 8 * along[1])
        stop = (at[0] - setback * along[0], at[1] - setback * along[1])
        p_via, n_via = pair_vias(at, along, via_pitch, 1)
        p, n = pair_tracks([start, stop], pitch, 1, end=(p_via, n_via), end_bend="direct")
        # one segment from the end of each trace to its via, 45 degrees off the pair's heading
        assert len(p) == len(n) == 3 and p[-1] == p_via and n[-1] == n_via
        for trace in (p, n):
            turn = abs(_turns(trace)[0])
            assert turn == pytest.approx(45.0)
        assert path_length(p) == pytest.approx(path_length(n), abs=1e-9)


# ----------------------------------------------------------------- zig-zag

HOPS = [((10.0, 20.0), (50.0, 20.0)), ((50.0, 20.0), (10.0, 20.0)), ((10.0, 20.0), (10.0, 60.0)),
        ((10.0, 60.0), (10.0, 20.0))]


@pytest.mark.parametrize("angle", [10.0, 12.0, 15.0, 22.5, 30.0, 45.0])
@pytest.mark.parametrize("a, b", HOPS)
def test_zigzag_legs_are_all_at_the_angle(a, b, angle):
    points, count, period, height = zigzag(a, b, angle, 0.6)
    # exactly the two waypoints at its ends, not close to them
    assert points[0] == a and points[-1] == b
    assert count >= 1 and len(points) == 2 * count + 2
    # every leg is `angle` off the axis the hop runs along (and so further off the other one)
    assert all(_off_axis(p, q) == pytest.approx(angle, abs=1e-9) for p, q in zip(points, points[1:]))
    # it swings the same distance either side of the hop, within the room given, to the left first
    across = [v for _, v in _local(points, a, b)]
    assert max(across) == pytest.approx(height) and min(across) == pytest.approx(-height)
    assert height <= 0.6 + 1e-9
    assert across[1] == pytest.approx(height)
    # whole periods, all the same: a half leg, 2 x count - 1 whole ones, a half leg
    legs = [math.dist(p, q) for p, q in zip(points, points[1:])]
    assert legs[0] == pytest.approx(legs[-1]) and legs[1] == pytest.approx(2 * legs[0])
    assert all(leg == pytest.approx(legs[1]) for leg in legs[1:-1])
    assert count * period == pytest.approx(40.0)
    assert path_length(points) == pytest.approx(40.0 / math.cos(math.radians(angle)), abs=1e-9)
    # as few periods as the room allows: one fewer would swing past it
    assert height * count / (count - 1) > 0.6 if count > 1 else True


def test_zigzag_period_is_honoured():
    a, b = (0.0, 0.0), (40.0, 0.0)
    # a period that divides the hop is the period
    points, count, period, height = zigzag(a, b, 12.0, 2.0, 8.0)
    assert (count, period) == (5, pytest.approx(8.0))
    assert [x for x, _ in points] == pytest.approx([0, 2, 6, 10, 14, 18, 22, 26, 30, 34, 38, 40])
    assert height == pytest.approx(2.0 * math.tan(math.radians(12.0)))          # 0.425mm either side
    assert [y for _, y in points[1:-1]] == pytest.approx([-height, height] * 5)   # left of east is -y
    # one that does not is the next shorter one that does: never longer than asked for
    points, count, period, height = zigzag(a, b, 12.0, 2.0, 7.0)
    assert count == 6 and period == pytest.approx(40.0 / 6) and period <= 7.0
    assert zigzag(a, b, 12.0, 5.0, 100.0)[1:3] == (1, pytest.approx(40.0))
    # the room either side limits it too, and alone when no period is given: 4 x half-width / tan(angle)
    longest = 4 * 0.5 / math.tan(math.radians(12.0))                             # 9.409mm
    points, count, period, height = zigzag(a, b, 12.0, 0.5)
    assert count == math.ceil(40.0 / longest) == 5 and period == pytest.approx(8.0)
    assert height == pytest.approx(0.4251, abs=1e-4) and height <= 0.5
    assert zigzag(a, b, 12.0, 0.5, 20.0)[1] == 5                                 # the room governs
    assert zigzag(a, b, 12.0, 0.5, 2.0)[1] == 20                                 # the period governs
    assert zigzag(a, b, 12.0, 0.1)[3] <= 0.1


def test_zigzag_starts_on_the_side_asked_for():
    a, b = (0.0, 0.0), (40.0, 0.0)
    left, right = zigzag(a, b, 12.0, 0.5)[0], zigzag(a, b, 12.0, 0.5, first="right")[0]
    assert left[1][1] < 0 < right[1][1]                                          # left of east is -y
    assert right == [(x, -y) for x, y in left]
    with pytest.raises(ValueError, match="'left' or 'right'"):
        zigzag(a, b, 12.0, 0.5, first="up")


@pytest.mark.parametrize("a, b", [((0.0, 0.0), (40.0, 3.0)), ((5.0, 5.0), (3.5, -30.0)), ((0.0, 0.0), (-40.0, -8.0))])
def test_zigzag_of_a_hop_off_the_axis_keeps_its_legs_at_the_angle(a, b):
    points, count, period, height = zigzag(a, b, 12.0, 0.5, 5.0)
    assert points[0] == a and points[-1] == b and count >= 1
    # the legs are at 12 degrees to the board's axis, not to the hop: unequal lengths, the same angle
    assert all(_off_axis(p, q) == pytest.approx(12.0, abs=1e-9) for p, q in zip(points, points[1:]))
    legs = [math.dist(p, q) for p, q in zip(points[1:], points[2:-1])]
    assert legs[0] != pytest.approx(legs[1]) and legs[0] == pytest.approx(legs[2])
    # the corners are the same distance either side of the line between the waypoints
    across = [v for _, v in _local(points, a, b)]
    assert max(across) == pytest.approx(height) and min(across) == pytest.approx(-height)
    assert height <= 0.5 + 1e-9 and period <= 5.0 + 1e-9
    extent = max(abs(b[0] - a[0]), abs(b[1] - a[1]))
    assert count * period == pytest.approx(extent)


def test_zigzag_leaves_a_hop_that_is_off_the_weave_alone():
    # 14 degrees off the x axis already: one segment, no periods
    assert zigzag((0.0, 0.0), (40.0, 10.0), 12.0, 0.5) == ([(0.0, 0.0), (40.0, 10.0)], 0, 0.0, 0.0)
    assert zigzag((0.0, 0.0), (10.0, 10.0), 12.0, 0.5)[1] == 0
    at_the_angle = (40.0, 40.0 * math.tan(math.radians(12.0)))
    assert zigzag((0.0, 0.0), at_the_angle, 12.0, 0.5)[0] == [(0.0, 0.0), at_the_angle]
    # 11 degrees off is not enough for a 12 degree zig-zag
    assert zigzag((0.0, 0.0), (40.0, 40.0 * math.tan(math.radians(11.0))), 12.0, 0.5)[1] >= 1


def test_zigzag_says_what_it_cannot_do():
    a, b = (0.0, 0.0), (40.0, 0.0)
    for angle in (0.0, -5.0, 45.1, 90.0):
        with pytest.raises(ValueError, match="over 0 and at most 45 degrees"):
            zigzag(a, b, angle, 0.5)
    with pytest.raises(ValueError, match="must be positive"):
        zigzag(a, b, 12.0, 0.0)
    with pytest.raises(ValueError, match="must be positive"):
        zigzag(a, b, 12.0, 0.5, -1.0)
    with pytest.raises(ValueError, match="coincident"):
        zigzag(a, a, 12.0, 0.5)


@pytest.mark.parametrize("first", ["left", "right"])
@pytest.mark.parametrize("angle", [10.0, 12.0, 20.0])
def test_zigzag_pair_stays_coupled_and_gains_no_skew(angle, first):
    # a pair that arrives along x, zig-zags for 40mm and carries on along x
    pitch = 0.165 + 0.15
    a, b = (5.0, 0.0), (45.0, 0.0)
    hop, count, period, height = zigzag(a, b, angle, 0.4, 6.0, first)
    centre = expand_path([(0.0, 0.0), a, b, (50.0, 0.0)], ["sd", hop[1:], "sd"])
    assert centre == [(0.0, 0.0), *hop, (50.0, 0.0)]
    p, n = pair_tracks(centre, pitch, 1)
    # P and N each follow every leg, the gap the same along all of them and through the bends
    assert len(p) == len(n) == len(centre)
    for (pa, pb), (na, nb) in zip(zip(p, p[1:]), zip(n, n[1:])):
        assert heading(pa, pb) == pytest.approx(heading(na, nb))
        assert _seg_distance(pa, pb, na) == pytest.approx(pitch)
        assert _seg_distance(pa, pb, nb) == pytest.approx(pitch)
    assert min(_between(pa, pb, na, nb) for pa, pb in zip(p, p[1:]) for na, nb in zip(n, n[1:])) == pytest.approx(pitch)
    assert _crossings(p) == _crossings(n) == _crossings(p, n) == 0
    # every leg of both traces is at the angle; only the straight ends are on an axis
    for trace in (p, n):
        assert all(_off_axis(s, e) == pytest.approx(angle, abs=1e-9) for s, e in zip(trace[1:], trace[2:-1]))
    # as many bends one way as the other: no skew, and each trace is as long as the centre-line
    exact = 10.0 + 40.0 / math.cos(math.radians(angle))
    assert path_length(centre) == pytest.approx(exact, abs=1e-9)
    assert path_length(p) == pytest.approx(exact, abs=1e-9)
    assert path_length(n) == pytest.approx(exact, abs=1e-9)
    # the outer trace stays within the room plus half the pair's pitch
    assert max(abs(y) for _, y in p + n) == pytest.approx(height + pitch / (2 * math.cos(math.radians(angle))))


# ------------------------------------------------- tuning at any angle

def test_skew_bumps_follow_a_segment_at_any_angle():
    # on a zig-zag leg: 12 degrees off the x axis
    a = (10.0, 5.0)
    b = (a[0] + 6.0 * math.cos(math.radians(12.0)), a[1] + 6.0 * math.sin(math.radians(12.0)))
    points, count, height = skew_bumps(a, b, 0.2, 0.15, 0.495, "left")
    assert points[0] == a and points[-1] == b
    assert path_length(points) == pytest.approx(6.0 + 0.2, abs=1e-9)
    # in the segment's own frame it is the bump of any other segment: diagonals at 45 degrees to it
    local = _local(points, a, b)
    assert all(is_45(p, q) for p, q in zip(local, local[1:]))
    assert max(v for _, v in local) == pytest.approx(height) and min(v for _, v in local) > -1e-9
    # so on the board none of it is nearer than 12 degrees to an axis
    assert min(_off_axis(p, q) for p, q in zip(points, points[1:])) == pytest.approx(12.0)


def test_meander_follows_a_segment_at_any_angle():
    a = (10.0, 5.0)
    b = (a[0] - 12.0 * math.sin(math.radians(15.0)), a[1] + 12.0 * math.cos(math.radians(15.0)))
    points, count, height = meander(a, b, 2.5, 0.8, 0.5, "both")
    assert points[0] == a and points[-1] == b
    assert path_length(points) == pytest.approx(12.0 + 2.5, abs=1e-9)
    local = _local(points, a, b)
    assert all(is_45(p, q) for p, q in zip(local, local[1:]))
    assert min(_off_axis(p, q) for p, q in zip(points, points[1:])) == pytest.approx(15.0)


def test_skew_bumps_spacing_is_a_parameter():
    a, b = (0.0, 0.0), (15.0, 0.0)
    top = 0.495
    # NVIDIA's serpentine rule wants 1.5 x the bump's length of plain trace between two bumps
    points, count, height = skew_bumps(a, b, 0.5, 0.15, top, "left", spacing=1.5 * top)
    assert count == 5 and path_length(points) == pytest.approx(15.5, abs=1e-9)
    local = _local(points, a, b)
    flats = [(p, q) for p, q in zip(local, local[1:]) if abs(p[1]) < 1e-9 and abs(q[1]) < 1e-9]
    assert len(flats) == count + 1
    assert all(q[0] - p[0] == pytest.approx(1.5 * top) for p, q in flats[1:-1])
    assert flats[0][1][0] == pytest.approx(15.0 - flats[-1][0][0])               # still in the middle
    # not given, it is the bump's top: what it has always been
    assert skew_bumps(a, b, 0.5, 0.15, top, "left") == skew_bumps(a, b, 0.5, 0.15, top, "left", spacing=top)
    # 5 x (2 x 0.1207 + 0.495 + 0.7425) = 7.395mm
    with pytest.raises(ValueError, match=r"5 bump\(s\) of 0.121mm need 7.395mm; the segment has 7.000mm"):
        skew_bumps(a, (7.0, 0.0), 0.5, 0.15, top, "left", spacing=1.5 * top)


@pytest.mark.parametrize("length", [0.6, 1.2, 1.53, 2.0, 3.3, 7.0, 15.0])
@pytest.mark.parametrize("spacing", [None, 0.7425])
def test_skew_capacity_is_what_fits(length, spacing):
    amplitude, top = 0.15, 0.495
    most = skew_capacity(length, amplitude, top, spacing)
    a, b = (0.0, 0.0), (length, 0.0)
    if most:
        points, count, height = skew_bumps(a, b, most, amplitude, top, "left", spacing)
        assert path_length(points) == pytest.approx(length + most, abs=1e-9) and height <= amplitude + 1e-9
    else:
        assert length < top + (spacing or top)                                   # not even a flat bump's worth
    with pytest.raises(ValueError, match="the segment has"):
        skew_bumps(a, b, most + 0.001, amplitude, top, "left", spacing)
