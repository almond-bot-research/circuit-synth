"""cs circuithub: sign-in, upload/import, DNP sync, BOM, and quote reporting.

The API is faked at the requests.Session level, with request and response
shapes taken from api.circuithub.com/docs (getting-started, reference/api,
guides/projects, guides/quoting, guides/bom).
"""

from __future__ import annotations

import base64
import csv
import hashlib
import json
import re
import time
import urllib.parse
from pathlib import Path

import pytest

from circuit_synth.manufacturing import circuithub as ch
from circuit_synth.manufacturing.bom_csv import CIRCUITHUB_COLUMNS, write_circuithub_bom

API = "https://api.circuithub.com"
LOGIN = "https://app.circuithub.com"


class Resp:
    def __init__(self, status: int = 200, body=None, headers: dict | None = None) -> None:
        self.status_code = status
        self._body = body
        self.headers = headers or {}
        self.content = b"" if body is None else json.dumps(body).encode()
        self.text = self.content.decode()

    @property
    def ok(self) -> bool:
        return 200 <= self.status_code < 300

    def json(self):
        if self._body is None:
            raise ValueError("no body")
        return self._body


class FakeHTTP:
    """Routes (METHOD, url regex) to handlers; records every call."""

    def __init__(self) -> None:
        self.routes: list[tuple[str, re.Pattern, object]] = []
        self.calls: list[dict] = []

    def on(self, method: str, pattern: str, handler) -> None:
        self.routes.append((method, re.compile(pattern), handler))

    def request(self, method, url, params=None, json=None, data=None, headers=None, timeout=None):
        call = {"method": method, "url": url, "params": params, "json": json, "data": data, "headers": headers or {}}
        self.calls.append(call)
        for m, pat, handler in self.routes:
            if m == method and pat.fullmatch(url.split("?")[0]):
                out = handler(call) if callable(handler) else handler
                return out if isinstance(out, Resp) else Resp(200, out)
        raise AssertionError(f"unexpected {method} {url}")

    def get(self, url, **kw):
        return self.request("GET", url, **kw)

    def post(self, url, **kw):
        return self.request("POST", url, **kw)

    def put(self, url, **kw):
        return self.request("PUT", url, **kw)

    def made(self, method: str, fragment: str) -> list[dict]:
        return [c for c in self.calls if c["method"] == method and fragment in c["url"]]


@pytest.fixture(autouse=True)
def state_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(ch, "STATE_DIR", tmp_path / "state")
    monkeypatch.setattr(ch, "TOKEN_FILE", tmp_path / "state" / "circuithub.json")
    monkeypatch.setattr(ch, "LOCK_FILE", tmp_path / "state" / "circuithub.lock")
    monkeypatch.delenv("CIRCUITHUB_TOKEN", raising=False)
    monkeypatch.delenv("CIRCUITHUB_API_URL", raising=False)
    monkeypatch.delenv("CIRCUITHUB_LOGIN_URL", raising=False)
    return tmp_path / "state"


def signed_in(expires_in: float = 3600) -> None:
    ch._write_tokens(
        {
            "issuer": LOGIN,
            "token_endpoint": f"{LOGIN}/oauth/token",
            "revocation_endpoint": f"{LOGIN}/oauth/revoke",
            "client_id": "cid",
            "scope": "read design",
            "access_token": "cha_old",
            "refresh_token": "r1",
            "expires_at": time.time() + expires_in,
        }
    )


# ------------------------------------------------------------------ sign-in

def oauth_http() -> FakeHTTP:
    http = FakeHTTP()
    http.on(
        "GET",
        f"{LOGIN}/.well-known/oauth-authorization-server",
        {
            "issuer": LOGIN,
            "authorization_endpoint": f"{LOGIN}/oauth/authorize",
            "token_endpoint": f"{LOGIN}/oauth/token",
            "registration_endpoint": f"{LOGIN}/oauth/register",
            "revocation_endpoint": f"{LOGIN}/oauth/revoke",
        },
    )
    http.on("POST", f"{LOGIN}/oauth/register", {"client_id": "cid"})
    http.on(
        "POST",
        f"{LOGIN}/oauth/token",
        {"access_token": "cha_new", "refresh_token": "r2", "expires_in": 3600, "scope": "read design"},
    )
    return http


def test_default_scope_is_engineering():
    # Engineering = read + design + issues; a narrower scope offers only Read only
    assert set(ch.DEFAULT_SCOPE.split()) == {"read", "design", "issues"}


def test_pkce_challenge_is_s256_of_verifier():
    verifier, challenge = ch.pkce_pair()
    assert 43 <= len(verifier) <= 128
    digest = hashlib.sha256(verifier.encode()).digest()
    assert challenge == base64.urlsafe_b64encode(digest).rstrip(b"=").decode()


def test_login_url_carries_resource_scope_and_pkce():
    http = oauth_http()
    url = ch.begin_login(scope="read design", port=9000, http=http)
    q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
    assert q["resource"] == [API]  # without it tokens only work for the MCP server
    assert q["scope"] == ["read design"]
    assert q["code_challenge_method"] == ["S256"]
    assert q["redirect_uri"] == ["http://127.0.0.1:9000/callback"]
    reg = http.made("POST", "/oauth/register")[0]["json"]
    assert reg["token_endpoint_auth_method"] == "none"
    assert reg["redirect_uris"] == ["http://127.0.0.1/callback"]


def test_finish_login_rejects_a_foreign_state():
    http = oauth_http()
    ch.begin_login(http=http)
    with pytest.raises(SystemExit, match="state"):
        ch.finish_login("http://127.0.0.1:8765/callback?code=c&state=nope", http=http)
    assert not http.made("POST", "/oauth/token")


def test_finish_login_redeems_code_with_verifier_and_stores_tokens(state_dir):
    http = oauth_http()
    url = ch.begin_login(http=http)
    state = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)["state"][0]
    pending = ch._read_tokens()["pending"]
    ch.finish_login(f"http://127.0.0.1:8765/callback?code=abc&state={state}&iss={LOGIN}", http=http)
    form = http.made("POST", "/oauth/token")[0]["data"]
    assert form["code"] == "abc"
    assert form["code_verifier"] == pending["verifier"]
    assert form["resource"] == API
    stored = ch._read_tokens()
    assert stored["access_token"] == "cha_new" and stored["refresh_token"] == "r2"
    assert "pending" not in stored
    assert (ch.TOKEN_FILE.stat().st_mode & 0o777) == 0o600


def test_finish_login_warns_when_a_lower_access_level_was_granted(capsys):
    http = oauth_http()
    http.routes = [r for r in http.routes if "token" not in r[1].pattern]
    http.on("POST", f"{LOGIN}/oauth/token", {"access_token": "a", "refresh_token": "r", "expires_in": 3600, "scope": "read"})
    url = ch.begin_login(scope="read design", http=http)
    state = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)["state"][0]
    ch.finish_login(f"http://127.0.0.1:8765/callback?code=c&state={state}", http=http)
    assert "without 'design'" in capsys.readouterr().out


def test_refresh_saves_the_rotated_refresh_token():
    signed_in(expires_in=10)  # inside the 60 s margin
    http = oauth_http()
    assert ch.refresh(http=http) == "cha_new"
    assert http.made("POST", "/oauth/token")[0]["data"]["refresh_token"] == "r1"
    assert ch._read_tokens()["refresh_token"] == "r2"


def test_refresh_skipped_while_token_is_fresh():
    signed_in()
    http = oauth_http()
    assert ch.refresh(http=http) == "cha_old"
    assert not http.calls


def test_ended_sign_in_asks_for_login():
    signed_in(expires_in=0)
    http = FakeHTTP()
    http.on("POST", f"{LOGIN}/oauth/token", Resp(400, {"error": "invalid_grant"}))
    with pytest.raises(SystemExit, match="login"):
        ch.refresh(http=http)


def test_client_refreshes_once_on_401_then_retries():
    signed_in()
    http = oauth_http()
    answers = iter([Resp(401, {"error": "expired", "code": "UNAUTHORIZED"}), Resp(200, {"workspaces": []})])
    http.on("GET", f"{API}/v1/workspaces", lambda call: next(answers))
    hub = ch.CircuitHub(http=http)
    assert hub.get("/v1/workspaces") == {"workspaces": []}
    auths = [c["headers"]["Authorization"] for c in http.made("GET", "/v1/workspaces")]
    assert auths == ["Bearer cha_old", "Bearer cha_new"]


def test_env_token_is_used_as_is(monkeypatch):
    monkeypatch.setenv("CIRCUITHUB_TOKEN", "cha_env")
    http = FakeHTTP()
    http.on("GET", f"{API}/v1/workspaces", {"workspaces": []})
    ch.CircuitHub(http=http).get("/v1/workspaces")
    assert http.calls[0]["headers"]["Authorization"] == "Bearer cha_env"


def test_api_errors_carry_circuithub_code():
    signed_in()
    http = FakeHTTP()
    http.on("POST", f"{API}/v1/quotes", Resp(409, {"error": "not current", "code": "QUOTE_NOT_CURRENT"}))
    with pytest.raises(ch.CircuitHubError) as err:
        ch.CircuitHub(http=http).post("/v1/quotes", {})
    assert err.value.status == 409 and err.value.code == "QUOTE_NOT_CURRENT"


def test_rate_limit_waits_retry_after():
    signed_in()
    http = FakeHTTP()
    answers = iter([Resp(429, {"code": "RATE_LIMITED", "error": "slow"}, {"Retry-After": "7"}), Resp(200, {"ok": 1})])
    http.on("GET", f"{API}/v1/workspaces", lambda call: next(answers))
    slept = []
    assert ch.CircuitHub(http=http, sleep=slept.append).get("/v1/workspaces") == {"ok": 1}
    assert slept == [7.0]


# --------------------------------------------------------- design fixtures

def comp(value: str, mpn: str = "", maker: str = "", digikey: str = "", dnp: bool = False, footprint: str = "") -> dict:
    fields = {}
    if mpn:
        fields.update({"Partnumber": mpn, "Manufacturer": maker})
    if digikey:
        fields["DigiKey"] = digikey
    if dnp:
        fields["DNP"] = "True"
    return {"value": value, "footprint": footprint, "_extra_fields": fields}


@pytest.fixture
def layout(tmp_path) -> Path:
    d = tmp_path / "designs" / "demo" / "layouts" / "default"
    (d / "fab").mkdir(parents=True)
    circuit = {
        "components": {
            "R1": comp("10k", "RC0603FR-0710KL", "YAGEO", "311-10.0KHRCT-ND"),
            "R2": comp("10k", "RC0603FR-0710KL", "YAGEO", "311-10.0KHRCT-ND"),
            "FID1": comp("Fiducial"),
        },
        "subcircuits": [
            {"components": {
                "J1": comp("M12", "M12A-05PFFR-SF7003", "Amphenol LTW", dnp=True),
                "U1": comp("RP2354A", "RP2354A", "Raspberry Pi"),
            }}
        ],
    }
    (d / "default.json").write_text(json.dumps(circuit))
    for name in ("default.kicad_pcb", "fab/default.kicad_pcb"):
        (d / name).write_text("(kicad_pcb)")
    (d / "fab" / "default.xml").write_text("<IPC-2581/>")
    return d


# ---------------------------------------------------------------- BOM CSV

def test_circuithub_bom_uses_their_headers_and_marks_dnp(layout, tmp_path):
    out = write_circuithub_bom(layout, "default", tmp_path / "bom.csv")
    rows = list(csv.DictReader(out.open()))
    assert list(rows[0]) == CIRCUITHUB_COLUMNS
    by_refs = {r["Reference Designators"]: r for r in rows}
    assert by_refs["R1,R2"]["Manufacturer Part Number"] == "RC0603FR-0710KL"
    assert by_refs["R1,R2"]["Supplier"] == "DigiKey"
    assert by_refs["R1,R2"]["Supplier Part Number"] == "311-10.0KHRCT-ND"
    assert by_refs["R1,R2"]["DNP"] == ""
    assert by_refs["J1"]["DNP"] == "dnp"
    assert by_refs["FID1"]["DNP"] == "dnp"  # no MPN: nothing to buy or place
    assert by_refs["U1"]["Supplier"] == ""


def test_wanted_dnp_is_dnp_and_unsourced_parts(layout):
    assert ch.wanted_dnp(layout, "default") == {"J1", "FID1"}


# ----------------------------------------------------------------- upload

def test_stale_fab_package_is_refused(layout):
    (layout / "default.kicad_pcb").write_text("(kicad_pcb moved)")
    with pytest.raises(SystemExit, match="cs pcb fab"):
        ch.design_files(layout, "default", "ipc2581")


def test_kicad_source_sends_project_board_and_every_sheet(layout):
    (layout / "default.kicad_pro").write_text("{}")
    (layout / "default.kicad_sch").write_text("")
    (layout / "mcu.kicad_sch").write_text("")
    names = [p.name for p in ch.design_files(layout, "default", "kicad")]
    assert names == ["default.kicad_pro", "default.kicad_pcb", "default.kicad_sch", "mcu.kicad_sch"]


def upload_api(project_id: int = 42, revision: int = 1) -> FakeHTTP:
    http = FakeHTTP()
    http.on("POST", f"{API}/beta/workspaces/almond/upload-sessions",
            {"sessionId": "s1", "files": [], "report": None,
             "source": {"tag": "InvalidImportSource", "contents": [{"tag": "NoFilesUploaded"}]}})
    counter = iter(range(100))
    http.on("POST", f"{API}/beta/upload-sessions/s1/uploads",
            lambda call: {"fileId": f"f{next(counter)}", "uploadUrl": f"https://s3.example/up/{call['json']['filename']}",
                          "validTill": "2026-12-01T01:00:00Z"})
    http.on("PUT", r"https://s3\.example/up/.*", Resp(200))
    processing = iter([
        {"sessionId": "s1", "report": {"unfinished": True, "problems": []}, "source": {"tag": "InvalidImportSource", "contents": []}},
        {"sessionId": "s1", "report": {"unfinished": False, "problems": [], "unzipped": []},
         "source": {"tag": "ValidImportSource", "contents": {"tool": "IPC2581", "fabrication": "FabricationFromEdaData",
                                                             "validatedSourceId": "ab" * 32, "warnings": []}},
         "importRequirements": {"fabricationSourceToConfirm": None, "confirmationsNeeded": [],
                                "fileDeclarationsNotApplied": [], "assumptions": []}},
    ])
    http.on("POST", f"{API}/beta/upload-sessions/s1/process", lambda call: next(processing))
    http.on("POST", f"{API}/beta/upload-sessions/s1/import",
            {"project": {"projectId": project_id, "revisionId": 500 + revision, "revisionNumber": revision,
                         "name": "demo", "urn": "urn:x"},
             "statusUrl": "...", "webUrl": "https://circuithub.com/projects/demo", "importQueued": True,
             "assumptions": []})
    statuses = iter([{"status": "importing"}, {"projectId": project_id, "status": "complete"}])
    http.on("GET", f"{API}/v1/projects/{project_id}/status", lambda call: next(statuses))
    return http


def test_first_upload_creates_project_and_records_it(layout):
    signed_in()
    http = upload_api()
    hub = ch.CircuitHub(http=http, sleep=lambda s: None)
    result = ch.upload(hub, layout, "default", workspace="almond",
                       classification={"tag": "NotExportControlled"}, log=lambda s: None)
    assert (result.project_id, result.revision_id) == (42, 501)

    session = http.made("POST", "/upload-sessions")[0]["json"]
    assert session == {"exportClassification": {"tag": "NotExportControlled"}}
    slots = [c["json"] for c in http.made("POST", "/uploads")]
    assert [s["filename"] for s in slots] == ["default.xml", "default-bom.csv"]
    assert slots[0]["size"] == len("<IPC-2581/>")
    put = http.made("PUT", "s3.example")[0]
    assert "Authorization" not in put["headers"]  # presigned URL, no bearer

    body = http.made("POST", "/import")[0]["json"]
    assert body["target"] == {"tag": "NewProject", "contents": "demo"}
    assert body["validatedSourceId"] == "ab" * 32

    record = ch.load_project(layout)
    assert record["projectId"] == 42 and record["workspace"] == "almond"
    assert record["board"] == {"surfaceFinish": "ENIG"}
    assert record["revisions"][0]["revisionId"] == 501
    assert record["revisions"][0]["boardSha256"] == ch.sha256(layout / "default.kicad_pcb")


def test_next_upload_is_a_revision_of_the_recorded_project(layout):
    signed_in()
    ch.save_project(layout, {"workspace": "almond", "projectId": 42,
                             "exportClassification": {"tag": "NotExportControlled"}, "revisions": []})
    http = upload_api(revision=2)
    ch.upload(ch.CircuitHub(http=http, sleep=lambda s: None), layout, "default", log=lambda s: None)
    assert http.made("POST", "/import")[0]["json"]["target"] == {"tag": "ExistingProject", "contents": 42}


def test_revision_must_keep_the_projects_classification(layout):
    ch.save_project(layout, {"workspace": "almond", "projectId": 42,
                             "exportClassification": {"tag": "NotExportControlled"}})
    with pytest.raises(SystemExit, match="must match"):
        ch.upload(ch.CircuitHub(token="t", http=FakeHTTP()), layout, "default",
                  classification={"tag": "EAR99"}, log=lambda s: None)


def test_first_upload_needs_a_classification(layout):
    with pytest.raises(SystemExit, match="export-classification"):
        ch.upload(ch.CircuitHub(token="t", http=FakeHTTP()), layout, "default", workspace="almond",
                  log=lambda s: None)


def test_invalid_source_stops_before_import(layout):
    signed_in()
    http = upload_api()
    http.routes = [r for r in http.routes if "process" not in r[1].pattern]
    http.on("POST", f"{API}/beta/upload-sessions/s1/process",
            {"sessionId": "s1", "report": {"unfinished": False, "problems": []},
             "source": {"tag": "InvalidImportSource",
                        "contents": [{"tag": "MissingFiles", "contents": ["KiCAD", ["SchematicFile"]]}]}})
    with pytest.raises(SystemExit, match="SchematicFile"):
        ch.upload(ch.CircuitHub(http=http, sleep=lambda s: None), layout, "default", workspace="almond",
                  classification={"tag": "NotExportControlled"}, log=lambda s: None)
    assert not http.made("POST", "/import")


# ------------------------------------------------------------- after upload

BOM = {
    "revisionId": 501,
    "summary": {"total": 4, "resolved": 2, "unresolved": 1, "notFitted": 0, "errored": 0},
    "bomLines": [
        {"id": 1, "status": "resolved", "spec": {"mpn": "RC0603FR-0710KL"},
         "placements": [{"ref": "R1", "dnp": False}, {"ref": "R2", "dnp": False}]},
        {"id": 2, "status": "resolved", "spec": {"mpn": "M12A-05PFFR-SF7003"},
         "placements": [{"ref": "J1", "dnp": False}]},
        {"id": 3, "status": "unresolved", "spec": {}, "placements": [{"ref": "FID1", "dnp": True}]},
        {"id": 4, "status": "unresolved", "spec": {"mpn": "RP2354A"}, "placements": [{"ref": "U1", "dnp": False}]},
    ],
}


def test_sync_dnp_only_touches_mismatched_placements(layout):
    http = FakeHTTP()
    http.on("GET", f"{API}/v1/projects/42/bom", BOM)
    http.on("PUT", rf"{API}/v1/bom/\d+/placements/.+/dnp", lambda call: {"dnp": call["json"]["dnp"]})
    changed = ch.sync_dnp(ch.CircuitHub(token="t", http=http), 42, ch.wanted_dnp(layout, "default"), log=lambda s: None)
    assert changed == ["J1 -> DNP"]
    put = http.made("PUT", "/placements/")[0]
    assert put["url"].endswith("/v1/bom/2/placements/J1/dnp") and put["json"] == {"dnp": True}


def test_board_settings_patch_with_expected_version():
    http = FakeHTTP()
    http.on("GET", f"{API}/v1/revisions/501/board",
            {"boardId": 9, "version": 3, "spec": {"surfaceFinish": "ENIG"}, "fabricationOrigin": "any"})
    http.on("PATCH", f"{API}/v1/revisions/501/board", {})
    ch.apply_board(ch.CircuitHub(token="t", http=http), 501, {"surfaceFinish": "ENIG"}, log=lambda s: None)
    assert http.made("PATCH", "/board")[0]["json"] == {"expectedBoardId": 9, "expectedVersion": 3, "surfaceFinish": "ENIG"}


def test_resolve_picks_single_exact_match_from_same_maker(layout):
    http = FakeHTTP()
    http.on("GET", f"{API}/v1/projects/42/bom", BOM)
    http.on("GET", f"{API}/v1/parts", {"exactMatches": [
        {"id": 77, "mpn": "RP2354A", "manufacturer": "Raspberry Pi Ltd"},
        {"id": 78, "mpn": "RP2354A", "manufacturer": "Someone Else"},
    ], "inexactMatches": []})
    http.on("PUT", f"{API}/v1/bom/4/part", {"partId": 77})
    left = ch.resolve_bom(ch.CircuitHub(token="t", http=http), 42, ch.our_parts(layout, "default"), log=lambda s: None)
    assert http.made("PUT", "/v1/bom/4/part")[0]["json"] == {"partId": 77}
    assert left == 1  # FID1 has no MPN in the design: left for a person
    assert http.made("GET", "/v1/parts")[0]["params"] == {"mpn": "RP2354A"}


def test_current_revision_warns_when_board_changed(layout):
    ch.save_project(layout, {"projectId": 42, "revisions": [
        {"revisionId": 501, "number": 1, "build": "default", "boardSha256": "old"}]})
    logged = []
    _, rev = ch.current_revision(layout, "default", log=logged.append)
    assert rev["revisionId"] == 501
    assert "re-upload" in logged[0]


# ------------------------------------------------------------------ quote

QUOTE = {
    "id": 9001, "quantity": 10, "status": "quoted", "orderable": False, "expiresAt": "2026-12-01T02:00:00Z",
    "offers": [{
        "id": 880002, "service": "priority", "shipDate": {"earliest": "2026-12-08", "latest": "2026-12-08"},
        "fabricationCountry": "US", "checkoutUrl": "https://circuithub.com/checkout/880002",
        "price": {"manufacturingTotal": "774.45", "manufacturingUnitPrice": "77.445",
                  "discounts": [{"type": "grid_proto", "label": "Grid Proto", "amount": "100.00"}]},
    }],
    "blockers": [{"code": "part_not_chosen", "bomLineIds": [4]}],
    "designFeedback": [{"type": "grid_proto", "summary": "Not eligible", "reasons": ["has THT parts"]}],
    "manualQuoteReasons": [],
}


def test_quote_report_names_blockers_by_designator():
    text = "\n".join(ch.quote_report(QUOTE, BOM))
    assert "880002" in text and "$774.45" in text and "2026-12-08" in text
    assert "checkout: https://circuithub.com/checkout/880002" in text
    assert "blocker part_not_chosen: U1 [RP2354A]" in text
    assert "has THT parts" in text


def test_quotes_csv(tmp_path):
    out = tmp_path / "q.csv"
    ch.write_quotes_csv([QUOTE], out)
    rows = list(csv.DictReader(out.open()))
    assert rows[0]["offer"] == "880002" and rows[0]["manufacturing_total"] == "774.45"


def test_classification_body():
    assert ch.classification_body("NotExportControlled") == {"tag": "NotExportControlled"}
    assert ch.classification_body("ECCN", "5A992") == {"tag": "ECCN", "contents": "5A992"}
    with pytest.raises(SystemExit):
        ch.classification_body("ECCN")
    with pytest.raises(SystemExit):
        ch.classification_body("ITAR")


def test_bom_columns_assumption_is_one_readable_line():
    item = {"tag": "BomColumnsRead", "contents": {"file": {"filename": "default-bom.csv"}, "header": {"header": {
        "dnp": {"content": "DNP", "index": 7}, "fitted": None,
        "manufacturerPartNumber": {"content": "Manufacturer Part Number", "index": 4}}}}}
    assert ch.describe_assumption(item) == (
        "default-bom.csv: read columns DNP->dnp, Manufacturer Part Number->manufacturerPartNumber"
    )


# ------------------------------------------------------------------ order

def order_api(total: str = "1902.52", orderable: bool = True, submit=None) -> FakeHTTP:
    http = FakeHTTP()
    http.on("GET", f"{API}/v1/quotes", {"quotes": [{
        "id": 9001, "revisionId": 501, "quantity": 10, "state": "current",
        "offers": [{"id": 880002, "service": "priority", "fabricationCountry": "US",
                    "shipDate": {"earliest": "2026-12-07", "latest": "2026-12-07"},
                    "price": {"manufacturingTotal": "1852.52"}}],
    }]})
    http.on("GET", f"{API}/v1/shipping-addresses",
            {"shippingAddresses": [{"id": 7, "name": "Receiving", "company": "Almond", "street1": "1 Main St",
                                    "city": "Oakland", "state": "CA", "countryCode": "US"}]})
    http.on("POST", f"{API}/v1/quotes/9001/offers/880002/shipping-options",
            {"shippingOptions": [{"id": "ups-ground", "label": "UPS Ground", "amount": "25.00"},
                                 {"id": "ups-2day", "label": "UPS 2nd Day", "amount": "50.00"}]})
    http.on("GET", f"{API}/v1/workspaces/almond/billing/payment-methods",
            {"paymentMethods": [{"id": "card_1", "type": "card", "brand": "visa", "last4": "4242", "isDefault": True},
                                {"id": "card_2", "type": "card", "brand": "amex", "last4": "1000", "isDefault": False}]})
    http.on("POST", f"{API}/v1/orders/preview",
            {"orderable": orderable, "blockers": [] if orderable else [{"code": "x", "message": "no"}],
             "price": {"manufacturingSubtotal": "1852.52", "discounts": [], "manufacturingTotal": "1852.52",
                       "shipping": "50.00", "tax": "0.00", "total": total},
             "payment": {"amountDueNow": total, "amountDueLater": "0.00", "terms": None},
             "quoteExpiresAt": "2026-12-01T02:00:00Z"})
    http.on("POST", f"{API}/v1/orders", submit or Resp(201, {"id": 555, "status": "in-progress", "quantity": 10,
                                                             "value": 1902.52, "projectName": "mantis",
                                                             "revisionNumber": 1}))
    return http


def plan(http, **kw):
    return ch.plan_order(ch.CircuitHub(token="t", http=http), "almond", 501, 880002, **kw)


def test_order_lists_shipping_options_when_none_chosen():
    with pytest.raises(SystemExit, match="ups-ground"):
        plan(order_api())


def test_preview_uses_default_card_and_only_address_and_submits_nothing():
    http = order_api()
    p = plan(http, shipping_option="ups-2day")
    assert p.body == {"quoteId": 9001, "offerId": 880002, "shippingAddressId": 7,
                      "shippingOptionId": "ups-2day", "paymentMethodId": "card_1"}
    assert http.made("POST", "/v1/orders/preview")[0]["params"] == {"workspace": "almond"}
    assert not [c for c in http.made("POST", "/v1/orders") if c["url"].endswith("/v1/orders")]
    text = "\n".join(ch.preview_report(p.preview, p.offer, 10, p.address, p.option, p.method))
    assert "TOTAL     $1,902.52" in text and "visa ending 4242" in text and "UPS 2nd Day" in text


def test_expired_offer_asks_for_a_new_quote():
    http = order_api()
    with pytest.raises(SystemExit, match="quote` again"):
        ch.plan_order(ch.CircuitHub(token="t", http=http), "almond", 501, 123, shipping_option="ups-ground")


def test_wrong_confirmed_total_places_nothing():
    http = order_api()
    p = plan(http, shipping_option="ups-ground")
    with pytest.raises(SystemExit, match="does not match"):
        ch.place_order(ch.CircuitHub(token="t", http=http), p, "1900.00")
    assert not [c for c in http.calls if c["url"].endswith("/v1/orders")]


def test_confirmed_total_places_order_with_expected_total_and_ship_date():
    http = order_api()
    p = plan(http, shipping_option="ups-ground")
    order = ch.place_order(ch.CircuitHub(token="t", http=http), p, "$1,902.52", po_number="PO-77")
    assert order["id"] == 555
    submit = [c for c in http.calls if c["url"].endswith("/v1/orders")]
    assert len(submit) == 1
    assert submit[0]["params"] == {"workspace": "almond"}
    assert submit[0]["json"]["expectedTotal"] == "1902.52"
    assert submit[0]["json"]["expectedShipDate"] == "2026-12-07"
    assert submit[0]["json"]["poNumber"] == "PO-77"


def test_server_error_on_submit_is_not_retried_and_says_it_may_exist():
    http = order_api(submit=Resp(503, {"code": "INTERNAL_ERROR", "error": "boom"}))
    p = plan(http, shipping_option="ups-ground")
    with pytest.raises(SystemExit, match="MAY have been placed"):
        ch.place_order(ch.CircuitHub(token="t", http=http), p, "1902.52")
    assert len([c for c in http.calls if c["url"].endswith("/v1/orders")]) == 1


def test_not_orderable_preview_cannot_be_placed():
    http = order_api(orderable=False)
    p = plan(http, shipping_option="ups-ground")
    with pytest.raises(SystemExit, match="not orderable"):
        ch.place_order(ch.CircuitHub(token="t", http=http), p, "1902.52")


def test_engineering_sign_in_gets_the_full_access_hint():
    http = order_api()
    http.routes.insert(0, ("GET", re.compile(f"{API}/v1/shipping-addresses"),
                           Resp(403, {"code": "INSUFFICIENT_SCOPE", "error": "no", "requiredScope": "ordering"})))
    with pytest.raises(SystemExit, match="login --full"):
        plan(http, shipping_option="ups-ground")


def test_full_scope_names_every_scope():
    assert set(ch.FULL_SCOPE.split()) == {"read", "design", "issues", "ordering", "billing"}
