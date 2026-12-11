"""Part models from outside circuit-synth: ``CS_SIM_MODEL_PATH`` and ``load_path``."""

from __future__ import annotations

import subprocess
import sys
import textwrap

import pytest

from circuit_synth.boardsim.netlist import Part
from circuit_synth.boardsim.parts import external_models, find, load_path

PINS = '''
from circuit_synth.boardsim.parts.base import GND, POWER_IN, PinSpec

DOC = "Acme AC1234 data sheet rev A"
PINS = (PinSpec("VCC", POWER_IN, op_min=1.8, op_max=3.6, abs_max=4.0), PinSpec("GND", GND))
'''

MODEL = '''
from circuit_synth.boardsim.parts.base import PartModel, register

from . import pins


@register
class AC1234(PartModel):
    name = "AC1234"
    mpn = ("AC1234*",)
    doc = pins.DOC
    summary = "test part from an external model folder"
    pins = pins.PINS
'''


def write_model(root, name="acme/ac1234"):
    d = root / name
    d.mkdir(parents=True)
    (d / "pins.py").write_text(textwrap.dedent(PINS))
    (d / "model.py").write_text(textwrap.dedent(MODEL))
    return d


def part(mpn: str) -> Part:
    return Part(ref="U1", value="", footprint="", address="u1", manufacturer="Acme", mpn=mpn, dnp=False, sheet="")


def test_load_path_registers_models(tmp_path):
    d = write_model(tmp_path)
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "model.py").write_text("raise RuntimeError('hidden folders are skipped')")
    names = load_path(tmp_path)
    assert len(names) == 1
    model = find(part("AC1234-TR"))
    assert model is not None and model.name == "AC1234"
    assert [p.name for p in model.pins] == ["VCC", "GND"]
    assert str(d / "model.py") in external_models()
    assert load_path(tmp_path) == []  # once


def test_broken_model_names_its_file(tmp_path):
    d = tmp_path / "bad"
    d.mkdir()
    (d / "model.py").write_text("import does_not_exist\n")
    with pytest.raises(ImportError, match=r"bad/model.py"):
        load_path(tmp_path)


def test_env_path(tmp_path):
    write_model(tmp_path, "vendor/ac1234")
    code = (
        "from circuit_synth.boardsim.netlist import Part\n"
        "from circuit_synth.boardsim.parts import find\n"
        "p = Part('U1', '', '', 'u1', 'Acme', 'AC1234', False, '')\n"
        "print(find(p).name)\n"
    )
    out = subprocess.run([sys.executable, "-c", code], env={"CS_SIM_MODEL_PATH": str(tmp_path), "PATH": ""},
                         capture_output=True, text=True, check=True)
    assert out.stdout.strip() == "AC1234"
