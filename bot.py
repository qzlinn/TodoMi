import io
import json
import logging
import os
import threading
from datetime import datetime, time, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
import jdatetime
from database import ensure_user, get_conn, init_db
from telegram import (
    BotCommand,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    ReplyKeyboardMarkup,
    Update,
)
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    filters,
)

# ================= تنظیمات اولیه (از Environment Variables خوانده می‌شود) =================
TOKEN = os.environ.get("TOKEN")
BOT_USERNAME = os.environ.get("IDLU")

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)

try:
    with open("journal_questions.json", "r", encoding="utf-8") as f:
        JOURNAL_QUESTIONS = json.load(f)
except FileNotFoundError:
    JOURNAL_QUESTIONS = ["۱. امروز دقیقاً چه احساسی داری؟"]

(
    GRAT_TEXT,
    LEARN_TEXT,
    LEARN_CAT,
    LEARN_TAG,
    PRIO_TITLE,
    JOURN_TITLE,
    JOURN_TEXT,
    JOURN_TAG,
    CHAL_GOAL,
    CHAL_TOPIC,
    CHAL_REMINDER,
    TASK_TEXT,
) = range(12)

# ================= توابع کمکی تاریخ و دیتابیس =================
def get_today_str():
    """برمی‌گرداند: تاریخ میلادی و شمسی به همراه رشته کلید تاریخ"""
    now = datetime.now()
    g_date = now.strftime("%Y-%m-%d")
    j_date = jdatetime.date.fromgregorian(date=now.date()).strftime("%Y/%m/%d")
    return g_date, j_date, f"📅 میلادی: {g_date}\n🗓 شمسی: {j_date}"

def ensure_extra_tables():
    """ساخت خودکار جدول‌های مورد نیاز برای قابلیت‌های جدید"""
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        """
        CREATE TABLE IF NOT EXISTS user_settings (
            user_id BIGINT PRIMARY KEY,
            lang TEXT DEFAULT 'fa'
        )
        """
    )
    c.execute(
        """
        CREATE TABLE IF NOT EXISTS daily_tasks (
            id SERIAL PRIMARY KEY,
            user_id BIGINT,
            date TEXT,
            slot_num INT,
            content TEXT,
            status TEXT DEFAULT 'pending'
        )
        """
    )
    c.execute(
        """
        CREATE TABLE IF NOT EXISTS daily_reviews (
            id SERIAL PRIMARY KEY,
            user_id BIGINT,
            date TEXT,
            r1 INT DEFAULT 0,
            r2 INT DEFAULT 0,
            r3 INT DEFAULT 0,
            r4 INT DEFAULT 0,
            stars INT DEFAULT 0,
            UNIQUE(user_id, date)
        )
        """
    )
    c.execute(
        """
        CREATE TABLE IF NOT EXISTS gratitude_slots (
            id SERIAL PRIMARY KEY,
            user_id BIGINT,
            date TEXT,
            slot_num INT,
            content TEXT,
            UNIQUE(user_id, date, slot_num)
        )
        """
    )
    c.execute(
        """
        CREATE TABLE IF NOT EXISTS journal_qa (
            id SERIAL PRIMARY KEY,
            user_id BIGINT,
            date_g TEXT,
            date_j TEXT,
            question TEXT,
            answer TEXT
        )
        """
    )
    c.execute(
        """
        CREATE TABLE IF NOT EXISTS challenge_logs (
            id SERIAL PRIMARY KEY,
            user_id BIGINT,
            date TEXT,
            success INT DEFAULT 0,
            UNIQUE(user_id, date)
        )
        """
    )
    c.execute(
        """
        CREATE TABLE IF NOT EXISTS workout_logs (
            id SERIAL PRIMARY KEY,
            user_id BIGINT,
            date TEXT,
            workout_type TEXT,
            status INT DEFAULT 0,
            UNIQUE(user_id, date, workout_type)
        )
        """
    )
    conn.commit()
    conn.close()

def main_menu_keyboard():
    keyboard = [
        ["➕ افزودن کار", "📅 برنامهٔ امروز"],
        ["⭐ اولویت‌های امروز", "🙏 شکرگزاری"],
        ["💡 چیزهایی که یاد گرفتم", "📓 ژورنال"],
        ["🌿 چالش ۷۵ روزه", "🕯 مرور روزانه"],
        ["📚 مرور روزهای قبل", "🏃 ورزش"],
        ["⚙️ تنظیمات"],
    ]
    return ReplyKeyboardMarkup(keyboard, resize_keyboard=True)

async def post_init(application: Application):
    commands = [
        BotCommand("start", "شروع و انتخاب زبان / Start 🤍"),
        BotCommand("help", "راهنمای استفاده 📖"),
        BotCommand("rules", "قوانین و حریم خصوصی 🔒"),
        BotCommand("invite", "لینک دعوت دوستان 💌"),
        BotCommand("reports", "گزارشات (روزانه تا سالانه) 📊"),
        BotCommand("settings", "تنظیمات و یادآورها ⚙️"),
    ]
    await application.bot.set_my_commands(commands)

# ================= شروع و انتخاب زبان (۴ زبان) =================
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    ensure_user(update.effective_user.id)
    keyboard = [
        [
            InlineKeyboardButton("فارسی 🇮🇷", callback_data="lang_fa"),
            InlineKeyboardButton("English 🇬🇧", callback_data="lang_en"),
        ],
        [
            InlineKeyboardButton("Deutsch 🇩🇪", callback_data="lang_de"),
            InlineKeyboardButton("Italiano 🇮🇹", callback_data="lang_it"),
        ],
    ]
    text = (
        "🤍 لطفاً زبان خود را انتخاب کنید:\n"
        "Please choose your language:\n"
        "Bitte wählen Sie Ihre Sprache:\n"
        "Scegli la tua lingua:"
    )
    await update.message.reply_text(
        text, reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def set_language_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.callback_query.answer()
    lang = update.callback_query.data.split("_")[1]
    uid = update.callback_query.from_user.id

    conn = get_conn()
    c = conn.cursor()
    c.execute(
        "INSERT INTO user_settings (user_id, lang) VALUES (%s, %s) "
        "ON CONFLICT (user_id) DO UPDATE SET lang=EXCLUDED.lang",
        (uid, lang),
    )
    conn.commit()
    conn.close()

    welcomes = {
        "fa": "🤍 به فضای آرام و کلاسیکِ برنامه‌ریزی خودت خوش آمدی.\n\n☕️ از منوی پایین یکی از بخش‌ها را انتخاب کن:",
        "en": "🤍 Welcome to your calm and classic planning space.\n\n☕️ Choose a section from the menu below:",
        "de": "🤍 Willkommen in deinem ruhigen Planungsbereich.\n\n☕️ Wähle unten einen Bereich aus:",
        "it": "🤍 Benvenuto nel tuo spazio di pianificazione.\n\n☕️ Scegli una sezione dal menu in basso:",
    }
    await update.callback_query.message.reply_text(
        welcomes.get(lang, welcomes["fa"]),
        reply_markup=main_menu_keyboard(),
    )

async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (
        "📖 *راهنمای استفاده*\n\n"
        "• *افزودن کار:* ثبت تا ۱۰ کار روزانه (حداقل ۳ مورد).\n"
        "• *اولویت‌های امروز:* حداکثر ۳ هدف مهم امروز.\n"
        "• *شکرگزاری:* ثبت ۳ مورد شکرگزاری روزانه.\n"
        "• *ژورنال:* همراه با سوالات خودشناسی به ترتیب.\n"
        "• *ورزش:* ثبت یوگا صورت و فعالیت بدنی با امتیاز 🎖️.\n"
        "• *چالش ۷۵ روزه:* ثبت هدف ۷۵ روزه با یادآور شبانه."
    )
    await update.message.reply_text(text, parse_mode="Markdown")

async def rules_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (
        "🔒 *قوانین و حریم خصوصی*\n\n"
        "۱. تمامی نوشته‌های شما در دیتابیس ابری رمزنگاری‌شده (PostgreSQL) ذخیره می‌شوند.\n"
        "۲. چت در ربات‌های تلگرام رمزگذاری سرتاسری (End-to-End) نیست.\n"
        "۳. هر زمان بخواهید می‌توانید از بخش *تنظیمات* همه داده‌ها را پاک کنید."
    )
    await update.message.reply_text(text, parse_mode="Markdown")

async def invite_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    link = f"https://t.me/{BOT_USERNAME}?start={update.effective_user.id}"
    await update.message.reply_text(f"💌 لینک دعوت دوستان:\n\n{link}")

# ================= ورزش (یوگا صورت و فعالیت بدنی) =================
def get_workout_score(uid):
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        "SELECT COUNT(*) FROM workout_logs WHERE user_id=%s AND status=1",
        (uid,),
    )
    score = c.fetchone()[0]
    conn.close()
    return score

def get_workout_main_text_and_kb(uid):
    score = get_workout_score(uid)
    text = (
        "🏃 *بخش ورزش*\n\n"
        "«یک قدم کوچیک برای انسان و یک قدم غول پیکر برای بشر»\n\n"
        f"جمع امتیازات 🎖️: {score}"
    )
    kb = [
        [
            InlineKeyboardButton("یوگا صورت", callback_data="wk_open_face"),
            InlineKeyboardButton("فعالیت بدنی", callback_data="wk_open_body"),
        ],
        [
            InlineKeyboardButton("گزارش یوگا صورت", callback_data="wk_rep_face"),
            InlineKeyboardButton("گزارش فعالیت بدنی", callback_data="wk_rep_body"),
        ],
    ]
    return text, InlineKeyboardMarkup(kb)

async def workout_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text, kb = get_workout_main_text_and_kb(update.effective_user.id)
    await update.message.reply_text(text, parse_mode="Markdown", reply_markup=kb)

async def wk_back_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.callback_query.answer()
    text, kb = get_workout_main_text_and_kb(update.callback_query.from_user.id)
    await update.callback_query.edit_message_text(text, parse_mode="Markdown", reply_markup=kb)

async def wk_open_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.callback_query.answer()
    wtype = update.callback_query.data.split("_")[2]  # face or body
    title = "یوگا صورت" if wtype == "face" else "فعالیت بدنی"
    uid = update.callback_query.from_user.id
    g_date, _, date_header = get_today_str()

    conn = get_conn()
    c = conn.cursor()
    c.execute(
        "SELECT status FROM workout_logs WHERE user_id=%s AND date=%s AND workout_type=%s",
        (uid, g_date, wtype),
    )
    row = c.fetchone()
    conn.close()
    st = row[0] if row else 0

    done_label = "انجام شد ✅" if st == 1 else "انجام شد"
    undone_label = "انجام نشد ❌" if st == -1 else "انجام نشد"

    kb = [
        [
            InlineKeyboardButton(done_label, callback_data=f"wk_set_{wtype}_1"),
            InlineKeyboardButton(undone_label, callback_data=f"wk_set_{wtype}_-1"),
        ],
        [InlineKeyboardButton("بازگشت", callback_data="wk_back")],
    ]
    await update.callback_query.edit_message_text(
        f"🏃 *{title}*\n{date_header}",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(kb),
    )

async def wk_set_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.callback_query.answer()
    parts = update.callback_query.data.split("_")
    wtype = parts[2]
    val = int(parts[3])
    title = "یوگا صورت" if wtype == "face" else "فعالیت بدنی"
    uid = update.callback_query.from_user.id
    g_date, _, date_header = get_today_str()

    conn = get_conn()
    c = conn.cursor()
    c.execute(
        "INSERT INTO workout_logs (user_id, date, workout_type, status) VALUES (%s, %s, %s, %s) "
        "ON CONFLICT (user_id, date, workout_type) DO UPDATE SET status=EXCLUDED.status",
        (uid, g_date, wtype, val),
    )
    conn.commit()
    conn.close()

    score = get_workout_score(uid)
    done_label = "انجام شد ✅" if val == 1 else "انجام شد"
    undone_label = "انجام نشد ❌" if val == -1 else "انجام نشد"
    note = "\n\n🎖️ یک امتیاز اضافه شد!" if val == 1 else ""

    kb = [
        [
            InlineKeyboardButton(done_label, callback_data=f"wk_set_{wtype}_1"),
            InlineKeyboardButton(undone_label, callback_data=f"wk_set_{wtype}_-1"),
        ],
        [InlineKeyboardButton("بازگشت", callback_data="wk_back")],
    ]
    await update.callback_query.edit_message_text(
        f"🏃 *{title}*\n{date_header}{note}\nجمع امتیازات 🎖️: {score}",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(kb),
    )

async def wk_report_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.callback_query.answer()
    wtype = update.callback_query.data.split("_")[2]
    title = "گزارش یوگا صورت" if wtype == "face" else "گزارش فعالیت بدنی"
    uid = update.callback_query.from_user.id

    conn = get_conn()
    c = conn.cursor()
    c.execute(
        "SELECT date, status FROM workout_logs WHERE user_id=%s AND workout_type=%s ORDER BY date DESC LIMIT 30",
        (uid, wtype),
    )
    rows = c.fetchall()
    conn.close()

    kb = InlineKeyboardMarkup([[InlineKeyboardButton("بازگشت", callback_data="wk_back")]])
    if not rows:
        await update.callback_query.edit_message_text(
            f"📋 *{title}*\n\nهنوز موردی ثبت نشده است.",
            parse_mode="Markdown",
            reply_markup=kb,
        )
        return

    lines = []
    for d, s in rows:
        st_text = "انجام شد ✅" if s == 1 else "انجام نشد ❌"
        lines.append(f"• {st_text} ({d})")
    await update.callback_query.edit_message_text(
        f"📋 *{title}*\n\n" + "\n".join(lines),
        parse_mode="Markdown",
        reply_markup=kb,
    )

# ================= افزودن کار (۱ تا ۱۰) =================
def build_tasks_keyboard(user_id, g_date):
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        "SELECT slot_num, content, status FROM daily_tasks WHERE user_id=%s AND date=%s ORDER BY slot_num ASC",
        (user_id, g_date),
    )
    rows = {r[0]: (r[1], r[2]) for r in c.fetchall()}
    conn.close()

    keyboard = []
    num_row1 = [InlineKeyboardButton(f"{i}{'✅' if i in rows else ''}", callback_data=f"task_slot_{i}") for i in range(1, 6)]
    num_row2 = [InlineKeyboardButton(f"{i}{'✅' if i in rows else ''}", callback_data=f"task_slot_{i}") for i in range(6, 11)]
    keyboard.append(num_row1)
    keyboard.append(num_row2)

    for i in sorted(rows.keys()):
        content, status = rows[i]
        icon = "✅" if status == "done" else ("❌" if status == "undone" else "▫️")
        short_text = content if len(content) <= 22 else content[:22] + "..."
        keyboard.append([InlineKeyboardButton(f"{icon} {i}. {short_text}", callback_data=f"task_opt_{i}")])

    return InlineKeyboardMarkup(keyboard), len(rows)

async def add_task_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    g_date, _, date_header = get_today_str()
    kb, count = build_tasks_keyboard(update.effective_user.id, g_date)
    note = "\n⚠️ حداقل ۳ تا از لیست کارها را باید بنویسی." if count < 3 else f"\n✨ تعداد کارهای ثبت‌شده: {count}"
    text = (
        f"➕ *افزودن کار*\n{date_header}{note}\n\n"
        "روی هر عدد بزن تا کار جدید ثبت کنی، یا روی کارهای ثبت‌شده بزن تا وضعیتشان را مشخص کنی:"
    )
    await update.message.reply_text(text, parse_mode="Markdown", reply_markup=kb)

async def task_slot_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.callback_query.answer()
    slot = int(update.callback_query.data.split("_")[2])
    context.user_data["task_slot"] = slot
    await update.callback_query.message.reply_text(f"✍️ کار شماره {slot} را بنویس:")
    return TASK_TEXT

async def task_save_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    slot = context.user_data.get("task_slot", 1)
    g_date, _, date_header = get_today_str()
    conn = get_conn()
    c = conn.cursor()
    c.execute("DELETE FROM daily_tasks WHERE user_id=%s AND date=%s AND slot_num=%s", (uid, g_date, slot))
    c.execute(
        "INSERT INTO daily_tasks (user_id, date, slot_num, content, status) VALUES (%s, %s, %s, %s, 'pending')",
        (uid, g_date, slot, update.message.text),
    )
    conn.commit()
    conn.close()

    kb, count = build_tasks_keyboard(uid, g_date)
    note = f"\n⚠️ لطفاً حداقل ۳ کار ثبت کن (فعلاً {count} مورد)." if count < 3 else f"\n✅ عالی! {count} کار ثبت شده."
    await update.message.reply_text(
        f"ثبت شد!\n{date_header}{note}",
        reply_markup=kb,
    )
    return ConversationHandler.END

async def task_opt_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.callback_query.answer()
    slot = int(update.callback_query.data.split("_")[2])
    keyboard = [
        [
            InlineKeyboardButton("✅ انجام شد", callback_data=f"task_st_{slot}_done"),
            InlineKeyboardButton("❌ انجام نشد", callback_data=f"task_st_{slot}_undone"),
        ]
    ]
    await update.callback_query.message.reply_text(
        f"وضعیت کار شماره {slot} را انتخاب کن:",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )

async def task_status_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.callback_query.answer()
    parts = update.callback_query.data.split("_")
    slot = int(parts[2])
    new_status = parts[3]
    uid = update.callback_query.from_user.id
    g_date, _, _ = get_today_str()

    conn = get_conn()
    c = conn.cursor()
    c.execute(
        "UPDATE daily_tasks SET status=%s WHERE user_id=%s AND date=%s AND slot_num=%s",
        (new_status, uid, g_date, slot),
    )
    conn.commit()
    conn.close()

    icon = "✅ انجام شد" if new_status == "done" else "❌ انجام نشد"
    await update.callback_query.edit_message_text(f"وضعیت کار شماره {slot} ثبت شد: {icon}")

# ================= برنامهٔ امروز =================
async def today_plan_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    g_date, _, date_header = get_today_str()
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        "SELECT slot_num, content, status FROM daily_tasks WHERE user_id=%s AND date=%s ORDER BY slot_num ASC",
        (uid, g_date),
    )
    rows = c.fetchall()
    conn.close()

    if not rows:
        await update.message.reply_text(f"📅 *برنامهٔ امروز*\n{date_header}\n\nلطفا افزودن کار رو انجام بدهید.", parse_mode="Markdown")
        return

    lines = []
    for slot, content, status in rows:
        icon = "✅" if status == "done" else ("❌" if status == "undone" else "▫️")
        lines.append(f"{slot}. {icon} {content}")
    text = f"📅 *برنامهٔ امروز*\n{date_header}\n─────────────────\n" + "\n".join(lines)
    await update.message.reply_text(text, parse_mode="Markdown")

# ================= مرور روزانه (آلفا) =================
async def daily_review_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = [[InlineKeyboardButton("آلفا", callback_data="alpha_open")]]
    await update.message.reply_text(
        "🕯 *مرور روزانه*\nبرای شروع روی دکمه آلفا بزن:",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )

def get_alpha_keyboard(uid, g_date):
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        "SELECT r1, r2, r3, r4, stars FROM daily_reviews WHERE user_id=%s AND date=%s",
        (uid, g_date),
    )
    row = c.fetchone()
    conn.close()
    if not row:
        r1, r2, r3, r4, stars = 0, 0, 0, 0, 0
    else:
        r1, r2, r3, r4, stars = row

    def mark(val):
        return "✅" if val == 1 else ("❌" if val == -1 else "")

    kb = [
        [InlineKeyboardButton(f"مرور اول (۲۴ ساعت بعد از یادگیری) {mark(r1)}", callback_data="alpha_rev_1")],
        [InlineKeyboardButton(f"مرور دوم (۳ روز بعد) {mark(r2)}", callback_data="alpha_rev_2")],
        [InlineKeyboardButton(f"مرور سوم (یک هفته بعد) {mark(r3)}", callback_data="alpha_rev_3")],
        [InlineKeyboardButton(f"مرور چهارم (یک ماه بعد) {mark(r4)}", callback_data="alpha_rev_4")],
    ]
    return InlineKeyboardMarkup(kb), stars

async def alpha_open_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.callback_query.answer()
    uid = update.callback_query.from_user.id
    g_date, _, date_header = get_today_str()
    kb, stars = get_alpha_keyboard(uid, g_date)
    text = f"🕯 *بخش آلفا*\n{date_header}\n\n⭐ امتیازات (ستاره‌های امروز): {stars}"
    await update.callback_query.message.reply_text(text, parse_mode="Markdown", reply_markup=kb)

async def alpha_rev_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.callback_query.answer()
    num = int(update.callback_query.data.split("_")[2])
    kb = [
        [
            InlineKeyboardButton("✅ انجام شده", callback_data=f"alpha_set_{num}_1"),
            InlineKeyboardButton("❌ انجام نشده", callback_data=f"alpha_set_{num}_-1"),
        ]
    ]
    await update.callback_query.message.reply_text(
        f"وضعیت مرور {num} را مشخص کن:",
        reply_markup=InlineKeyboardMarkup(kb),
    )

async def alpha_set_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.callback_query.answer()
    parts = update.callback_query.data.split("_")
    num = int(parts[2])
    val = int(parts[3])
    uid = update.callback_query.from_user.id
    g_date, _, date_header = get_today_str()

    conn = get_conn()
    c = conn.cursor()
    c.execute(
        "INSERT INTO daily_reviews (user_id, date, r1, r2, r3, r4, stars) VALUES (%s, %s, 0, 0, 0, 0, 0) ON CONFLICT (user_id, date) DO NOTHING",
        (uid, g_date),
    )
    col = f"r{num}"
    c.execute(f"UPDATE daily_reviews SET {col}=%s WHERE user_id=%s AND date=%s", (val, uid, g_date))
    c.execute(
        "SELECT r1, r2, r3, r4 FROM daily_reviews WHERE user_id=%s AND date=%s",
        (uid, g_date),
    )
    r1, r2, r3, r4 = c.fetchone()
    stars = sum(1 for x in (r1, r2, r3, r4) if x == 1)
    c.execute("UPDATE daily_reviews SET stars=%s WHERE user_id=%s AND date=%s", (stars, uid, g_date))
    conn.commit()
    conn.close()

    kb, _ = get_alpha_keyboard(uid, g_date)
    await update.callback_query.edit_message_text(
        f"ثبت شد!\n{date_header}\n⭐ مجموع ستاره‌های امروز در آلفا: {stars}",
        reply_markup=kb,
    )

# ================= مرور روزهای قبل =================
async def past_reviews_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        "SELECT date, stars FROM daily_reviews WHERE user_id=%s ORDER BY date DESC",
        (uid,),
    )
    rows = c.fetchall()
    conn.close()

    if not rows:
        await update.message.reply_text("مرور روزانه انجام نشده است 👀")
        return

    if len(rows) > 10:
        months = sorted(list({r[0][:7] for r in rows}), reverse=True)
        kb = [[InlineKeyboardButton(f"📆 ماه {m}", callback_data=f"past_month_{m}")] for m in months]
        await update.message.reply_text(
            "📚 *مرور روزهای قبل (به‌صورت ماهانه)*:",
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup(kb),
        )
    else:
        kb = [[InlineKeyboardButton(f"📅 {r[0]} — ⭐ {r[1]}", callback_data=f"past_day_{r[0]}")] for r in rows]
        await update.message.reply_text(
            "📚 *مرور روزهای قبل:*",
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup(kb),
        )

async def past_month_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.callback_query.answer()
    month = update.callback_query.data.replace("past_month_", "")
    uid = update.callback_query.from_user.id
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        "SELECT date, stars FROM daily_reviews WHERE user_id=%s AND date LIKE %s ORDER BY date DESC",
        (uid, f"{month}%"),
    )
    rows = c.fetchall()
    conn.close()
    if not rows:
        await update.callback_query.message.reply_text("مرور روزانه انجام نشده است 👀")
        return
    kb = [[InlineKeyboardButton(f"📅 {r[0]} — ⭐ {r[1]}", callback_data=f"past_day_{r[0]}")] for r in rows]
    await update.callback_query.message.reply_text(
        f"📆 تاریخ‌های ثبت‌شده در ماه {month}:",
        reply_markup=InlineKeyboardMarkup(kb),
    )

async def past_day_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.callback_query.answer()
    day = update.callback_query.data.replace("past_day_", "")
    uid = update.callback_query.from_user.id
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        "SELECT r1, r2, r3, r4, stars FROM daily_reviews WHERE user_id=%s AND date=%s",
        (uid, day),
    )
    row = c.fetchone()
    conn.close()
    if not row:
        await update.callback_query.message.reply_text("مرور روزانه انجام نشده است 👀")
        return
    r1, r2, r3, r4, stars = row
    st = lambda x: "✅" if x == 1 else ("❌" if x == -1 else "▫️")
    msg = (
        f"📅 *مرور روز {day}*\n"
        f"مرور اول: {st(r1)}\nمرور دوم: {st(r2)}\n"
        f"مرور سوم: {st(r3)}\nمرور چهارم: {st(r4)}\n"
        f"⭐ امتیاز: {stars}"
    )
    await update.callback_query.message.reply_text(msg, parse_mode="Markdown")

# ================= گزارشات =================
async def reports_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = [
        [
            InlineKeyboardButton("📊 روزانه", callback_data="rep_daily"),
            InlineKeyboardButton("📅 هفتگی", callback_data="rep_weekly"),
        ],
        [
            InlineKeyboardButton("📆 ماهانه", callback_data="rep_monthly"),
            InlineKeyboardButton("🗓 سالانه", callback_data="rep_yearly"),
        ],
    ]
    await update.message.reply_text(
        "📊 بازه زمانی گزارش را انتخاب کن:",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )

async def reports_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id
    period = query.data.replace("rep_", "")
    today = datetime.now().date()
    days_map = {"daily": 0, "weekly": 7, "monthly": 30, "yearly": 365}
    title_map = {
        "daily": "امروز",
        "weekly": "۷ روز گذشته",
        "monthly": "۳۰ روز گذشته",
        "yearly": "یک سال گذشته",
    }
    start_date = (today - timedelta(days=days_map[period])).strftime("%Y-%m-%d")

    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM gratitude_items WHERE user_id=%s AND date>=%s", (user_id, start_date))
    g_count = c.fetchone()[0]
    c.execute("SELECT COUNT(*) FROM learnings WHERE user_id=%s AND date>=%s", (user_id, start_date))
    l_count = c.fetchone()[0]
    c.execute("SELECT COUNT(*) FROM journal_entries WHERE user_id=%s AND date>=%s", (user_id, start_date))
    j_count = c.fetchone()[0]
    c.execute("SELECT COUNT(*) FROM priorities WHERE user_id=%s AND date>=%s AND status='done'", (user_id, start_date))
    p_done = c.fetchone()[0]
    conn.close()

    msg = (
        f"🤍 *گزارش عملکرد {title_map[period]}*\n─────────────────\n"
        f"🙏 شکرگزاری‌ها: {g_count}\n"
        f"💡 یادگیری‌ها: {l_count}\n"
        f"📓 ژورنال‌ها: {j_count}\n"
        f"⭐ اولویت‌های انجام شده: {p_done}"
    )
    await query.edit_message_text(msg, parse_mode="Markdown")

# ================= شکرگزاری (۳ اسلات با تیک سبز) =================
def get_grat_slots_kb(uid, g_date):
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        "SELECT slot_num, content FROM gratitude_slots WHERE user_id=%s AND date=%s ORDER BY slot_num ASC",
        (uid, g_date),
    )
    done = {r[0]: r[1] for r in c.fetchall()}
    conn.close()
    kb = []
    for i in (1, 2, 3):
        mark = " ✅" if i in done else ""
        kb.append([InlineKeyboardButton(f"{i}{mark}", callback_data=f"grat_slot_{i}")])
    return InlineKeyboardMarkup(kb), len(done)

async def gratitude_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = [
        [InlineKeyboardButton("➕ ثبت درخواست جدید", callback_data="grat_add")],
        [InlineKeyboardButton("📖 دیدن نوشته‌های قبلی", callback_data="grat_view")],
    ]
    await update.message.reply_text(
        "🙏 *بخش شکرگزاری*\n«یک اتفاق کوچک خوب امروز چه بود؟»",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )

async def grat_add_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.callback_query.answer()
    g_date, _, date_header = get_today_str()
    kb, count = get_grat_slots_kb(update.callback_query.from_user.id, g_date)
    note = "\n⚠️ حداقل یکی از موارد را باید تکمیل کنی." if count < 1 else f"\n✨ {count} مورد تکمیل شده."
    await update.callback_query.message.reply_text(
        f"🙏 *ثبت شکرگزاری جدید*\n{date_header}{note}\n\nروی شماره مورد نظر بزن:",
        parse_mode="Markdown",
        reply_markup=kb,
    )

async def grat_slot_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.callback_query.answer()
    slot = int(update.callback_query.data.split("_")[2])
    context.user_data["grat_slot"] = slot
    await update.callback_query.message.reply_text(f"🤍 شکرگزاری شماره {slot} را بنویس:")
    return GRAT_TEXT

async def grat_save_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    slot = context.user_data.get("grat_slot", 1)
    g_date, _, date_header = get_today_str()
    text_val = update.message.text

    conn = get_conn()
    c = conn.cursor()
    c.execute(
        "INSERT INTO gratitude_slots (user_id, date, slot_num, content) VALUES (%s, %s, %s, %s) "
        "ON CONFLICT (user_id, date, slot_num) DO UPDATE SET content=EXCLUDED.content",
        (uid, g_date, slot, text_val),
    )
    c.execute(
        "INSERT INTO gratitude_items (user_id, date, content, note, created_at) VALUES (%s, %s, %s, %s, %s)",
        (uid, g_date, text_val, f"شماره {slot}", datetime.now().strftime("%H:%M")),
    )
    conn.commit()
    conn.close()

    kb, _ = get_grat_slots_kb(uid, g_date)
    await update.message.reply_text(
        f"✨ شکرگزاری شماره {slot} ثبت شد.\n{date_header}",
        reply_markup=kb,
    )
    return ConversationHandler.END

async def grat_view(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.callback_query.answer()
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        "SELECT date, content FROM gratitude_items WHERE user_id=%s ORDER BY id DESC LIMIT 10",
        (update.callback_query.from_user.id,),
    )
    rows = c.fetchall()
    conn.close()
    if not rows:
        await update.callback_query.message.reply_text("هنوز موردی ثبت نشده است.")
        return
    text = "🙏 *آخرین شکرگزاری‌ها:*\n\n" + "\n".join([f"• *{r[0]}:* {r[1]}" for r in rows])
    await update.callback_query.message.reply_text(text, parse_mode="Markdown")

# ================= یادگیری‌ها (با نمایش تاریخ در پرانتز) =================
async def learning_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = [
        [InlineKeyboardButton("➕ ثبت یادگیری جدید", callback_data="learn_add")],
        [InlineKeyboardButton("📚 مرور یادگیری‌ها", callback_data="learn_view")],
    ]
    await update.message.reply_text(
        "💡 *چیزهایی که یاد گرفتم*",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )

async def learn_add_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.callback_query.answer()
    _, _, date_header = get_today_str()
    await update.callback_query.message.reply_text(f"💡 امروز چه چیز تازه‌ای یاد گرفتی؟\n{date_header}")
    return LEARN_TEXT

async def learn_get_cat(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["learn_text"] = update.message.text
    await update.message.reply_text("موضوع یا دسته (یا رد):")
    return LEARN_CAT

async def learn_get_tag(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["learn_cat"] = "" if update.message.text == "رد" else update.message.text
    await update.message.reply_text("برچسب اضافه کن (یا رد):")
    return LEARN_TAG

async def learn_save_all(update: Update, context: ContextTypes.DEFAULT_TYPE):
    tags = "" if update.message.text == "رد" else update.message.text
    g_date, j_date, _ = get_today_str()
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        "INSERT INTO learnings (user_id, date, content, category, tags, created_at) VALUES (%s, %s, %s, %s, %s, %s)",
        (
            update.effective_user.id,
            g_date,
            context.user_data["learn_text"],
            context.user_data["learn_cat"],
            tags,
            datetime.now().strftime("%H:%M"),
        ),
    )
    conn.commit()
    conn.close()
    await update.message.reply_text(
        f"🌿 یادگیری جدیدت ذخیره شد. ({g_date} | {j_date})",
        reply_markup=main_menu_keyboard(),
    )
    return ConversationHandler.END

async def learn_view(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.callback_query.answer()
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        "SELECT date, content, category, tags FROM learnings WHERE user_id=%s ORDER BY id DESC LIMIT 15",
        (update.callback_query.from_user.id,),
    )
    rows = c.fetchall()
    conn.close()
    if not rows:
        await update.callback_query.message.reply_text("هنوز یادگیری ثبت نشده است.")
        return
    text = "💡 *آخرین یادگیری‌ها:*\n\n" + "\n".join([f"• {r[1]} ({r[0]})" for r in rows])
    await update.callback_query.message.reply_text(text, parse_mode="Markdown")

# ================= اولویت‌های امروز =================
async def priority_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = [
        [InlineKeyboardButton("➕ ثبت اولویت امروز", callback_data="prio_add")],
        [InlineKeyboardButton("⭐ مشاهده اولویت‌ها", callback_data="prio_view")],
    ]
    await update.message.reply_text(
        "⭐ *اولویت‌های مهم امروز* (حداکثر ۳ مورد)",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )

async def prio_add_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.callback_query.answer()
    today = datetime.now().strftime("%Y-%m-%d")
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        "SELECT COUNT(*) FROM priorities WHERE user_id=%s AND date=%s",
        (update.callback_query.from_user.id, today),
    )
    count = c.fetchone()[0]
    conn.close()
    if count >= 3:
        await update.callback_query.message.reply_text("🤍 حداکثر ۳ اولویت برای امروز ثبت شده.")
        return ConversationHandler.END
    await update.callback_query.message.reply_text(f"عنوان اولویت شماره {count + 1} را بنویس:")
    return PRIO_TITLE

async def prio_save_title(update: Update, context: ContextTypes.DEFAULT_TYPE):
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        "INSERT INTO priorities (user_id, date, title, priority_order) VALUES (%s, %s, %s, %s)",
        (update.effective_user.id, datetime.now().strftime("%Y-%m-%d"), update.message.text, 1),
    )
    conn.commit()
    conn.close()
    await update.message.reply_text("⭐ اولویت ثبت شد.", reply_markup=main_menu_keyboard())
    return ConversationHandler.END

async def prio_view(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.callback_query.answer()
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        "SELECT id, title, status FROM priorities WHERE user_id=%s AND date=%s",
        (update.callback_query.from_user.id, datetime.now().strftime("%Y-%m-%d")),
    )
    rows = c.fetchall()
    conn.close()
    if not rows:
        await update.callback_query.message.reply_text("امروز اولویتی ثبت نکرده‌ای.")
        return
    keyboard = [
        [InlineKeyboardButton(f"{'✅' if r[2] == 'done' else '▫️'} {r[1]}", callback_data=f"prio_toggle_{r[0]}")]
        for r in rows
    ]
    await update.callback_query.message.reply_text(
        "⭐ روی اولویت بزن تا تیک بخورد:",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )

async def prio_toggle(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.callback_query.answer()
    pid = int(update.callback_query.data.split("_")[2])
    conn = get_conn()
    c = conn.cursor()
    c.execute("UPDATE priorities SET status='done' WHERE id=%s", (pid,))
    conn.commit()
    conn.close()
    await update.callback_query.edit_message_text("✅ اولویت انجام شد!")

# ================= ژورنال =================
async def journal_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT journal_q_index FROM users WHERE user_id=%s", (update.effective_user.id,))
    row = c.fetchone()
    idx = row[0] if row else 0
    conn.close()
    q_idx = idx % len(JOURNAL_QUESTIONS)
    context.user_data["current_j_q"] = JOURNAL_QUESTIONS[q_idx]
    keyboard = [
        [InlineKeyboardButton("✍️ نوشتن پاسخ / ژورنال", callback_data="journ_add")],
        [InlineKeyboardButton("📋 سوالات پاسخ داده شده", callback_data="journ_answered")],
        [InlineKeyboardButton("📄 خروجی متنی (TXT)", callback_data="journ_export")],
    ]
    await update.message.reply_text(
        f"📓 *سوال ژورنال شماره {q_idx + 1}:*\n\n_{JOURNAL_QUESTIONS[q_idx]}_",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )

async def journ_add_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.callback_query.answer()
    _, _, date_header = get_today_str()
    await update.callback_query.message.reply_text(f"{date_header}\nعنوان یادداشت (یا رد):")
    return JOURN_TITLE

async def journ_get_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["j_title"] = "" if update.message.text == "رد" else update.message.text
    await update.message.reply_text("متن ژورنال خودت را بنویس:")
    return JOURN_TEXT

async def journ_get_tag(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["j_text"] = update.message.text
    await update.message.reply_text("برچسب (یا رد):")
    return JOURN_TAG

async def journ_save_all(update: Update, context: ContextTypes.DEFAULT_TYPE):
    tag = "" if update.message.text == "رد" else update.message.text
    uid = update.effective_user.id
    g_date, j_date, date_header = get_today_str()
    q_text = context.user_data.get("current_j_q", JOURNAL_QUESTIONS[0])
    a_text = context.user_data["j_text"]

    conn = get_conn()
    c = conn.cursor()
    c.execute(
        "INSERT INTO journal_entries (user_id, date, title, content, tags, created_at) VALUES (%s, %s, %s, %s, %s, %s)",
        (uid, g_date, context.user_data["j_title"], a_text, tag, datetime.now().strftime("%H:%M")),
    )
    c.execute(
        "INSERT INTO journal_qa (user_id, date_g, date_j, question, answer) VALUES (%s, %s, %s, %s, %s)",
        (uid, g_date, j_date, q_text, a_text),
    )
    c.execute("UPDATE users SET journal_q_index = journal_q_index + 1 WHERE user_id=%s", (uid,))
    conn.commit()
    conn.close()

    await update.message.reply_text(
        f"📓 یادداشت ژورنالت ذخیره شد.\n\n{date_header}\n{a_text}",
        reply_markup=main_menu_keyboard(),
    )
    return ConversationHandler.END

async def journ_answered_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.callback_query.answer()
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        "SELECT date_g, date_j, question, answer FROM journal_qa WHERE user_id=%s ORDER BY id DESC LIMIT 10",
        (update.callback_query.from_user.id,),
    )
    rows = c.fetchall()
    conn.close()
    if not rows:
        await update.callback_query.message.reply_text("هنوز سوالی پاسخ داده نشده است.")
        return
    blocks = [f"📅 {dg} | {dj}\n❓ {q}\n✍️ {a}\n" + "─" * 20 for dg, dj, q, a in rows]
    await update.callback_query.message.reply_text("\n\n".join(blocks))

async def journ_export(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.callback_query.answer()
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        "SELECT date, title, content, tags FROM journal_entries WHERE user_id=%s ORDER BY id ASC",
        (update.callback_query.from_user.id,),
    )
    rows = c.fetchall()
    conn.close()
    if not rows:
        await update.callback_query.message.reply_text("ژورنالی وجود ندارد.")
        return
    output = io.StringIO()
    for r in rows:
        output.write(f"تاریخ: {r[0]}\nعنوان: {r[1]} | برچسب: {r[3]}\n{r[2]}\n" + "-" * 40 + "\n")
    output.seek(0)
    await update.callback_query.message.reply_document(
        document=io.BytesIO(output.read().encode("utf-8")),
        filename="my_journal.txt",
        caption="📄 خروجی نوشته‌های ژورنال",
    )

# ================= چالش ۷۵ روزه (با امتیاز جوجه 🐥 و یادآور 00:00) =================
async def challenge_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        "SELECT goal, topic, start_date, end_date, reminder_time FROM challenge_75 WHERE user_id=%s AND active=1",
        (uid,),
    )
    row = c.fetchone()
    c.execute("SELECT COUNT(*) FROM challenge_logs WHERE user_id=%s AND success=1", (uid,))
    chicks = c.fetchone()[0]
    conn.close()

    if row:
        text = (
            f"🌿 *چالش ۷۵ روزه فعال*\n🎯 هدف: {row[0]}\n📌 موضوع: {row[1]}\n"
            f"📅 شروع: {row[2]}\n🏁 پایان: {row[3]}\n⏰ یادآور: {row[4]}\n\n"
            f"جوجه را آخر پاییز میشمارن\nجمع امتیازات 🐥: {chicks}"
        )
        keyboard = [[InlineKeyboardButton("شروع چالش جدید", callback_data="chal_start")]]
    else:
        text = f"🌿 چالش ۷۵ روزه فعالی نداری.\n\nجوجه را آخر پاییز میشمارن\nجمع امتیازات 🐥: {chicks}"
        keyboard = [[InlineKeyboardButton("✨ شروع چالش ۷۵ روزه", callback_data="chal_start")]]
    await update.message.reply_text(
        text, parse_mode="Markdown", reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def chal_start_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.callback_query.answer()
    await update.callback_query.message.reply_text("🎯 هدف چالش ۷۵ روزه‌ات چیست؟")
    return CHAL_GOAL

async def chal_get_topic(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["c_goal"] = update.message.text
    await update.message.reply_text("📌 موضوع چالش:")
    return CHAL_TOPIC

async def chal_get_rem(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["c_topic"] = update.message.text
    await update.message.reply_text("⏰ ساعت یادآور روزانه (مثلاً 00:00):")
    return CHAL_REMINDER

async def chal_save_all(update: Update, context: ContextTypes.DEFAULT_TYPE):
    start_d = datetime.now().date()
    end_d = start_d + timedelta(days=75)
    conn = get_conn()
    c = conn.cursor()
    c.execute("UPDATE challenge_75 SET active=0 WHERE user_id=%s", (update.effective_user.id,))
    c.execute(
        "INSERT INTO challenge_75 (user_id, goal, topic, start_date, end_date, reminder_time) VALUES (%s, %s, %s, %s, %s, %s)",
        (
            update.effective_user.id,
            context.user_data["c_goal"],
            context.user_data["c_topic"],
            start_d.strftime("%Y-%m-%d"),
            end_d.strftime("%Y-%m-%d"),
            update.message.text,
        ),
    )
    conn.commit()
    conn.close()
    await update.message.reply_text(
        f"🌿 چالش ثبت شد! پایان: {end_d}\nهر شب ساعت 00:00 برایت پیام یادآوری ارسال می‌شود.",
        reply_markup=main_menu_keyboard(),
    )
    return ConversationHandler.END

async def send_midnight_challenge(context: ContextTypes.DEFAULT_TYPE):
    today_str = datetime.now().strftime("%Y-%m-%d")
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT DISTINCT user_id FROM challenge_75 WHERE active=1 AND end_date >= %s", (today_str,))
    users = [r[0] for r in c.fetchall()]
    conn.close()

    kb = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("آره ✅", callback_data=f"chal_day_{today_str}_1"),
            InlineKeyboardButton("خیر ❌", callback_data=f"chal_day_{today_str}_0"),
        ]
    ])
    for uid in users:
        try:
            await context.bot.send_message(chat_id=uid, text="🌿 امروز موفق شدی؟", reply_markup=kb)
        except Exception as e:
            logging.error(f"Failed sending midnight message to {uid}: {e}")

async def chal_day_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.callback_query.answer()
    parts = update.callback_query.data.split("_")
    day_str = parts[2]
    success = int(parts[3])
    uid = update.callback_query.from_user.id

    conn = get_conn()
    c = conn.cursor()
    c.execute(
        "INSERT INTO challenge_logs (user_id, date, success) VALUES (%s, %s, %s) "
        "ON CONFLICT (user_id, date) DO UPDATE SET success=EXCLUDED.success",
        (uid, day_str, success),
    )
    c.execute("SELECT COUNT(*) FROM challenge_logs WHERE user_id=%s AND success=1", (uid,))
    chicks = c.fetchone()[0]
    conn.commit()
    conn.close()

    msg = "آره ✅ یک امتیاز جوجه 🐥 اضافه شد!" if success == 1 else "خیر ❌ اشکالی نداره، فردا ادامه بده!"
    await update.callback_query.edit_message_text(
        f"{msg}\n\nجوجه را آخر پاییز میشمارن\nجمع امتیازات 🐥: {chicks}"
    )

# ================= تنظیمات =================
async def settings_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = [[InlineKeyboardButton("🗑 حذف کامل تمام داده‌های من", callback_data="wipe_all")]]
    await update.message.reply_text(
        "⚙️ *تنظیمات*",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )

async def wipe_all_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.callback_query.answer()
    uid = update.callback_query.from_user.id
    conn = get_conn()
    c = conn.cursor()
    for table in [
        "gratitude_items",
        "gratitude_slots",
        "learnings",
        "priorities",
        "tasks",
        "daily_tasks",
        "daily_reviews",
        "journal_entries",
        "journal_qa",
        "challenge_75",
        "challenge_logs",
        "workout_logs",
    ]:
        c.execute(f"DELETE FROM {table} WHERE user_id=%s", (uid,))
    conn.commit()
    conn.close()
    await update.callback_query.edit_message_text("🗑 تمام داده‌ها حذف شدند.")

async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("لغو شد.", reply_markup=main_menu_keyboard())
    return ConversationHandler.END

# ================= وب‌سرور ساده برای Render =================
class HealthCheckHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"Bot is running!")

    def log_message(self, format, *args):
        return

def run_health_server():
    port = int(os.environ.get("PORT", 10000))
    server = HTTPServer(("0.0.0.0", port), HealthCheckHandler)
    server.serve_forever()

def main():
    threading.Thread(target=run_health_server, daemon=True).start()
    init_db()
    ensure_extra_tables()

    app = Application.builder().token(TOKEN).post_init(post_init).build()

    if app.job_queue:
        app.job_queue.run_daily(send_midnight_challenge, time=time(hour=0, minute=0))

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("rules", rules_cmd))
    app.add_handler(CommandHandler("invite", invite_cmd))
    app.add_handler(CommandHandler("reports", reports_cmd))
    app.add_handler(CommandHandler("settings", settings_menu))

    app.add_handler(
        ConversationHandler(
            entry_points=[CallbackQueryHandler(task_slot_cb, pattern="^task_slot_")],
            states={TASK_TEXT: [MessageHandler(filters.TEXT & ~filters.COMMAND, task_save_text)]},
            fallbacks=[CommandHandler("cancel", cancel)],
        )
    )
    app.add_handler(
        ConversationHandler(
            entry_points=[CallbackQueryHandler(grat_slot_cb, pattern="^grat_slot_")],
            states={GRAT_TEXT: [MessageHandler(filters.TEXT & ~filters.COMMAND, grat_save_text)]},
            fallbacks=[CommandHandler("cancel", cancel)],
        )
    )
    app.add_handler(
        ConversationHandler(
            entry_points=[CallbackQueryHandler(learn_add_start, pattern="^learn_add$")],
            states={
                LEARN_TEXT: [MessageHandler(filters.TEXT & ~filters.COMMAND, learn_get_cat)],
                LEARN_CAT: [MessageHandler(filters.TEXT & ~filters.COMMAND, learn_get_tag)],
                LEARN_TAG: [MessageHandler(filters.TEXT & ~filters.COMMAND, learn_save_all)],
            },
            fallbacks=[CommandHandler("cancel", cancel)],
        )
    )
    app.add_handler(
        ConversationHandler(
            entry_points=[CallbackQueryHandler(prio_add_start, pattern="^prio_add$")],
            states={PRIO_TITLE: [MessageHandler(filters.TEXT & ~filters.COMMAND, prio_save_title)]},
            fallbacks=[CommandHandler("cancel", cancel)],
        )
    )
    app.add_handler(
        ConversationHandler(
            entry_points=[CallbackQueryHandler(journ_add_start, pattern="^journ_add$")],
            states={
                JOURN_TITLE: [MessageHandler(filters.TEXT & ~filters.COMMAND, journ_get_text)],
                JOURN_TEXT: [MessageHandler(filters.TEXT & ~filters.COMMAND, journ_get_tag)],
                JOURN_TAG: [MessageHandler(filters.TEXT & ~filters.COMMAND, journ_save_all)],
            },
            fallbacks=[CommandHandler("cancel", cancel)],
        )
    )
    app.add_handler(
        ConversationHandler(
            entry_points=[CallbackQueryHandler(chal_start_cb, pattern="^chal_start$")],
            states={
                CHAL_GOAL: [MessageHandler(filters.TEXT & ~filters.COMMAND, chal_get_topic)],
                CHAL_TOPIC: [MessageHandler(filters.TEXT & ~filters.COMMAND, chal_get_rem)],
                CHAL_REMINDER: [MessageHandler(filters.TEXT & ~filters.COMMAND, chal_save_all)],
            },
            fallbacks=[CommandHandler("cancel", cancel)],
        )
    )

    app.add_handler(CallbackQueryHandler(set_language_cb, pattern="^lang_"))
    app.add_handler(CallbackQueryHandler(wk_back_cb, pattern="^wk_back$"))
    app.add_handler(CallbackQueryHandler(wk_open_cb, pattern="^wk_open_"))
    app.add_handler(CallbackQueryHandler(wk_set_cb, pattern="^wk_set_"))
    app.add_handler(CallbackQueryHandler(wk_report_cb, pattern="^wk_rep_"))
    app.add_handler(CallbackQueryHandler(task_opt_cb, pattern="^task_opt_"))
    app.add_handler(CallbackQueryHandler(task_status_cb, pattern="^task_st_"))
    app.add_handler(CallbackQueryHandler(alpha_open_cb, pattern="^alpha_open$"))
    app.add_handler(CallbackQueryHandler(alpha_rev_cb, pattern="^alpha_rev_"))
    app.add_handler(CallbackQueryHandler(alpha_set_cb, pattern="^alpha_set_"))
    app.add_handler(CallbackQueryHandler(past_month_cb, pattern="^past_month_"))
    app.add_handler(CallbackQueryHandler(past_day_cb, pattern="^past_day_"))
    app.add_handler(CallbackQueryHandler(reports_callback, pattern="^rep_"))
    app.add_handler(CallbackQueryHandler(grat_add_start, pattern="^grat_add$"))
    app.add_handler(CallbackQueryHandler(grat_view, pattern="^grat_view$"))
    app.add_handler(CallbackQueryHandler(learn_view, pattern="^learn_view$"))
    app.add_handler(CallbackQueryHandler(prio_view, pattern="^prio_view$"))
    app.add_handler(CallbackQueryHandler(prio_toggle, pattern="^prio_toggle_"))
    app.add_handler(CallbackQueryHandler(journ_answered_cb, pattern="^journ_answered$"))
    app.add_handler(CallbackQueryHandler(journ_export, pattern="^journ_export$"))
    app.add_handler(CallbackQueryHandler(chal_day_cb, pattern="^chal_day_"))
    app.add_handler(CallbackQueryHandler(wipe_all_cb, pattern="^wipe_all$"))

    app.add_handler(MessageHandler(filters.Regex("^➕ افزودن کار$"), add_task_menu))
    app.add_handler(MessageHandler(filters.Regex("^📅 برنامهٔ امروز$"), today_plan_menu))
    app.add_handler(MessageHandler(filters.Regex("^🕯 مرور روزانه$"), daily_review_menu))
    app.add_handler(MessageHandler(filters.Regex("^📚 مرور روزهای قبل$"), past_reviews_menu))
    app.add_handler(MessageHandler(filters.Regex("^🏃 ورزش$"), workout_menu))
    app.add_handler(MessageHandler(filters.Regex("^🙏 شکرگزاری$"), gratitude_menu))
    app.add_handler(MessageHandler(filters.Regex("^💡 چیزهایی که یاد گرفتم$"), learning_menu))
    app.add_handler(MessageHandler(filters.Regex("^⭐ اولویت‌های امروز$"), priority_menu))
    app.add_handler(MessageHandler(filters.Regex("^📓 ژورنال$"), journal_menu))
    app.add_handler(MessageHandler(filters.Regex("^🌿 چالش ۷۵ روزه$"), challenge_menu))
    app.add_handler(MessageHandler(filters.Regex("^⚙️ تنظیمات$"), settings_menu))

    app.run_polling()

if __name__ == "__main__":
    main()
