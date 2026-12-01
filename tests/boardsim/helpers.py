"""Small synthetic designs for the boardsim tests: a KiCad netlist written from a table, in a design directory."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

needs_ngspice = pytest.mark.skipif(
    shutil.which("ngspice") is None, reason="ngspice is not installed"
)


def part(
    ref: str,
    value: str,
    address: str,
    pins: dict[str, tuple[str, str]] | dict[str, str],
    mpn: str = "",
    dnp: bool = False,
    footprint: str = "",
) -> dict:
    """One component. ``pins``: number -> net, or number -> (function name, net)."""
    table = {num: (("", p) if isinstance(p, str) else p) for num, p in pins.items()}
    return {
        "ref": ref,
        "value": value,
        "address": address,
        "pins": table,
        "mpn": mpn,
        "dnp": dnp,
        "footprint": footprint,
    }


def netlist_text(parts: list[dict]) -> str:
    comps, nets = [], {}
    for p in parts:
        props = [f'(property (name "address") (value "{p["address"]}"))']
        if p["mpn"]:
            props.append(f'(property (name "Partnumber") (value "{p["mpn"]}"))')
        if p["dnp"]:
            props.append('(property (name "dnp") (value "true"))')
        comps.append(
            f'(comp (ref "{p["ref"]}") (value "{p["value"]}") (footprint "{p["footprint"]}") {" ".join(props)})'
        )
        for number, (function, net) in p["pins"].items():
            nets.setdefault(net, []).append(
                f'(node (ref "{p["ref"]}") (pin "{number}") (pinfunction "{function}") (pintype "passive"))'
            )
    net_items = [
        f'(net (code "{i}") (name "{name}") {" ".join(nodes)})'
        for i, (name, nodes) in enumerate(nets.items(), start=1)
    ]
    return f'(export (version "E")\n (components\n  {chr(10).join(comps)})\n (nets\n  {chr(10).join(net_items)}))\n'


def design(
    tmp_path: Path,
    parts: list[dict],
    toml: str = "",
    benches: dict[str, str] | None = None,
    channels: str = "",
) -> Path:
    """A design directory with a netlist, a sim/board.toml and optional testbench files."""
    root = tmp_path / "mini"
    (root / "layouts" / "default").mkdir(parents=True)
    (root / "sim").mkdir()
    (root / "layouts" / "default" / "default.net").write_text(netlist_text(parts))
    (root / "sim" / "board.toml").write_text(
        'title = "Mini"\nnetlist = "../layouts/default/default.net"\n' + toml
    )
    for name, text in (benches or {}).items():
        (root / "sim" / name).write_text(text)
    if channels:
        (root / "sim" / "channels.toml").write_text(channels)
    return root


def resistor(ref: str, value: str, address: str, a: str, b: str, **kw) -> dict:
    return part(ref, value, address, {"1": a, "2": b}, **kw)


def capacitor(ref: str, value: str, address: str, a: str, b: str = "GND", **kw) -> dict:
    return part(ref, value, address, {"1": a, "2": b}, **kw)


RC = [
    resistor("R1", "10kΩ ±1%", "rc.r", "VIN", "OUT"),
    capacitor("C1", "100nF ±10% 50V C0G", "rc.c", "OUT"),
]
RC_TOML = """
[inputs.VIN]
min = 4.5
nom = 5.0
max = 5.5
source = "test"
"""
