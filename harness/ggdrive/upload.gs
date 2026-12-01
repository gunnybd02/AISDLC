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
 * or {ok: false, error}. It only adds ledger copies: it never reads, changes, moves or deletes a backup (the store only
 * grows). One lock is held per upload, so two sessions uploading at once never make two folders of one name.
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
