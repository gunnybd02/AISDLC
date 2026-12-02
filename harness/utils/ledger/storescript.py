"""The store read through the user's own script (ggdrive/upload.gs, actions list and get), with the address and key the
harness's own upload already has (auto.py). No model call: the listing is kept as a load listing, as the Drive
search's pages are (storeplans), and each copy read is checked against its sha256 and joined into the memory, its
Drive id kept, as a download the hook caught is (fetch.caught). Reads only: the script changes nothing in the store."""
from __future__ import annotations

import base64
import hashlib
import json
import tempfile
import time
import uuid
from pathlib import Path
from harness.utils.ledger import auto, storeplans
from harness.utils.ledger.join import join, keep_drive, took
from harness.utils.shapes import PlanStore

COPY_MOST = 64 << 20  # bytes of one copy's answer that are read: a copy in base64 and its JSON
LIST_WAIT = 300  # seconds a store listing may take: 505 copies under 133 plan folders took 104 s
COPY_WAIT = 120  # seconds one copy read may take


class ScriptError(Exception):
    """The script did not list or read: why."""


def ready() -> bool:
    """Whether the user's script is set up (its address and key are in the environment)."""
    return auto.configured()


def listing(port: PlanStore, sid: str) -> tuple[int, int]:
    """List the store through the script and keep it as a whole, fresh load listing.

    Returns:
        (ledger copies the store shows, those not kept before).

    Raises:
        ScriptError: the script did not answer a listing.
    """
    try:
        answer = auto.send({"action": "list"}, timeout=LIST_WAIT)
    except auto.AutoError as e:
        raise ScriptError(str(e)) from e
    files = answer.get("files")
    if not isinstance(files, list):
        raise ScriptError("the script's listing holds no files")
    found, size = storeplans.found_in([f for f in files if isinstance(f, dict)])
    copies = sum(1 for f in found if f[0] in (storeplans.COPY, storeplans.OLD))
    page = {"next": "", "files": copies, "bytes": size, "first": True, "via": "script"}
    new = storeplans.keep(port, found, sid)
    storeplans.keep(port, [(storeplans.PAGE_NOTE, "load", uuid.uuid4().hex, json.dumps(page))], sid)
    return copies, sum(1 for n in new if n[0] in (storeplans.COPY, storeplans.OLD))


def fetch(port: PlanStore, items: list[dict[str, str]], budget_s: float = 60.0) -> list[str]:
    """Read each copy through the script, check its sha256, join it into the memory and keep its Drive id; stop once
    budget_s seconds have gone.

    Args:
        port: the ledger port (the memory lies beside its ledger).
        items: the copies, [{id, title}].
        budget_s: the seconds one call may take.

    Returns:
        One line per copy read: what the join said, or why it was not joined.
    """
    lines, start = [], time.monotonic()
    for item in items:
        if time.monotonic() - start > budget_s:
            break
        title = item.get("title", "")
        try:
            answer = auto.send({"action": "get", "id": item["id"]}, COPY_MOST, timeout=COPY_WAIT)
            data = base64.b64decode(str(answer.get("content") or ""), validate=True)
        except (auto.AutoError, ValueError) as e:
            lines.append(f"{title}: not read ({e})")
            continue
        if hashlib.sha256(data).hexdigest() != str(answer.get("sha256") or ""):
            lines.append(f"{title}: not joined (its bytes do not match the sha256 the script gave)")
            continue
        lines.append(f"{title}: {join_bytes(port, item['id'], title, data)}")
    return lines


def join_bytes(port: PlanStore, file_id: str, title: str, data: bytes) -> str:
    """Join one copy's bytes into the memory and keep its Drive id when every row was taken; what the join said."""
    suffix = ".db.xz" if title.endswith(".xz") else ".db.gz" if title.endswith(".gz") else ".db"
    with tempfile.TemporaryDirectory(dir=Path(port.path).parent) as folder:
        path = Path(folder) / f"copy{suffix}"
        path.write_bytes(data)
        said = join(port.path, [str(path)])
    if said and all(took(x) for x in said):
        keep_drive(port.path, file_id, title)
    return "; ".join(said) or "nothing joined"


def why(error: Exception) -> str:
    """The reason a load names when the script could not help, for the model."""
    return f"The store script could not be used ({str(error)[:160]}): the Drive calls below do the same."
