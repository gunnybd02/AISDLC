// AISDLC harness: a stand-in of Google's services, so the tests run the real loader.gs and upload.gs in node (plans 222,
// 223). Never deployed: the tests in harness/tests/utils run it as
//   node stub.js <script> <state.json> <get|post>      the post's body on stdin; the answer's text on stdout
// state.json is the stand-in's world, read before and written after each run:
//   props    Script Properties (KEY, STORE_FOLDER, GITHUB_TOKEN)
//   folders  {id: {name, parent, created}}         files {id: {name, parent, size, mime, content?, b64?, updated?}}
//   github   {api: {url: {code, text}}, raw: {url: local file path}}   what GitHub answers
//   cache    the script cache                      fetches   every address fetched, in order
//   locks    the script lock's count (0 once let go)
const fs = require('fs');
const crypto = require('crypto');
const vm = require('vm');

const [script, statePath, mode] = process.argv.slice(2);
const state = JSON.parse(fs.readFileSync(statePath, 'utf8'));
state.files = state.files || {};
state.folders = state.folders || {};
state.cache = state.cache || {};
state.fetches = state.fetches || [];
const github = state.github || {api: {}, raw: {}};

const signed = (buf) => Array.from(buf, (b) => (b > 127 ? b - 256 : b));
let made = Object.keys(state.folders).length + Object.keys(state.files).length;
const newId = (head) => head + String(++made).padStart(10, '0');

function fileOf(id) {
  const f = state.files[id];
  return {
    getId: () => id,
    getName: () => f.name,
    getSize: () => f.size,
    getLastUpdated: () => new Date(f.updated || 0),
    getMimeType: () => f.mime,
    getParents: () => listOf(f.parent && state.folders[f.parent] ? [f.parent] : [], folderOf),
    getBlob: () => ({getDataAsString: () => f.content || '',
                     getBytes: () => signed(f.b64 !== undefined ? Buffer.from(f.b64, 'base64') : Buffer.from(f.content || ''))}),
    setContent: (text) => {
      f.content = text;
      f.size = Buffer.byteLength(text);
      f.updated = new Date().toISOString();
    },
  };
}

function folderOf(id) {
  const f = state.folders[id];
  if (!f) throw new Error('no folder ' + id);
  return {
    getId: () => id,
    getName: () => f.name,
    getDateCreated: () => new Date(f.created),
    getParents: () => listOf(f.parent && state.folders[f.parent] ? [f.parent] : [], folderOf),
    getFolders: () => listOf(Object.keys(state.folders).filter((k) => state.folders[k].parent === id), folderOf),
    getFiles: () => listOf(Object.keys(state.files).filter((k) => state.files[k].parent === id), fileOf),
    getFoldersByName: (name) => {
      const ids = Object.keys(state.folders).filter((k) => state.folders[k].parent === id && state.folders[k].name === name);
      let i = 0;
      return {hasNext: () => i < ids.length, next: () => folderOf(ids[i++])};
    },
    createFolder: (name) => {
      const k = newId('fold');
      state.folders[k] = {name: name, parent: id, created: new Date().toISOString()};
      return folderOf(k);
    },
    getFilesByName: (name) => {
      const ids = Object.keys(state.files).filter((k) => state.files[k].parent === id && state.files[k].name === name);
      let i = 0;
      return {hasNext: () => i < ids.length, next: () => fileOf(ids[i++])};
    },
    createFile: (blob, content, mime) => {  // a blob, or (name, text content, mime) as Drive takes both
      const k = newId('file');
      const now = new Date().toISOString();
      state.files[k] = typeof blob === 'string'
        ? {name: blob, parent: id, size: Buffer.byteLength(content), mime: mime, content: content, updated: now}
        : {name: blob.name, parent: id, size: blob.bytes.length, mime: blob.mime, updated: now,
           b64: Buffer.from(blob.bytes.map((b) => (b + 256) % 256)).toString('base64')};
      return fileOf(k);
    },
  };
}

function listOf(ids, of) {  // a Drive iterator over ids
  let i = 0;
  return {hasNext: () => i < ids.length, next: () => of(ids[i++])};
}

function answerOf(url) {
  state.fetches.push(url);
  if (github.api[url]) {
    return {code: github.api[url].code, text: github.api[url].text};
  }
  if (github.raw[url]) {
    return {code: 200, text: fs.readFileSync(github.raw[url], 'utf8')};
  }
  return {code: 404, text: 'Not Found'};
}

const sandbox = {
  ContentService: {
    MimeType: {JSON: 'json'},
    createTextOutput: (text) => ({text: text, setMimeType() { return this; }, getContent() { return this.text; }}),
  },
  PropertiesService: {getScriptProperties: () => ({getProperty: (k) => (state.props || {})[k] || null})},
  LockService: {getScriptLock: () => ({
    waitLock() { state.locks = (state.locks || 0) + 1; },
    releaseLock() { state.locks -= 1; },
  })},
  CacheService: {getScriptCache: () => ({
    get: (k) => (k in state.cache ? state.cache[k] : null),
    put: (k, v) => { state.cache[k] = v; },
    putAll: (values) => { Object.assign(state.cache, values); },
  })},
  UrlFetchApp: {fetch: (url) => {
    const got = answerOf(url);
    return {getResponseCode: () => got.code, getContentText: () => got.text};
  }},
  Utilities: {
    DigestAlgorithm: {SHA_256: 'sha256'},
    base64Decode: (s) => signed(Buffer.from(s, 'base64')),
    base64Encode: (bytes) => Buffer.from(bytes.map((b) => (b + 256) % 256)).toString('base64'),
    computeDigest: (alg, bytes) => signed(crypto.createHash(alg).update(Buffer.from(bytes.map((b) => (b + 256) % 256))).digest()),
    newBlob: (bytes, mime, name) => ({bytes: bytes, mime: mime, name: name}),
  },
  DriveApp: {getFolderById: folderOf, getFileById: (id) => {
    if (!state.files[id]) throw new Error('no file ' + id);
    return fileOf(id);
  }},
};

vm.createContext(sandbox);
vm.runInContext(fs.readFileSync(script, 'utf8'), sandbox);
const out = mode === 'get' ? sandbox.doGet({}) : sandbox.doPost({postData: {contents: fs.readFileSync(0, 'utf8')}});
fs.writeFileSync(statePath, JSON.stringify(state));
process.stdout.write(out.text);
