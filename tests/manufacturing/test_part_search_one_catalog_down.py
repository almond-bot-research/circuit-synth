"""`cs parts search` keeps the other catalog's results when one refuses.

DigiKey answers HTTP 429 once its daily quota is used up; the search used to
crash with a traceback and print nothing from Mouser either.
"""

import io
import urllib.error

from circuit_synth.manufacturing import part_search


class _Refusing:
    def search(self, *args, **kwargs):
        raise urllib.error.HTTPError("https://api.digikey.example", 429, "Too Many Requests", None, io.BytesIO())

    by_number = search


_PART = {
    "ManufacturerPartNumber": "GRM188R61A226ME15D",
    "Manufacturer": "Murata",
    "MouserPartNumber": "81-GRM188R61A226ME15",
    "AvailabilityInStock": "1000",
    "Description": "22uF 10V X5R 0603",
    "DataSheetUrl": "https://example.com/grm.pdf",
}


class _Mouser:
    def search(self, *args, **kwargs):
        return [_PART]

    def lookup(self, mpn):
        return _PART


def _run(monkeypatch, capsys, dk, mo):
    monkeypatch.setattr(part_search, "digikey_client", lambda: dk)
    monkeypatch.setattr(part_search, "mouser_client", lambda: mo)
    code = part_search.search("GRM188R61A226ME15D")
    return code, capsys.readouterr().out


def test_digikey_refusing_still_prints_mouser(monkeypatch, capsys):
    code, out = _run(monkeypatch, capsys, _Refusing(), _Mouser())
    assert code == 0
    assert "DigiKey lookup failed (HTTP 429: Too Many Requests)" in out
    assert "81-GRM188R61A226ME15" in out


def test_detail_and_datasheet_url_fall_back_to_mouser(monkeypatch, capsys):
    monkeypatch.setattr(part_search, "digikey_client", lambda: _Refusing())
    monkeypatch.setattr(part_search, "mouser_client", lambda: _Mouser())
    assert part_search.detail("GRM188R61A226ME15D") == 0
    assert "81-GRM188R61A226ME15" in capsys.readouterr().out
    assert part_search._datasheet_url("GRM188R61A226ME15D") == "https://example.com/grm.pdf"


def test_every_catalog_refusing_is_a_failure(monkeypatch, capsys):
    code, out = _run(monkeypatch, capsys, _Refusing(), None)
    assert code == 1
    assert "DigiKey lookup failed" in out
    assert "no results" not in out
