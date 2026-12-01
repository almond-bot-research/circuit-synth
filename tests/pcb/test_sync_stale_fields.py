"""`cs pcb sync` removes sourcing fields the design no longer gives a part.

A footprint keeps the fields an earlier sync set on it. When Python drops a
part's DigiKey number, or swaps the part for one without a Mouser number,
the old value must go from the board as well: the IPC-2581 is exported from
the board, and a left-over number names another part.

Runs kicadpcb.clear_stale_fields under KiCad's pcbnew Python; skipped where
no pcbnew-capable interpreter is installed.
"""

import json
import subprocess
import textwrap
from pathlib import Path

import pytest

from circuit_synth.pcb import scripts
from circuit_synth.pcb.scripts.kicadpcb import find_kicad_python

SCRIPTS = Path(scripts.__path__[0])

DRIVER = textwrap.dedent('''
    import json, sys
    from pathlib import Path

    sys.path.insert(0, sys.argv[1])
    work = Path(sys.argv[2])
    import pcbnew
    from kicadpcb import SOURCING_FIELDS, clear_stale_fields, set_field

    def footprint(board, ref, fields):
        fp = pcbnew.FOOTPRINT(board)
        fp.SetReference(ref)
        board.Add(fp)
        for name, value in fields.items():
            set_field(fp, name, value)
        return fp

    def text(fp, name):
        return fp.GetFieldByName(name).GetText() if fp.HasFieldByName(name) else None

    out = {}
    board = pcbnew.CreateEmptyBoard()

    # A distributor number dropped in Python (DigiKey out of stock).
    u33 = footprint(board, "U33", {"Partnumber": "MCP2518FDT-E/SLVAO", "DigiKey": "150-MCP2518FDT-E/SLVAOCT-ND"})
    design = {"Partnumber": "MCP2518FDT-E/SL", "Mouser": "579-MCP2518FDT-E/SL"}
    for name, value in design.items():
        set_field(u33, name, value)
    out["u33_removed"] = clear_stale_fields(u33, design)

    # Every sourcing field still in the design.
    full = {name: "x-" + name for name in SOURCING_FIELDS}
    u1 = footprint(board, "U1", full)
    out["u1_removed"] = clear_stale_fields(u1, full)

    # The footprint library's own fields are not the design's.
    j1 = footprint(board, "J1", {"MPN": "LIB-123", "LCSC Part": "C12345", "address": "io.j1", "Mouser": "771-OLD"})
    out["j1_removed"] = clear_stale_fields(j1, {"address": "io.j1"})

    # A part swapped for one without a Mouser number, saved and loaded again.
    q10 = footprint(board, "Q10", {"Partnumber": "AO3400A", "Mouser": "771-BSS138P215"})
    out["q10_removed"] = clear_stale_fields(q10, {"Partnumber": "AO3400A"})

    path = work / "b.kicad_pcb"
    pcbnew.SaveBoard(str(path), board)
    loaded = {fp.GetReference(): fp for fp in pcbnew.LoadBoard(str(path)).GetFootprints()}
    names = ("Partnumber", "DigiKey", "Mouser", "MPN", "LCSC Part", "address") + SOURCING_FIELDS
    out["fields"] = {ref: {n: text(fp, n) for n in names} for ref, fp in loaded.items()}
    out["file_has_old_numbers"] = [s for s in ("SLVAOCT", "771-BSS138P215", "771-OLD") if s in path.read_text()]
    print(json.dumps(out))
''')


@pytest.fixture(scope="module")
def result(tmp_path_factory):
    python = find_kicad_python()
    if python is None:
        pytest.skip("no pcbnew-capable Python")
    work = tmp_path_factory.mktemp("sync_fields")
    driver = work / "driver.py"
    driver.write_text(DRIVER)
    run = subprocess.run(
        [python, str(driver), str(SCRIPTS), str(work)], capture_output=True, text=True, timeout=300
    )
    assert run.returncode == 0, run.stderr
    return json.loads(run.stdout.strip().splitlines()[-1])


def test_a_dropped_distributor_number_is_removed(result):
    assert result["u33_removed"] == ["DigiKey"]
    u33 = result["fields"]["U33"]
    assert u33["DigiKey"] is None
    assert u33["Partnumber"] == "MCP2518FDT-E/SL"
    assert u33["Mouser"] == "579-MCP2518FDT-E/SL"


def test_fields_the_design_still_has_are_kept(result):
    assert result["u1_removed"] == []
    u1 = result["fields"]["U1"]
    for name in ("Manufacturer", "Partnumber", "DigiKey", "Mouser", "LCSC"):
        assert u1[name] == "x-" + name


def test_library_fields_outside_the_sourcing_set_are_left_alone(result):
    assert result["j1_removed"] == ["Mouser"]
    j1 = result["fields"]["J1"]
    assert (j1["MPN"], j1["LCSC Part"], j1["address"]) == ("LIB-123", "C12345", "io.j1")
    assert j1["Mouser"] is None


def test_the_saved_board_no_longer_carries_the_old_numbers(result):
    assert result["q10_removed"] == ["Mouser"]
    assert result["fields"]["Q10"]["Partnumber"] == "AO3400A"
    assert result["fields"]["Q10"]["Mouser"] is None
    assert result["file_has_old_numbers"] == []
