import json
import os
import re
from datetime import datetime

from flask import Response, jsonify, request, session
from pywebpush import WebPushException, webpush
from upstash_redis import Redis

_redis = None


def _r():
    global _redis
    if _redis is None:
        _redis = Redis(
            url=os.environ.get("UPSTASH_REDIS_REST_URL") or os.environ.get("KV_REST_API_URL"),
            token=os.environ.get("UPSTASH_REDIS_REST_TOKEN") or os.environ.get("KV_REST_API_TOKEN"),
        )
    return _redis


def notify_user(uid, title, body, tag="hydrokid"):
    key = "subs:%s" % uid
    subs = _r().hgetall(key) or {}
    payload = json.dumps({"title": title, "body": body, "tag": tag, "url": "/"})
    for endpoint, raw in subs.items():
        try:
            webpush(
                subscription_info=json.loads(raw),
                data=payload,
                vapid_private_key=os.environ["VAPID_PRIVATE_KEY"],
                vapid_claims={"sub": os.environ.get("VAPID_SUBJECT", "mailto:you@example.com")},
            )
        except WebPushException as ex:
            if ex.response is not None and ex.response.status_code in (404, 410):
                _r().hdel(key, endpoint)
        except Exception:
            pass


def _recent(t):
    try:
        h, m, s = map(int, t.split(":"))
    except Exception:
        return False
    n = datetime.now()
    diff = abs((n.hour * 3600 + n.minute * 60 + n.second) - (h * 3600 + m * 60 + s))
    return min(diff, 86400 - diff) <= 20


SW_PUSH = """
self.addEventListener("push", (e) => {
  let d = {};
  try { d = e.data ? e.data.json() : {}; } catch (_) {}
  e.waitUntil(
    self.registration.showNotification(d.title || "HydroKid", {
      body: d.body || "",
      icon: "/icon-192.png",
      badge: "/icon-192.png",
      tag: d.tag || "hydrokid",
      data: { url: d.url || "/" },
    })
  );
});
self.addEventListener("notificationclick", (e) => {
  e.notification.close();
  e.waitUntil(clients.openWindow((e.notification.data && e.notification.data.url) || "/"));
});
"""

PUSH_JS = """
(function () {
  function b64ToUint8(b64) {
    var pad = "=".repeat((4 - (b64.length % 4)) % 4);
    var raw = atob((b64 + pad).replace(/-/g, "+").replace(/_/g, "/"));
    return Uint8Array.from(raw, function (c) { return c.charCodeAt(0); });
  }

  async function subscribe(withTest) {
    if (!("serviceWorker" in navigator) || !("PushManager" in window)) {
      alert("Push is not supported here. On iPhone, add the app to the Home Screen first.");
      return false;
    }
    if ((await Notification.requestPermission()) !== "granted") return false;
    var reg = await navigator.serviceWorker.register("/sw.js");
    await navigator.serviceWorker.ready;
    var info = await (await fetch("/api/push/public-key")).json();
    var sub = await reg.pushManager.subscribe({
      userVisibleOnly: true,
      applicationServerKey: b64ToUint8(info.key),
    });
    await fetch("/api/push/subscribe", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(sub),
    });
    if (withTest) await fetch("/api/push/test", { method: "POST" });
    return true;
  }

  function bind() {
    document.querySelectorAll("button, a").forEach(function (el) {
      if (/enable desktop alerts/i.test(el.textContent) && !el.dataset.pushBound) {
        el.dataset.pushBound = "1";
        el.addEventListener("click", async function (ev) {
          ev.preventDefault();
          ev.stopImmediatePropagation();
          if (await subscribe(true)) el.textContent = "Parent Alerts Enabled";
        }, true);
      }
    });
  }

  bind();
  setInterval(bind, 2000);
  if ("Notification" in window && Notification.permission === "granted") {
    subscribe(false).catch(function () {});
  }
})();
"""


def register_push(app, login_required):
    import pwa

    pwa.SW_JS = pwa.SW_JS.replace("hydrokid-v1", "hydrokid-v2") + SW_PUSH

    @app.route("/push.js")
    def push_js():
        return Response(PUSH_JS, mimetype="application/javascript")

    @app.route("/api/push/public-key")
    def push_public_key():
        return jsonify({"key": os.environ.get("VAPID_PUBLIC_KEY", "")})

    @app.route("/api/push/subscribe", methods=["POST"])
    @login_required
    def push_subscribe():
        sub = request.get_json(silent=True) or {}
        if not sub.get("endpoint"):
            return jsonify({"error": "Invalid subscription"}), 400
        _r().hset("subs:%s" % session["user_id"], sub["endpoint"], json.dumps(sub))
        return jsonify({"ok": True})

    @app.route("/api/push/test", methods=["POST"])
    @login_required
    def push_test():
        notify_user(session["user_id"], "\U0001F4A7 HydroKid", "Test notification works!", tag="test")
        return jsonify({"ok": True})

    @app.after_request
    def push_hook(resp):
        try:
            if request.method == "POST" and request.path == "/api/weight" and resp.status_code == 200:
                uid = session.get("user_id")
                data = resp.get_json(silent=True) or {}
                ev = data.get("last_event") or {}
                if uid and ev.get("event") == "DRINK" and _recent(ev.get("time", "")):
                    sig = ev["time"] + "|" + ev.get("message", "")
                    if _r().get("last:%s" % uid) != sig:
                        _r().set("last:%s" % uid, sig)
                        m = re.search(r"Logged ([\d.]+) ml", ev.get("message", ""))
                        ml = float(m.group(1)) if m else 0
                        name = data["user"]["full_name"]
                        goal = float(data.get("daily_goal_ml") or 1500)
                        total = float(data.get("total_consumed_ml") or 0)
                        body = "%s drank %.0f ml. Today: %.0f/%.0f ml (%.0f%%)" % (
                            name, ml, total, goal, total / goal * 100
                        )
                        notify_user(uid, "\U0001F4A7 Sip detected", body, tag="sip-" + ev["time"])
            elif (
                resp.mimetype == "text/html"
                and resp.status_code == 200
                and request.path != "/login"
            ):
                html = resp.get_data(as_text=True)
                if "</body>" in html and "/push.js" not in html:
                    resp.set_data(html.replace("</body>", '<script src="/push.js"></script></body>', 1))
        except Exception:
            pass
        return resp
