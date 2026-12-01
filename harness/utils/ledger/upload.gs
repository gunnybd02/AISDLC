/**
 * AISDLC harness: the store's own upload (plan 222), a Google Apps Script of the user's own Google account.
 *
 * The harness (harness/utils/ledger/auto.py, plan 219) posts one ledger copy as JSON:
 *   {key, name, path, mime, sha256, content}
 *   name: the copy's Drive name; path: the folder names from the store folder down; content: the file, base64.
 * This script saves it under the store folder: each folder of the path is the oldest of that exact name under its
 * parent (as the harness's own folder finds take it, plans 216 and 217), or a new one. It answers in Drive's shape,
 * which the harness keeps as it keeps a model's upload:
 *   {ok: true, file: {id, title, fileSize, parentId}, folders: [{id, title, mimeType, parentId}, ...]}
 * or {ok: false, error}. It only adds ledger copies: it never reads, changes, moves or deletes a file (the store only
 * grows). One lock is held per upload, so two sessions uploading at once never make two folders of one name.
 *
 * Set up (the store skill gives each step):
 *   Project Settings > Script Properties:
 *     STORE_FOLDER  the store folder's Drive id (the environment's HARNESS_DRIVE_FOLDER)
 *     KEY           a long word of your own, also put in the environment's HARNESS_STORE_UPLOAD_KEY
 *   Deploy > New deployment > Web app: Execute as Me, Who has access Anyone.
 *   Its address (ending /exec) goes in the environment's HARNESS_STORE_UPLOAD_URL.
 * Opening the address in a browser answers "AISDLC store upload: ready".
 */

var COPY_NAME = /^(plan|parent|child|session)-[a-z-]+-\d{4}-\d{2}-\d{2}-\d{4}-\d+\.db\.(xz|gz)$/;
var FOLDER_NAME = /^[A-Za-z0-9][A-Za-z0-9_.-]{0,99}$/;
var MIMES = ['application/x-xz', 'application/gzip'];
var DEEPEST = 6;
var FOLDER_MIME = 'application/vnd.google-apps.folder';
var WAIT_MS = 15000;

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
  var why = problem(body);
  if (why) {
    return answer({ok: false, error: why});
  }
  var bytes = Utilities.base64Decode(body.content);
  if (hex(Utilities.computeDigest(Utilities.DigestAlgorithm.SHA_256, bytes)) !== body.sha256) {
    return answer({ok: false, error: 'the content does not match its sha256'});
  }
  var lock = LockService.getScriptLock();
  lock.waitLock(WAIT_MS);
  try {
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
  } finally {
    lock.releaseLock();
  }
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
