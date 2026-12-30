import io
import json
import logging
import os
import threading
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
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
    GRAT_NOTE,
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
) = range(12)

def main_menu_keyboard():
    keyboard = [
        ["➕ افزودن کار", "📅 برنامهٔ امروز"],
        ["⭐ اولویت‌های امروز", "🙏 شکرگزاری"],
        ["💡 چیزهایی که یاد گرفتم", "📓 ژورنال"],
        ["🌿 چالش ۷۵ روزه", "🕯 مرور روزانه"],
        ["📚 مرور روزهای قبل", "⚙️ تنظیمات"],
    ]
    return ReplyKeyboardMarkup(keyboard, resize_keyboard=True)

async def post_init(application: Application):
    commands = [
        BotCommand("start", "شروع و منوی اصلی 🤍"),
        BotCommand("help", "راهنمای استفاده 📖"),
        BotCommand("rules", "قوانین و حریم خصوصی 🔒"),
        BotCommand("invite", "لینک دعوت دوستان 💌"),
        BotCommand("reports", "گزارشات (روزانه تا سالانه) 📊"),
        BotCommand("settings", "تنظیمات و یادآورها ⚙️"),
    ]
    await application.bot.set_my_commands(commands)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    ensure_user(update.effective_user.id)
    text = (
        "🤍 به فضای آرام و کلاسیکِ برنامه‌ریزی خودت خوش آمدی.\n\n"
        "☕️ از منوی پایین یکی از بخش‌ها را انتخاب کن:"
    )
    await update.message.reply_text(text, reply_markup=main_menu_keyboard())

async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (
        "📖 *راهنمای استفاده*\n\n"
        "• *اولویت‌های امروز:* حداکثر ۳ هدف مهم امروز.\n"
        "• *شکرگزاری:* ثبت زیبایی‌های روزانه.\n"
        "• *ژورنال:* همراه با سوالات خودشناسی به ترتیب.\n"
        "• *چالش ۷۵ روزه:* ثبت هدف ۷۵ روزه با تاریخ شروع و پایان."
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
    c.execute(
        "SELECT COUNT(*) FROM gratitude_items WHERE user_id=%s AND date>=%s",
        (user_id, start_date),
    )
    g_count = c.fetchone()[0]
    c.execute(
        "SELECT COUNT(*) FROM learnings WHERE user_id=%s AND date>=%s",
        (user_id, start_date),
    )
    l_count = c.fetchone()[0]
    c.execute(
        "SELECT COUNT(*) FROM journal_entries WHERE user_id=%s AND date>=%s",
        (user_id, start_date),
    )
    j_count = c.fetchone()[0]
    c.execute(
        "SELECT COUNT(*) FROM priorities WHERE user_id=%s AND date>=%s AND status='done'",
        (user_id, start_date),
    )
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

# ================= شکرگزاری =================
async def gratitude_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = [
        [InlineKeyboardButton("➕ ثبت شکرگزاری جدید", callback_data="grat_add")],
        [InlineKeyboardButton("📖 دیدن نوشته‌های قبلی", callback_data="grat_view")],
    ]
    await update.message.reply_text(
        "🙏 *بخش شکرگزاری*\n«یک اتفاق کوچک خوب امروز چه بود؟»",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )

async def grat_add_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.callback_query.answer()
    await update.callback_query.message.reply_text(
        "🤍 امروز بابت چه چیزی شکرگزاری؟"
    )
    return GRAT_TEXT

async def grat_save_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["grat_text"] = update.message.text
    await update.message.reply_text(
        "اگر توضیح بیشتری داری بنویس (یا کلمه رد را بفرست):"
    )
    return GRAT_NOTE

async def grat_save_all(update: Update, context: ContextTypes.DEFAULT_TYPE):
    note = "" if update.message.text == "رد" else update.message.text
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        "INSERT INTO gratitude_items (user_id, date, content, note, created_at) VALUES (%s, %s, %s, %s, %s)",
        (
            update.effective_user.id,
            datetime.now().strftime("%Y-%m-%d"),
            context.user_data["grat_text"],
            note,
            datetime.now().strftime("%H:%M"),
        ),
    )
    conn.commit()
    conn.close()
    await update.message.reply_text(
        "✨ شکرگزاری امروزت ثبت شد.", reply_markup=main_menu_keyboard()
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
    text = "🙏 *آخرین شکرگزاری‌ها:*\n\n" + "\n".join(
        [f"• *{r[0]}:* {r[1]}" for r in rows]
    )
    await update.callback_query.message.reply_text(text, parse_mode="Markdown")

# ================= یادگیری‌ها =================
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
    await update.callback_query.message.reply_text(
        "💡 امروز چه چیز تازه‌ای یاد گرفتی؟"
    )
    return LEARN_TEXT

async def learn_get_cat(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["learn_text"] = update.message.text
    await update.message.reply_text("موضوع یا دسته (یا رد):")
    return LEARN_CAT

async def learn_get_tag(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["learn_cat"] = (
        "" if update.message.text == "رد" else update.message.text
    )
    await update.message.reply_text("برچسب اضافه کن (یا رد):")
    return LEARN_TAG

async def learn_save_all(update: Update, context: ContextTypes.DEFAULT_TYPE):
    tags = "" if update.message.text == "رد" else update.message.text
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        "INSERT INTO learnings (user_id, date, content, category, tags, created_at) VALUES (%s, %s, %s, %s, %s, %s)",
        (
            update.effective_user.id,
            datetime.now().strftime("%Y-%m-%d"),
            context.user_data["learn_text"],
            context.user_data["learn_cat"],
            tags,
            datetime.now().strftime("%H:%M"),
        ),
    )
    conn.commit()
    conn.close()
    await update.message.reply_text(
        "🌿 یادگیری جدیدت ذخیره شد.", reply_markup=main_menu_keyboard()
    )
    return ConversationHandler.END

async def learn_view(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.callback_query.answer()
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        "SELECT date, content, category, tags FROM learnings WHERE user_id=%s ORDER BY id DESC LIMIT 10",
        (update.callback_query.from_user.id,),
    )
    rows = c.fetchall()
    conn.close()
    if not rows:
        await update.callback_query.message.reply_text("هنوز یادگیری ثبت نشده است.")
        return
    text = "💡 *آخرین یادگیری‌ها:*\n\n" + "\n".join(
        [f"• *{r[0]}* [{r[2]}] {r[1]} (#{r[3]})" for r in rows]
    )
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
        await update.callback_query.message.reply_text(
            "🤍 حداکثر ۳ اولویت برای امروز ثبت شده."
        )
        return ConversationHandler.END
    await update.callback_query.message.reply_text(
        f"عنوان اولویت شماره {count + 1} را بنویس:"
    )
    return PRIO_TITLE

async def prio_save_title(update: Update, context: ContextTypes.DEFAULT_TYPE):
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        "INSERT INTO priorities (user_id, date, title, priority_order) VALUES (%s, %s, %s, %s)",
        (
            update.effective_user.id,
            datetime.now().strftime("%Y-%m-%d"),
            update.message.text,
            1,
        ),
    )
    conn.commit()
    conn.close()
    await update.message.reply_text(
        "⭐ اولویت ثبت شد.", reply_markup=main_menu_keyboard()
    )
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
        await update.callback_query.message.reply_text(
            "امروز اولویتی ثبت نکرده‌ای."
        )
        return
    keyboard = [
        [
            InlineKeyboardButton(
                f"{'✅' if r[2] == 'done' else '▫️'} {r[1]}",
                callback_data=f"prio_toggle_{r[0]}",
            )
        ]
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
    c.execute(
        "SELECT journal_q_index FROM users WHERE user_id=%s",
        (update.effective_user.id,),
    )
    row = c.fetchone()
    idx = row[0] if row else 0
    conn.close()
    q_idx = idx % len(JOURNAL_QUESTIONS)
    keyboard = [
        [
            InlineKeyboardButton(
                "✍️ نوشتن پاسخ / ژورنال", callback_data="journ_add"
            )
        ],
        [
            InlineKeyboardButton(
                "📄 خروجی متنی (TXT)", callback_data="journ_export"
            )
        ],
    ]
    await update.message.reply_text(
        f"📓 *سوال ژورنال شماره {q_idx + 1}:*\n\n_{JOURNAL_QUESTIONS[q_idx]}_",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )

async def journ_add_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.callback_query.answer()
    await update.callback_query.message.reply_text("عنوان یادداشت (یا رد):")
    return JOURN_TITLE

async def journ_get_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["j_title"] = (
        "" if update.message.text == "رد" else update.message.text
    )
    await update.message.reply_text("متن ژورنال خودت را بنویس:")
    return JOURN_TEXT

async def journ_get_tag(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["j_text"] = update.message.text
    await update.message.reply_text("برچسب (یا رد):")
    return JOURN_TAG

async def journ_save_all(update: Update, context: ContextTypes.DEFAULT_TYPE):
    tag = "" if update.message.text == "رد" else update.message.text
    uid = update.effective_user.id
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        "INSERT INTO journal_entries (user_id, date, title, content, tags, created_at) VALUES (%s, %s, %s, %s, %s, %s)",
        (
            uid,
            datetime.now().strftime("%Y-%m-%d"),
            context.user_data["j_title"],
            context.user_data["j_text"],
            tag,
            datetime.now().strftime("%H:%M"),
        ),
    )
    c.execute(
        "UPDATE users SET journal_q_index = journal_q_index + 1 WHERE user_id=%s",
        (uid,),
    )
    conn.commit()
    conn.close()
    await update.message.reply_text(
        "📓 یادداشت ژورنالت ذخیره شد.", reply_markup=main_menu_keyboard()
    )
    return ConversationHandler.END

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
        output.write(
            f"تاریخ: {r[0]} | عنوان: {r[1]} | برچسب: {r[3]}\n{r[2]}\n"
            + "-" * 40
            + "\n"
        )
    output.seek(0)
    await update.callback_query.message.reply_document(
        document=io.BytesIO(output.read().encode("utf-8")),
        filename="my_journal.txt",
        caption="📄 خروجی نوشته‌های ژورنال",
    )

# ================= چالش ۷۵ روزه =================
async def challenge_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        "SELECT goal, topic, start_date, end_date, reminder_time FROM challenge_75 WHERE user_id=%s AND active=1",
        (update.effective_user.id,),
    )
    row = c.fetchone()
    conn.close()
    if row:
        text = (
            f"🌿 *چالش ۷۵ روزه فعال*\n🎯 هدف: {row[0]}\n📌 موضوع: {row[1]}\n📅 شروع:"
            f" {row[2]}\n🏁 پایان: {row[3]}\n⏰ یادآور: {row[4]}"
        )
        keyboard = [
            [InlineKeyboardButton("شروع چالش جدید", callback_data="chal_start")]
        ]
    else:
        text = "🌿 چالش ۷۵ روزه فعالی نداری."
        keyboard = [
            [InlineKeyboardButton("✨ شروع چالش ۷۵ روزه", callback_data="chal_start")]
        ]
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
    await update.message.reply_text("⏰ ساعت یادآور روزانه (مثلاً 08:00):")
    return CHAL_REMINDER

async def chal_save_all(update: Update, context: ContextTypes.DEFAULT_TYPE):
    start_d = datetime.now().date()
    end_d = start_d + timedelta(days=75)
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        "UPDATE challenge_75 SET active=0 WHERE user_id=%s",
        (update.effective_user.id,),
    )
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
        f"🌿 چالش ثبت شد! پایان: {end_d}", reply_markup=main_menu_keyboard()
    )
    return ConversationHandler.END

# ================= تنظیمات =================
async def settings_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = [[
        InlineKeyboardButton("🗑 حذف کامل تمام داده‌های من", callback_data="wipe_all")
    ]]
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
        "learnings",
        "priorities",
        "tasks",
        "journal_entries",
        "challenge_75",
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
    app = Application.builder().token(TOKEN).post_init(post_init).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("rules", rules_cmd))
    app.add_handler(CommandHandler("invite", invite_cmd))
    app.add_handler(CommandHandler("reports", reports_cmd))
    app.add_handler(CommandHandler("settings", settings_menu))

    app.add_handler(
        ConversationHandler(
            entry_points=[
                CallbackQueryHandler(grat_add_start, pattern="^grat_add$")
            ],
            states={
                GRAT_TEXT: [
                    MessageHandler(filters.TEXT & ~filters.COMMAND, grat_save_text)
                ],
                GRAT_NOTE: [
                    MessageHandler(filters.TEXT & ~filters.COMMAND, grat_save_all)
                ],
            },
            fallbacks=[CommandHandler("cancel", cancel)],
        )
    )
    app.add_handler(
        ConversationHandler(
            entry_points=[
                CallbackQueryHandler(learn_add_start, pattern="^learn_add$")
            ],
            states={
                LEARN_TEXT: [
                    MessageHandler(filters.TEXT & ~filters.COMMAND, learn_get_cat)
                ],
                LEARN_CAT: [
                    MessageHandler(filters.TEXT & ~filters.COMMAND, learn_get_tag)
                ],
                LEARN_TAG: [
                    MessageHandler(
                        filters.TEXT & ~filters.COMMAND, learn_save_all
                    )
                ],
            },
            fallbacks=[CommandHandler("cancel", cancel)],
        )
    )
    app.add_handler(
        ConversationHandler(
            entry_points=[
                CallbackQueryHandler(prio_add_start, pattern="^prio_add$")
            ],
            states={
                PRIO_TITLE: [
                    MessageHandler(
                        filters.TEXT & ~filters.COMMAND, prio_save_title
                    )
                ],
            },
            fallbacks=[CommandHandler("cancel", cancel)],
        )
    )
    app.add_handler(
        ConversationHandler(
            entry_points=[
                CallbackQueryHandler(journ_add_start, pattern="^journ_add$")
            ],
            states={
                JOURN_TITLE: [
                    MessageHandler(
                        filters.TEXT & ~filters.COMMAND, journ_get_text
                    )
                ],
                JOURN_TEXT: [
                    MessageHandler(filters.TEXT & ~filters.COMMAND, journ_get_tag)
                ],
                JOURN_TAG: [
                    MessageHandler(
                        filters.TEXT & ~filters.COMMAND, journ_save_all
                    )
                ],
            },
            fallbacks=[CommandHandler("cancel", cancel)],
        )
    )
    app.add_handler(
        ConversationHandler(
            entry_points=[
                CallbackQueryHandler(chal_start_cb, pattern="^chal_start$")
            ],
            states={
                CHAL_GOAL: [
                    MessageHandler(
                        filters.TEXT & ~filters.COMMAND, chal_get_topic
                    )
                ],
                CHAL_TOPIC: [
                    MessageHandler(filters.TEXT & ~filters.COMMAND, chal_get_rem)
                ],
                CHAL_REMINDER: [
                    MessageHandler(filters.TEXT & ~filters.COMMAND, chal_save_all)
                ],
            },
            fallbacks=[CommandHandler("cancel", cancel)],
        )
    )

    app.add_handler(CallbackQueryHandler(reports_callback, pattern="^rep_"))
    app.add_handler(CallbackQueryHandler(grat_view, pattern="^grat_view$"))
    app.add_handler(CallbackQueryHandler(learn_view, pattern="^learn_view$"))
    app.add_handler(CallbackQueryHandler(prio_view, pattern="^prio_view$"))
    app.add_handler(CallbackQueryHandler(prio_toggle, pattern="^prio_toggle_"))
    app.add_handler(CallbackQueryHandler(journ_export, pattern="^journ_export$"))
    app.add_handler(CallbackQueryHandler(wipe_all_cb, pattern="^wipe_all$"))

    app.add_handler(
        MessageHandler(filters.Regex("^🙏 شکرگزاری$"), gratitude_menu)
    )
    app.add_handler(
        MessageHandler(filters.Regex("^💡 چیزهایی که یاد گرفتم$"), learning_menu)
    )
    app.add_handler(
        MessageHandler(filters.Regex("^⭐ اولویت‌های امروز$"), priority_menu)
    )
    app.add_handler(MessageHandler(filters.Regex("^📓 ژورنال$"), journal_menu))
    app.add_handler(
        MessageHandler(filters.Regex("^🌿 چالش ۷۵ روزه$"), challenge_menu)
    )
    app.add_handler(MessageHandler(filters.Regex("^⚙️ تنظیمات$"), settings_menu))

    app.run_polling()

if __name__ == "__main__":
    main()
