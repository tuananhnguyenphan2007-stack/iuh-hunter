"""
IUH Hunter - Discord Bot (Admin License & Quick Register Interactive Bot)
Hỗ trợ:
1. Đăng ký hoạt động trực tiếp qua nút bấm trên Discord (Interactive Button)
2. Lệnh chat đăng ký tức thì: !dangky <mã_hoạt_động> (hoặc !dk <mã_hoạt_động>)
3. Cài đặt kênh bắn slot: !setchannel
4. Quản lý và cấp phát License Key trực tiếp qua Discord:
   - !taokey <thời_hạn> <tên_khách> [mssv] : Tạo key mới và tự ghi vào Google Sheets
   - !khoakey <mã_key>                     : Khóa key trên Google Sheets
   - !mokey <mã_key>                       : Mở khóa key trên Google Sheets
   - !giahan <mã_key> <số_ngày>            : Gia hạn thêm ngày dùng
   - !resetmay <mã_key>                    : Xóa mã máy cũ để khách đổi thiết bị
   - !checkkey <mã_key>                    : Kiểm tra trạng thái key trên Google Sheets
   - !status                               : Xem trạng thái tài khoản IUH & Hunter
   - !helpkey                              : Xem bảng hướng dẫn lệnh
"""

import os
import sys
import json
import urllib.request
import urllib.parse
import ssl
import time
import asyncio
from typing import Dict, Any, Optional

CONFIG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")

try:
    import discord
    from discord.ext import commands
    HAS_DISCORD_LIB = True
except ImportError:
    HAS_DISCORD_LIB = False


# Biến toàn cục để liên lạc giữa luồng Scanner và Discord Bot
_bot_instance = None
_session_mgr_instance = None
_notify_channel_id = None
_bot_loop = None


def call_sheets_api(api_url: str, params: Dict[str, Any]) -> Dict[str, Any]:
    """Gọi trực tiếp lên Google Apps Script Web App"""
    if not api_url:
        return {"success": False, "error": "Chưa cấu hình LICENSE_API_URL."}

    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE

    query_str = urllib.parse.urlencode(params)
    sep = "&" if "?" in api_url else "?"
    full_url = f"{api_url}{sep}{query_str}"

    req = urllib.request.Request(
        full_url,
        headers={"User-Agent": "Mozilla/5.0 IUH-Hunter-DiscordBot/2.0"}
    )
    try:
        with urllib.request.urlopen(req, timeout=10, context=ctx) as resp:
            data = resp.read().decode("utf-8")
            return json.loads(data)
    except Exception as e:
        return {"success": False, "error": f"Lỗi gọi Google Sheets: {str(e)}"}


def notify_slot_from_scanner(
    activity_title: str,
    slot_info: str,
    register_url: Optional[str] = None,
    activity_id: Optional[str] = None,
    auto_registered: bool = False,
    register_result: Optional[str] = None,
    ping_everyone: bool = True,
    server_url: str = ""
):
    """Được gọi từ Scanner thread để bắn tin kèm Interactive Button lên Discord Channel"""
    global _bot_instance, _bot_loop, _notify_channel_id
    if not _bot_instance or not _bot_loop or not _notify_channel_id:
        return

    try:
        asyncio.run_coroutine_threadsafe(
            _async_send_slot_announcement(
                activity_title=activity_title,
                slot_info=slot_info,
                register_url=register_url,
                activity_id=activity_id,
                auto_registered=auto_registered,
                register_result=register_result,
                ping_everyone=ping_everyone,
                server_url=server_url
            ),
            _bot_loop
        )
    except Exception as e:
        print(f"[DISCORD BOT] Lỗi lên lịch gửi tin: {e}", flush=True)


async def _async_send_slot_announcement(
    activity_title: str,
    slot_info: str,
    register_url: Optional[str] = None,
    activity_id: Optional[str] = None,
    auto_registered: bool = False,
    register_result: Optional[str] = None,
    ping_everyone: bool = True,
    server_url: str = ""
):
    global _bot_instance, _notify_channel_id
    if not _bot_instance or not _notify_channel_id:
        return

    try:
        ch_id = int(_notify_channel_id)
        channel = _bot_instance.get_channel(ch_id)
        if not channel:
            channel = await _bot_instance.fetch_channel(ch_id)
        if not channel:
            return

        title = "🎉 ĐÃ TỰ ĐỘNG ĐĂNG KÝ THÀNH CÔNG!" if auto_registered else "🔥 CÓ SLOT MỚI - BẤM ĐĂNG KÝ NGAY!"
        color = 0x10b981 if auto_registered else 0xf59e0b
        content = "@everyone ⚡ **CÓ HOẠT ĐỘNG MỚI CÒN SLOT!**" if ping_everyone else "⚡ **CÓ HOẠT ĐỘNG MỚI CÒN SLOT!**"

        embed = discord.Embed(
            title=title,
            description="Hoạt động Đoàn - Hội IUH vừa xuất hiện chỗ trống! Bấm nút bên dưới để đăng ký trực tiếp trên Discord.",
            color=color
        )
        embed.add_field(name="📌 Tên hoạt động", value=f"**{activity_title}**", inline=False)
        embed.add_field(name="🎯 Tình trạng slot", value=f"`{slot_info}`", inline=True)
        if activity_id:
            embed.add_field(name="🆔 ID Hoạt động", value=f"`{activity_id}`", inline=True)
        embed.add_field(name="⏰ Thời gian", value=time.strftime("%H:%M:%S %d/%m/%Y"), inline=True)

        if auto_registered and register_result:
            embed.add_field(name="🤖 Kết quả Auto-Register", value=f"✅ {register_result}", inline=False)

        embed.set_footer(text="IUH Hunter Bot • Bấm nút 'Đăng Ký Ngay' để bot chiếm slot cho bạn!")

        view = discord.ui.View(timeout=None)

        # 1. Nút tương tác chính: Bấm ĐĂNG KÝ NGAY TRỰC TIẾP TRÊN DISCORD
        act_id_val = str(activity_id or "").strip()
        view.add_item(discord.ui.Button(
            style=discord.ButtonStyle.success,
            label="⚡ ĐĂNG KÝ NGAY",
            emoji="⚡",
            custom_id=f"btn_quick_reg:{act_id_val}"
        ))

        # 2. Nút Link tới Cổng Đoàn
        portal_target = register_url or "https://doantn.iuh.edu.vn/home.html"
        view.add_item(discord.ui.Button(
            style=discord.ButtonStyle.link,
            label="🔗 Cổng doantn.iuh.edu.vn",
            url=portal_target
        ))

        # 3. Nút Link tới Web Dashboard nếu có server_url
        if server_url:
            view.add_item(discord.ui.Button(
                style=discord.ButtonStyle.link,
                label="💻 Web Dashboard",
                url=server_url.rstrip("/") + "/"
            ))

        await channel.send(content=content, embed=embed, view=view)
    except Exception as e:
        print(f"[DISCORD BOT] Lỗi bắn tin qua bot: {e}", flush=True)


async def handle_bot_quick_register(interaction: discord.Interaction, act_id: str):
    """Xử lý sự kiện khi người dùng bấm nút ⚡ ĐĂNG KÝ NGAY trên tin nhắn Discord"""
    await interaction.response.defer(ephemeral=True)
    global _session_mgr_instance
    if not _session_mgr_instance:
        await interaction.followup.send("⚠️ **Lỗi:** Hệ thống Session Manager chưa sẵn sàng.", ephemeral=True)
        return

    # Tìm session hợp lệ: phiên đang đăng nhập
    target_session = None
    with _session_mgr_instance.lock:
        for s in _session_mgr_instance.sessions.values():
            if s.client.is_logged_in:
                target_session = s
                break
        if not target_session and "default_user" in _session_mgr_instance.sessions:
            target_session = _session_mgr_instance.sessions["default_user"]

    if not target_session or not target_session.client.is_logged_in:
        await interaction.followup.send(
            "⚠️ **Chưa có tài khoản IUH nào đăng nhập trên Tool!**\n"
            "Vui lòng truy cập Web Dashboard để đăng nhập hoặc cập nhật mã PHPSESSID trước khi đăng ký.",
            ephemeral=True
        )
        return

    # Kiểm tra license
    curr_mssv = target_session.client.user_info.get("mssv", "")
    if not target_session.license_mgr.is_valid_to_run(curr_mssv, client_hwid=target_session.device_id):
        await interaction.followup.send(
            "⚠️ **License Key chưa hợp lệ hoặc đã hết hạn!** Vui lòng kích hoạt key trên Dashboard.",
            ephemeral=True
        )
        return

    # Thực hiện đăng ký
    reg_res = target_session.client.register_activity(activity_id=act_id)
    target_session.scanner.log(
        f"⚡ [DISCORD BOT CLICK] {interaction.user.name} bấm đăng ký ID {act_id} ➔ {reg_res.get('message') or reg_res.get('error')}",
        "success" if reg_res.get("success") else "warning"
    )

    if reg_res.get("success"):
        emb = discord.Embed(
            title="🎉 ĐÃ ĐĂNG KÝ THÀNH CÔNG!",
            description=f"Chúc mừng bạn **{interaction.user.display_name}**! Hoạt động mã `{act_id}` đã được đăng ký thành công.",
            color=0x10b981
        )
        user_info = target_session.client.user_info
        emb.add_field(name="🎓 Sinh viên", value=f"{user_info.get('name', 'N/A')} (`{user_info.get('mssv', 'N/A')}`)", inline=True)
        emb.add_field(name="⏱️ Tốc độ xử lý", value=f"{reg_res.get('elapsed_ms', 0)}ms", inline=True)
        emb.add_field(name="💬 Phản hồi", value=reg_res.get("message", "Thành công"), inline=False)
        await interaction.followup.send(embed=emb, ephemeral=True)
    else:
        err = reg_res.get("error") or reg_res.get("message") or "Hoạt động đã hết slot hoặc phiên hết hạn."
        emb = discord.Embed(
            title="⚠️ ĐĂNG KÝ THẤT BẠI",
            description=f"Không thể đăng ký hoạt động mã `{act_id}`.\n**Lý do:** {err}",
            color=0xef4444
        )
        emb.add_field(name="👉 Thử lại thủ công", value=f"[Bấm vào đây để vào cổng Đoàn](https://doantn.iuh.edu.vn/dang-ky.html?id={act_id})", inline=False)
        await interaction.followup.send(embed=emb, ephemeral=True)


def run_bot(token: str, api_url: str, session_mgr: Any = None, notify_channel_id: Any = None):
    """Khởi động Discord Bot và các tính năng tương tác"""
    if not HAS_DISCORD_LIB:
        print("[DISCORD BOT] Thư viện discord.py chưa được cài đặt. Chạy 'pip install discord.py' để kích hoạt.")
        return

    global _session_mgr_instance, _notify_channel_id
    _session_mgr_instance = session_mgr
    _notify_channel_id = notify_channel_id

    intents = discord.Intents.default()
    intents.message_content = True

    bot = commands.Bot(command_prefix="!", intents=intents, help_command=None)

    @bot.event
    async def on_ready():
        global _bot_instance, _bot_loop
        _bot_instance = bot
        _bot_loop = asyncio.get_event_loop()
        print(f"============================================================", flush=True)
        print(f"  🤖 Discord Bot đã kết nối thành công: {bot.user}", flush=True)
        print(f"  🎯 Kênh nhận thông báo slot: {_notify_channel_id or 'Chưa cài đặt (gõ !setchannel để chọn kênh)'}", flush=True)
        print(f"============================================================", flush=True)
        await bot.change_presence(activity=discord.Activity(type=discord.ActivityType.watching, name="IUH Săn Slot & License"))

    # BẮT SỰ KIỆN CLICK NÚT BẤM (BUTTON INTERACTIONS)
    @bot.event
    async def on_interaction(interaction: discord.Interaction):
        if interaction.type == discord.InteractionType.component:
            cid = interaction.data.get("custom_id", "")
            if cid.startswith("btn_quick_reg:"):
                act_id = cid.split(":", 1)[1].strip()
                await handle_bot_quick_register(interaction, act_id)
                return

    # LỆNH: !dangky <id> hoặc !dk <id>
    @bot.command(name="dangky", aliases=["dk"])
    async def cmd_dangky(ctx, activity_id: str):
        """Đăng ký ngay hoạt động theo mã ID: !dangky <mã_hoạt_động> (Ví dụ: !dangky 4196)"""
        act_clean = "".join(c for c in activity_id if c.isdigit()) or activity_id.strip()
        if not act_clean:
            await ctx.send("❌ **Cú pháp:** `!dangky <mã_hoạt_động>` (Ví dụ: `!dangky 4196` hoặc `!dk 4196`)")
            return

        async with ctx.typing():
            global _session_mgr_instance
            if not _session_mgr_instance:
                await ctx.send("⚠️ Hệ thống Session Manager chưa sẵn sàng.")
                return

            target_session = None
            with _session_mgr_instance.lock:
                for s in _session_mgr_instance.sessions.values():
                    if s.client.is_logged_in:
                        target_session = s
                        break
                if not target_session and "default_user" in _session_mgr_instance.sessions:
                    target_session = _session_mgr_instance.sessions["default_user"]

            if not target_session or not target_session.client.is_logged_in:
                await ctx.send("⚠️ **Chưa có tài khoản IUH nào đăng nhập trên Tool!** Vui lòng mở Web Dashboard để đăng nhập.")
                return

            curr_mssv = target_session.client.user_info.get("mssv", "")
            if not target_session.license_mgr.is_valid_to_run(curr_mssv, client_hwid=target_session.device_id):
                await ctx.send("⚠️ **License Key chưa hợp lệ hoặc đã hết hạn!** Vui lòng kích hoạt key trên Dashboard.")
                return

            reg_res = target_session.client.register_activity(activity_id=act_clean)
            target_session.scanner.log(
                f"⚡ [DISCORD CHAT CMD] {ctx.author.name} gõ lệnh !dk {act_clean} ➔ {reg_res.get('message') or reg_res.get('error')}",
                "success" if reg_res.get("success") else "warning"
            )

            if reg_res.get("success"):
                emb = discord.Embed(
                    title="🎉 ĐÃ ĐĂNG KÝ THÀNH CÔNG!",
                    description=f"Chúc mừng bạn **{ctx.author.display_name}**! Hoạt động mã `{act_clean}` đã được đăng ký thành công.",
                    color=0x10b981
                )
                user_info = target_session.client.user_info
                emb.add_field(name="🎓 Sinh viên", value=f"{user_info.get('name', 'N/A')} (`{user_info.get('mssv', 'N/A')}`)", inline=True)
                emb.add_field(name="⏱️ Tốc độ xử lý", value=f"{reg_res.get('elapsed_ms', 0)}ms", inline=True)
                emb.add_field(name="💬 Phản hồi", value=reg_res.get("message", "Thành công"), inline=False)
                await ctx.send(embed=emb)
            else:
                err = reg_res.get("error") or reg_res.get("message") or "Hoạt động đã hết slot hoặc phiên hết hạn."
                emb = discord.Embed(
                    title="⚠️ ĐĂNG KÝ THẤT BẠI",
                    description=f"Không thể đăng ký hoạt động mã `{act_clean}`.\n**Lý do:** {err}",
                    color=0xef4444
                )
                emb.add_field(name="👉 Thử lại thủ công", value=f"[Bấm vào đây để vào cổng Đoàn](https://doantn.iuh.edu.vn/dang-ky.html?id={act_clean})", inline=False)
                await ctx.send(embed=emb)

    # LỆNH: !setchannel
    @bot.command(name="setchannel")
    async def cmd_setchannel(ctx):
        """Đặt kênh hiện tại làm kênh nhận thông báo slot hoạt động kèm nút bấm"""
        global _notify_channel_id
        _notify_channel_id = str(ctx.channel.id)
        # Lưu vào config.json
        try:
            cfg = {}
            if os.path.exists(CONFIG_FILE):
                with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                    cfg = json.load(f)
            cfg["notify_channel_id"] = str(ctx.channel.id)
            with open(CONFIG_FILE, "w", encoding="utf-8") as f:
                json.dump(cfg, f, indent=2, ensure_ascii=False)
        except Exception as e:
            print(f"Lỗi lưu notify_channel_id: {e}")

        await ctx.send(f"✅ **Đã cài đặt kênh <#{ctx.channel.id}> làm Kênh Nhận Cảnh Báo Slot Hoạt Động!**\nKhi phát hiện slot mới, bot sẽ bắn tin kèm nút **⚡ ĐĂNG KÝ NGAY** trực tiếp vào đây.")

    # LỆNH: !status
    @bot.command(name="status", aliases=["trangthai"])
    async def cmd_status(ctx):
        """Xem trạng thái tool và tài khoản IUH đang chạy"""
        global _session_mgr_instance
        if not _session_mgr_instance:
            await ctx.send("⚠️ Session Manager chưa sẵn sàng.")
            return

        with _session_mgr_instance.lock:
            active_sess = []
            for s in _session_mgr_instance.sessions.values():
                if s.client.is_logged_in:
                    u = s.client.user_info
                    active_sess.append(f"• **{u.get('name', 'N/A')}** (`{u.get('mssv', 'N/A')}`) - Quét: {'🟢 Chạy' if s.scanner.is_running else '🔴 Dừng'}")

        embed = discord.Embed(title="📊 TRẠNG THÁI HỆ THỐNG IUH HUNTER", color=0x38bdf8)
        embed.add_field(name="Kênh nhận cảnh báo", value=f"<#{_notify_channel_id}>" if _notify_channel_id else "Chưa đặt (`!setchannel`)", inline=True)
        embed.add_field(name="Tổng phiên kết nối", value=str(len(_session_mgr_instance.sessions)), inline=True)
        if active_sess:
            embed.add_field(name="Tài khoản IUH đang online", value="\n".join(active_sess[:10]), inline=False)
        else:
            embed.add_field(name="Tài khoản IUH", value="⚠️ Chưa có tài khoản nào đăng nhập", inline=False)

        await ctx.send(embed=embed)

    # LỆNH: !taokey
    @bot.command(name="taokey")
    async def cmd_taokey(ctx, duration: str = "30d", customer_name: str = "Khách", mssv: str = ""):
        """Tạo mã License Key mới: !taokey <30d/60d/vinhvien> <tên_khách> [mssv]"""
        dur_clean = duration.lower().strip()
        days = 30
        plan_title = "Gói 1 Tháng"

        if "vinh" in dur_clean or "forever" in dur_clean or "999" in dur_clean:
            days = 99999
            plan_title = "Gói Vĩnh Viễn"
        else:
            num_str = "".join([c for c in dur_clean if c.isdigit()])
            if num_str:
                days = int(num_str)
                plan_title = f"Gói {days} Ngày"

        async with ctx.typing():
            res = call_sheets_api(api_url, {
                "action": "create_key",
                "customer_name": customer_name,
                "days": days,
                "plan_type": plan_title,
                "mssv": mssv
            })

        if not res.get("success"):
            await ctx.send(f"❌ **Lỗi tạo Key:** {res.get('error') or 'Không thể kết nối Google Sheets'}")
            return

        key_gen = res.get("key")
        exp_date = res.get("expires_at")

        embed = discord.Embed(
            title="⚡ TẠO LICENSE KEY THÀNH CÔNG!",
            description="Thông tin bản quyền đã được ghi trực tiếp vào Google Sheets.",
            color=0x10b981
        )
        embed.add_field(name="🔑 Mã License Key", value=f"`{key_gen}`", inline=False)
        embed.add_field(name="👤 Khách hàng", value=customer_name, inline=True)
        embed.add_field(name="📦 Gói cấp phép", value=plan_title, inline=True)
        embed.add_field(name="📅 Hạn sử dụng", value=f"`{exp_date}`", inline=True)
        if mssv:
            embed.add_field(name="🎓 Khóa cứng MSSV", value=f"`{mssv}`", inline=True)

        embed.set_footer(text="IUH Activity Hunter • Admin Remote License Manager")
        await ctx.send(embed=embed)

        msg_template = (
            f"📋 **MẪU TIN NHẮN BÀN GIAO CHO KHÁCH (CHỈ CẦN COPY & GỬI):**\n"
            f"```text\n"
            f"🎉 Chào bạn, đây là thông tin kích hoạt bản quyền Tool Săn Slot IUH Hunter:\n\n"
            f"🔑 Mã License Key: {key_gen}\n"
            f"📦 Gói: {plan_title}\n"
            f"📅 Hạn dùng đến: {exp_date}\n\n"
            f"📌 HƯỚNG DẪN KÍCH HOẠT:\n"
            f"1. Mở Web Tool của bạn lên.\n"
            f"2. Bấm vào nút '🔑 Kích hoạt Key' ở góc trên bên phải.\n"
            f"3. Dán mã key ở trên vào và bấm 'Kích Hoạt Ngay'.\n\n"
            f"⚠️ Lưu ý: Mỗi key tự động khóa vào 1 thiết bị/tài khoản duy nhất. Chúc bạn săn slot thành công!\n"
            f"```"
        )
        await ctx.send(msg_template)

    # LỆNH: !khoakey
    @bot.command(name="khoakey")
    async def cmd_khoakey(ctx, key: str):
        """Khóa khẩn cấp một key: !khoakey <mã_key>"""
        async with ctx.typing():
            res = call_sheets_api(api_url, {"action": "ban", "key": key.strip().upper()})
        if res.get("success"):
            await ctx.send(f"🔒 **Đã khóa thành công License Key:** `{key}` trên Google Sheets!")
        else:
            await ctx.send(f"❌ **Lỗi:** {res.get('error') or 'Không tìm thấy Key'}")

    # LỆNH: !mokey
    @bot.command(name="mokey")
    async def cmd_mokey(ctx, key: str):
        """Mở khóa lại một key: !mokey <mã_key>"""
        async with ctx.typing():
            res = call_sheets_api(api_url, {"action": "unban", "key": key.strip().upper()})
        if res.get("success"):
            await ctx.send(f"🔓 **Đã mở khóa thành công License Key:** `{key}` trên Google Sheets!")
        else:
            await ctx.send(f"❌ **Lỗi:** {res.get('error') or 'Không tìm thấy Key'}")

    # LỆNH: !giahan
    @bot.command(name="giahan")
    async def cmd_giahan(ctx, key: str, days: int = 30):
        """Gia hạn thêm ngày: !giahan <mã_key> <số_ngày>"""
        async with ctx.typing():
            res = call_sheets_api(api_url, {"action": "extend", "key": key.strip().upper(), "days": days})
        if res.get("success"):
            await ctx.send(f"🎉 **Đã gia hạn thêm {days} ngày cho Key `{key}`!** Hạn mới: `{res.get('expires_at')}`")
        else:
            await ctx.send(f"❌ **Lỗi gia hạn:** {res.get('error') or 'Không tìm thấy Key'}")

    # LỆNH: !resetmay
    @bot.command(name="resetmay")
    async def cmd_resetmay(ctx, key: str):
        """Xóa mã máy cũ để khách đổi sang máy tính mới: !resetmay <mã_key>"""
        async with ctx.typing():
            res = call_sheets_api(api_url, {"action": "reset_device", "key": key.strip().upper()})
        if res.get("success"):
            await ctx.send(f"🔄 **Đã xóa mã thiết bị cũ của Key `{key}`.** Khách giờ có thể kích hoạt trên máy mới!")
        else:
            await ctx.send(f"❌ **Lỗi:** {res.get('error') or 'Không tìm thấy Key'}")

    # LỆNH: !checkkey
    @bot.command(name="checkkey")
    async def cmd_checkkey(ctx, key: str):
        """Kiểm tra trạng thái key: !checkkey <mã_key>"""
        async with ctx.typing():
            res = call_sheets_api(api_url, {"action": "check", "key": key.strip().upper()})
        if res.get("valid") or res.get("success"):
            embed = discord.Embed(title=f"🔎 THÔNG TIN KEY: {key.upper()}", color=0x38bdf8)
            embed.add_field(name="Khách hàng", value=res.get("customer_name", "N/A"), inline=True)
            embed.add_field(name="MSSV", value=res.get("mssv") or "Chưa gắn", inline=True)
            embed.add_field(name="Gói", value=res.get("plan_type", "Tiêu chuẩn"), inline=True)
            embed.add_field(name="Hạn dùng", value=res.get("expires_at", "Vĩnh viễn"), inline=True)
            embed.add_field(name="Trạng thái", value="🟢 Hợp lệ (Active)", inline=True)
            await ctx.send(embed=embed)
        else:
            await ctx.send(f"⚠️ **Key không hợp lệ hoặc đã bị khóa:** {res.get('error')}")

    # LỆNH: !helpkey / !help
    @bot.command(name="helpkey", aliases=["help"])
    async def cmd_helpkey(ctx):
        """Bảng hướng dẫn lệnh"""
        embed = discord.Embed(title="📖 DANH SÁCH LỆNH BOT IUH HUNTER", color=0x8b5cf6)
        embed.add_field(name="⚡ `!dangky <mã_id>` (hoặc `!dk <id>`)", value="Đăng ký ngay hoạt động Đoàn theo mã ID trực tiếp trên Discord!", inline=False)
        embed.add_field(name="📍 `!setchannel`", value="Đặt kênh này làm nơi nhận thông báo slot kèm nút bấm tương tác", inline=False)
        embed.add_field(name="📊 `!status`", value="Xem trạng thái hoạt động của tool và tài khoản IUH", inline=False)
        embed.add_field(name="🔑 `!taokey <hạn> <tên> [mssv]`", value="Tạo key mới (Ví dụ: `!taokey 30d NguyenVanA` hoặc `!taokey vinhvien TranVanB 25635931`)", inline=False)
        embed.add_field(name="🔒 `!khoakey <key>`", value="Khóa khẩn cấp 1 key trên Google Sheet", inline=False)
        embed.add_field(name="🔓 `!mokey <key>`", value="Mở khóa lại key đã bị khóa", inline=False)
        embed.add_field(name="⏳ `!giahan <key> <ngày>`", value="Cộng thêm số ngày dùng (Ví dụ: `!giahan IUH-XXX 30`)", inline=False)
        embed.add_field(name="🔄 `!resetmay <key>`", value="Xóa mã máy cũ để khách đổi sang laptop mới", inline=False)
        embed.add_field(name="🔎 `!checkkey <key>`", value="Xem thông tin chi tiết của key trên Google Sheet", inline=False)
        embed.set_footer(text="IUH Hunter Bot • Hỗ trợ tương tác trực tiếp 24/7")
        await ctx.send(embed=embed)

    try:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        loop.run_until_complete(bot.start(token))
    except Exception as e:
        print(f"[DISCORD BOT] Lỗi chạy bot: {e}", flush=True)
