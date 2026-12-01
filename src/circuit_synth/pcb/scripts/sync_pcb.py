"""Create or update a build's .kicad_pcb from its generated schematic.

The Python source is the source of truth: footprints are added for new
components (at a staging grid below the board), removed for deleted ones,
swapped when the footprint id changed, and every pad gets its net from the
schematic netlist. Existing placement, tracks, and zones are preserved.

Each footprint also gets the part's fields (address, Manufacturer,
Partnumber, distributor numbers) copied from Python, because the board - not
the schematic - is what the IPC-2581 fab export reads them from. Footprint
3D models follow the library footprint: a placed footprint whose model list
(file, offset, rotation, scale) differs from its library footprint's gets
the library's, in place, and model paths are normalized to stable references
(models live next to their footprints; see kicadpcb.normalize_models).

A part marked `DNP=True` in Python keeps its footprint (the pads, courtyard
and silkscreen stay, so the same board can be built populated or not) and
gets pcbnew's "Do not populate" attribute, which the fab exports use to
leave it out of the position file and flag it in the IPC-2581 BOM.

Every sync also stamps the fab's capabilities onto the project: board setup
constraints in the .kicad_pro and a .kicad_dru with the same-net via
stitching exception (see fab_rules). It also stamps the standard net classes
into the .kicad_pro and appends the DRC rules shipped by the part dirs of
the footprints on the board (`<part_dir>/rules.kicad_dru`; see
design_rules).

What the design declared about its board in build.py (build_project's
`copper_layers`, `stackup`, `netclass_defs`; read from the build's
board-setup file, see design_rules.write_board_setup) is applied here too:
a new board gets the declared copper layer count instead of the default 4
(an existing board with fewer layers is grown, never shrunk), the board
file's stack-up block is kept equal to the declared stack-up (see stackup),
and the design's own net classes and their per-layer rules are stamped with
the standard ones.

Usage:
  cs pcb sync <project_dir> <build_name>
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import pcbnew  # noqa: E402

from design_rules import load_board_setup, part_dru_rules  # noqa: E402
from fab_rules import apply_board_fab_defaults, apply_fab_rules  # noqa: E402
from kicadpcb import (  # noqa: E402
    assign_nets,
    clear_stale_fields,
    export_netlist,
    fp_lib_paths,
    heal_copper_nets,
    load_addresses,
    load_dnp,
    load_fields,
    normalize_models,
    place_staging,
    set_field,
)
from stackup import write_stackup  # noqa: E402


def load_footprint(libs: dict[str, Path], fpid: str):
    lib, name = fpid.split(":", 1)
    path = libs.get(lib)
    if path is None:
        raise SystemExit(f"footprint lib {lib!r} not in fp-lib-table")
    fp = pcbnew.FootprintLoad(str(path), name)
    if fp is None:
        raise SystemExit(f"footprint {name!r} not found in {path}")
    # FootprintLoad leaves the lib nickname off the FPID; set it so the board
    # matches the netlist id and later syncs are no-ops
    fp.SetFPID(pcbnew.LIB_ID(lib, name))
    return fp


def copy_text_style(old, new) -> None:
    """Carry a text item's placement and styling from old footprint to new."""
    new.SetFPRelativePosition(old.GetFPRelativePosition())
    new.SetTextAngle(old.GetTextAngle())
    new.SetLayer(old.GetLayer())
    new.SetVisible(old.IsVisible())
    new.SetAttributes(old.GetAttributes())


def sync(project_dir: Path, build_name: str) -> None:
    pcb_path = project_dir / f"{build_name}.kicad_pcb"
    netlist = export_netlist(project_dir, build_name)
    fields = load_fields(project_dir, build_name)
    dnp_refs = load_dnp(project_dir, build_name)
    libs = fp_lib_paths(project_dir)

    new_board = not pcb_path.exists()
    # Saving a board pcbnew did not load from this project writes pcbnew's
    # blank project over the .kicad_pro, losing what `cs build` put there
    # (the net-class assignments and the design's own classes); keep it.
    pro_path = project_dir / f"{build_name}.kicad_pro"
    project = pro_path.read_text() if new_board and pro_path.exists() else None
    if new_board:
        board = pcbnew.CreateEmptyBoard()
    else:
        board = pcbnew.LoadBoard(str(pcb_path))

    # References are not stable across schematic rebuilds (adding/removing a
    # component renumbers its neighbors), but the address field is. Realign
    # the board to the netlist by address before any by-ref matching, so a
    # renumber renames footprints in place instead of scrambling identities
    # (placement, groups, and nets following the wrong component).
    addr_to_ref = {a: r for r, a in load_addresses(project_dir, build_name).items()}
    renamed: list[str] = []
    stale: list[str] = []
    claimed: set[str] = set()
    for fp in list(board.GetFootprints()):
        field = fp.GetFieldByName("address")
        addr = field.GetText() if field is not None else ""
        if not addr:
            continue
        if addr in claimed:
            raise SystemExit(f"two footprints on the board carry address {addr!r}")
        new_ref = addr_to_ref.get(addr)
        if new_ref is None:
            # Component no longer exists in the design; its old reference may
            # now belong to a different component, so remove it by address.
            stale.append(fp.GetReference())
            board.Delete(fp)
        else:
            claimed.add(addr)
            if new_ref != fp.GetReference():
                renamed.append(f"{fp.GetReference()}->{new_ref}")
                fp.SetReference(new_ref)

    existing = {fp.GetReference(): fp for fp in board.GetFootprints()}

    removed = [ref for ref in existing if ref not in netlist.comps]
    for ref in removed:
        board.Delete(existing.pop(ref))

    added, swapped, cleared = [], [], []
    staging_index = 0
    for ref, fpid in sorted(netlist.comps.items()):
        fp = existing.get(ref)
        if fp is not None and fp.GetFPID().GetUniStringLibId() != fpid:
            new_fp = load_footprint(libs, fpid)
            new_fp.SetReference(ref)
            new_fp.SetPosition(fp.GetPosition())
            new_fp.SetOrientation(fp.GetOrientation())
            if fp.IsFlipped():
                new_fp.Flip(new_fp.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
            # Preserve the designer's text tweaks (moved/hidden silk refs)
            # across the swap; everything else comes from the new footprint.
            for field_name in ("Reference", "Value"):
                old_field = fp.GetFieldByName(field_name)
                new_field = new_fp.GetFieldByName(field_name)
                if old_field is not None and new_field is not None:
                    copy_text_style(old_field, new_field)
            old_texts: dict[str, list] = {}
            for item in fp.GraphicalItems():
                if isinstance(item, pcbnew.PCB_TEXT):
                    old_texts.setdefault(item.GetText(), []).append(item)
            for item in list(new_fp.GraphicalItems()):
                if not isinstance(item, pcbnew.PCB_TEXT):
                    continue
                # Consume old texts one-for-one: pcbnew normalizes "%R" to
                # "${REFERENCE}" on load, so a footprint can carry several
                # items with the same text.
                remaining = old_texts.get(item.GetText())
                if remaining:
                    copy_text_style(remaining.pop(0), item)
                else:
                    # Designer had deleted it from the board. Blank instead of
                    # Remove(): removal corrupts pcbnew's SWIG iteration state
                    # for subsequently loaded footprints, and hide flags don't
                    # serialize for non-field texts. Empty text plots nothing.
                    item.SetText("")
                    item.SetVisible(False)
            board.Delete(fp)
            board.Add(new_fp)
            fp = new_fp
            existing[ref] = fp
            swapped.append(ref)
        elif fp is None:
            fp = load_footprint(libs, fpid)
            fp.SetReference(ref)
            board.Add(fp)
            place_staging(fp, staging_index)
            staging_index += 1
            existing[ref] = fp
            added.append(ref)

        comp_fields = fields.get(ref, {})
        addr = comp_fields.get("address")
        if addr:
            # The old set_field id bug stored addresses in the mandatory
            # Description field; blank those artifacts (mandatory fields
            # cannot be removed, so RemoveField would be a silent no-op).
            desc = fp.GetFieldByName("Description")
            if desc is not None and desc.GetText() == addr:
                desc.SetText("")
        for name, value in comp_fields.items():
            set_field(fp, name, value)
        for name in clear_stale_fields(fp, comp_fields):
            cleared.append(f"{ref}.{name}")
        # Value comes from the schematic on every sync, so footprint swaps
        # can't leave a stale display value behind (the fab exports' pos CSV
        # shows it to the assembler).
        if netlist.values.get(ref) and fp.GetValue() != netlist.values[ref]:
            fp.SetValue(netlist.values[ref])
        if netlist.paths.get(ref):
            fp.SetPath(pcbnew.KIID_PATH(netlist.paths[ref]))
        # Set in both directions, so dropping DNP=True in Python populates
        # the part again.
        if fp.IsDNP() != (ref in dnp_refs):
            fp.SetDNP(ref in dnp_refs)

    assign_nets(board, netlist)
    healed = heal_copper_nets(board)
    remodeled, refreshed = normalize_models(board, project_dir, libs)
    setup = load_board_setup(project_dir, build_name)
    board_notes = apply_board_fab_defaults(board, new_board, setup.get("copper_layers"))
    if board_notes and not new_board:
        # Zone settings changed under existing fills; regenerate them.
        pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    pcbnew.SaveBoard(str(pcb_path), board)
    if project is not None:
        pro_path.write_text(project)
    have = board.GetCopperLayerCount()
    declared_layers = setup.get("copper_layers")
    if declared_layers and have > declared_layers:
        board_notes.append(
            f"warning: the board has {have} copper layers, the design declares {declared_layers}; "
            "left alone (remove layers in pcbnew if that is intended)"
        )
    elif setup.get("stackup"):
        # After the save: pcbnew cannot set the stack-up, but keeps the
        # block it finds in the file.
        board_notes += write_stackup(pcb_path, setup["stackup"])
    print(
        f"[{build_name}] pcb sync: +{len(added)} -{len(removed) + len(stale)} "
        f"swapped {len(swapped)} -> {pcb_path}"
    )
    if renamed:
        print(f"  renumbered (matched by address): {', '.join(renamed)}")
    if added:
        print(f"  added (staged below board): {', '.join(added)}")
    if swapped:
        print(f"  footprint swapped: {', '.join(swapped)}")
    if cleared:
        print(f"  sourcing fields the design no longer has, removed: {', '.join(cleared)}")
    if dnp_refs:
        print(f"  DNP (footprint kept, not populated): {', '.join(sorted(dnp_refs))}")
    for note in healed:
        print(f"  {note}")
    if remodeled:
        print(f"  3d model paths rewritten: {remodeled}")
    if refreshed:
        print(f"  3d models refreshed from the library: {len(refreshed)} footprint(s) ({', '.join(sorted(refreshed))})")
    used_libs = {str(fp.GetFPID().GetLibNickname()) for fp in board.GetFootprints()}
    part_rules = part_dru_rules(libs, used_libs)
    for note in [*board_notes, *apply_fab_rules(project_dir, build_name, part_rules)]:
        print(f"  {note}")


if __name__ == "__main__":
    sync(Path(sys.argv[1]).resolve(), sys.argv[2])
