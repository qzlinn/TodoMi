from datetime import datetime, time, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
import io
import json
import logging
import os
import secrets
import threading
from database import ensure_user, get_conn, init_db
import jdatetime
from telegram import (
    BotCommand,
    BotCommandScopeChat,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
    Update,
    WebAppInfo,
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
BOT_USERNAME = os.environ.get("IDLU") or os.environ.get("BOT_USERNAME")
ADMIN_ID = int(os.environ.get("ADMIN_ID", "0"))
CHANNEL_USERNAME = "@IAyim"
CHANNEL_LINK = "https://t.me/IAyim"
WEBAPP_URL = "https://qzlinn.github.io/TodoMi/"

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)

try:
  with open("journal_questions.json", "r", encoding="utf-8") as f:
    JOURNAL_QUESTIONS = json.load(f)
except FileNotFoundError:
  JOURNAL_QUESTIONS = ["۱. امروز دقیقاً چه احساسی داری؟"]

JOURNAL_QUESTIONS_BY_LANG = {
    "fa": JOURNAL_QUESTIONS,
    "en": [
        "1. How are you feeling right now?",
        "2. What was the best moment of your day?",
        "3. What is one thing you are grateful for today?",
        "4. What challenge did you face today and how did you handle it?",
        "5. What is one small step you can take tomorrow toward your goal?",
    ],
    "de": [
        "1. Wie fühlst du dich genau heute?",
        "2. Was war der beste Moment deines Tages?",
        "3. Wofür bist du heute dankbar?",
        (
            "4. Welche Herausforderung hattest du heute und wie bist du damit"
            " umgegangen?"
        ),
        "5. Welchen kleinen Schritt kannst du morgen für dein Ziel machen?",
    ],
    "it": [
        "1. Come ti senti esattamente oggi?",
        "2. Qual è stato il momento migliore della tua giornata?",
        "3. Per cosa sei grato oggi?",
        "4. Quale sfida hai affrontato oggi e come l'hai gestita?",
        (
            "5. Qual è un piccolo passo che puoi fare domani verso il tuo"
            " obiettivo?"
        ),
    ],
}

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
    FEEDBACK_TEXT,
    SUPPORT_TEXT,
    ADMIN_REPLY_TEXT,
) = range(15)

# ================= دیکشنری کامل ترجمه منو و متن‌های داخلی به ۴ زبان =================
MENUS = {
    "fa": {
        "add_task": "➕ افزودن کار",
        "today": "📅 برنامهٔ امروز",
        "prio": "⭐ اولویت‌های امروز",
        "grat": "🙏 شکرگزاری",
        "learn": "💡 چیزهایی که یاد گرفتم",
        "journ": "📓 ژورنال",
        "chal": "🌿 چالش ۷۵ روزه",
        "rev": "🕯 مرور روزانه",
        "past": "📚 مرور روزهای قبل",
        "workout": "🏃 ورزش",
        "support": "🎧 پشتیبانی",
        "settings": "⚙️ تنظیمات",
        "welcome": (
            "🤍 به فضای آرام و کلاسیکِ برنامه‌ریزی خودت خوش آمدی.\n\n☕️ از دکمه"
            " پایین منوی رنگی را باز کن:"
        ),
        "join_msg": (
            "🤍 برای استفاده از امکانات ربات، لطفاً ابتدا در کانال Ayim🎀 عضو"
            " شوید و سپس روی «تأیید عضویت» بزنید:"
        ),
        "join_btn": "Ayim🎀",
        "check_btn": "✅ تأیید عضویت",
        "support_msg": (
            "امیدوارم با IDLU تونسته باشی قدم‌های کوچیکی به سمت هدفت برداری،"
            " حالا بگو ببینم چطور می‌تونم کمکت کنم؟👀"
        ),
    },
    "en": {
        "add_task": "➕ Add Task",
        "today": "📅 Today's Plan",
        "prio": "⭐ Today's Priorities",
        "grat": "🙏 Gratitude",
        "learn": "💡 What I Learned",
        "journ": "📓 Journal",
        "chal": "🌿 75-Day Challenge",
        "rev": "🕯 Daily Review",
        "past": "📚 Past Reviews",
        "workout": "🏃 Workout",
        "support": "🎧 Support",
        "settings": "⚙️ Settings",
        "welcome": (
            "🤍 Welcome to your calm and classic planning space.\n\n☕️ Tap the"
            " button below to open the menu:"
        ),
        "join_msg": (
            "🤍 To use the bot, please join Ayim🎀 channel first, then click"
            " Verify:"
        ),
        "join_btn": "Ayim🎀",
        "check_btn": "✅ Verify Membership",
        "support_msg": (
            "I hope IDLU helped you take small steps toward your goal. How can"
            " I help you?👀"
        ),
    },
    "de": {
        "add_task": "➕ Aufgabe hinzufügen",
        "today": "📅 Heutiger Plan",
        "prio": "⭐ Prioritäten",
        "grat": "🙏 Dankbarkeit",
        "learn": "💡 Gelerntes",
        "journ": "📓 Tagebuch",
        "chal": "🌿 75-Tage-Challenge",
        "rev": "🕯 Täglicher Rückblick",
        "past": "📚 Frühere Rückblicke",
        "workout": "🏃 Sport",
        "support": "🎧 Support",
        "settings": "⚙️ Einstellungen",
        "welcome": (
            "🤍 Willkommen in deinem ruhigen Planungsbereich.\n\n☕️ Öffne unten"
            " das Menü:"
        ),
        "join_msg": (
            "🤍 Bitte trete zuerst dem Kanal Ayim🎀 bei und klicke dann auf"
            " Bestätigen:"
        ),
        "join_btn": "Ayim🎀",
        "check_btn": "✅ Mitgliedschaft bestätigen",
        "support_msg": (
            "Ich hoffe, IDLU hat dir geholfen. Wie kann ich dir helfen?👀"
        ),
    },
    "it": {
        "add_task": "➕ Aggiungi attività",
        "today": "📅 Piano di oggi",
        "prio": "⭐ Priorità",
        "grat": "🙏 Gratitudine",
        "learn": "💡 Cosa ho imparato",
        "journ": "📓 Diario",
        "chal": "🌿 Sfida 75 giorni",
        "rev": "🕯 Revisione giornaliera",
        "past": "📚 Revisioni passate",
        "workout": "🏃 Sport",
        "support": "🎧 Supporto",
        "settings": "⚙️ Impostazioni",
        "welcome": (
            "🤍 Benvenuto nel tuo spazio di pianificazione.\n\n☕️ Tocca il"
            " pulsante qui sotto per aprire il menu:"
        ),
        "join_msg": (
            "🤍 Per usare il bot, unisciti prima al canale Ayim🎀 e poi clicca"
            " Verifica:"
        ),
        "join_btn": "Ayim🎀",
        "check_btn": "✅ Verifica iscrizione",
        "support_msg": "Spero che IDLU ti abbia aiutato. Come posso aiutarti?👀",
    },
}

TEXTS = {
    "fa": {
        "back": "بازگشت",
        "done": "انجام شد",
        "undone": "انجام نشد",
        "done_em": "✅ انجام شد",
        "undone_em": "❌ انجام نشد",
        "skip_word": "رد",
        "saved": "ثبت شد!",
        "canceled": "لغو شد.",
        "no_data": "هنوز موردی ثبت نشده است.",
        "task_min_warn": "⚠️ حداقل ۳ تا از لیست کارها را باید بنویسی.",
        "task_prompt": (
            "روی هر عدد بزن تا کار جدید ثبت کنی، یا روی کارهای ثبت‌شده بزن تا"
            " وضعیتشان را مشخص کنی:"
        ),
        "task_write": "✍️ کار شماره {n} را بنویس:",
        "task_status_q": "وضعیت کار شماره {n} را انتخاب کن:",
        "today_empty": "لطفا افزودن کار رو انجام بدهید.",
        "alpha_btn": "آلفا",
        "alpha_open": "🕯 *مرور روزانه*\nبرای شروع روی دکمه آلفا بزن:",
        "alpha_title": "🕯 *بخش آلفا*",
        "alpha_stars": "⭐ امتیازات (ستاره‌های امروز): {s}",
        "alpha_r1": "مرور اول (۲۴ ساعت بعد از یادگیری)",
        "alpha_r2": "مرور دوم (۳ روز بعد)",
        "alpha_r3": "مرور سوم (یک هفته بعد)",
        "alpha_r4": "مرور چهارم (یک ماه بعد)",
        "past_empty": "مرور روزانه انجام نشده است 👀",
        "past_title": "📚 *مرور روزهای قبل:*",
        "past_monthly": "📚 *مرور روزهای قبل (به‌صورت ماهانه):*",
        "wk_title": (
            "🏃 *بخش ورزش*\n\n«یک قدم کوچیک برای انسان و یک قدم غول پیکر برای"
            " بشر»\n\nجمع امتیازات 🎖️: {s}"
        ),
        "wk_face": "یوگا صورت",
        "wk_body": "فعالیت بدنی",
        "wk_rep_face": "گزارش یوگا صورت",
        "wk_rep_body": "گزارش فعالیت بدنی",
        "wk_point": "🎖️ یک امتیاز اضافه شد!",
        "wk_total": "جمع امتیازات 🎖️: {s}",
        "grat_new": "➕ ثبت درخواست جدید",
        "grat_view": "📖 دیدن نوشته‌های قبلی",
        "grat_title": "🙏 *بخش شکرگزاری*\n«یک اتفاق کوچک خوب امروز چه بود؟»",
        "grat_min": "⚠️ حداقل یکی از موارد را باید تکمیل کنی.",
        "grat_write": "🤍 شکرگزاری شماره {n} را بنویس:",
        "learn_new": "➕ ثبت یادگیری جدید",
        "learn_view": "📚 مرور یادگیری‌ها",
        "learn_q": "💡 امروز چه چیز تازه‌ای یاد گرفتی؟",
        "learn_cat": "موضوع یا دسته (یا رد):",
        "learn_tag": "برچسب اضافه کن (یا رد):",
        "learn_saved": "🌿 یادگیری جدیدت ذخیره شد.",
        "prio_new": "➕ ثبت اولویت امروز",
        "prio_view": "⭐ مشاهده اولویت‌ها",
        "prio_max": "🤍 حداکثر ۳ اولویت برای امروز ثبت شده.",
        "prio_write": "عنوان اولویت شماره {n} را بنویس:",
        "prio_saved": "⭐ اولویت ثبت شد.",
        "prio_done": "✅ اولویت انجام شد!",
        "journ_new": "✍️ نوشتن پاسخ / ژورنال",
        "journ_ans": "📋 سوالات پاسخ داده شده",
        "journ_exp": "📄 خروجی متنی (TXT)",
        "journ_title_q": "عنوان یادداشت (یا رد):",
        "journ_text_q": "متن ژورنال خودت را بنویس:",
        "journ_tag_q": "برچسب (یا رد):",
        "journ_saved": "📓 یادداشت ژورنالت ذخیره شد.",
        "journ_no_ans": "هنوز سوالی پاسخ داده نشده است.",
        "chal_start": "✨ شروع چالش ۷۵ روزه",
        "chal_new": "شروع چالش جدید",
        "chal_quote": "جوجه را آخر پاییز میشمارن",
        "chal_score": "جمع امتیازات 🐥: {s}",
        "chal_goal": "🎯 هدف چالش ۷۵ روزه‌ات چیست؟",
        "chal_topic": "📌 موضوع چالش:",
        "chal_rem": (
            "⏰ ساعت یادآور روزانه را وارد کن (نکته: برای ایران اختلاف ساعت سرور"
            " حدود ۳:۳۰ بامداد است؛ یادآور شبانه خودکار روی 00:00 به وقت ایران"
            " تنظیم شده است):"
        ),
        "chal_saved": (
            "🌿 چالش ثبت شد! پایان: {d}\nهر شب ساعت 00:00 به وقت ایران برایت"
            " پیام یادآوری ارسال می‌شود."
        ),
        "chal_mid_q": "🌿 امروز موفق شدی؟",
        "chal_yes": "آره ✅",
        "chal_no": "خیر ❌",
        "chal_yes_msg": "آره ✅ یک امتیاز جوجه 🐥 اضافه شد!",
        "chal_no_msg": "خیر ❌ اشکالی نداره، فردا ادامه بده!",
        "wipe_btn": "🗑 حذف کامل تمام داده‌های من",
        "wipe_done": "🗑 تمام داده‌ها حذف شدند.",
        "fb_btn": "ثبت نظرات",
        "fb_title": (
            "💬 *نظرات*\nبرای ارسال نظر خود به ادمین روی دکمه زیر بزن:"
        ),
        "fb_write": "✍️ نظر خودت را بنویس و ارسال کن:",
        "fb_done": "✨ نظرت با موفقیت برای ادمین ارسال شد. ممنون!",
        "sup_done": (
            "✅ پیام شما برای پشتیبانی ارسال شد. به زودی پاسخ داده می‌شود."
        ),
        "scores_title": (
            "🏆 *امتیازات*\nروی هر ایموجی کلیک کن تا جمع کل آن امتیاز را ببینی:"
        ),
        "invite_text": (
            "💌 لینک دعوت دوستان:\n\n{link}\n\nبه ازای هر دعوت یک امتیاز قارچی"
            " 🍄 می‌گیری!\nجمع امتیازات 🍄: {s}"
        ),
    },
    "en": {
        "back": "Back",
        "done": "Done",
        "undone": "Not done",
        "done_em": "✅ Done",
        "undone_em": "❌ Not done",
        "skip_word": "skip",
        "saved": "Saved!",
        "canceled": "Canceled.",
        "no_data": "No entries yet.",
        "task_min_warn": "⚠️ Please add at least 3 tasks.",
        "task_prompt": (
            "Tap a number to add a task, or tap a saved task to update its"
            " status:"
        ),
        "task_write": "✍️ Write task #{n}:",
        "task_status_q": "Choose status for task #{n}:",
        "today_empty": "Please add your tasks first.",
        "alpha_btn": "Alpha",
        "alpha_open": "🕯 *Daily Review*\nTap Alpha to begin:",
        "alpha_title": "🕯 *Alpha Section*",
        "alpha_stars": "⭐ Today's Stars: {s}",
        "alpha_r1": "1st Review (24h later)",
        "alpha_r2": "2nd Review (3 days later)",
        "alpha_r3": "3rd Review (1 week later)",
        "alpha_r4": "4th Review (1 month later)",
        "past_empty": "No daily review found 👀",
        "past_title": "📚 *Past Reviews:*",
        "past_monthly": "📚 *Past Reviews (Monthly):*",
        "wk_title": (
            '🏃 *Workout*\n\n"One small step for man, one giant leap for'
            ' mankind"\n\nTotal Score 🎖️: {s}'
        ),
        "wk_face": "Face Yoga",
        "wk_body": "Physical Activity",
        "wk_rep_face": "Face Yoga Report",
        "wk_rep_body": "Activity Report",
        "wk_point": "🎖️ +1 point added!",
        "wk_total": "Total Score 🎖️: {s}",
        "grat_new": "➕ New Gratitude",
        "grat_view": "📖 View Past",
        "grat_title": '🙏 *Gratitude*\n"What was one small good thing today?"',
        "grat_min": "⚠️ Please complete at least 1 item.",
        "grat_write": "🤍 Write gratitude #{n}:",
        "learn_new": "➕ Add Learning",
        "learn_view": "📚 View Learnings",
        "learn_q": "💡 What new thing did you learn today?",
        "learn_cat": "Category (or skip):",
        "learn_tag": "Tag (or skip):",
        "learn_saved": "🌿 Your learning was saved.",
        "prio_new": "➕ Add Priority",
        "prio_view": "⭐ View Priorities",
        "prio_max": "🤍 Maximum 3 priorities for today reached.",
        "prio_write": "Write priority #{n}:",
        "prio_saved": "⭐ Priority saved.",
        "prio_done": "✅ Priority completed!",
        "journ_new": "✍️ Write Journal",
        "journ_ans": "📋 Answered Questions",
        "journ_exp": "📄 Export TXT",
        "journ_title_q": "Note title (or skip):",
        "journ_text_q": "Write your journal entry:",
        "journ_tag_q": "Tag (or skip):",
        "journ_saved": "📓 Journal entry saved.",
        "journ_no_ans": "No answered questions yet.",
        "chal_start": "✨ Start 75-Day Challenge",
        "chal_new": "Start New Challenge",
        "chal_quote": "Count your chicks at the end of autumn",
        "chal_score": "Total Score 🐥: {s}",
        "chal_goal": "🎯 What is your 75-day challenge goal?",
        "chal_topic": "📌 Challenge topic:",
        "chal_rem": (
            "⏰ Enter daily reminder time (Note: Iran time is +3:30 UTC;"
            " automatic midnight check runs at 00:00 Iran time):"
        ),
        "chal_saved": (
            "🌿 Challenge saved! Ends: {d}\nYou will receive a reminder every"
            " night at 00:00 Iran time."
        ),
        "chal_mid_q": "🌿 Did you succeed today?",
        "chal_yes": "Yes ✅",
        "chal_no": "No ❌",
        "chal_yes_msg": "Yes ✅ +1 chick point 🐥 added!",
        "chal_no_msg": "No ❌ That's okay, keep going tomorrow!",
        "wipe_btn": "🗑 Delete all my data",
        "wipe_done": "🗑 All your data has been deleted.",
        "fb_btn": "Submit Feedback",
        "fb_title": (
            "💬 *Feedback*\nTap the button below to send feedback to the admin:"
        ),
        "fb_write": "✍️ Write and send your feedback:",
        "fb_done": "✨ Your feedback has been sent. Thank you!",
        "sup_done": "✅ Your message was sent to support. We will reply soon.",
        "scores_title": "🏆 *Scores*\nTap any emoji to see its total score:",
        "invite_text": (
            "💌 Invite link:\n\n{link}\n\nYou get 1 mushroom point 🍄 per"
            " invite!\nTotal 🍄: {s}"
        ),
    },
    "de": {
        "back": "Zurück",
        "done": "Erledigt",
        "undone": "Nicht erledigt",
        "done_em": "✅ Erledigt",
        "undone_em": "❌ Nicht erledigt",
        "skip_word": "weiter",
        "saved": "Gespeichert!",
        "canceled": "Abgebrochen.",
        "no_data": "Noch keine Einträge.",
        "task_min_warn": "⚠️ Bitte füge mindestens 3 Aufgaben hinzu.",
        "task_prompt": (
            "Tippe auf eine Zahl für eine neue Aufgabe oder auf eine Aufgabe"
            " für den Status:"
        ),
        "task_write": "✍️ Schreibe Aufgabe #{n}:",
        "task_status_q": "Wähle den Status für Aufgabe #{n}:",
        "today_empty": "Bitte füge zuerst Aufgaben hinzu.",
        "alpha_btn": "Alpha",
        "alpha_open": "🕯 *Täglicher Rückblick*\nTippe auf Alpha:",
        "alpha_title": "🕯 *Alpha Bereich*",
        "alpha_stars": "⭐ Heutige Sterne: {s}",
        "alpha_r1": "1. Rückblick (24h später)",
        "alpha_r2": "2. Rückblick (3 Tage später)",
        "alpha_r3": "3. Rückblick (1 Woche später)",
        "alpha_r4": "4. Rückblick (1 Monat später)",
        "past_empty": "Kein täglicher Rückblick gefunden 👀",
        "past_title": "📚 *Frühere Rückblicke:*",
        "past_monthly": "📚 *Frühere Rückblicke (Monatlich):*",
        "wk_title": (
            "🏃 *Sport*\n\n„Ein kleiner Schritt für den Menschen, ein großer"
            " Sprung für die Menschheit“\n\nPunkte 🎖️: {s}"
        ),
        "wk_face": "Gesichtsyoga",
        "wk_body": "Aktivität",
        "wk_rep_face": "Gesichtsyoga Bericht",
        "wk_rep_body": "Aktivitätsbericht",
        "wk_point": "🎖️ +1 Punkt hinzugefügt!",
        "wk_total": "Punkte 🎖️: {s}",
        "grat_new": "➕ Neue Dankbarkeit",
        "grat_view": "📖 Alte Einträge",
        "grat_title": (
            "🙏 *Dankbarkeit*\n„Was war heute eine kleine gute Sache?“"
        ),
        "grat_min": "⚠️ Bitte mindestens 1 Eintrag ausfüllen.",
        "grat_write": "🤍 Schreibe Dankbarkeit #{n}:",
        "learn_new": "➕ Neues Gelerntes",
        "learn_view": "📚 Gelerntes ansehen",
        "learn_q": "💡 Was hast du heute Neues gelernt?",
        "learn_cat": "Kategorie (oder weiter):",
        "learn_tag": "Tag (oder weiter):",
        "learn_saved": "🌿 Dein Eintrag wurde gespeichert.",
        "prio_new": "➕ Priorität hinzufügen",
        "prio_view": "⭐ Prioritäten ansehen",
        "prio_max": "🤍 Maximal 3 Prioritäten für heute.",
        "prio_write": "Schreibe Priorität #{n}:",
        "prio_saved": "⭐ Priorität gespeichert.",
        "prio_done": "✅ Priorität erledigt!",
        "journ_new": "✍️ Tagebuch schreiben",
        "journ_ans": "📋 Beantwortete Fragen",
        "journ_exp": "📄 TXT Export",
        "journ_title_q": "Titel (oder weiter):",
        "journ_text_q": "Schreibe deinen Tagebucheintrag:",
        "journ_tag_q": "Tag (oder weiter):",
        "journ_saved": "📓 Tagebucheintrag gespeichert.",
        "journ_no_ans": "Noch keine beantworteten Fragen.",
        "chal_start": "✨ 75-Tage-Challenge starten",
        "chal_new": "Neue Challenge",
        "chal_quote": "Man zählt die Küken am Ende des Herbstes",
        "chal_score": "Punkte 🐥: {s}",
        "chal_goal": "🎯 Was ist dein Ziel für die 75-Tage-Challenge?",
        "chal_topic": "📌 Thema:",
        "chal_rem": (
            "⏰ Erinnerungszeit eingeben (Hinweis: Iran-Zeit ist +3:30 UTC;"
            " automatische Erinnerung läuft um 00:00 Iran-Zeit):"
        ),
        "chal_saved": (
            "🌿 Challenge gespeichert! Ende: {d}\nTägliche Erinnerung um 00:00"
            " Iran-Zeit."
        ),
        "chal_mid_q": "🌿 Warst du heute erfolgreich?",
        "chal_yes": "Ja ✅",
        "chal_no": "Nein ❌",
        "chal_yes_msg": "Ja ✅ +1 Punkt 🐥 hinzugefügt!",
        "chal_no_msg": "Nein ❌ Kein Problem, weiter geht's morgen!",
        "wipe_btn": "🗑 Alle Daten löschen",
        "wipe_done": "🗑 Alle Daten wurden gelöscht.",
        "fb_btn": "Feedback senden",
        "fb_title": "💬 *Feedback*\nTippe unten, um Feedback zu senden:",
        "fb_write": "✍️ Schreibe dein Feedback:",
        "fb_done": "✨ Danke! Dein Feedback wurde gesendet.",
        "sup_done": "✅ Nachricht an den Support gesendet.",
        "scores_title": (
            "🏆 *Punkte*\nTippe auf ein Emoji für die Gesamtpunktzahl:"
        ),
        "invite_text": (
            "💌 Einladungslink:\n\n{link}\n\n1 Pilzpunkt 🍄 pro"
            " Einladung!\nGesamt 🍄: {s}"
        ),
    },
    "it": {
        "back": "Indietro",
        "done": "Fatto",
        "undone": "Non fatto",
        "done_em": "✅ Fatto",
        "undone_em": "❌ Non fatto",
        "skip_word": "salta",
        "saved": "Salvato!",
        "canceled": "Annullato.",
        "no_data": "Nessuna voce ancora.",
        "task_min_warn": "⚠️ Aggiungi almeno 3 attività.",
        "task_prompt": (
            "Tocca un numero per aggiungere un'attività o un'attività salvata"
            " per lo stato:"
        ),
        "task_write": "✍️ Scrivi l'attività #{n}:",
        "task_status_q": "Scegli lo stato per l'attività #{n}:",
        "today_empty": "Aggiungi prima le tue attività.",
        "alpha_btn": "Alpha",
        "alpha_open": "🕯 *Revisione giornaliera*\nTocca Alpha per iniziare:",
        "alpha_title": "🕯 *Sezione Alpha*",
        "alpha_stars": "⭐ Stelle di oggi: {s}",
        "alpha_r1": "1a Revisione (24h dopo)",
        "alpha_r2": "2a Revisione (3 giorni dopo)",
        "alpha_r3": "3a Revisione (1 settimana dopo)",
        "alpha_r4": "4a Revisione (1 mese dopo)",
        "past_empty": "Nessuna revisione giornaliera 👀",
        "past_title": "📚 *Revisioni passate:*",
        "past_monthly": "📚 *Revisioni passate (Mensile):*",
        "wk_title": (
            "🏃 *Sport*\n\n«Un piccolo passo per l'uomo, un grande balzo per"
            " l'umanità»\n\nPunteggio 🎖️: {s}"
        ),
        "wk_face": "Yoga Facciale",
        "wk_body": "Attività Fisica",
        "wk_rep_face": "Report Yoga Facciale",
        "wk_rep_body": "Report Attività",
        "wk_point": "🎖️ +1 punto aggiunto!",
        "wk_total": "Punteggio 🎖️: {s}",
        "grat_new": "➕ Nuova Gratitudine",
        "grat_view": "📖 Vedi passate",
        "grat_title": (
            "🙏 *Gratitudine*\n«Qual è stata una piccola cosa bella oggi?»"
        ),
        "grat_min": "⚠️ Completa almeno 1 elemento.",
        "grat_write": "🤍 Scrivi la gratitudine #{n}:",
        "learn_new": "➕ Aggiungi apprendimento",
        "learn_view": "📚 Vedi apprendimenti",
        "learn_q": "💡 Cosa hai imparato di nuovo oggi?",
        "learn_cat": "Categoria (o salta):",
        "learn_tag": "Tag (o salta):",
        "learn_saved": "🌿 Salvato con successo.",
        "prio_new": "➕ Aggiungi priorità",
        "prio_view": "⭐ Vedi priorità",
        "prio_max": "🤍 Massimo 3 priorità per oggi.",
        "prio_write": "Scrivi la priorità #{n}:",
        "prio_saved": "⭐ Priorità salvata.",
        "prio_done": "✅ Priorità completata!",
        "journ_new": "✍️ Scrivi Diario",
        "journ_ans": "📋 Domande risposte",
        "journ_exp": "📄 Esporta TXT",
        "journ_title_q": "Titolo (o salta):",
        "journ_text_q": "Scrivi il tuo diario:",
        "journ_tag_q": "Tag (o salta):",
        "journ_saved": "📓 Voce del diario salvata.",
        "journ_no_ans": "Nessuna domanda risposta ancora.",
        "chal_start": "✨ Inizia Sfida 75 Giorni",
        "chal_new": "Nuova Sfida",
        "chal_quote": "Si contano i pulcini alla fine dell'autunno",
        "chal_score": "Punteggio 🐥: {s}",
        "chal_goal": "🎯 Qual è il tuo obiettivo per la sfida di 75 giorni?",
        "chal_topic": "📌 Argomento:",
        "chal_rem": (
            "⏰ Inserisci l'ora del promemoria (Nota: l'ora iraniana è +3:30"
            " UTC; il promemoria automatico è impostato alle 00:00 ora"
            " iraniana):"
        ),
        "chal_saved": (
            "🌿 Sfida salvata! Fine: {d}\nPromemoria ogni notte alle 00:00 ora"
            " iraniana."
        ),
        "chal_mid_q": "🌿 Ci sei riuscito oggi?",
        "chal_yes": "Sì ✅",
        "chal_no": "No ❌",
        "chal_yes_msg": "Sì ✅ +1 punto 🐥 aggiunto!",
        "chal_no_msg": "No ❌ Nessun problema, riprova domani!",
        "wipe_btn": "🗑 Elimina tutti i miei dati",
        "wipe_done": "🗑 Tutti i dati sono stati eliminati.",
        "fb_btn": "Invia Feedback",
        "fb_title": (
            "💬 *Feedback*\nTocca il pulsante qui sotto per inviare un"
            " feedback:"
        ),
        "fb_write": "✍️ Scrivi e invia il tuo feedback:",
        "fb_done": "✨ Feedback inviato. Grazie!",
        "sup_done": "✅ Messaggio inviato al supporto.",
        "scores_title": "🏆 *Punteggi*\nTocca un'emoji per vedere il totale:",
        "invite_text": (
            "💌 Link d'invito:\n\n{link}\n\n1 punto fungo 🍄 per"
            " invito!\nTotale 🍄: {s}"
        ),
    },
}

# ================= توابع کمکی تاریخ، زبان و دیتابیس =================
def get_today_str():
  now_ir = datetime.utcnow() + timedelta(hours=3, minutes=30)
  g_date = now_ir.strftime("%Y-%m-%d")
  j_date = jdatetime.date.fromgregorian(date=now_ir.date()).strftime("%Y/%m/%d")
  return g_date, j_date, f"📅 {g_date}\n🗓 {j_date}"

def get_user_lang(uid):
  conn = get_conn()
  c = conn.cursor()
  c.execute("SELECT lang FROM user_settings WHERE user_id=%s", (uid,))
  row = c.fetchone()
  conn.close()
  return row[0] if row and row[0] in MENUS else "fa"

def t(uid, key):
  return TEXTS[get_user_lang(uid)][key]

def is_user_banned(uid):
  conn = get_conn()
  c = conn.cursor()
  c.execute("SELECT banned FROM user_settings WHERE user_id=%s", (uid,))
  row = c.fetchone()
  conn.close()
  return bool(row and row[0] == 1)

def get_or_create_ref_code(uid):
  conn = get_conn()
  c = conn.cursor()
  c.execute("SELECT ref_code FROM user_settings WHERE user_id=%s", (uid,))
  row = c.fetchone()
  if row and row[0]:
    conn.close()
    return row[0]
  code = secrets.token_hex(4).upper()
  c.execute(
      "INSERT INTO user_settings (user_id, lang, banned, ref_code) VALUES (%s,"
      " 'fa', 0, %s) ON CONFLICT (user_id) DO UPDATE SET"
      " ref_code=EXCLUDED.ref_code",
      (uid, code),
  )
  conn.commit()
  conn.close()
  return code

def ensure_extra_tables():
  conn = get_conn()
  c = conn.cursor()
  c.execute(
      "CREATE TABLE IF NOT EXISTS user_settings (user_id BIGINT PRIMARY KEY,"
      " lang TEXT DEFAULT 'fa', banned INT DEFAULT 0, ref_code TEXT UNIQUE)"
  )
  c.execute(
      "ALTER TABLE user_settings ADD COLUMN IF NOT EXISTS banned INT DEFAULT 0"
  )
  c.execute(
      "ALTER TABLE user_settings ADD COLUMN IF NOT EXISTS ref_code TEXT UNIQUE"
  )
  c.execute(
      "CREATE TABLE IF NOT EXISTS referrals (referred_id BIGINT PRIMARY KEY,"
      " referrer_id BIGINT)"
  )
  c.execute(
      "CREATE TABLE IF NOT EXISTS feedbacks (id SERIAL PRIMARY KEY, user_id"
      " BIGINT, message TEXT, created_at TEXT)"
  )
  c.execute(
      "CREATE TABLE IF NOT EXISTS daily_tasks (id SERIAL PRIMARY KEY, user_id"
      " BIGINT, date TEXT, slot_num INT, content TEXT, status TEXT DEFAULT"
      " 'pending')"
  )
  c.execute(
      "CREATE TABLE IF NOT EXISTS daily_reviews (id SERIAL PRIMARY KEY, user_id"
      " BIGINT, date TEXT, r1 INT DEFAULT 0, r2 INT DEFAULT 0, r3 INT DEFAULT"
      " 0, r4 INT DEFAULT 0, stars INT DEFAULT 0, UNIQUE(user_id, date))"
  )
  c.execute(
      "CREATE TABLE IF NOT EXISTS gratitude_slots (id SERIAL PRIMARY KEY,"
      " user_id BIGINT, date TEXT, slot_num INT, content TEXT, UNIQUE(user_id,"
      " date, slot_num))"
  )
  c.execute(
      "CREATE TABLE IF NOT EXISTS journal_qa (id SERIAL PRIMARY KEY, user_id"
      " BIGINT, date_g TEXT, date_j TEXT, question TEXT, answer TEXT)"
  )
  c.execute(
      "CREATE TABLE IF NOT EXISTS challenge_logs (id SERIAL PRIMARY KEY,"
      " user_id BIGINT, date TEXT, success INT DEFAULT 0, UNIQUE(user_id,"
      " date))"
  )
  c.execute(
      "CREATE TABLE IF NOT EXISTS workout_logs (id SERIAL PRIMARY KEY, user_id"
      " BIGINT, date TEXT, workout_type TEXT, status INT DEFAULT 0,"
      " UNIQUE(user_id, date, workout_type))"
  )
  conn.commit()
  conn.close()

# دکمه باز کردن منوی رنگی (Telegram Mini App / WebApp)
WEBAPP_BTN = {
    "fa": "🎨 باز کردن منوی رنگی",
    "en": "🎨 Open Menu",
    "de": "🎨 Menü öffnen",
    "it": "🎨 Apri Menu",
}

def main_menu_keyboard(lang="fa"):
  url = f"{WEBAPP_URL}?lang={lang}"
  btn_text = WEBAPP_BTN.get(lang, WEBAPP_BTN["fa"])
  return ReplyKeyboardMarkup(
      [[KeyboardButton(btn_text, web_app=WebAppInfo(url=url))]],
      resize_keyboard=True,
  )

async def handle_webapp_data(
    update: Update, context: ContextTypes.DEFAULT_TYPE
):
  action = update.effective_message.web_app_data.data
  routes = {
      "add_task": add_task_menu,
      "today": today_plan_menu,
      "prio": priority_menu,
      "grat": gratitude_menu,
      "learn": learning_menu,
      "journ": journal_menu,
      "chal": challenge_menu,
      "rev": daily_review_menu,
      "past": past_reviews_menu,
      "workout": workout_menu,
      "support": support_menu,
  }
  handler = routes.get(action)
  if handler:
    await handler(update, context)

async def check_force_join(update: Update, context: ContextTypes.DEFAULT_TYPE):
  uid = update.effective_user.id
  if is_user_banned(uid):
    return False
  try:
    member = await context.bot.get_chat_member(CHANNEL_USERNAME, uid)
    if member.status in ("member", "administrator", "creator"):
      return True
  except Exception as e:
    logging.warning(f"Force join check error: {e}")
    return True

  m = MENUS[get_user_lang(uid)]
  kb = InlineKeyboardMarkup([
      [InlineKeyboardButton(m["join_btn"], url=CHANNEL_LINK)],
      [InlineKeyboardButton(m["check_btn"], callback_data="check_join")],
  ])
  if update.message:
    await update.message.reply_text(m["join_msg"], reply_markup=kb)
  return False

async def check_join_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
  await update.callback_query.answer()
  uid = update.callback_query.from_user.id
  lang = get_user_lang(uid)
  m = MENUS[lang]
  try:
    member = await context.bot.get_chat_member(CHANNEL_USERNAME, uid)
    if member.status in ("member", "administrator", "creator"):
      await update.callback_query.edit_message_text("✅")
      await update.callback_query.message.reply_text(
          m["welcome"], reply_markup=main_menu_keyboard(lang)
      )
      return
  except Exception:
    pass
  await update.callback_query.message.reply_text(m["join_msg"])

async def post_init(application: Application):
  public_commands = [
      BotCommand("start", "شروع / Start 🤍"),
      BotCommand("scores", "امتیازات / Scores 🍄⭐🎖️🐥"),
      BotCommand("feedback", "نظرات / Feedback 💬"),
      BotCommand("invite", "لینک دعوت / Invite 💌"),
      BotCommand("reports", "گزارشات / Reports 📊"),
      BotCommand("help", "راهنما / Help 📖"),
      BotCommand("rules", "قوانین / Rules 🔒"),
      BotCommand("settings", "تنظیمات / Settings ⚙️"),
  ]
  await application.bot.set_my_commands(public_commands)

  if ADMIN_ID:
    admin_commands = public_commands + [
        BotCommand("stats", "آمار ربات (مالک) 📈"),
    ]
    try:
      await application.bot.set_my_commands(
          admin_commands, scope=BotCommandScopeChat(chat_id=ADMIN_ID)
      )
    except Exception as e:
      logging.warning(f"Admin commands error: {e}")

# ================= شروع، زبان و دعوت =================
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
  uid = update.effective_user.id
  if is_user_banned(uid):
    return
  ensure_user(uid)

  if context.args:
    code = context.args[0].upper()
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT user_id FROM user_settings WHERE ref_code=%s", (code,))
    ref_row = c.fetchone()
    if ref_row and ref_row[0] != uid:
      referrer_id = ref_row[0]
      c.execute(
          "INSERT INTO referrals (referred_id, referrer_id) VALUES (%s, %s) ON"
          " CONFLICT (referred_id) DO NOTHING",
          (uid, referrer_id),
      )
      conn.commit()
    conn.close()

  kb = InlineKeyboardMarkup([
      [
          InlineKeyboardButton("فارسی 🇮🇷", callback_data="lang_fa"),
          InlineKeyboardButton("English 🇬🇧", callback_data="lang_en"),
      ],
      [
          InlineKeyboardButton("Deutsch 🇩🇪", callback_data="lang_de"),
          InlineKeyboardButton("Italiano 🇮🇹", callback_data="lang_it"),
      ],
  ])
  await update.message.reply_text(
      "🤍 لطفاً زبان خود را انتخاب کنید:\nPlease choose your language:\nBitte"
      " wählen Sie Ihre Sprache:\nScegli la tua lingua:",
      reply_markup=kb,
  )

async def set_language_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
  await update.callback_query.answer()
  lang = update.callback_query.data.split("_")[1]
  uid = update.callback_query.from_user.id
  conn = get_conn()
  c = conn.cursor()
  c.execute(
      "INSERT INTO user_settings (user_id, lang, banned) VALUES (%s, %s, 0) ON"
      " CONFLICT (user_id) DO UPDATE SET lang=EXCLUDED.lang",
      (uid, lang),
  )
  conn.commit()
  conn.close()
  await update.callback_query.message.reply_text(
      MENUS[lang]["welcome"], reply_markup=main_menu_keyboard(lang)
  )

async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
  text = (
      "📖 *راهنمای بخش‌های ربات*\n\n"
      "• *افزودن کار:* تا ۱۰ کاری را که می‌خواهی در طول روز انجام دهی، ثبت"
      " کن.\n\n"
      "• *برنامه روزانه:* فهرست کارهایی را که برای هر روز در نظر گرفته‌ای، به"
      " تو نشان می‌دهد.\n\n"
      "• *اولویت‌های مهم:* سه کار مهم روزت را مشخص کن تا در اولویت بالاتری از"
      " سایر کارها قرار بگیرند.\n\n"
      "• *شکرگزاری:* هر روز بابت سه چیزی که برایت ارزشمند است، شکرگزاری"
      " کن.\n\n"
      "• *چیزهایی که یاد گرفتم:* آموخته‌های روزانه‌ات را ثبت کن؛ حتی اگر کوچک"
      " باشند.\n\n"
      "• *ژورنال:* از میان ۳۰۰ پرسش متفاوت، هر روز به یکی پاسخ بده و افکارت را"
      " بنویس.\n\n"
      "• *چالش ۷۵روزه:* عادتی تازه را انتخاب کن و با انجام منظم آن در یک بازه"
      " زمانی مشخص، خودت را به چالش بکش.\n\n"
      "• *مرور روزانه:* آموخته‌هایت را مرور کن تا بهتر در حافظه بلندمدتت"
      " بمانند.\n\n"
      "• *مرور روزهای قبل:* گزارشی از مرورهای روزانه‌ات را ببین.\n\n"
      "• *ورزش:* فعالیت ورزشی‌ات را در روزهایی که انجام می‌دهی ثبت کن.\n\n"
      "• *پشتیبانی:* از طریق این بخش می‌توانی با ادمین ربات در ارتباط باشی."
      " لطفاً هنگام ارسال پیام، این نکات را رعایت کن:\n"
      "  ۱. با احترام پیام بده.\n"
      "  ۲. از ارسال پیام‌های پیاپی و اسپم خودداری کن.\n"
      "  ۳. از ارسال تبلیغات و لینک‌های مشکوک بپرهیز.\n"
      "  ۴. در صورت رعایت‌نکردن این موارد، دسترسی‌ات مسدود خواهد شد.\n\n"
      "• *تنظیمات:* از این بخش می‌توانی تمام داده‌هایی را که در ربات ثبت"
      " کرده‌ای، حذف کنی."
  )
  await update.message.reply_text(text, parse_mode="Markdown")

async def rules_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
  await update.message.reply_text(
      "🔒 Your data is stored securely in PostgreSQL. You can delete all your"
      " data anytime from Settings."
  )

async def invite_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
  uid = update.effective_user.id
  conn = get_conn()
  c = conn.cursor()
  c.execute("SELECT COUNT(*) FROM referrals WHERE referrer_id=%s", (uid,))
  mushrooms = c.fetchone()[0]
  conn.close()

  ref_code = get_or_create_ref_code(uid)
  bot_user = context.bot.username or BOT_USERNAME
  link = f"https://t.me/{bot_user}?start={ref_code}"

  await update.message.reply_text(
      t(uid, "invite_text").format(link=link, s=mushrooms),
      disable_web_page_preview=True,
  )

# ================= امتیازات =================
async def scores_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
  uid = update.effective_user.id
  kb = InlineKeyboardMarkup([
      [
          InlineKeyboardButton("🍄", callback_data="score_mush"),
          InlineKeyboardButton("⭐", callback_data="score_star"),
      ],
      [
          InlineKeyboardButton("🎖️", callback_data="score_medal"),
          InlineKeyboardButton("🐥", callback_data="score_chick"),
      ],
  ])
  await update.message.reply_text(
      t(uid, "scores_title"), parse_mode="Markdown", reply_markup=kb
  )

async def score_detail_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
  await update.callback_query.answer()
  kind = update.callback_query.data.split("_")[1]
  uid = update.callback_query.from_user.id
  conn = get_conn()
  c = conn.cursor()
  if kind == "mush":
    c.execute("SELECT COUNT(*) FROM referrals WHERE referrer_id=%s", (uid,))
    val, em = c.fetchone()[0], "🍄"
  elif kind == "star":
    c.execute(
        "SELECT COALESCE(SUM(stars), 0) FROM daily_reviews WHERE user_id=%s",
        (uid,),
    )
    val, em = c.fetchone()[0], "⭐"
  elif kind == "medal":
    c.execute(
        "SELECT COUNT(*) FROM workout_logs WHERE user_id=%s AND status=1",
        (uid,),
    )
    val, em = c.fetchone()[0], "🎖️"
  else:
    c.execute(
        "SELECT COUNT(*) FROM challenge_logs WHERE user_id=%s AND success=1",
        (uid,),
    )
    val, em = c.fetchone()[0], "🐥"
  conn.close()
  await update.callback_query.message.reply_text(f"{em} : {val}")

# ================= نظرات =================
async def feedback_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
  uid = update.effective_user.id
  kb = InlineKeyboardMarkup(
      [[InlineKeyboardButton(t(uid, "fb_btn"), callback_data="fb_add")]]
  )
  await update.message.reply_text(
      t(uid, "fb_title"), parse_mode="Markdown", reply_markup=kb
  )

async def fb_add_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
  await update.callback_query.answer()
  await update.callback_query.message.reply_text(
      t(update.callback_query.from_user.id, "fb_write")
  )
  return FEEDBACK_TEXT

async def fb_save_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
  uid = update.effective_user.id
  uname = (
      f"@{update.effective_user.username}"
      if update.effective_user.username
      else "—"
  )
  g_date, _, _ = get_today_str()
  conn = get_conn()
  c = conn.cursor()
  c.execute(
      "INSERT INTO feedbacks (user_id, message, created_at) VALUES (%s, %s,"
      " %s)",
      (uid, update.message.text, g_date),
  )
  conn.commit()
  conn.close()
  if ADMIN_ID:
    try:
      await context.bot.send_message(
          chat_id=ADMIN_ID,
          text=f"💬 Feedback\nID: `{uid}` | {uname}\n\n{update.message.text}",
          parse_mode="Markdown",
      )
    except Exception as e:
      logging.error(f"Feedback error: {e}")
  await update.message.reply_text(
      t(uid, "fb_done"), reply_markup=main_menu_keyboard(get_user_lang(uid))
  )
  return ConversationHandler.END

# ================= پشتیبانی و پنل ادمین =================
async def support_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
  if not await check_force_join(update, context):
    return ConversationHandler.END
  await update.message.reply_text(
      MENUS[get_user_lang(update.effective_user.id)]["support_msg"]
  )
  return SUPPORT_TEXT

async def support_save_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
  uid = update.effective_user.id
  uname = (
      f"@{update.effective_user.username}"
      if update.effective_user.username
      else "—"
  )
  if ADMIN_ID:
    kb = InlineKeyboardMarkup([[
        InlineKeyboardButton("پاسخ ✉️", callback_data=f"adm_reply_{uid}"),
        InlineKeyboardButton("مسدود 🚫", callback_data=f"adm_ban_{uid}"),
    ]])
    try:
      await context.bot.send_message(
          chat_id=ADMIN_ID,
          text=f"🎧 Support\nID: `{uid}` | {uname}\n\n{update.message.text}",
          parse_mode="Markdown",
          reply_markup=kb,
      )
    except Exception as e:
      logging.error(f"Support error: {e}")
  await update.message.reply_text(
      t(uid, "sup_done"), reply_markup=main_menu_keyboard(get_user_lang(uid))
  )
  return ConversationHandler.END

async def adm_reply_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
  await update.callback_query.answer()
  if update.callback_query.from_user.id != ADMIN_ID:
    return ConversationHandler.END
  context.user_data["reply_target"] = int(
      update.callback_query.data.split("_")[2]
  )
  await update.callback_query.message.reply_text(
      f"✉️ Reply to `{context.user_data['reply_target']}`:",
      parse_mode="Markdown",
  )
  return ADMIN_REPLY_TEXT

async def adm_send_reply(update: Update, context: ContextTypes.DEFAULT_TYPE):
  if update.effective_user.id != ADMIN_ID:
    return ConversationHandler.END
  target_uid = context.user_data.get("reply_target")
  if target_uid:
    try:
      await context.bot.send_message(
          chat_id=target_uid,
          text=f"📩 *Support:*\n\n{update.message.text}",
          parse_mode="Markdown",
      )
      await update.message.reply_text("✅ Sent.")
    except Exception as e:
      await update.message.reply_text(f"❌ {e}")
  return ConversationHandler.END

async def adm_ban_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
  await update.callback_query.answer()
  if update.callback_query.from_user.id != ADMIN_ID:
    return
  target_uid = int(update.callback_query.data.split("_")[2])
  conn = get_conn()
  c = conn.cursor()
  c.execute(
      "INSERT INTO user_settings (user_id, lang, banned) VALUES (%s, 'fa', 1)"
      " ON CONFLICT (user_id) DO UPDATE SET banned=1",
      (target_uid,),
  )
  conn.commit()
  conn.close()
  await update.callback_query.message.reply_text(
      f"🚫 `{target_uid}` banned.", parse_mode="Markdown"
  )

# ================= آمار (فقط مخصوص مالک ربات) =================
async def stats_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
  if not ADMIN_ID or update.effective_user.id != ADMIN_ID:
    return
  conn = get_conn()
  c = conn.cursor()
  tables = {
      "Users": "users",
      "Tasks": "daily_tasks",
      "Reviews": "daily_reviews",
      "Gratitude": "gratitude_items",
      "Learnings": "learnings",
      "Journal": "journal_entries",
      "Workouts": "workout_logs",
      "Challenges": "challenge_75",
      "Referrals": "referrals",
      "Feedbacks": "feedbacks",
  }
  lines = ["📈 *Stats*\n───────────"]
  for label, tbl in tables.items():
    try:
      c.execute(f"SELECT COUNT(*) FROM {tbl}")
      cnt = c.fetchone()[0]
    except Exception:
      cnt = 0
    lines.append(f"• {label}: {cnt}")
  conn.close()
  await update.message.reply_text("\n".join(lines), parse_mode="Markdown")

# ================= ورزش =================
def get_workout_score(uid):
  conn = get_conn()
  c = conn.cursor()
  c.execute(
      "SELECT COUNT(*) FROM workout_logs WHERE user_id=%s AND status=1", (uid,)
  )
  score = c.fetchone()[0]
  conn.close()
  return score

def get_workout_main(uid):
  score = get_workout_score(uid)
  kb = InlineKeyboardMarkup([
      [
          InlineKeyboardButton(t(uid, "wk_face"), callback_data="wk_open_face"),
          InlineKeyboardButton(t(uid, "wk_body"), callback_data="wk_open_body"),
      ],
      [
          InlineKeyboardButton(
              t(uid, "wk_rep_face"), callback_data="wk_rep_face"
          ),
          InlineKeyboardButton(
              t(uid, "wk_rep_body"), callback_data="wk_rep_body"
          ),
      ],
  ])
  return t(uid, "wk_title").format(s=score), kb

async def workout_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
  if not await check_force_join(update, context):
    return
  text, kb = get_workout_main(update.effective_user.id)
  await update.message.reply_text(
      text, parse_mode="Markdown", reply_markup=kb
  )

async def wk_back_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
  await update.callback_query.answer()
  text, kb = get_workout_main(update.callback_query.from_user.id)
  await update.callback_query.edit_message_text(
      text, parse_mode="Markdown", reply_markup=kb
  )

async def wk_open_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
  await update.callback_query.answer()
  wtype = update.callback_query.data.split("_")[2]
  uid = update.callback_query.from_user.id
  title = t(uid, "wk_face") if wtype == "face" else t(uid, "wk_body")
  g_date, _, date_header = get_today_str()
  conn = get_conn()
  c = conn.cursor()
  c.execute(
      "SELECT status FROM workout_logs WHERE user_id=%s AND date=%s AND"
      " workout_type=%s",
      (uid, g_date, wtype),
  )
  row = c.fetchone()
  conn.close()
  st = row[0] if row else 0
  kb = InlineKeyboardMarkup([
      [
          InlineKeyboardButton(
              f"{t(uid, 'done')} ✅" if st == 1 else t(uid, "done"),
              callback_data=f"wk_set_{wtype}_1",
          ),
          InlineKeyboardButton(
              f"{t(uid, 'undone')} ❌" if st == -1 else t(uid, "undone"),
              callback_data=f"wk_set_{wtype}_-1",
          ),
      ],
      [InlineKeyboardButton(t(uid, "back"), callback_data="wk_back")],
  ])
  await update.callback_query.edit_message_text(
      f"🏃 *{title}*\n{date_header}", parse_mode="Markdown", reply_markup=kb
  )

async def wk_set_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
  await update.callback_query.answer()
  parts = update.callback_query.data.split("_")
  wtype, val = parts[2], int(parts[3])
  uid = update.callback_query.from_user.id
  title = t(uid, "wk_face") if wtype == "face" else t(uid, "wk_body")
  g_date, _, date_header = get_today_str()
  conn = get_conn()
  c = conn.cursor()
  c.execute(
      "INSERT INTO workout_logs (user_id, date, workout_type, status) VALUES"
      " (%s, %s, %s, %s) ON CONFLICT (user_id, date, workout_type) DO UPDATE SET"
      " status=EXCLUDED.status",
      (uid, g_date, wtype, val),
  )
  conn.commit()
  conn.close()
  score = get_workout_score(uid)
  note = f"\n\n{t(uid, 'wk_point')}" if val == 1 else ""
  kb = InlineKeyboardMarkup([
      [
          InlineKeyboardButton(
              f"{t(uid, 'done')} ✅" if val == 1 else t(uid, "done"),
              callback_data=f"wk_set_{wtype}_1",
          ),
          InlineKeyboardButton(
              f"{t(uid, 'undone')} ❌" if val == -1 else t(uid, "undone"),
              callback_data=f"wk_set_{wtype}_-1",
          ),
      ],
      [InlineKeyboardButton(t(uid, "back"), callback_data="wk_back")],
  ])
  await update.callback_query.edit_message_text(
      f"🏃 *{title}*\n{date_header}{note}\n{t(uid, 'wk_total').format(s=score)}",
      parse_mode="Markdown",
      reply_markup=kb,
  )

async def wk_report_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
  await update.callback_query.answer()
  wtype = update.callback_query.data.split("_")[2]
  uid = update.callback_query.from_user.id
  title = t(uid, "wk_rep_face") if wtype == "face" else t(uid, "wk_rep_body")
  conn = get_conn()
  c = conn.cursor()
  c.execute(
      "SELECT date, status FROM workout_logs WHERE user_id=%s AND"
      " workout_type=%s ORDER BY date DESC LIMIT 30",
      (uid, wtype),
  )
  rows = c.fetchall()
  conn.close()
  kb = InlineKeyboardMarkup(
      [[InlineKeyboardButton(t(uid, "back"), callback_data="wk_back")]]
  )
  if not rows:
    await update.callback_query.edit_message_text(
        f"📋 *{title}*\n\n{t(uid, 'no_data')}",
        parse_mode="Markdown",
        reply_markup=kb,
    )
    return
  lines = [
      f"• {t(uid, 'done_em') if s == 1 else t(uid, 'undone_em')} ({d})"
      for d, s in rows
  ]
  await update.callback_query.edit_message_text(
      f"📋 *{title}*\n\n" + "\n".join(lines),
      parse_mode="Markdown",
      reply_markup=kb,
  )

# ================= افزودن کار =================
def build_tasks_keyboard(user_id, g_date):
  conn = get_conn()
  c = conn.cursor()
  c.execute(
      "SELECT slot_num, content, status FROM daily_tasks WHERE user_id=%s AND"
      " date=%s ORDER BY slot_num ASC",
      (user_id, g_date),
  )
  rows = {r[0]: (r[1], r[2]) for r in c.fetchall()}
  conn.close()
  kb = [
      [
          InlineKeyboardButton(
              f"{i}{'✅' if i in rows else ''}", callback_data=f"task_slot_{i}"
          )
          for i in range(1, 6)
      ],
      [
          InlineKeyboardButton(
              f"{i}{'✅' if i in rows else ''}", callback_data=f"task_slot_{i}"
          )
          for i in range(6, 11)
      ],
  ]
  for i in sorted(rows.keys()):
    cnt, st = rows[i]
    icon = "✅" if st == "done" else ("❌" if st == "undone" else "▫️")
    short = cnt if len(cnt) <= 22 else cnt[:22] + "..."
    kb.append(
        [InlineKeyboardButton(f"{icon} {i}. {short}", callback_data=f"task_opt_{i}")]
    )
  return InlineKeyboardMarkup(kb), len(rows)

async def add_task_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
  if not await check_force_join(update, context):
    return
  uid = update.effective_user.id
  g_date, _, date_header = get_today_str()
  kb, count = build_tasks_keyboard(uid, g_date)
  note = f"\n{t(uid, 'task_min_warn')}" if count < 3 else ""
  await update.message.reply_text(
      f"{MENUS[get_user_lang(uid)]['add_task']}\n{date_header}{note}\n\n{t(uid, 'task_prompt')}",
      reply_markup=kb,
  )

async def task_slot_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
  await update.callback_query.answer()
  uid = update.callback_query.from_user.id
  slot = int(update.callback_query.data.split("_")[2])
  context.user_data["task_slot"] = slot
  await update.callback_query.message.reply_text(
      t(uid, "task_write").format(n=slot)
  )
  return TASK_TEXT

async def task_save_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
  uid = update.effective_user.id
  slot = context.user_data.get("task_slot", 1)
  g_date, _, date_header = get_today_str()
  conn = get_conn()
  c = conn.cursor()
  c.execute(
      "DELETE FROM daily_tasks WHERE user_id=%s AND date=%s AND slot_num=%s",
      (uid, g_date, slot),
  )
  c.execute(
      "INSERT INTO daily_tasks (user_id, date, slot_num, content, status)"
      " VALUES (%s, %s, %s, %s, 'pending')",
      (uid, g_date, slot, update.message.text),
  )
  conn.commit()
  conn.close()
  kb, count = build_tasks_keyboard(uid, g_date)
  note = f"\n{t(uid, 'task_min_warn')}" if count < 3 else ""
  await update.message.reply_text(
      f"{t(uid, 'saved')}\n{date_header}{note}", reply_markup=kb
  )
  return ConversationHandler.END

async def task_opt_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
  await update.callback_query.answer()
  uid = update.callback_query.from_user.id
  slot = int(update.callback_query.data.split("_")[2])
  kb = InlineKeyboardMarkup([[
      InlineKeyboardButton(
          t(uid, "done_em"), callback_data=f"task_st_{slot}_done"
      ),
      InlineKeyboardButton(
          t(uid, "undone_em"), callback_data=f"task_st_{slot}_undone"
      ),
  ]])
  await update.callback_query.message.reply_text(
      t(uid, "task_status_q").format(n=slot), reply_markup=kb
  )

async def task_status_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
  await update.callback_query.answer()
  parts = update.callback_query.data.split("_")
  slot, new_status = int(parts[2]), parts[3]
  uid = update.callback_query.from_user.id
  g_date, _, _ = get_today_str()
  conn = get_conn()
  c = conn.cursor()
  c.execute(
      "UPDATE daily_tasks SET status=%s WHERE user_id=%s AND date=%s AND"
      " slot_num=%s",
      (new_status, uid, g_date, slot),
  )
  conn.commit()
  conn.close()
  await update.callback_query.edit_message_text(
      t(uid, "done_em") if new_status == "done" else t(uid, "undone_em")
  )

# ================= برنامه امروز =================
async def today_plan_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
  if not await check_force_join(update, context):
    return
  uid = update.effective_user.id
  g_date, _, date_header = get_today_str()
  conn = get_conn()
  c = conn.cursor()
  c.execute(
      "SELECT slot_num, content, status FROM daily_tasks WHERE user_id=%s AND"
      " date=%s ORDER BY slot_num ASC",
      (uid, g_date),
  )
  rows = c.fetchall()
  conn.close()
  if not rows:
    await update.message.reply_text(
        f"{MENUS[get_user_lang(uid)]['today']}\n{date_header}\n\n{t(uid, 'today_empty')}"
    )
    return
  lines = [
      f"{s}. {'✅' if st=='done' else ('❌' if st=='undone' else '▫️')} {cnt}"
      for s, cnt, st in rows
  ]
  await update.message.reply_text(
      f"{MENUS[get_user_lang(uid)]['today']}\n{date_header}\n──────────\n"
      + "\n".join(lines)
  )

# ================= مرور روزانه (آلفا) =================
async def daily_review_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
  if not await check_force_join(update, context):
    return
  uid = update.effective_user.id
  kb = InlineKeyboardMarkup(
      [[InlineKeyboardButton(t(uid, "alpha_btn"), callback_data="alpha_open")]]
  )
  await update.message.reply_text(
      t(uid, "alpha_open"), parse_mode="Markdown", reply_markup=kb
  )

def get_alpha_keyboard(uid, g_date):
  conn = get_conn()
  c = conn.cursor()
  c.execute(
      "SELECT r1, r2, r3, r4, stars FROM daily_reviews WHERE user_id=%s AND"
      " date=%s",
      (uid, g_date),
  )
  row = c.fetchone()
  conn.close()
  r1, r2, r3, r4, stars = row if row else (0, 0, 0, 0, 0)
  mark = lambda v: "✅" if v == 1 else ("❌" if v == -1 else "")
  kb = [
      [
          InlineKeyboardButton(
              f"{t(uid, 'alpha_r1')} {mark(r1)}", callback_data="alpha_rev_1"
          )
      ],
      [
          InlineKeyboardButton(
              f"{t(uid, 'alpha_r2')} {mark(r2)}", callback_data="alpha_rev_2"
          )
      ],
      [
          InlineKeyboardButton(
              f"{t(uid, 'alpha_r3')} {mark(r3)}", callback_data="alpha_rev_3"
          )
      ],
      [
          InlineKeyboardButton(
              f"{t(uid, 'alpha_r4')} {mark(r4)}", callback_data="alpha_rev_4"
          )
      ],
  ]
  return InlineKeyboardMarkup(kb), stars

async def alpha_open_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
  await update.callback_query.answer()
  uid = update.callback_query.from_user.id
  g_date, _, date_header = get_today_str()
  kb, stars = get_alpha_keyboard(uid, g_date)
  await update.callback_query.message.reply_text(
      f"{t(uid, 'alpha_title')}\n{date_header}\n\n{t(uid, 'alpha_stars').format(s=stars)}",
      parse_mode="Markdown",
      reply_markup=kb,
  )

async def alpha_rev_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
  await update.callback_query.answer()
  uid = update.callback_query.from_user.id
  num = int(update.callback_query.data.split("_")[2])
  kb = InlineKeyboardMarkup([[
      InlineKeyboardButton(
          t(uid, "done_em"), callback_data=f"alpha_set_{num}_1"
      ),
      InlineKeyboardButton(
          t(uid, "undone_em"), callback_data=f"alpha_set_{num}_-1"
      ),
  ]])
  await update.callback_query.message.reply_text(f"#{num}", reply_markup=kb)

async def alpha_set_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
  await update.callback_query.answer()
  parts = update.callback_query.data.split("_")
  num, val = int(parts[2]), int(parts[3])
  uid = update.callback_query.from_user.id
  g_date, _, date_header = get_today_str()
  conn = get_conn()
  c = conn.cursor()
  c.execute(
      "INSERT INTO daily_reviews (user_id, date, r1, r2, r3, r4, stars) VALUES"
      " (%s, %s, 0, 0, 0, 0, 0) ON CONFLICT (user_id, date) DO NOTHING",
      (uid, g_date),
  )
  c.execute(
      f"UPDATE daily_reviews SET r{num}=%s WHERE user_id=%s AND date=%s",
      (val, uid, g_date),
  )
  c.execute(
      "SELECT r1, r2, r3, r4 FROM daily_reviews WHERE user_id=%s AND date=%s",
      (uid, g_date),
  )
  stars = sum(1 for x in c.fetchone() if x == 1)
  c.execute(
      "UPDATE daily_reviews SET stars=%s WHERE user_id=%s AND date=%s",
      (stars, uid, g_date),
  )
  conn.commit()
  conn.close()
  kb, _ = get_alpha_keyboard(uid, g_date)
  await update.callback_query.edit_message_text(
      f"{t(uid, 'saved')}\n{date_header}\n{t(uid, 'alpha_stars').format(s=stars)}",
      reply_markup=kb,
  )

# ================= مرور روزهای قبل =================
async def past_reviews_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
  if not await check_force_join(update, context):
    return
  uid = update.effective_user.id
  conn = get_conn()
  c = conn.cursor()
  c.execute(
      "SELECT date, stars FROM daily_reviews WHERE user_id=%s ORDER BY date"
      " DESC",
      (uid,),
  )
  rows = c.fetchall()
  conn.close()
  if not rows:
    await update.message.reply_text(t(uid, "past_empty"))
    return
  if len(rows) > 10:
    months = sorted(list({r[0][:7] for r in rows}), reverse=True)
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton(f"📆 {m}", callback_data=f"past_month_{m}")]
        for m in months
    ])
    await update.message.reply_text(
        t(uid, "past_monthly"), parse_mode="Markdown", reply_markup=kb
    )
  else:
    kb = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                f"📅 {r[0]} — ⭐ {r[1]}", callback_data=f"past_day_{r[0]}"
            )
        ]
        for r in rows
    ])
    await update.message.reply_text(
        t(uid, "past_title"), parse_mode="Markdown", reply_markup=kb
    )

async def past_month_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
  await update.callback_query.answer()
  month = update.callback_query.data.replace("past_month_", "")
  uid = update.callback_query.from_user.id
  conn = get_conn()
  c = conn.cursor()
  c.execute(
      "SELECT date, stars FROM daily_reviews WHERE user_id=%s AND date LIKE %s"
      " ORDER BY date DESC",
      (uid, f"{month}%"),
  )
  rows = c.fetchall()
  conn.close()
  if not rows:
    await update.callback_query.message.reply_text(t(uid, "past_empty"))
    return
  kb = InlineKeyboardMarkup([
      [
          InlineKeyboardButton(
              f"📅 {r[0]} — ⭐ {r[1]}", callback_data=f"past_day_{r[0]}"
          )
      ]
      for r in rows
  ])
  await update.callback_query.message.reply_text(
      f"📆 {month}", reply_markup=kb
  )

async def past_day_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
  await update.callback_query.answer()
  day = update.callback_query.data.replace("past_day_", "")
  uid = update.callback_query.from_user.id
  conn = get_conn()
  c = conn.cursor()
  c.execute(
      "SELECT r1, r2, r3, r4, stars FROM daily_reviews WHERE user_id=%s AND"
      " date=%s",
      (uid, day),
  )
  row = c.fetchone()
  conn.close()
  if not row:
    await update.callback_query.message.reply_text(t(uid, "past_empty"))
    return
  r1, r2, r3, r4, stars = row
  st = lambda x: "✅" if x == 1 else ("❌" if x == -1 else "▫️")
  await update.callback_query.message.reply_text(
      f"📅 {day}\n1: {st(r1)} | 2: {st(r2)} | 3: {st(r3)} | 4: {st(r4)}\n⭐"
      f" {stars}"
  )

# ================= گزارشات =================
async def reports_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
  kb = InlineKeyboardMarkup([
      [
          InlineKeyboardButton("📊 1d", callback_data="rep_daily"),
          InlineKeyboardButton("📅 7d", callback_data="rep_weekly"),
      ],
      [
          InlineKeyboardButton("📆 30d", callback_data="rep_monthly"),
          InlineKeyboardButton("🗓 365d", callback_data="rep_yearly"),
      ],
  ])
  await update.message.reply_text("📊 Reports:", reply_markup=kb)

async def reports_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
  query = update.callback_query
  await query.answer()
  uid = query.from_user.id
  period = query.data.replace("rep_", "")
  days = {"daily": 0, "weekly": 7, "monthly": 30, "yearly": 365}[period]
  start_date = (datetime.now().date() - timedelta(days=days)).strftime(
      "%Y-%m-%d"
  )
  conn = get_conn()
  c = conn.cursor()
  c.execute(
      "SELECT COUNT(*) FROM gratitude_items WHERE user_id=%s AND date>=%s",
      (uid, start_date),
  )
  g_cnt = c.fetchone()[0]
  c.execute(
      "SELECT COUNT(*) FROM learnings WHERE user_id=%s AND date>=%s",
      (uid, start_date),
  )
  l_cnt = c.fetchone()[0]
  c.execute(
      "SELECT COUNT(*) FROM journal_entries WHERE user_id=%s AND date>=%s",
      (uid, start_date),
  )
  j_cnt = c.fetchone()[0]
  c.execute(
      "SELECT COUNT(*) FROM priorities WHERE user_id=%s AND date>=%s AND"
      " status='done'",
      (uid, start_date),
  )
  p_cnt = c.fetchone()[0]
  conn.close()
  await query.edit_message_text(
      f"📊 ({period})\n🙏 {g_cnt} | 💡 {l_cnt} | 📓 {j_cnt} | ⭐ {p_cnt}"
  )

# ================= شکرگزاری =================
def get_grat_slots_kb(uid, g_date):
  conn = get_conn()
  c = conn.cursor()
  c.execute(
      "SELECT slot_num FROM gratitude_slots WHERE user_id=%s AND date=%s",
      (uid, g_date),
  )
  done = {r[0] for r in c.fetchall()}
  conn.close()
  return (
      InlineKeyboardMarkup([[
          InlineKeyboardButton(
              f"{i}{' ✅' if i in done else ''}", callback_data=f"grat_slot_{i}"
          )
          for i in (1, 2, 3)
      ]]),
      len(done),
  )

async def gratitude_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
  if not await check_force_join(update, context):
    return
  uid = update.effective_user.id
  kb = InlineKeyboardMarkup([
      [InlineKeyboardButton(t(uid, "grat_new"), callback_data="grat_add")],
      [InlineKeyboardButton(t(uid, "grat_view"), callback_data="grat_view")],
  ])
  await update.message.reply_text(
      t(uid, "grat_title"), parse_mode="Markdown", reply_markup=kb
  )

async def grat_add_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
  await update.callback_query.answer()
  uid = update.callback_query.from_user.id
  g_date, _, date_header = get_today_str()
  kb, count = get_grat_slots_kb(uid, g_date)
  note = f"\n{t(uid, 'grat_min')}" if count < 1 else ""
  await update.callback_query.message.reply_text(
      f"{date_header}{note}", reply_markup=kb
  )

async def grat_slot_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
  await update.callback_query.answer()
  uid = update.callback_query.from_user.id
  slot = int(update.callback_query.data.split("_")[2])
  context.user_data["grat_slot"] = slot
  await update.callback_query.message.reply_text(
      t(uid, "grat_write").format(n=slot)
  )
  return GRAT_TEXT

async def grat_save_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
  uid = update.effective_user.id
  slot = context.user_data.get("grat_slot", 1)
  g_date, _, date_header = get_today_str()
  conn = get_conn()
  c = conn.cursor()
  c.execute(
      "INSERT INTO gratitude_slots (user_id, date, slot_num, content) VALUES"
      " (%s, %s, %s, %s) ON CONFLICT (user_id, date, slot_num) DO UPDATE SET"
      " content=EXCLUDED.content",
      (uid, g_date, slot, update.message.text),
  )
  c.execute(
      "INSERT INTO gratitude_items (user_id, date, content, note, created_at)"
      " VALUES (%s, %s, %s, %s, %s)",
      (uid, g_date, update.message.text, f"#{slot}", datetime.now().strftime("%H:%M")),
  )
  conn.commit()
  conn.close()
  kb, _ = get_grat_slots_kb(uid, g_date)
  await update.message.reply_text(
      f"{t(uid, 'saved')}\n{date_header}", reply_markup=kb
  )
  return ConversationHandler.END

async def grat_view(update: Update, context: ContextTypes.DEFAULT_TYPE):
  await update.callback_query.answer()
  uid = update.callback_query.from_user.id
  conn = get_conn()
  c = conn.cursor()
  c.execute(
      "SELECT date, content FROM gratitude_items WHERE user_id=%s ORDER BY id"
      " DESC LIMIT 10",
      (uid,),
  )
  rows = c.fetchall()
  conn.close()
  if not rows:
    await update.callback_query.message.reply_text(t(uid, "no_data"))
    return
  await update.callback_query.message.reply_text(
      "\n".join([f"• *{r[0]}:* {r[1]}" for r in rows]), parse_mode="Markdown"
  )

# ================= یادگیری‌ها =================
async def learning_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
  if not await check_force_join(update, context):
    return
  uid = update.effective_user.id
  kb = InlineKeyboardMarkup([
      [InlineKeyboardButton(t(uid, "learn_new"), callback_data="learn_add")],
      [InlineKeyboardButton(t(uid, "learn_view"), callback_data="learn_view")],
  ])
  await update.message.reply_text(
      MENUS[get_user_lang(uid)]["learn"], reply_markup=kb
  )

async def learn_add_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
  await update.callback_query.answer()
  uid = update.callback_query.from_user.id
  _, _, date_header = get_today_str()
  await update.callback_query.message.reply_text(
      f"{t(uid, 'learn_q')}\n{date_header}"
  )
  return LEARN_TEXT

async def learn_get_cat(update: Update, context: ContextTypes.DEFAULT_TYPE):
  context.user_data["learn_text"] = update.message.text
  await update.message.reply_text(t(update.effective_user.id, "learn_cat"))
  return LEARN_CAT

async def learn_get_tag(update: Update, context: ContextTypes.DEFAULT_TYPE):
  uid = update.effective_user.id
  context.user_data["learn_cat"] = (
      "" if update.message.text == t(uid, "skip_word") else update.message.text
  )
  await update.message.reply_text(t(uid, "learn_tag"))
  return LEARN_TAG

async def learn_save_all(update: Update, context: ContextTypes.DEFAULT_TYPE):
  uid = update.effective_user.id
  tags = (
      "" if update.message.text == t(uid, "skip_word") else update.message.text
  )
  g_date, j_date, _ = get_today_str()
  conn = get_conn()
  c = conn.cursor()
  c.execute(
      "INSERT INTO learnings (user_id, date, content, category, tags,"
      " created_at) VALUES (%s, %s, %s, %s, %s, %s)",
      (
          uid,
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
      f"{t(uid, 'learn_saved')} ({g_date} | {j_date})",
      reply_markup=main_menu_keyboard(get_user_lang(uid)),
  )
  return ConversationHandler.END

async def learn_view(update: Update, context: ContextTypes.DEFAULT_TYPE):
  await update.callback_query.answer()
  uid = update.callback_query.from_user.id
  conn = get_conn()
  c = conn.cursor()
  c.execute(
      "SELECT date, content FROM learnings WHERE user_id=%s ORDER BY id DESC"
      " LIMIT 15",
      (uid,),
  )
  rows = c.fetchall()
  conn.close()
  if not rows:
    await update.callback_query.message.reply_text(t(uid, "no_data"))
    return
  await update.callback_query.message.reply_text(
      "\n".join([f"• {r[1]} ({r[0]})" for r in rows])
  )

# ================= اولویت‌های امروز =================
async def priority_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
  if not await check_force_join(update, context):
    return
  uid = update.effective_user.id
  kb = InlineKeyboardMarkup([
      [InlineKeyboardButton(t(uid, "prio_new"), callback_data="prio_add")],
      [InlineKeyboardButton(t(uid, "prio_view"), callback_data="prio_view")],
  ])
  await update.message.reply_text(
      MENUS[get_user_lang(uid)]["prio"], reply_markup=kb
  )

async def prio_add_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
  await update.callback_query.answer()
  uid = update.callback_query.from_user.id
  g_date, _, _ = get_today_str()
  conn = get_conn()
  c = conn.cursor()
  c.execute(
      "SELECT COUNT(*) FROM priorities WHERE user_id=%s AND date=%s",
      (uid, g_date),
  )
  count = c.fetchone()[0]
  conn.close()
  if count >= 3:
    await update.callback_query.message.reply_text(t(uid, "prio_max"))
    return ConversationHandler.END
  await update.callback_query.message.reply_text(
      t(uid, "prio_write").format(n=count + 1)
  )
  return PRIO_TITLE

async def prio_save_title(update: Update, context: ContextTypes.DEFAULT_TYPE):
  uid = update.effective_user.id
  g_date, _, _ = get_today_str()
  conn = get_conn()
  c = conn.cursor()
  c.execute(
      "INSERT INTO priorities (user_id, date, title, priority_order) VALUES"
      " (%s, %s, %s, %s)",
      (uid, g_date, update.message.text, 1),
  )
  conn.commit()
  conn.close()
  await update.message.reply_text(
      t(uid, "prio_saved"), reply_markup=main_menu_keyboard(get_user_lang(uid))
  )
  return ConversationHandler.END

async def prio_view(update: Update, context: ContextTypes.DEFAULT_TYPE):
  await update.callback_query.answer()
  uid = update.callback_query.from_user.id
  g_date, _, _ = get_today_str()
  conn = get_conn()
  c = conn.cursor()
  c.execute(
      "SELECT id, title, status FROM priorities WHERE user_id=%s AND date=%s",
      (uid, g_date),
  )
  rows = c.fetchall()
  conn.close()
  if not rows:
    await update.callback_query.message.reply_text(t(uid, "no_data"))
    return
  kb = InlineKeyboardMarkup([
      [
          InlineKeyboardButton(
              f"{'✅' if r[2]=='done' else '▫️'} {r[1]}",
              callback_data=f"prio_toggle_{r[0]}",
          )
      ]
      for r in rows
  ])
  await update.callback_query.message.reply_text(
      MENUS[get_user_lang(uid)]["prio"], reply_markup=kb
  )

async def prio_toggle(update: Update, context: ContextTypes.DEFAULT_TYPE):
  await update.callback_query.answer()
  pid = int(update.callback_query.data.split("_")[2])
  conn = get_conn()
  c = conn.cursor()
  c.execute("UPDATE priorities SET status='done' WHERE id=%s", (pid,))
  conn.commit()
  conn.close()
  await update.callback_query.edit_message_text(
      t(update.callback_query.from_user.id, "prio_done")
  )

# ================= ژورنال =================
async def journal_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
  if not await check_force_join(update, context):
    return
  uid = update.effective_user.id
  lang = get_user_lang(uid)
  questions = JOURNAL_QUESTIONS_BY_LANG.get(lang, JOURNAL_QUESTIONS)
  conn = get_conn()
  c = conn.cursor()
  c.execute("SELECT journal_q_index FROM users WHERE user_id=%s", (uid,))
  row = c.fetchone()
  idx = row[0] if row else 0
  conn.close()
  q_idx = idx % len(questions)
  context.user_data["current_j_q"] = questions[q_idx]
  kb = InlineKeyboardMarkup([
      [InlineKeyboardButton(t(uid, "journ_new"), callback_data="journ_add")],
      [
          InlineKeyboardButton(
              t(uid, "journ_ans"), callback_data="journ_answered"
          )
      ],
      [InlineKeyboardButton(t(uid, "journ_exp"), callback_data="journ_export")],
  ])
  await update.message.reply_text(
      f"📓 #{q_idx + 1}\n\n_{questions[q_idx]}_",
      parse_mode="Markdown",
      reply_markup=kb,
  )

async def journ_add_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
  await update.callback_query.answer()
  uid = update.callback_query.from_user.id
  _, _, date_header = get_today_str()
  await update.callback_query.message.reply_text(
      f"{date_header}\n{t(uid, 'journ_title_q')}"
  )
  return JOURN_TITLE

async def journ_get_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
  uid = update.effective_user.id
  context.user_data["j_title"] = (
      "" if update.message.text == t(uid, "skip_word") else update.message.text
  )
  await update.message.reply_text(t(uid, "journ_text_q"))
  return JOURN_TEXT

async def journ_get_tag(update: Update, context: ContextTypes.DEFAULT_TYPE):
  context.user_data["j_text"] = update.message.text
  await update.message.reply_text(t(update.effective_user.id, "journ_tag_q"))
  return JOURN_TAG

async def journ_save_all(update: Update, context: ContextTypes.DEFAULT_TYPE):
  uid = update.effective_user.id
  lang = get_user_lang(uid)
  questions = JOURNAL_QUESTIONS_BY_LANG.get(lang, JOURNAL_QUESTIONS)
  tag = (
      "" if update.message.text == t(uid, "skip_word") else update.message.text
  )
  g_date, j_date, date_header = get_today_str()
  q_text = context.user_data.get("current_j_q", questions[0])
  a_text = context.user_data["j_text"]
  conn = get_conn()
  c = conn.cursor()
  c.execute(
      "INSERT INTO journal_entries (user_id, date, title, content, tags,"
      " created_at) VALUES (%s, %s, %s, %s, %s, %s)",
      (
          uid,
          g_date,
          context.user_data["j_title"],
          a_text,
          tag,
          datetime.now().strftime("%H:%M"),
      ),
  )
  c.execute(
      "INSERT INTO journal_qa (user_id, date_g, date_j, question, answer)"
      " VALUES (%s, %s, %s, %s, %s)",
      (uid, g_date, j_date, q_text, a_text),
  )
  c.execute(
      "UPDATE users SET journal_q_index = journal_q_index + 1 WHERE user_id=%s",
      (uid,),
  )
  conn.commit()
  conn.close()
  await update.message.reply_text(
      f"{t(uid, 'journ_saved')}\n\n{date_header}\n{a_text}",
      reply_markup=main_menu_keyboard(lang),
  )
  return ConversationHandler.END

async def journ_answered_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
  await update.callback_query.answer()
  uid = update.callback_query.from_user.id
  conn = get_conn()
  c = conn.cursor()
  c.execute(
      "SELECT date_g, date_j, question, answer FROM journal_qa WHERE user_id=%s"
      " ORDER BY id DESC LIMIT 10",
      (uid,),
  )
  rows = c.fetchall()
  conn.close()
  if not rows:
    await update.callback_query.message.reply_text(t(uid, "journ_no_ans"))
    return
  await update.callback_query.message.reply_text(
      "\n\n".join(
          [
              f"📅 {dg} | {dj}\n❓ {q}\n✍️ {a}\n" + "─" * 20
              for dg, dj, q, a in rows
          ]
      )
  )

async def journ_export(update: Update, context: ContextTypes.DEFAULT_TYPE):
  await update.callback_query.answer()
  uid = update.callback_query.from_user.id
  conn = get_conn()
  c = conn.cursor()
  c.execute(
      "SELECT date, title, content, tags FROM journal_entries WHERE user_id=%s"
      " ORDER BY id ASC",
      (uid,),
  )
  rows = c.fetchall()
  conn.close()
  if not rows:
    await update.callback_query.message.reply_text(t(uid, "no_data"))
    return
  output = io.StringIO()
  for r in rows:
    output.write(
        f"Date: {r[0]}\nTitle: {r[1]} | Tag: {r[3]}\n{r[2]}\n" + "-" * 40 + "\n"
    )
  output.seek(0)
  await update.callback_query.message.reply_document(
      document=io.BytesIO(output.read().encode("utf-8")),
      filename="my_journal.txt",
  )

# ================= چالش ۷۵ روزه (ساعت دقیق 00:00 به وقت ایران = 20:30 UTC) =================
async def challenge_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
  if not await check_force_join(update, context):
    return
  uid = update.effective_user.id
  conn = get_conn()
  c = conn.cursor()
  c.execute(
      "SELECT goal, topic, start_date, end_date, reminder_time FROM"
      " challenge_75 WHERE user_id=%s AND active=1",
      (uid,),
  )
  row = c.fetchone()
  c.execute(
      "SELECT COUNT(*) FROM challenge_logs WHERE user_id=%s AND success=1",
      (uid,),
  )
  chicks = c.fetchone()[0]
  conn.close()
  if row:
    text = (
        f"🌿 *75*\n🎯 {row[0]}\n📌 {row[1]}\n📅 {row[2]} → {row[3]}\n⏰"
        f" {row[4]}\n\n{t(uid, 'chal_quote')}\n{t(uid, 'chal_score').format(s=chicks)}"
    )
    kb = InlineKeyboardMarkup(
        [[InlineKeyboardButton(t(uid, "chal_new"), callback_data="chal_start")]]
    )
  else:
    text = f"{t(uid, 'chal_quote')}\n{t(uid, 'chal_score').format(s=chicks)}"
    kb = InlineKeyboardMarkup([[
        InlineKeyboardButton(t(uid, "chal_start"), callback_data="chal_start")
    ]])
  await update.message.reply_text(
      text, parse_mode="Markdown", reply_markup=kb
  )

async def chal_start_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
  await update.callback_query.answer()
  await update.callback_query.message.reply_text(
      t(update.callback_query.from_user.id, "chal_goal")
  )
  return CHAL_GOAL

async def chal_get_topic(update: Update, context: ContextTypes.DEFAULT_TYPE):
  context.user_data["c_goal"] = update.message.text
  await update.message.reply_text(t(update.effective_user.id, "chal_topic"))
  return CHAL_TOPIC

async def chal_get_rem(update: Update, context: ContextTypes.DEFAULT_TYPE):
  context.user_data["c_topic"] = update.message.text
  await update.message.reply_text(t(update.effective_user.id, "chal_rem"))
  return CHAL_REMINDER

async def chal_save_all(update: Update, context: ContextTypes.DEFAULT_TYPE):
  uid = update.effective_user.id
  start_d = (datetime.utcnow() + timedelta(hours=3, minutes=30)).date()
  end_d = start_d + timedelta(days=75)
  conn = get_conn()
  c = conn.cursor()
  c.execute("UPDATE challenge_75 SET active=0 WHERE user_id=%s", (uid,))
  c.execute(
      "INSERT INTO challenge_75 (user_id, goal, topic, start_date, end_date,"
      " reminder_time) VALUES (%s, %s, %s, %s, %s, %s)",
      (
          uid,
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
      t(uid, "chal_saved").format(d=end_d),
      reply_markup=main_menu_keyboard(get_user_lang(uid)),
  )
  return ConversationHandler.END

async def send_midnight_challenge(context: ContextTypes.DEFAULT_TYPE):
  today_str = (datetime.utcnow() + timedelta(hours=3, minutes=30)).strftime(
      "%Y-%m-%d"
  )
  conn = get_conn()
  c = conn.cursor()
  c.execute(
      "SELECT DISTINCT user_id FROM challenge_75 WHERE active=1 AND"
      " end_date >= %s",
      (today_str,),
  )
  users = [r[0] for r in c.fetchall()]
  conn.close()
  for uid in users:
    kb = InlineKeyboardMarkup([[
        InlineKeyboardButton(
            t(uid, "chal_yes"), callback_data=f"chal_day_{today_str}_1"
        ),
        InlineKeyboardButton(
            t(uid, "chal_no"), callback_data=f"chal_day_{today_str}_0"
        ),
    ]])
    try:
      await context.bot.send_message(
          chat_id=uid, text=t(uid, "chal_mid_q"), reply_markup=kb
      )
    except Exception as e:
      logging.error(f"Midnight msg error {uid}: {e}")

async def chal_day_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
  await update.callback_query.answer()
  parts = update.callback_query.data.split("_")
  day_str, success = parts[2], int(parts[3])
  uid = update.callback_query.from_user.id
  conn = get_conn()
  c = conn.cursor()
  c.execute(
      "INSERT INTO challenge_logs (user_id, date, success) VALUES (%s, %s, %s)"
      " ON CONFLICT (user_id, date) DO UPDATE SET success=EXCLUDED.success",
      (uid, day_str, success),
  )
  c.execute(
      "SELECT COUNT(*) FROM challenge_logs WHERE user_id=%s AND success=1",
      (uid,),
  )
  chicks = c.fetchone()[0]
  conn.commit()
  conn.close()
  msg = t(uid, "chal_yes_msg") if success == 1 else t(uid, "chal_no_msg")
  await update.callback_query.edit_message_text(
      f"{msg}\n\n{t(uid, 'chal_quote')}\n{t(uid, 'chal_score').format(s=chicks)}"
  )

# ================= تنظیمات =================
async def settings_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
  if not await check_force_join(update, context):
    return
  uid = update.effective_user.id
  kb = InlineKeyboardMarkup(
      [[InlineKeyboardButton(t(uid, "wipe_btn"), callback_data="wipe_all")]]
  )
  await update.message.reply_text(
      MENUS[get_user_lang(uid)]["settings"], reply_markup=kb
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
  await update.callback_query.edit_message_text(t(uid, "wipe_done"))

async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
  uid = update.effective_user.id
  await update.message.reply_text(
      t(uid, "canceled"), reply_markup=main_menu_keyboard(get_user_lang(uid))
  )
  return ConversationHandler.END

# ================= روتر دکمه‌های منو (پشتیبان) =================
async def handle_menu_buttons(
    update: Update, context: ContextTypes.DEFAULT_TYPE
):
  if not await check_force_join(update, context):
    return
  text = update.message.text
  for key, handler in [
      ("add_task", add_task_menu),
      ("today", today_plan_menu),
      ("prio", priority_menu),
      ("grat", gratitude_menu),
      ("learn", learning_menu),
      ("journ", journal_menu),
      ("chal", challenge_menu),
      ("rev", daily_review_menu),
      ("past", past_reviews_menu),
      ("workout", workout_menu),
      ("settings", settings_menu),
  ]:
    if text in {MENUS[l][key] for l in MENUS}:
      await handler(update, context)
      return

def regex_for_key(key):
  return (
      "^(" + "|".join([MENUS[l][key] for l in MENUS]).replace("➕", "\\➕") + ")$"
  )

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
  HTTPServer(("0.0.0.0", port), HealthCheckHandler).serve_forever()

def main():
  threading.Thread(target=run_health_server, daemon=True).start()
  init_db()
  ensure_extra_tables()

  app = Application.builder().token(TOKEN).post_init(post_init).build()
  # 20:30 UTC == 00:00 بامداد به وقت ایران (UTC+3:30)
  if app.job_queue:
    app.job_queue.run_daily(
        send_midnight_challenge, time=time(hour=20, minute=30)
    )

  app.add_handler(CommandHandler("start", start))
  app.add_handler(CommandHandler("help", help_cmd))
  app.add_handler(CommandHandler("rules", rules_cmd))
  app.add_handler(CommandHandler("invite", invite_cmd))
  app.add_handler(CommandHandler("scores", scores_cmd))
  app.add_handler(CommandHandler("feedback", feedback_cmd))
  app.add_handler(CommandHandler("stats", stats_cmd))
  app.add_handler(CommandHandler("reports", reports_cmd))
  app.add_handler(CommandHandler("settings", settings_menu))

  app.add_handler(
      ConversationHandler(
          entry_points=[CallbackQueryHandler(fb_add_cb, pattern="^fb_add$")],
          states={
              FEEDBACK_TEXT: [
                  MessageHandler(filters.TEXT & ~filters.COMMAND, fb_save_text)
              ]
          },
          fallbacks=[CommandHandler("cancel", cancel)],
      )
  )
  app.add_handler(
      ConversationHandler(
          entry_points=[
              MessageHandler(
                  filters.Regex(regex_for_key("support")), support_menu
              )
          ],
          states={
              SUPPORT_TEXT: [
                  MessageHandler(
                      filters.TEXT & ~filters.COMMAND, support_save_text
                  )
              ]
          },
          fallbacks=[CommandHandler("cancel", cancel)],
      )
  )
  app.add_handler(
      ConversationHandler(
          entry_points=[
              CallbackQueryHandler(adm_reply_cb, pattern="^adm_reply_")
          ],
          states={
              ADMIN_REPLY_TEXT: [
                  MessageHandler(
                      filters.TEXT & ~filters.COMMAND, adm_send_reply
                  )
              ]
          },
          fallbacks=[CommandHandler("cancel", cancel)],
      )
  )
  app.add_handler(
      ConversationHandler(
          entry_points=[
              CallbackQueryHandler(task_slot_cb, pattern="^task_slot_")
          ],
          states={
              TASK_TEXT: [
                  MessageHandler(
                      filters.TEXT & ~filters.COMMAND, task_save_text
                  )
              ]
          },
          fallbacks=[CommandHandler("cancel", cancel)],
      )
  )
  app.add_handler(
      ConversationHandler(
          entry_points=[
              CallbackQueryHandler(grat_slot_cb, pattern="^grat_slot_")
          ],
          states={
              GRAT_TEXT: [
                  MessageHandler(
                      filters.TEXT & ~filters.COMMAND, grat_save_text
                  )
              ]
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
              ]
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

  app.add_handler(CallbackQueryHandler(check_join_cb, pattern="^check_join$"))
  app.add_handler(CallbackQueryHandler(set_language_cb, pattern="^lang_"))
  app.add_handler(CallbackQueryHandler(score_detail_cb, pattern="^score_"))
  app.add_handler(CallbackQueryHandler(adm_ban_cb, pattern="^adm_ban_"))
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
  app.add_handler(
      CallbackQueryHandler(journ_answered_cb, pattern="^journ_answered$")
  )
  app.add_handler(CallbackQueryHandler(journ_export, pattern="^journ_export$"))
  app.add_handler(CallbackQueryHandler(chal_day_cb, pattern="^chal_day_"))
  app.add_handler(CallbackQueryHandler(wipe_all_cb, pattern="^wipe_all$"))

  # هندلر دریافت اطلاعات از منوی رنگی (WebApp)
  app.add_handler(
      MessageHandler(filters.StatusUpdate.WEB_APP_DATA, handle_webapp_data)
  )
  app.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, handle_menu_buttons)
    )

    # اجرای وب‌سرور برای زنده نگه داشتن ربات در Render
    threading.Thread(target=start_health_server, daemon=True).start()

    app.run_polling()

class HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"Bot is alive!")

    # جلوگیری از شلوغ شدن لاگ‌ها با پینگ‌های UptimeRobot
    def log_message(self, format, *args):
        return

def start_health_server():
    port = int(os.environ.get("PORT", 8080))
    server = HTTPServer(("0.0.0.0", port), HealthHandler)
    server.serve_forever()

if __name__ == "__main__":
    main()
