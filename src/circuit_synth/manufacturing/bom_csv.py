"""Export a build's BOM CSV from its canonical circuit JSON.

One row per part group (same value + manufacturer part number), columns as
an assembly house expects them: reference designators, quantity, value,
package, manufacturer, MPN, then distributor numbers (DigiKey, Mouser, LCSC;
each from the part's field of that name, empty where the part has none).

The source is `<build>.json`, which the build regenerates from the part
definitions in Python every run - not the schematic. circuit-synth preserves
the fields already on a symbol when it updates a schematic in place, so a
`.kicad_sch` can still carry the distributor number a part had two edits
ago; the JSON cannot. Sourcing data therefore never comes from the part
libraries either, whose imported symbols and footprints name whatever part
their geometry was drawn from.

Groups with no MPN (fiducials, silkscreen logos) are dropped: there is
nothing to buy for them. Parts marked do-not-populate (`DNP=True` in Python)
are left out too and listed on the console, so the CSV is exactly what gets
bought and placed.

Usage:
  cs bom export <project_dir> <build_name>
"""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path

from circuit_synth.pcb.scripts.kicadpcb import is_dnp

COLUMNS = ["Refs", "Qty", "Value", "Package", "Manufacturer", "MPN", "DigiKey", "Mouser", "LCSC"]


def ref_key(ref: str) -> tuple[str, int]:
    match = re.match(r"([A-Za-z]+)(\d+)", ref)
    return (match.group(1), int(match.group(2))) if match else (ref, 0)


def components(circuit: dict) -> dict[str, dict]:
    out: dict[str, dict] = {}

    def walk(node: dict) -> None:
        out.update(node.get("components") or {})
        for sub in node.get("subcircuits") or []:
            walk(sub)

    walk(circuit)
    return out


def group_parts(circuit: dict, include_dnp: bool = False) -> tuple[list[dict], list[str], list[str]]:
    """Group a circuit's parts into BOM lines, ordered by first designator.

    Returns (groups, no_mpn_refs, dnp_refs). Each group carries its sorted
    `refs`, a `dnp` flag, and the Value/Package/Manufacturer/MPN/DigiKey/
    LCSC/Mouser fields. DNP parts are left out unless `include_dnp`, in which
    case they form their own groups (never merged with fitted ones).
    """
    groups: dict[tuple[str, str, bool], dict] = {}
    dropped: list[str] = []
    dnp: list[str] = []
    for ref, comp in components(circuit).items():
        fields = comp.get("_extra_fields") or {}
        not_fitted = is_dnp(fields)
        if not_fitted:
            dnp.append(ref)
            if not include_dnp:
                continue
        mpn = fields.get("Partnumber", "")
        if not mpn:
            if not not_fitted:
                dropped.append(ref)
            continue
        group = groups.setdefault(
            (comp.get("value", ""), mpn, not_fitted),
            {
                "refs": [],
                "dnp": not_fitted,
                "Value": comp.get("value", ""),
                "Package": comp.get("footprint", "").split(":")[-1],
                "Manufacturer": fields.get("Manufacturer", ""),
                "MPN": mpn,
                "DigiKey": fields.get("DigiKey", ""),
                "Mouser": fields.get("Mouser", ""),
                "LCSC": fields.get("LCSC", ""),
            },
        )
        group["refs"].append(ref)

    ordered = sorted(groups.values(), key=lambda g: ref_key(min(g["refs"], key=ref_key)))
    for group in ordered:
        group["refs"].sort(key=ref_key)
    return ordered, sorted(dropped, key=ref_key), sorted(dnp, key=ref_key)


# CircuitHub's BOM importer matches these header names
# (docs.circuithub.com/en/articles/9388620); designators are comma-separated.
CIRCUITHUB_COLUMNS = [
    "Reference Designators",
    "Quantity",
    "Value",
    "Manufacturer",
    "Manufacturer Part Number",
    "Supplier",
    "Supplier Part Number",
    "DNP",
]


def write_circuithub_bom(project_dir: Path, build_name: str, out: Path) -> Path:
    """Write the BOM with CircuitHub's column names, DNP lines included.

    Unlike `<build>.bom.csv` (what gets bought and placed), do-not-populate
    parts stay in as their own lines marked `DNP`, so CircuitHub keeps their
    placements but leaves them unfitted instead of guessing. Footprints with
    no MPN (fiducials, mounting holes, logos) are listed as DNP too: the
    design files still carry them as placements, and without a line CircuitHub
    would count them as parts nobody chose.
    """
    circuit = json.loads((project_dir / f"{build_name}.json").read_text())
    groups, no_mpn, _ = group_parts(circuit, include_dnp=True)
    comps = components(circuit)
    unsourced: dict[str, dict] = {}
    for ref in no_mpn:
        value = comps[ref].get("value", "")
        line = unsourced.setdefault(
            value,
            {"refs": [], "dnp": True, "Value": value, "Manufacturer": "", "MPN": "",
             "DigiKey": "", "Mouser": ""},
        )
        line["refs"].append(ref)
    groups = groups + list(unsourced.values())
    with out.open("w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=CIRCUITHUB_COLUMNS)
        writer.writeheader()
        for g in groups:
            supplier, number = ("DigiKey", g["DigiKey"]) if g["DigiKey"] else ("Mouser", g["Mouser"])
            writer.writerow(
                {
                    "Reference Designators": ",".join(g["refs"]),
                    "Quantity": len(g["refs"]),
                    "Value": g["Value"],
                    "Manufacturer": g["Manufacturer"],
                    "Manufacturer Part Number": g["MPN"],
                    "Supplier": supplier if number else "",
                    "Supplier Part Number": number,
                    "DNP": "dnp" if g["dnp"] else "",
                }
            )
    return out


def export(project_dir: Path, build_name: str) -> Path:
    circuit = json.loads((project_dir / f"{build_name}.json").read_text())
    groups, dropped, dnp = group_parts(circuit)

    rows = [
        {"Refs": " ".join(g["refs"]), "Qty": len(g["refs"]), **{key: g[key] for key in COLUMNS[2:]}}
        for g in groups
    ]

    out = project_dir / f"{build_name}.bom.csv"
    with out.open("w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)

    print(f"[{build_name}] bom: {len(rows)} part numbers -> {out}")
    if dropped:
        print(f"  no MPN, omitted: {', '.join(dropped)}")
    if dnp:
        print(f"  DNP, omitted: {', '.join(dnp)}")
    return out
