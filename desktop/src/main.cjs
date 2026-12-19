'use strict';
// Admin Lab desktop shell: one sandboxed window on the existing HTTPS admin site.
// All UI, auth and data stay on the server; this file only polices navigation,
// devices and downloads.
const path = require('path');
const { spawn } = require('child_process');
const { app, BrowserWindow, Menu, dialog, session } = require('electron');
const policy = require('./policy.cjs');

const APP_NAME = 'Orbit Admin';

// Squirrel.Windows install/update/uninstall hooks: make or remove shortcuts, then quit.
function handleSquirrel() {
  if (process.platform !== 'win32') return false;
  const cmd = process.argv[1];
  const update = path.resolve(path.dirname(process.execPath), '..', 'Update.exe');
  const exe = path.basename(process.execPath);
  const run = (args) => spawn(update, args, { detached: true }).on('error', () => {});
  if (cmd === '--squirrel-install' || cmd === '--squirrel-updated') run(['--createShortcut', exe]);
  else if (cmd === '--squirrel-uninstall') run(['--removeShortcut', exe]);
  else if (cmd !== '--squirrel-obsolete') return false;
  setTimeout(() => app.quit(), 1000);
  return true;
}

// Production origin is fixed; an unpackaged dev run may point elsewhere (own profile).
function loadConfig() {
  const dev = !app.isPackaged && process.env.TPT_DESKTOP_ORIGIN;
  if (!dev) return policy.PROD;
  return Object.freeze({
    ORIGIN: new URL(dev).origin,
    AUTH_ORIGINS: Object.freeze([]),
    PARTITION: 'persist:tpt-rfid-admin-dev',
  });
}

const cfg = loadConfig();
const START_URL = cfg.ORIGIN + '/admin';
let win = null;
let lastBounce = 0;
let cameraAsked = false;

// Origin of a URL from Electron; a malformed one must deny, not throw inside a permission handler.
function originOf(url) {
  try {
    return new URL(url || 'about:blank').origin;
  } catch {
    return 'null';
  }
}

function isOurs(contents) {
  return !!win && !win.isDestroyed() && contents === win.webContents;
}

// A blocked same-origin page (station, /) goes back to /admin once; a repeat within 5 s stops.
function bounceHome() {
  const now = Date.now();
  if (now - lastBounce < 5000) {
    // Do not leave the denied page on screen: home again after the user saw why (user-paced, no loop).
    dialog.showMessageBox(win, { type: 'warning', title: APP_NAME, message: 'Halaman ini tidak tersedia di aplikasi admin.' })
      .then(() => { if (win && !win.isDestroyed()) win.loadURL(START_URL).catch(() => {}); });
    return;
  }
  lastBounce = now;
  win.loadURL(START_URL).catch(() => {});
}

function guardNavigation(contents) {
  const block = (event, url) => {
    if (policy.classify(url, cfg) !== 'deny') return;
    event.preventDefault();
    if (url.startsWith(cfg.ORIGIN + '/')) bounceHome();
  };
  contents.on('will-navigate', block);
  // will-navigate/will-redirect cover the main frame only; an iframe must not load other sites.
  contents.on('will-frame-navigate', (details) => {
    if (!details.isMainFrame && policy.classify(details.url, cfg) === 'deny') details.preventDefault();
  });
  contents.on('will-redirect', block);
  // History back/forward is not cancelable: check where it landed.
  contents.on('did-navigate', (event, url) => {
    if (policy.classify(url, cfg) === 'deny') bounceHome();
  });
  contents.setWindowOpenHandler(() => ({ action: 'deny' }));
  contents.on('will-attach-webview', (event) => event.preventDefault());
}

function guardSession(ses) {
  ses.setPermissionCheckHandler((contents, permission, origin, details) => {
    if (!contents || !isOurs(contents)) return false;
    return policy.canUse({
      permission, origin: originOf(details.requestingUrl || origin),
      isMainFrame: details.isMainFrame, pageUrl: contents.getURL(),
      mediaTypes: details.mediaType ? [details.mediaType] : [],
    }, cfg);
  });

  ses.setPermissionRequestHandler(async (contents, permission, callback, details) => {
    const ok = isOurs(contents) && policy.canUse({
      permission, origin: originOf(details.requestingUrl),
      isMainFrame: details.isMainFrame, pageUrl: contents.getURL(), mediaTypes: details.mediaTypes,
    }, cfg);
    if (!ok) return callback(false);
    if (permission === 'media' && !cameraAsked) {
      const r = await dialog.showMessageBox(win, {
        type: 'question', title: APP_NAME, buttons: ['Izinkan', 'Tolak'], defaultId: 0, cancelId: 1,
        message: 'Halaman admin meminta kamera PC ini (tanpa mikrofon).',
      });
      if (r.response !== 0) return callback(false);
      cameraAsked = true;
    }
    callback(true);
  });
  // No setDevicePermissionHandler on purpose: with one set, Electron consults only it and
  // ignores the grant the user just gave in the port chooser. Grants then live as long as
  // the window (Electron default) and are never stored on disk.

  ses.on('select-serial-port', async (event, ports, contents, callback) => {
    event.preventDefault();
    // Built-in ports (ttyS0..31 on Linux) carry no USB id and bury the reader; show USB ports only when any exist.
    const usb = ports.filter((p) => p.vendorId);
    if (usb.length) ports = usb;
    const ok = isOurs(contents) && policy.canUse({
      permission: 'serial', origin: originOf(contents.getURL()), isMainFrame: true, pageUrl: contents.getURL(),
    }, cfg);
    if (!ok || !ports.length) {
      if (ok) dialog.showMessageBox(win, { type: 'info', title: APP_NAME, message: 'Reader USB tidak ditemukan. Periksa kabel dan driver.' });
      return callback('');
    }
    const label = (p) => {
      const id = p.vendorId ? ` [${Number(p.vendorId).toString(16).padStart(4, '0')}:${Number(p.productId).toString(16).padStart(4, '0')}]` : '';
      return `${p.displayName || 'Port serial'} (${p.portName || p.portId})${id}`;
    };
    const r = await dialog.showMessageBox(win, {
      type: 'question', title: APP_NAME, cancelId: ports.length,
      message: 'Pilih port reader VX6336 di PC ini.',
      detail: 'CH340 (1a86:7523) adalah chip USB reader yang dikenal, tapi pastikan itu benar reader-nya.',
      buttons: ports.map(label).concat('Batal'),
    });
    const port = ports[r.response];
    callback(port && isOurs(contents) ? port.portId : '');
  });

  ses.on('will-download', (event, item, contents) => {
    if (!contents || !isOurs(contents) || !policy.canDownload(item.getURL(), contents.getURL(), cfg)) {
      event.preventDefault();
      return;
    }
    item.setSaveDialogOptions({ title: 'Simpan berkas', defaultPath: policy.safeFilename(item.getFilename()) });
    item.once('done', (e, state) => {
      if (state === 'interrupted') {
        dialog.showMessageBox(win, { type: 'error', title: APP_NAME, message: 'Unduhan gagal. Coba lagi.' });
      }
    });
  });
}

function goHome() { win.loadURL(START_URL).catch(() => {}); }

async function logoutAll() {
  const r = await dialog.showMessageBox(win, {
    type: 'warning', title: APP_NAME, buttons: ['Keluar semua', 'Batal'], defaultId: 1, cancelId: 1,
    message: 'Keluar dari admin dan Cloudflare Access, lalu hapus data login aplikasi ini di PC ini?',
    detail: 'Berkas yang sudah diunduh tidak dihapus. Sesi Cloudflare tim bisa tetap berlaku sesuai kebijakan Access.',
  });
  if (r.response !== 0) return;
  try {
    await win.loadURL(cfg.ORIGIN + '/admin/logout');
    if (cfg.AUTH_ORIGINS.length) await win.loadURL(cfg.ORIGIN + '/cdn-cgi/access/logout');
  } catch (e) { /* offline: only the local data can be cleared */ }
  await win.webContents.session.clearStorageData();
  goHome();
}

function buildMenu() {
  const nav = (fn) => () => { if (win && !win.isDestroyed()) fn(); };
  return Menu.buildFromTemplate([
    {
      label: 'Aplikasi',
      submenu: [
        { label: 'Beranda admin', accelerator: 'Alt+Home', click: nav(goHome) },
        { label: 'Kembali', accelerator: 'Alt+Left', click: nav(() => win.webContents.navigationHistory.canGoBack() && win.webContents.navigationHistory.goBack()) },
        { label: 'Muat ulang', accelerator: 'CmdOrCtrl+R', click: nav(() => win.webContents.reload()) },
        { type: 'separator' },
        { label: 'Keluar semua sesi / Ganti akun', click: nav(logoutAll) },
        { type: 'separator' },
        { label: 'Tutup aplikasi', role: 'quit' },
      ],
    },
    { label: 'Edit', submenu: [{ role: 'undo' }, { role: 'redo' }, { type: 'separator' }, { role: 'cut' }, { role: 'copy' }, { role: 'paste' }, { role: 'selectAll' }] },
    { label: 'Tampilan', submenu: [{ role: 'zoomIn' }, { role: 'zoomOut' }, { role: 'resetZoom' }, { role: 'togglefullscreen' }] },
    {
      label: 'Bantuan',
      submenu: [{
        label: 'Tentang',
        click: nav(() => dialog.showMessageBox(win, {
          title: APP_NAME, message: APP_NAME,
          detail: `Versi ${app.getVersion()} (Electron ${process.versions.electron})\n${cfg.ORIGIN}`,
        })),
      }],
    },
  ]);
}

function createWindow() {
  const ses = session.fromPartition(cfg.PARTITION);
  guardSession(ses);
  win = new BrowserWindow({
    title: APP_NAME, width: 1280, height: 800, minWidth: 900, minHeight: 600, show: false,
    icon: path.join(__dirname, '..', 'assets', 'icon.png'),
    webPreferences: {
      partition: cfg.PARTITION,
      nodeIntegration: false, nodeIntegrationInWorker: false, contextIsolation: true, sandbox: true,
      webSecurity: true, allowRunningInsecureContent: false, webviewTag: false,
      devTools: !app.isPackaged,
    },
  });
  guardNavigation(win.webContents);
  win.once('ready-to-show', () => win.show());

  let failing = false;
  win.webContents.on('did-fail-load', async (event, code, desc, url, isMainFrame) => {
    if (!isMainFrame || code === -3 || failing) return; // -3: aborted by our own block
    failing = true;
    if (!win.isVisible()) win.show();
    const r = await dialog.showMessageBox(win, {
      type: 'error', title: APP_NAME, buttons: ['Coba lagi', 'Tutup aplikasi'], defaultId: 0, cancelId: 1,
      message: 'Tidak terhubung ke server lab.', detail: `Periksa internet PC ini. (${desc})`,
    });
    failing = false;
    if (r.response === 0) goHome(); else app.quit();
  });
  win.webContents.on('render-process-gone', async (event, details) => {
    if (details.reason === 'clean-exit') return;
    const r = await dialog.showMessageBox(win, {
      type: 'error', title: APP_NAME, buttons: ['Muat ulang', 'Tutup aplikasi'], defaultId: 0, cancelId: 1,
      message: 'Halaman berhenti. Data yang belum disimpan tidak dikirim ulang otomatis.',
    });
    if (r.response === 0) goHome(); else app.quit();
  });
  win.on('closed', () => { win = null; });
  goHome();
}

if (!handleSquirrel()) {
  if (!app.requestSingleInstanceLock()) {
    app.quit();
  } else {
    app.setName(APP_NAME);
    app.on('second-instance', () => {
      if (!win) return;
      if (win.isMinimized()) win.restore();
      win.focus();
    });
    // Any webContents created later (there should be none) gets the same rules.
    app.on('web-contents-created', (event, contents) => guardNavigation(contents));
    app.whenReady().then(() => {
      Menu.setApplicationMenu(buildMenu());
      createWindow();
    });
    app.on('window-all-closed', () => app.quit());
  }
}
