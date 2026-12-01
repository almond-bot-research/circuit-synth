"""Shared helpers for the pcbnew-based layout tools.

These scripts run under a Python that ships pcbnew (see package docstring).
They read the build outputs of a circuit-synth project directory
(`<build>.kicad_sch`, `<build>.json`, `fp-lib-table`) and maintain the
human-owned `<build>.kicad_pcb` alongside them.

Stdlib + pcbnew only: this module is also imported from the main
circuit-synth environment (for `find_kicad_cli` / `find_kicad_python`), so
pcbnew imports stay inside functions.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

_MAC_KICAD_CLI = "/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli"
_MAC_KICAD_PYTHON = (
    "/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3"
)


# ---------------------------------------------------------------- kicad discovery

def find_kicad_cli() -> str:
    """Locate the kicad-cli binary (KICAD_CLI env override, PATH, macOS app)."""
    env = os.environ.get("KICAD_CLI")
    if env:
        return env
    on_path = shutil.which("kicad-cli")
    if on_path:
        return on_path
    if Path(_MAC_KICAD_CLI).exists():
        return _MAC_KICAD_CLI
    raise RuntimeError(
        "kicad-cli not found: install KiCad 9 or set KICAD_CLI to the binary"
    )


def find_kicad_python() -> str:
    """Locate a Python interpreter that can import pcbnew.

    Order: KICAD_PYTHON env override, the macOS KiCad app bundle, then the
    system python3 (Linux installs pcbnew into the system site-packages).
    """
    env = os.environ.get("KICAD_PYTHON")
    if env:
        return env
    if Path(_MAC_KICAD_PYTHON).exists():
        return _MAC_KICAD_PYTHON
    # `which python3` from inside a venv finds the venv interpreter (which
    # has no pcbnew), so probe the system interpreter explicitly too.
    candidates = ["/usr/bin/python3", shutil.which("python3") or "python3"]
    for candidate in dict.fromkeys(candidates):
        probe = subprocess.run(
            [candidate, "-c", "import pcbnew"], capture_output=True, text=True
        )
        if probe.returncode == 0:
            return candidate
    raise RuntimeError(
        "no pcbnew-capable Python found: install KiCad 9 or set KICAD_PYTHON"
    )


def library_root() -> Path | None:
    """circuit-synth's bundled library dir, from the CIRCUIT_SYNTH_LIB env var.

    The `cs` CLI sets this before dispatching to a pcbnew script; the value is
    also what `${CIRCUIT_SYNTH_LIB}` expands to in lib tables and model paths.
    """
    env = os.environ.get("CIRCUIT_SYNTH_LIB")
    return Path(env) if env else None


# ---------------------------------------------------------------- sexpr

def parse_sexpr(text: str):
    tokens = re.findall(r'"(?:[^"\\]|\\.)*"|[()]|[^\s()"]+', text)

    def parse(idx: int):
        assert tokens[idx] == "("
        idx += 1
        out = []
        while tokens[idx] != ")":
            tok = tokens[idx]
            if tok == "(":
                node, idx = parse(idx)
                out.append(node)
            else:
                out.append(tok[1:-1].replace('\\"', '"') if tok.startswith('"') else tok)
                idx += 1
        return out, idx + 1

    node, _ = parse(0)
    return node


def items(node, key):
    return [x for x in node if isinstance(x, list) and x and x[0] == key]


def one(node, key, default=None):
    found = items(node, key)
    return found[0] if found else default


# ---------------------------------------------------------------- netlist

class Netlist:
    """Parsed KiCad netlist (exported from the generated schematic)."""

    def __init__(self, comps, pad_nets, paths, values=None):
        self.comps = comps        # ref -> footprint "LIB:NAME"
        self.pad_nets = pad_nets  # (ref, pad) -> net name
        self.paths = paths        # ref -> KIID path string "/sheet-uuid/symbol-uuid"
        self.values = values or {}  # ref -> schematic value text

    def nets(self) -> dict[str, set]:
        out: dict[str, set] = {}
        for (ref, pad), net in self.pad_nets.items():
            out.setdefault(net, set()).add((ref, pad))
        return out


def export_netlist(project_dir: Path, build_name: str) -> Netlist:
    sch = project_dir / f"{build_name}.kicad_sch"
    with tempfile.NamedTemporaryFile(suffix=".net", delete=False) as tmp:
        out = Path(tmp.name)
    subprocess.run(
        [find_kicad_cli(), "sch", "export", "netlist", str(sch), "-o", str(out)],
        check=False,
        capture_output=True,
    )
    tree = parse_sexpr(out.read_text())

    comps = {}
    paths = {}
    values = {}
    for comp in items(one(tree, "components") or [], "comp"):
        ref = one(comp, "ref")[1]
        comps[ref] = (one(comp, "footprint") or ["", ""])[1]
        values[ref] = (one(comp, "value") or ["", ""])[1]
        sheetpath = one(comp, "sheetpath")
        tstamps = (one(comp, "tstamps") or ["", ""])[1]
        sheet_tstamps = ""
        if sheetpath:
            sheet_tstamps = (one(sheetpath, "tstamps") or ["", ""])[1]
        paths[ref] = (sheet_tstamps.rstrip("/") + "/" + tstamps.strip("/")).replace("//", "/")

    pad_nets = {}
    for net in items(one(tree, "nets") or [], "net"):
        name = one(net, "name")[1]
        for node in items(net, "node"):
            ref = one(node, "ref")[1]
            pad = one(node, "pin")[1]
            pad_nets[(ref, pad)] = name
    return Netlist(comps, pad_nets, paths, values)


# ---------------------------------------------------------------- addresses

# A part is marked do-not-populate in Python with the extra field DNP=True
# (e.g. `Component(..., DNP=True)`). The flag travels in the circuit JSON
# like the sourcing fields do; it is not copied to the board as a text field
# but becomes the footprint's DNP attribute (see sync_pcb).
DNP_FIELD = "DNP"


def is_dnp(fields: dict | None) -> bool:
    """True if a component's extra fields mark it do-not-populate."""
    value = (fields or {}).get(DNP_FIELD)
    if isinstance(value, str):
        return value.strip().lower() in ("true", "yes", "1", "dnp")
    return bool(value)


def load_fields(project_dir: Path, build_name: str) -> dict[str, dict[str, str]]:
    """ref -> extra fields (address, Manufacturer, Partnumber, DigiKey, ...).

    These come from the canonical circuit JSON, i.e. the part definitions in
    Python, and are what the fab exports (BOM, IPC-2581) read off the board.
    `ki_*` fields are KiCad's own (footprint filters and the like), which
    symbol libraries carry and pcbnew re-stamps on every save.
    """
    data = json.loads((project_dir / f"{build_name}.json").read_text())
    out: dict[str, dict[str, str]] = {}

    def walk(circuit: dict) -> None:
        for ref, comp in circuit.get("components", {}).items():
            extra = {
                k: v
                for k, v in (comp.get("_extra_fields") or {}).items()
                if v and not k.startswith("ki_") and k != DNP_FIELD
            }
            if extra:
                out[ref] = extra
        for sub in circuit.get("subcircuits", []):
            walk(sub)

    walk(data)
    return out


def load_dnp(project_dir: Path, build_name: str) -> set[str]:
    """Refs of the components marked do-not-populate in the circuit JSON."""
    data = json.loads((project_dir / f"{build_name}.json").read_text())
    out: set[str] = set()

    def walk(circuit: dict) -> None:
        for ref, comp in circuit.get("components", {}).items():
            if is_dnp(comp.get("_extra_fields")):
                out.add(ref)
        for sub in circuit.get("subcircuits", []):
            walk(sub)

    walk(data)
    return out


def load_addresses(project_dir: Path, build_name: str) -> dict[str, str]:
    """ref -> address from the canonical circuit JSON."""
    return {
        ref: fields["address"]
        for ref, fields in load_fields(project_dir, build_name).items()
        if fields.get("address")
    }


# ---------------------------------------------------------------- libraries

def expand_uri(uri: str, project_dir: Path) -> str:
    uri = uri.replace("${KIPRJMOD}", str(project_dir))
    lib = library_root()
    if lib is not None:
        uri = uri.replace("${CIRCUIT_SYNTH_LIB}", str(lib))
    return uri


def fp_lib_paths(project_dir: Path) -> dict[str, Path]:
    table = project_dir / "fp-lib-table"
    out: dict[str, Path] = {}
    if not table.exists():
        return out
    tree = parse_sexpr(table.read_text())
    for lib in items(tree, "lib"):
        name = one(lib, "name")[1]
        uri = expand_uri(one(lib, "uri")[1], project_dir)
        out[name] = Path(uri).resolve()
    return out


# ---------------------------------------------------------------- 3d models

_MODEL_EXTS = {".wrl", ".step", ".stp"}


def _models_in(lib_dir: Path) -> dict[str, Path]:
    """3D model filename (lower case) -> absolute path, for one lib dir.

    Case-insensitive: imports reference e.g. R0603.STEP while the file on
    disk is R0603.step.
    """
    out: dict[str, Path] = {}
    if lib_dir.is_dir():
        for f in sorted(lib_dir.iterdir()):
            if f.suffix.lower() in _MODEL_EXTS:
                out.setdefault(f.name.lower(), f.resolve())
    return out


def model_index(libs: dict[str, Path]) -> dict[str, Path]:
    """3D model filename -> absolute path, across every footprint lib dir.

    Models live next to the footprints that use them (part dirs carry their
    own .step/.wrl; the circuit-synth standard library carries models for its
    generic footprints). Two lib dirs may ship a model under the same
    filename (the same package imported for two parts); here the first dir
    in path order wins, which is why a footprint's model is looked up in
    its own lib dir first (locate_model) and in this index only after.
    """
    out: dict[str, Path] = {}
    for path in sorted(set(libs.values())):
        for name, f in _models_in(path).items():
            out.setdefault(name, f)
    return out


def locate_model(filename: str, lib_dir: Path | None, index: dict[str, Path]) -> Path | None:
    """The file a footprint's 3D model entry refers to, matched by filename:
    the one in the footprint's own lib dir if it is there, else whichever
    lib dir the index (model_index) has it from, else None."""
    if not filename:
        return None
    name = Path(filename).name.lower()
    own = _models_in(lib_dir).get(name) if lib_dir is not None else None
    return own or index.get(name)


def model_ref(model_path: Path, project_dir: Path) -> str:
    """The stable reference to store in a board for a model file.

    Files under the circuit-synth library use `${CIRCUIT_SYNTH_LIB}` (machine
    independent, resolved via env/KiCad path variable); everything else is
    `${KIPRJMOD}`-relative, which is checkout independent for files in the
    same repo as the project.
    """
    lib = library_root()
    if lib is not None:
        try:
            rel = model_path.resolve().relative_to(lib.resolve())
            return "${CIRCUIT_SYNTH_LIB}/" + rel.as_posix()
        except ValueError:
            pass
    rel = os.path.relpath(model_path.resolve(), project_dir.resolve())
    return "${KIPRJMOD}/" + Path(rel).as_posix()


def _model_key(model, filename: str) -> tuple:
    """What makes two 3D model entries the same: file, placement, visibility.

    Numbers are compared to 1e-6: a board stores what pcbnew wrote, which
    need not have every digit of a hand- or tool-written library file.
    """
    placement = (model.m_Offset, model.m_Scale, model.m_Rotation)
    numbers = [round(v, 6) for vec in placement for v in (vec.x, vec.y, vec.z)]
    return (filename, *numbers, round(model.m_Opacity, 6), bool(model.m_Show))


def normalize_models(board, project_dir: Path, libs: dict[str, Path]) -> tuple[int, list[str]]:
    """Keep every footprint's 3D models in step with its library footprint,
    and pointing at files we can actually find.

    Model paths arrive in many shapes (bare filenames from part libs, stale
    `${KIPRJMOD}/../..` chains from older conventions); each is matched by
    filename against the models in the footprint's own lib dir, then
    against those of the project's other footprint libs (locate_model), and
    rewritten to a stable reference. Unknown filenames are left untouched.

    The library footprint is the source of truth for the model list: when
    a placed footprint's models (file, offset, rotation, scale, opacity,
    visibility) differ from its library footprint's, the board's list is
    replaced by the library's, so a model added to a part dir or a
    corrected offset reaches boards on the next sync. Nothing else about
    the footprint is touched. A library footprint none of whose models can
    be located leaves the board's list alone: a dangling reference should
    not spread to boards, and a model added by hand on the board to a
    footprint whose library has none stays.

    Returns (number of rewritten paths, references of the footprints whose
    model list was refreshed from the library).
    """
    import pcbnew

    index = model_index(libs)

    def stable(filename: str, lib_dir: Path | None) -> str:
        found = locate_model(filename, lib_dir, index)
        return model_ref(found, project_dir) if found is not None else filename

    rewritten = 0
    refreshed: list[str] = []
    lib_models: dict[str, list] = {}
    for fp in board.GetFootprints():
        fpid = fp.GetFPID()
        key = fpid.GetUniStringLibId()
        lib_dir = libs.get(fpid.GetLibNickname().wx_str())
        if key not in lib_models:
            lib_fp = (
                pcbnew.FootprintLoad(str(lib_dir), fpid.GetLibItemName().wx_str())
                if lib_dir is not None
                else None
            )
            # Iterating the SWIG vector yields copies, so these outlive the
            # library footprint.
            found = list(lib_fp.Models()) if lib_fp is not None else []
            if not any(locate_model(str(m.m_Filename), lib_dir, index) for m in found):
                found = []
            lib_models[key] = [(m, stable(str(m.m_Filename), lib_dir)) for m in found]
        wanted = lib_models[key]
        models = fp.Models()
        current = [_model_key(m, stable(str(m.m_Filename), lib_dir)) for m in models]
        if wanted and current != [_model_key(src, filename) for src, filename in wanted]:
            models.clear()
            for src, filename in wanted:
                models.push_back(src)  # push_back copies
                models[models.size() - 1].m_Filename = filename
            refreshed.append(fp.GetReference())
            continue
        # Index access returns a reference; iterating the SWIG vector yields
        # copies whose mutation is silently lost.
        for i in range(models.size()):
            old = str(models[i].m_Filename)
            new = stable(old, lib_dir)
            if new != old:
                models[i].m_Filename = new
                rewritten += 1
    return rewritten, refreshed


# ---------------------------------------------------------------- pcbnew ops

def set_field(fp, name: str, value: str) -> None:
    import pcbnew

    field = fp.GetFieldByName(name)
    if field is None:
        # Field ids 0-4 are the mandatory fields (Reference/Value/Footprint/
        # Datasheet/Description) and pcbnew coerces their names, so a new
        # user field must get an id past 4 and past every existing field.
        next_id = max([f.GetId() for f in fp.GetFields()] + [4]) + 1
        field = pcbnew.PCB_FIELD(fp, next_id, name)
        field.SetVisible(False)
        field.SetText(value)
        fp.AddField(field)
    else:
        field.SetText(value)


# The sourcing fields belong to the design: the BOM and the IPC-2581 read
# them off the board. A footprint keeps a field set by an earlier sync, so
# when a part loses one in Python (a distributor number dropped, a part swapped
# for one without a Mouser number), the stale value has to go from the board
# too, or the fab exports carry a number that belongs to another part.
SOURCING_FIELDS = ("Manufacturer", "Partnumber", "DigiKey", "Mouser", "LCSC")


def clear_stale_fields(fp, design_fields: dict[str, str]) -> list[str]:
    """Remove the sourcing fields the design no longer gives this part.

    Returns the names removed. Only SOURCING_FIELDS are touched; the
    footprint library's own fields (MPN, LCSC Part, ...) are left alone.
    """
    removed = []
    for name in SOURCING_FIELDS:
        if name in design_fields or not fp.HasFieldByName(name):
            continue
        fp.RemoveField(name)
        removed.append(name)
    return removed


def assign_nets(board, netlist: Netlist) -> list[str]:
    """Set pad nets from the netlist. Returns warnings."""
    import pcbnew

    warnings = []
    net_items: dict[str, object] = {}
    for net_name in sorted(set(netlist.pad_nets.values())):
        existing = board.FindNet(net_name)
        if existing is None:
            existing = pcbnew.NETINFO_ITEM(board, net_name)
            board.Add(existing)
        net_items[net_name] = existing

    for fp in board.GetFootprints():
        ref = fp.GetReference()
        for pad in fp.Pads():
            key = (ref, str(pad.GetNumber()))
            net = netlist.pad_nets.get(key)
            if net is None:
                if pad.GetNumber():  # unnumbered pads (fiducial) have no net
                    pad.SetNetCode(0)
            else:
                pad.SetNetCode(net_items[net].GetNetCode())
    return warnings


def heal_copper_nets(board) -> list[str]:
    """Relabel tracks/vias whose net disagrees with every pad they touch.

    Pads are authoritative right after assign_nets (they were just set from
    the netlist), so an endpoint-connected copper cluster that lands only on
    pads of one net but carries a different label is provably mislabeled -
    the signature of a net-table renumber saved over the board by a stale
    editor session. Clusters touching no pads, or pads of several nets, are
    left alone.
    """
    import pcbnew

    items = list(board.GetTracks())
    if not items:
        return []

    def endpoints(item):
        if item.GetClass() == "PCB_VIA":
            return [item.GetPosition()]
        return [item.GetStart(), item.GetEnd()]

    # Union-find over copper items: connected where they share an endpoint on
    # a common layer (through vias connect every layer at their position).
    parent = list(range(len(items)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def union(a: int, b: int) -> None:
        parent[find(a)] = find(b)

    by_point: dict[tuple[int, int], list[int]] = {}
    for i, item in enumerate(items):
        for p in endpoints(item):
            by_point.setdefault((p.x, p.y), []).append(i)
    for group in by_point.values():
        vias = [i for i in group if items[i].GetClass() == "PCB_VIA"]
        by_layer: dict[int, list[int]] = {}
        for i in group:
            if items[i].GetClass() != "PCB_VIA":
                by_layer.setdefault(items[i].GetLayer(), []).append(i)
        if vias:
            anchor = vias[0]
            for i in group:
                union(i, anchor)
        for same_layer in by_layer.values():
            for i in same_layer[1:]:
                union(i, same_layer[0])

    pads = [pad for fp in board.GetFootprints() for pad in fp.Pads()]
    pad_boxes = []
    for pad in pads:
        box = pad.GetBoundingBox()
        pad_boxes.append((box.GetLeft(), box.GetTop(), box.GetRight(), box.GetBottom()))

    def touched_pad_nets(cluster: list[int]) -> set[int]:
        nets: set[int] = set()
        for i in cluster:
            item = items[i]
            is_via = item.GetClass() == "PCB_VIA"
            for p in endpoints(item):
                for pad, (left, top, right, bottom) in zip(pads, pad_boxes):
                    if not (left <= p.x <= right and top <= p.y <= bottom):
                        continue
                    if not is_via and not pad.IsOnLayer(item.GetLayer()):
                        continue
                    if pad.HitTest(p):
                        nets.add(pad.GetNetCode())
        return nets

    clusters: dict[int, list[int]] = {}
    for i in range(len(items)):
        clusters.setdefault(find(i), []).append(i)

    notes: list[str] = []
    for cluster in clusters.values():
        pad_nets = touched_pad_nets(cluster)
        if len(pad_nets) != 1:
            continue
        (net_code,) = pad_nets
        wrong = [i for i in cluster if items[i].GetNetCode() != net_code]
        if not wrong:
            continue
        old_names = sorted({items[i].GetNetname() for i in wrong})
        for i in wrong:
            items[i].SetNetCode(net_code)
        new_name = board.FindNet(net_code).GetNetname()
        p = endpoints(items[wrong[0]])[0]
        notes.append(
            f"relabeled {len(wrong)} copper item(s) {', '.join(old_names)} -> "
            f"{new_name} (cluster near ({p.x / 1e6:.2f}, {p.y / 1e6:.2f}))"
        )
    return notes


def place_staging(fp, index: int, origin=(200.0, 220.0), pitch=(4.0, 4.0), columns=20) -> None:
    import pcbnew

    col, row = index % columns, index // columns
    fp.SetPosition(pcbnew.VECTOR2I_MM(origin[0] + col * pitch[0], origin[1] + row * pitch[1]))
