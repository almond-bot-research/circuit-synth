# Agent Workflow: the `cs` CLI

`cs` is the single entrypoint for building circuit projects, syncing boards,
and sourcing parts. Design repos (e.g. circuits-py) contain only designs;
everything an agent needs to operate on them is a `cs` subcommand - prefer
these over ad-hoc scripts.

## Build and layout

```bash
cs build <dir>                                   # run a design/package build.py
cs pcb sync <project_dir> <build>                # schematic -> .kicad_pcb (keeps placement)
cs pcb apply-layouts <project_dir> <build> inst=layout:prefix ...
cs pcb compare <ref.kicad_pcb> <project_dir> <build> <map.json>
cs pcb extract-footprints <board> ref=out_dir:name ...
cs pcb route <project_dir> <build> [--lengths PATTERN]   # apply routing.py (hand-planned, below)
cs pcb pads|drc|render <project_dir> <build> ...  # pad positions, DRC with coordinates, a picture
cs pcb weave <project_dir> <build> [--net PATTERN] [--class NAME]   # fibre-weave check of the fast pairs (below)
cs pcb fab <project_dir> <build> [--zip PATH] [--package DIR]   # fab + assembly package (below)
cs kicad-py <script> [args]                      # escape hatch: run under pcbnew Python
cs setup-kicad                                   # register ${CIRCUIT_SYNTH_LIB} in KiCad
```

- `cs build` wraps `circuit_synth.project.build_project`: byte-stable
  schematic generation, deterministic net labels, footprint property sync,
  lib-table writing, and `kicad-cli` netlist export. Rebuilding an unchanged
  circuit produces byte-identical files.
- `cs pcb ...` commands re-exec themselves under a pcbnew-capable Python
  (KiCad's bundled interpreter on macOS, the system one on Linux). Override
  discovery with `KICAD_PYTHON` / `KICAD_CLI`.
- `cs pcb sync` preserves manual placement, routing, and text tweaks
  (moved/hidden silk refs) even when a component's footprint id changes; 3D
  model paths are rewritten to stable `${CIRCUIT_SYNTH_LIB}` /
  `${KIPRJMOD}` references.
- The library footprint is the source of truth for a footprint's 3D
  models: when a placed footprint's model list (file, offset, rotation,
  scale, opacity, visibility) differs from its library footprint's, sync
  replaces it in place and reports `3d models refreshed from the library: N
  footprint(s) (refs)`. Nothing else about the footprint changes, so a
  corrected model offset in a part dir needs no delete-and-re-add. A model
  file is looked up by filename in the footprint's own lib dir first and
  in the project's other lib dirs only after, so two part dirs may ship a
  model under the same filename. A library footprint none of whose models
  can be found leaves the board's list alone.

## Board design rules

Every `cs pcb sync` stamps the board conventions, so they never have to be
copied between boards by hand:

- JLCPCB fab minimums into `<build>.kicad_pro`
  (`board.design_settings.rules`), and a base `<build>.kicad_dru`
  (`pcb/scripts/fab_rules.py`). Copper pours are normalized to 0.2mm
  clearance / 0.1mm min width / solid pad connections, and the stamped
  `THT pads: thermal relief` rule overrides that for through-hole pads
  (0.5mm spokes, 0.3mm gap), so the convention is solid for SMD, thermal
  reliefs for through-hole: THT pins are hand/selective-wave soldered
  after reflow, and a solid tie to a plane sinks too much heat. The rule
  is per pad, so a mixed footprint (USB-C receptacle) keeps its SMD pads
  solid; a pad/footprint local zone-connection override still wins. Don't
  change pad connections per zone in pcbnew: sync resets every zone.
- The standard net classes (`pcb/scripts/design_rules.py`,
  `STANDARD_NET_CLASSES`) into `net_settings.classes`. Missing classes are
  added and drifted values of the standard ones are reset; classes the
  design declares in `build.py` are stamped the same way (below), and any
  other class is left alone. `cs build` stamps them too.

  | Class           | Clearance | Track | Via (dia/drill) |
  |-----------------|-----------|-------|-----------------|
  | `Default`       | 0.13      | 0.2   | 0.6 / 0.3       |
  | `Power_24V`     | 0.3       | 3.0   | 1.2 / 0.6       |
  | `Power_24V_SRC` | 0.2       | 0.7   | 1.2 / 0.6       |
  | `Power_5V`      | 0.13      | 0.3   | 0.8 / 0.4       |

- DRC rules carried by part dirs: a part dir may ship a `rules.kicad_dru`
  fragment for rules that belong to the package rather than to a board
  (e.g. a clearance exception for a fine-pitch footprint). When any
  footprint from that lib is on the board, its rules are appended to
  `<build>.kicad_dru`. Scope the condition to the lib so the rule only
  fires on its part:

  ```
  (version 1)

  # Comment lines directly above a rule are copied with it.
  (rule "LM74502 fine-pitch pins"
    (condition "A.memberOfFootprint('TI_LM74502QDDFRQ1:*') || B.memberOfFootprint('TI_LM74502QDDFRQ1:*')")
    (constraint clearance (min 0.25mm)))
  ```

All `.kicad_dru` stamping is append-if-missing by rule name: an existing
rule is never rewritten (so per-board edits survive, and editing a rule at
its source does not reach boards that already have it - delete the rule
from the board's file and re-sync). Rule names must be unique across part
dirs.

Net-class assignments are per design (net names differ per board) and are
declared in the design's `build.py`:

```python
build_project(
    app(),
    DESIGN_DIR / "layouts",
    "default",
    parts_dirs=PARTS_DIRS,
    netclasses={
        "Power_24V": ["/V24_IN", "V24_F", "V24"],
        "Power_24V_SRC": ["/input_protection/SRC"],
        "Power_5V": ["VBUS", "VBUS_FILT"],
    },
)
```

Values are KiCad net-name patterns (`*`/`?` wildcards) matched against the
full board net name, as shown in pcbnew: hierarchical-label nets carry a
`/` prefix (`/V24_IN`), global/power nets do not (`VBUS`). The argument
replaces the project's `net_settings.netclass_patterns` on every build
(order kept); without it, patterns already in the `.kicad_pro` are left
alone. The class must be a standard class or one already defined in the
`.kicad_pro`; patterns that match no net in the netlist print a warning.
`cs pcb sync` never changes the assignments.

### A design's own net classes

A design that needs more than the standard classes declares them in its
`build.py`, with `net_class` from `circuit_synth.project`:

```python
from circuit_synth.project import build_project, net_class

NET_CLASSES = [
    # 50 ohm single-ended: 0.18 on F.Cu / B.Cu, 0.11 on the inner signal layers
    net_class("GMSL_50R", track_width=0.18, layers={"inner": {"track_width": 0.11}}),
    # 85 ohm pair: 0.19 / 0.15 outer, 0.13 / 0.15 inner
    net_class("USB3_85R", diff_pair_width=0.19, diff_pair_gap=0.15, diff_pair_via_gap=0.3,
              layers={"inner": {"diff_pair_width": 0.13}}),
]

build_project(
    app(), DESIGN_DIR / "layouts", "default", parts_dirs=PARTS_DIRS,
    netclass_defs=NET_CLASSES,
    netclasses={"GMSL_50R": ["/gmsl_?/COAX_?"], "USB3_85R": ["UPHY_RX*", "UPHY_TX*"]},
)
```

`net_class(name, clearance=, track_width=, via_diameter=, via_drill=,
diff_pair_width=, diff_pair_gap=, diff_pair_via_gap=, priority=0,
layers=)` takes mm; whatever is not given is the `Default` class's value.
`diff_pair_via_gap` is the copper gap between the two vias of a pair's
layer change. `layers` overrides `track_width`, `diff_pair_width`,
`diff_pair_gap` and `clearance` per layer, keyed `"outer"` (F.Cu and
B.Cu), `"inner"`, or a copper layer name such as `"In7.Cu"`; a layer name
wins over outer/inner. Via sizes are not per layer (vias are through
vias). When a net matches the patterns of several classes, the lowest
`priority` wins, then the name, as in KiCad. A declared class with a
standard class's name replaces it for that design.

Where the declaration goes:

- `<build>.kicad_pro`: each class, next to the standard ones. `cs build`
  and `cs pcb sync` both stamp them and reset drifted values, so edit
  `build.py`, not Board Setup.
- `<build>.kicad_dru`: KiCad's classes hold one value per field, so the
  per-layer values become generated rules named `net class <Class>:
  <scope>` (track width, clearance) and `net class <Class>: <scope> pair`
  (pair width and gap), each carrying a "Generated from the design's
  netclass_defs" comment. Unlike every other rule in the file these follow
  the Python: they are rewritten when the declaration changes and removed
  when it no longer has per-layer values, and they sit directly below the
  `(version 1)` line so that any board or part rule after them wins. Do not
  edit them; a hand-written rule without the comment is never touched.
  The values are stamped as optimums (`opt`), the way KiCad treats a
  class's own values: pcbnew's interactive router picks them up, and DRC
  keeps enforcing only the fab minimums, so a neck-down at a fine-pitch pad
  is not an error. Where a layer's pair gap is tighter than the clearance,
  a third rule (`... pair gap`) lets the two traces of a pair sit that
  close on that layer.
- `<build>.board_setup.json`: the declaration itself (with the layer count
  and stack-up below), written by `cs build` for the pcbnew-side tools
  and removed again when a design declares nothing. Commit it with the
  other build outputs.

`cs pcb route` takes its widths, pair gaps and via sizes from these classes
(next section).

### Copper layers and stack-up

A new board gets 4 copper layers unless the design says otherwise:

```python
from circuit_synth.project import build_project, dielectric, stackup

PREPREG = dielectric("prepreg", 0.1194, "S1000-2M 2116", 4.29, 0.018)   # type, mm, material, er, loss tangent
CORE = dielectric("core", 0.2, "S1000-2M", 4.42, 0.018)

build_project(
    ...,
    stackup=stackup([PREPREG, CORE] * 4 + [PREPREG], mask=0.03),   # 9 dielectrics: 10 copper layers
)
```

- `copper_layers=N` alone sets the layer count; `stackup=` implies it (give
  one or the other; they must agree).
- `stackup(dielectrics, outer_copper=0.035, inner_copper=0.0152, mask=0.01,
  finish="ENIG", impedance_controlled=True)` lists the dielectric between
  each pair of neighbouring copper layers from F.Cu down to B.Cu.
- `cs pcb sync` applies both: a new board is created with the declared
  layer count, an existing board with fewer layers is grown to it (copper
  on In1/In2 stays where it is; a board with more layers is only reported,
  because removing layers deletes copper), and the board file's
  `(stackup ...)` block is kept equal to the declaration. pcbnew's Python
  API cannot set the stack-up, so sync writes the block into the saved
  file; pcbnew then carries it through every later load/save. Repeating
  the sync changes nothing.
- KiCad computes nothing from the stack-up. It documents the build for the
  fab; the trace geometry that goes with it is what the net classes
  declare. The board thickness in Board Setup is not derived from it.
  `cs pcb route` takes the height of a via from it when it adds up a net's
  length (Lengths, below).

## Routing as code: `cs pcb route`

Routing is hand-planned, not autorouted: `<project_dir>/routing.py` defines
`route(r)` and lists every trace as waypoints; `cs pcb route` turns that
into tracks, vias and zones in one board group (`routing`) that is deleted
and rebuilt on every run. Hand-placed copper and package-layout groups are
left alone. Check the result with `cs pcb drc` and `cs pcb render`.

```python
def route(r):
    r.zone("GND", ["In1.Cu", "In3.Cu"], [(40, 40), (260, 40), (260, 170), (40, 170)])
    r.route("CAN0_TX", "U3.1", (125.0, 70.2), "U4.2")
    r.route("/gmsl_a/COAX_A", "J13.1", (202.0, 158.6), "via:In7.Cu",
            (188.25, 131.75), "via:F.Cu", "C242.1")
    r.pair(("UPHY_RX1_P", "UPHY_RX1_N"), ("J22.A22", "J22.A23"),
           (140.15, 100.6), (140.15, 101.9), "via:In2.Cu",
           (140.15, 66.6), "via:F.Cu",
           (140.15, 65.21), (139.2, 64.26), "ds", ("U13.9", "U13.10"))
    r.stitch("GND", "C11.2", dx=0.9)
```

| Call | What it makes |
|---|---|
| `r.route(net, *items, layer="F.Cu", width=None, via=None, length=None)` | one trace through waypoints, joined with 45 degree doglegs (or straight, after `"direct"`) |
| `r.pair((p_net, n_net), *items, layer="F.Cu", width=None, gap=None, via=None, via_gap=None, p=None, skew=None, length=None)` | both traces of a differential pair along one centre-line; returns the lengths and skew |
| `r.track(net, points, layer="F.Cu", width=None)` | an exact polyline, no dogleg expansion |
| `r.via(net, at, size=None, drill=None)` | one via |
| `r.stitch(net, pad, dx, dy)` | pad, short stub, via: the usual plane connection |
| `r.zone(net, layers, points, ...)` / `r.keepout(layers, points, ...)` | a pour / a rule area |
| `r.match(name, nets, tolerance, length=None)` | a match group, checked at the end of the run (Length matching, below) |
| `r.pad_lengths({"REF.PAD": mm})` | length behind a pad (lead, package), added to its net's length |
| `r.at("REF.PAD", dx, dy)`, `r.pad("REF.PAD")`, `r.layers`, `r.length(net)`, `r.lengths()` | lookups |

Items of `route`:

- A waypoint: `"REF.PAD"` (the pad centre; the pad must be on the net;
  `REF.PAD#2` for a pin's second pad), `(x, y)` in board mm, or
  `r.at("REF.PAD", dx, dy)`.
- `"sd"` / `"ds"` before a waypoint: how the hop to it bends when the two
  points are not aligned. `"sd"` (the default) runs straight first and
  finishes on the diagonal, `"ds"` the other way round.
- `"direct"` before a waypoint: the hop to it is one segment, at whatever
  angle the two points make. Like `"sd"` and `"ds"` it holds for the hops
  that follow until another of the three is given. A segment off the 45
  degree angles that was not asked for this way (an `r.track` polyline)
  still gets its `note:` in the output.
- `"via:<layer>"`: drop a via at the current point and continue on that
  layer, e.g. `"via:In7.Cu"`. A bare `"via"` swaps F.Cu and B.Cu.
- A layer name on its own: continue on that layer without a via (to start
  on a through-hole pad's inner or back layer).
- `"meander:<left|right|both>:<amplitude mm>"` before a waypoint (and
  `"skew"` in a pair): the hop to it is where the tool lengthens the trace
  (Length matching, below).

Layers are the board's own enabled copper layers; any other name is a
routing error that lists the valid ones. Vias are through vias whatever two
layers they join (the fab's standard service), so an inner-layer hop leaves
a stub to the far side of the board.

Differential pairs (`r.pair`): the items are `(x, y)` waypoints of the
pair's centre-line and the same tokens. The two traces run `width + gap`
apart centre to centre, with mitred corners, so the gap holds round every
bend and the trace on the outside of a bend is the longer one.

- Any angle: after `"direct"` a hop of the centre-line is one segment at
  the angle its two waypoints make, and the corner at each end is mitred
  like a 45 degree one: both traces stay parallel at the pair's gap, they
  meet their neighbours in one point each, and the lengths the run prints
  are those of the copper. A turn of up to 135 degrees can be mitred; a
  sharper one is a routing error (`path turns 168.7 degrees at (30.0,
  10.0); a corner can be mitred up to 135 degrees`). `"zigzag"` before a
  waypoint lays the hop out off the board's axes (Zig-zag routing, below).
- Pads: a `(P pad, N pad)` tuple as the first and/or last item. The pair is
  coupled from the first centre-line waypoint to the last; each pad is
  joined to its trace's end of that section by a dogleg in the bend mode in
  effect (`"sd"`: straight out of the pad, then a diagonal onto the trace).
  Put the first waypoint where the pair should become coupled.
- Which side P runs on follows from its start pad. Pass `p="left"` or
  `p="right"` (of the direction of travel) when the route does not start
  at pads, or the pads are in line with it. A pair that would have to cross
  itself to reach its end pads is an error.
- Layer change: at `"via:<layer>"` the traces fan out on 45 degree
  diagonals to two vias side by side across the direction of travel, their
  copper `diff_pair_via_gap` apart, and fan back in on the new layer. The
  pair therefore has to leave its vias straight on or straight back, and
  needs a centre-line segment on each side of them. Mind the fab's
  hole-to-hole minimum when choosing the via gap (0.6/0.3 vias need 0.2 or
  more).
- Every run prints `P <mm>, N <mm>, skew <mm>, <n> via pair(s)` per pair
  (skew is P minus N; each is the net's length as defined under Lengths,
  below). A 45 degree bend costs 0.83 x (width + gap) of skew; opposite
  bends on the same layer cancel. Nothing is matched unless the routing
  file asks for it: see Length matching, below.

Widths, gaps and via sizes: a number passed in the call always wins.
Otherwise `route`, `track`, `stitch` and `via` use the Router-wide
`r.width` / `r.via_size` if set, else the net's class: `track_width` and
`via_diameter` / `via_drill`, and for pairs `diff_pair_width`,
`diff_pair_gap` and `diff_pair_via_gap`, each with the class's override for
the layer the segment is on. One call therefore follows the per-layer
impedance geometry through its layer changes, and the routing file names no
numbers. `r.width` and `r.via_size` start as 0.2 and (0.6, 0.3) for a design
that declares no net classes of its own, so routing files written before
net classes drove the Router produce the same copper as before, and as
`None` (every net takes its class's geometry, the standard classes
included) for a design with `netclass_defs`. Setting them in the routing
file overrides either way.

Lengths are in mm; there is no delay model, so a mm on an outer layer and a
mm on an inner one count the same. A net's length is the sum of:

- its track on every layer, over all copper on the board and not only the
  routing group;
- the height of each via between the outermost layers it joins on that net
  (the layers of the tracks that end on it, and of an SMD pad it sits in),
  middle of copper to middle of copper, from the design's declared
  stack-up. A through via from F.Cu to In2.Cu counts that height, not the
  board's thickness; a via that joins one layer only (a stitching via)
  counts nothing. A design that declares no stack-up gets no via heights,
  and the run prints `lengths are track + pad lengths; via heights are not
  counted (no stack-up declared)`;
- pad lengths: the lead or package length behind a pad, from
  `r.pad_lengths({"U1.A4": 1.82})` in the routing file or else from the
  pad-to-die length the pad carries on the board.

`cs pcb route <project_dir> <build> --lengths 'CSI0_*'` (repeatable; `'*'`
for every net) prints each matching net's length: total, via count, and
the share of each layer, of the via heights and of the pad lengths, with
the match group the net is in. `r.length(net)` and `r.lengths()` return
the same numbers inside a routing file, e.g. to check a link budget.

```
  lengths are track + via heights from the declared stack-up + pad lengths
  pairs (mm; skew = P - N):
    CSI0_D1_P / CSI0_D1_N: P 45.879, N 45.879, skew -0.000, 2 via pair(s)
  tuning (mm):
    CSI0_D1_P / CSI0_D1_N: skew +0.046 -> -0.000 (allowed 0.02): 1 bump(s) of 0.055 on CSI0_D1_N, In2.Cu (156.15, 98.15)->(181.6, 123.6)
  lengths (mm), 2 net(s):
    net           total  vias  per layer
    CSI0_D1_N    45.879     2  F.Cu 5.045, In2.Cu 40.115, vias 0.719
    CSI0_D1_P    45.879     2  F.Cu 5.310, In2.Cu 39.850, vias 0.719
```

### Length matching

Length matching is planned like the rest: the routing file names the
segment, the tool sizes what goes on it and prints what it did. A marker
between two waypoints names the hop from one to the other, which has to be
one straight segment (horizontal, vertical or 45 degrees, or a `"direct"`
hop at any angle) or a zig-zag (Zig-zag routing, below).

```python
def route(r):
    r.pad_lengths({"J1.1": 0.2, "J1.2": 0.5})          # pin lengths from the connector's data
    a = r.pair(("A_P", "A_N"), ("J1.1", "J1.2"), (11, 10), "skew", (19, 10), (21, 10), "via:B.Cu",
               (25, 10), (30, 15), (30, 20), "via:F.Cu", (30, 25), ("U1.1", "U1.2"), skew=0.02)
    r.pair(("B_P", "B_N"), ("J1.3", "J1.4"), (11, 30), (14, 30), "via:In2.Cu",
           "meander:left:1.5", (34, 30), "via:F.Cu", "skew", (39, 30), ("U1.3", "U1.4"),
           skew=0.02, length=a.length)
    r.route("CLK", "J1.5", (15, 40), "via:In4.Cu", "meander:1.0", (35, 40), "via:F.Cu", "U1.5", length=38.0)
    r.match("LANES", ["A_?", "B_?"], tolerance=0.05)
    r.match("CLOCK", "CLK", tolerance=0.01, length=38.0)
```

```
  tuning (mm):
    A_P / A_N: skew +0.230 -> +0.000 (allowed 0.02): 2 bump(s) of 0.139 on A_N, F.Cu (11.0, 10.0)->(19.0, 10.0)
    B_P / B_N: skew -0.250 -> +0.000 (allowed 0.02): 3 bump(s) of 0.101 on B_P, F.Cu (34.0, 30.0)->(39.0, 30.0)
    B_P / B_N: length 31.547 -> 35.799: 2 meander(s) of 1.348 (left), In2.Cu (14.0, 30.0)->(34.0, 30.0)
    CLK: length 31.419 -> 38.000: 4 meander(s) of 0.917 (both), In4.Cu (15.0, 40.0)->(35.0, 40.0)
  match groups (mm; error = length - target):
    LANES: 4 net(s), target 35.799 (the longest), tolerance 0.05: ok
      A_N    35.799   -0.000  F.Cu 17.545, B.Cu 16.046, vias 1.708, pads 0.500
      A_P    35.799   -0.000  F.Cu 17.315, B.Cu 16.576, vias 1.708, pads 0.200
      B_N    35.799   -0.000  F.Cu 10.315, In2.Cu 24.515, vias 0.719, pads 0.250
      B_P    35.799   +0.000  F.Cu 10.565, In2.Cu 24.515, vias 0.719
    CLOCK: 1 net(s), target 38.000, tolerance 0.01: ok
      CLK    38.000   +0.000  F.Cu 10.000, In4.Cu 26.581, vias 1.419
```

- Skew inside a pair: `"skew"` on a hop, with `skew=<mm>` in the call. When
  P and N differ by more than that, the shorter trace gets bumps on that
  hop that take the mismatch out (to 0.001mm, not just to the limit). A
  bump leaves on a 45 degree diagonal away from the other trace, runs 3 x
  the trace width and comes back. It is at most the pair's gap high, so the
  gap at most doubles there; `"skew:<mm>"` sets another limit. Bumps are
  3 x the trace width apart; `r.skew_spacing` (default 1) multiplies that.
  With several `"skew"` hops each takes out the
  mismatch built up by the end of its segment (the start pads' lengths
  included) and the last one the rest, so the bumps can sit next to the
  bends or pins that cause the mismatch. A pair that is within `skew`
  already gets none (`nothing to add`).
- Lengthening to a target: `"meander:<left|right|both>:<amplitude mm>"`
  on a hop (`"meander:<mm>"` is `both`), with `length=<mm>` in the call.
  An accordion on that hop, to the left or right of the direction of
  travel or swinging both ways, brings the net to that length: the fewest
  meanders that reach it, all the same height, at most `amplitude` from
  the segment, corners cut at 45 degrees. For a pair the amplitude is that
  of its centre-line, both traces meander together and keep their gap, and
  the target is the mean of the two nets after the skew bumps. Several
  `"meander"` hops fill up in order. `length=a.length` (what `r.pair`
  returned) or `length=r.length(net)` lengthens one net to another.
- Leg spacing: neighbouring legs of a meander keep `r.meander_spacing`
  times the trace width of clear space between them (edge to edge); for a
  pair, that many times its gap between the facing traces of two legs. The
  default is 3: 3 x width for a single trace, 3 x gap for a pair. Width
  and gap are the ones the segment is routed with (the net class's for its
  layer unless the call gives them). Set `r.meander_spacing` in the routing
  file for another multiple.
- Match groups: `r.match(name, nets, tolerance, length=None)`. `nets` is a
  pattern (`"CSI0_D?_?"`) or a list of patterns; a tuple of net names in
  the list is one member whose nets add up (a link through a series
  capacitor: `("TX_P", "TX_C_P")`). Every member has to be within
  `tolerance` of the longest member, or of `length` when given. A group
  only checks; put a `"meander"` on the members that have to grow. The
  groups are measured on the finished board at the end of the run.
- Exit status: a group out of tolerance (or with a member that has no
  copper), and a tuned net that copper added later in the file put off its
  target, are printed as `length error: ...` after the board is saved, and
  the command exits 1. What cannot be built is a routing error and nothing
  is written: a segment too short for the bumps or meanders it needs, a
  net already longer than its `length`, a marker without its `skew=` /
  `length=`, or a `skew=` / `length=` that is not met and has no marker to
  meet it on.
- The tool does not look for room: an amplitude that runs the meander into
  other copper shows up in `cs pcb drc`, as for any other trace.

### Zig-zag routing: `"zigzag"`

The glass cloth of the laminate lies along the board's x and y axes. A
trace routed along an axis can stay over one glass bundle for its whole
length while its partner stays over the resin beside it; the two then see
different dielectric constants and the pair picks up skew that length
matching does not remove. NVIDIA's Jetson design guides ask for zig-zag
routing against it. Jetson AGX Orin Series Design Guide (DG-10653-001
v1.7), Table 7-19, PCIe routing requirements up to Gen4, "Fiber-weave
effect (Only required for GEN4)": "Use zig-zag route instead of straight to
minimize skew, this is a mandatory for PCIe gen4 design". The Orin NX and
Orin Nano guide (DG-10931-001 v1.5) has the same row in its PCIe table.
Neither PCIe table gives an angle. The angle is in the AGX Orin guide's
MGBE routing requirements, Table 7-25, "Fiber-weave compensation":
"Zig-zag should be used instead of straight routing. The angle (α) of the
zig-zag routing should be higher than or equal to 10 degrees." This tool
takes those 10 degrees as the least angle of any zig-zag.

`"zigzag"` before a waypoint of an `r.pair` lays the hop to that waypoint
out as a zig-zag:

```python
def route(r):
    a = r.pair(("A_P", "A_N"), ("J1.1", "J1.2"), (11, 10), (12, 10), "zigzag:0.3", (23, 10), (24, 10),
               "via:In2.Cu", (25, 10), "zigzag", (55, 10), (56, 10), "via:F.Cu", (57, 10),
               "zigzag:0.3", (68, 10), (69, 10), ("U1.1", "U1.2"), skew=0.02)
    r.pair(("B_P", "B_N"), ("J1.3", "J1.4"), (11, 20), (13, 20), "via:B.Cu", (15, 20),
           "zigzag:right:0.5:6", "meander:left:0.8", (63, 20), (65, 20), "via:F.Cu", (67, 20), (69, 20),
           ("U1.3", "U1.4"), skew=0.02, length=a.length + 3.0)
```

```
  pairs (mm; skew = P - N):
    A_P / A_N: P 62.459, N 62.459, skew -0.000, 2 via pair(s)
    B_P / B_N: P 65.459, N 65.459, skew -0.000, 2 via pair(s)
  zig-zag (mm):
    A_P / A_N: F.Cu (12.0, 10.0)->(23.0, 10.0): 2 period(s) of 5.500, 0.292 either side, legs 12 degrees off the axis
    A_P / A_N: In2.Cu (25.0, 10.0)->(55.0, 10.0): 4 period(s) of 7.500, 0.399 either side, legs 12 degrees off the axis
    A_P / A_N: F.Cu (57.0, 10.0)->(68.0, 10.0): 2 period(s) of 5.500, 0.292 either side, legs 12 degrees off the axis
    B_P / B_N: B.Cu (15.0, 20.0)->(63.0, 20.0): 8 period(s) of 6.000, 0.319 either side, legs 12 degrees off the axis
  tuning (mm):
    A_P / A_N: skew -0.000 -> -0.000 (allowed 0.02): nothing to add
    B_P / B_N: skew +0.000 -> -0.000 (allowed 0.02): nothing to add
    B_P / B_N: length 63.335 -> 65.459: 1 meander(s) of 0.800 (left), B.Cu (16.5, 20.319)->(19.5, 19.681); 1 meander(s) of 0.800 (left), B.Cu (19.5, 19.681)->(22.5, 20.319); 1 meander(s) of 0.258 (left), B.Cu (22.5, 20.319)->(25.5, 19.681)
```

- The legs run at `r.zigzag_angle` degrees (default 12) to the board axis
  the hop is nearest to, one way and then the other, so every leg is that
  far off one axis and further off the other. Below 10 degrees is a
  routing error (`r.zigzag_angle is 8; a zig-zag leg has to be 10 degrees
  or more off the board's axes`); the most is 45.
- The zig-zag starts exactly on the hop's first waypoint and ends exactly
  on its second, with half a leg at each end and whole legs in between,
  and swings the same distance to either side of the straight line between
  the two. A hop that is not along an axis gets legs of two lengths, still
  at the angle to the axis; a hop that is the angle or more off both axes
  already is laid as one segment (`one segment, 14.0 degrees off the axes
  as it is`).
- `"zigzag:<half-width mm>"` is how far the pair's centre-line may move
  from that line (default `r.zigzag_half_width`, 0.5); the copper of the
  outer trace reaches about half the pair's pitch and half a trace width
  further. The guide gives the angle and no swing. Each trace crosses the
  weave by twice the half-width, so a swing well under the pitch of the
  laminate's glass bundles averages little whatever its angle, and
  `cs pcb weave` measures the angle only: take the half-width from the
  laminate where the room allows.
  `"zigzag:<half-width mm>:<period mm>"` also gives the longest
  period, one swing each way, measured along the axis (default
  `r.zigzag_period`, `None`: as long as the half-width allows, which is
  4 x half-width / tan(angle), 9.4mm for 0.5mm at 12 degrees). The hop
  gets the fewest whole periods that keep within both, all the same
  length; the run prints the count, the period and the swing.
- `"zigzag:left"` / `"zigzag:right"` (also before the numbers:
  `"zigzag:right:0.5:6"`) is the side of travel the first half leg goes
  to; left is the default. Pairs routed side by side run leg beside leg
  when their zig-zag hops start and end at the same place along the axis
  and take the same numbers. Measured square to the legs they are then
  cos(angle) times as far apart as their centre-lines are across the axis:
  2.2% closer at 12 degrees.
- P and N: the corners are mitred like any other bend of a pair, so the
  two traces are parallel at the pair's gap on every leg and through every
  corner, and nothing crosses. A zig-zag has as many corners one way as
  the other; with track in line with the hop before and after it, it adds
  no skew. Along an axis both traces are 1 / cos(angle) times as long as
  the hop: 2.2% more at 12 degrees. The lengths printed are those of the
  copper.
- Pads and vias: the pair joins its pads and its vias from a cut square
  across it, so a zig-zag has to start and end a waypoint away from them,
  with a little straight track in between (1mm in the example: the runs
  of 0.7mm that `cs pcb weave` lists for pair A below, and track inside
  the breakout at the pads). One that does not is a routing error:
  `A_P/A_N: 'zigzag' hop (12.0, 10.0)->(69.0, 10.0) ends at the pair's
  pads; add a waypoint so that a little straight track lies between them
  and the zig-zag`. A `"direct"` hop next to the pads is accepted: the
  traces then leave for the pads from a cut square to that hop, and where
  the pads' stubs are not in line with it the gap is narrower at that
  point, by up to (1 - cos(the angle between them)) x the pair's pitch.
- Layers: a zig-zag is laid out the same on any copper layer, with the
  width and gap of the pair's class for that layer, and each layer's hop
  takes its own marker.
- Length and skew tuning: put the `"skew"` or `"meander:..."` marker next
  to the `"zigzag"` one (either order) and the tuning goes on the whole
  legs of the zig-zag. Meanders fill the legs from the first one on, as
  several `"meander"` hops would. Skew bumps go on leg after leg, each
  taking as many as it holds; when all the legs together cannot hold what
  is needed, that is a routing error which says how much they do hold.
  The report names each leg by its own two ends.

Tuning sections and the angle: skew bumps and meanders are built on the
segment they sit on, so they follow its angle and are not turned back onto
the board's axes. The top of a bump is parallel to the segment and its
diagonals are 45 degrees to it; the legs of a meander are square to it and
its corner cuts 45 degrees to it. On a zig-zag leg at 12 degrees that is
track 12 and 33 degrees off the axes, none of it within 10 degrees of one.
(The 45 degree parts come within 10 degrees of an axis on a segment that
is itself more than 35 degrees off the axes.) On a hop along an axis the
tuning is orthogonal and 45 degree track as before, part of it along the
axes. `cs pcb weave` measures all of it like any other track.

The AGX Orin guide has two sets of serpentine rules. Both name their
dimensions in a figure that is a picture, so how they map onto the tuning
sections is this tool's reading and not the guide's wording.

Table 7-25 (MGBE, beside the 10 degree angle) asks for `L1 >= 3 x W2`,
`L2 >= 1.5 x L1`, `Sx <= 2 x S`. Read as W2 the trace width, L1 the length
of a bump, L2 the straight trace between two bumps, S the pair's gap and
Sx the gap where a bump is:

| Rule | Skew bumps of `"skew"` | |
|---|---|---|
| `L1 >= 3 x W2` | the top of a bump is 3 x the trace width | met |
| `L2 >= 1.5 x L1` | `r.skew_spacing` x 3 x the trace width between two bumps; the default is 1 | met with `r.skew_spacing = 1.5`, not by default |
| `Sx <= 2 x S` | a bump is at most the pair's gap high, so the gap at most doubles | met, unless `"skew:<mm>"` gives a higher bump |

If L1 is the whole bump with its two diagonals, `L2 >= 1.5 x L1` needs
`r.skew_spacing = 1.5 x (1 + 2 x bump height / (3 x trace width))`; the
run prints the height.

Table 7-19 (PCIe) refers to the USB 3.2 serpentine rules instead: a bend
angle of 135 degrees or more, "A spacing" 4 x the trace width or more,
"B, C length" 1.5 x or more, "jog width" 3 x or more. Every corner of a
skew bump and of a meander turns by 45 degrees, which is a 135 degree
bend, and a corner between two zig-zag legs at 12 degrees is a 156 degree
one. A, B, C and the jog width are not matched to the tuning sections
here. What a skew bump measures: its top 3 x the trace width, each
diagonal 1.41 x its height (the height is at most the pair's gap), and
`r.skew_spacing` x 3 x the trace width of plain trace to the next bump.

The same USB 3.2 rules say not to do skew compensation in the breakout
region: name a hop after the breakout for `"skew"`. `"meander"` on a pair
moves both traces together at the pair's gap and is not what either set
of rules describes.

### Fibre-weave check: `cs pcb weave`

```bash
cs pcb weave <project_dir> <build>                              # every routed differential pair
cs pcb weave <project_dir> <build> --net 'PEX_*' --class DIFF_85R
cs pcb weave <project_dir> <build> --max-run 3 --exclude 180,76,206,90 --json weave.json
```

Measures on the finished board, whatever made its copper, how much of each
net runs along the board's axes. The board of the example above with a
third pair routed straight:

```
[default] fibre weave: 6 net(s); track less than 10 degrees off the board's x or y axis is on the weave
  limits (mm): longest run 5, on-weave 10; not counted: within 6.5 of the net's own pads (breakout), 0 excluded box(es)
  net  class        total  on-weave  breakout  excluded  longest run
  A_N  DIFF_90R    61.740     2.785     3.820     0.000  0.727 F.Cu (56.290, 10.160)->(57.017, 10.160)
  A_P  DIFF_90R    61.740     2.785     3.820     0.000  0.727 F.Cu (22.983, 9.840)->(23.710, 9.840)
  B_N  DIFF_90R    63.751     0.517    10.143     0.000  0.517 B.Cu (62.983, 20.160)->(63.501, 20.160)
  B_P  DIFF_90R    63.751     0.484    10.176     0.000  0.484 B.Cu (63.017, 19.840)->(63.501, 19.840)
  D_N  DIFF_90R    60.075    47.001    12.819     0.000  47.001 F.Cu (16.499, 40.160)->(63.501, 40.160)  <- FAIL (run, total)
  D_P  DIFF_90R    60.075    47.001    12.819     0.000  47.001 F.Cu (16.499, 39.840)->(63.501, 39.840)  <- FAIL (run, total)
weave error: D_N: longest run 47.001mm is over 5mm; 47.001mm on the weave is over 10mm
weave error: D_P: longest run 47.001mm is over 5mm; 47.001mm on the weave is over 10mm
  4 of 6 net(s) pass
```

- Which nets: without `--net` / `--class`, every differential pair on the
  board that has copper on both nets (named `..._P` / `..._N` or `...+` /
  `...-`). `--net PATTERN` (repeatable, `*` and `?`; a net inside a sheet
  also matches without its leading `/`) and `--class NAME` (repeatable,
  `*` and `?`) pick nets by name and by net class; a net that matches any
  of them is checked, pair or not. The two nets of a pair are listed
  together and each has its own verdict.
- `total`: the net's track on all layers, in mm. Via heights and pad
  lengths are not track and are not in it.
- `on-weave`: the track that runs less than `--angle` degrees (default 10,
  the design guides' angle) off the x or the y axis, outside the breakout
  and excluded regions. A leg laid out at exactly the angle counts as off
  the weave.
- `longest run`: the most on-weave track joined end to end on one layer
  along one axis, with its layer and two ends. Corners between an x run
  and a y run, a via, and any stretch off the weave end a run.
- `breakout`: on-weave track within `--breakout` mm (default 6.5,
  straight-line distance) of one of the net's own pads. A pair leaves a
  pin field, a connector or its coupling capacitors square to them; that
  track is listed in this column and not counted. The default is the
  breakout region of the guide's PCIe table (41.9 ps at its 6.4 ps/mm).
  `--breakout 0` counts everything.
- `excluded`: on-weave track inside an `--exclude x0,y0,x1,y1` box (board
  mm, repeatable): a stretch the designer accepts as it is, such as a
  tuning section on a hop along an axis. Listed in this column and not
  counted. Where a box and a pad's surroundings overlap, the track is
  breakout.
- Tuning sections are measured like any other track. On the legs of a
  zig-zag none of their copper is within 10 degrees of an axis (see
  Zig-zag routing, above), so they add nothing and need no option. On a
  hop along an axis their parts along the axes are on the weave and are
  counted, unless a box excludes them.
- Verdict: a net fails when its longest run is over `--max-run` (default
  5mm) or its on-weave track over `--max-total` (default 10mm). The design
  guide gives the angle and no length under which straight routing is
  acceptable, so these two limits are this tool's defaults; set the
  design's own. A pair that is zig-zagged from the end of its breakout to
  the other, with a short straight stub at each via pair, passes.
- Arcs are measured as chords of 2 degrees.
- `--json PATH` also writes the limits and, per net, the figures above
  with every run (`layer`, `axis`, `length`, `start`, `end`) and `failed`
  (`run`, `total`).
- Exit status: 1 when a net fails, or when `--net` / `--class` match no
  routed net; 2 for an option that cannot be read; 0 otherwise, also when
  nothing was asked for and the board has no routed pair.

## Fabrication and assembly package: `cs pcb fab`

```bash
cs pcb fab <project_dir> <build>                       # write <project_dir>/fab/
cs pcb fab <project_dir> <build> --package <out_dir>   # ... and the two archives to hand out
cs pcb fab <project_dir> <build> --zip <file.zip>      # ... and all of fab/ in one archive
```

The command runs `cs bom export` first, then the preflight (DRC errors,
unconnected items and copper gaps below the fab's minimum abort; paste,
fiducial and missing-MPN findings are warnings), then writes
`<project_dir>/fab/`:

| File | Content |
| --- | --- |
| `gerbers/<build>-<layer>.g*` | X2 gerbers: every copper layer, mask, paste, silkscreen, outline. Silkscreen is clipped by the solder mask openings (`--subtract-soldermask`). |
| `gerbers/<build>-PTH.drl`, `<build>-NPTH.drl` | Excellon drill files, plated and non-plated holes apart. |
| `gerbers/<build>-PTH-drl_map.gbr`, `<build>-NPTH-drl_map.gbr` | Drill maps, one per drill file. |
| `gerbers/<build>-job.gbrjob` | Gerber job file (stackup, list of gerbers). |
| `<build>-pos.csv` | Position file: populated footprints, both sides. |
| `<build>.xml` | IPC-2581 revision C. |
| `<build>.bom.csv` | The BOM CSV of `cs bom export`. |
| `<build>-dnp.csv` | The do-not-populate parts, when there are any. |
| `<build>.assembly.pdf`, `assembly/` | The designer's documents for the assembler (see below), when the layout directory has them. |
| `README.txt` | Units, origin and axes of the coordinates; what each file is; hole counts per drill file. |
| `<build>.kicad_pcb`, `.kicad_pro`, `.kicad_dru` | The ECAD source, unchanged. |

- **Coordinates.** Gerbers, drill files, drill maps and the position file
  are in mm from the lower-left corner of the board outline (the box around
  the centre lines of everything on `Edge.Cuts`), X to the right and Y up,
  seen from the top; bottom-side parts are not mirrored. So every
  coordinate on the board is between 0 and the board's width or height.
  kicad-cli takes this origin from the board file's drill/place origin, so
  the exports run on a copy of the board in a temporary directory with that
  origin set. The board in the layout directory is only read; an origin set
  there by hand is not used. The IPC-2581 keeps KiCad's page coordinates
  (`X_ipc = X + left`, `Y_ipc = Y - bottom`, both printed in `README.txt`).
- **IPC-2581.** kicad-cli's file is rewritten in three respects; every
  other line of it stays as kicad-cli wrote it:
  - KiCad 9 keeps one list of names for layers, pins, components and nets
    and appends `_1` to a name that is taken, so `C1` becomes `C1_1` on a
    board that also has a part with a pin `C1`. Each component gets the
    board's designator back, in every place the file names it (`Component`,
    the BOM's `RefDes`, every `componentRef`). A name is only changed when
    exactly one component can be meant; a designator the file still lacks
    afterwards (two footprints with one designator) is a warning. Pin
    numbers are left as kicad-cli wrote them.
  - The BOM characteristics keep `Value`, `Manufacturer`, `Partnumber`,
    `MPN`, `DigiKey`, `Mouser` and `LCSC` (`BOM_CHARACTERISTICS` in
    `fab_export.py`). Every other footprint property is dropped: library
    metadata (`Author`, `License`, `KiLib_Generator`, `checksum`), the
    part's `address`, and the `LCSC Part` number an imported footprint
    carries for the part its geometry was drawn from.
  - `quantity` of a BOM item counts its populated references, as the BOM
    CSV does. kicad-cli marks a reference `populate="false"` when the
    footprint is do-not-populate or excluded from the BOM (fiducials, test
    points, mounting holes); those references stay listed, and an item
    that has no other reference gets quantity 0.
- **Documents for the assembler.** Two places in the layout directory are
  picked up, nothing else: the file `<build>.assembly.pdf` (the assembly
  drawing) and every file under `assembly/` (any depth; names starting
  with a dot are skipped). They are copied into `fab/` on each run, and
  what an earlier run copied is removed first.
- **Earlier output.** Files in `fab/gerbers/` that an earlier run wrote for
  the build are removed before the export, so the single `<build>.drl` of
  earlier versions, or a layer the board no longer has, does not ship
  beside the new files. Other files in `fab/gerbers/` are left alone and
  are packed with the rest.

`--package <out_dir>` writes the two archives to send out. The directory is
created when missing and has to be outside `fab/`, which `--zip` packs as a
whole:

| Archive | Content |
| --- | --- |
| `<name>_fab.zip` | Everything in `fab/gerbers/` (gerbers, both drill files, drill maps, job file) and `README.txt`, at the top level of the archive. |
| `<name>_assembly.zip` | `<build>.xml`, `<build>.bom.csv`, `<build>-pos.csv`, `<build>-dnp.csv`, `README.txt`, `<build>.assembly.pdf`, `assembly/`. |

`<name>` comes from the board's title block: title, revision and date,
joined with `_`, each reduced to letters, digits and `. _ + -` (anything
else becomes `-`). A board titled `Thor Carrier`, revision `v0.1.0`, dated
`2026-11-30` gives `Thor-Carrier_v0.1.0_2026-11-30_fab.zip`. Without a
title the build name stands in (`default_fab.zip`). The title block is only
read; set it in KiCad's page settings or from the design's own scripts.

`--zip <file.zip>` is unchanged: all of `fab/`, ECAD source included, under
a `fab/` folder in one archive. Neither of the `--package` archives carries
the ECAD source.

## Parts and sourcing

```bash
cs parts search "<query>" [--in-stock]           # DigiKey + Mouser keyword search
cs parts detail <MPN>                            # full distributor parameters
cs parts import <LCSC_ID> --out <parts_root>     # one-command part onboarding (below)
cs parts datasheet <MPN> --out <part_dir>        # download the datasheet PDF
cs parts min-symbol ...                          # generate minimal KiCad symbols
cs bom export <project_dir> <build>              # BOM CSV from the build's circuit JSON
cs bom verify [<project_dir> <build>] [--only MPN] [--low-stock BOARDS]
cs docs snapshot <url> <out.md>                  # HTML -> markdown snapshot
```

`cs bom export` writes `<build>.bom.csv`, one row per part number, with the
columns `Refs, Qty, Value, Package, Manufacturer, MPN, DigiKey, Mouser,
LCSC`. The three distributor columns come from the part's `DigiKey`,
`Mouser` and `LCSC` fields and are empty where a part has none. Parts
without an MPN and do-not-populate parts are left out. Read the file by
column name: `Mouser` was added between `DigiKey` and `LCSC`.

`cs bom verify` also checks stock on the distributor numbers the BOM records
and prints it per part (`DigiKey 4,513,879 / Mouser 2,046,812`). A part
fails when its DigiKey listing (the primary source) has no stock, or when no
recorded listing has any. A backup listing (Mouser) at 0, or any listing
holding fewer than `--low-stock` boards' worth (default 100 x the part's
per-board quantity), is a warning. Lookup errors are warnings, never out of
stock.

Credentials live in `~/.circuit_synth/credentials` (dotenv format):

```
DIGIKEY_CLIENT_ID=...       # https://developer.digikey.com
DIGIKEY_CLIENT_SECRET=...
MOUSER_API_KEY=...          # https://www.mouser.com/api-hub
```

Missing credentials degrade gracefully (the affected distributor is skipped
with a warning). Never commit credentials to a repo.

## CircuitHub (fab + assembly through its API)

```bash
cs circuithub login                                   # browser sign-in (OAuth + PKCE)
cs circuithub workspaces
cs circuithub upload <project_dir> <build> --workspace <slug> \
    --export-classification NotExportControlled       # first upload; recorded after
cs circuithub status  <project_dir> <build>           # import, board, unresolved BOM lines
cs circuithub resolve <project_dir> <build> [--dry-run]
cs circuithub board   <project_dir> <build>           # re-apply circuithub.json "board"
cs circuithub quote   <project_dir> <build> --qty 5 --qty 10 [--csv out.csv]
cs circuithub order   <project_dir> <build> --offer <id> [--shipping <id>]  # preview only
cs circuithub order   ... --confirm-total <TOTAL> [--po <PO>]               # places it
cs circuithub orders  <project_dir>                    # status, tracking
cs circuithub addresses --workspace <slug>
```

`upload` sends the fab package `cs pcb fab` wrote (refused when
`fab/<build>.kicad_pcb` differs from the board, i.e. the package is
stale): `fab/<build>.xml` (IPC-2581; `--source kicad` sends the
`.kicad_pro`/`.kicad_pcb`/`.kicad_sch` sources instead) plus a BOM CSV in
CircuitHub's column names (`Reference Designators`, `Manufacturer Part
Number`, `Supplier Part Number`, `DNP`, ...). DNP parts and footprints with
no MPN (fiducials, mounting holes, logos) go in as `DNP` lines; after the
import their placements are checked and set not-fitted through the API.
The board settings in `<project_dir>/circuithub.json` (`"board"`, PATCH
field names from CircuitHub's board guide; `{"surfaceFinish": "ENIG"}` by
default) are applied to every new revision.

`<project_dir>/circuithub.json` records the workspace, project id, export
classification and every uploaded revision with the board's SHA-256;
commit it, so the next upload becomes a revision of the same project and
`quote` warns when the board changed after the upload. The export
classification is the design owner's call (CircuitHub refuses ITAR); a
revision must keep its project's.

`resolve` chooses a CircuitHub part for an unresolved BOM line only on an
exact MPN match from the same manufacturer; the rest are listed to pick
by hand. `quote` prints each offer (service, dispatch date, origin,
manufacturing total, per-board price, discounts), blockers by designator,
design feedback, and the offer's checkout link. Quotes expire after an
hour or at the day's order cutoff.

`order` needs a Full access sign-in (`cs circuithub login --full`) and a
shipping address and payment method saved in the CircuitHub workspace
(cards are added on circuithub.com; the API cannot take card numbers).
Without `--confirm-total` it only previews: offer, address, shipping
option, payment method, shipping, tax and total; nothing is created or
charged. With `--confirm-total <TOTAL>` matching the preview exactly, it
submits once with that expected total and the offer's ship date, and
records the order in `circuithub.json`. A submit is never retried: order
submissions are not idempotent, so after a timeout or 5xx the order may
exist; check `cs circuithub orders` before trying again. The checkout link
stays the browser alternative.

The default sign-in asks for Engineering (`read design issues`): upload,
BOM, board, quote. `login --full` asks for every scope, which is what the
sign-in page needs to offer Full access (ordering, billing). Sign-in
tokens live in `~/.circuit_synth/circuithub.json` (mode 0600).
Access tokens last an hour and refresh tokens rotate, so refreshes are
serialised with a lock file. On a headless machine, open the printed URL
anywhere, then copy the `127.0.0.1` URL the browser lands on (the page
may not load) into `cs circuithub login --finish '<url>'`, or forward the
port (`ssh -L 8765:127.0.0.1:8765`). `CIRCUITHUB_TOKEN` overrides the
stored sign-in.

## Standard library and part conventions

- `circuit_synth/library/footprints/` ships generic passives (`R0603`,
  `C0603`, `C0805`, `C1206`, `L0603`, `LED0603`) and generic IC packages
  (`Standard_Packages`: SOT-23-3/5/8, SOT-563, SOD-323, SOIC-8, 3.2x2.5
  crystal), each with co-located `.step`/`.wrl` models. Reference them as
  `<Lib>:<Footprint>` (e.g. `Standard_Packages:SOT-23-5_L3.0-W1.7-P0.95-LS2.8-BR`);
  `build_project` adds the lib-table entries automatically.
- Unique parts live in a design repo part dir with everything co-located:
  `parts/<Part>/{*.kicad_sym, *.kicad_mod, *.step, *.wrl, <MPN>.pdf}`.
  Footprint `(model ...)` entries are bare filenames; `cs pcb sync`
  normalizes them. Every IC part dir carries its datasheet PDF.

## Adding a new part

After vetting the part with `cs parts search`/`detail` (spec, stock, price),
find its LCSC id on lcsc.com and run:

```bash
cs parts import C165948 --out packages/<pkg>/parts
```

This fetches the EasyEDA CAD data and writes a complete part directory to
the conventions above: `<Manufacturer>_<MPN>/` with the symbol lib
(`<MPN>.kicad_sym`, footprint lib nickname = directory name), the footprint
with its `.step`/`.wrl` models referenced by bare filename, and the
datasheet PDF. When the package already exists in the bundled standard
libraries the symbol references it (e.g. `Standard_Packages:SOT-23-5_...`)
and no local footprint is written. The command prints a ready-to-paste
`Component(...)` snippet for `parts.py`. Use `--name` to override the
directory name (e.g. when the manufacturer string is non-ASCII) and
`--overwrite` to refresh an existing part.
