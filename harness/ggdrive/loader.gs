/**
 * AISDLC harness: the loader of the store's upload script (plan 223). The only Google Apps Script code the user pastes,
 * once, in place of any older code; then Deploy, Manage deployments, edit, New version (the address stays).
 *
 * It runs harness/ggdrive/upload.gs from the AISDLC repository on GitHub, so a change of that script reaches Google by
 * itself: no paste, no new deployment. It runs only code the owner put on main: main's newest commit must be a merge
 * (two parents) authored by OWNER, committed by GitHub (web-flow) and verified by GitHub, as the harness's merges are.
 * Then upload.gs is read at that exact commit (never at a branch name) and kept CACHE_S seconds. Any other commit, or a
 * failed read, is refused with why, in JSON, and nothing runs: the harness then uploads through the model.
 *
 * Script Properties (Project Settings): STORE_FOLDER and KEY, which upload.gs reads; GITHUB_TOKEN, optional: a GitHub
 * token with no access rights, which lifts GitHub's limit on reads that Google's servers share.
 */

var OWNER = 'gunnybd02';
var REPO = 'AISDLC';
var PATH = 'harness/ggdrive/upload.gs';
var API = 'https://api.github.com/repos/' + OWNER + '/' + REPO;
var RAW = 'https://raw.githubusercontent.com/' + OWNER + '/' + REPO + '/';
var CACHE_S = 600;

/** A browser's look at the address: the script is loaded, and from which commit. */
function doGet(e) {
  return run_(function (loaded) {
    return ContentService.createTextOutput('AISDLC store upload: ready (main ' + loaded.sha.slice(0, 12) + ')');
  });
}

/** A post of the harness: handled by the loaded upload.gs. */
function doPost(e) {
  return run_(function (loaded) {
    return loaded.doPost(e);
  });
}

/** The answer of the loaded script, or a JSON refusal that says why. */
function run_(call) {
  try {
    return call(script_());
  } catch (err) {
    var why = 'the loader: ' + String((err && err.message) || err);
    return ContentService.createTextOutput(JSON.stringify({ok: false, error: why}))
      .setMimeType(ContentService.MimeType.JSON);
  }
}

/** upload.gs at main's newest commit, when the owner made it: {doGet, doPost, sha}. */
function script_() {
  var cache = CacheService.getScriptCache();
  var code = cache.get('upload');
  var sha = cache.get('upload_sha');
  if (!code || !sha) {
    var head = JSON.parse(get_(API + '/commits/main'));
    var why = untrusted_(head);
    if (why) {
      throw new Error(why);
    }
    sha = head.sha;
    code = get_(RAW + sha + '/' + PATH);
    cache.putAll({upload: code, upload_sha: sha}, CACHE_S);
  }
  var loaded = new Function(code + '\nreturn {doGet: doGet, doPost: doPost};')();
  loaded.sha = sha;
  return loaded;
}

/** Why a commit is not run; '' for a verified merge by the owner made by GitHub. */
function untrusted_(c) {
  if (!c || !/^[0-9a-f]{40}$/.test(String(c.sha || ''))) {
    return 'GitHub gave no commit for main';
  }
  if (!c.author || c.author.login !== OWNER) {
    return 'main\'s newest commit is not by ' + OWNER + ': not loaded';
  }
  if (!c.committer || c.committer.login !== 'web-flow') {
    return 'main\'s newest commit was not made by GitHub as a merge: not loaded';
  }
  if (!c.commit || !c.commit.verification || c.commit.verification.verified !== true) {
    return 'main\'s newest commit is not verified by GitHub: not loaded';
  }
  if (!c.parents || c.parents.length !== 2) {
    return 'main\'s newest commit is not a merge: not loaded';
  }
  return '';
}

/** The text of a GitHub address; an error for any answer but 200. */
function get_(url) {
  var headers = {Accept: 'application/vnd.github+json'};
  var token = PropertiesService.getScriptProperties().getProperty('GITHUB_TOKEN');
  if (token) {
    headers.Authorization = 'Bearer ' + token;
  }
  var answer = UrlFetchApp.fetch(url, {headers: headers, muteHttpExceptions: true, followRedirects: true});
  if (answer.getResponseCode() !== 200) {
    throw new Error('GitHub answered ' + answer.getResponseCode() + ' for ' + url.replace(/^https:\/\/[^\/]+/, ''));
  }
  return answer.getContentText();
}

/**
 * Never run: it names what upload.gs uses, so Google asks those permissions when the loader is allowed. Google reads the
 * names to choose: a Drive write (createFolder, createFile, setContent) asks full Drive access; reads alone ask only
 * read-only Drive, and every upload would then fail (plan 225). test_auto keeps this list matched to upload.gs.
 */
function permissions_() {
  var folder = DriveApp.getFolderById('');
  folder.getFoldersByName('');
  folder.getFilesByName('').next().setContent('');
  folder.createFolder('').createFile('', '');
  LockService.getScriptLock();
}
