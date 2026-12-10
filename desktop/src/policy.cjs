'use strict';
// Pure URL/permission rules for the admin shell. No Electron imports, so node --test covers them.

const PROD = Object.freeze({
  ORIGIN: 'https://admin.labfabrikasi-itb.my.id',
  // Exact Cloudflare Access team origin, seen in the live 302 from /admin (2026-12-10).
  AUTH_ORIGINS: Object.freeze(['https://icy-meadow-7670.cloudflareaccess.com']),
  PARTITION: 'persist:tpt-rfid-admin-prod-v1',
});

// Pages that may ask for the PC camera (face login/enrolment, registration photo).
const CAMERA_PATHS = Object.freeze(['/admin/login', '/admin/register', '/admin/security']);
// The only page that uses the PC's USB VX6336 through Web Serial.
const SERIAL_PATHS = Object.freeze(['/admin/input_tool']);

function parse(raw) {
  let u;
  try { u = new URL(raw); } catch (e) { return null; }
  if (u.username || u.password) return null;
  // Encoded slash/backslash/dot/NUL or raw backslash: ambiguous routing, refuse.
  if (/%(?:2f|5c|00|2e)/i.test(u.pathname) || String(raw).includes('\\')) return null;
  return u;
}

function isAdminPath(p) {
  return p === '/admin' || p.startsWith('/admin/');
}

// Top-level document destinations: 'admin' | 'auth' | 'deny'.
function classify(raw, cfg) {
  const u = parse(raw);
  if (!u) return 'deny';
  if (u.origin === cfg.ORIGIN) {
    if (isAdminPath(u.pathname)) return 'admin';
    if (u.pathname.startsWith('/cdn-cgi/access/')) return 'auth';
    return 'deny';
  }
  if (u.protocol === 'https:' && cfg.AUTH_ORIGINS.includes(u.origin)) return 'auth';
  return 'deny';
}

function pagePath(pageUrl, cfg) {
  return classify(pageUrl, cfg) === 'admin' ? new URL(pageUrl).pathname : null;
}

// Downloads only from an admin page: a blob the page made, or an /api/admin/ file (UHF JSONL).
function canDownload(url, pageUrl, cfg) {
  if (!pagePath(pageUrl, cfg)) return false;
  if (String(url).startsWith('blob:' + cfg.ORIGIN + '/')) return true;
  const u = parse(url);
  return !!u && u.origin === cfg.ORIGIN && u.pathname.startsWith('/api/admin/');
}

// Device/permission decision for the remote page. Everything not listed is denied.
// info: { permission, origin, isMainFrame, pageUrl, mediaTypes }
function canUse(info, cfg) {
  const path = pagePath(info.pageUrl, cfg);
  if (!path || info.origin !== cfg.ORIGIN || info.isMainFrame === false) return false;
  if (info.permission === 'serial') return SERIAL_PATHS.includes(path);
  if (info.permission === 'media') {
    // Check-handler calls carry one mediaType, request-handler calls a list; video only.
    const types = info.mediaTypes || [];
    return CAMERA_PATHS.includes(path) && types.length > 0 && types.every((t) => t === 'video');
  }
  return false;
}

// Default name for the Save dialog: basename only, no control/reserved characters.
function safeFilename(name) {
  let n = String(name || '').split(/[\\/]/).pop().replace(/[\x00-\x1f<>:"|?*]/g, '_').replace(/^[.\s]+|[.\s]+$/g, '');
  if (/^(con|prn|aux|nul|com\d|lpt\d)(\..*)?$/i.test(n)) n = '_' + n;
  return n.slice(0, 120) || 'unduhan';
}

module.exports = { PROD, CAMERA_PATHS, SERIAL_PATHS, classify, canDownload, canUse, safeFilename };
