"""CircuitHub fabrication + assembly through its API (cs circuithub ...).

CircuitHub (https://api.circuithub.com/docs) quotes and builds assembled
boards from uploaded design files. This module covers the design side of
that workflow:

  sign in      OAuth 2.1 authorization code + PKCE, loopback redirect.
               CircuitHub has no API keys; access tokens last an hour and
               refresh tokens rotate on every use, so refreshes are
               serialised with a lock file.
  upload       the fab package `cs pcb fab` wrote (IPC-2581, or the KiCad
               sources) plus a BOM CSV in CircuitHub's column names, as a new
               project or a new revision of the design's project
  after upload mark DNP / no-MPN placements not fitted and apply the board
               settings the layout records (ENIG by default)
  status/bom   import status, BOM lines CircuitHub could not resolve, and
               choosing a CircuitHub part for them by our MPN
  quote        quotes at the quantities asked, offers with ship dates,
               prices, blockers (named by designator) and checkout links

  order        preview an offer with shipping, tax and payment, then place
               it only when re-run with that exact total (--confirm-total).
               Needs a Full access sign-in (`login --full`). Order
               submissions are not idempotent, so a failed submit is never
               retried: the order list is checked instead.

Each offer's `checkoutUrl` remains the way to order from the browser.

State:
  ~/.circuit_synth/circuithub.json   sign-in (client id, tokens), mode 0600
  <layout_dir>/circuithub.json       the design's CircuitHub project:
                                     workspace, project id, export
                                     classification, board settings, and
                                     the revisions uploaded (commit it)

`CIRCUITHUB_TOKEN` in the environment overrides the stored sign-in (e.g.
`CIRCUITHUB_TOKEN=$(circuithub auth token)` from CircuitHub's own CLI).
`CIRCUITHUB_API_URL` / `CIRCUITHUB_LOGIN_URL` override the endpoints.
"""

from __future__ import annotations

import base64
import contextlib
import csv
import fcntl
import hashlib
import http.server
import json
import os
import secrets
import tempfile
import threading
import time
import urllib.parse
import webbrowser
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any, Callable, Iterator

import requests

STATE_DIR = Path.home() / ".circuit_synth"
TOKEN_FILE = STATE_DIR / "circuithub.json"
LOCK_FILE = STATE_DIR / "circuithub.lock"
PROJECT_FILE = "circuithub.json"

# The sign-in page offers only the access levels whose scopes all fall inside
# the requested scope: "read design issues" is exactly Engineering (uploads,
# BOM edits, quotes). "read design" alone offers only Read only.
DEFAULT_SCOPE = "read design issues"
# Naming every scope offers Full access (adds ordering + billing: shipping
# addresses, order preview/placement, payment methods).
FULL_SCOPE = "read design issues ordering billing"
CLIENT_NAME = "circuit-synth"
REDIRECT_PATH = "/callback"
DEFAULT_PORT = 8765

# Applied to every new revision unless the layout's circuithub.json says
# otherwise. ENIG is the repo-wide finish rule (fine-pitch and QFN parts).
DEFAULT_BOARD = {"surfaceFinish": "ENIG"}

EXPORT_CLASSIFICATIONS = ("NotExportControlled", "EAR99", "ECCN")


def api_url() -> str:
    return os.environ.get("CIRCUITHUB_API_URL", "https://api.circuithub.com").rstrip("/")


def login_url() -> str:
    return os.environ.get("CIRCUITHUB_LOGIN_URL", "https://app.circuithub.com").rstrip("/")


class CircuitHubError(RuntimeError):
    """An API refusal: HTTP status, CircuitHub's error code, and the body."""

    def __init__(self, status: int, code: str, message: str, body: Any = None) -> None:
        super().__init__(f"{status} {code}: {message}" if code else f"{status}: {message}")
        self.status = status
        self.code = code
        self.body = body


def _error(resp: requests.Response) -> CircuitHubError:
    try:
        body = resp.json()
    except ValueError:
        return CircuitHubError(resp.status_code, "", resp.text[:500])
    if isinstance(body, dict):
        message = body.get("error") or body.get("message") or body.get("error_description") or json.dumps(body)
        return CircuitHubError(resp.status_code, body.get("code") or body.get("error", ""), message, body)
    return CircuitHubError(resp.status_code, "", json.dumps(body)[:500], body)


# ------------------------------------------------------------------ sign-in

def _read_tokens() -> dict:
    try:
        return json.loads(TOKEN_FILE.read_text())
    except (FileNotFoundError, ValueError):
        return {}


def _write_tokens(data: dict) -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    tmp = TOKEN_FILE.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as fh:
        json.dump(data, fh, indent=2)
    os.replace(tmp, TOKEN_FILE)


@contextlib.contextmanager
def _token_lock() -> Iterator[None]:
    """One refresh at a time: a reused refresh token ends the whole sign-in."""
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    with open(LOCK_FILE, "w") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(fh, fcntl.LOCK_UN)


def pkce_pair() -> tuple[str, str]:
    """(code_verifier, S256 code_challenge) per RFC 7636."""
    verifier = secrets.token_urlsafe(64)[:96]
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge


def begin_login(
    scope: str = DEFAULT_SCOPE,
    port: int = DEFAULT_PORT,
    http: requests.Session | None = None,
) -> str:
    """Register the client, store the PKCE state, and return the sign-in URL."""
    http = http or requests.Session()
    resp = http.get(f"{login_url()}/.well-known/oauth-authorization-server", timeout=30)
    if not resp.ok:
        raise _error(resp)
    meta = resp.json()

    resp = http.post(
        meta["registration_endpoint"],
        json={
            "client_name": CLIENT_NAME,
            "redirect_uris": [f"http://127.0.0.1{REDIRECT_PATH}"],
            "grant_types": ["authorization_code", "refresh_token"],
            "response_types": ["code"],
            "token_endpoint_auth_method": "none",
            "scope": scope,
        },
        timeout=30,
    )
    if not resp.ok:
        raise _error(resp)
    client_id = resp.json()["client_id"]

    verifier, challenge = pkce_pair()
    state = secrets.token_urlsafe(24)
    redirect_uri = f"http://127.0.0.1:{port}{REDIRECT_PATH}"
    params = {
        "response_type": "code",
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "state": state,
        "resource": api_url(),
        "scope": scope,
    }
    with _token_lock():
        data = _read_tokens()
        data["pending"] = {
            "issuer": meta.get("issuer", ""),
            "token_endpoint": meta["token_endpoint"],
            "revocation_endpoint": meta.get("revocation_endpoint", ""),
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "verifier": verifier,
            "state": state,
            "scope": scope,
            "created": time.time(),
        }
        _write_tokens(data)
    return f"{meta['authorization_endpoint']}?{urllib.parse.urlencode(params, quote_via=urllib.parse.quote)}"


def finish_login(callback_url: str, http: requests.Session | None = None) -> dict:
    """Redeem the code in the redirect URL CircuitHub sent the browser to."""
    http = http or requests.Session()
    query = urllib.parse.parse_qs(urllib.parse.urlparse(callback_url.strip()).query)
    get = lambda key: (query.get(key) or [""])[0]  # noqa: E731

    with _token_lock():
        data = _read_tokens()
        pending = data.get("pending")
        if not pending:
            raise SystemExit("no sign-in in progress; run `cs circuithub login` first")
        if get("error"):
            raise SystemExit(f"sign-in refused: {get('error')} {get('error_description')}".strip())
        if get("state") != pending["state"]:
            raise SystemExit("redirect state does not match this sign-in; start again with `cs circuithub login`")
        if pending.get("issuer") and get("iss") and get("iss") != pending["issuer"]:
            raise SystemExit(f"redirect came from {get('iss')!r}, expected {pending['issuer']!r}")
        if not get("code"):
            raise SystemExit("redirect URL has no code")

        resp = http.post(
            pending["token_endpoint"],
            data={
                "grant_type": "authorization_code",
                "code": get("code"),
                "redirect_uri": pending["redirect_uri"],
                "client_id": pending["client_id"],
                "code_verifier": pending["verifier"],
                "resource": api_url(),
            },
            timeout=30,
        )
        if not resp.ok:
            raise _error(resp)
        tokens = resp.json()
        data = {
            "issuer": pending.get("issuer", ""),
            "token_endpoint": pending["token_endpoint"],
            "revocation_endpoint": pending.get("revocation_endpoint", ""),
            "client_id": pending["client_id"],
            "scope": tokens.get("scope") or pending["scope"],
            "access_token": tokens["access_token"],
            "refresh_token": tokens.get("refresh_token", ""),
            "expires_at": time.time() + int(tokens.get("expires_in", 3600)),
        }
        _write_tokens(data)
    missing = set(pending["scope"].split()) - set(data["scope"].split())
    if missing:
        print(
            f"warning: CircuitHub granted '{data['scope']}' without '{' '.join(sorted(missing))}' "
            "; uploads and quotes need 'design'. Sign in again with `cs circuithub login` "
            "(default scope: Engineering) and choose Engineering on the sign-in page"
        )
    return data


def wait_for_redirect(port: int, timeout: float) -> str | None:
    """Serve one loopback redirect; return its full URL, or None on timeout."""
    result: dict[str, str] = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            if not self.path.startswith(REDIRECT_PATH):
                self.send_response(404)
                self.end_headers()
                return
            result["url"] = f"http://127.0.0.1:{port}{self.path}"
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(b"<p>circuit-synth is signed in to CircuitHub. You can close this tab.</p>")

        def log_message(self, *args: Any) -> None:
            pass

    server = http.server.HTTPServer(("127.0.0.1", port), Handler)
    server.timeout = 1.0
    deadline = time.time() + timeout
    try:
        while "url" not in result and time.time() < deadline:
            server.handle_request()
    finally:
        server.server_close()
    return result.get("url")


def refresh(force: bool = False, http: requests.Session | None = None) -> str:
    """A valid access token, refreshing (rotation-safe) when near expiry."""
    http = http or requests.Session()
    with _token_lock():
        data = _read_tokens()  # re-read under the lock: another process may have refreshed
        if not data.get("access_token"):
            raise SystemExit("not signed in to CircuitHub; run `cs circuithub login`")
        if not force and data.get("expires_at", 0) - time.time() > 60:
            return data["access_token"]
        if not data.get("refresh_token"):
            raise SystemExit("CircuitHub sign-in expired; run `cs circuithub login`")
        resp = http.post(
            data["token_endpoint"],
            data={
                "grant_type": "refresh_token",
                "refresh_token": data["refresh_token"],
                "client_id": data["client_id"],
            },
            timeout=30,
        )
        if resp.status_code in (400, 401):
            err = _error(resp)
            if (err.body or {}).get("error") in ("invalid_grant", "invalid_client"):
                raise SystemExit(
                    "CircuitHub ended this sign-in (disconnected, or unused for 90 days); "
                    "run `cs circuithub login`"
                )
            raise err
        if not resp.ok:
            raise _error(resp)
        tokens = resp.json()
        # The old refresh token is dead from here on: save the new pair first.
        data["access_token"] = tokens["access_token"]
        data["refresh_token"] = tokens.get("refresh_token", data["refresh_token"])
        data["expires_at"] = time.time() + int(tokens.get("expires_in", 3600))
        _write_tokens(data)
        return data["access_token"]


def logout(http: requests.Session | None = None) -> bool:
    """Revoke the sign-in at CircuitHub and forget it locally."""
    http = http or requests.Session()
    with _token_lock():
        data = _read_tokens()
        revoked = False
        token = data.get("refresh_token") or data.get("access_token")
        if token and data.get("revocation_endpoint"):
            resp = http.post(
                data["revocation_endpoint"],
                data={"token": token, "client_id": data["client_id"]},
                timeout=30,
            )
            revoked = resp.ok
        TOKEN_FILE.unlink(missing_ok=True)
    return revoked


# ------------------------------------------------------------------- client

class CircuitHub:
    """Thin REST client: bearer auth, one refresh-and-retry on 401, 429 backoff."""

    def __init__(
        self,
        token: str | None = None,
        http: requests.Session | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.http = http or requests.Session()
        self.sleep = sleep
        self.fixed_token = token or os.environ.get("CIRCUITHUB_TOKEN") or None
        self._token: str | None = self.fixed_token

    def token(self, force_refresh: bool = False) -> str:
        if self.fixed_token:
            return self.fixed_token
        if force_refresh or not self._token:
            self._token = refresh(force=force_refresh, http=self.http)
        return self._token

    def request(
        self,
        method: str,
        path: str,
        *,
        params: dict | None = None,
        json_body: Any = None,
        timeout: float = 60,
        raw: bool = False,
    ) -> Any:
        """`path` is /v1/... or /beta/...; returns parsed JSON (None for 204)."""
        url = f"{api_url()}{path}"
        retried_auth = False
        for attempt in range(5):
            resp = self.http.request(
                method,
                url,
                params=params,
                json=json_body,
                headers={"Authorization": f"Bearer {self.token()}", "Accept": "application/json"},
                timeout=timeout,
            )
            if resp.status_code == 401 and not retried_auth and not self.fixed_token:
                retried_auth = True
                self.token(force_refresh=True)
                continue
            if resp.status_code == 429 and attempt < 4:
                self.sleep(float(resp.headers.get("Retry-After") or 5))
                continue
            break
        if not resp.ok:
            raise _error(resp)
        if raw:
            return resp
        if resp.status_code == 204 or not resp.content:
            return None
        return resp.json()

    def get(self, path: str, **kw: Any) -> Any:
        return self.request("GET", path, **kw)

    def post(self, path: str, body: Any = None, **kw: Any) -> Any:
        return self.request("POST", path, json_body=body if body is not None else {}, **kw)

    def put(self, path: str, body: Any = None, **kw: Any) -> Any:
        return self.request("PUT", path, json_body=body if body is not None else {}, **kw)

    def patch(self, path: str, body: Any, **kw: Any) -> Any:
        return self.request("PATCH", path, json_body=body, **kw)

    # -- upload sessions (beta)

    def upload_files(
        self,
        workspace: str,
        classification: dict,
        files: list[Path],
        log: Callable[[str], None] = print,
    ) -> dict:
        """Open an upload session, send the files, and process it until settled."""
        session = self.post(
            f"/beta/workspaces/{urllib.parse.quote(workspace)}/upload-sessions",
            {"exportClassification": classification},
        )
        sid = session["sessionId"]
        for path in files:
            data = path.read_bytes()
            slot = self.post(
                f"/beta/upload-sessions/{sid}/uploads", {"filename": path.name, "size": len(data)}
            )
            # Presigned storage URL: no auth header, body is exactly `size` bytes.
            put = self.http.put(slot["uploadUrl"], data=data, timeout=600)
            if not put.ok:
                raise CircuitHubError(put.status_code, "UPLOAD_FAILED", f"{path.name}: {put.text[:300]}")
            log(f"  uploaded {path.name} ({len(data):,} bytes)")
        return self.process(sid)

    def process(self, sid: str, timeout: float = 600) -> dict:
        deadline = time.time() + timeout
        while True:
            session = self.post(f"/beta/upload-sessions/{sid}/process", params={"wait": 20}, timeout=90)
            report = session.get("report") or {}
            problems = report.get("problems") or []
            if not report.get("unfinished") and not any(p.get("retry") for p in problems if isinstance(p, dict)):
                return session
            if time.time() > deadline:
                raise SystemExit(f"upload session {sid} still processing after {timeout:.0f}s")
            if not report.get("unfinished"):
                self.sleep(5)

    def wait_imported(self, project_id: int, timeout: float = 900) -> dict:
        deadline = time.time() + timeout
        while True:
            status = self.get(f"/v1/projects/{project_id}/status")
            if status.get("status") != "importing":
                return status
            if time.time() > deadline:
                raise SystemExit(f"project {project_id} still importing after {timeout:.0f}s")
            self.sleep(5)


# --------------------------------------------------------- design project

def classification_body(tag: str, eccn: str = "") -> dict:
    if tag not in EXPORT_CLASSIFICATIONS:
        raise SystemExit(f"export classification must be one of {', '.join(EXPORT_CLASSIFICATIONS)}")
    if tag == "ECCN":
        if not eccn:
            raise SystemExit("--export-classification ECCN needs --eccn (e.g. 5A992)")
        return {"tag": "ECCN", "contents": eccn}
    return {"tag": tag}


def load_project(layout_dir: Path) -> dict:
    path = layout_dir / PROJECT_FILE
    return json.loads(path.read_text()) if path.exists() else {}


def save_project(layout_dir: Path, project: dict) -> None:
    (layout_dir / PROJECT_FILE).write_text(json.dumps(project, indent=2) + "\n")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check_fab_current(layout_dir: Path, build: str) -> Path:
    """The fab package must come from the board as it is now."""
    board = layout_dir / f"{build}.kicad_pcb"
    fab = layout_dir / "fab"
    copy = fab / board.name
    if not board.exists():
        raise SystemExit(f"{board} does not exist")
    if not copy.exists() or copy.read_bytes() != board.read_bytes():
        raise SystemExit(
            f"{fab} is missing or older than {board.name}; run `cs pcb fab {layout_dir} {build}` first"
        )
    return fab


def design_files(layout_dir: Path, build: str, source: str) -> list[Path]:
    """The design files CircuitHub imports (the BOM CSV is added separately)."""
    fab = check_fab_current(layout_dir, build)
    if source == "ipc2581":
        xml = fab / f"{build}.xml"
        if not xml.exists():
            raise SystemExit(f"{xml} missing; run `cs pcb fab {layout_dir} {build}`")
        return [xml]
    if source == "kicad":
        files = [layout_dir / f"{build}.kicad_pro", layout_dir / f"{build}.kicad_pcb"]
        files += sorted(layout_dir.glob("*.kicad_sch"))
        missing = [f for f in files if not f.exists()]
        if missing:
            raise SystemExit(f"missing {', '.join(str(m) for m in missing)}; run `cs build`")
        return files
    raise SystemExit(f"unknown source {source!r} (ipc2581 or kicad)")


def _tag(obj: Any) -> str:
    return obj.get("tag", "") if isinstance(obj, dict) else str(obj)


def import_blockers(session: dict) -> list[str]:
    """Why a processed session cannot be imported as-is (empty when it can)."""
    problems: list[str] = []
    source = session.get("source") or {}
    if _tag(source) != "ValidImportSource":
        for item in source.get("contents") or []:
            problems.append(json.dumps(item) if not isinstance(item, str) else item)
        if not problems:
            problems.append(json.dumps(source))
    reqs = session.get("importRequirements") or {}
    if reqs.get("confirmationsNeeded"):
        problems.append(f"drill files to confirm: {json.dumps(reqs['confirmationsNeeded'])}")
    for p in (session.get("report") or {}).get("problems") or []:
        problems.append(f"file problem: {json.dumps(p)}")
    return problems


@dataclass
class UploadResult:
    project_id: int
    revision_id: int
    revision_number: int
    web_url: str
    status: dict
    assumptions: list = field(default_factory=list)


def upload(
    hub: CircuitHub,
    layout_dir: Path,
    build: str,
    *,
    workspace: str = "",
    classification: dict | None = None,
    name: str = "",
    source: str = "ipc2581",
    fabrication_source: str = "",
    log: Callable[[str], None] = print,
) -> UploadResult:
    """Upload the build as a new CircuitHub project or a new revision of it."""
    from circuit_synth.manufacturing.bom_csv import write_circuithub_bom

    layout_dir = layout_dir.resolve()
    project = load_project(layout_dir)
    workspace = workspace or project.get("workspace", "")
    if not workspace:
        raise SystemExit("first upload of this layout: pass --workspace (see `cs circuithub workspaces`)")
    if project.get("workspace") and workspace != project["workspace"]:
        raise SystemExit(f"{PROJECT_FILE} records workspace {project['workspace']!r}, not {workspace!r}")
    classification = classification or project.get("exportClassification")
    if not classification:
        raise SystemExit(
            "first upload of this layout: pass --export-classification (decided by the person "
            "responsible for the design; CircuitHub refuses ITAR)"
        )
    if project.get("exportClassification") and classification != project["exportClassification"]:
        raise SystemExit(
            f"{PROJECT_FILE} records export classification {project['exportClassification']}; "
            "a revision must match its project's"
        )

    files = design_files(layout_dir, build, source)
    with tempfile.TemporaryDirectory() as tmp:
        bom = write_circuithub_bom(layout_dir, build, Path(tmp) / f"{build}-bom.csv")
        log(f"[{build}] uploading to CircuitHub workspace {workspace} ({source})")
        session = hub.upload_files(workspace, classification, files + [bom], log=log)

    blockers = import_blockers(session)
    if blockers:
        raise SystemExit("CircuitHub cannot import these files:\n  " + "\n  ".join(blockers))
    contents = session["source"]["contents"]
    log(f"  recognised {contents.get('tool')} design, {contents.get('fabrication')}")
    for warning in contents.get("warnings") or []:
        log(f"  warn: {json.dumps(warning)}")

    reqs = session.get("importRequirements") or {}
    body: dict[str, Any] = {"validatedSourceId": contents["validatedSourceId"]}
    if project.get("projectId"):
        body["target"] = {"tag": "ExistingProject", "contents": project["projectId"]}
    else:
        body["target"] = {"tag": "NewProject", "contents": name or f"{layout_dir.parent.parent.name}"}
    if reqs.get("fabricationSourceToConfirm"):
        if not fabrication_source:
            raise SystemExit(
                f"CircuitHub asks which data to fabricate from ({json.dumps(reqs['fabricationSourceToConfirm'])}); "
                "re-run with --fabrication-source FabricationFromEdaData or FabricationFromUserGerbers"
            )
        body["fabricationSource"] = fabrication_source
    try:
        imported = hub.post(f"/beta/upload-sessions/{session['sessionId']}/import", body)
    except CircuitHubError as err:
        if err.code == "IMPORT_BLOCKED":
            raise SystemExit(f"import blocked: {json.dumps((err.body or {}).get('blockers'))}") from err
        raise

    proj = imported["project"]
    log(f"  importing {proj.get('name')} revision {proj.get('revisionNumber')} ...")
    status = hub.wait_imported(proj["projectId"])
    if status.get("status") != "complete":
        raise SystemExit(f"import failed: {json.dumps(status.get('importError') or status)}")

    project.update(
        {
            "workspace": workspace,
            "projectId": proj["projectId"],
            "projectName": proj.get("name", project.get("projectName", "")),
            "webUrl": imported.get("webUrl") or project.get("webUrl", ""),
            "exportClassification": classification,
            "source": source,
        }
    )
    project.setdefault("board", dict(DEFAULT_BOARD))
    project.setdefault("revisions", []).append(
        {
            "revisionId": proj["revisionId"],
            "number": proj["revisionNumber"],
            "build": build,
            "boardSha256": sha256(layout_dir / f"{build}.kicad_pcb"),
            "uploaded": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }
    )
    save_project(layout_dir, project)
    return UploadResult(
        project_id=proj["projectId"],
        revision_id=proj["revisionId"],
        revision_number=proj["revisionNumber"],
        web_url=project["webUrl"],
        status=status,
        assumptions=imported.get("assumptions") or [],
    )


def current_revision(layout_dir: Path, build: str, log: Callable[[str], None] = print) -> tuple[dict, dict]:
    """(project record, latest uploaded revision), warning if the board moved on."""
    project = load_project(layout_dir)
    revisions = [r for r in project.get("revisions", []) if r.get("build") == build]
    if not project.get("projectId") or not revisions:
        raise SystemExit(f"{layout_dir} has no CircuitHub upload; run `cs circuithub upload` first")
    rev = revisions[-1]
    board = layout_dir / f"{build}.kicad_pcb"
    if board.exists() and sha256(board) != rev.get("boardSha256"):
        log(f"  warn: {board.name} changed since revision {rev['number']} was uploaded; re-upload before ordering")
    return project, rev


# ---------------------------------------------------------------- DNP + BOM

def wanted_dnp(layout_dir: Path, build: str) -> set[str]:
    """Placements CircuitHub must leave unfitted: DNP parts and parts with no MPN."""
    from circuit_synth.manufacturing.bom_csv import group_parts

    circuit = json.loads((layout_dir / f"{build}.json").read_text())
    _, no_mpn, dnp = group_parts(circuit)
    return set(no_mpn) | set(dnp)


def sync_dnp(hub: CircuitHub, project_id: int, dnp: set[str], log: Callable[[str], None] = print) -> list[str]:
    """Make CircuitHub's fitted/unfitted placements match the design."""
    bom = hub.get(f"/v1/projects/{project_id}/bom")
    changed: list[str] = []
    for line in bom.get("bomLines") or []:
        for placement in line.get("placements") or []:
            ref = placement["ref"]
            want = ref in dnp
            if bool(placement.get("dnp")) != want:
                hub.put(
                    f"/v1/bom/{line['id']}/placements/{urllib.parse.quote(ref)}/dnp", {"dnp": want}
                )
                changed.append(f"{ref} -> {'DNP' if want else 'fitted'}")
    if changed:
        log(f"  DNP synced: {', '.join(changed)}")
    return changed


def apply_board(hub: CircuitHub, revision_id: int, settings: dict, log: Callable[[str], None] = print) -> dict:
    board = hub.get(f"/v1/revisions/{revision_id}/board")
    if settings:
        body = {"expectedBoardId": board["boardId"], "expectedVersion": board["version"], **settings}
        hub.patch(f"/v1/revisions/{revision_id}/board", body)
        board = hub.get(f"/v1/revisions/{revision_id}/board")
        log(f"  board settings applied: {', '.join(f'{k}={v}' for k, v in settings.items())}")
    return board


def board_summary(board: dict) -> list[str]:
    spec = board.get("spec") or {}
    lines = [
        "  board: {layers} layers, {w} x {l} mm, {t} mm, {finish}, {mask} mask / {silk} silk".format(
            layers=spec.get("numLayers"),
            w=spec.get("widthMM"),
            l=spec.get("lengthMM"),
            t=spec.get("selectedThicknessMM") or spec.get("materialThicknessMm"),
            finish=spec.get("surfaceFinish"),
            mask=spec.get("selectedSolderMaskColor"),
            silk=spec.get("selectedSilkscreenColor"),
        ),
        f"  fabrication origin: {board.get('fabricationOrigin')}",
    ]
    for msg in board.get("messages") or []:
        lines.append(f"  board message: {msg if isinstance(msg, str) else json.dumps(msg)}")
    return lines


def line_label(line: dict) -> str:
    refs = ",".join(p["ref"] for p in line.get("placements") or [])
    spec = line.get("spec") or {}
    mpn = spec.get("mpn") or spec.get("manufacturerPartNumber") or ""
    chosen = [a.get("part", {}).get("mpn") for a in line.get("approvedParts") or []]
    return f"{refs} [{mpn or '/'.join(filter(None, chosen)) or 'no MPN'}]"


def bom_report(hub: CircuitHub, project_id: int) -> tuple[dict, list[str]]:
    bom = hub.get(f"/v1/projects/{project_id}/bom")
    s = bom.get("summary") or {}
    out = [
        f"  BOM: {s.get('total')} lines - {s.get('resolved')} resolved, {s.get('unresolved')} unresolved, "
        f"{s.get('notFitted')} not fitted, {s.get('errored')} errored"
    ]
    for line in bom.get("bomLines") or []:
        if line.get("status") in ("unresolved", "error"):
            out.append(f"    {line['status']}: line {line['id']} {line_label(line)}")
    return bom, out


def our_parts(layout_dir: Path, build: str) -> dict[str, tuple[str, str]]:
    """ref -> (manufacturer, MPN) from the build's circuit JSON."""
    from circuit_synth.manufacturing.bom_csv import components

    circuit = json.loads((layout_dir / f"{build}.json").read_text())
    out = {}
    for ref, comp in components(circuit).items():
        fields = comp.get("_extra_fields") or {}
        if fields.get("Partnumber"):
            out[ref] = (fields.get("Manufacturer", ""), fields["Partnumber"])
    return out


def resolve_bom(
    hub: CircuitHub,
    project_id: int,
    parts: dict[str, tuple[str, str]],
    *,
    dry_run: bool = False,
    log: Callable[[str], None] = print,
) -> int:
    """Choose CircuitHub's part for unresolved lines by the design's MPN.

    Only an exact MPN match from the same manufacturer is chosen; anything
    ambiguous is reported for a person to pick. Returns lines left unresolved.
    """
    from circuit_synth.manufacturing.catalog import norm, same_maker

    bom = hub.get(f"/v1/projects/{project_id}/bom")
    left = 0
    for line in bom.get("bomLines") or []:
        if line.get("status") != "unresolved":
            continue
        ours = {parts[p["ref"]] for p in line.get("placements") or [] if p["ref"] in parts}
        if len(ours) != 1:
            log(f"  skip line {line['id']} {line_label(line)}: design has {len(ours)} MPNs for these refs")
            left += 1
            continue
        maker, mpn = ours.pop()
        found = hub.get("/v1/parts", params={"mpn": mpn})
        matches = [
            p for p in (found.get("exactMatches") or [])
            if norm(p.get("mpn", "")) == norm(mpn) and (not maker or same_maker(maker, p.get("manufacturer", "")))
        ]
        if len(matches) != 1:
            log(f"  line {line['id']} {line_label(line)}: {len(matches)} CircuitHub matches for {maker} {mpn}; pick by hand")
            left += 1
            continue
        part = matches[0]
        if dry_run:
            log(f"  would choose part {part['id']} ({part['manufacturer']} {part['mpn']}) for {line_label(line)}")
            continue
        hub.put(f"/v1/bom/{line['id']}/part", {"partId": part["id"]})
        log(f"  chose part {part['id']} ({part['manufacturer']} {part['mpn']}) for {line_label(line)}")
    return left


# -------------------------------------------------------------------- quote

def money(value: Any) -> str:
    if value in (None, ""):
        return "-"
    return f"${Decimal(str(value)):,.2f}"


def describe_assumption(item: Any) -> str:
    """One line for an import assumption (BomColumnsRead gets its column map)."""
    if not isinstance(item, dict):
        return str(item)
    if item.get("tag") == "BomColumnsRead":
        contents = item.get("contents") or {}
        header = (contents.get("header") or {}).get("header") or {}
        read = [f"{col['content']}->{name}" for name, col in header.items() if isinstance(col, dict)]
        name = (contents.get("file") or {}).get("filename", "BOM")
        return f"{name}: read columns {', '.join(read)}"
    return f"{item.get('tag', '?')}: {json.dumps(item.get('contents'))[:300]}"


def quote_report(quote: dict, bom: dict | None = None) -> list[str]:
    by_line = {line["id"]: line for line in (bom or {}).get("bomLines") or []}
    out = [
        f"quote {quote['id']}: qty {quote['quantity']}, status {quote.get('status')}, "
        f"orderable={quote.get('orderable')}, expires {quote.get('expiresAt')}"
    ]
    offers = quote.get("offers") or []
    if offers:
        out.append(f"  {'OFFER':>10}  {'SERVICE':<9} {'SHIPS':<23} {'ORIGIN':<6} {'TOTAL':>12} {'PER BOARD':>10}")
    for offer in offers:
        price = offer.get("price") or {}
        ship = offer.get("shipDate") or {}
        when = ship.get("earliest", "")
        if ship.get("latest") and ship.get("latest") != when:
            when = f"{when}..{ship['latest']}"
        out.append(
            f"  {offer['id']:>10}  {offer.get('service', ''):<9} {when:<23} "
            f"{offer.get('fabricationCountry') or 'any':<6} {money(price.get('manufacturingTotal')):>12} "
            f"{money(price.get('manufacturingUnitPrice')):>10}"
        )
        for disc in price.get("discounts") or []:
            out.append(f"              discount: {disc.get('label') or disc.get('type')} -{money(disc.get('amount'))}")
        if offer.get("checkoutUrl"):
            out.append(f"              checkout: {offer['checkoutUrl']}")
    if offers:
        out.append("  totals exclude shipping and tax; ship dates are CircuitHub dispatch dates")
    for blocker in quote.get("blockers") or []:
        lines = [by_line[i] for i in blocker.get("bomLineIds") or [] if i in by_line]
        named = "; ".join(line_label(line) for line in lines) or ", ".join(map(str, blocker.get("bomLineIds") or []))
        out.append(f"  blocker {blocker.get('code')}: {named}")
    for reason in quote.get("manualQuoteReasons") or []:
        out.append(f"  manual quote: {reason if isinstance(reason, str) else json.dumps(reason)}")
    for fb in quote.get("designFeedback") or []:
        out.append(f"  feedback ({fb.get('type')}): {fb.get('summary')}")
        for reason in fb.get("reasons") or []:
            out.append(f"    - {reason}")
    return out


def write_quotes_csv(quotes: list[dict], path: Path) -> None:
    with path.open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["quote", "quantity", "offer", "service", "ship_earliest", "ship_latest",
                    "origin", "manufacturing_total", "per_board", "checkout"])
        for q in quotes:
            for o in q.get("offers") or []:
                p = o.get("price") or {}
                s = o.get("shipDate") or {}
                w.writerow([q["id"], q["quantity"], o["id"], o.get("service"), s.get("earliest"),
                            s.get("latest"), o.get("fabricationCountry") or "any",
                            p.get("manufacturingTotal"), p.get("manufacturingUnitPrice"),
                            o.get("checkoutUrl", "")])


# -------------------------------------------------------------------- order

def needs_full_access(err: CircuitHubError) -> bool:
    return err.code == "INSUFFICIENT_SCOPE"


FULL_ACCESS_HINT = "this needs a Full access sign-in: run `cs circuithub login --full` and choose Full access"


def find_offer(hub: CircuitHub, revision_id: int, offer_id: int) -> tuple[dict, dict]:
    """(quote, offer) for an offer of a current quote of the revision."""
    quotes = hub.get("/v1/quotes", params={"revisionId": revision_id, "state": "current"}).get("quotes") or []
    for quote in quotes:
        for offer in quote.get("offers") or []:
            if offer.get("id") == offer_id:
                return quote, offer
    raise SystemExit(
        f"offer {offer_id} is not in a current quote of this revision (quotes expire after an hour); "
        "run `cs circuithub quote` again and use an offer id it prints"
    )


def shipping_addresses(hub: CircuitHub, workspace: str) -> list[dict]:
    return hub.get("/v1/shipping-addresses", params={"workspace": workspace}).get("shippingAddresses") or []


def payment_methods(hub: CircuitHub, workspace: str) -> list[dict]:
    """The workspace's payment methods (the reference lists the billing paths without /v1)."""
    ws = urllib.parse.quote(workspace)
    try:
        body = hub.get(f"/v1/workspaces/{ws}/billing/payment-methods")
    except CircuitHubError as err:
        if err.status != 404:
            raise
        body = hub.get(f"/workspaces/{ws}/billing/payment-methods")
    return body.get("paymentMethods") or []


def address_label(a: dict) -> str:
    parts = [a.get("name"), a.get("company"), a.get("street1"), a.get("city"), a.get("state"), a.get("countryCode")]
    return ", ".join(p for p in parts if p)


def payment_label(m: dict) -> str:
    if m.get("type") == "card" or m.get("last4"):
        return f"{m.get('brand', 'card')} ending {m.get('last4')}" + (" (default)" if m.get("isDefault") else "")
    return f"{m.get('type')} {m.get('terms', '')}".strip() + (" (default)" if m.get("isDefault") else "")


def pick(items: list[dict], wanted: Any, what: str, label: Callable[[dict], str], default: Callable[[dict], bool]) -> dict:
    """The item with id `wanted`, else the only/default one; otherwise list and stop."""
    if wanted not in (None, ""):
        for item in items:
            if str(item.get("id")) == str(wanted):
                return item
        raise SystemExit(f"no {what} with id {wanted}")
    if len(items) == 1:
        return items[0]
    defaults = [i for i in items if default(i)]
    if len(defaults) == 1:
        return defaults[0]
    if not items:
        raise SystemExit(f"no {what} saved in this CircuitHub workspace; add one on circuithub.com (Settings)")
    listing = "\n".join(f"  {i.get('id')}: {label(i)}" for i in items)
    raise SystemExit(f"choose a {what} with its option:\n{listing}")


def preview_report(preview: dict, offer: dict, quantity: int, address: dict, option: dict, method: dict) -> list[str]:
    price = preview.get("price") or {}
    payment = preview.get("payment") or {}
    ship = offer.get("shipDate") or {}
    out = [
        f"order preview: {quantity} boards, offer {offer['id']} ({offer.get('service')}, "
        f"{offer.get('fabricationCountry') or 'any'} fab, dispatch {ship.get('earliest')}"
        + (f"..{ship['latest']}" if ship.get("latest") and ship.get("latest") != ship.get("earliest") else "") + ")",
        f"  ship to:   {address_label(address)}",
        f"  shipping:  {option.get('label')} {money(option.get('amount'))}",
        f"  payment:   {payment_label(method)}",
        f"  manufacturing {money(price.get('manufacturingSubtotal'))}",
    ]
    for d in price.get("discounts") or []:
        out.append(f"  discount  {d.get('label') or d.get('type')} -{money(d.get('amount'))}")
    out += [
        f"  shipping  {money(price.get('shipping'))}",
        f"  tax       {money(price.get('tax'))}" + (f" ({preview['taxStatus']})" if preview.get("taxStatus") else ""),
        f"  TOTAL     {money(price.get('total'))}  (due now {money(payment.get('amountDueNow'))}"
        + (f", later {money(payment.get('amountDueLater'))}" if payment.get("amountDueLater") not in (None, "0", "0.00") else "")
        + ")",
        f"  quote expires {preview.get('quoteExpiresAt')}",
    ]
    for b in preview.get("blockers") or []:
        out.append(f"  blocker {b.get('code')}: {b.get('message')}")
    return out


@dataclass
class OrderPlan:
    workspace: str
    quote: dict
    offer: dict
    address: dict
    option: dict
    method: dict
    preview: dict

    @property
    def body(self) -> dict:
        return {
            "quoteId": self.quote["id"],
            "offerId": self.offer["id"],
            "shippingAddressId": self.address["id"],
            "shippingOptionId": self.option["id"],
            "paymentMethodId": self.method.get("id"),
        }

    @property
    def total(self) -> str:
        return str((self.preview.get("price") or {}).get("total"))


def plan_order(
    hub: CircuitHub,
    workspace: str,
    revision_id: int,
    offer_id: int,
    *,
    address_id: Any = None,
    shipping_option: Any = None,
    payment_method: Any = None,
) -> OrderPlan:
    """Resolve the order's selections and preview it (creates and charges nothing)."""
    quote, offer = find_offer(hub, revision_id, offer_id)
    try:
        address = pick(shipping_addresses(hub, workspace), address_id, "shipping address (--address)",
                       address_label, lambda a: bool(a.get("isDefault")))
        options = hub.post(
            f"/v1/quotes/{quote['id']}/offers/{offer['id']}/shipping-options",
            {"shippingAddressId": address["id"]},
        ).get("shippingOptions") or []
        if shipping_option in (None, ""):
            listing = "\n".join(f"  {o['id']}: {o.get('label')} {money(o.get('amount'))}" for o in options)
            raise SystemExit(f"choose a shipping option with --shipping:\n{listing}")
        option = pick(options, shipping_option, "shipping option (--shipping)", lambda o: o.get("label", ""), lambda o: False)
        method = pick(payment_methods(hub, workspace), payment_method, "payment method (--payment)",
                      payment_label, lambda m: bool(m.get("isDefault")))
        plan = OrderPlan(workspace, quote, offer, address, option, method, {})
        plan.preview = hub.post("/v1/orders/preview", plan.body, params={"workspace": workspace}, timeout=120)
    except CircuitHubError as err:
        if needs_full_access(err):
            raise SystemExit(FULL_ACCESS_HINT) from err
        raise
    return plan


def place_order(
    hub: CircuitHub,
    plan: OrderPlan,
    confirm_total: str,
    *,
    po_number: str = "",
) -> dict:
    """Submit the previewed order, only for the exact total the person confirmed.

    Never retried: CircuitHub order submissions are not idempotent. On a
    timeout or server error the caller must list orders before trying again.
    """
    if not plan.preview.get("orderable"):
        raise SystemExit("CircuitHub says this order is not orderable (see blockers above)")
    try:
        if Decimal(str(confirm_total).replace("$", "").replace(",", "")) != Decimal(plan.total):
            raise SystemExit(f"--confirm-total {confirm_total} does not match the previewed total {plan.total}; nothing ordered")
    except ArithmeticError as err:
        raise SystemExit(f"--confirm-total {confirm_total!r} is not an amount") from err
    body = {**plan.body, "expectedTotal": plan.total}
    if (plan.offer.get("shipDate") or {}).get("earliest"):
        body["expectedShipDate"] = plan.offer["shipDate"]["earliest"]
    if po_number:
        body["poNumber"] = po_number
    try:
        resp = hub.http.request(
            "POST",
            f"{api_url()}/v1/orders",
            params={"workspace": plan.workspace},
            json=body,
            headers={"Authorization": f"Bearer {hub.token()}", "Accept": "application/json"},
            timeout=180,
        )
    except requests.RequestException as err:
        raise SystemExit(
            f"order submit did not complete ({err.__class__.__name__}); it MAY have been placed. "
            "Do not resubmit: check `cs circuithub orders` first"
        ) from err
    if resp.status_code >= 500:
        raise SystemExit(
            f"order submit failed with {resp.status_code}; it MAY have been placed. "
            "Do not resubmit: check `cs circuithub orders` first"
        )
    if not resp.ok:
        err = _error(resp)
        if needs_full_access(err):
            raise SystemExit(FULL_ACCESS_HINT) from err
        hints = {
            "TOTAL_CHANGED": "the total changed since the preview; preview again",
            "SHIP_DATE_CHANGED": "the ship date changed; quote and preview again",
            "QUOTE_EXPIRED": "the quote expired; quote and preview again",
            "ORDER_NOT_ORDERABLE": "CircuitHub will not take this order (see the preview's blockers)",
            "PAYMENT_FAILED": "the payment method was declined; nothing was ordered",
        }
        raise SystemExit(f"order refused: {err}" + (f" - {hints[err.code]}" if err.code in hints else ""))
    return resp.json()


def record_order(layout_dir: Path, order: dict, plan: OrderPlan) -> None:
    project = load_project(layout_dir)
    project.setdefault("orders", []).append(
        {
            "orderId": order.get("id"),
            "revisionId": plan.quote.get("revisionId"),
            "quantity": plan.quote.get("quantity"),
            "offer": plan.offer.get("service"),
            "total": plan.total,
            "poNumber": order.get("poNumber") or "",
            "placed": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }
    )
    save_project(layout_dir, project)


def order_line(o: dict) -> str:
    when = o.get("shippedDate") or o.get("estimatedShippingDate") or o.get("quotedShippingDate") or ""
    track = f" tracking {o['trackingNumber']}" if o.get("trackingNumber") else ""
    return (
        f"{o.get('id'):>8}  {o.get('status', ''):<12} {o.get('projectName', '')} rev {o.get('revisionNumber')} "
        f"x{o.get('quantity')}  {money(o.get('value'))}  {o.get('paymentStatus', '')}  ship {when}{track}"
    )


def login_flow(scope: str, port: int, listen: bool, timeout: float, log: Callable[[str], None] = print) -> bool:
    """Interactive sign-in; returns True when signed in."""
    url = begin_login(scope=scope, port=port)
    log("Open this URL to sign in to CircuitHub:\n")
    log(f"  {url}\n")
    if not listen:
        log("After approving, the browser lands on a 127.0.0.1 page (it may fail to load on a")
        log("remote machine). Copy that page's full URL and run:")
        log("  cs circuithub login --finish '<url>'")
        return False
    with contextlib.suppress(Exception):
        threading.Thread(target=webbrowser.open, args=(url,), daemon=True).start()
    log(f"Waiting up to {timeout:.0f}s for the redirect on 127.0.0.1:{port} ...")
    log("(On a remote machine: forward the port with `ssh -L "
        f"{port}:127.0.0.1:{port}`, or copy the redirect URL from the browser and run")
    log("`cs circuithub login --finish '<url>'` in another shell.)")
    redirect = wait_for_redirect(port, timeout)
    if not redirect:
        if _read_tokens().get("access_token") and not _read_tokens().get("pending"):
            return True  # finished from another shell
        log("timed out; finish with `cs circuithub login --finish '<url>'`")
        return False
    finish_login(redirect)
    return True
