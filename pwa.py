import struct
import zlib

from flask import Response, jsonify

MANIFEST = {
    "name": "HydroKid Ultra",
    "short_name": "HydroKid",
    "description": "Smart load-cell hydration coaster dashboard",
    "start_url": "/",
    "scope": "/",
    "display": "standalone",
    "orientation": "portrait",
    "background_color": "#071929",
    "theme_color": "#071929",
    "icons": [
        {"src": "/icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"},
        {"src": "/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any"},
        {"src": "/icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "maskable"},
        {"src": "/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
    ],
    "shortcuts": [
        {"name": "Analytics", "url": "/analytics"},
        {"name": "Settings", "url": "/settings"},
    ],
}

SW_JS = """
const CACHE = "hydrokid-v1";
const ASSETS = ["/icon-192.png", "/icon-512.png", "/manifest.webmanifest"];
const OFFLINE_HTML = '<!DOCTYPE html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Offline</title></head><body style="margin:0;min-height:100vh;display:grid;place-items:center;background:#071929;color:#f1f5f9;font-family:system-ui,sans-serif;text-align:center"><div><h1>You are offline</h1><p>Reconnect to see your live hydration data.</p></div></body></html>';

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(ASSETS)));
  self.skipWaiting();
});

self.addEventListener("activate", (e) => {
  e.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k)))
    )
  );
  self.clients.claim();
});

self.addEventListener("fetch", (e) => {
  const req = e.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);
  if (url.pathname.startsWith("/api/")) return;
  if (req.mode === "navigate") {
    e.respondWith(
      fetch(req).catch(() => new Response(OFFLINE_HTML, { headers: { "Content-Type": "text/html" } }))
    );
    return;
  }
  if (ASSETS.includes(url.pathname)) {
    e.respondWith(caches.match(req).then((r) => r || fetch(req)));
  }
});
"""

_icon_cache = {}


def _png(size):
    if size in _icon_cache:
        return _icon_cache[size]
    cx = cy = size / 2.0
    radius = size * 0.26
    rows = bytearray()
    for y in range(size):
        rows.append(0)
        for x in range(size):
            t = (x + y) / (2.0 * size)
            r = int(74 + (129 - 74) * t)
            g = int(212 + (140 - 212) * t)
            b = int(247 + (248 - 247) * t)
            if (x - cx) ** 2 + (y - cy) ** 2 < radius ** 2:
                r, g, b = 6, 19, 34
            rows += bytes((r, g, b))

    def chunk(tag, data):
        body = struct.pack(">I", len(data)) + tag + data
        return body + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)
    png = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(bytes(rows), 9))
        + chunk(b"IEND", b"")
    )
    _icon_cache[size] = png
    return png


def register_pwa(app):
    @app.route("/manifest.webmanifest")
    def pwa_manifest():
        resp = jsonify(MANIFEST)
        resp.headers["Content-Type"] = "application/manifest+json"
        return resp

    @app.route("/sw.js")
    def pwa_sw():
        return Response(
            SW_JS,
            mimetype="application/javascript",
            headers={"Cache-Control": "no-cache", "Service-Worker-Allowed": "/"},
        )

    @app.route("/icon-<int:size>.png")
    def pwa_icon(size):
        if size not in (192, 512):
            return ("Not found", 404)
        return Response(
            _png(size),
            mimetype="image/png",
            headers={"Cache-Control": "public, max-age=86400"},
        )