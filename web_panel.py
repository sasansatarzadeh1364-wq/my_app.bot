import base64
import json
import logging
import os

from aiohttp import web

log = logging.getLogger("web")



@web.middleware
async def basic_auth_middleware(request, handler):
    user = os.getenv("PANEL_USER", "admin")
    password = os.getenv("PANEL_PASS", "changeme")
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Basic "):
        return web.Response(
            status=401,
            headers={"WWW-Authenticate": 'Basic realm="Bot Panel"'},
            text="Login required",
        )
    try:
        decoded = base64.b64decode(auth[6:]).decode("utf-8")
        req_user, req_pass = decoded.split(":", 1)
        if req_user == user and req_pass == password:
            return await handler(request)
    except Exception:
        pass
    return web.Response(
        status=401,
        headers={"WWW-Authenticate": 'Basic realm="Bot Panel"'},
        text="Invalid credentials",
    )


def make_app(db, backup_func, start_time, bot_username_getter=None):
    app = web.Application(middlewares=[basic_auth_middleware])

    async def api_stats(request):
        stats = await db.get_stats()
        import os
        import time
        db_size = os.path.getsize(db.path) if os.path.exists(db.path) else 0
        uptime = int(time.time()) - start_time
        stats["db_size_kb"] = round(db_size / 1024, 2)
        stats["uptime_sec"] = uptime
        return web.json_response(stats, dumps=lambda o: json.dumps(o, ensure_ascii=False))

    async def api_ports(request):
        ports = await db.get_all_ports()
        return web.json_response(ports, dumps=lambda o: json.dumps(o, ensure_ascii=False))

    async def api_users(request):
        users = await db.get_all_users()
        data = [
            {"id": u[0], "balance": u[1], "created_at": u[2], "last_seen": u[3]}
            for u in users
        ]
        return web.json_response(data, dumps=lambda o: json.dumps(o, ensure_ascii=False))

    async def api_links(request):
        links = await db.get_all_links()
        data = [
            {"user_id": l[0], "port": l[1], "attached_at": l[2]}
            for l in links
        ]
        return web.json_response(data, dumps=lambda o: json.dumps(o, ensure_ascii=False))

    async def api_backup(request):
        if request.method != "POST":
            return web.json_response({"ok": False, "error": "use POST"}, status=405)
        try:
            fname, size_kb = backup_func()
            return web.json_response(
                {"ok": True, "file": fname, "size_kb": round(size_kb, 2)},
                dumps=lambda o: json.dumps(o, ensure_ascii=False),
            )
        except Exception as e:
            return web.json_response({"ok": False, "error": str(e)}, status=500)

    async def index(request):
        return web.Response(text=DASHBOARD_HTML, content_type="text/html")

    app.router.add_get("/", index)
    app.router.add_get("/api/stats", api_stats)
    app.router.add_get("/api/ports", api_ports)
    app.router.add_get("/api/users", api_users)
    app.router.add_get("/api/links", api_links)
    app.router.add_post("/api/backup", api_backup)
    return app


DASHBOARD_HTML = """<!DOCTYPE html>
<html lang="fa" dir="rtl">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>🐉 پنل مدیریت غول</title>
<style>
  :root {
    --bg: #060913;
    --card: rgba(15, 23, 42, 0.85);
    --neon: #00e5ff;
    --neon2: #a855f7;
    --green: #22c55e;
    --red: #ef4444;
    --text: #e2e8f0;
    --muted: #94a3b8;
  }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body {
    font-family: Tahoma, "Segoe UI", sans-serif;
    background:
      radial-gradient(circle at 15% 15%, rgba(0,229,255,0.15), transparent 40%),
      radial-gradient(circle at 85% 85%, rgba(168,85,247,0.15), transparent 40%),
      var(--bg);
    color: var(--text);
    min-height: 100vh;
    padding: 18px;
  }
  .header {
    display: flex; justify-content: space-between; align-items: center;
    flex-wrap: wrap; gap: 12px; margin-bottom: 20px;
  }
  .title {
    font-size: 1.5rem; font-weight: bold;
    background: linear-gradient(90deg, var(--neon), var(--neon2));
    -webkit-background-clip: text; -webkit-text-fill-color: transparent;
  }
  .badge {
    background: rgba(0,229,255,0.12); border: 1px solid rgba(0,229,255,0.4);
    color: var(--neon); padding: 6px 14px; border-radius: 999px; font-size: .85rem;
  }
  .grid {
    display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr));
    gap: 14px; margin-bottom: 20px;
  }
  .card {
    background: var(--card); border: 1px solid rgba(0,229,255,0.18);
    border-radius: 16px; padding: 16px;
    box-shadow: 0 0 25px rgba(0,229,255,0.05);
    backdrop-filter: blur(8px);
  }
  .card .label { color: var(--muted); font-size: .82rem; margin-bottom: 8px; }
  .card .val { font-size: 1.6rem; font-weight: bold; color: #fff; }
  .card .val.neon { color: var(--neon); }
  .card .val.purple { color: var(--neon2); }
  .card .val.green { color: var(--green); }
  .section {
    background: var(--card); border: 1px solid rgba(168,85,247,0.2);
    border-radius: 16px; padding: 16px; margin-bottom: 20px; overflow-x: auto;
  }
  .section h2 { font-size: 1.1rem; margin-bottom: 12px; color: var(--neon); }
  table { width: 100%; border-collapse: collapse; font-size: .88rem; }
  th, td { padding: 10px 8px; text-align: right; border-bottom: 1px solid rgba(148,163,184,0.15); }
  th { color: var(--muted); font-weight: normal; }
  .pill {
    padding: 3px 10px; border-radius: 999px; font-size: .78rem;
    display: inline-block;
  }
  .pill.ok { background: rgba(34,197,94,0.15); color: var(--green); border: 1px solid rgba(34,197,94,0.4); }
  .pill.bad { background: rgba(239,68,68,0.15); color: var(--red); border: 1px solid rgba(239,68,68,0.4); }
  .btn {
    cursor: pointer; border: none; border-radius: 12px; padding: 10px 18px;
    font-family: inherit; font-weight: bold; font-size: .9rem;
    background: linear-gradient(90deg, var(--neon), var(--neon2));
    color: #060913; transition: transform .15s;
  }
  .btn:active { transform: scale(0.96); }
  .toast {
    position: fixed; bottom: 20px; right: 50%; transform: translateX(50%);
    background: #0f172a; border: 1px solid var(--neon); color: var(--neon);
    padding: 12px 22px; border-radius: 12px; opacity: 0;
    transition: opacity .3s; pointer-events: none; font-size: .9rem;
  }
  .toast.show { opacity: 1; }
</style>
</head>
<body>
  <div class="header">
    <div class="title">🐉 پنل زنده ربات غول</div>
    <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap">
      <span class="badge" id="clock">--:--:--</span>
      <button class="btn" onclick="doBackup()">💾 بکاپ سریع</button>
    </div>
  </div>

  <div class="grid">
    <div class="card"><div class="label">👥 کاربران</div><div class="val neon" id="s_users">-</div></div>
    <div class="card"><div class="label">🔌 کل پورت‌ها</div><div class="val purple" id="s_ports">-</div></div>
    <div class="card"><div class="label">✅ پورت‌های فعال</div><div class="val green" id="s_active">-</div></div>
    <div class="card"><div class="label">🔗 اتصال‌ها</div><div class="val" id="s_links">-</div></div>
    <div class="card"><div class="label">💰 مجموع موجودی</div><div class="val neon" id="s_balance">-</div></div>
    <div class="card"><div class="label">🗄️ حجم دیتابیس</div><div class="val" id="s_db">-</div></div>
    <div class="card"><div class="label">⏱️ آپ‌تایم</div><div class="val purple" id="s_uptime">-</div></div>
  </div>

  <div class="section">
    <h2>🔌 پورت‌ها</h2>
    <table>
      <thead><tr><th>پورت</th><th>وضعیت</th><th>انقضا</th><th>کاربران</th></tr></thead>
      <tbody id="ports_body"><tr><td colspan="4">در حال بارگذاری...</td></tr></tbody>
    </table>
  </div>

  <div class="section">
    <h2>👤 کاربران</h2>
    <table>
      <thead><tr><th>آیدی</th><th>موجودی</th><th>عضویت</th><th>آخرین فعالیت</th></tr></thead>
      <tbody id="users_body"><tr><td colspan="4">در حال بارگذاری...</td></tr></tbody>
    </table>
  </div>

  <div class="toast" id="toast"></div>

<script>
function fmtTime(ts) {
  if (!ts) return "—";
  const d = new Date(ts * 1000);
  return d.toLocaleDateString("fa-IR") + " " + d.toLocaleTimeString("fa-IR", {hour:"2-digit", minute:"2-digit"});
}
function fmtUptime(sec) {
  const h = Math.floor(sec / 3600);
  const m = Math.floor((sec % 3600) / 60);
  const s = sec % 60;
  return h + "س " + m + "د " + s + "ث";
}
function toast(msg) {
  const t = document.getElementById("toast");
  t.textContent = msg;
  t.classList.add("show");
  setTimeout(() => t.classList.remove("show"), 2500);
}
async function loadStats() {
  const r = await fetch("/api/stats");
  const d = await r.json();
  document.getElementById("s_users").textContent = d.users;
  document.getElementById("s_ports").textContent = d.ports;
  document.getElementById("s_active").textContent = d.active_ports;
  document.getElementById("s_links").textContent = d.links;
  document.getElementById("s_balance").textContent = d.total_balance;
  document.getElementById("s_db").textContent = d.db_size_kb + " KB";
  document.getElementById("s_uptime").textContent = fmtUptime(d.uptime_sec);
}
async function loadPorts() {
  const r = await fetch("/api/ports");
  const arr = await r.json();
  const tb = document.getElementById("ports_body");
  if (!arr.length) {
    tb.innerHTML = '<tr><td colspan="4" style="color:#94a3b8">هیچ پورتی ثبت نشده</td></tr>';
    return;
  }
  tb.innerHTML = arr.map(p => `
    <tr>
      <td><b>${p.port}</b></td>
      <td><span class="pill ${p.active ? "ok" : "bad"}">${p.active ? "فعال" : "منقضی"}</span></td>
      <td>${fmtTime(p.expires_at)}</td>
      <td>${p.users}</td>
    </tr>
  `).join("");
}
async function loadUsers() {
  const r = await fetch("/api/users");
  const arr = await r.json();
  const tb = document.getElementById("users_body");
  if (!arr.length) {
    tb.innerHTML = '<tr><td colspan="4" style="color:#94a3b8">هیچ کاربری نیست</td></tr>';
    return;
  }
  tb.innerHTML = arr.map(u => `
    <tr>
      <td><code>${u.id}</code></td>
      <td>${u.balance}</td>
      <td>${fmtTime(u.created_at)}</td>
      <td>${fmtTime(u.last_seen)}</td>
    </tr>
  `).join("");
}
async function doBackup() {
  toast("در حال بکاپ...");
  const r = await fetch("/api/backup", {method: "POST"});
  const d = await r.json();
  if (d.ok) toast("✅ بکاپ ساخته شد: " + d.file);
  else toast("❌ خطا: " + d.error);
}
function tickClock() {
  document.getElementById("clock").textContent = new Date().toLocaleTimeString("fa-IR");
}
async function refreshAll() {
  try { await Promise.all([loadStats(), loadPorts(), loadUsers()]); } catch(e) {}
}
tickClock();
setInterval(tickClock, 1000);
refreshAll();
setInterval(refreshAll, 5000);
</script>
</body>
</html>
"""
