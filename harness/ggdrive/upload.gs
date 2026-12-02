/**
 * AISDLC harness: the store's own upload (plans 222 and 223), run in the user's own Google account.
 *
 * Not pasted into Google: the loader (loader.gs beside this file) reads this file from the repository's main, at a
 * merge the owner made, and runs it. A change merged into main reaches the user's script by itself.
 *
 * The harness (harness/utils/ledger/auto.py, plan 219) posts one ledger copy as JSON:
 *   {key, name, path, mime, sha256, content}
 *   name: the copy's Drive name; path: the folder names from the store folder down; content: the file, base64.
 * This script saves it under the store folder: each folder of the path is the oldest of that exact name under its
 * parent (as the harness's own folder finds take it, plans 216 and 217), or a new one. It answers in Drive's shape,
 * which the harness keeps as it keeps a model's upload:
 *   {ok: true, file: {id, title, fileSize, parentId}, folders: [{id, title, mimeType, parentId}, ...]}
 * or {ok: false, error}. It only adds ledger copies: it never changes, moves or deletes a backup (the store only
 * grows). One lock is held per upload, so two sessions uploading at once never make two folders of one name.
 *
 * Reads, for the harness's report load, behind the same key, changing nothing:
 *   {key, action: 'list'}      every ledger copy and plan folder under the store folder, in Drive's search shape:
 *                              {ok: true, files: [{id, title, mimeType, fileSize, parentId}, ...]}
 *   {key, action: 'get', id}   one ledger copy that lies under the store folder:
 *                              {ok: true, file: {id, title, mimeType, fileSize, parentId}, sha256, content (base64)}
 * The loader's Drive access already covers these reads: nothing new is asked of Google.
 *
 * The session list (plan 223): {key, action: 'index', rows: [[name, folder id], ...]} merges the rows into the newest
 * sessions.csv at the store's top, in place, under the same lock (a name's newest address wins; the other rows stay),
 * or makes it when there is none; with no rows it only reads. It answers {ok: true, file: {id, title, parentId} or
 * null, rows: [[name, folder id], ...]}. That one file is the one exception to the store only grows.
 *
 * Script Properties (Project Settings), read here:
 *   STORE_FOLDER  the store folder's Drive id (the environment's HARNESS_DRIVE_FOLDER)
 *   KEY           a long word of the user's own, also the environment's HARNESS_STORE_UPLOAD_KEY
 */

var COPY_NAME = /^(plan|parent|child|session)-[a-z-]+-\d{4}-\d{2}-\d{2}-\d{4}-\d+\.db\.(xz|gz)$/;
var OLD_NAME = /^[0-9a-f]{8}-[0-9a-f-]{27}__.+\.db\.(gz|xz)$/;  // a copy named the long way, before short names
var PLAN_FOLDER = /^P\d+-[a-z0-9-]*$/;
var FOLDER_NAME = /^[A-Za-z0-9][A-Za-z0-9_.-]{0,99}$/;
var MIMES = ['application/x-xz', 'application/gzip'];
var DEEPEST = 6;
var FOLDER_MIME = 'application/vnd.google-apps.folder';
var WAIT_MS = 15000;
var INDEX_NAME = 'sessions.csv';
var INDEX_HEAD = 'session,address';
var ROW_NAME = /^[^,"\r\n\s][^,"\r\n]{0,118}[^,"\r\n\s]$|^[^,"\r\n\s]$/;
var FOLDER_ID = /^[A-Za-z0-9_-]{10,}$/;
var MOST_ROWS = 200;
var LINK = 'https://drive.google.com/drive/folders/';

/** A browser's look at the address: the deployment answers. */
function doGet() {
  return ContentService.createTextOutput('AISDLC store upload: ready');
}

/** One ledger copy from the harness: checked, then saved under the store folder. */
function doPost(e) {
  var body;
  try {
    body = JSON.parse(e.postData.contents);
  } catch (err) {
    return answer({ok: false, error: 'the body is not JSON'});
  }
  var props = PropertiesService.getScriptProperties();
  var key = props.getProperty('KEY');
  var root = props.getProperty('STORE_FOLDER');
  if (!key || !root) {
    return answer({ok: false, error: 'the script has no KEY or STORE_FOLDER property'});
  }
  if (!body || body.key !== key) {
    return answer({ok: false, error: 'wrong key'});
  }
  if (body.action === 'list') {
    return answer(list(DriveApp.getFolderById(root)));
  }
  if (body.action === 'get') {
    return answer(get(root, body.id));
  }
  if (body.action === 'index') {
    var wrong = indexProblem(body.rows);
    return wrong ? answer({ok: false, error: wrong}) : locked(function () {
      return answer(index(DriveApp.getFolderById(root), body.rows));
    });
  }
  var why = problem(body);
  if (why) {
    return answer({ok: false, error: why});
  }
  var bytes = Utilities.base64Decode(body.content);
  if (hex(Utilities.computeDigest(Utilities.DigestAlgorithm.SHA_256, bytes)) !== body.sha256) {
    return answer({ok: false, error: 'the content does not match its sha256'});
  }
  return locked(function () {
    var parent = DriveApp.getFolderById(root);
    var folders = [];
    for (var i = 0; i < body.path.length; i++) {
      var folder = child(parent, body.path[i]);
      folders.push({id: folder.getId(), title: folder.getName(), mimeType: FOLDER_MIME, parentId: parent.getId()});
      parent = folder;
    }
    var file = parent.createFile(Utilities.newBlob(bytes, body.mime, body.name));
    return answer({ok: true, folders: folders, file: {id: file.getId(), title: file.getName(),
                                                      fileSize: String(file.getSize()), parentId: parent.getId()}});
  });
}

/** Every ledger copy and plan folder under the store folder, at most DEEPEST levels down. */
function list(root) {
  var files = [];
  walk(root, 0, files);
  return {ok: true, files: files};
}

/** The plan folders and ledger copies of a folder and of the folders under it, into out. */
function walk(folder, depth, out) {
  var subs = folder.getFolders();
  while (subs.hasNext()) {
    var sub = subs.next();
    if (PLAN_FOLDER.test(sub.getName())) {
      out.push({id: sub.getId(), title: sub.getName(), mimeType: FOLDER_MIME, parentId: folder.getId()});
    }
    if (depth < DEEPEST) {
      walk(sub, depth + 1, out);
    }
  }
  var found = folder.getFiles();
  while (found.hasNext()) {
    var file = found.next();
    if (isCopy(file.getName())) {
      out.push(entry(file, folder.getId()));
    }
  }
}

/** One ledger copy of the store, its bytes in base64 with their sha256; a refusal for any other file. */
function get(root, id) {
  if (typeof id !== 'string' || !FOLDER_ID.test(id)) {
    return {ok: false, error: 'the id is not a Drive id'};
  }
  var file;
  try {
    file = DriveApp.getFileById(id);
  } catch (err) {
    return {ok: false, error: 'no such file'};
  }
  var parent = isCopy(file.getName()) ? within(file, root) : '';
  if (!parent) {
    return {ok: false, error: 'not a ledger copy of the store'};
  }
  var bytes = file.getBlob().getBytes();
  return {ok: true, file: entry(file, parent), content: Utilities.base64Encode(bytes),
          sha256: hex(Utilities.computeDigest(Utilities.DigestAlgorithm.SHA_256, bytes))};
}

/** The id of the file's folder when the store folder is above it (at most DEEPEST + 1 levels up); '' otherwise. */
function within(file, root) {
  var parents = file.getParents();
  while (parents.hasNext()) {
    var first = parents.next();
    var up = first;
    for (var depth = 0; up && depth <= DEEPEST + 1; depth++) {
      if (up.getId() === root) {
        return first.getId();
      }
      var ups = up.getParents();
      up = ups.hasNext() ? ups.next() : null;
    }
  }
  return '';
}

/** Whether a name is a ledger copy's: the short name, or the long one from before. */
function isCopy(name) {
  return COPY_NAME.test(name) || OLD_NAME.test(name);
}

/** A file as Drive's search shows it. */
function entry(file, parentId) {
  return {id: file.getId(), title: file.getName(), mimeType: file.getMimeType(), fileSize: String(file.getSize()),
          parentId: parentId};
}

/** A change of the store under the script's one lock, so two posts at once never cross. */
function locked(change) {
  var lock = LockService.getScriptLock();
  lock.waitLock(WAIT_MS);
  try {
    return change();
  } finally {
    lock.releaseLock();
  }
}

/** Why a session list's rows are refused; '' when each is [a plain name, a folder id]. */
function indexProblem(rows) {
  if (!Array.isArray(rows) || rows.length > MOST_ROWS) {
    return 'rows is a list of at most ' + MOST_ROWS;
  }
  for (var i = 0; i < rows.length; i++) {
    var row = rows[i];
    if (!Array.isArray(row) || row.length !== 2 || typeof row[0] !== 'string' || !ROW_NAME.test(row[0]) ||
        row[0].toLowerCase() === 'session' || typeof row[1] !== 'string' || !FOLDER_ID.test(row[1])) {
      return 'a row is not [a plain name, a folder id]';
    }
  }
  return '';
}

/** The rows merged into the newest sessions.csv of the store folder, in place, or a new one; with none, a read. */
function index(root, rows) {
  var file = newest(root, INDEX_NAME);
  var have = file ? parse(file.getBlob().getDataAsString()) : [];
  var merged = merge(have, rows);
  if (rows.length && render(merged) !== render(have)) {
    if (file) {
      file.setContent(render(merged));
    } else {
      file = root.createFile(INDEX_NAME, render(merged), 'text/csv');
    }
  }
  return {ok: true, rows: merged,
          file: file ? {id: file.getId(), title: INDEX_NAME, parentId: root.getId()} : null};
}

/** The file of that name in a folder changed last; null for none. */
function newest(folder, name) {
  var found = folder.getFilesByName(name);
  var best = null;
  while (found.hasNext()) {
    var file = found.next();
    if (!best || file.getLastUpdated() > best.getLastUpdated()) {
      best = file;
    }
  }
  return best;
}

/** The rows of a sessions.csv: [name, folder id], in order; the head and lines with no folder are left out. */
function parse(text) {
  var rows = [];
  var lines = String(text || '').split(/\r?\n/);
  for (var i = 0; i < lines.length; i++) {
    var cut = lines[i].indexOf(',');
    var name = (cut < 0 ? lines[i] : lines[i].slice(0, cut)).trim();
    var address = cut < 0 ? '' : lines[i].slice(cut + 1).trim();
    var found = /\/folders\/([A-Za-z0-9_-]{10,})/.exec(address) || /^([A-Za-z0-9_-]{10,})$/.exec(address);
    if (name && name.toLowerCase() !== 'session' && found) {
      rows.push([name, found[1]]);
    }
  }
  return rows;
}

/** Every name once, in the order first seen; a name's newest address wins. */
function merge(have, rows) {
  var out = have.map(function (r) { return [r[0], r[1]]; });
  rows.forEach(function (row) {
    var at = out.findIndex(function (r) { return r[0] === row[0]; });
    if (at < 0) {
      out.push([row[0], row[1]]);
    } else {
      out[at][1] = row[1];
    }
  });
  return out;
}

/** A sessions.csv's text: the head, then one row per [name, folder id], its address a Drive link. */
function render(rows) {
  return [INDEX_HEAD].concat(rows.map(function (r) { return r[0] + ',' + LINK + r[1]; })).join('\n') + '\n';
}

/** Why a body is no ledger copy this script adds; '' when it is one. */
function problem(body) {
  if (typeof body.name !== 'string' || !COPY_NAME.test(body.name)) {
    return 'the name is not a ledger copy\'s';
  }
  if (!Array.isArray(body.path) || body.path.length < 1 || body.path.length > DEEPEST) {
    return 'the path is 1 to ' + DEEPEST + ' folder names';
  }
  for (var i = 0; i < body.path.length; i++) {
    if (typeof body.path[i] !== 'string' || !FOLDER_NAME.test(body.path[i])) {
      return 'a folder name of the path is not a plain name';
    }
  }
  if (MIMES.indexOf(body.mime) < 0) {
    return 'the mime is not a ledger copy\'s';
  }
  if (typeof body.sha256 !== 'string' || !/^[0-9a-f]{64}$/.test(body.sha256) || typeof body.content !== 'string') {
    return 'the sha256 or the content is missing';
  }
  return '';
}

/** The folder of that exact name under a parent: the oldest when there are several, else a new one. */
function child(parent, name) {
  var found = parent.getFoldersByName(name);
  var oldest = null;
  while (found.hasNext()) {
    var folder = found.next();
    if (!oldest || folder.getDateCreated() < oldest.getDateCreated()) {
      oldest = folder;
    }
  }
  return oldest || parent.createFolder(name);
}

/** A digest's bytes (signed, as Apps Script gives them) as lowercase hex. */
function hex(bytes) {
  var out = '';
  for (var i = 0; i < bytes.length; i++) {
    out += ('0' + ((bytes[i] + 256) % 256).toString(16)).slice(-2);
  }
  return out;
}

/** The JSON answer. */
function answer(value) {
  return ContentService.createTextOutput(JSON.stringify(value)).setMimeType(ContentService.MimeType.JSON);
}
