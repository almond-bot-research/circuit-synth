"""Generate the fabrication and assembly package from a board (cs pcb fab).

Writes <layout_dir>/fab/ in the layout the assembly house asks for
(see the design repo's AGENTS.md):

- gerbers/: X2 gerbers for every copper layer plus mask, paste,
  silkscreen, and edge cuts; the Excellon drill files, plated holes
  (<build>-PTH.drl) and non-plated holes (<build>-NPTH.drl) apart, with a
  gerber map of each; the gerber job file. Silkscreen is clipped by the
  solder mask openings.
- <build>-pos.csv: placement for every populated footprint, fiducials
  and THT parts included
- <build>.xml: IPC-2581 with Manufacturer/MPN/DigiKey BOM columns read
  off the footprint fields (stamped by `cs pcb sync` from parts.py),
  cleaned for the assembler by clean_ipc2581: the board's designators,
  sourcing data only, quantities of populated parts
- <build>.bom.csv: copied from the layout dir (`cs bom export` runs it)
- <build>-dnp.csv: the do-not-populate parts, when there are any
- <build>.assembly.pdf and assembly/: the designer's own documents for the
  assembler, copied from the layout dir when it has them
- README.txt: units, origin and axes of the coordinates, and what each
  file is
- <build>.kicad_pcb/.kicad_pro/.kicad_dru: the ECAD source, listed as
  "optional but helpful" on the assembler's constraints page

Do-not-populate parts (`DNP=True` in Python, pcbnew's DNP attribute on
the board) keep their copper, mask and silkscreen but are left out of the
position file and the BOM CSV, and carry KiCad's DNP flag in the
IPC-2581. The DNP list spells that out for the assembler.

Coordinates: gerbers, drill files, drill maps and the position file are
in mm from the lower-left corner of the board outline, X to the right and
Y up. kicad-cli takes that origin from the board file, so the exports run
on a copy of the board in a temporary directory with the drill/place
origin set to that corner; the board in the layout dir is only read.

`--zip PATH` archives all of fab/. `--package DIR` writes two archives,
<name>_fab.zip for the board fab (what is in gerbers/, README.txt, and the
layout directory's ORDER.md when there is one, since an order sheet's
remarks can point to tables in it) and <name>_assembly.zip for the
assembler (IPC-2581, BOM, position file, DNP list, the designer's
documents, README.txt, plus the gerbers under gerbers/ and the KiCad
board, project and rules under ecad/: assemblers ask for X2 gerbers of all
layers to judge copper mass and set the reflow profile). <name> is the
board's title, revision and date from its title block, or the build name
when the title block is empty.

Preflight gates the export: DRC errors or unconnected items abort, and
so does copper spacing below the fab's gerber-measured minimum
(fab_rules.MIN_COPPER_SPACING_MM). That check is net-blind - it merges
each copper layer's tracks, pads, vias, and zone fills into islands the
way the fab sees the gerbers, then measures gaps between islands -
because KiCad's own clearance engine skips same-net pairs, which is
exactly where sub-3.5mil slivers (parallel same-net tracks, tight via
stitching) hide. The assembler's paste conventions are also checked (no
paste apertures on pure-THT parts, paste on the THT pads of mixed
SMT+THT parts) along with fiducial count and MPN coverage. Those report
as warnings so a deliberate exception doesn't block an order.
"""

from __future__ import annotations

import csv
import io
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
import time
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter
from pathlib import Path
from typing import Iterable

import pcbnew

from fab_rules import MIN_COPPER_SPACING_MM  # noqa: E402
from kicadpcb import find_kicad_cli  # noqa: E402


def _segment_distance(a1, a2, b1, b2) -> float:
    def point_to_segment(p, s1, s2) -> float:
        vx, vy = s2[0] - s1[0], s2[1] - s1[1]
        wx, wy = p[0] - s1[0], p[1] - s1[1]
        length_sq = vx * vx + vy * vy
        t = 0.0 if length_sq == 0 else max(0.0, min(1.0, (wx * vx + wy * vy) / length_sq))
        dx, dy = p[0] - (s1[0] + t * vx), p[1] - (s1[1] + t * vy)
        return (dx * dx + dy * dy) ** 0.5

    return min(
        point_to_segment(a1, b1, b2),
        point_to_segment(a2, b1, b2),
        point_to_segment(b1, a1, a2),
        point_to_segment(b2, a1, a2),
    )


# Cell size of the grid that check_copper_spacing looks boundary segments up
# in. A lookup reads the cells within the search distance (0.1mm) of one
# segment, so a cell a little larger than that keeps it to a handful of
# cells without filling each cell with segments that are too far away.
_GRID_MM = 0.25


def _grid_cells(a, b, pad: float):
    """Grid cells within `pad` mm of the segment a-b (never too few).

    A segment longer than a cell is walked in cell-long steps and gets the
    cells around each step, so a long diagonal does not claim every cell of
    its bounding box."""
    floor = math.floor
    steps = int(max(abs(b[0] - a[0]), abs(b[1] - a[1])) / _GRID_MM) + 1
    cells = set()
    px, py = a
    for k in range(1, steps + 1):
        qx, qy = b if k == steps else (
            a[0] + (b[0] - a[0]) * k / steps,
            a[1] + (b[1] - a[1]) * k / steps,
        )
        x0, x1 = (px, qx) if px <= qx else (qx, px)
        y0, y1 = (py, qy) if py <= qy else (qy, py)
        columns = range(floor((x0 - pad) / _GRID_MM), floor((x1 + pad) / _GRID_MM) + 1)
        rows = range(floor((y0 - pad) / _GRID_MM), floor((y1 + pad) / _GRID_MM) + 1)
        if steps == 1:
            return [(cx, cy) for cx in columns for cy in rows]
        cells.update((cx, cy) for cx in columns for cy in rows)
        px, py = qx, qy
    return cells


def _island_gaps(islands, limit: float, reach: float) -> dict:
    """Closest approach of every two islands that come closer than `limit`.

    `islands` is one list of boundary segments per island. Returns
    {(i, j): (distance, (x, y))} with i < j: the smallest distance between a
    segment of island i and one of island j, and the midpoint of the two
    segments' first points. Where several segment pairs share that distance,
    the first one counts, going through island i's segments in order and,
    for each, through island j's.

    Segments are looked up in a uniform grid, so the work grows with the
    number of segments that really are near each other, not with islands
    times segments. `reach` is how far to look around a segment; it has to
    exceed `limit`, and the difference absorbs float rounding."""
    segments, owner, boxes = [], [], []
    ends = []  # per island, the number of segments up to and including it
    grid: dict[tuple[int, int], list[int]] = {}
    for index, island in enumerate(islands):
        for a, b in island:
            for cell in _grid_cells(a, b, 0.0):
                grid.setdefault(cell, []).append(len(segments))
            segments.append((a, b))
            owner.append(index)
            boxes.append((min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1])))
        ends.append(len(segments))

    closest: dict[tuple[int, int], tuple[float, int, int]] = {}
    seen = [-1] * len(segments)
    for n, (a1, a2) in enumerate(segments):
        end = ends[owner[n]]
        x0, y0, x1, y1 = boxes[n]
        x0, y0, x1, y1 = x0 - reach, y0 - reach, x1 + reach, y1 + reach
        for cell in _grid_cells(a1, a2, reach):
            # A cell lists its segments in rising order and an island's
            # segments are numbered together, so reading from the top and
            # stopping at this island's last segment visits each pair of
            # segments once, from the lower island's side.
            for m in reversed(grid.get(cell, ())):
                if m < end:
                    break
                bx0, by0, bx1, by1 = boxes[m]
                if bx0 > x1 or bx1 < x0 or by0 > y1 or by1 < y0 or seen[m] == n:
                    continue
                seen[m] = n
                b1, b2 = segments[m]
                d = _segment_distance(a1, a2, b1, b2)
                if d < limit:
                    pair = (owner[n], owner[m])
                    found = (d, n, m)
                    if pair not in closest or found < closest[pair]:
                        closest[pair] = found

    gaps = {}
    for pair, (d, n, m) in closest.items():
        a1, b1 = segments[n][0], segments[m][0]
        gaps[pair] = (d, ((a1[0] + b1[0]) / 2, (a1[1] + b1[1]) / 2))
    return gaps


def check_copper_spacing(board) -> list[str]:
    """Net-blind spacing check: merge each copper layer into islands (the
    fab's view of the gerbers) and report island-to-island gaps below
    MIN_COPPER_SPACING_MM. Returns violation strings."""
    to_mm = pcbnew.ToMM
    max_error = pcbnew.FromMM(0.001)
    grow = pcbnew.FromMM(MIN_COPPER_SPACING_MM + 0.01)
    violations: list[str] = []

    for layer in board.GetEnabledLayers().CuStack():
        started = time.monotonic()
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
        # Only segments within `grow` of each other are measured: any two
        # that are closer than the minimum are among them.
        gaps = _island_gaps(
            [segments for segments, _ in islands], MIN_COPPER_SPACING_MM, to_mm(grow)
        )
        for pair in sorted(gaps):
            best, best_at = gaps[pair]
            violations.append(
                f"{layer_name}: {best:.4f}mm copper gap at "
                f"({best_at[0]:.3f}, {best_at[1]:.3f})"
            )
        print(
            f"  spacing check: {layer_name}: {len(islands)} islands, "
            f"{sum(len(segments) for segments, _ in islands)} segments, "
            f"{time.monotonic() - started:.1f}s",
            file=sys.stderr,
            flush=True,
        )
    return violations


def run_cli(*args: str) -> None:
    result = subprocess.run([find_kicad_cli(), *args], capture_output=True, text=True)
    if result.returncode != 0:
        raise SystemExit(f"kicad-cli {' '.join(args[:3])} failed:\n{result.stderr.strip()}")


def preflight(board, board_path: Path) -> list[str]:
    """Return warnings; raise SystemExit on hard failures (DRC errors)."""
    warnings: list[str] = []

    with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as tmp:
        report = Path(tmp.name)
    run_cli(
        "pcb", "drc", str(board_path),
        "-o", str(report), "--format", "json", "--severity-error",
    )
    drc = json.loads(report.read_text())
    report.unlink()
    errors = drc.get("violations", [])
    unconnected = drc.get("unconnected_items", [])
    if errors or unconnected:
        for v in errors[:10]:
            print(f"  DRC: {v.get('type')}: {v.get('description', '')[:100]}", file=sys.stderr)
        raise SystemExit(
            f"aborting: DRC reports {len(errors)} error(s) and "
            f"{len(unconnected)} unconnected item(s); fix them or ship a board you trust"
        )

    spacing = check_copper_spacing(board)
    if spacing:
        for v in spacing[:20]:
            print(f"  spacing: {v}", file=sys.stderr)
        raise SystemExit(
            f"aborting: {len(spacing)} copper gap(s) below the fab's "
            f"{MIN_COPPER_SPACING_MM}mm minimum spacing (measured net-blind on "
            f"final copper, the way the fab reads the gerbers)"
        )

    fiducials = 0
    for fp in board.GetFootprints():
        name = fp.GetFPID().GetLibItemName().wx_str().lower()
        if "fiducial" in name:
            fiducials += 1
            continue

        pads = list(fp.Pads())
        smd = [p for p in pads if p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD]
        tht = [p for p in pads if p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH]

        def has_paste(pad) -> bool:
            return pad.IsOnLayer(pcbnew.F_Paste) or pad.IsOnLayer(pcbnew.B_Paste)

        # Assembler stencil conventions: pure-THT parts get no apertures,
        # THT pads of mixed parts (e.g. USB shield legs) keep theirs.
        if tht and not smd and any(has_paste(p) for p in tht):
            warnings.append(f"{fp.GetReference()}: pure-THT part has paste apertures")
        if tht and smd and not all(has_paste(p) for p in tht):
            warnings.append(f"{fp.GetReference()}: mixed SMT+THT part missing paste on THT pads")

        if fp.IsDNP():
            # Nothing to buy or place; the stencil is the only thing left
            # that still treats the part as populated.
            if any(has_paste(p) for p in smd):
                warnings.append(
                    f"{fp.GetReference()}: DNP part still has paste apertures "
                    f"(its pads will be printed with paste)"
                )
            continue

        field = fp.GetFieldByName("Partnumber")
        if pads and (field is None or not field.GetText()):
            warnings.append(f"{fp.GetReference()}: no Partnumber (fine for TPs/mounting holes)")

    if fiducials < 3:
        warnings.append(f"only {fiducials} fiducials; the assembler wants at least 3")
    return warnings


def _ref_key(ref: str) -> tuple[str, int]:
    head = ref.rstrip("0123456789")
    return (head, int(ref[len(head):] or 0))


def write_dnp_list(board, path: Path) -> list[str]:
    """Write the do-not-populate list (or remove a stale one); return the refs."""
    rows = []
    for fp in board.GetFootprints():
        if not fp.IsDNP():
            continue

        def text(name: str) -> str:
            field = fp.GetFieldByName(name)
            return field.GetText() if field is not None else ""

        rows.append(
            {
                "Ref": fp.GetReference(),
                "Value": fp.GetValue(),
                "Package": fp.GetFPID().GetLibItemName().wx_str(),
                "Manufacturer": text("Manufacturer"),
                "MPN": text("Partnumber"),
                "Note": "DNP - do not populate",
            }
        )
    rows.sort(key=lambda r: _ref_key(r["Ref"]))
    if not rows:
        path.unlink(missing_ok=True)
        return []
    with path.open("w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return [r["Ref"] for r in rows]


# ------------------------------------------------------------- IPC-2581

# The BOM characteristics that stay in the IPC-2581: the part's value and
# the sourcing fields `cs bom export` puts in the BOM CSV, which come from
# the part definitions in Python. KiCad exports every footprint property;
# the rest is library metadata (author, license, generator, checksum), the
# part's address in the circuit, and the "LCSC Part" number an EasyEDA
# footprint carries for whatever part it was drawn from. A footprint's own
# "MPN" property is library metadata too: the part number is the design's
# "Partnumber", and a second, differently written one only confuses the
# assembler.
BOM_CHARACTERISTICS = ("Value", "Manufacturer", "Partnumber", "DigiKey", "Mouser", "LCSC")


def _tag(root: ET.Element, name: str) -> str:
    """The element name `name` in the namespace of the file's root element."""
    return root.tag[: root.tag.find("}") + 1] + name


def restore_designators(
    root: ET.Element, designators: Iterable[str]
) -> tuple[dict[str, str], list[str]]:
    """Give the components of an IPC-2581 the board's designators back.

    KiCad 9 takes every name in the file (layers, pins, components, nets)
    from one list and appends _1, _2, ... to a name that is already in it,
    so a part whose designator is also a pin number of a part written before
    it (C1 beside a connector with a pin C1) becomes C1_1. kicad-cli has no
    option for it. Here a component `X_<n>` gets `X` back when X is a
    designator of the board and no other component has or would get that
    name; a name that is itself a designator is never touched. The new name
    goes to every place the file names the component: Component, the BOM's
    RefDes, and each componentRef (pins on nets and pads, and the graphics
    that belong to the part). Pin numbers are not component names and stay
    as they are, also where KiCad renamed the pin instead of the part.

    `designators` are the board's, one per footprint. A ':' in one is the
    '_' KiCad writes for it. Returns ({name in the file: designator}, the
    designators the file still does not have, as often as they are short).
    """
    wanted = Counter(designator.replace(":", "_") for designator in designators)
    names = [component.get("refDes", "") for component in root.iter(_tag(root, "Component"))]
    taken = Counter(names)

    candidates: dict[str, list[str]] = {}
    for name in taken:
        if name in wanted:
            continue
        match = re.fullmatch(r"(.+)_[1-9][0-9]*", name)
        if match and match.group(1) in wanted:
            candidates.setdefault(match.group(1), []).append(name)
    renamed = {
        found[0]: designator
        for designator, found in candidates.items()
        if len(found) == 1 and taken[found[0]] == 1 and designator not in taken
    }

    if renamed:
        for element in root.iter():
            attributes = element.attrib
            for attribute in ("componentRef", "refDes"):
                if attributes.get(attribute) in renamed:
                    attributes[attribute] = renamed[attributes[attribute]]
        for reference in root.iter(_tag(root, "RefDes")):
            if reference.get("name") in renamed:
                reference.set("name", renamed[reference.get("name")])

    have = Counter(renamed.get(name, name) for name in names)
    missing = sorted((wanted - have).elements(), key=_ref_key)
    return renamed, missing


def filter_characteristics(root: ET.Element) -> list[str]:
    """Drop the BOM characteristics that are not in BOM_CHARACTERISTICS
    (names compared without case); return the names dropped."""
    keep = {name.lower() for name in BOM_CHARACTERISTICS}
    dropped = set()
    for item in root.iter(_tag(root, "BomItem")):
        for group in item.findall(_tag(root, "Characteristics")):
            for textual in group.findall(_tag(root, "Textual")):
                name = textual.get("textualCharacteristicName", "")
                if name.lower() in keep:
                    continue
                dropped.add(name)
                last = group[-1] is textual
                group.remove(textual)
                # keep the indentation of what is left as KiCad wrote it
                if len(group) == 0:
                    group.text = None
                elif last:
                    group[-1].tail = textual.tail
    return sorted(dropped)


def count_populated(root: ET.Element) -> int:
    """Set each BomItem's quantity to the number of its references that are
    populated (KiCad counts every reference, also the ones it marks
    populate="false": do-not-populate and excluded-from-BOM footprints);
    return how many it changed."""
    changed = 0
    for item in root.iter(_tag(root, "BomItem")):
        populated = sum(
            1
            for reference in item.iter(_tag(root, "RefDes"))
            if reference.get("populate", "true") == "true"
        )
        if item.get("quantity") != str(populated):
            item.set("quantity", str(populated))
            changed += 1
    return changed


# The start tag of a file's root element, after the XML declaration and any
# comment or processing instruction; and a namespace declaration in a tag.
_ROOT_START = re.compile(
    rb"""\s*(?:<\?.*?\?>\s*|<!--.*?-->\s*)*(<([^\s<>!?/]+)(?:[^<>"']|"[^"]*"|'[^']*')*>)""", re.S
)
_XMLNS = re.compile(rb"""\sxmlns(?::([^\s=]+))?\s*=\s*(?:"([^"]*)"|'([^']*)')""")


def _namespaces(start_tag: bytes) -> dict[bytes, bytes]:
    """{prefix: URI} of the namespace declarations in a start tag."""
    return {
        match.group(1) or b"": match.group(2) if match.group(2) is not None else match.group(3)
        for match in _XMLNS.finditer(start_tag)
    }


def _keep_root_start(original: bytes, written: bytes) -> bytes:
    """`written` with the root element's start tag as it is in `original`.

    ElementTree writes the attributes of the root in another order and
    leaves out a namespace declaration that nothing uses. The original tag
    is put back when it fits the rest of what ElementTree wrote: the same
    element name, empty or not as before, and every namespace declaration
    ElementTree needs is in it with the same prefix. Otherwise `written` is
    returned as it is. The caller sees to it that the root's attributes are
    the ones that were read.
    """
    before, after = _ROOT_START.match(original), _ROOT_START.match(written)
    if not before or not after or before.group(2) != after.group(2):
        return written
    if before.group(1).endswith(b"/>") != after.group(1).endswith(b"/>"):
        return written
    declared = _namespaces(before.group(1))
    if any(declared.get(prefix) != uri for prefix, uri in _namespaces(after.group(1)).items()):
        return written
    return written[: after.start(1)] + before.group(1) + written[after.end(1) :]


def clean_ipc2581(path: Path, designators: Iterable[str]) -> list[str]:
    """Rewrite kicad-cli's IPC-2581 for the assembler: the board's
    designators, sourcing data only in the BOM characteristics, quantities
    of populated parts. Returns warnings."""
    original = path.read_bytes()
    root = ET.fromstring(original)
    attributes = dict(root.attrib)
    renamed, missing = restore_designators(root, designators)
    dropped = filter_characteristics(root)
    quantities = count_populated(root)

    # Written back the way kicad-cli wrote it: the file's namespace stays
    # the default one, so the elements keep their plain names; the same
    # declaration; empty elements closed with "/>" (ElementTree puts a space
    # before it; a " />" in the output can only be such an end, because a
    # ">" in text or in an attribute value is written as "&gt;"); a line
    # break, tab or carriage return in an attribute value as kicad-cli's
    # hexadecimal reference (ElementTree writes the decimal one, and nothing
    # else as a reference: a "&" of the data is always "&amp;"); the root
    # element's start tag as it was.
    if root.tag.startswith("{"):
        ET.register_namespace("", root.tag[1:].partition("}")[0])
    root.tail = "\n"
    buffer = io.BytesIO()
    ET.ElementTree(root).write(buffer, encoding="UTF-8", xml_declaration=False)
    written = buffer.getvalue().replace(b" />", b"/>")
    for decimal, kicad in ((b"&#10;", b"&#xA;"), (b"&#09;", b"&#x9;"), (b"&#13;", b"&#xD;")):
        written = written.replace(decimal, kicad)
    if root.attrib == attributes:
        written = _keep_root_start(original, written)
    path.write_bytes(b'<?xml version="1.0" encoding="UTF-8"?>\n' + written)

    if renamed:
        shown = [f"{name} -> {designator}" for name, designator in list(renamed.items())[:5]]
        more = ", ..." if len(renamed) > len(shown) else ""
        print(f"  IPC-2581: {len(renamed)} designator(s) restored ({', '.join(shown)}{more})")
    if dropped:
        print(f"  IPC-2581: characteristics dropped: {', '.join(dropped)}")
    if quantities:
        print(f"  IPC-2581: quantity set to the populated parts on {quantities} BOM item(s)")
    if missing:
        return [
            f"IPC-2581: {len(missing)} designator(s) not restored, the file names these parts "
            f"differently: {', '.join(missing[:20])}"
        ]
    return []


# ---------------------------------------------------------- coordinates

def outline_box(board: pcbnew.BOARD) -> tuple[int, int, int, int]:
    """(left, top, right, bottom) of the board outline in board units, on
    the page (Y down): the box around the centre lines of everything on
    Edge.Cuts, so the width the outline is drawn with does not move it."""
    items = list(board.GetDrawings())
    for fp in board.GetFootprints():
        items += list(fp.GraphicalItems())
    boxes = []
    for shape in items:
        if shape.GetLayer() != pcbnew.Edge_Cuts or not isinstance(shape, pcbnew.PCB_SHAPE):
            continue
        box = shape.GetBoundingBox()
        half = max(shape.GetWidth(), 0) // 2
        boxes.append(
            (
                box.GetLeft() + half,
                box.GetTop() + half,
                box.GetRight() - half,
                box.GetBottom() - half,
            )
        )
    if not boxes:
        raise SystemExit("aborting: the board has no outline on Edge.Cuts to take the origin from")
    return (
        min(box[0] for box in boxes),
        min(box[1] for box in boxes),
        max(box[2] for box in boxes),
        max(box[3] for box in boxes),
    )


def copy_with_origin(
    board: pcbnew.BOARD, board_path: Path, directory: Path, origin: tuple[int, int]
) -> Path:
    """Save `board` into `directory` under its own file name with the
    drill/place origin at `origin` (board units), its project file beside
    it; return the copy's path. kicad-cli takes the origin of gerbers, drill
    and position files from the board file, and the board in the layout
    directory is not to change for an export."""
    settings = board.GetDesignSettings()
    before = (settings.GetAuxOrigin().x, settings.GetAuxOrigin().y)
    settings.SetAuxOrigin(pcbnew.VECTOR2I(origin[0], origin[1]))
    copy = directory / board_path.name
    try:
        # True: the board only, no project file written from it
        if pcbnew.SaveBoard(str(copy), board, True) is False or not copy.exists():
            raise SystemExit(f"could not write a copy of {board_path.name} to {directory}")
    finally:
        settings.SetAuxOrigin(pcbnew.VECTOR2I(before[0], before[1]))
    project = board_path.with_suffix(".kicad_pro")
    if project.exists():
        shutil.copyfile(project, copy.with_suffix(".kicad_pro"))
    return copy


# -------------------------------------------------------------- package

def _title_block(board: pcbnew.BOARD) -> tuple[str, str, str]:
    block = board.GetTitleBlock()
    return (block.GetTitle().strip(), block.GetRevision().strip(), block.GetDate().strip())


def package_title(board: pcbnew.BOARD, build_name: str) -> str:
    """The board as the README names it: title, revision and date from the
    title block, as far as they are set; the build name without a title."""
    title, revision, date = _title_block(board)
    parts = [title or build_name]
    if revision:
        parts.append(f"rev {revision}")
    if date:
        parts.append(date)
    return ", ".join(parts)


def package_name(board: pcbnew.BOARD, build_name: str) -> str:
    """The name the archives of `--package` start with: title, revision and
    date from the title block joined with '_', the build name in place of a
    title that is not set. Only letters, digits and . _ + - are kept; what
    is between them becomes one '-'."""

    def slug(text: str) -> str:
        return re.sub(r"[^A-Za-z0-9._+-]+", "-", text).strip("-")

    title, revision, date = _title_block(board)
    parts = [slug(title) or slug(build_name) or "board", slug(revision), slug(date)]
    return "_".join(part for part in parts if part)


def _own_gerber_file(name: str, build_name: str) -> bool:
    """Whether fab/gerbers/<name> is a file this script writes for the
    build, now or in an earlier version (one drill file for all holes)."""
    return bool(
        re.fullmatch(
            re.escape(build_name)
            + r"(-((F|B|In[0-9]+)_(Cu|Mask|Paste|Silkscreen)|Edge_Cuts)\.g[a-z0-9]+"  # a layer
            r"|(-PTH|-NPTH)?\.drl|(-PTH|-NPTH)?-drl_map\.[a-z0-9]+|-job\.gbrjob)",
            name,
        )
    )


def copy_assembly_files(project_dir: Path, build_name: str, fab: Path) -> list[str]:
    """Copy the designer's documents for the assembler into fab/:
    <build>.assembly.pdf (the assembly drawing) and everything under
    assembly/ in the layout directory. What an earlier run copied is
    removed first, so the package follows the layout directory. Files whose
    name starts with a dot are skipped. Returns the names copied, relative
    to fab/."""
    copied = []
    drawing = project_dir / f"{build_name}.assembly.pdf"
    (fab / drawing.name).unlink(missing_ok=True)
    if drawing.is_file():
        shutil.copyfile(drawing, fab / drawing.name)
        copied.append(drawing.name)

    if (fab / "assembly").exists():
        shutil.rmtree(fab / "assembly")
    source = project_dir / "assembly"
    if source.is_dir():
        for path in sorted(source.rglob("*")):
            relative = path.relative_to(source)
            if not path.is_file() or any(part.startswith(".") for part in relative.parts):
                continue
            target = fab / "assembly" / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, target)
            copied.append(f"assembly/{relative.as_posix()}")
    return copied


ORDER_SHEET = "ORDER.md"
ECAD_SOURCES = (".kicad_pcb", ".kicad_pro", ".kicad_dru")


def copy_order_sheet(project_dir: Path, fab: Path) -> bool:
    """Copy the designer's order sheet for the board fab, ORDER.md in the
    layout directory, into fab/ (removing an earlier run's copy first).
    Its remarks can name tables in it (impedance lines, stack-up) that the
    fab must see, so it travels in the fab archive. Returns whether there
    was one."""
    target = fab / ORDER_SHEET
    target.unlink(missing_ok=True)
    source = project_dir / ORDER_SHEET
    if not source.is_file():
        return False
    shutil.copyfile(source, target)
    return True


def fiducials_in_position_file(path: Path) -> list[str]:
    """The fiducials (designator FID...) the position CSV lists."""
    if not path.is_file():
        return []
    rows = csv.reader(io.StringIO(path.read_text()))
    next(rows, None)
    return [row[0] for row in rows if row and row[0].upper().startswith("FID")]


def drill_hits(path: Path) -> tuple[int, int]:
    """(round holes, slots) in an Excellon file as kicad-cli writes it: one
    line per hit, a slot as `X..Y..G85X..Y..`."""
    hits = re.findall(r"^X-?[\d.]+Y-?[\d.]+.*$", path.read_text(), re.M)
    slots = sum(1 for hit in hits if "G85" in hit)
    return len(hits) - slots, slots


_LAYER_KINDS = {"Cu": "copper", "Mask": "solder mask", "Paste": "solder paste (stencil)"}


def _gerber_description(name: str, build_name: str) -> str:
    """What a file in gerbers/ is, for the README ('' for a file that is
    not one of the export's)."""
    if not _own_gerber_file(name, build_name):
        return ""
    rest = name[len(build_name):]
    if rest == "-job.gbrjob":
        return "gerber job file: stackup and the list of gerbers"
    if rest.endswith(".drl") or "-drl_map." in rest:
        plating = "non-plated" if "-NPTH" in rest else "plated" if "-PTH" in rest else "all"
        what = "Excellon drill file" if rest.endswith(".drl") else "drill map"
        return f"{what}, {plating}"
    side, _, kind = rest[1:].partition(".")[0].partition("_")
    if (side, kind) == ("Edge", "Cuts"):
        return "board outline"
    where = {"F": "top", "B": "bottom"}.get(side) or (
        f"inner layer {side[2:]}" if side.startswith("In") else side
    )
    if kind == "Silkscreen":
        return f"silkscreen, {where} (clipped by the solder mask)"
    return f"{_LAYER_KINDS.get(kind, kind)}, {where}"


def write_readme(
    fab: Path,
    build_name: str,
    title: str,
    origin_mm: tuple[float, float],
    size_mm: tuple[float, float],
    same_designators: bool = True,
    archives: bool = False,
) -> Path:
    """Write fab/README.txt: what the coordinates in the package are
    measured from, and what each file in it is. `origin_mm` is the outline's
    lower-left corner on KiCad's page, `size_mm` the outline's width and
    height; `same_designators` says whether the IPC-2581 names every part
    as the board does; `archives` whether `--package` splits the package
    into the two archives (then README.txt says what each holds). The same
    file goes into both archives."""
    gerbers = fab / "gerbers"
    width, height = size_mm

    def paragraph(text: str) -> list[str]:
        return textwrap.wrap(text, width=78)

    def entry(name: str, text: str) -> list[str]:
        return textwrap.wrap(
            text, width=80, initial_indent=f"  {name:<28}  ", subsequent_indent=" " * 32
        )

    lines = [title, "Fabrication and assembly data, written by `cs pcb fab` (circuit-synth)."]
    lines += ["", "COORDINATES", "", "Units: mm, in every file."]
    lines += paragraph(
        "Origin: the lower-left corner of the board outline (of the box around it), "
        "seen from the top. X runs to the right and Y runs up, for both sides of the "
        "board; parts on the bottom side are listed where they are seen from the top "
        "(X is not mirrored)."
    )
    lines += paragraph(
        f"Board outline: {width:.3f} x {height:.3f} mm, so everything on the board is "
        f"within X 0 to {width:.3f} and Y 0 to {height:.3f}."
    )
    lines += [""]
    lines += paragraph(
        "This holds for the gerbers, the drill files, the drill maps and the position "
        "file. The IPC-2581 file keeps the coordinates of the CAD page: "
        f"X_ipc = X {'-' if origin_mm[0] < 0 else '+'} {abs(origin_mm[0]):.3f} and "
        f"Y_ipc = Y {'+' if origin_mm[1] < 0 else '-'} {abs(origin_mm[1]):.3f}."
    )
    lines += [""]
    lines += paragraph(
        "Rotation (Rot in the position file): degrees, counter-clockwise positive as "
        "seen from the top, from each footprint's orientation in its library. Angles "
        "run from -180 to 180, so -90 is the same as 270."
    )
    fiducials = fiducials_in_position_file(fab / f"{build_name}-pos.csv")
    if fiducials:
        lines += [""]
        lines += paragraph(
            f"Fiducials: {', '.join(fiducials)}, in the position file. They are not "
            'components, so the IPC-2581 lists them with populate="false".'
        )

    lines += ["", "FABRICATION FILES", ""]
    for path in sorted(gerbers.iterdir()) if gerbers.is_dir() else []:
        text = _gerber_description(path.name, build_name)
        if not text:
            continue
        if path.suffix == ".drl":
            holes, slots = drill_hits(path)
            text += f": {holes} hole{'' if holes == 1 else 's'}"
            if slots:
                text += f", {slots} slot{'' if slots == 1 else 's'}"
        lines += entry(path.name, text)
    if (fab / ORDER_SHEET).is_file():
        lines += entry(ORDER_SHEET, "the designer's order sheet for the board fab")
    lines += [""]
    lines += paragraph(
        "Gerbers are RS-274X with X2 attributes. Plated and non-plated holes are in "
        "separate drill files. The silkscreen is clipped: nothing is printed where the "
        "solder mask is open."
    )

    lines += ["", "ASSEMBLY FILES", ""]
    described = [
        (f"{build_name}.xml", "IPC-2581 rev C: board, netlist, BOM, placement"),
        (f"{build_name}.bom.csv", "bill of materials, populated parts only"),
        (f"{build_name}-pos.csv", "position (pick and place) file, populated parts"),
        (f"{build_name}-dnp.csv", "the parts that are NOT to be populated"),
        (f"{build_name}.assembly.pdf", "assembly drawing"),
    ]
    for name, text in described:
        if (fab / name).is_file():
            lines += entry(name, text)
    documents = []
    if (fab / "assembly").is_dir():
        documents = sorted(p for p in (fab / "assembly").rglob("*") if p.is_file())
    if documents:
        lines += entry("assembly/", "the designer's documents for the assembler:")
        lines += [f"      {path.relative_to(fab).as_posix()}" for path in documents]
    lines += [""]
    lines += paragraph(
        ("Reference designators are the same in every file. " if same_designators else "")
        + "Parts that are not to be populated are left out of the BOM and the position "
        'file; in the IPC-2581 they are marked populate="false" and are not counted in '
        "the quantities."
    )
    if archives:
        sources = [f"{build_name}{ext}" for ext in ECAD_SOURCES if (fab / f"{build_name}{ext}").is_file()]
        lines += ["", "ARCHIVES", ""]
        lines += paragraph(
            "The fab archive holds the fabrication files"
            + (f" and {ORDER_SHEET}" if (fab / ORDER_SHEET).is_file() else "")
            + ". The assembly archive holds the assembly files, the same gerbers and "
            "drill files under gerbers/ (for copper mass and the reflow profile)"
            + (f", and the KiCad sources under ecad/ ({', '.join(sources)})" if sources else "")
            + "."
        )
    path = fab / "README.txt"
    path.write_text("\n".join(lines) + "\n")
    return path


def write_archives(fab: Path, build_name: str, name: str, out_dir: Path) -> tuple[Path, Path]:
    """Write the two archives of `--package` into `out_dir` (created when
    it is not there) and return their paths.

    <name>_fab.zip, for the board fab: every file in fab/gerbers (gerbers,
    drill files, drill maps, job file), README.txt and ORDER.md (when the
    layout has one), at the top level.
    <name>_assembly.zip, for the assembler: IPC-2581, BOM CSV, position
    file, DNP list, README.txt, the designer's documents
    (<build>.assembly.pdf, assembly/), the same gerbers under gerbers/ and
    the KiCad sources under ecad/."""
    out_dir.mkdir(parents=True, exist_ok=True)
    readme = fab / "README.txt"
    gerbers = sorted(p for p in (fab / "gerbers").iterdir() if p.is_file())

    fab_zip = out_dir / f"{name}_fab.zip"
    with zipfile.ZipFile(fab_zip, "w", zipfile.ZIP_DEFLATED) as z:
        for top in (readme, fab / ORDER_SHEET):
            if top.is_file():
                z.write(top, top.name)
        for path in gerbers:
            z.write(path, path.name)
        fab_count = len(z.namelist())

    assembly_zip = out_dir / f"{name}_assembly.zip"
    with zipfile.ZipFile(assembly_zip, "w", zipfile.ZIP_DEFLATED) as z:
        for file_name in (
            "README.txt",
            f"{build_name}.xml",
            f"{build_name}.bom.csv",
            f"{build_name}-pos.csv",
            f"{build_name}-dnp.csv",
            f"{build_name}.assembly.pdf",
        ):
            if (fab / file_name).is_file():
                z.write(fab / file_name, file_name)
        if (fab / "assembly").is_dir():
            for path in sorted((fab / "assembly").rglob("*")):
                if path.is_file():
                    z.write(path, path.relative_to(fab).as_posix())
        for path in gerbers:
            z.write(path, f"gerbers/{path.name}")
        for ext in ECAD_SOURCES:
            source = fab / f"{build_name}{ext}"
            if source.is_file():
                z.write(source, f"ecad/{source.name}")
        assembly_count = len(z.namelist())

    print(f"  fab archive ({fab_count} files) -> {fab_zip}")
    print(f"  assembly archive ({assembly_count} files) -> {assembly_zip}")
    return fab_zip, assembly_zip


def export(project_dir: Path, build_name: str, zip_path: str = "", package_dir: str = "") -> int:
    board_path = project_dir / f"{build_name}.kicad_pcb"
    if not board_path.exists():
        raise SystemExit(f"{board_path} does not exist")
    fab = project_dir / "fab"
    if package_dir:
        # fab/ is archived as a whole by --zip: archives written into it
        # would be packed into the next run's
        target = Path(package_dir).expanduser().resolve()
        if fab.resolve() in (target, *target.parents):
            raise SystemExit(f"--package {package_dir}: choose a directory outside {fab}")
    board = pcbnew.LoadBoard(str(board_path))

    warnings = preflight(board, board_path)
    for w in warnings:
        print(f"  warn: {w}")

    gerbers = fab / "gerbers"
    gerbers.mkdir(parents=True, exist_ok=True)
    # What an earlier run wrote there, so that a layer the board no longer
    # has, or the single drill file of earlier versions, is not shipped
    # beside this run's files.
    for old in gerbers.iterdir():
        if old.is_file() and _own_gerber_file(old.name, build_name):
            old.unlink()

    copper = ["F.Cu"]
    copper += [f"In{i}.Cu" for i in range(1, board.GetCopperLayerCount() - 1)]
    copper += ["B.Cu"]
    layers = copper + [
        "F.Mask", "B.Mask", "F.Paste", "B.Paste",
        "F.Silkscreen", "B.Silkscreen", "Edge.Cuts",
    ]
    # Gerbers, drill files and the position file share one origin, the
    # outline's lower-left corner; see copy_with_origin.
    left, top, right, bottom = outline_box(board)
    with tempfile.TemporaryDirectory(prefix="cs-fab-") as tmp:
        placed = copy_with_origin(board, board_path, Path(tmp), (left, bottom))
        run_cli("pcb", "export", "gerbers", str(placed),
                "-o", f"{gerbers}/", "--layers", ",".join(layers),
                "--use-drill-file-origin", "--subtract-soldermask")
        run_cli("pcb", "export", "drill", str(placed),
                "-o", f"{gerbers}/", "--drill-origin", "plot", "--excellon-separate-th",
                "--generate-map", "--map-format", "gerberx2")
        run_cli("pcb", "export", "pos", str(placed),
                "-o", str(fab / f"{build_name}-pos.csv"), "--format", "csv", "--units", "mm",
                "--exclude-dnp", "--use-drill-file-origin")
    run_cli("pcb", "export", "ipc2581", str(board_path),
            "-o", str(fab / f"{build_name}.xml"),
            "--bom-col-mfg-pn", "Partnumber", "--bom-col-mfg", "Manufacturer",
            "--bom-col-dist-pn", "DigiKey", "--bom-col-dist", "DigiKey")
    designators = [fp.GetReference() for fp in board.GetFootprints()]
    not_restored = clean_ipc2581(fab / f"{build_name}.xml", designators)
    for w in not_restored:
        print(f"  warn: {w}")

    dnp = write_dnp_list(board, fab / f"{build_name}-dnp.csv")
    if dnp:
        print(f"  DNP (not in the BOM or position file): {', '.join(dnp)}")

    bom = project_dir / f"{build_name}.bom.csv"
    if bom.exists():
        (fab / bom.name).write_bytes(bom.read_bytes())
    else:
        print(f"  warn: {bom.name} not found; run `cs bom export` and re-run")

    for ext in (".kicad_pcb", ".kicad_pro", ".kicad_dru"):
        src = project_dir / f"{build_name}{ext}"
        if src.exists():
            (fab / src.name).write_bytes(src.read_bytes())

    for name in copy_assembly_files(project_dir, build_name, fab):
        print(f"  for the assembler: {name}")
    if copy_order_sheet(project_dir, fab):
        print(f"  for the board fab: {ORDER_SHEET}")

    to_mm = pcbnew.ToMM
    write_readme(
        fab,
        build_name,
        package_title(board, build_name),
        (to_mm(left), to_mm(bottom)),
        (to_mm(right - left), to_mm(bottom - top)),
        same_designators=not not_restored,
        archives=bool(package_dir),
    )

    files = sorted(p for p in fab.rglob("*") if p.is_file())
    print(f"[{build_name}] fab package: {len(files)} files -> {fab}")

    if zip_path:
        out = Path(zip_path).expanduser()
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
            for p in files:
                z.write(p, Path("fab") / p.relative_to(fab))
        print(f"  zipped -> {out}")
    if package_dir:
        write_archives(
            fab, build_name, package_name(board, build_name), Path(package_dir).expanduser()
        )
    return 0


USAGE = "usage: fab_export.py <project_dir> <build_name> [--zip PATH] [--package DIR]"


def main(argv: list[str]) -> int:
    args = list(argv)
    options = {"--zip": "", "--package": ""}
    for option in options:
        if option in args:
            i = args.index(option)
            if i + 1 >= len(args):
                raise SystemExit(USAGE)
            options[option] = args[i + 1]
            del args[i : i + 2]
    if len(args) != 2:
        raise SystemExit(USAGE)
    return export(Path(args[0]).resolve(), args[1], options["--zip"], options["--package"])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
