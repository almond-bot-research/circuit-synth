"""The package `cs pcb fab` writes: files, origin, README and the two archives.

Two kinds of test:

- the parts that need no board (archive names, README text, what goes into
  which archive) run on a made-up fab directory with a stand-in pcbnew;
- the export itself runs once on a small board built with pcbnew, through
  kicad-cli (skipped where no pcbnew-capable Python is installed): PTH and
  NPTH drill files, every coordinate from the outline's lower-left corner,
  silkscreen clipped by the mask, the IPC-2581 with the board's designators,
  and the layout directory's board left as it was.
"""

import csv
import io
import json
import re
import subprocess
import sys
import textwrap
import types
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import pytest

from circuit_synth.pcb import scripts
from circuit_synth.pcb.scripts.kicadpcb import find_kicad_cli, find_kicad_python

SCRIPTS = Path(scripts.__path__[0])
NS = "{http://webstds.ipc.org/2581}"


@pytest.fixture
def fab_export(monkeypatch):
    """fab_export as `cs pcb fab` imports it (scripts dir on sys.path), with
    a stand-in pcbnew: naming, README and archives need none."""
    monkeypatch.setitem(sys.modules, "pcbnew", types.SimpleNamespace(FromMM=lambda mm: round(mm * 1e6)))
    monkeypatch.syspath_prepend(str(SCRIPTS))
    for name in ("fab_export", "fab_rules", "design_rules", "kicadpcb"):
        monkeypatch.delitem(sys.modules, name, raising=False)
    import fab_export as module

    return module


# --------------------------------------------------------- without a board

def titled(title="", revision="", date=""):
    block = types.SimpleNamespace(GetTitle=lambda: title, GetRevision=lambda: revision, GetDate=lambda: date)
    return types.SimpleNamespace(GetTitleBlock=lambda: block)


def test_archives_are_named_from_the_title_block(fab_export):
    name = fab_export.package_name
    assert name(titled("Thor Carrier", "v0.1.0", "2026-11-30"), "default") == "Thor-Carrier_v0.1.0_2026-11-30"
    assert name(titled("Thor Carrier", "v0.1.0"), "default") == "Thor-Carrier_v0.1.0"
    # nothing set: the build name, as before
    assert name(titled(), "default") == "default"
    assert name(titled("   "), "can-hub") == "can-hub"
    # a revision or date without a title goes behind the build name
    assert name(titled(revision="v2", date="2026-12-01"), "can-hub") == "can-hub_v2_2026-12-01"
    # nothing that a file name cannot carry
    assert name(titled("Thor / Carrier (EVT)", "rev A"), "default") == "Thor-Carrier-EVT_rev-A"
    assert name(titled("Würth: test", "1/2"), "default") == "W-rth-test_1-2"


PTH = textwrap.dedent("""\
    M48
    ; DRILL file {KiCad 9.0.8} date 2026-11-30T06:18:11+0000
    ; #@! TF.FileFunction,Plated,1,2,PTH
    FMAT,2
    METRIC
    T1C0.300
    T2C0.900
    T3C0.600
    %
    G90
    G05
    T1
    X5.0Y5.0
    X-1.25Y0.5
    T2
    X18.0Y20.0
    T3
    X22.0Y20.0G85X22.0Y21.05
    M30
""")
NPTH = PTH.replace("Plated,1,2,PTH", "NonPlated,1,2,NPTH").split("T1\n")[0] + "T1\nX20.0Y17.0\nM30\n"


def make_fab(tmp_path: Path, build: str = "demo", dnp: bool = True, drawing: bool = True) -> Path:
    """A fab directory with the files `cs pcb fab` writes, contents made up."""
    fab = tmp_path / "fab"
    (fab / "gerbers").mkdir(parents=True)
    for name in ("-F_Cu.gtl", "-B_Cu.gbl", "-F_Mask.gts", "-F_Silkscreen.gto", "-Edge_Cuts.gm1",
                 "-job.gbrjob", "-PTH-drl_map.gbr", "-NPTH-drl_map.gbr"):
        (fab / "gerbers" / f"{build}{name}").write_text("gerber")
    (fab / "gerbers" / f"{build}-PTH.drl").write_text(PTH)
    (fab / "gerbers" / f"{build}-NPTH.drl").write_text(NPTH)
    for name in (".xml", ".bom.csv", "-pos.csv", ".kicad_pcb", ".kicad_pro", ".kicad_dru"):
        (fab / f"{build}{name}").write_text("data")
    if dnp:
        (fab / f"{build}-dnp.csv").write_text("Ref\nC2\n")
    if drawing:
        (fab / f"{build}.assembly.pdf").write_bytes(b"%PDF-1.4")
        (fab / "assembly" / "drawings").mkdir(parents=True)
        (fab / "assembly" / "notes.txt").write_text("hand-solder J4")
        (fab / "assembly" / "drawings" / "top.pdf").write_bytes(b"%PDF-1.4")
    return fab


def test_drill_hits_are_counted_per_file(fab_export, tmp_path):
    fab = make_fab(tmp_path)
    # three holes and a slot; the tool table and the header are not hits
    assert fab_export.drill_hits(fab / "gerbers" / "demo-PTH.drl") == (3, 1)
    assert fab_export.drill_hits(fab / "gerbers" / "demo-NPTH.drl") == (1, 0)


def test_readme_states_the_origin_and_names_the_files(fab_export, tmp_path):
    fab = make_fab(tmp_path)
    path = fab_export.write_readme(
        fab, "demo", "Demo Board, rev v1.2, 2026-11-30", (40.0, 169.5), (204.0, 129.5)
    )
    assert path == fab / "README.txt"
    text = path.read_text()
    assert text.splitlines()[0] == "Demo Board, rev v1.2, 2026-11-30"
    flat = " ".join(text.split())
    assert "Units: mm" in flat
    assert "Origin: the lower-left corner of the board outline" in flat
    assert "X runs to the right and Y runs up" in flat and "seen from the top" in flat
    assert "204.000 x 129.500 mm" in flat
    # where the IPC-2581's own coordinates are, for whoever compares the two
    assert "X + 40.000" in flat and "Y - 169.500" in flat
    assert "clipped" in flat
    for name in ("demo-PTH.drl", "demo-NPTH.drl", "demo-PTH-drl_map.gbr", "demo-NPTH-drl_map.gbr",
                 "demo-job.gbrjob", "demo.xml", "demo.bom.csv", "demo-pos.csv", "demo-dnp.csv",
                 "demo.assembly.pdf", "assembly/"):
        assert name in text, name
    assert re.search(r"demo-PTH\.drl +Excellon drill file, plated: 3 holes, 1 slot\n", text)
    assert re.search(r"demo-NPTH\.drl +Excellon drill file, non-plated: 1 hole\n", text)
    assert re.search(r"demo-NPTH-drl_map\.gbr +drill map, non-plated\n", text)
    # the designer's documents are listed one by one
    assert "\n      assembly/drawings/top.pdf\n      assembly/notes.txt\n" in text
    # the position file's rotation convention, since KiCad writes 270 as -90
    assert "counter-clockwise positive as seen from the top" in flat and "-90 is the same as 270" in flat
    # no fiducial in this position file, no order sheet, no archives
    for absent in ("Fiducials:", "ORDER.md", "ARCHIVES"):
        assert absent not in text, absent
    assert max(len(line) for line in text.splitlines()) <= 80
    assert text.isascii()


def test_readme_names_the_fiducials_the_order_sheet_and_the_archives(fab_export, tmp_path):
    fab = make_fab(tmp_path)
    (fab / "demo-pos.csv").write_text(
        "Ref,Val,Package,PosX,PosY,Rot,Side\n"
        '"C1","100nF","C0603",10,10,-90,top\n'
        '"FID1","Fiducial","Fiducial_1mm",3,3,0,top\n'
        '"FID2","Fiducial","Fiducial_1mm",27,17,0,top\n'
    )
    (fab / "ORDER.md").write_text("# order\n")
    text = fab_export.write_readme(fab, "demo", "demo", (0.0, 50.0), (30.0, 20.0), archives=True).read_text()
    flat = " ".join(text.split())
    assert 'Fiducials: FID1, FID2, in the position file.' in flat
    assert re.search(r"ORDER\.md +the designer's order sheet for the board fab\n", text)
    assert "The fab archive holds the fabrication files and ORDER.md." in flat
    assert "the same gerbers and drill files under gerbers/" in flat
    assert "KiCad sources under ecad/ (demo.kicad_pcb, demo.kicad_pro, demo.kicad_dru)" in flat
    assert max(len(line) for line in text.splitlines()) <= 80


def test_the_order_sheet_is_taken_from_the_layout_directory(fab_export, tmp_path):
    layout = tmp_path / "layout"
    fab = layout / "fab"
    fab.mkdir(parents=True)
    (fab / "ORDER.md").write_text("an earlier run's")
    assert fab_export.copy_order_sheet(layout, fab) is False
    assert not (fab / "ORDER.md").exists()
    (layout / "ORDER.md").write_text("impedance table")
    assert fab_export.copy_order_sheet(layout, fab) is True
    assert (fab / "ORDER.md").read_text() == "impedance table"


def test_readme_names_only_the_files_that_are_there(fab_export, tmp_path):
    fab = make_fab(tmp_path, dnp=False, drawing=False)
    (fab / "demo.bom.csv").unlink()
    text = fab_export.write_readme(fab, "demo", "demo", (0.0, 50.0), (30.0, 20.0)).read_text()
    for name in ("demo-dnp.csv", "demo.bom.csv", "demo.assembly.pdf", "assembly/"):
        assert name not in text, name
    assert "demo.xml" in text and "demo-pos.csv" in text
    assert "Reference designators are the same in every file" in " ".join(text.split())
    # not claimed when the IPC-2581 could not be given the board's designators
    text = fab_export.write_readme(
        fab, "demo", "demo", (0.0, 50.0), (30.0, 20.0), same_designators=False
    ).read_text()
    assert "Reference designators" not in text and "NOT to be populated" not in text
    assert 'populate="false"' in " ".join(text.split())
    # an outline left of or above the page origin
    text = fab_export.write_readme(fab, "demo", "demo", (-5.0, -2.5), (30.0, 20.0)).read_text()
    assert "X_ipc = X - 5.000 and Y_ipc = Y + 2.500." in " ".join(text.split())


def test_long_file_names_keep_the_readme_readable(fab_export, tmp_path):
    build = "carrier-board-with-a-long-build-name"
    fab = make_fab(tmp_path, build=build)
    text = fab_export.write_readme(fab, build, build, (0.0, 50.0), (30.0, 20.0)).read_text()
    assert f"  {build}-F_Silkscreen.gto  silkscreen, top" in text
    assert max(len(line) for line in text.splitlines()) <= 80


GERBERS = [
    "demo-B_Cu.gbl", "demo-Edge_Cuts.gm1", "demo-F_Cu.gtl", "demo-F_Mask.gts",
    "demo-F_Silkscreen.gto", "demo-NPTH-drl_map.gbr", "demo-NPTH.drl", "demo-PTH-drl_map.gbr",
    "demo-PTH.drl", "demo-job.gbrjob",
]
ECAD = ["ecad/demo.kicad_pcb", "ecad/demo.kicad_pro", "ecad/demo.kicad_dru"]


def test_the_two_archives_split_the_package(fab_export, tmp_path, capsys):
    fab = make_fab(tmp_path)
    (fab / "ORDER.md").write_text("impedance table")
    fab_export.write_readme(fab, "demo", "demo", (0.0, 50.0), (30.0, 20.0), archives=True)
    out = tmp_path / "not" / "there" / "yet"
    fab_zip, assembly_zip = fab_export.write_archives(fab, "demo", "Demo-Board_v1.2", out)
    assert (fab_zip, assembly_zip) == (out / "Demo-Board_v1.2_fab.zip", out / "Demo-Board_v1.2_assembly.zip")

    # for the board fab: what is in gerbers/ and the order sheet, at the top of the archive
    assert sorted(zipfile.ZipFile(fab_zip).namelist()) == sorted(["README.txt", "ORDER.md"] + GERBERS)
    # for the assembler: the designer's own documents, the gerbers (assemblers
    # ask for X2 gerbers of all layers) and the KiCad sources; no order sheet
    assert sorted(zipfile.ZipFile(assembly_zip).namelist()) == sorted([
        "README.txt", "demo.xml", "demo.bom.csv", "demo-pos.csv", "demo-dnp.csv",
        "demo.assembly.pdf", "assembly/notes.txt", "assembly/drawings/top.pdf",
    ] + [f"gerbers/{name}" for name in GERBERS] + ECAD)
    with zipfile.ZipFile(assembly_zip) as z:
        assert z.read("assembly/notes.txt") == b"hand-solder J4"
        assert z.read("README.txt") == (fab / "README.txt").read_bytes()
        assert z.read("gerbers/demo-PTH.drl") == (fab / "gerbers" / "demo-PTH.drl").read_bytes()
    printed = capsys.readouterr().out
    assert str(fab_zip) in printed and str(assembly_zip) in printed


def test_archives_without_dnp_list_or_drawings(fab_export, tmp_path):
    fab = make_fab(tmp_path, dnp=False, drawing=False)
    for ext in (".kicad_pro", ".kicad_dru"):
        (fab / f"demo{ext}").unlink()
    fab_export.write_readme(fab, "demo", "demo", (0.0, 50.0), (30.0, 20.0))
    fab_zip, assembly_zip = fab_export.write_archives(fab, "demo", "demo", tmp_path)
    assert "ORDER.md" not in zipfile.ZipFile(fab_zip).namelist()
    assert sorted(zipfile.ZipFile(assembly_zip).namelist()) == sorted([
        "README.txt", "demo-pos.csv", "demo.bom.csv", "demo.xml", "ecad/demo.kicad_pcb",
    ] + [f"gerbers/{name}" for name in GERBERS])


def test_assembly_files_are_taken_from_the_layout_directory(fab_export, tmp_path):
    layout = tmp_path / "layout"
    fab = layout / "fab"
    (layout / "assembly" / "drawings").mkdir(parents=True)
    (layout / "demo.assembly.pdf").write_bytes(b"%PDF new")
    (layout / "other.assembly.pdf").write_bytes(b"another build's")
    (layout / "assembly" / "notes.txt").write_text("hand-solder J4")
    (layout / "assembly" / "drawings" / "top.pdf").write_bytes(b"%PDF top")
    # left over from an earlier run, no longer in the layout directory
    (fab / "assembly").mkdir(parents=True)
    (fab / "assembly" / "old.txt").write_text("stale")

    assert fab_export.copy_assembly_files(layout, "demo", fab) == [
        "demo.assembly.pdf", "assembly/drawings/top.pdf", "assembly/notes.txt",
    ]
    assert (fab / "demo.assembly.pdf").read_bytes() == b"%PDF new"
    assert (fab / "assembly" / "notes.txt").read_text() == "hand-solder J4"
    assert (fab / "assembly" / "drawings" / "top.pdf").read_bytes() == b"%PDF top"
    assert not (fab / "assembly" / "old.txt").exists()
    assert not (fab / "other.assembly.pdf").exists()

    # the designer removes them again: the package follows
    (layout / "demo.assembly.pdf").unlink()
    for path in sorted((layout / "assembly").rglob("*"), reverse=True):
        path.unlink() if path.is_file() else path.rmdir()
    (layout / "assembly").rmdir()
    assert fab_export.copy_assembly_files(layout, "demo", fab) == []
    assert not (fab / "demo.assembly.pdf").exists() and not (fab / "assembly").exists()


def test_command_line_options(fab_export, tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(fab_export, "export", lambda *args: calls.append(args) or 0)
    assert fab_export.main([str(tmp_path), "demo"]) == 0
    assert fab_export.main([str(tmp_path), "demo", "--zip", "all.zip"]) == 0
    assert fab_export.main([str(tmp_path), "--package", "out", "demo", "--zip", "all.zip"]) == 0
    assert calls == [
        (tmp_path.resolve(), "demo", "", ""),
        (tmp_path.resolve(), "demo", "all.zip", ""),
        (tmp_path.resolve(), "demo", "all.zip", "out"),
    ]
    with pytest.raises(SystemExit, match="usage"):
        fab_export.main([str(tmp_path)])
    with pytest.raises(SystemExit, match="usage"):
        fab_export.main([str(tmp_path), "demo", "--package"])


def test_archives_are_not_written_into_the_fab_directory(fab_export, tmp_path):
    # --zip packs all of fab/: archives in there would end up inside the next one
    (tmp_path / "demo.kicad_pcb").write_text("(kicad_pcb)")
    for inside in (tmp_path / "fab", tmp_path / "fab" / "out"):
        with pytest.raises(SystemExit, match="outside"):
            fab_export.export(tmp_path, "demo", "", str(inside))
    assert not (tmp_path / "fab").exists()


# ------------------------------------------ the export, on a pcbnew board

DRIVER = textwrap.dedent("""
    import contextlib, hashlib, io, json, subprocess, sys
    from pathlib import Path

    sys.path.insert(0, sys.argv[1])
    work = Path(sys.argv[2])
    kicad_cli = sys.argv[3]
    import pcbnew
    import fab_export

    mm = pcbnew.FromMM
    layout = work / "layout"
    layout.mkdir()
    board = pcbnew.CreateEmptyBoard()
    board.SetCopperLayerCount(2)

    # A 50 x 40 mm outline with its lower-left corner at (40, 80) on the
    # page, drawn with lines of different widths.
    corners = [(40, 40), (90, 40), (90, 80), (40, 80)]
    for k, width in enumerate((0.1, 0.2, 0.05, 0.1)):
        edge = pcbnew.PCB_SHAPE(board)
        edge.SetShape(pcbnew.SHAPE_T_SEGMENT)
        edge.SetStart(pcbnew.VECTOR2I(mm(corners[k][0]), mm(corners[k][1])))
        edge.SetEnd(pcbnew.VECTOR2I(mm(corners[(k + 1) % 4][0]), mm(corners[(k + 1) % 4][1])))
        edge.SetLayer(pcbnew.Edge_Cuts)
        edge.SetWidth(mm(width))
        board.Add(edge)

    block = board.GetTitleBlock()
    block.SetTitle("Demo Board")
    block.SetRevision("v1.2")
    block.SetDate("2026-11-30")

    nets = 0

    def pad(fp, number, kind, at):
        global nets
        p = pcbnew.PAD(fp)
        p.SetNumber(number)
        if kind == "smd":
            p.SetAttribute(pcbnew.PAD_ATTRIB_SMD)
            p.SetLayerSet(pcbnew.PAD.SMDMask())
            p.SetShape(pcbnew.F_Cu, pcbnew.PAD_SHAPE_RECT)
            p.SetSize(pcbnew.F_Cu, pcbnew.VECTOR2I_MM(0.8, 0.8))
        elif kind == "pth":
            p.SetAttribute(pcbnew.PAD_ATTRIB_PTH)
            p.SetLayerSet(pcbnew.PAD.PTHMask())
            p.SetShape(pcbnew.F_Cu, pcbnew.PAD_SHAPE_CIRCLE)
            p.SetSize(pcbnew.F_Cu, pcbnew.VECTOR2I_MM(1.6, 1.6))
            p.SetDrillSize(pcbnew.VECTOR2I_MM(0.9, 0.9))
        else:
            p.SetAttribute(pcbnew.PAD_ATTRIB_NPTH)
            p.SetLayerSet(pcbnew.PAD.UnplatedHoleMask())
            p.SetShape(pcbnew.F_Cu, pcbnew.PAD_SHAPE_CIRCLE)
            p.SetSize(pcbnew.F_Cu, pcbnew.VECTOR2I_MM(1.2, 1.2))
            p.SetDrillSize(pcbnew.VECTOR2I_MM(1.2, 1.2))
        p.SetPosition(pcbnew.VECTOR2I(mm(at[0]), mm(at[1])))
        if kind != "npth":
            nets += 1
            net = pcbnew.NETINFO_ITEM(board, f"N{nets}")
            board.Add(net)
            p.SetNet(net)
        fp.Add(p)

    def field(fp, name, text):
        f = pcbnew.PCB_FIELD(fp, max([x.GetId() for x in fp.GetFields()] + [4]) + 1, name)
        f.SetVisible(False)
        f.SetText(text)
        fp.AddField(f)

    def capacitor(fp, ref, at, dnp=False):
        fp.SetFPID(pcbnew.LIB_ID("Lib", "C0603"))
        fp.SetReference(ref)
        fp.SetValue("100nF")
        fp.SetAttributes(pcbnew.FP_SMD)
        fp.SetDNP(dnp)
        fp.SetPosition(pcbnew.VECTOR2I(mm(at[0]), mm(at[1])))
        pad(fp, "1", "smd", (at[0] - 0.8, at[1]))
        pad(fp, "2", "smd", (at[0] + 0.8, at[1]))
        for name, text in {
            "Manufacturer": "YAGEO", "Partnumber": "CC0603KRX7R9BB104", "DigiKey": "311-1344-1-ND",
            "Mouser": "603-CC603KRX7R9BB104", "LCSC Part": "C14663", "Author": "someone",
            "License": "CC-BY-SA", "KiLib_Generator": "chip", "checksum": "5a33", "address": "power.c_in",
        }.items():
            field(fp, name, text)
        # a silkscreen line across both pads, for the mask to cut
        line = pcbnew.PCB_SHAPE(fp)
        line.SetShape(pcbnew.SHAPE_T_SEGMENT)
        line.SetStart(pcbnew.VECTOR2I(mm(at[0] - 2), mm(at[1])))
        line.SetEnd(pcbnew.VECTOR2I(mm(at[0] + 2), mm(at[1])))
        line.SetLayer(pcbnew.F_SilkS)
        line.SetWidth(mm(0.15))
        fp.Add(line)

    def connector(fp, at):
        fp.SetFPID(pcbnew.LIB_ID("Lib", "CONN"))
        fp.SetReference("J1")
        fp.SetValue("CONN")
        fp.SetAttributes(pcbnew.FP_THROUGH_HOLE)
        fp.SetPosition(pcbnew.VECTOR2I(mm(at[0]), mm(at[1])))
        pad(fp, "C1", "pth", (at[0] - 3, at[1]))
        pad(fp, "C2", "pth", (at[0] + 3, at[1]))
        pad(fp, "", "npth", (at[0], at[1] + 4))
        field(fp, "Manufacturer", "ACME")
        field(fp, "Partnumber", "CONN-1")

    # KiCad writes footprints in the order of their ids, and names in the
    # order it writes. The connector takes the lowest id, so its pins C1 and
    # C2 get those names before the capacitors C1 and C2 do: the collision
    # the designators are restored from.
    blanks = []
    for _ in range(5):
        fp = pcbnew.FOOTPRINT(board)
        board.Add(fp)
        blanks.append(fp)
    blanks.sort(key=lambda fp: fp.m_Uuid.AsString())
    connector(blanks[0], (65, 60))
    capacitor(blanks[1], "C1", (50, 50))
    capacitor(blanks[2], "C2", (60, 50), dnp=True)
    capacitor(blanks[3], "C3", (70, 70))
    capacitor(blanks[4], "C4", (80, 50))
    blanks[4].SetLayerAndFlip(pcbnew.B_Cu)

    via = pcbnew.PCB_VIA(board)
    via.SetViaType(pcbnew.VIATYPE_THROUGH)
    via.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
    via.SetPosition(pcbnew.VECTOR2I(mm(45), mm(75)))
    via.SetWidth(pcbnew.F_Cu, mm(0.6))
    via.SetDrill(mm(0.3))
    board.Add(via)

    path = layout / "demo.kicad_pcb"
    pcbnew.SaveBoard(str(path), board)
    (layout / "demo.bom.csv").write_text("Refs,Qty,Value\\nC1 C3 C4,3,100nF\\nJ1,1,CONN\\n")
    (layout / "demo.assembly.pdf").write_bytes(b"%PDF-1.4 drawing")
    (layout / "assembly").mkdir()
    (layout / "assembly" / "notes.txt").write_text("hand-solder J1")
    # what an earlier version of the tool left behind, and a file of the user's
    (layout / "fab" / "gerbers").mkdir(parents=True)
    for stale in ("demo.drl", "demo-drl_map.gbr", "demo-In7_Cu.g7"):
        (layout / "fab" / "gerbers" / stale).write_text("stale")
    (layout / "fab" / "gerbers" / "fab-notes.txt").write_text("the user's")

    def digest(name):
        return hashlib.md5((layout / name).read_bytes()).hexdigest()

    before = {name: digest(name) for name in ("demo.kicad_pcb", "demo.kicad_pro")}
    listing = sorted(p.name for p in layout.iterdir())

    # the IPC-2581 as kicad-cli writes it, to compare with
    subprocess.run([kicad_cli, "pcb", "export", "ipc2581", str(path), "-o", str(work / "raw.xml")],
                   check=True, capture_output=True)

    log = io.StringIO()
    with contextlib.redirect_stdout(log):
        status = fab_export.export(layout, "demo", str(work / "all.zip"), str(work / "out"))

    fab = layout / "fab"
    reloaded = pcbnew.LoadBoard(str(path))
    print("RESULT " + json.dumps({
        "status": status,
        "log": log.getvalue(),
        "before": before,
        "after": {name: digest(name) for name in before},
        "listing_before": listing,
        "listing_after": sorted(p.name for p in layout.iterdir()),
        "files": sorted(str(p.relative_to(fab)) for p in fab.rglob("*") if p.is_file()),
        "archives": sorted(p.name for p in (work / "out").iterdir()),
        "designators": sorted(fp.GetReference() for fp in reloaded.GetFootprints()),
        "aux_origin": [pcbnew.ToMM(v) for v in reloaded.GetDesignSettings().GetAuxOrigin()],
    }))
""")


@pytest.fixture(scope="module")
def package(tmp_path_factory):
    try:
        python = find_kicad_python()
        kicad_cli = find_kicad_cli()
    except RuntimeError:
        pytest.skip("no pcbnew-capable Python or kicad-cli (install KiCad 9 or set KICAD_PYTHON / KICAD_CLI)")
    work = tmp_path_factory.mktemp("package")
    driver = work / "driver.py"
    driver.write_text(DRIVER)
    res = subprocess.run(
        [python, str(driver), str(SCRIPTS), str(work), kicad_cli], capture_output=True, text=True
    )
    lines = [line for line in res.stdout.splitlines() if line.startswith("RESULT ")]
    assert lines, f"driver failed:\n{res.stdout[-2000:]}\n{res.stderr[-4000:]}"
    result = json.loads(lines[-1][len("RESULT "):])
    result["work"] = work
    result["fab"] = work / "layout" / "fab"
    return result


def gerber_points(path: Path) -> list[tuple[float, float]]:
    """The coordinates a gerber names, in mm."""
    text = path.read_text()
    scale = 10 ** int(re.search(r"%FSLAX\d(\d)Y\d\d\*%", text).group(1))
    return [(int(x) / scale, int(y) / scale) for x, y in re.findall(r"^X(-?\d+)Y(-?\d+)", text, re.M)]


def drill_points(path: Path) -> list[tuple[float, float]]:
    return [(float(x), float(y)) for x, y in re.findall(r"^X(-?[\d.]+)Y(-?[\d.]+)", path.read_text(), re.M)]


def test_export_succeeds_and_lists_the_package(package):
    assert package["status"] == 0
    assert package["files"] == sorted([
        "README.txt", "demo-dnp.csv", "demo-pos.csv", "demo.assembly.pdf", "demo.bom.csv",
        "demo.kicad_pcb", "demo.kicad_pro", "demo.xml", "assembly/notes.txt",
        "gerbers/demo-B_Cu.gbl", "gerbers/demo-B_Mask.gbs", "gerbers/demo-B_Paste.gbp",
        "gerbers/demo-B_Silkscreen.gbo", "gerbers/demo-Edge_Cuts.gm1", "gerbers/demo-F_Cu.gtl",
        "gerbers/demo-F_Mask.gts", "gerbers/demo-F_Paste.gtp", "gerbers/demo-F_Silkscreen.gto",
        "gerbers/demo-NPTH-drl_map.gbr", "gerbers/demo-NPTH.drl", "gerbers/demo-PTH-drl_map.gbr",
        "gerbers/demo-PTH.drl", "gerbers/demo-job.gbrjob", "gerbers/fab-notes.txt",
    ])
    assert "fab package: 24 files" in package["log"]


def test_plated_and_non_plated_holes_are_in_separate_files(package):
    gerbers = package["fab"] / "gerbers"
    pth, npth = (gerbers / "demo-PTH.drl").read_text(), (gerbers / "demo-NPTH.drl").read_text()
    assert "TF.FileFunction,Plated,1,2,PTH" in pth and "TF.FileFunction,NonPlated,1,2,NPTH" in npth
    # the via and the connector's two pins; its peg
    assert sorted(drill_points(gerbers / "demo-PTH.drl")) == [(5.0, 5.0), (22.0, 20.0), (28.0, 20.0)]
    assert drill_points(gerbers / "demo-NPTH.drl") == [(25.0, 16.0)]
    # the single file of earlier versions is gone, with its map and a layer
    # the board no longer has; a file that is not the tool's stays
    assert not (gerbers / "demo.drl").exists() and not (gerbers / "demo-drl_map.gbr").exists()
    assert not (gerbers / "demo-In7_Cu.g7").exists()
    assert (gerbers / "fab-notes.txt").read_text() == "the user's"
    for name in ("demo-PTH-drl_map.gbr", "demo-NPTH-drl_map.gbr"):
        assert "TF.FileFunction,Drillmap" in (gerbers / name).read_text()
    # the job file lists gerbers only, and all of them
    job = json.loads((gerbers / "demo-job.gbrjob").read_text())
    assert sorted(entry["Path"] for entry in job["FilesAttributes"]) == sorted(
        p.name for p in gerbers.iterdir() if p.suffix[1:2] == "g" and "drl_map" not in p.name
        and p.suffix != ".gbrjob"
    )


def test_coordinates_start_at_the_outlines_lower_left_corner(package):
    fab = package["fab"]
    # the outline itself: 50 x 40 mm from (0, 0), whatever the line widths
    outline = gerber_points(fab / "gerbers" / "demo-Edge_Cuts.gm1")
    assert (min(x for x, _ in outline), max(x for x, _ in outline)) == (0.0, 50.0)
    assert (min(y for _, y in outline), max(y for _, y in outline)) == (0.0, 40.0)
    # copper and holes agree: every hole is on a pad or via of the top layer
    copper = gerber_points(fab / "gerbers" / "demo-F_Cu.gtl")
    for hole in drill_points(fab / "gerbers" / "demo-PTH.drl"):
        assert hole in copper

    rows = {row["Ref"]: row for row in csv.DictReader((fab / "demo-pos.csv").open())}
    assert sorted(rows) == ["C1", "C3", "C4", "J1"]  # C2 is DNP
    at = {ref: (float(row["PosX"]), float(row["PosY"])) for ref, row in rows.items()}
    # page (50, 50) is 10 right of the corner and 30 above it: Y runs up
    assert at == {"C1": (10.0, 30.0), "C3": (30.0, 10.0), "C4": (40.0, 30.0), "J1": (25.0, 20.0)}
    # the bottom-side part is where it is seen from the top
    assert rows["C4"]["Side"] == "bottom" and rows["C1"]["Side"] == "top"

    readme = " ".join((fab / "README.txt").read_text().split())
    assert (fab / "README.txt").read_text().splitlines()[0] == "Demo Board, rev v1.2, 2026-11-30"
    assert "50.000 x 40.000 mm" in readme
    assert "X + 40.000" in readme and "Y - 80.000" in readme
    assert "demo-PTH.drl Excellon drill file, plated: 3 holes demo-" in readme
    assert "demo-NPTH.drl Excellon drill file, non-plated: 1 hole demo-" in readme


def test_the_ipc2581_keeps_page_coordinates_as_the_readme_says(package):
    root = ET.parse(package["fab"] / "demo.xml").getroot()
    at = {
        c.get("refDes"): (float(c.find(f"{NS}Location").get("x")), float(c.find(f"{NS}Location").get("y")))
        for c in root.iter(f"{NS}Component")
    }
    # X = X + 40, Y = Y - 80 of the position file's (10, 30) and (25, 20)
    assert at["C1"] == (50.0, -50.0) and at["J1"] == (65.0, -60.0)


def test_the_layout_directory_keeps_its_board(package):
    assert package["after"] == package["before"]
    assert package["aux_origin"] == [0.0, 0.0]
    new = set(package["listing_after"]) - set(package["listing_before"])
    assert new <= {"demo.kicad_prl", "fp-info-cache"}, new
    # the copy in the package is the layout's board, byte for byte
    fab = package["fab"]
    assert (fab / "demo.kicad_pcb").read_bytes() == (fab.parent / "demo.kicad_pcb").read_bytes()


def test_silkscreen_is_clipped_by_the_solder_mask(package):
    gerbers = package["fab"] / "gerbers"
    silk = (gerbers / "demo-F_Silkscreen.gto").read_text()
    mask = (gerbers / "demo-F_Mask.gts").read_text()
    # KiCad draws the silkscreen and then clears the mask openings from it
    assert "%LPC*%" in silk
    cleared = silk.split("%LPC*%")[1].split("%LPD*%")[0]
    openings = len(re.findall(r"D03\*", mask))
    assert openings == 9  # 6 capacitor pads on top, 2 pins and the peg
    flashes = r"^(X-?\d+Y-?\d+)D03\*"
    assert sorted(re.findall(flashes, cleared, re.M)) == sorted(re.findall(flashes, mask, re.M))
    # the line over C1's pads is still drawn, in the part before the clearing
    assert "D01*" in silk.split("%LPC*%")[0]


def test_ipc2581_has_the_boards_designators(package):
    def names(root):
        return sorted(c.get("refDes") for c in root.iter(f"{NS}Component"))

    root = ET.parse(package["fab"] / "demo.xml").getroot()
    assert package["designators"] == ["C1", "C2", "C3", "C4", "J1"]
    assert names(root) == package["designators"]
    assert sorted(r.get("name") for r in root.iter(f"{NS}RefDes")) == package["designators"]
    referenced = {el.get("componentRef") for el in root.iter() if el.get("componentRef")}
    assert referenced == set(package["designators"])
    # pin numbers are as kicad-cli wrote them
    raw = ET.parse(package["work"] / "raw.xml").getroot()
    def pins(root):
        return [p.get("number") for p in root.iter(f"{NS}Pin")]

    assert pins(root) == pins(raw) and "C1" in pins(root) and "C2" in pins(root)
    assert sorted(el.get("pin") for el in root.iter(f"{NS}PinRef")) == sorted(
        el.get("pin") for el in raw.iter(f"{NS}PinRef")
    )


def test_kicad_had_renamed_the_parts_the_restore_is_for(package):
    raw = ET.parse(package["work"] / "raw.xml").getroot()
    renamed = sorted(c.get("refDes") for c in raw.iter(f"{NS}Component") if c.get("refDes").endswith("_1"))
    if not renamed:
        pytest.skip("this KiCad writes the board's designators itself; the restore had nothing to do")
    assert renamed == ["C1_1", "C2_1"]
    assert "2 designator(s) restored (C1_1 -> C1, C2_1 -> C2)" in package["log"]


def test_ipc2581_bom_has_sourcing_data_and_populated_quantities(package):
    root = ET.parse(package["fab"] / "demo.xml").getroot()
    items = {item.get("OEMDesignNumberRef"): item for item in root.iter(f"{NS}BomItem")}
    capacitors = items["Lib_C0603_100nF"]
    assert sorted(r.get("name") for r in capacitors.iter(f"{NS}RefDes")) == ["C1", "C2", "C3", "C4"]
    assert capacitors.get("quantity") == "3"  # C2 is DNP; the BOM CSV says 3 as well
    assert {r.get("name"): r.get("populate") for r in capacitors.iter(f"{NS}RefDes")}["C2"] == "false"
    kept = {
        t.get("textualCharacteristicName"): t.get("textualCharacteristicValue")
        for t in capacitors.iter(f"{NS}Textual")
    }
    assert kept == {
        "DigiKey": "311-1344-1-ND", "Manufacturer": "YAGEO", "Mouser": "603-CC603KRX7R9BB104",
        "Partnumber": "CC0603KRX7R9BB104", "Value": "100nF",
    }
    text = (package["fab"] / "demo.xml").read_text()
    for gone in ("LCSC Part", "C14663", "Author", "License", "KiLib_Generator", "checksum", "power.c_in"):
        assert gone not in text, gone
    # MPN and manufacturer per item are still in the vendor list
    assert [m.get("name") for m in root.iter(f"{NS}AvlMpn")].count("CC0603KRX7R9BB104") == 1


def test_archives_from_the_export(package):
    work = package["work"]
    stem = "Demo-Board_v1.2_2026-11-30"  # from the title block
    assert package["archives"] == [f"{stem}_assembly.zip", f"{stem}_fab.zip"]
    fab_names = zipfile.ZipFile(work / "out" / f"{stem}_fab.zip").namelist()
    in_gerbers = [name[len("gerbers/"):] for name in package["files"] if name.startswith("gerbers/")]
    assert sorted(fab_names) == sorted(["README.txt"] + in_gerbers)
    for name in ("demo-PTH.drl", "demo-NPTH.drl", "demo-job.gbrjob", "demo-F_Cu.gtl"):
        assert name in fab_names
    assembly = zipfile.ZipFile(work / "out" / f"{stem}_assembly.zip")
    sources = [f"ecad/{name}" for name in package["files"] if name.startswith("demo.kicad_")]
    assert "ecad/demo.kicad_pcb" in sources
    assert sorted(assembly.namelist()) == sorted([
        "README.txt", "demo.xml", "demo.bom.csv", "demo-pos.csv", "demo-dnp.csv",
        "demo.assembly.pdf", "assembly/notes.txt",
    ] + [f"gerbers/{name}" for name in in_gerbers] + sources)
    assert list(csv.reader(io.StringIO(assembly.read("demo-dnp.csv").decode())))[1][0] == "C2"
    assert assembly.read("demo.xml") == (package["fab"] / "demo.xml").read_bytes()
    # --zip is what it was: the whole fab directory under fab/
    assert sorted(zipfile.ZipFile(work / "all.zip").namelist()) == sorted(
        f"fab/{name}" for name in package["files"]
    )
