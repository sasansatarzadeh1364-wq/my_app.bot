import asyncio
import logging
import os
import random
import re
import shutil
import time
from datetime import datetime

from aiogram import BaseMiddleware, Bot, Dispatcher, Router
from aiogram.filters import BaseFilter, Command, CommandObject
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    TelegramObject,
)
from aiohttp import web
from dotenv import load_dotenv

from database import Database
from web_panel import make_app

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN", "8888900886:AAFREyxjReO1XLJG0BA_5fRu8TUhE9Hnvrc")
ADMIN_IDS = {int(x) for x in os.getenv("ADMIN_IDS", "").split(",") if x.strip()}
LOG_CHANNEL_ID = int(os.getenv("LOG_CHANNEL_ID", "0") or "0")
DB_PATH = os.getenv("DB_PATH", "bot.db")
WEB_PORT = int(os.getenv("WEB_PORT", "8000") or "8000")
BACKUP_DIR = "backups"
EXPIRY_WINDOW_SECONDS = 3 * 86400

START_TIME = int(time.time())

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
log = logging.getLogger("bot")

db = Database(DB_PATH)
router = Router()

FUN_LINES = [
    "🚀 ربات با کافئین کار می‌کنه، هیچ وقت نمی‌خوابه!",
    "⚡ پینگ ۰ میلی‌ثانیه، سرعت نور!",
    "🤖 من یه رباتم، ولی حس می‌کنم قلب دارم!",
    "🔥 امروز روز خوبیه برای یه پورت فعال!",
    "🛸 هیچ بیگانه‌ای نمی‌تونه دیتابیس ما رو هک کنه!",
]

JOKES = [
    "به یه برنامه‌نویس گفتن برو نون بگیر، گفت: نون رو تو متغیر نگه دارم یا مستقیم بفرستم؟",
    "چرا برنامه‌نویس‌ها عینک می‌زنن؟ چون نمی‌تونن C# ببینن!",
    "یه دیتابیس به روانپزشک مراجعه کرد: همه منو JOIN می‌کنن ولی هیچ‌کس DELETE نمی‌کنه!",
    "به یه سرور گفتن چرا داغ کردی؟ گفت: ترافیک سنگین بود، رفتم تو حالت Overload!",
    "پایتون به جاوا گفت: تو چرا اینقدر طولانی می‌نویسی؟ گفت: مگه نگفتن کد باید خوانا باشه!",
]

FORTUNES = [
    "🔮 امروز یه خبر خوب در راهه؛ انرژی مثبتت رو حفظ کن!",
    "🌟 ستاره‌ها می‌گن امروز بهترین روز برای شروع یه کار جدیده!",
    "🔥 انرژی امروزت بالاست؛ ازش برای رسیدن به هدفت استفاده کن!",
    "🍀 شانس امروز همراهته، ولی یادت نره بکاپ بگیری!",
    "⚡ یه ایده‌ی ناب ذهنت رو درگیر می‌کنه؛ جدی بگیرش!",
]

CHALLENGES = [
    "🎯 چالش امروز: یه اسکریپت بنویس که خودکار بکاپ بگیره!",
    "🎯 چالش امروز: به یه دوستت یاد بده ربات چطور کار می‌کنه!",
    "🎯 چالش امروز: یه قابلیت جدید به ربات اضافه کن!",
    "🎯 چالش امروز: ساختار جدول‌های دیتابیس رو بررسی کن!",
]

DICE_FACES = ["⚀", "⚁", "⚂", "⚃", "⚄", "⚅"]


def fmt_time(ts):
    if not ts:
        return "—"
    return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M")


def fmt_uptime(sec):
    h, rem = divmod(int(sec), 3600)
    m, s = divmod(rem, 60)
    return f"{h} ساعت و {m} دقیقه و {s} ثانیه"


def parse_int(s):
    if s is None:
        return None
    s = str(s).strip()
    if not s:
        return None
    try:
        return int(s)
    except ValueError:
        return None


def parse_port(s):
    if s is None:
        return None
    s = str(s).strip()
    if not s:
        return None
    if s.isdigit():
        n = int(s)
        if 1 <= n <= 65535:
            return str(n)
        return None
    if re.fullmatch(r"[A-Za-z0-9_-]{2,32}", s):
        return s
    return None


def valid_port(port):
    if port is None:
        return False
    s = str(port)
    if s.isdigit():
        return 1 <= int(s) <= 65535
    return bool(re.fullmatch(r"[A-Za-z0-9_-]{2,32}", s))


def parts_of(args):
    return (args or "").split()


def is_admin(user_id):
    return user_id in ADMIN_IDS


def make_backup():
    os.makedirs(BACKUP_DIR, exist_ok=True)
    fname = f"{BACKUP_DIR}/bot_{datetime.now().strftime('%Y%m%d_%H%M%S')}.db"
    shutil.copy2(DB_PATH, fname)
    size_kb = os.path.getsize(fname) / 1024
    backups = sorted(
        [f for f in os.listdir(BACKUP_DIR) if f.startswith("bot_") and f.endswith(".db")]
    )
    for old in backups[:-10]:
        try:
            os.remove(os.path.join(BACKUP_DIR, old))
        except OSError:
            pass
    return fname, size_kb


async def log_action(bot: Bot, message: Message):
    if not LOG_CHANNEL_ID:
        return
    try:
        await bot.send_message(
            LOG_CHANNEL_ID,
            f"🔧 <b>عملیات ادمین</b>\n"
            f"👤 ادمین: {message.from_user.full_name}\n"
            f"🆔 <code>{message.from_user.id}</code>\n"
            f"💬 دستور: <code>{message.text or ''}</code>\n"
            f"📍 چت: <code>{message.chat.id}</code>",
            parse_mode="HTML",
        )
    except Exception as e:
        log.warning("log_action failed: %s", e)


class AdminFilter(BaseFilter):
    async def __call__(self, message: Message) -> bool:
        return bool(message.from_user and message.from_user.id in ADMIN_IDS)


class AdminLogMiddleware(BaseMiddleware):
    async def __call__(self, handler, event: TelegramObject, data: dict):
        if isinstance(event, Message) and event.from_user and event.from_user.id in ADMIN_IDS:
            await log_action(event.bot, event)
        return await handler(event, data)


async def resolve_user(message: Message, parts):
    if message.reply_to_message and message.reply_to_message.from_user:
        return message.reply_to_message.from_user.id, parts
    if not parts:
        return None, parts
    uid = parse_int(parts[0])
    if uid is None:
        return None, parts
    return uid, parts[1:]


def kb_main():
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="🔌 پورت‌های من", callback_data="user_my_ports"),
            InlineKeyboardButton(text="💰 موجودی من", callback_data="user_my_balance"),
        ],
        [
            InlineKeyboardButton(text="🎲 سرگرمی", callback_data="fun_menu"),
            InlineKeyboardButton(text="🛠️ پنل ادمین", callback_data="admin_panel"),
        ],
        [
            InlineKeyboardButton(text="✨ پالس ربات", callback_data="fun_pulse"),
        ],
    ])


def kb_admin():
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="📊 آمار زنده", callback_data="admin_stats"),
            InlineKeyboardButton(text="✨ پالس", callback_data="fun_pulse"),
        ],
        [
            InlineKeyboardButton(text="💾 بکاپ دیتابیس", callback_data="admin_backup"),
            InlineKeyboardButton(text="🧹 راهنما", callback_data="admin_help_cb"),
        ],
        [
            InlineKeyboardButton(text="🔔 تست هشدار انقضا", callback_data="admin_test_expiry"),
            InlineKeyboardButton(text="🌐 آدرس وب‌پنل", callback_data="admin_web_info"),
        ],
        [
            InlineKeyboardButton(text="⏳ تمدید پورت‌ها", callback_data="admin_renew_menu"),
        ],
        [
            InlineKeyboardButton(text="🔙 بازگشت", callback_data="main_menu"),
        ],
    ])


def kb_fun():
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="😂 جوک", callback_data="fun_joke"),
            InlineKeyboardButton(text="🔮 فال روز", callback_data="fun_fortune"),
        ],
        [
            InlineKeyboardButton(text="🎲 تاس شانس", callback_data="fun_dice"),
            InlineKeyboardButton(text="🎯 چالش", callback_data="fun_challenge"),
        ],
        [
            InlineKeyboardButton(text="🔙 بازگشت", callback_data="main_menu"),
        ],
    ])


def kb_back():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 بازگشت به منو", callback_data="main_menu")]
    ])

@router.message(Command("start"))
async def cmd_start(message: Message):
    await db.register_or_touch_user(message.from_user.id)
    name = message.from_user.first_name or "دوست من"
    text = (
        f"سلام <b>{name}</b>! 👋\n"
        f"به ربات مدیریت پورت خوش اومدی.\n\n"
        f"از دکمه‌های زیر استفاده کن یا دستور بزن:"
    )
    await message.answer(text, parse_mode="HTML", reply_markup=kb_main())


@router.message(Command("panel"), AdminFilter())
async def cmd_panel(message: Message):
    await message.answer(
        "🛠️ <b>پنل مدیریت</b>\nیه گزینه رو انتخاب کن:",
        parse_mode="HTML",
        reply_markup=kb_admin(),
    )


@router.message(Command("fun"))
async def cmd_fun(message: Message):
    await message.answer(
        "🎲 <b>بخش سرگرمی</b>\nیه گزینه انتخاب کن:",
        parse_mode="HTML",
        reply_markup=kb_fun(),
    )


@router.message(Command("my_ports"))
async def cmd_my_ports(message: Message):
    ports = await db.user_ports(message.from_user.id)
    now = int(time.time())
    if not ports:
        await message.answer("🔌 هنوز هیچ پورتی به حساب تو متصل نیست.")
        return
    lines = ["🔌 <b>پورت‌های تو:</b>"]
    for port, exp in ports:
        active = exp and exp > now
        status = "✅ فعال" if active else "❌ منقضی"
        lines.append(f"• <code>{port}</code> — {status} — {fmt_time(exp)}")
    await message.answer("\n".join(lines), parse_mode="HTML")


@router.message(Command("my_balance"))
async def cmd_my_balance(message: Message):
    bal = await db.get_balance(message.from_user.id)
    if bal is None:
        await message.answer("💰 هنوز حسابی برای تو ثبت نشده. اول /start بزن.")
        return
    await message.answer(f"💰 موجودی تو: <code>{bal}</code>", parse_mode="HTML")


@router.message(Command("stats"), AdminFilter())
async def cmd_stats(message: Message):
    stats = await db.get_stats()
    db_size = os.path.getsize(DB_PATH) / 1024 if os.path.exists(DB_PATH) else 0
    uptime = fmt_uptime(int(time.time()) - START_TIME)
    await message.answer(
        "📊 <b>آمار زنده ربات</b>\n"
        f"👥 کاربران: <code>{stats['users']}</code>\n"
        f"🔌 پورت‌ها: <code>{stats['ports']}</code> (فعال: <code>{stats['active_ports']}</code>)\n"
        f"🔗 اتصال‌ها: <code>{stats['links']}</code>\n"
        f"💰 مجموع موجودی: <code>{stats['total_balance']}</code>\n"
        f"🗄️ حجم دیتابیس: <code>{db_size:.1f} KB</code>\n"
        f"⏱️ آپ‌تایم: <code>{uptime}</code>",
        parse_mode="HTML",
    )


@router.message(Command("web"), AdminFilter())
async def cmd_web(message: Message):
    await message.answer(
        f"🌐 <b>پنل وب فعاله!</b>\n"
        f"از مرورگر گوشی باز کن:\n"
        f"<code>http://127.0.0.1:{WEB_PORT}</code>",
        parse_mode="HTML",
    )


@router.callback_query(lambda c: c.data == "main_menu")
async def cb_main_menu(call: CallbackQuery):
    await call.answer()
    try:
        await call.message.edit_text(
            "🏠 منوی اصلی:\nیه گزینه رو انتخاب کن:",
            parse_mode="HTML",
            reply_markup=kb_main(),
        )
    except Exception:
        await call.message.answer("🏠 منوی اصلی:", parse_mode="HTML", reply_markup=kb_main())


@router.callback_query(lambda c: c.data == "admin_panel")
async def cb_admin_panel(call: CallbackQuery):
    if not is_admin(call.from_user.id):
        await call.answer("⛔ فقط ادمین!", show_alert=True)
        return
    await call.answer()
    try:
        await call.message.edit_text(
            "🛠️ <b>پنل مدیریت</b>\nیه گزینه رو انتخاب کن:",
            parse_mode="HTML",
            reply_markup=kb_admin(),
        )
    except Exception:
        await call.message.answer("🛠️ <b>پنل مدیریت</b>", parse_mode="HTML", reply_markup=kb_admin())


@router.callback_query(lambda c: c.data == "user_my_ports")
async def cb_my_ports(call: CallbackQuery):
    await call.answer()
    ports = await db.user_ports(call.from_user.id)
    now = int(time.time())
    if not ports:
        text = "🔌 هنوز هیچ پورتی به حساب تو متصل نیست."
    else:
        lines = ["🔌 <b>پورت‌های تو:</b>"]
        for port, exp in ports:
            active = exp and exp > now
            status = "✅ فعال" if active else "❌ منقضی"
            lines.append(f"• <code>{port}</code> — {status} — {fmt_time(exp)}")
        text = "\n".join(lines)
    await call.message.edit_text(text, parse_mode="HTML", reply_markup=kb_back())


@router.callback_query(lambda c: c.data == "user_my_balance")
async def cb_my_balance(call: CallbackQuery):
    await call.answer()
    bal = await db.get_balance(call.from_user.id)
    if bal is None:
        text = "💰 هنوز حسابی برای تو ثبت نشده. اول /start بزن."
    else:
        text = f"💰 موجودی تو: <code>{bal}</code>"
    await call.message.edit_text(text, parse_mode="HTML", reply_markup=kb_back())

@router.callback_query(lambda c: c.data == "admin_stats")
async def cb_admin_stats(call: CallbackQuery):
    if not is_admin(call.from_user.id):
        await call.answer("⛔ فقط ادمین!", show_alert=True)
        return
    await call.answer()
    stats = await db.get_stats()
    db_size = os.path.getsize(DB_PATH) / 1024 if os.path.exists(DB_PATH) else 0
    uptime = fmt_uptime(int(time.time()) - START_TIME)
    text = (
        "📊 <b>آمار زنده ربات</b>\n"
        f"👥 کاربران: <code>{stats['users']}</code>\n"
        f"🔌 پورت‌ها: <code>{stats['ports']}</code> (فعال: <code>{stats['active_ports']}</code>)\n"
        f"🔗 اتصال‌ها: <code>{stats['links']}</code>\n"
        f"💰 مجموع موجودی: <code>{stats['total_balance']}</code>\n"
        f"🗄️ حجم دیتابیس: <code>{db_size:.1f} KB</code>\n"
        f"⏱️ آپ‌تایم: <code>{uptime}</code>"
    )
    await call.message.edit_text(text, parse_mode="HTML", reply_markup=kb_admin())


@router.callback_query(lambda c: c.data == "admin_backup")
async def cb_admin_backup(call: CallbackQuery):
    if not is_admin(call.from_user.id):
        await call.answer("⛔ فقط ادمین!", show_alert=True)
        return
    await call.answer("در حال بکاپ...")
    try:
        fname, size_kb = make_backup()
        text = f"✅ بکاپ ساخته شد!\n📁 <code>{fname}</code>\n📦 حجم: <code>{size_kb:.1f} KB</code>"
    except Exception as e:
        text = f"❌ خطا در بکاپ: <code>{e}</code>"
    await call.message.edit_text(text, parse_mode="HTML", reply_markup=kb_admin())


@router.callback_query(lambda c: c.data == "admin_help_cb")
async def cb_admin_help(call: CallbackQuery):
    if not is_admin(call.from_user.id):
        await call.answer("⛔ فقط ادمین!", show_alert=True)
        return
    await call.answer()
    text = (
        "🧹 <b>راهنمای سریع</b>\n"
        "/port PORT\n"
        "/port_add_days PORT DAYS\n"
        "/user_attach_port USER_ID PORT\n"
        "/user_info USER_ID\n"
        "/stats\n"
        "/web\n"
        "/admin_help"
    )
    await call.message.edit_text(text, parse_mode="HTML", reply_markup=kb_admin())


@router.callback_query(lambda c: c.data == "admin_web_info")
async def cb_admin_web_info(call: CallbackQuery):
    if not is_admin(call.from_user.id):
        await call.answer("⛔ فقط ادمین!", show_alert=True)
        return
    await call.answer()
    text = (
        f"🌐 <b>پنل وب زنده</b>\n"
        f"<code>http://127.0.0.1:{WEB_PORT}</code>\n\n"
        f"هر ۵ ثانیه خودش آپدیت می‌شه!"
    )
    await call.message.edit_text(text, parse_mode="HTML", reply_markup=kb_admin())


@router.callback_query(lambda c: c.data == "admin_test_expiry")
async def cb_admin_test_expiry(call: CallbackQuery):
    if not is_admin(call.from_user.id):
        await call.answer("⛔ فقط ادمین!", show_alert=True)
        return
    await call.answer("در حال بررسی...")
    count = await run_expiry_check(call.bot)
    await call.message.edit_text(
        f"🔔 بررسی انجام شد. تعداد هشدارها: <code>{count}</code>",
        parse_mode="HTML",
        reply_markup=kb_admin(),
    )


@router.callback_query(lambda c: c.data == "fun_menu")
async def cb_fun_menu(call: CallbackQuery):
    await call.answer()
    try:
        await call.message.edit_text(
            "🎲 <b>بخش سرگرمی</b>\nیه گزینه انتخاب کن:",
            parse_mode="HTML",
            reply_markup=kb_fun(),
        )
    except Exception:
        await call.message.answer("🎲 <b>بخش سرگرمی</b>", parse_mode="HTML", reply_markup=kb_fun())


@router.callback_query(lambda c: c.data == "fun_pulse")
async def cb_fun_pulse(call: CallbackQuery):
    await call.answer()
    text = (
        f"{random.choice(FUN_LINES)}\n\n"
        f"⏱️ ربات از {fmt_uptime(int(time.time()) - START_TIME)} پیش بیداره.\n"
        f"✨ همه‌چیز اوکیه!"
    )
    await call.message.edit_text(text, parse_mode="HTML", reply_markup=kb_back())


@router.callback_query(lambda c: c.data == "fun_joke")
async def cb_fun_joke(call: CallbackQuery):
    await call.answer()
    text = f"😂 <b>جوک روز:</b>\n\n{random.choice(JOKES)}"
    await call.message.edit_text(text, parse_mode="HTML", reply_markup=kb_fun())


@router.callback_query(lambda c: c.data == "fun_fortune")
async def cb_fun_fortune(call: CallbackQuery):
    await call.answer()
    text = f"🔮 <b>فال و انرژی امروز:</b>\n\n{random.choice(FORTUNES)}"
    await call.message.edit_text(text, parse_mode="HTML", reply_markup=kb_fun())


@router.callback_query(lambda c: c.data == "fun_dice")
async def cb_fun_dice(call: CallbackQuery):
    await call.answer()
    n = random.randint(1, 6)
    face = DICE_FACES[n - 1]
    msg = {
        1: "امروز یه کم استراحت کن!",
        2: "یه قدم کوچیک کافیه!",
        3: "تعادل خوبه!",
        4: "شانس باهات یاره!",
        5: "انرژی فوق‌العاده‌ای داری!",
        6: "🎉 تاس شش! امروز روز توئه!",
    }[n]
    text = f"🎲 تاس شانس: {face} <b>({n})</b>\n\n{msg}"
    await call.message.edit_text(text, parse_mode="HTML", reply_markup=kb_fun())


@router.callback_query(lambda c: c.data == "fun_challenge")
async def cb_fun_challenge(call: CallbackQuery):
    await call.answer()
    text = f"🎯 <b>چالش امروز:</b>\n\n{random.choice(CHALLENGES)}"
    await call.message.edit_text(text, parse_mode="HTML", reply_markup=kb_fun())

@router.message(Command("port"), AdminFilter())
async def cmd_port(message: Message, command: CommandObject):
    port = parse_port(command.args)
    if not valid_port(port):
        await message.answer("کاربرد: <code>/port PORT</code>", parse_mode="HTML")
        return
    info = await db.get_port_info(port)
    if not info:
        await message.answer(f"پورت <code>{port}</code> ثبت نشده.", parse_mode="HTML")
        return
    now = int(time.time())
    active = info["expires_at"] and info["expires_at"] > now
    status = "✅ فعال" if active else "❌ منقضی"
    await message.answer(
        f"🔌 پورت: <code>{port}</code>\n"
        f"وضعیت: {status}\n"
        f"انقضا: {fmt_time(info['expires_at'])}\n"
        f"کاربران: <code>{info['users']}</code>",
        parse_mode="HTML",
    )


@router.message(Command("port_add_days", "AddPortDays"), AdminFilter())
async def cmd_port_add_days(message: Message, command: CommandObject):
    parts = parts_of(command.args)
    if len(parts) < 2:
        await message.answer("کاربرد: <code>/port_add_days PORT DAYS</code>", parse_mode="HTML")
        return
    port = parse_port(parts[0])
    days = parse_int(parts[1])
    if not valid_port(port) or days is None or days <= 0:
        await message.answer("ورودی نامعتبر است.")
        return
    new_exp = await db.add_days(port, days)
    await message.answer(
        f"✅ پورت <code>{port}</code> {days} روز افزایش یافت.\nانقضا: {fmt_time(new_exp)}",
        parse_mode="HTML",
    )


@router.message(Command("ports_add_days_all_active", "AddDaysAllActive"), AdminFilter())
async def cmd_add_days_all(message: Message, command: CommandObject):
    days = parse_int(command.args)
    if days is None or days <= 0:
        await message.answer("کاربرد: <code>/ports_add_days_all_active DAYS</code>", parse_mode="HTML")
        return
    n = await db.add_days_all_active(days)
    await message.answer(f"✅ {n} پورت فعال {days} روز افزایش یافت.", parse_mode="HTML")


@router.message(Command("port_transfer_owner"), AdminFilter())
async def cmd_transfer_owner(message: Message, command: CommandObject):
    parts = parts_of(command.args)
    if len(parts) < 2:
        await message.answer("کاربرد: <code>/port_transfer_owner PORT USER_ID</code>", parse_mode="HTML")
        return
    port = parse_port(parts[0])
    uid = parse_int(parts[1])
    if not valid_port(port) or uid is None:
        await message.answer("ورودی نامعتبر است.")
        return
    await db.transfer_owner(port, uid)
    await message.answer(f"✅ مالکیت پورت <code>{port}</code> به <code>{uid}</code> منتقل شد.", parse_mode="HTML")


@router.message(Command("user_info"), AdminFilter())
async def cmd_user_info(message: Message, command: CommandObject):
    uid, _ = await resolve_user(message, parts_of(command.args))
    if uid is None:
        await message.answer("کاربرد: <code>/user_info USER_ID</code>", parse_mode="HTML")
        return
    user = await db.get_user(uid)
    if not user:
        await message.answer(f"کاربر <code>{uid}</code> یافت نشد.", parse_mode="HTML")
        return
    ports = await db.user_ports(uid)
    now = int(time.time())
    lines = [f"👤 <code>{uid}</code>", f"💰 موجودی: <code>{user[1]}</code>"]
    for port, exp in ports:
        active = exp and exp > now
        status = "✅" if active else "❌"
        lines.append(f"• <code>{port}</code> {status} {fmt_time(exp)}")
    await message.answer("\n".join(lines), parse_mode="HTML")


@router.message(Command("user_attach_port"), AdminFilter())
async def cmd_attach(message: Message, command: CommandObject):
    uid, rest = await resolve_user(message, parts_of(command.args))
    if uid is None or not rest:
        await message.answer("کاربرد: <code>/user_attach_port USER_ID PORT</code>", parse_mode="HTML")
        return
    port = parse_port(rest[0])
    if not valid_port(port):
        await message.answer("پورت نامعتبر.")
        return
    await db.attach_port(uid, port)
    await message.answer(f"✅ پورت <code>{port}</code> به <code>{uid}</code> متصل شد.", parse_mode="HTML")


@router.message(Command("user_detach_port"), AdminFilter())
async def cmd_detach(message: Message, command: CommandObject):
    uid, rest = await resolve_user(message, parts_of(command.args))
    if uid is None or not rest:
        await message.answer("کاربرد: <code>/user_detach_port USER_ID PORT</code>", parse_mode="HTML")
        return
    port = parse_port(rest[0])
    if not valid_port(port):
        await message.answer("پورت نامعتبر.")
        return
    await db.detach_port(uid, port)
    await message.answer(f"✅ پورت <code>{port}</code> از <code>{uid}</code> جدا شد.", parse_mode="HTML")


@router.message(Command("user_balance"), AdminFilter())
async def cmd_balance(message: Message, command: CommandObject):
    uid, _ = await resolve_user(message, parts_of(command.args))
    if uid is None:
        await message.answer("کاربرد: <code>/user_balance USER_ID</code>", parse_mode="HTML")
        return
    bal = await db.get_balance(uid)
    if bal is None:
        await message.answer(f"کاربر <code>{uid}</code> یافت نشد.", parse_mode="HTML")
        return
    await message.answer(f"💰 موجودی <code>{uid}</code>: <code>{bal}</code>", parse_mode="HTML")


@router.message(Command("user_add_balance"), AdminFilter())
async def cmd_add_balance(message: Message, command: CommandObject):
    uid, rest = await resolve_user(message, parts_of(command.args))
    if uid is None or not rest:
        await message.answer("کاربرد: <code>/user_add_balance USER_ID AMOUNT</code>", parse_mode="HTML")
        return
    amount = parse_int(rest[0])
    if amount is None:
        await message.answer("مقدار نامعتبر.")
        return
    await db.add_balance(uid, amount)
    await message.answer(f"✅ موجودی <code>{uid}</code> به <code>{amount}</code> اضافه شد.", parse_mode="HTML")


@router.message(Command("users_add_balance_all"), AdminFilter())
async def cmd_add_balance_all(message: Message, command: CommandObject):
    amount = parse_int(command.args)
    if amount is None:
        await message.answer("کاربرد: <code>/users_add_balance_all AMOUNT</code>", parse_mode="HTML")
        return
    await db.add_balance_all(amount)
    await message.answer(f"✅ به همه کاربران <code>{amount}</code> اضافه شد.", parse_mode="HTML")


@router.message(Command("admin_help"), AdminFilter())
async def cmd_admin_help(message: Message):
    await message.answer(
        "🛠️ راهنمای ادمین\n\n"
        "/port PORT\n"
        "/port_add_days PORT DAYS\n"
        "/ports_add_days_all_active DAYS\n"
        "/port_transfer_owner PORT USER_ID\n"
        "/user_info USER_ID\n"
        "/user_attach_port USER_ID PORT\n"
        "/user_detach_port USER_ID PORT\n"
        "/user_balance USER_ID\n"
        "/user_add_balance USER_ID AMOUNT\n"
        "/users_add_balance_all AMOUNT\n"
        "/panel — پنل دکمه‌ای\n"
        "/stats — آمار زنده\n"
        "/fun — سرگرمی\n"
        "/web — پنل وب\n"
        "/my_ports — پورت‌های من\n"
        "/my_balance — موجودی من",
        parse_mode="HTML",
    )



@router.callback_query(lambda c: c.data == "admin_renew_menu")
async def cb_admin_renew_menu(call: CallbackQuery):
    if not is_admin(call.from_user.id):
        await call.answer("⛔ فقط ادمین!", show_alert=True)
        return
    await call.answer()
    ports = await db.get_all_ports()
    if not ports:
        await call.message.edit_text(
            "🔌 هیچ پورتی ثبت نشده.",
            parse_mode="HTML",
            reply_markup=kb_admin(),
        )
        return
    rows = []
    for p in ports:
        status = "✅" if p["active"] else "❌"
        rows.append([
            InlineKeyboardButton(
                text=f"{status} پورت {p['port']} (+۳۰ روز)",
                callback_data=f"renew_port:{p['port']}:30",
            )
        ])
    rows.append([InlineKeyboardButton(text="🔙 بازگشت", callback_data="admin_panel")])
    kb = InlineKeyboardMarkup(inline_keyboard=rows)
    await call.message.edit_text(
        "⏳ <b>تمدید پورت‌ها</b>\nروی هر پورت بزن تا ۳۰ روز تمدید بشه (حتی منقضی‌ها):",
        parse_mode="HTML",
        reply_markup=kb,
    )


@router.callback_query(lambda c: c.data and c.data.startswith("renew_port:"))
async def cb_renew_port(call: CallbackQuery):
    if not is_admin(call.from_user.id):
        await call.answer("⛔ فقط ادمین!", show_alert=True)
        return
    parts = call.data.split(":")
    port = parse_port(parts[1])
    days = parse_int(parts[2])
    if not valid_port(port) or days is None or days <= 0:
        await call.answer("ورودی نامعتبر", show_alert=True)
        return
    new_exp = await db.add_days(port, days)
    await call.answer(f"✅ پورت {port} تمدید شد!")
    await call.message.answer(
        f"✅ پورت <code>{port}</code> به مدت <code>{days}</code> روز تمدید شد.\n"
        f"📅 انقضای جدید: <code>{fmt_time(new_exp)}</code>",
        parse_mode="HTML",
    )


@router.message(Command("renew"), AdminFilter())
async def cmd_renew(message: Message, command: CommandObject):
    parts = parts_of(command.args)
    if len(parts) < 2:
        await message.answer("کاربرد: <code>/renew PORT DAYS</code>", parse_mode="HTML")
        return
    port = parse_port(parts[0])
    days = parse_int(parts[1])
    if not valid_port(port) or days is None or days <= 0:
        await message.answer("ورودی نامعتبر است.")
        return
    new_exp = await db.add_days(port, days)
    await message.answer(
        f"✅ پورت <code>{port}</code> {days} روز تمدید شد.\n📅 {fmt_time(new_exp)}",
        parse_mode="HTML",
    )


async def run_expiry_check(bot: Bot):
    expiring = await db.get_expiring_ports(EXPIRY_WINDOW_SECONDS)
    sent_count = 0
    for port, exp in expiring:
        users = await db.get_port_users(port)
        text_user = (
            f"⏰ <b>هشدار انقضا</b>\n"
            f"🔌 پورت <code>{port}</code> کمتر از ۳ روز دیگه منقضی می‌شه!\n"
            f"📅 انقضا: <code>{fmt_time(exp)}</code>"
        )
        for uid in users:
            try:
                await bot.send_message(uid, text_user, parse_mode="HTML")
                sent_count += 1
            except Exception as e:
                log.warning("notify user %s failed: %s", uid, e)
        if LOG_CHANNEL_ID:
            try:
                await bot.send_message(
                    LOG_CHANNEL_ID,
                    f"⏰ <b>هشدار انقضا</b>\n🔌 پورت: <code>{port}</code>\n📅 {fmt_time(exp)}",
                    parse_mode="HTML",
                )
            except Exception:
                pass
        await db.mark_port_warned(port)
        sent_count += 1
    return sent_count


async def expiry_watcher(bot: Bot):
    while True:
        try:
            await asyncio.sleep(1800)
            n = await run_expiry_check(bot)
            if n:
                log.info("expiry_watcher sent %s notifications", n)
        except asyncio.CancelledError:
            break
        except Exception as e:
            log.warning("expiry_watcher error: %s", e)


async def auto_backup_loop(bot: Bot):
    while True:
        try:
            await asyncio.sleep(86400)
            fname, size_kb = make_backup()
            log.info("auto backup created: %s (%.1f KB)", fname, size_kb)
            if LOG_CHANNEL_ID:
                try:
                    await bot.send_message(
                        LOG_CHANNEL_ID,
                        f"💾 <b>بکاپ خودکار روزانه</b>\n📁 <code>{fname}</code>\n📦 <code>{size_kb:.1f} KB</code>",
                        parse_mode="HTML",
                    )
                except Exception as e:
                    log.warning("auto backup notify failed: %s", e)
        except asyncio.CancelledError:
            break
        except Exception as e:
            log.warning("auto_backup_loop error: %s", e)


async def start_web_panel():
    app = make_app(db, make_backup, START_TIME)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", WEB_PORT)
    try:
        await site.start()
        log.info("Web panel started on http://127.0.0.1:%s", WEB_PORT)
    except Exception as e:
        log.warning("Web panel failed on port %s: %s", WEB_PORT, e)


async def main():
    if not BOT_TOKEN:
        raise SystemExit("BOT_TOKEN تنظیم نشده است")
    await db.init()
    bot = Bot(token=BOT_TOKEN)
    dp = Dispatcher()
    router.message.middleware(AdminLogMiddleware())
    dp.include_router(router)

    asyncio.create_task(start_web_panel())
    asyncio.create_task(expiry_watcher(bot))
    asyncio.create_task(auto_backup_loop(bot))

    log.info("Bot started ✅ (Monster Mode)")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
