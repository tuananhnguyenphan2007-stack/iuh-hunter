"""
IUH Activity Hunter - Multi-Tenant Web Server
Phục vụ giao diện Web Dashboard và API xử lý săn slot tự động.
Hỗ trợ Multi-Tenant SaaS (Mỗi khách hàng truy cập có phiên riêng biệt:
tài khoản IUH riêng, webhook Discord riêng, bot quét riêng, key bản quyền riêng).
"""

import os
import sys
import json
import time
import re
import html
import mimetypes
from urllib.parse import urlparse, parse_qs
from http.server import HTTPServer, BaseHTTPRequestHandler
from typing import Dict, Any

from session_manager import SessionManager, SESSIONS_FILE

CONFIG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")
WEB_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")


def load_config() -> Dict[str, Any]:
    default_config = {
        "webhook_url": "",
        "interval_seconds": 60,
        "target_url": "https://doantn.iuh.edu.vn/doanvien.html",
        "auto_register": True,
        "keywords": [],
        "ping_everyone": True,
        "phpsessid": "",
        "license_api_url": ""
    }

    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                saved = json.load(f)
                default_config.update(saved)
        except Exception as e:
            print(f"Lỗi đọc config.json: {e}")

    # Ghi đè bởi biến môi trường nếu chạy trên Render/Docker
    if os.environ.get("LICENSE_API_URL"):
        default_config["license_api_url"] = os.environ["LICENSE_API_URL"]
    if os.environ.get("DISCORD_WEBHOOK_URL"):
        default_config["webhook_url"] = os.environ["DISCORD_WEBHOOK_URL"]
    if os.environ.get("DISCORD_INVITE_URL"):
        default_config["discord_invite_url"] = os.environ["DISCORD_INVITE_URL"]
    if "lock_discord_webhook" not in default_config:
        default_config["lock_discord_webhook"] = True

    return default_config


def save_config(cfg: Dict[str, Any]):
    try:
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2, ensure_ascii=False)
    except Exception as e:
        print(f"Lỗi lưu config.json: {e}")


import ssl
import urllib.request
import urllib.parse


def call_sheets_api(api_url: str, params: Dict[str, Any]) -> Dict[str, Any]:
    if not api_url:
        return {"success": False, "error": "Chưa cấu hình LICENSE_API_URL."}
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    query_str = urllib.parse.urlencode(params)
    sep = "&" if "?" in api_url else "?"
    full_url = f"{api_url}{sep}{query_str}"
    req = urllib.request.Request(full_url, headers={"User-Agent": "Mozilla/5.0 IUH-Hunter-Admin/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=12, context=ctx) as resp:
            data = resp.read().decode("utf-8")
            return json.loads(data)
    except Exception as e:
        return {"success": False, "error": f"Lỗi gọi Google Sheets: {str(e)}"}


def render_quick_register_result(
    success: bool,
    title: str,
    message: str,
    detail: str,
    act_id: str = "",
    reg_url: str = "",
    student_info: str = "",
    elapsed_ms: int = 0,
    server_url: str = "http://localhost:5000"
) -> str:
    """Tạo giao diện HTML Cyberpunk Glassmorphism hiển thị kết quả Đăng ký 1-Click từ Discord"""
    safe_title = html.escape(title or f"Hoạt động #{act_id}")
    safe_msg = html.escape(message or ("Đăng ký thành công!" if success else "Không thể đăng ký hoạt động này."))
    safe_detail = html.escape(detail or "")
    safe_student = html.escape(student_info or "Sinh viên IUH")
    safe_act_id = html.escape(act_id or "N/A")
    portal_link = html.escape(reg_url or "https://doantn.iuh.edu.vn/home.html")
    dash_link = html.escape(server_url.rstrip("/") + "/" if server_url else "/")

    accent_color = "#10b981" if success else "#ef4444"
    accent_glow = "rgba(16, 185, 129, 0.4)" if success else "rgba(239, 68, 68, 0.4)"
    glow_color = "rgba(16, 185, 129, 0.18)" if success else "rgba(239, 68, 68, 0.18)"
    icon_bg = "rgba(16, 185, 129, 0.12)" if success else "rgba(239, 68, 68, 0.12)"
    badge_bg = "rgba(16, 185, 129, 0.15)" if success else "rgba(239, 68, 68, 0.15)"
    badge_border = "rgba(16, 185, 129, 0.35)" if success else "rgba(239, 68, 68, 0.35)"
    badge_text = "#34d399" if success else "#f87171"
    badge_label = "🟢 ĐÃ ĐĂNG KÝ THÀNH CÔNG" if success else "⚠️ ĐĂNG KÝ THẤT BẠI"

    if success:
        icon_svg = '''<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round">
            <polyline points="20 6 9 17 4 12"></polyline>
        </svg>'''
    else:
        icon_svg = '''<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round">
            <circle cx="12" cy="12" r="10"></circle>
            <line x1="12" y1="8" x2="12" y2="12"></line>
            <line x1="12" y1="16" x2="12.01" y2="16"></line>
        </svg>'''

    speed_badge = f'<div class="meta-row"><span class="meta-label">⚡ Tốc độ xử lý:</span><span class="meta-value">{elapsed_ms}ms</span></div>' if elapsed_ms > 0 else ''
    retry_btn = '<button class="btn btn-retry" onclick="window.location.reload()">🔄 Bấm Vào Đây Thử Lại Ngay</button>' if not success else ''

    return f"""<!DOCTYPE html>
<html lang="vi">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>IUH Hunter - {'Đăng Ký Thành Công' if success else 'Đăng Ký Thất Bại'}</title>
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap" rel="stylesheet">
  <style>
    :root {{
      --bg: #070913;
      --card-bg: rgba(15, 23, 42, 0.88);
      --border: rgba(255, 255, 255, 0.1);
      --primary: #6366f1;
      --text: #f8fafc;
      --text-muted: #94a3b8;
    }}
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{
      font-family: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
      background-color: var(--bg);
      background-image: 
        radial-gradient(circle at 15% 15%, rgba(99, 102, 241, 0.18) 0%, transparent 45%),
        radial-gradient(circle at 85% 85%, {glow_color} 0%, transparent 45%),
        radial-gradient(circle at 50% 50%, rgba(15, 23, 42, 0.6) 0%, transparent 100%);
      color: var(--text);
      min-height: 100vh;
      display: flex;
      align-items: center;
      justify-content: center;
      padding: 24px;
      line-height: 1.5;
    }}
    .container {{ width: 100%; max-width: 540px; margin: auto; }}
    .card {{
      background: var(--card-bg);
      backdrop-filter: blur(24px);
      -webkit-backdrop-filter: blur(24px);
      border: 1px solid var(--border);
      border-radius: 28px;
      padding: 36px 30px;
      box-shadow: 0 25px 60px -15px rgba(0, 0, 0, 0.8), 0 0 40px -10px {accent_glow};
      text-align: center;
      position: relative;
      overflow: hidden;
    }}
    .card::before {{
      content: '';
      position: absolute;
      top: 0; left: 0; right: 0; height: 4px;
      background: linear-gradient(90deg, transparent, {accent_color}, transparent);
    }}
    .status-icon-wrapper {{
      width: 86px; height: 86px; border-radius: 50%;
      background: {icon_bg}; border: 2px solid {accent_color};
      box-shadow: 0 0 35px {accent_glow};
      display: flex; align-items: center; justify-content: center;
      margin: 0 auto 18px;
      animation: pulse-glow 2.5s infinite ease-in-out;
    }}
    .status-icon-wrapper svg {{ width: 42px; height: 42px; stroke: {accent_color}; }}
    @keyframes pulse-glow {{
      0%, 100% {{ transform: scale(1); box-shadow: 0 0 30px {accent_glow}; }}
      50% {{ transform: scale(1.05); box-shadow: 0 0 48px {accent_glow}; }}
    }}
    .status-badge {{
      display: inline-flex; align-items: center; gap: 6px;
      padding: 6px 16px; border-radius: 9999px; font-size: 0.82rem; font-weight: 700;
      letter-spacing: 0.5px; text-transform: uppercase;
      background: {badge_bg}; color: {badge_text}; border: 1px solid {badge_border};
      margin-bottom: 12px;
    }}
    .main-heading {{ font-size: 1.65rem; font-weight: 800; letter-spacing: -0.5px; margin-bottom: 8px; color: #ffffff; }}
    .sub-message {{ color: var(--text-muted); font-size: 0.95rem; margin-bottom: 22px; line-height: 1.45; }}
    .activity-box {{
      background: rgba(0, 0, 0, 0.35); border: 1px solid rgba(255, 255, 255, 0.08);
      border-radius: 18px; padding: 18px 20px; margin-bottom: 20px; text-align: left;
    }}
    .act-title {{ font-size: 1.05rem; font-weight: 700; color: #38bdf8; margin-bottom: 12px; line-height: 1.4; }}
    .meta-row {{
      display: flex; justify-content: space-between; align-items: center;
      padding: 7px 0; border-bottom: 1px solid rgba(255, 255, 255, 0.05); font-size: 0.88rem;
    }}
    .meta-row:last-child {{ border-bottom: none; padding-bottom: 0; }}
    .meta-label {{ color: var(--text-muted); font-weight: 500; }}
    .meta-value {{ font-weight: 600; color: #ffffff; }}
    .detail-alert {{
      background: rgba(255, 255, 255, 0.04); border: 1px dashed rgba(255, 255, 255, 0.12);
      border-radius: 14px; padding: 12px 16px; font-size: 0.85rem; color: #cbd5e1;
      margin-bottom: 24px; text-align: left; line-height: 1.5;
    }}
    .btn-group {{ display: flex; flex-direction: column; gap: 10px; }}
    .btn {{
      display: inline-flex; align-items: center; justify-content: center; gap: 8px;
      padding: 13px 22px; border-radius: 14px; font-size: 0.95rem; font-weight: 600;
      text-decoration: none; cursor: pointer; border: none; transition: all 0.2s ease;
      font-family: inherit;
    }}
    .btn-primary {{
      background: linear-gradient(135deg, #4f46e5 0%, #6366f1 100%);
      color: #ffffff; box-shadow: 0 4px 18px rgba(99, 102, 241, 0.35);
    }}
    .btn-primary:hover {{ transform: translateY(-2px); box-shadow: 0 6px 24px rgba(99, 102, 241, 0.5); }}
    .btn-secondary {{
      background: rgba(255, 255, 255, 0.06); color: #e2e8f0; border: 1px solid rgba(255, 255, 255, 0.12);
    }}
    .btn-secondary:hover {{ background: rgba(255, 255, 255, 0.12); color: #ffffff; }}
    .btn-retry {{ background: rgba(245, 158, 11, 0.15); color: #fbbf24; border: 1px solid rgba(245, 158, 11, 0.35); }}
    .btn-retry:hover {{ background: rgba(245, 158, 11, 0.25); }}
    .footer-note {{ margin-top: 22px; font-size: 0.78rem; color: #64748b; }}
  </style>
</head>
<body>
  <div class="container">
    <div class="card">
      <div class="status-icon-wrapper">{icon_svg}</div>
      <div class="status-badge">{badge_label}</div>
      <h1 class="main-heading">{'Đăng Ký Thành Công!' if success else 'Không Thể Đăng Ký'}</h1>
      <p class="sub-message">{safe_msg}</p>

      <div class="activity-box">
        <div class="act-title">📌 {safe_title}</div>
        <div class="meta-row">
          <span class="meta-label">🎓 Sinh viên:</span>
          <span class="meta-value">{safe_student}</span>
        </div>
        <div class="meta-row">
          <span class="meta-label">🆔 Mã hoạt động:</span>
          <span class="meta-value">{safe_act_id}</span>
        </div>
        {speed_badge}
        <div class="meta-row">
          <span class="meta-label">⏰ Thời gian xử lý:</span>
          <span class="meta-value">{time.strftime("%H:%M:%S %d/%m/%Y")}</span>
        </div>
      </div>

      <div class="detail-alert">ℹ️ {safe_detail}</div>

      <div class="btn-group">
        {retry_btn}
        <a href="{dash_link}" class="btn btn-primary">🏠 Mở Web Dashboard Tool</a>
        <a href="{portal_link}" target="_blank" class="btn btn-secondary">🌐 Kiểm Tra Trên doantn.iuh.edu.vn</a>
      </div>

      <div class="footer-note">⚡ IUH Activity Hunter • Đăng ký slot 1-Click tức thì từ Discord</div>
    </div>
  </div>
</body>
</html>"""


# Khởi tạo quản lý phiên đa người dùng
app_config = load_config()
session_mgr = SessionManager(
    api_url=app_config.get("license_api_url", ""),
    default_webhook_url=app_config.get("webhook_url", ""),
    discord_invite_url=app_config.get("discord_invite_url", ""),
    lock_discord_webhook=app_config.get("lock_discord_webhook", True),
    server_url=app_config.get("server_url", "")
)


def start_discord_bot_thread():
    bot_token = os.environ.get("DISCORD_BOT_TOKEN") or app_config.get("discord_bot_token", "")
    api_url = app_config.get("license_api_url", "")
    notify_channel_id = os.environ.get("DISCORD_NOTIFY_CHANNEL_ID") or app_config.get("notify_channel_id", "")
    if not bot_token:
        print("[DISCORD BOT] Chưa thiết lập biến DISCORD_BOT_TOKEN. Bỏ qua khởi động Discord Bot.", flush=True)
        return
    try:
        from discord_bot import run_bot
        import threading
        t = threading.Thread(
            target=run_bot,
            args=(bot_token, api_url),
            kwargs={"session_mgr": session_mgr, "notify_channel_id": notify_channel_id},
            daemon=True
        )
        t.start()
        print(f"[DISCORD BOT] Đã khởi động Discord Admin & Interaction Bot trong luồng ngầm (Token: {bot_token[:10]}...).", flush=True)
    except Exception as e:
        print(f"[DISCORD BOT] Lỗi khởi động Discord Bot: {e}", flush=True)

start_discord_bot_thread()


class RequestHandler(BaseHTTPRequestHandler):
    def send_json(self, data: Any, status: int = 200):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS, HEAD")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Session-ID, X-Device-ID")
        self.end_headers()
        self.wfile.write(body)

    def send_html(self, html_content: str, status: int = 200):
        body = html_content.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS, HEAD")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Session-ID, X-Device-ID")
        self.end_headers()

    def do_HEAD(self):
        """Hỗ trợ UptimeRobot và các dịch vụ Ping kiểm tra trạng thái bằng phương thức HEAD"""
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()

    def get_session_info(self):
        """Trích xuất session_id và device_id của từng người dùng truy cập web"""
        sid = self.headers.get("X-Session-ID", "").strip()
        if not sid:
            cookie_header = self.headers.get("Cookie", "")
            match = re.search(r'iuh_session_id=([^;]+)', cookie_header)
            if match:
                sid = match.group(1).strip()
        if not sid:
            sid = "default_user"

        did = self.headers.get("X-Device-ID", "").strip()
        if not did:
            cookie_header = self.headers.get("Cookie", "")
            match = re.search(r'iuh_device_id=([^;]+)', cookie_header)
            if match:
                did = match.group(1).strip()

        session = session_mgr.get_or_create(session_id=sid, device_id=did)
        return sid, did, session

    def do_GET(self):
        # Tự động cập nhật server_url từ Host header của request hiện tại
        host = self.headers.get("Host", "").strip()
        if host:
            proto = self.headers.get("X-Forwarded-Proto", "http")
            cur_url = f"{proto}://{host}"
            if not session_mgr.server_url or ("localhost" in session_mgr.server_url and "localhost" not in host):
                session_mgr.set_server_url(cur_url)

        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/api/quick-register":
            self.handle_quick_register(parse_qs(parsed.query))
            return

        if path.startswith("/api/"):
            self.handle_api_get(path, parse_qs(parsed.query))
            return

        # Phục vụ Static Files từ thư mục web
        if path == "/" or path == "":
            file_path = os.path.join(WEB_DIR, "index.html")
        else:
            rel_path = path.lstrip("/")
            file_path = os.path.join(WEB_DIR, rel_path)

        if os.path.exists(file_path) and os.path.isfile(file_path):
            mime_type, _ = mimetypes.guess_type(file_path)
            mime_type = mime_type or "application/octet-stream"
            try:
                with open(file_path, "rb") as f:
                    content = f.read()
                self.send_response(200)
                self.send_header("Content-Type", f"{mime_type}; charset=utf-8" if "text" in mime_type or "javascript" in mime_type else mime_type)
                self.send_header("Content-Length", str(len(content)))
                self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
                self.send_header("Pragma", "no-cache")
                self.send_header("Expires", "0")
                self.end_headers()
                self.wfile.write(content)
            except Exception as e:
                self.send_json({"error": str(e)}, 500)
        else:
            self.send_json({"error": "File not found"}, 404)

    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path

        content_length = int(self.headers.get("Content-Length", 0))
        body_bytes = self.rfile.read(content_length)
        body = {}
        if body_bytes:
            try:
                body = json.loads(body_bytes.decode("utf-8"))
            except Exception:
                body = {}

        if path.startswith("/api/"):
            self.handle_api_post(path, body)
            return

        self.send_json({"error": "Unknown POST route"}, 404)

    def handle_api_get(self, path: str, query: Dict[str, Any]):
        sid, did, session = self.get_session_info()
        session.license_mgr.ensure_admin_for_mssv(session.client.user_info.get("mssv", ""), client_hwid=did)

        if path == "/api/status":
            self.send_json(session.get_status())

        elif path == "/api/license/status":
            self.send_json(session.license_mgr.get_license_status(client_hwid=did))

        elif path == "/api/captcha":
            res = session.client.get_captcha_base64()
            self.send_json(res)

        elif path == "/api/session/check":
            res = session.client.check_session()
            if session.license_mgr.ensure_admin_for_mssv(session.client.user_info.get("mssv", ""), client_hwid=did):
                session_mgr.save_sessions()
            self.send_json(res)

        elif path == "/api/activities":
            target = query.get("url", [session.config.get("target_url")])[0]
            res = session.client.fetch_activities(target)
            # Nếu quét tức thời bị rỗng (ví dụ do mạng hoặc phiên), dùng danh sách gần nhất mà Scanner đã phát hiện
            if not res.get("activities") and session.scanner.latest_activities:
                res["activities"] = session.scanner.latest_activities
                res["count"] = len(session.scanner.latest_activities)
                res["from_cache"] = True
                res["success"] = True
            self.send_json(res)

        elif path == "/api/logs":
            self.send_json({"logs": session.scanner.logs})

        elif path == "/api/config":
            cfg_data = dict(session.config)
            cfg_data["license_api_url"] = session_mgr.api_url
            cfg_data["lock_discord_webhook"] = session_mgr.lock_discord_webhook
            cfg_data["discord_invite_url"] = session_mgr.discord_invite_url
            cfg_data["has_default_webhook"] = bool(session_mgr.default_webhook_url)

            lic_stat = session.license_mgr.get_license_status(client_hwid=did)
            is_admin = lic_stat.get("is_licensed") and lic_stat.get("key") == "IUH-ADMIN-VIP-2026"
            cfg_data["is_admin"] = is_admin

            if session_mgr.lock_discord_webhook:
                if is_admin:
                    cfg_data["webhook_url"] = session_mgr.default_webhook_url
                else:
                    cfg_data["webhook_url"] = "🔒 Discord Server Chung (Đã kết nối)" if session_mgr.default_webhook_url else ""
            else:
                cfg_data["webhook_url"] = session.config.get("webhook_url") or session_mgr.default_webhook_url

            self.send_json(cfg_data)

        elif path == "/api/admin/list-keys":
            lic_stat = session.license_mgr.get_license_status(client_hwid=did)
            if not lic_stat.get("is_licensed") or lic_stat.get("key") != "IUH-ADMIN-VIP-2026":
                self.send_json({"success": False, "error": "Chỉ Admin Master Key mới có quyền truy cập."}, 403)
                return
            res = call_sheets_api(session_mgr.api_url, {"action": "list_keys"})
            self.send_json(res)

        elif path == "/api/quick-register":
            self.handle_quick_register(query)

        else:
            self.send_json({"error": "API route not found"}, 404)

    def handle_api_post(self, path: str, body: Dict[str, Any]):
        sid, did, session = self.get_session_info()
        session.license_mgr.ensure_admin_for_mssv(session.client.user_info.get("mssv", ""), client_hwid=did)

        if path == "/api/login":
            mssv = body.get("mssv", "")
            password = body.get("password", "")
            security_code = body.get("security_code", "")
            res = session.client.login(mssv, password, security_code)
            if res.get("success"):
                session.scanner.log(f"Đăng nhập thành công tài khoản: {mssv}", "success")
                session.config["phpsessid"] = session.client.get_current_phpsessid() or ""
                if session.license_mgr.ensure_admin_for_mssv(session.client.user_info.get("mssv") or mssv, client_hwid=did):
                    session.scanner.log(f"👑 Tự động kích hoạt quyền Admin Master cho MSSV {mssv}", "success")
                session_mgr.save_sessions()
            else:
                session.scanner.log(f"Đăng nhập thất bại: {res.get('error')}", "warning")
            self.send_json(res)

        elif path == "/api/logout":
            session_mgr.logout(sid)
            self.send_json({"success": True, "message": "Đã đăng xuất thành công."})

        elif path == "/api/set-cookie":
            phpsessid = body.get("phpsessid", "")
            session.client.set_session_cookie(phpsessid)
            check = session.client.check_session()
            session.scanner.log(f"Đã cập nhật PHPSESSID: {phpsessid[:10]}...", "info")
            session.config["phpsessid"] = phpsessid
            if session.license_mgr.ensure_admin_for_mssv(session.client.user_info.get("mssv", ""), client_hwid=did):
                session.scanner.log(f"👑 Tự động kích hoạt quyền Admin Master cho MSSV {session.client.user_info.get('mssv')}", "success")
            session_mgr.save_sessions()
            self.send_json({
                "success": True,
                "phpsessid": phpsessid,
                "session_status": check
            })

        elif path == "/api/license/activate":
            key = body.get("key", "")
            mssv = body.get("mssv", "") or session.client.user_info.get("mssv", "")
            client_hwid = body.get("hwid") or did
            res = session.license_mgr.activate_key(key=key, mssv=mssv, client_hwid=client_hwid)
            if res.get("success"):
                session.scanner.log(f"Kích hoạt License thành công! Hạn dùng: {res.get('license', {}).get('expires_at')}", "success")
                session_mgr.save_sessions()
            else:
                session.scanner.log(f"Kích hoạt License thất bại: {res.get('error')}", "warning")
            self.send_json(res)

        elif path == "/api/license/reset":
            session_mgr.reset_license(sid)
            self.send_json({"success": True, "message": "Đã hủy kích hoạt key của phiên này."})

        elif path == "/api/license/config":
            api_url = body.get("api_url", "")
            session_mgr.set_api_url(api_url)
            app_config["license_api_url"] = api_url
            save_config(app_config)
            self.send_json({"success": True, "api_url": api_url})

        elif path == "/api/discord/test":
            webhook_url = body.get("webhook_url")
            if not session_mgr.lock_discord_webhook and webhook_url:
                session.notifier.set_webhook_url(webhook_url)
                session.config["webhook_url"] = webhook_url
                session_mgr.save_sessions()
            elif session_mgr.lock_discord_webhook and session_mgr.default_webhook_url:
                session.notifier.set_webhook_url(session_mgr.default_webhook_url)

            mssv = session.client.user_info.get("mssv") or body.get("mssv") or ""
            student_info = f"MSSV {mssv}" if mssv else "Khách vãng lai"
            res = session.notifier.send_test_message(student_info=student_info)
            if res.get("success"):
                session.scanner.log(f"Đã gửi tin nhắn thử nghiệm Discord thành công! ({student_info})", "success")
            else:
                session.scanner.log(f"Lỗi gửi tin Discord: {res.get('error')}", "danger")
            self.send_json(res)

        elif path == "/api/config":
            if session_mgr.lock_discord_webhook:
                # Không cho khách ghi đè webhook server
                body["webhook_url"] = session_mgr.default_webhook_url
            session.update_config(body)
            if "license_api_url" in body:
                session_mgr.set_api_url(body["license_api_url"])
                app_config["license_api_url"] = body["license_api_url"]
                save_config(app_config)
            session_mgr.save_sessions()
            self.send_json({"success": True, "config": session.config})

        elif path == "/api/scanner/start":
            current_mssv = session.client.user_info.get("mssv", "")
            if not session.license_mgr.is_valid_to_run(current_mssv, client_hwid=did):
                lic_stat = session.license_mgr.get_license_status(client_hwid=did)
                err_msg = lic_stat.get("error") or "Vui lòng kích hoạt License Key để bắt đầu săn slot!"
                session.scanner.log(f"Bị chặn: {err_msg}", "warning")
                self.send_json({"success": False, "error": err_msg})
                return
            res = session.scanner.start()
            session_mgr.save_sessions()
            self.send_json(res)

        elif path == "/api/scanner/stop":
            res = session.scanner.stop()
            session_mgr.save_sessions()
            self.send_json(res)

        elif path == "/api/register":
            current_mssv = session.client.user_info.get("mssv", "")
            if not session.license_mgr.is_valid_to_run(current_mssv, client_hwid=did):
                self.send_json({"success": False, "error": "Vui lòng kích hoạt License Key để đăng ký hoạt động."})
                return
            reg_url = body.get("register_url")
            act_id = body.get("activity_id")
            session.scanner.log(f"Người dùng gửi yêu cầu đăng ký thủ công cho: {act_id or reg_url}", "info")
            res = session.client.register_activity(register_url=reg_url, activity_id=act_id)
            if res.get("success"):
                session.scanner.log(f"Đăng ký thành công: {res.get('message')}", "success")
            else:
                session.scanner.log(f"Đăng ký thất bại: {res.get('error') or res.get('message')}", "warning")
            self.send_json(res)

        elif path == "/api/admin/create-key":
            lic_stat = session.license_mgr.get_license_status(client_hwid=did)
            if not lic_stat.get("is_licensed") or lic_stat.get("key") != "IUH-ADMIN-VIP-2026":
                self.send_json({"success": False, "error": "Chỉ Admin Master Key mới có quyền tạo Key."}, 403)
                return
            customer_name = body.get("customer_name", "Khách hàng")
            plan_type = body.get("plan_type", "Gói 1 Tháng")
            days = body.get("days", 30)
            mssv = body.get("mssv", "")
            key_name = body.get("key", "")
            res = call_sheets_api(session_mgr.api_url, {
                "action": "create_key",
                "key": key_name,
                "customer_name": customer_name,
                "plan_type": plan_type,
                "days": days,
                "mssv": mssv
            })
            self.send_json(res)

        elif path == "/api/admin/action-key":
            lic_stat = session.license_mgr.get_license_status(client_hwid=did)
            if not lic_stat.get("is_licensed") or lic_stat.get("key") != "IUH-ADMIN-VIP-2026":
                self.send_json({"success": False, "error": "Chỉ Admin Master Key mới có quyền thao tác."}, 403)
                return
            action = body.get("action", "")
            key_target = body.get("key", "")
            days = body.get("days", 30)
            new_mssv = body.get("new_mssv", "")
            res = call_sheets_api(session_mgr.api_url, {
                "action": action,
                "key": key_target,
                "days": days,
                "new_mssv": new_mssv
            })
            self.send_json(res)

        elif path == "/api/admin/discord-config":
            lic_stat = session.license_mgr.get_license_status(client_hwid=did)
            if not lic_stat.get("is_licensed") or lic_stat.get("key") != "IUH-ADMIN-VIP-2026":
                self.send_json({"success": False, "error": "Chỉ Admin Master Key mới có quyền cấu hình Discord Server."}, 403)
                return
            wh_url = body.get("webhook_url", "").strip()
            inv_url = body.get("discord_invite_url", "").strip()
            lock_wh = body.get("lock_discord_webhook", True)
            session_mgr.set_discord_config(webhook_url=wh_url, invite_url=inv_url, lock_webhook=lock_wh)
            app_config["webhook_url"] = wh_url
            app_config["discord_invite_url"] = inv_url
            app_config["lock_discord_webhook"] = lock_wh
            save_config(app_config)
            session_mgr.save_sessions()
            self.send_json({
                "success": True,
                "message": "Đã lưu và áp dụng cấu hình Discord Server cho toàn bộ khách hàng!",
                "webhook_url": wh_url,
                "discord_invite_url": inv_url,
                "lock_discord_webhook": lock_wh
            })

        elif path == "/api/quick-register":
            self.handle_quick_register(body)

        else:
            self.send_json({"error": "Unknown POST route"}, 404)

    def handle_quick_register(self, query: Dict[str, Any]):
        """Xử lý đăng ký hoạt động 1-Click từ Discord và trả về giao diện đẹp mắt"""
        def get_val(k):
            v = query.get(k, "")
            if isinstance(v, list):
                return v[0].strip() if v else ""
            return str(v).strip()

        act_id = get_val("id")
        reg_url = get_val("url")
        act_title = get_val("title")
        target_sid = get_val("sid")

        # Tìm session: ưu tiên target_sid nếu có, nếu không tìm phiên đang đăng nhập
        session = None
        if target_sid and target_sid in session_mgr.sessions:
            session = session_mgr.sessions[target_sid]
        else:
            with session_mgr.lock:
                for s in session_mgr.sessions.values():
                    if s.client.is_logged_in:
                        session = s
                        break
                if not session and "default_user" in session_mgr.sessions:
                    session = session_mgr.sessions["default_user"]

        if not session:
            sid, did, session = self.get_session_info()

        # Kiểm tra phiên đăng nhập IUH
        if not session.client.is_logged_in:
            html_out = render_quick_register_result(
                success=False,
                title=act_title or f"Hoạt động #{act_id}",
                message="Chưa có phiên đăng nhập IUH hợp lệ!",
                detail="Tài khoản IUH chưa đăng nhập trên Tool hoặc PHPSESSID đã hết hạn. Vui lòng mở Web Dashboard để đăng nhập tài khoản trước khi thực hiện đăng ký.",
                act_id=act_id,
                reg_url=reg_url,
                student_info="Chưa đăng nhập",
                elapsed_ms=0,
                server_url=session_mgr.server_url
            )
            self.send_html(html_out, status=401)
            return

        # Kiểm tra license key
        curr_mssv = session.client.user_info.get("mssv", "")
        if not session.license_mgr.is_valid_to_run(curr_mssv, client_hwid=session.device_id):
            lic_stat = session.license_mgr.get_license_status(client_hwid=session.device_id)
            err_msg = lic_stat.get("error") or "License Key chưa được kích hoạt hoặc đã hết hạn!"
            html_out = render_quick_register_result(
                success=False,
                title=act_title or f"Hoạt động #{act_id}",
                message="Lỗi Bản Quyền (License)",
                detail=err_msg,
                act_id=act_id,
                reg_url=reg_url,
                student_info=f"MSSV: {curr_mssv}" if curr_mssv else "Chưa kích hoạt",
                elapsed_ms=0,
                server_url=session_mgr.server_url
            )
            self.send_html(html_out, status=403)
            return

        # Thực hiện gọi request đăng ký hoạt động
        res = session.client.register_activity(register_url=reg_url or None, activity_id=act_id or None)
        success = res.get("success", False)
        msg = res.get("message", "")
        err = res.get("error", "")
        elapsed_ms = res.get("elapsed_ms", 0)
        user_info = session.client.user_info
        st_name = user_info.get("name") or "Sinh viên IUH"
        st_mssv = user_info.get("mssv") or curr_mssv
        student_display = f"{st_name} ({st_mssv})" if st_mssv else st_name

        session.scanner.log(
            f"⚡ [DISCORD 1-CLICK] Đăng ký hoạt động '{act_title or act_id}': {'Thành công' if success else 'Thất bại'} ({elapsed_ms}ms) ➔ {msg or err}",
            "success" if success else "warning"
        )

        accept_header = self.headers.get("Accept", "")
        if "application/json" in accept_header and "text/html" not in accept_header:
            self.send_json(res)
            return

        html_out = render_quick_register_result(
            success=success,
            title=act_title or f"Hoạt động #{act_id}",
            message=msg if success else (err or "Đăng ký không thành công"),
            detail="Hệ thống đã gửi lệnh đăng ký chiếm slot trực tiếp lên máy chủ doantn.iuh.edu.vn thành công." if success else (res.get("snippet") or "Hoạt động có thể đã đủ số lượng slot hoặc cổng trường từ chối yêu cầu."),
            act_id=act_id,
            reg_url=reg_url,
            student_info=student_display,
            elapsed_ms=elapsed_ms,
            server_url=session_mgr.server_url
        )
        self.send_html(html_out, status=200 if success else 400)


def run(port: int = 5000):
    server_address = ("", port)
    httpd = HTTPServer(server_address, RequestHandler)
    print(f"============================================================")
    print(f"  ⚡ IUH Activity Hunter - Multi-Tenant Web SaaS Server")
    print(f"  🌐 URL: http://localhost:{port}")
    print(f"  🔐 License System: {'Google Sheets Connected' if session_mgr.api_url else 'Ready'}")
    print(f"============================================================")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nĐang tắt server...")
        session_mgr.save_sessions()
        httpd.server_close()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    run(port=port)
