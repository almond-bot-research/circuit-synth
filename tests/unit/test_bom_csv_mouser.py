"""`cs bom export`: the Mouser number has its own column, next to DigiKey's."""

import csv
import json

from circuit_synth.manufacturing import bom_csv


def _part(mpn: str, **fields) -> dict:
    return {
        "value": mpn,
        "footprint": f"Lib:{mpn}_0603",
        "_extra_fields": {"Manufacturer": "ACME", "Partnumber": mpn, **fields},
    }


def _export(tmp_path, components: dict) -> list[list[str]]:
    (tmp_path / "default.json").write_text(json.dumps({"name": "default", "components": components}))
    out = bom_csv.export(tmp_path, "default")
    assert out == tmp_path / "default.bom.csv"
    return list(csv.reader(out.open()))


def test_mouser_column_sits_next_to_digikey(tmp_path):
    rows = _export(
        tmp_path,
        {
            "R1": _part("RES-1", DigiKey="311-1-ND", Mouser="603-RES1", LCSC="C1"),
            "R2": _part("RES-1", DigiKey="311-1-ND", Mouser="603-RES1", LCSC="C1"),
            "U1": _part("IC-9", Mouser="595-IC9"),  # sold by Mouser only
            "J1": _part("CONN-A", DigiKey="A-ND"),  # no Mouser number
        },
    )
    assert rows[0] == ["Refs", "Qty", "Value", "Package", "Manufacturer", "MPN", "DigiKey", "Mouser", "LCSC"]
    assert rows[1:] == [
        ["J1", "1", "CONN-A", "CONN-A_0603", "ACME", "CONN-A", "A-ND", "", ""],
        ["R1 R2", "2", "RES-1", "RES-1_0603", "ACME", "RES-1", "311-1-ND", "603-RES1", "C1"],
        ["U1", "1", "IC-9", "IC-9_0603", "ACME", "IC-9", "", "595-IC9", ""],
    ]


def test_the_columns_there_were_keep_their_names_and_order(tmp_path):
    rows = _export(tmp_path, {"R1": _part("RES-1", DigiKey="311-1-ND", LCSC="C1")})
    before = ["Refs", "Qty", "Value", "Package", "Manufacturer", "MPN", "DigiKey", "LCSC"]
    assert [name for name in rows[0] if name != "Mouser"] == before
    row = dict(zip(rows[0], rows[1]))
    assert {name: row[name] for name in before} == {
        "Refs": "R1", "Qty": "1", "Value": "RES-1", "Package": "RES-1_0603",
        "Manufacturer": "ACME", "MPN": "RES-1", "DigiKey": "311-1-ND", "LCSC": "C1",
    }
    assert row["Mouser"] == ""
