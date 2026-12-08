"""
Discord Notifier: Module gửi thông báo tức thì qua Discord Webhook
Sử dụng thư viện tiêu chuẩn Python (urllib.request, json).
Gửi Rich Embed đẹp mắt với màu sắc trực quan và âm thanh thông báo Discord.
"""

import urllib.request
import urllib.parse
import json
import ssl
import time
from typing import Dict, Any, Optional, List


class DiscordNotifier:
    def __init__(self, webhook_url: Optional[str] = None):
        self.webhook_url = webhook_url.strip() if webhook_url else ""
        self.ssl_context = ssl.create_default_context()
        self.ssl_context.check_hostname = False
        self.ssl_context.verify_mode = ssl.CERT_NONE

    def set_webhook_url(self, webhook_url: str):
        self.webhook_url = webhook_url.strip()

    def _get_target_urls(self) -> List[str]:
        if not self.webhook_url:
            return []
        urls = []
        # Máy chủ Render/Cloud luôn bị Discord trực tiếp chặn 429 (global rate limits)
        # và lewisakura bị Cloudflare chặn 403 Turnstile.
        # Sử dụng proxy newstargeted chuyên dụng không có Cloudflare bot challenge:
        if "discord.com" in self.webhook_url:
            urls.append(self.webhook_url.replace("discord.com", "webhook.newstargeted.com"))
            urls.append(self.webhook_url)
            urls.append(self.webhook_url.replace("discord.com", "discordapp.com"))
        elif "discordapp.com" in self.webhook_url:
            urls.append(self.webhook_url.replace("discordapp.com", "webhook.newstargeted.com"))
            urls.append(self.webhook_url)
        else:
            urls.append(self.webhook_url)
        return urls

    def send_raw(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Gửi raw JSON payload đến Discord Webhook với tự động vượt lỗi 429 / 403 trên Cloud và fallback components"""
        if not self.webhook_url:
            return {"success": False, "error": "Chưa cấu hình Discord Webhook URL."}

        target_urls = self._get_target_urls()
        last_error = ""

        for target_url in target_urls:
            try:
                data = json.dumps(payload).encode("utf-8")
                req = urllib.request.Request(
                    target_url,
                    data=data,
                    headers={
                        "Content-Type": "application/json",
                        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) IUH-Bot/2.0"
                    },
                    method="POST"
                )
                with urllib.request.urlopen(req, timeout=10, context=self.ssl_context) as resp:
                    if 200 <= resp.status < 300:
                        return {
                            "success": True,
                            "status_code": resp.status
                        }
            except urllib.error.HTTPError as e:
                err_msg = e.read().decode('utf-8', errors='ignore') if hasattr(e, 'read') else str(e)
                # Nếu dính HTTP 400 do Webhook thông thường không hỗ trợ components, tự động gỡ components và gửi lại
                if e.code == 400 and "components" in payload:
                    payload_no_comp = dict(payload)
                    payload_no_comp.pop("components", None)
                    return self.send_raw(payload_no_comp)

                if "<html" in err_msg.lower() or "cloudflare" in err_msg.lower():
                    err_msg = f"HTTP {e.code} (Máy chủ Cloudflare chặn dải IP)"
                last_error = f"Lỗi Discord HTTP {e.code}: {err_msg}"
                # Nếu dính 403 hoặc 429 (Cloudflare/Discord chặn), thử tiếp endpoint dự phòng tiếp theo
                if e.code in [403, 429]:
                    continue
            except Exception as e:
                last_error = f"Lỗi kết nối Discord: {str(e)}"
                continue

        return {"success": False, "error": last_error}

    def send_test_message(self, student_info: str = "", server_url: Optional[str] = None) -> Dict[str, Any]:
        """Gửi thông báo thử nghiệm kết nối Webhook kèm nút bấm"""
        fields = [
            {"name": "Trạng thái", "value": "🟢 Online & Sẵn sàng", "inline": True},
            {"name": "Thời gian", "value": time.strftime("%H:%M:%S %d/%m/%Y"), "inline": True}
        ]
        if student_info:
            fields.append({"name": "Sinh viên kiểm tra", "value": student_info, "inline": False})

        base_srv = (server_url or "").strip().rstrip("/")
        if not base_srv:
            base_srv = "http://localhost:5000"

        fields.append({
            "name": "⚡ Tính năng nút bấm Discord",
            "value": f"✅ Hệ thống đã hỗ trợ nút bấm **Đăng ký ngay** khi có slot hoạt động mới!\n👉 [**Mở Web Dashboard Tool**]({base_srv}/)",
            "inline": False
        })

        payload: Dict[str, Any] = {
            "username": "IUH Activity Hunter",
            "avatar_url": "https://doantn.iuh.edu.vn/templates/images/logo.png",
            "content": f"🔔 **[TEST THÔNG BÁO]** Bot săn hoạt động IUH đã kết nối thành công!{f' ({student_info})' if student_info else ''}",
            "embeds": [
                {
                    "title": "✅ Kết nối Discord Webhook thành công",
                    "description": "Hệ thống sẵn sàng nhận thông báo slot hoạt động Đoàn - Hội IUH tức thì kèm nút tương tác.",
                    "color": 3447003, # Blue
                    "fields": fields,
                    "footer": {
                        "text": "IUH Activity Hunter Bot • Phát triển dành riêng cho sinh viên IUH"
                    }
                }
            ],
            "components": [
                {
                    "type": 1,
                    "components": [
                        {
                            "type": 2,
                            "style": 5,
                            "label": "💻 Mở Web Dashboard",
                            "url": f"{base_srv}/"
                        },
                        {
                            "type": 2,
                            "style": 5,
                            "label": "🌐 Cổng Đoàn doantn.iuh.edu.vn",
                            "url": "https://doantn.iuh.edu.vn/home.html"
                        }
                    ]
                }
            ]
        }
        return self.send_raw(payload)

    def send_slot_detected(
        self,
        activity_title: str,
        slot_info: str,
        register_url: Optional[str] = None,
        activity_id: Optional[str] = None,
        auto_registered: bool = False,
        register_result: Optional[str] = None,
        ping_everyone: bool = True,
        server_url: Optional[str] = None,
        session_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Bắn thông báo khẩn cấp khi phát hiện hoạt động mới hoặc còn slot.
        Đính kèm nút 'Đăng ký ngay' (1-Click) để người dùng có thể đăng ký tức thì từ Discord
        ngay cả khi tắt chế độ tự đăng ký.
        """
        title = "🎉 ĐÃ TỰ ĐỘNG ĐĂNG KÝ THÀNH CÔNG!" if auto_registered else "🔥 CÓ SLOT MỚI - BẤM ĐĂNG KÝ NGAY!"
        color = 3066993 if auto_registered else 15964690 # Green or Orange

        content = "@everyone ⚡ **CÓ HOẠT ĐỘNG MỚI CÒN SLOT!**" if ping_everyone else "⚡ **CÓ HOẠT ĐỘNG MỚI CÒN SLOT!**"

        base_srv = (server_url or "").strip().rstrip("/")
        if not base_srv:
            base_srv = "http://localhost:5000"

        # Tạo link Đăng ký 1-Click
        q_params = {}
        if activity_id:
            q_params["id"] = activity_id
        if register_url:
            q_params["url"] = register_url
        if activity_title:
            q_params["title"] = activity_title
        if session_id:
            q_params["sid"] = session_id

        quick_register_url = f"{base_srv}/api/quick-register?{urllib.parse.urlencode(q_params)}"
        portal_url = register_url or "https://doantn.iuh.edu.vn/home.html"
        dashboard_url = f"{base_srv}/"

        fields = [
            {"name": "📌 Tên hoạt động", "value": f"**{activity_title}**", "inline": False},
            {"name": "🎯 Tình trạng slot", "value": f"`{slot_info}`", "inline": True}
        ]

        if activity_id:
            fields.append({"name": "🆔 ID Hoạt động", "value": f"`{activity_id}`", "inline": True})

        fields.append({"name": "⏰ Thời gian quét", "value": time.strftime("%H:%M:%S %d/%m/%Y"), "inline": True})

        if auto_registered and register_result:
            fields.append({"name": "🤖 Kết quả Auto-Register", "value": f"✅ {register_result}", "inline": False})

        # Hộp hành động trực quan (Call-to-Action) nổi bật trong nội dung tin nhắn
        if not auto_registered:
            action_box = (
                f"```yaml\n"
                f"⚡ Chế độ Tự đăng ký đang TẮT. Hãy bấm link bên dưới để đăng ký ngay!\n"
                f"```\n"
                f"👉 [**⚡ BẤM VÀO ĐÂY ĐỂ ĐĂNG KÝ NGAY (1-CLICK QUA TOOL)**]({quick_register_url})\n"
                f"🔗 [**Mở Cổng doantn.iuh.edu.vn Trực Tiếp**]({portal_url})\n"
                f"💻 [**Mở Web Dashboard Quản Lý Tool**]({dashboard_url})"
            )
            fields.append({"name": "⚡ HÀNH ĐỘNG KHẨN CẤP", "value": action_box, "inline": False})
        else:
            action_box = (
                f"👉 [**Xem Chi Tiết / Kiểm Tra Trên Cổng Đoàn**]({portal_url})\n"
                f"💻 [**Mở Web Dashboard Quản Lý**]({dashboard_url})"
            )
            fields.append({"name": "🔗 Liên kết truy cập", "value": action_box, "inline": False})

        # Các nút bấm tương tác (Discord Buttons)
        button_items: List[Dict[str, Any]] = [
            {
                "type": 2, # Button
                "style": 5, # Link Button
                "label": "⚡ ĐĂNG KÝ NGAY (1-Click)",
                "url": quick_register_url
            },
            {
                "type": 2, # Button
                "style": 5, # Link Button
                "label": "🔗 Mở Portal IUH",
                "url": portal_url
            },
            {
                "type": 2, # Button
                "style": 5, # Link Button
                "label": "💻 Web Dashboard",
                "url": dashboard_url
            }
        ]

        payload: Dict[str, Any] = {
            "username": "IUH Activity Hunter",
            "avatar_url": "https://doantn.iuh.edu.vn/templates/images/logo.png",
            "content": content,
            "embeds": [
                {
                    "title": title,
                    "description": "Hoạt động Đoàn - Hội IUH vừa xuất hiện chỗ trống! Bấm nút bên dưới để chiếm slot.",
                    "color": color,
                    "fields": fields,
                    "footer": {
                        "text": "IUH Activity Hunter Bot • Bấm nút 'Đăng Ký Ngay' để chiếm slot tức thì"
                    }
                }
            ],
            "components": [
                {
                    "type": 1, # Action Row
                    "components": button_items
                }
            ]
        }
        return self.send_raw(payload)

    def send_session_expired_alert(self) -> Dict[str, Any]:
        """Cảnh báo khi Cookie/Session IUH hết hạn cần đăng nhập lại"""
        payload = {
            "username": "IUH Activity Hunter",
            "avatar_url": "https://doantn.iuh.edu.vn/templates/images/logo.png",
            "content": "⚠️ **CẢNH BÁO: PHIÊN ĐĂNG NHẬP IUH ĐÃ HẾT HẠN!**",
            "embeds": [
                {
                    "title": "❌ Cần gia hạn phiên đăng nhập",
                    "description": "Cookie hoặc phiên làm việc trên `doantn.iuh.edu.vn` đã hết hạn. Bot không thể quét hoặc auto-register nếu chưa có phiên hợp lệ.",
                    "color": 15158332, # Red
                    "fields": [
                        {"name": "Cách xử lý", "value": "Mở Dashboard của Tool tại máy tính để đăng nhập lại hoặc dán PHPSESSID mới.", "inline": False}
                    ],
                    "footer": {
                        "text": "IUH Activity Hunter Bot"
                    }
                }
            ]
        }
        return self.send_raw(payload)
