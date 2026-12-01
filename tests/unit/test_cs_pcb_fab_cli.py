"""`cs pcb fab`: the options reach the export script, and the BOM is written first."""

import json

import pytest
from click.testing import CliRunner

from circuit_synth.tools import cs_cli


@pytest.fixture
def run(tmp_path, monkeypatch):
    """Invoke `cs pcb fab` on a layout directory; returns what the export
    script would have been started with."""
    (tmp_path / "default.json").write_text(
        json.dumps(
            {
                "name": "default",
                "components": {
                    "R1": {
                        "value": "10k",
                        "footprint": "Lib:R0603",
                        "_extra_fields": {"Partnumber": "RES-1", "Mouser": "603-RES1"},
                    }
                },
            }
        )
    )
    calls = []
    monkeypatch.setattr(cs_cli, "_pcb_script", lambda name, args: calls.append((name, args)))

    def invoke(*options: str):
        result = CliRunner().invoke(cs_cli.cli, ["pcb", "fab", str(tmp_path), "default", *options])
        assert result.exit_code == 0, result.output
        return calls[-1]

    return invoke


def test_without_options_the_script_gets_directory_and_build(run, tmp_path):
    assert run() == ("fab_export.py", [str(tmp_path.resolve()), "default"])
    # the BOM CSV is written before the export copies it into the package
    header = (tmp_path / "default.bom.csv").read_text().splitlines()[0]
    assert header == "Refs,Qty,Value,Package,Manufacturer,MPN,DigiKey,Mouser,LCSC"


def test_zip_is_passed_as_before(run, tmp_path):
    assert run("--zip", "all.zip") == (
        "fab_export.py",
        [str(tmp_path.resolve()), "default", "--zip", "all.zip"],
    )


def test_package_directory_is_passed(run, tmp_path):
    assert run("--package", "out") == (
        "fab_export.py",
        [str(tmp_path.resolve()), "default", "--package", "out"],
    )
    assert run("--zip", "all.zip", "--package", "out") == (
        "fab_export.py",
        [str(tmp_path.resolve()), "default", "--zip", "all.zip", "--package", "out"],
    )


def test_package_has_to_be_a_directory(tmp_path):
    (tmp_path / "taken.zip").write_text("a file")
    result = CliRunner().invoke(
        cs_cli.cli, ["pcb", "fab", str(tmp_path), "default", "--package", str(tmp_path / "taken.zip")]
    )
    assert result.exit_code == 2
    assert "--package" in result.output


def test_help_names_both_kinds_of_archive():
    text = " ".join(CliRunner().invoke(cs_cli.cli, ["pcb", "fab", "--help"]).output.split())
    assert "--zip" in text and "--package" in text
    assert "_fab.zip" in text and "_assembly.zip" in text
    assert "title block" in text
