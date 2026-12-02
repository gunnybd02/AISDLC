"""Auto: the harness's own upload of a ledger copy, tried before the model is asked. The harness holds no
login to Google Drive; it can only post the copy to an address the user set up over their own store (a small endpoint
of theirs that adds files under the store folder: the Google Apps Script of harness/ggdrive, plans 222 and 223, whose
loader.gs the user deploys once in their own Google account as the store skill says; it runs upload.gs from the
owner's merges), named in the environment by the user, never in the tree:

  HARNESS_STORE_UPLOAD_URL   the address (https)
  HARNESS_STORE_UPLOAD_KEY   the word that address asks for

The harness posts one JSON body:
  {"key", "name": the copy's Drive name, "path": [the folder names from the store folder down],
   "mime": "application/x-xz", "sha256": the file's hash, "content": the file, base64}
and reads a JSON answer in Drive's own shape:
  {"ok": true, "file": {"id", "title", "fileSize", "parentId"},
   "folders": [{"id", "title", "mimeType": "application/vnd.google-apps.folder", "parentId"}, ...]}   top folder first
so the hook's own readers keep it as they keep a model's upload (store.uploaded: the store holds the copy;
layout.placed: each folder's id, which the sessions index needs). Anything else is a failure (AutoError): no address,
not https, no answer in TIMEOUT seconds, a refusal, an answer that does not name the copy. The model then uploads the
copy with its one call (copies.due): auto first, the model as the fallback."""
from __future__ import annotations

import base64
import hashlib
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from harness.utils.contracts import Event
from harness.utils.forge import fill
from harness.utils.ledger import layout, store
from harness.utils.shapes import PlanStore

URL_ENV, KEY_ENV = "HARNESS_STORE_UPLOAD_URL", "HARNESS_STORE_UPLOAD_KEY"
TIMEOUT = 20  # seconds the Stop hook waits for the address; past it the model uploads
MOST = 1 << 20  # bytes of an answer that are read
LOCAL = ("127.0.0.1", "localhost")  # hosts taken over plain http (a test, the user's own machine)
TOOL = "mcp__harness_auto__create_file"  # the name the hook's readers see for the harness's own upload


class AutoError(Exception):
    """The harness's own upload did not put the copy in the store; its words say why, in one short line."""


def address() -> tuple[str, str]:
    """The upload address and its key, from the environment.

    Returns:
        (the address, the key), each "" when not set.
    """
    return os.environ.get(URL_ENV, "").strip(), os.environ.get(KEY_ENV, "").strip()


def configured() -> bool:
    """Whether the user set up the harness's own upload: an address and its key."""
    return all(address())


def host_of(url: str) -> str:
    """The host of an address, for words (the address itself may hold what only the user should read)."""
    return urllib.parse.urlsplit(url).hostname or ""


def status() -> str:
    """The harness's own upload in words, for store_status.

    Returns:
        One line: set up (and its host), or not set up and what the model does then.
    """
    url = address()[0]
    if configured():
        return (f"The harness's own upload: set up (host {host_of(url)}); a due backup is sent by the harness, and by "
                "the model only when that fails.")
    return (f"The harness's own upload: not set up ({URL_ENV} and {KEY_ENV} in the environment set it, for the script "
            "harness/ggdrive/loader.gs: guide('store', 'skills')), so the model uploads each due backup with one call.")


def post(url: str, body: dict[str, Any], most: int = MOST, timeout: float = TIMEOUT) -> bytes:
    """Post a JSON body to the address and give the bytes of its answer (a redirect is followed, as an Apps Script
    web app answers with one). A local address is reached with no proxy; any other goes the session's own way.

    Args:
        url: the address.
        body: the JSON body.
        most: the most bytes read of the answer.
        timeout: the seconds the address may take.

    Returns:
        At most that many bytes of the answer.

    Raises:
        OSError: the address did not answer (urllib.error.URLError and a timeout are OSError).
    """
    request = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"),
                                     headers={"Content-Type": "application/json"}, method="POST")
    handlers = [urllib.request.ProxyHandler({})] if host_of(url) in LOCAL else []
    with urllib.request.build_opener(*handlers).open(request, timeout=timeout) as answer:
        return answer.read(most)


def send(body: dict[str, Any], most: int = MOST, timeout: float = TIMEOUT) -> dict[str, Any]:
    """Send one copy to the address the user set up.

    Args:
        body: the JSON body without its key (name, path, mime, sha256, content; or an action of the script).
        most: the most bytes read of the answer (a read of a copy needs more).
        timeout: the seconds the address may take (an upload's TIMEOUT; a store read needs more).

    Returns:
        The address's answer, read as JSON: {"ok": true, "file": {...}, "folders": [...]}.

    Raises:
        AutoError: no address or key, an address that is not https (plain http only for a local host), no answer,
            an answer that is not JSON, or one that says no.
    """
    url, key = address()
    if not url or not key:
        raise AutoError("no upload address is set")
    parts = urllib.parse.urlsplit(url)
    if parts.scheme != "https" and not (parts.scheme == "http" and host_of(url) in LOCAL):
        raise AutoError("the upload address is not https")
    try:
        answer = json.loads(post(url, {"key": key, **body}, most, timeout).decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        raise AutoError(f"the upload address answered {e.code}") from e
    except OSError as e:
        raise AutoError(f"the upload address did not answer ({type(e).__name__})") from e
    except ValueError as e:
        raise AutoError("the upload address did not answer in JSON") from e
    if not isinstance(answer, dict) or not answer.get("ok"):
        said = str(answer.get("error") or "") if isinstance(answer, dict) else ""
        raise AutoError(("the upload address refused: " + said[:120]) if said else "the upload address refused")
    return answer


def index_call(rows: list[tuple[str, str]]) -> tuple[str, list[tuple[str, str]]]:
    """Send this session's rows of the session list to the script, or read the list with no rows: the script
    merges them into the one sessions.csv at the store's top, in place, under its lock.

    Args:
        rows: (name, folder id) of the rows to keep; [] to read only.

    Returns:
        (the sessions.csv file's Drive id, "" when the store holds none; the rows it holds now, in order).

    Raises:
        AutoError: the address failed (send), or its answer holds no session list (a script older than plan 223
            answers that the body is no ledger copy).
    """
    answer = send({"action": "index", "rows": [[str(n), str(f)] for n, f in rows]})
    held, file = answer.get("rows"), answer.get("file") if isinstance(answer.get("file"), dict) else {}
    if not isinstance(held, list) or not all(isinstance(r, list) and len(r) == 2 for r in held):
        raise AutoError("the upload address's answer holds no session list")
    fid = str(file.get("id") or "")
    if rows and not fid:
        raise AutoError("the upload address kept no session list")
    return fid, [(str(n), str(f)) for n, f in held]


def upload(port: PlanStore, sid: str, tag: str, cwd: str) -> None:
    """Send the copy behind a kept upload call (utils/forge/fill.py) by the harness itself, and keep the answer as the
    hook keeps a model's upload: the store holds the copy, and each folder of its path is known.

    Args:
        port: the ledger port.
        sid: the session the copy is of.
        tag: the fill tag of the copy's kept create_file call (copies.made).
        cwd: the session's working folder, where the copy's file is.

    Raises:
        AutoError: the call is not kept or names no path, its file is gone or changed, the address failed (send), or
            its answer does not name the copy.
    """
    found = fill.TAG.match(tag or "")
    row = fill.kept(port, found["code"]) if found else None
    call = (row or {}).get("call") or {}
    parent, ref = call.get("parentId"), fill.REF.match(str(call.get("base64Content") or ""))
    if not isinstance(parent, dict) or not isinstance(parent.get("storePath"), list) or not ref:
        raise AutoError("the copy's call names no store path or no file")
    try:
        data = Path(ref["path"]).read_bytes()
    except OSError as e:
        raise AutoError("the copy's file is missing") from e
    if hashlib.sha256(data).hexdigest() != ref["sha"]:
        raise AutoError("the copy's file changed since it was made")
    answer = send({"name": call["title"], "path": [str(n) for n in parent["storePath"]],
                   "mime": call.get("contentMimeType") or "", "sha256": ref["sha"],
                   "content": base64.b64encode(data).decode("ascii")})
    for shown in answer.get("folders") or []:  # top first: each level's parent is kept before it
        layout.placed(port, Event("PostToolUse", TOOL, {}, sid, cwd, {"files": [shown]}))
    held = answer.get("file") if isinstance(answer.get("file"), dict) else {}
    said = store.uploaded(port, Event("PostToolUse", TOOL, {"title": call["title"],
                                                              "base64Content": call["base64Content"]}, sid, cwd,
                                      {**held, "title": held.get("title") or held.get("name") or ""}))
    if not any(line.startswith("The store holds copy") for line in said):
        raise AutoError(said[0][:160] if said else "the upload address's answer does not name the copy")
    fill.used(port, found["code"])
