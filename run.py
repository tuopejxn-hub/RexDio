import telebot
from telebot import types
import db as database
import kb
import time
import os
import shutil
import threading
import logging
import string
import random
import finance
import work
import pay
from datetime import datetime, timedelta
from dotenv import load_dotenv
from excel_export import (
    export_user_database_excel,
    export_finance_to_excel,
    parse_date,
    filter_orders
)

# ════════════════════════════════════════════════
# ЛОГИРОВАНИЕ
# ════════════════════════════════════════════════
logging.basicConfig(
    filename='rex_errors.log',
    level=logging.ERROR,
    format='%(asctime)s | %(levelname)s | %(message)s'
)

# ════════════════════════════════════════════════
# КОНФИГ
# ════════════════════════════════════════════════
load_dotenv(dotenv_path=os.path.join(os.path.dirname(__file__), "info.env"))

TOKEN         = os.getenv("TOKEN")
ADMIN_ID      = int(os.getenv("ADMIN_ID", "8586076507"))
OWNER_ID      = int(os.getenv("OWNER_ID", "8586076507"))
OPERATOR_USER = os.getenv("OPERATOR", "@ER3XX")
LOG_CHANNEL   = os.getenv("LOG_CHANNEL", "")
MIN_NP_ORDER  = database.MIN_NP_ORDER
MIN_TOPUP     = database.MIN_TOPUP_CARD
MIN_TOPUP_CRYPTO = database.MIN_TOPUP_CRYPTO
SITE_URL      = "https://rxshop.netlify.app/"

# ID фото для /exit (инструкция по очистке кэша)
PHOTO_EXIT_ID = "AgACAgIAAxkBAAIXJmnw9Ypwre0iAdRBb_Y4izZWIC4dAAKeEWsb8-qJSzluh1AnWZLTAQADAgADdwADOwQ"

bot           = telebot.TeleBot(TOKEN)
db            = database.load_db()
user_sessions = {}

finance.init(bot, db, ADMIN_ID, user_sessions)
work.init(bot, db, ADMIN_ID, user_sessions)
pay.init(bot, db, ADMIN_ID, user_sessions)

ACTIVE_STATUSES = [
    "Ожидает подтверждения",
    "Ожидает оплаты",
    "Оплачен, выдача",
    "Оплачено (Баланс)"
]

# ════════════════════════════════════════════════
# КОМАНДЫ БОКОВОГО МЕНЮ
# ════════════════════════════════════════════════
def _set_user_commands(chat_id):
    try:
        bot.set_my_commands(
            [
                types.BotCommand("/start", "🦖 Главная"),
                types.BotCommand("/promo", "🎁 Активировать промокод"),
                types.BotCommand("/exit",  "🚪 Выйти и очистить сессию"),
            ],
            scope=types.BotCommandScopeChat(chat_id=chat_id)
        )
    except Exception as e:
        print(f"[_set_user_commands] {e}")


def _set_admin_commands(chat_id):
    try:
        bot.set_my_commands(
            [
                types.BotCommand("/start",     "🦖 Главная"),
                types.BotCommand("/admin",     "🛠 Панель управления"),
                types.BotCommand("/book",      "📋 Активные брони"),
                types.BotCommand("/fin",       "💰 Финансы"),
                types.BotCommand("/work",      "👥 Персонал"),
                types.BotCommand("/pay",       "💰 Финансовая таблица"),
                types.BotCommand("/report",    "📊 Excel отчёт"),
                types.BotCommand("/photo",     "📸 Фото товара"),
                types.BotCommand("/backup",    "💾 Бэкап базы"),
                types.BotCommand("/broadcast", "📢 Рассылка"),
                types.BotCommand("/mkpromo",   "🎟 Создать промокод"),
                types.BotCommand("/promos",    "📋 Список промокодов"),
                types.BotCommand("/exit",      "🚪 Выйти и очистить сессию"),
            ],
            scope=types.BotCommandScopeChat(chat_id=chat_id)
        )
    except Exception as e:
        print(f"[_set_admin_commands] {e}")


def _clear_commands(chat_id):
    try:
        bot.set_my_commands(
            [types.BotCommand("/start", "🦖 Начало")],
            scope=types.BotCommandScopeChat(chat_id=chat_id)
        )
    except Exception as e:
        print(f"[_clear_commands] {e}")


def _apply_commands_for_user(tid):
    tid_int = int(tid)
    role = database.get_role(db, tid)
    if role in (database.ROLE_ADMIN, database.ROLE_OPERATOR):
        _set_admin_commands(tid_int)
    elif role == database.ROLE_HELPER:
        _set_admin_commands(tid_int)
    else:
        _set_user_commands(tid_int)


# При старте — глобально только /start
try:
    bot.set_my_commands([types.BotCommand("/start", "🦖 Начало")])
    print("✅ Глобальные команды установлены (только /start)")
except Exception as e:
    print(f"[global commands] {e}")

# ════════════════════════════════════════════════
# НАПОМИНАНИЕ О БЕЗОПАСНОСТИ (Каждые 10 минут)
# ════════════════════════════════════════════════
def _security_reminder_loop():
    while True:
        time.sleep(600)
        if not db.get("security_reminders_enabled", True):
            continue
        for tid in list(db["users"].keys()):
            try:
                acc = database.get_active_account(db, int(tid))
                if acc:
                    bot.send_message(
                        int(tid),
                        "⚠️ *Безопасность!*\n"
                        "Выключи экран или нажми /exit и удали историю чата.",
                        parse_mode="Markdown"
                    )
            except Exception as e:
                print(f"[reminder loop] {e}")
                continue


reminder_thread = threading.Thread(target=_security_reminder_loop, daemon=True)
reminder_thread.start()

# ════════════════════════════════════════════════
# АВТОБЭКАП
# ════════════════════════════════════════════════
def _auto_backup():
    backup_dir = os.path.join(os.path.dirname(__file__), "backup")
    os.makedirs(backup_dir, exist_ok=True)
    while True:
        try:
            stamp = datetime.now().strftime("%Y%m%d%H%M%S")
            src   = os.path.join(os.path.dirname(__file__), "users_db.json")
            dst   = os.path.join(backup_dir, f"db_backup_{stamp}.json")
            shutil.copy2(src, dst)
            backups = sorted(
                [f for f in os.listdir(backup_dir) if f.startswith("db_backup_")],
                reverse=True
            )
            for old in backups[20:]:
                os.remove(os.path.join(backup_dir, old))
            print(f"💾 Бэкап: {dst}")
        except Exception as e:
            print(f"[backup] {e}")
        time.sleep(6 * 3600)


backup_thread = threading.Thread(target=_auto_backup, daemon=True)
backup_thread.start()

# ════════════════════════════════════════════════
# ЛОГ-КАНАЛ
# ════════════════════════════════════════════════
def log_channel(text):
    if not LOG_CHANNEL:
        return
    try:
        bot.send_message(LOG_CHANNEL, text, parse_mode="Markdown")
    except Exception as e:
        print(f"[log_channel] {e}")

# ════════════════════════════════════════════════
# ХЕЛПЕРЫ
# ════════════════════════════════════════════════
def save():
    database.save_db(db)


def notify_staff(text, markup=None):
    try:
        bot.send_message(ADMIN_ID, text, parse_mode="Markdown", reply_markup=markup)
    except Exception as e:
        print(f"[notify_staff admin] {e}")
    for tid, role in db.get("roles", {}).items():
        if role in (database.ROLE_OPERATOR, database.ROLE_HELPER):
            if int(tid) == ADMIN_ID:
                continue
            try:
                bot.send_message(int(tid), text, parse_mode="Markdown", reply_markup=markup)
            except Exception as e:
                print(f"[notify_staff {tid}] {e}")


def check_auth(message):
    acc = database.get_active_account(db, message.from_user.id)
    if not acc:
        bot.send_message(
            message.chat.id,
            "⚠️ Авторизуйтесь для доступа к магазину",
            parse_mode="Markdown",
            reply_markup=kb.auth_kb()
        )
        return None
    return acc


def check_auth_call(call):
    acc = database.get_active_account(db, call.from_user.id)
    if not acc:
        bot.answer_callback_query(call.id, "⚠️ Сначала авторизуйтесь!", show_alert=True)
        bot.send_message(
            call.message.chat.id,
            "⚠️ Авторизуйтесь для доступа к магазину",
            parse_mode="Markdown",
            reply_markup=kb.auth_kb()
        )
        return None
    return acc


def is_staff(tid):
    role = database.get_role(db, tid)
    return role in (database.ROLE_ADMIN, database.ROLE_OPERATOR, database.ROLE_HELPER)


def is_operator_or_admin(tid):
    role = database.get_role(db, tid)
    return role in (database.ROLE_ADMIN, database.ROLE_OPERATOR)


def get_acc_by_tid(tid):
    tid = str(tid)
    user = db["users"].get(tid)
    if not user or not user.get("active_key"):
        return None, None
    key = user["active_key"]
    return key, user["accounts"].get(key)


def get_products():
    return db.get("products", {})


def get_c_map():
    return kb.get_c_map(get_products())


def _get_cat_by_idx(idx):
    cats = list(get_products().keys())
    return cats[idx] if idx < len(cats) else None


def _get_size_by_idx(cat, idx):
    sizes = list(get_products().get(cat, {}).keys())
    return sizes[idx] if idx < len(sizes) else None


def _is_photo_msg(call):
    return getattr(call.message, 'content_type', 'text') == 'photo'


def safe_edit(call, text, markup=None):
    try:
        bot.edit_message_text(
            text, call.message.chat.id, call.message.id,
            parse_mode="Markdown", reply_markup=markup
        )
    except Exception as e:
        err = str(e)
        if "message is not modified" in err:
            return
        if "there is no text" in err or "can't be edited" in err:
            try:
                bot.delete_message(call.message.chat.id, call.message.id)
            except:
                pass
            bot.send_message(
                call.message.chat.id, text,
                parse_mode="Markdown", reply_markup=markup
            )
        else:
            print(f"[safe_edit] {e}")


def safe_edit_photo(call, photo_id, caption, markup=None):
    try:
        media = types.InputMediaPhoto(photo_id, caption=caption, parse_mode="Markdown")
        bot.edit_message_media(
            media, call.message.chat.id, call.message.id,
            reply_markup=markup
        )
    except Exception as e:
        if "message is not modified" in str(e):
            return
        try:
            bot.delete_message(call.message.chat.id, call.message.id)
        except:
            pass
        bot.send_photo(
            call.message.chat.id, photo_id,
            caption=caption, parse_mode="Markdown",
            reply_markup=markup
        )


def _force_text(call, text, markup=None):
    if _is_photo_msg(call):
        try:
            bot.delete_message(call.message.chat.id, call.message.id)
        except:
            pass
        bot.send_message(
            call.message.chat.id, text,
            parse_mode="Markdown", reply_markup=markup
        )
    else:
        safe_edit(call, text, markup)

# ════════════════════════════════════════════════
# БЕЗОПАСНОСТЬ: автоудаление сообщений с реквизитами
# ════════════════════════════════════════════════
def _schedule_delete_payment_msg(chat_id, msg_id, oid, uid, delay=database.PAYMENT_MSG_TTL):
    def _job():
        time.sleep(delay - 60)
        try:
            bot.send_message(
                chat_id,
                "⚠️ *Внимание!* Через 1 минуту сообщение с реквизитами будет удалено.\n"
                "Если вы оплатили — срочно нажмите *«ОТПРАВИТЬ ЧЕК»*!",
                parse_mode="Markdown"
            )
        except:
            pass
        time.sleep(60)
        order = next((o for o in db.get("orders", []) if o["id"] == str(oid)), None)
        if order and order.get("status") == "Ожидает оплаты":
            database.set_payment_ban(db, uid)
            try:
                bot.send_message(
                    chat_id,
                    "🚫 *Время вышло!* Реквизиты удалены.\n"
                    "Оплаты заблокированы на *4 часа*.",
                    parse_mode="Markdown"
                )
            except:
                pass
        try:
            bot.delete_message(chat_id, msg_id)
        except:
            pass
    t = threading.Thread(target=_job, daemon=True)
    t.start()

# ════════════════════════════════════════════════
# /exit (С ФОТО ИНСТРУКЦИИ)
# ════════════════════════════════════════════════
@bot.message_handler(commands=['exit'])
def cmd_exit(message):
    tid = str(message.from_user.id)
    database.logout_user(db, tid)
    _clear_commands(message.from_user.id)
    user_sessions.pop(tid, None)

    caption = (
        "🚪 *Сессия завершена*\n\n"
        "⚠️ *Безопасность:*\n"
        "1. Очисти кэш Telegram (инструкция на фото)\n"
        "2. Удали историю этого чата\n\n"
        "Бот больше не будет присылать напоминания.\n"
        "_Для входа — /start_"
    )

    try:
        bot.send_photo(
            message.chat.id, PHOTO_EXIT_ID,
            caption=caption, parse_mode="Markdown",
            reply_markup=types.ReplyKeyboardRemove()
        )
    except:
        bot.send_message(
            message.chat.id, caption,
            parse_mode="Markdown",
            reply_markup=types.ReplyKeyboardRemove()
        )


@bot.callback_query_handler(func=lambda c: c.data == "do_exit")
def do_exit_cb(call):
    bot.answer_callback_query(call.id)
    tid = str(call.from_user.id)
    database.logout_user(db, tid)
    _clear_commands(call.from_user.id)
    user_sessions.pop(tid, None)

    caption = (
        "🚪 *Сессия завершена*\n\n"
        "⚠️ *Безопасность:*\n"
        "1. Очисти кэш Telegram (инструкция на фото)\n"
        "2. Удали историю этого чата\n\n"
        "_Для входа — /start_"
    )

    try:
        bot.delete_message(call.message.chat.id, call.message.id)
    except:
        pass

    try:
        bot.send_photo(
            call.message.chat.id, PHOTO_EXIT_ID,
            caption=caption, parse_mode="Markdown",
            reply_markup=types.ReplyKeyboardRemove()
        )
    except:
        bot.send_message(
            call.message.chat.id, caption,
            parse_mode="Markdown",
            reply_markup=types.ReplyKeyboardRemove()
        )

# ════════════════════════════════════════════════
# /start (СБРОС СЕССИИ + СОВЕТ ПО БЕЗОПАСНОСТИ)
# ════════════════════════════════════════════════
@bot.message_handler(commands=['start'])
def cmd_start(message):
    args = message.text.split()
    ref  = args[1] if len(args) > 1 else None
    uid  = str(message.from_user.id)

    # Принудительный сброс сессии при /start
    database.logout_user(db, uid)
    _clear_commands(message.from_user.id)
    user_sessions.pop(uid, None)

    if ref:
        user_sessions[uid] = {'ref_code': ref}

    bot.send_message(
        message.chat.id,
        "🦖 *Приветствуем в RexShop!*\n\n"
        "Мы — твой надёжный проводник в мире качественного сервиса.\n"
        "Быстрая доставка, анонимность и лучший ассортимент.\n\n"
        "🛡 *Совет:* Периодически очищай кэш Telegram и удаляй историю переписки.\n\n"
        "Выбери действие ниже:",
        parse_mode="Markdown",
        reply_markup=kb.auth_kb()
    )

# ════════════════════════════════════════════════
# ВЫБОР ГОРОДА (обязательный после авторизации)
# ════════════════════════════════════════════════
def _ask_city(chat_id, uid):
    mk = types.InlineKeyboardMarkup(row_width=1)
    for city in kb.CITIES:
        safe = city.replace(" ", "")
        mk.add(types.InlineKeyboardButton(city, callback_data=f"city_{safe}"))
    bot.send_message(
        chat_id,
        "🏙 *Выберите ваш город:*\n\n"
        "Это необходимо для показа актуального ассортимента.",
        parse_mode="Markdown",
        reply_markup=mk
    )


@bot.callback_query_handler(func=lambda c: c.data.startswith("city_"))
def city_chosen(call):
    uid      = str(call.from_user.id)
    city_raw = call.data.replace("city_", "")
    city     = None
    for c in kb.CITIES:
        if c.replace(" ", "") == city_raw:
            city = c
            break
    if not city:
        city = city_raw

    database.set_user_city(db, uid, city)
    bot.answer_callback_query(call.id, f"✅ Город: {city}")
    _apply_commands_for_user(uid)

    try:
        bot.edit_message_text(
            f"✅ *Город выбран: {city}*\n\n🦖 RexShop активен — выбери раздел 👇",
            call.message.chat.id, call.message.id,
            parse_mode="Markdown"
        )
    except:
        pass

    bot.send_message(
        call.message.chat.id,
        "🦖 Добро пожаловать в *RexShop*!",
        parse_mode="Markdown",
        reply_markup=kb.main_kb()
    )

# ════════════════════════════════════════════════
# АВТОРИЗАЦИЯ
# ════════════════════════════════════════════════
@bot.callback_query_handler(func=lambda c: c.data == "auth_reg")
def reg_step1(call):
    bot.answer_callback_query(call.id)
    bot.send_message(
        call.message.chat.id,
        "👤 Введите желаемый *Логин*:",
        parse_mode="Markdown"
    )
    bot.register_next_step_handler(call.message, reg_step2)


def reg_step2(message):
    uid = str(message.from_user.id)
    if uid not in user_sessions:
        user_sessions[uid] = {}
    user_sessions[uid]['tmp_log'] = message.text.strip()
    bot.send_message(
        message.chat.id,
        "🔐 Придумайте *Пароль*:",
        parse_mode="Markdown"
    )
    bot.register_next_step_handler(message, reg_step3)


def reg_step3(message):
    uid = str(message.from_user.id)
    if 'tmp_log' not in user_sessions.get(uid, {}):
        return bot.send_message(message.chat.id, "❌ Ошибка сессии. Введите /start")
    login    = user_sessions[uid]['tmp_log']
    ref_code = user_sessions[uid].get('ref_code')
    key, acc = database.register_user(db, uid, login, message.text.strip(), ref_code)
    user_sessions.pop(uid, None)

    bot.send_message(
        message.chat.id,
        f"✅ *Регистрация успешна!*\n\n"
        f"🔑 Ключ: `{key}`\n"
        f"🎁 Реф. код: `{acc['ref_code']}`\n\n"
        f"_Сохрани ключ — он нужен для входа с других устройств!_",
        parse_mode="Markdown"
    )

    log_channel(
        f"🆕 *Новый пользователь*\n"
        f"👤 {login} | 🆔 `{uid}`\n"
        f"📅 {datetime.now().strftime('%d.%m.%Y %H:%M')}"
    )

    # После регистрации — выбор города
    _ask_city(message.chat.id, uid)


@bot.callback_query_handler(func=lambda c: c.data == "go_shop")
def go_shop(call):
    bot.answer_callback_query(call.id)
    uid = str(call.from_user.id)
    try:
        bot.delete_message(call.message.chat.id, call.message.id)
    except:
        pass
    _ask_city(call.message.chat.id, uid)


@bot.callback_query_handler(func=lambda c: c.data == "auth_login")
def login_step1(call):
    bot.answer_callback_query(call.id)
    bot.send_message(
        call.message.chat.id,
        "👤 *Логин:*",
        parse_mode="Markdown"
    )
    bot.register_next_step_handler(call.message, login_step2)


def login_step2(message):
    uid = str(message.from_user.id)
    user_sessions[uid] = {'try_log': message.text.strip()}
    bot.send_message(
        message.chat.id,
        "🔐 *Пароль:*",
        parse_mode="Markdown"
    )
    bot.register_next_step_handler(message, login_step3)


def login_step3(message):
    uid   = str(message.from_user.id)
    login = user_sessions.get(uid, {}).get('try_log')
    key, acc = database.login_user(db, uid, login, message.text.strip())
    user_sessions.pop(uid, None)
    if acc:
        _apply_commands_for_user(uid)
        _ask_city(message.chat.id, uid)
    else:
        bot.send_message(
            message.chat.id,
            "❌ Неверный логин или пароль.",
            reply_markup=kb.auth_kb()
        )


@bot.callback_query_handler(func=lambda c: c.data == "auth_by_key")
def login_key_step1(call):
    bot.answer_callback_query(call.id)
    bot.send_message(
        call.message.chat.id,
        "🗝 Введите ваш *ключ*:",
        parse_mode="Markdown"
    )
    bot.register_next_step_handler(call.message, login_key_step2)


def login_key_step2(message):
    uid      = str(message.from_user.id)
    key, acc = database.login_by_key(db, uid, message.text.strip())
    if acc:
        _apply_commands_for_user(uid)
        _ask_city(message.chat.id, uid)
    else:
        bot.send_message(
            message.chat.id,
            "❌ Ключ не найден.",
            reply_markup=kb.auth_kb()
        )


@bot.callback_query_handler(func=lambda c: c.data == "logout")
def logout(call):
    bot.answer_callback_query(call.id)
    tid = str(call.from_user.id)
    database.logout_user(db, tid)
    _clear_commands(call.from_user.id)
    user_sessions.pop(tid, None)
    bot.send_message(
        call.message.chat.id,
        "👋 Вы вышли из аккаунта.",
        reply_markup=types.ReplyKeyboardRemove()
    )
    bot.send_message(
        call.message.chat.id,
        "Выберите действие:",
        reply_markup=kb.auth_kb()
    )

# ════════════════════════════════════════════════
# /backup
# ════════════════════════════════════════════════
@bot.message_handler(commands=['backup'])
def cmd_backup(message):
    if not is_operator_or_admin(message.from_user.id):
        return
    try:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        src   = os.path.join(os.path.dirname(__file__), "users_db.json")
        dst   = os.path.join(os.path.dirname(__file__), "backup", f"db_manual_{stamp}.json")
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(src, dst)
        with open(src, 'rb') as f:
            bot.send_document(
                message.chat.id, f,
                caption=f"💾 Бэкап БД REX SHOP\n📅 {stamp}",
                parse_mode="Markdown"
            )
    except Exception as e:
        bot.send_message(message.chat.id, f"❌ Ошибка бэкапа: {e}")

# ════════════════════════════════════════════════
# ПРОМОКОДЫ
# ════════════════════════════════════════════════
def _gen_promo_code():
    return ''.join(random.choices(string.ascii_uppercase + string.digits, k=8))


@bot.message_handler(commands=['mkpromo'])
def cmd_mkpromo(message):
    if not is_operator_or_admin(message.from_user.id):
        return
    bot.send_message(
        message.chat.id,
        "🎟 Создание промокода\n\n"
        "Введите данные в формате:\n"
        "*СУММА КОЛИЧЕСТВО_АКТИВАЦИЙ*\n\n"
        "Пример: `500 10`",
        parse_mode="Markdown"
    )
    bot.register_next_step_handler(message, _mkpromo_step)


def _mkpromo_step(message):
    if not is_operator_or_admin(message.from_user.id):
        return
    try:
        parts  = message.text.strip().split()
        amount = int(parts[0])
        uses   = int(parts[1])
    except Exception:
        bot.send_message(
            message.chat.id,
            "❌ Неверный формат. Пример: `500 10`",
            parse_mode="Markdown"
        )
        return

    code = _gen_promo_code()
    if "promos" not in db:
        db["promos"] = {}

    db["promos"][code] = {
        "amount":       amount,
        "uses_left":    uses,
        "uses_total":   uses,
        "created":      datetime.now().strftime("%d.%m.%Y %H:%M"),
        "activated_by": []
    }
    save()

    bot.send_message(
        message.chat.id,
        f"✅ *Промокод создан!*\n\n"
        f"🎟 Код: `{code}`\n"
        f"💰 Сумма: *{amount} грн*\n"
        f"🔢 Активаций: *{uses}*\n\n"
        f"_Клиенты вводят /promo_",
        parse_mode="Markdown"
    )
    log_channel(
        f"🎟 *Создан промокод* `{code}`\n"
        f"💰 {amount} грн | 🔢 {uses} активаций"
    )


@bot.message_handler(commands=['promos'])
def cmd_promos(message):
    if not is_operator_or_admin(message.from_user.id):
        return
    promos = db.get("promos", {})
    if not promos:
        return bot.send_message(message.chat.id, "📋 Промокодов нет.")

    txt = "📋 *ПРОМОКОДЫ REX:*\n━━━━━━━━━━━━━━━━━━\n"
    for code, data in promos.items():
        status = "✅ Активен" if data["uses_left"] > 0 else "❌ Исчерпан"
        txt += (
            f"🎟 `{code}`\n"
            f"   💰 {data['amount']} грн | "
            f"🔢 {data['uses_left']}/{data['uses_total']} | "
            f"{status}\n"
            f"   📅 {data.get('created', '—')}\n"
            f"   ─────────────\n"
        )
    bot.send_message(message.chat.id, txt, parse_mode="Markdown")


@bot.message_handler(commands=['promo'])
def cmd_promo(message):
    acc = check_auth(message)
    if not acc:
        return
    bot.send_message(
        message.chat.id,
        "🎟 Введите промокод:",
        parse_mode="Markdown"
    )
    bot.register_next_step_handler(message, _promo_activate)


def _promo_activate(message):
    acc = check_auth(message)
    if not acc:
        return
    uid  = str(message.from_user.id)
    akey = database.get_active_key(db, uid)
    code = message.text.strip().upper()

    promos = db.get("promos", {})
    promo  = promos.get(code)

    if not promo:
        return bot.send_message(
            message.chat.id,
            "❌ *Промокод не найден.*",
            parse_mode="Markdown"
        )
    if promo["uses_left"] <= 0:
        return bot.send_message(
            message.chat.id,
            "❌ *Промокод уже исчерпан.*",
            parse_mode="Markdown"
        )
    if uid in promo.get("activated_by", []):
        return bot.send_message(
            message.chat.id,
            "❌ *Вы уже активировали этот промокод.*",
            parse_mode="Markdown"
        )

    amount = promo["amount"]
    db["users"][uid]["accounts"][akey]["balance"] += amount
    promo["uses_left"] -= 1
    promo["activated_by"].append(uid)
    save()

    bot.send_message(
        message.chat.id,
        f"✅ *Промокод активирован!*\n\n"
        f"💰 На ваш баланс зачислено: *{amount} грн*\n"
        f"💼 Текущий баланс: *{db['users'][uid]['accounts'][akey]['balance']} грн*",
        parse_mode="Markdown",
        reply_markup=kb.main_kb()
    )
    log_channel(
        f"🎟 *Промокод активирован*\n"
        f"👤 {acc['login']} (`{uid}`)\n"
        f"🎟 Код: `{code}` | 💰 +{amount} грн"
    )
    notify_staff(
        f"🎟 *Промокод `{code}` активирован*\n"
        f"👤 {acc['login']} | +{amount} грн\n"
        f"🔢 Осталось активаций: {promo['uses_left']}"
    )

# ════════════════════════════════════════════════
# РАССЫЛКА (КОМАНДА)
# ════════════════════════════════════════════════
@bot.message_handler(commands=['broadcast'])
def cmd_broadcast(message):
    if not is_operator_or_admin(message.from_user.id):
        return
    uid = str(message.from_user.id)
    user_sessions[uid] = {}
    bot.send_message(
        message.chat.id,
        "📢 РАССЫЛКА REX SHOP\n\nВведите текст рассылки:",
        parse_mode="Markdown"
    )
    bot.register_next_step_handler(message, broadcast_text)

# ════════════════════════════════════════════════
# ВИТРИНА
# ════════════════════════════════════════════════
@bot.message_handler(commands=['photo'])
def cmd_photo(message):
    if not is_operator_or_admin(message.from_user.id):
        return
    bot.send_message(
        message.chat.id,
        "📸 Загрузка фото товара\nВыберите категорию:",
        parse_mode="Markdown",
        reply_markup=kb.product_list_kb(get_products())
    )


@bot.message_handler(func=lambda m: m.text and "ассортимент" in m.text.lower())
def shop_start(message):
    acc = check_auth(message)
    if not acc:
        return
    uid = str(message.from_user.id)
    # Кнопки: Клад / НП / Назад к выбору города
    mk = types.InlineKeyboardMarkup(row_width=1)
    mk.add(
        types.InlineKeyboardButton("📍 Клад (район)", callback_data="dlv_klad"),
        types.InlineKeyboardButton("📦 Новая Почта",  callback_data="dlv_np"),
        types.InlineKeyboardButton("🔙 Сменить город", callback_data="back_to_city")
    )
    bot.send_message(
        message.chat.id,
        "📍 Выберите тип доставки:",
        parse_mode="Markdown",
        reply_markup=mk
    )


@bot.callback_query_handler(func=lambda c: c.data == "go_to_shop")
def go_to_shop_cb(call):
    if not check_auth_call(call):
        return
    mk = types.InlineKeyboardMarkup(row_width=1)
    mk.add(
        types.InlineKeyboardButton("📍 Клад (район)", callback_data="dlv_klad"),
        types.InlineKeyboardButton("📦 Новая Почта",  callback_data="dlv_np"),
        types.InlineKeyboardButton("🔙 Сменить город", callback_data="back_to_city")
    )
    _force_text(call, "📍 Выберите тип доставки:", mk)


@bot.callback_query_handler(func=lambda c: c.data == "back_to_city")
def back_to_city(call):
    bot.answer_callback_query(call.id)
    uid = str(call.from_user.id)
    try:
        bot.delete_message(call.message.chat.id, call.message.id)
    except:
        pass
    _ask_city(call.message.chat.id, uid)


@bot.callback_query_handler(func=lambda c: c.data == "back_to_dlv")
def back_to_dlv(call):
    if not check_auth_call(call):
        return
    bot.answer_callback_query(call.id)
    mk = types.InlineKeyboardMarkup(row_width=1)
    mk.add(
        types.InlineKeyboardButton("📍 Клад (район)", callback_data="dlv_klad"),
        types.InlineKeyboardButton("📦 Новая Почта",  callback_data="dlv_np"),
        types.InlineKeyboardButton("🔙 Сменить город", callback_data="back_to_city")
    )
    _force_text(call, "📍 Выберите тип доставки:", mk)


@bot.callback_query_handler(func=lambda c: c.data in ("dlv_klad", "dlv_np"))
def dlv_type_chosen(call):
    acc = check_auth_call(call)
    if not acc:
        return
    uid = str(call.from_user.id)
    dlv = call.data

    if dlv == "dlv_np":
        cart  = acc.get("cart", [])
        total = sum(i['p'] for i in cart)
        if total < MIN_NP_ORDER and cart:
            bot.answer_callback_query(
                call.id,
                f"⚠️ Минимум для НП — {MIN_NP_ORDER} грн",
                show_alert=True
            )
        if not database.is_np_ready(acc):
            bot.answer_callback_query(call.id)
            mk = types.InlineKeyboardMarkup()
            mk.add(types.InlineKeyboardButton("🔙 Назад", callback_data="back_to_dlv"))
            _force_text(
                call,
                "📦 *Доставка Новой Почтой*\n\n"
                "Для оформления необходимо заполнить данные получателя.\n"
                "Перейдите в 👤 *Кабинет → Данные НП*",
                mk
            )
            return
        user_sessions[uid] = user_sessions.get(uid, {})
        user_sessions[uid]['dlv_type'] = 'np'
        bot.answer_callback_query(call.id)
        _force_text(
            call,
            "📦 Выберите категорию товара:",
            kb.categories_kb("np", get_products())
        )
    else:
        user_sessions[uid] = user_sessions.get(uid, {})
        user_sessions[uid]['dlv_type'] = 'klad'
        bot.answer_callback_query(call.id)
        city = database.get_user_city(db, uid)
        _force_text(call, "📍 Выберите район:", kb.districts_kb(city))


@bot.callback_query_handler(func=lambda c: c.data.startswith("sh_d_"))
def shop_cats(call):
    if not check_auth_call(call):
        return
    d_idx = call.data.split("_")[2]
    text  = f"📍 Район: {kb.D_MAP.get(d_idx, d_idx)}\nВыберите категорию:"
    mk    = kb.categories_kb(d_idx, get_products())
    _force_text(call, text, mk)


@bot.callback_query_handler(func=lambda c: c.data == "back_to_dists")
def back_dists(call):
    acc = check_auth_call(call)
    if not acc:
        return
    uid  = str(call.from_user.id)
    city = database.get_user_city(db, uid)
    _force_text(call, "📍 Выберите район:", kb.districts_kb(city))


@bot.callback_query_handler(func=lambda c: c.data.startswith("sh_c_"))
def shop_items(call):
    if not check_auth_call(call):
        return
    parts = call.data.split("_")
    d_idx = parts[2]
    c_idx = parts[3]
    c_map = get_c_map()
    cat   = c_map.get(c_idx)
    if not cat:
        return bot.answer_callback_query(call.id, "Категория не найдена")

    products = get_products()
    items    = list(products[cat].items())

    photo_id = None
    for w, pdata in items:
        if isinstance(pdata, dict) and pdata.get("photo_id"):
            photo_id = pdata["photo_id"]
            break

    markup  = kb.products_kb(d_idx, c_idx, products)
    caption = f"💎 *{cat}*\nВыберите вес:"

    if photo_id:
        if _is_photo_msg(call):
            safe_edit_photo(call, photo_id, caption, markup)
        else:
            try:
                bot.delete_message(call.message.chat.id, call.message.id)
            except:
                pass
            bot.send_photo(
                call.message.chat.id, photo_id,
                caption=caption, parse_mode="Markdown",
                reply_markup=markup
            )
    else:
        _force_text(call, caption, markup)


@bot.callback_query_handler(func=lambda c: c.data.startswith("b_i_"))
def add_to_cart(call):
    acc = check_auth_call(call)
    if not acc:
        return
    tid   = str(call.from_user.id)
    parts = call.data.split("_")
    d_idx = parts[2]
    c_idx = parts[3]
    w_idx = int(parts[4])

    dist     = kb.D_MAP.get(d_idx, "—")
    c_map    = get_c_map()
    cat      = c_map.get(c_idx)
    if not cat:
        return bot.answer_callback_query(call.id, "Ошибка категории")

    products = get_products()
    items    = list(products[cat].items())
    if w_idx >= len(items):
        return bot.answer_callback_query(call.id, "Ошибка товара")

    w, pdata = items[w_idx]
    p        = pdata["price"] if isinstance(pdata, dict) else pdata
    akey     = database.get_active_key(db, tid)
    if not akey:
        return bot.answer_callback_query(call.id, "Ошибка авторизации")

    db["users"][tid]["accounts"][akey]["cart"].append(
        {"n": cat, "w": w, "p": p, "d": dist}
    )
    save()
    bot.answer_callback_query(call.id, f"✅ {cat} {w} добавлен в корзину!")

# ════════════════════════════════════════════════
# КОРЗИНА
# ════════════════════════════════════════════════
@bot.message_handler(func=lambda m: m.text == "🛒 Корзина")
def cart_view(message):
    acc = check_auth(message)
    if not acc:
        return
    _show_cart(message.chat.id, acc)


def _show_cart(chat_id, acc):
    cart = acc.get("cart", [])
    if not cart:
        bot.send_message(chat_id, "🛒 Корзина пуста.")
        return
    total = sum(i['p'] for i in cart)
    txt   = "🛒 *КОРЗИНА:*\n\n"
    for i, item in enumerate(cart, 1):
        txt += f"{i}. {item['n']} {item['w']} ({item['d']}) — {item['p']} грн\n"
    txt += f"\n💰 Итого (база): *{total} грн*"
    bot.send_message(
        chat_id, txt,
        parse_mode="Markdown",
        reply_markup=kb.cart_kb(total)
    )


@bot.callback_query_handler(func=lambda c: c.data == "cart_clear")
def cart_clear(call):
    tid  = str(call.from_user.id)
    akey = database.get_active_key(db, tid)
    if akey:
        db["users"][tid]["accounts"][akey]["cart"] = []
        save()
    try:
        bot.edit_message_text(
            "🗑 Корзина очищена.",
            call.message.chat.id, call.message.id
        )
    except:
        bot.send_message(call.message.chat.id, "🗑 Корзина очищена.")


@bot.callback_query_handler(func=lambda c: c.data == "back_to_cart")
def back_to_cart(call):
    acc = check_auth_call(call)
    if not acc:
        return
    try:
        bot.delete_message(call.message.chat.id, call.message.id)
    except:
        pass
    _show_cart(call.message.chat.id, acc)

# ════════════════════════════════════════════════
# ВЫБОР ОПЛАТЫ
# ════════════════════════════════════════════════
@bot.callback_query_handler(func=lambda c: c.data == "order_pay_choice")
def pay_choice(call):
    acc = check_auth_call(call)
    if not acc:
        return
    uid  = str(call.from_user.id)
    cart = acc.get("cart", [])
    if not cart:
        return bot.answer_callback_query(call.id, "Корзина пуста!", show_alert=True)

    banned, ban_until = database.check_payment_ban(db, uid)
    if banned:
        bot.answer_callback_query(
            call.id,
            f"🚫 Оплаты заблокированы до {ban_until}",
            show_alert=True
        )
        return

    total = sum(i['p'] for i in cart)

    dlv_type = user_sessions.get(uid, {}).get('dlv_type', 'klad')
    if dlv_type == 'np' and total < MIN_NP_ORDER:
        need_more = MIN_NP_ORDER - total
        safe_edit(
            call,
            f"⚠️ *Минимальная сумма для НП — {MIN_NP_ORDER} грн*\n\n"
            f"Текущая сумма: *{total} грн*\n"
            f"Нужно добавить ещё: *{need_more} грн*",
            kb.cart_min_order_kb(need_more)
        )
        return

    discount, burn = database.get_bonus_discount(acc, total)
    applied        = user_sessions.get(uid, {}).get('applied_discount', 0)
    status_txt     = f"\n✅ *Применена скидка: {applied} грн*" if applied > 0 else ""
    effective      = total - applied

    safe_edit(
        call,
        f"💳 *Выберите способ оплаты:*\n"
        f"База: `{total} грн`{status_txt}\n\n"
        f"🏦 Карта:  `{round(effective * 1.07)} грн` (+7%)\n"
        f"🪙 Крипта: `{round(effective * 0.98)} грн` (-2%)\n"
        f"💰 Баланс: `{round(effective * 0.95)} грн` (-5%)",
        kb.pay_kb(total, discount, burn, applied)
    )


@bot.callback_query_handler(func=lambda c: c.data.startswith("round_order_"))
def round_order(call):
    bot.answer_callback_query(
        call.id,
        "ℹ️ Добавьте товары в корзину на недостающую сумму",
        show_alert=True
    )


@bot.callback_query_handler(func=lambda c: c.data.startswith("apply_bon_"))
def apply_bonus(call):
    uid   = str(call.from_user.id)
    parts = call.data.split("_")
    if uid not in user_sessions:
        user_sessions[uid] = {}
    user_sessions[uid]['applied_discount'] = float(parts[2])
    user_sessions[uid]['bonuses_to_burn']  = int(parts[3])
    bot.answer_callback_query(call.id, "✅ Бонусы применены!")
    pay_choice(call)


@bot.callback_query_handler(func=lambda c: c.data == "p_bank_list")
def bank_list(call):
    safe_edit(call, "💳 Выберите банк:", kb.bank_kb())


@bot.callback_query_handler(func=lambda c: c.data == "p_crypto_list")
def crypto_list(call):
    safe_edit(call, "🪙 Выберите монету:", kb.crypto_kb())


@bot.callback_query_handler(func=lambda c: c.data.startswith("p_final_"))
def finish_booking(call):
    acc = check_auth_call(call)
    if not acc:
        return
    tid  = str(call.from_user.id)
    akey = database.get_active_key(db, tid)
    cart = acc.get("cart", [])
    if not cart:
        return bot.answer_callback_query(call.id, "Корзина пуста!", show_alert=True)

    banned, ban_until = database.check_payment_ban(db, tid)
    if banned:
        bot.answer_callback_query(
            call.id,
            f"🚫 Оплаты заблокированы до {ban_until}",
            show_alert=True
        )
        return

    method_key = call.data.replace("p_final_", "")
    base_price = sum(i['p'] for i in cart)
    session    = user_sessions.get(tid, {})
    discount   = session.get('applied_discount', 0)
    burn       = session.get('bonuses_to_burn', 0)
    effective  = base_price - discount
    final_sum  = round(database.calc_final_price(effective, method_key))

    if method_key == "bal":
        if acc.get("balance", 0) < final_sum:
            return bot.answer_callback_query(
                call.id,
                f"❌ Нужно {final_sum} грн, у вас {acc.get('balance', 0)} грн.",
                show_alert=True
            )
        db["users"][tid]["accounts"][akey]["balance"] -= final_sum
        db["users"][tid]["accounts"][akey]["bonuses"]  = max(0, acc.get("bonuses", 0) - burn)
        status = "Оплачено (Баланс)"
        bot.answer_callback_query(call.id, "✅ Оплачено с баланса!")
    else:
        status = "Ожидает подтверждения"

    m_name = kb.PAYMENT_NAMES.get(method_key, method_key)

    orders_created = []
    for item in cart:
        oid   = database.get_next_oid(db)
        order = {
            "id":           oid,
            "uid":          tid,
            "login":        acc["login"],
            "item":         item["n"],
            "weight":       item["w"],
            "dist":         item["d"],
            "price_uah":    item['p'],
            "final_pay":    final_sum,
            "method":       m_name,
            "status":       status,
            "used_bonuses": burn,
            "date":         datetime.now().strftime("%d.%m.%Y %H:%M")
        }
        db["orders"].append(order)
        db["users"][tid]["accounts"][akey].setdefault("orders", []).append(oid)
        orders_created.append(order)
        log_channel(
            f"🆕 *ЗАКАЗ #{oid}*\n"
            f"👤 {acc['login']} | 🆔 `{tid}`\n"
            f"📦 {item['n']} {item['w']} | 📍 {item['d']}\n"
            f"💳 {m_name} | 💵 {final_sum} грн\n"
            f"📅 {order['date']}"
        )

    database.add_referral_purchase_bonus(db, tid)
    db["users"][tid]["accounts"][akey]["cart"]      = []
    db["users"][tid]["accounts"][akey]["purchases"] = acc.get("purchases", 0) + len(cart)
    user_sessions.pop(tid, None)
    save()

    # Уведомляем оператора — ОДНО сообщение
    if method_key == "bal":
        first_oid = orders_created[0]["id"]
        adm_mk    = types.InlineKeyboardMarkup(row_width=1)
        adm_mk.add(types.InlineKeyboardButton(
            "🎁 ВЫДАТЬ ТОВАР", callback_data=f"op_deliver_{first_oid}"
        ))
        items_txt = "\n".join(
            f"  • {o['item']} {o['weight']} — {o['dist']}" for o in orders_created
        )
        notify_staff(
            f"🆕 *ЗАКАЗЫ (оплата балансом)*\n"
            f"👤 {acc['login']} | 🆔 `{tid}`\n"
            f"📦 Позиции:\n{items_txt}\n"
            f"💳 {m_name}\n"
            f"💵 К оплате: `{final_sum} грн`",
            adm_mk
        )
    else:
        items_list = [{"n": o["item"], "w": o["weight"], "id": o["id"]} for o in orders_created]
        group_key  = str(orders_created[0]["id"])
        db.setdefault("order_groups", {})[group_key] = {
            "orders":    [o["id"] for o in orders_created],
            "uid":       tid,
            "login":     acc["login"],
            "method":    m_name,
            "final":     final_sum,
            "items":     items_list,
            "confirmed": [],
            "missing":   []
        }
        save()

        items_txt = "\n".join(
            f"  {i+1}. {o['item']} {o['weight']} — {o['dist']}"
            for i, o in enumerate(orders_created)
        )
        bonus_info = f"\n💎 Бонусов: {burn} (-{discount} грн)" if burn > 0 else ""
        adm_mk = kb.operator_booking_kb(
            group_key,
            [{"n": o["item"], "w": o["weight"]} for o in orders_created]
        )
        notify_staff(
            f"🆕 *НОВЫЙ ЗАКАЗ #{group_key}*\n"
            f"👤 {acc['login']} | 🆔 `{tid}`\n"
            f"━━━━━━━━━━━━━━━━━━\n"
            f"📦 Позиции:\n{items_txt}\n"
            f"━━━━━━━━━━━━━━━━━━\n"
            f"💳 {m_name}\n"
            f"💵 К оплате: `{final_sum} грн`{bonus_info}",
            adm_mk
        )

    try:
        bot.edit_message_text(
            f"✅ *Заказ оформлен!*\n"
            f"К оплате: *{final_sum} грн*\n\n"
            f"_Ожидайте подтверждения оператора._",
            call.message.chat.id, call.message.id,
            parse_mode="Markdown"
        )
    except:
        bot.send_message(
            call.message.chat.id,
            f"✅ *Заказ оформлен!*\nК оплате: *{final_sum} грн*",
            parse_mode="Markdown"
        )

# ════════════════════════════════════════════════
# СИСТЕМА ПОДТВЕРЖДЕНИЯ ПОЗИЦИЙ (ОПЕРАТОР)
# ════════════════════════════════════════════════
@bot.callback_query_handler(func=lambda c:
    c.data.startswith("bk_ok_") or
    c.data.startswith("bk_no_") or
    c.data.startswith("bk_all_ok_") or
    c.data.startswith("bk_cancel_")
)
def booking_action(call):
    if not is_operator_or_admin(call.from_user.id):
        return
    bot.answer_callback_query(call.id)
    data = call.data

    if data.startswith("bk_all_ok_"):
        group_key = data.replace("bk_all_ok_", "")
        _booking_all_ok(call, group_key)
    elif data.startswith("bk_cancel_"):
        group_key = data.replace("bk_cancel_", "")
        _booking_cancel(call, group_key)
    elif data.startswith("bk_ok_"):
        rest  = data.replace("bk_ok_", "")
        idx   = int(rest[-1])
        group = rest[:-1]
        _booking_item_ok(call, group, idx)
    elif data.startswith("bk_no_"):
        rest  = data.replace("bk_no_", "")
        idx   = int(rest[-1])
        group = rest[:-1]
        _booking_item_no(call, group, idx)


def _get_group(group_key):
    return db.get("order_groups", {}).get(str(group_key))


def _booking_all_ok(call, group_key):
    group = _get_group(group_key)
    if not group:
        return
    msg = bot.send_message(
        call.message.chat.id,
        f"✅ Все позиции есть! Заказ #{group_key}\n\n"
        f"Шаг 1 — введите точную сумму к оплате:"
    )
    bot.register_next_step_handler(msg, op_ok_amount, group_key)


def _booking_cancel(call, group_key):
    group = _get_group(group_key)
    if not group:
        return
    for oid in group["orders"]:
        order = next((o for o in db["orders"] if o["id"] == str(oid)), None)
        if order:
            order["status"] = "Отклонен"
    save()
    try:
        bot.send_message(
            int(group["uid"]),
            f"❌ *Заказ #{group_key} отклонён оператором.*",
            parse_mode="Markdown"
        )
    except:
        pass
    try:
        bot.edit_message_text(
            f"❌ Заказ #{group_key} отменён.",
            call.message.chat.id, call.message.id
        )
    except:
        pass


def _booking_item_ok(call, group_key, idx):
    group = _get_group(group_key)
    if not group:
        return
    confirmed = group.setdefault("confirmed", [])
    if idx not in confirmed:
        confirmed.append(idx)
    db["order_groups"][str(group_key)]["confirmed"] = confirmed
    save()
    bot.answer_callback_query(call.id, f"✅ Позиция {idx+1} отмечена")


def _booking_item_no(call, group_key, idx):
    group = _get_group(group_key)
    if not group:
        return
    missing = group.setdefault("missing", [])
    if idx not in missing:
        missing.append(idx)
    confirmed = group.get("confirmed", [])
    if idx in confirmed:
        confirmed.remove(idx)

    db["order_groups"][str(group_key)]["missing"]   = missing
    db["order_groups"][str(group_key)]["confirmed"] = confirmed
    save()

    items     = group["items"]
    available = [items[i] for i in range(len(items)) if i not in missing]

    if not available:
        _booking_cancel(call, group_key)
        return

    uid = group["uid"]
    missing_txt   = "\n".join(
        f"  ❌ {items[i]['n']} {items[i]['w']}" for i in missing
    )
    available_txt = "\n".join(
        f"  ✅ {a['n']} {a['w']}" for a in available
    )
    cl_mk = kb.client_confirm_kb(str(group_key))
    try:
        bot.send_message(
            int(uid),
            f"⚠️ *Часть позиций отсутствует*\n\n"
            f"❌ Нет в наличии:\n{missing_txt}\n\n"
            f"✅ Доступно:\n{available_txt}\n\n"
            f"Вы согласны на заказ из доступных позиций?",
            parse_mode="Markdown",
            reply_markup=cl_mk
        )
    except Exception as e:
        print(f"[booking_item_no notify] {e}")

    bot.answer_callback_query(call.id, f"❌ Позиция {idx+1} — нет в наличии")


@bot.callback_query_handler(func=lambda c: c.data.startswith("cl_confirm_"))
def cl_confirm(call):
    group_key = call.data.replace("cl_confirm_", "")
    group     = _get_group(group_key)
    if not group:
        return
    bot.answer_callback_query(call.id, "✅ Подтверждено!")

    missing = group.get("missing", [])
    items   = group["items"]

    for i in missing:
        if i < len(items):
            oid   = items[i].get("id")
            order = next((o for o in db["orders"] if o["id"] == str(oid)), None)
            if order:
                order["status"] = "Отменен (частично)"
    save()

    first_available_oid = None
    for i, item in enumerate(items):
        if i not in missing:
            first_available_oid = item.get("id")
            break

    adm_mk = types.InlineKeyboardMarkup()
    if first_available_oid:
        adm_mk.add(
            types.InlineKeyboardButton(
                "✅ ДАТЬ РЕКВИЗИТЫ",
                callback_data=f"op_ok_{first_available_oid}"
            ),
            types.InlineKeyboardButton(
                "❌ ОТМЕНИТЬ",
                callback_data=f"op_no_{first_available_oid}"
            )
        )
    notify_staff(
        f"✅ *Клиент подтвердил остаток* по заказу #{group_key}\n"
        f"👤 {group['login']}\nДайте реквизиты для оплаты.",
        adm_mk
    )
    bot.send_message(
        call.message.chat.id,
        "✅ *Ваш заказ подтверждён!*\n"
        "Ожидайте реквизиты от оператора.",
        parse_mode="Markdown"
    )


@bot.callback_query_handler(func=lambda c: c.data.startswith("cl_cancel_"))
def cl_cancel(call):
    group_key = call.data.replace("cl_cancel_", "")
    group     = _get_group(group_key)
    if not group:
        return
    bot.answer_callback_query(call.id)

    for oid in group["orders"]:
        order = next((o for o in db["orders"] if o["id"] == str(oid)), None)
        if order:
            order["status"] = "Отменен клиентом"
    save()

    notify_staff(
        f"❌ Клиент *{group['login']}* отказался от остатка по заказу #{group_key}"
    )
    bot.send_message(
        call.message.chat.id,
        "❌ *Заказ отменён.*\nВы можете оформить новый заказ.",
        parse_mode="Markdown",
        reply_markup=kb.main_kb()
    )

# ════════════════════════════════════════════════
# ЗАКАЗЫ ОПЕРАТОРА/АДМИНА
# ════════════════════════════════════════════════
@bot.callback_query_handler(func=lambda c: c.data.startswith("op_"))
def admin_order(call):
    if not is_operator_or_admin(call.from_user.id):
        return
    parts  = call.data.split("_")
    action = parts[1]
    oid    = parts[2]
    order  = next((o for o in db["orders"] if o["id"] == oid), None)
    if not order:
        return bot.answer_callback_query(call.id, "❌ Заказ не найден")

    if action == "ok":
        msg = bot.send_message(
            call.message.chat.id,
            f"💵 Заказ #{oid} | Шаг 1 — введите точную сумму:"
        )
        bot.register_next_step_handler(msg, op_ok_amount, oid)
    elif action == "no":
        order["status"] = "Отклонен"
        save()
        try:
            bot.send_message(
                order["uid"],
                f"❌ *Заказ #{oid} отклонен.*",
                parse_mode="Markdown"
            )
        except:
            pass
        try:
            bot.edit_message_text(
                f"❌ Заказ #{oid} отклонен.",
                call.message.chat.id, call.message.id
            )
        except:
            pass
    elif action == "deliver":
        msg = bot.send_message(
            call.message.chat.id,
            f"📸 Заказ #{oid} | Пришлите фото клада:"
        )
        bot.register_next_step_handler(msg, op_deliver_photo, oid)


def op_ok_amount(message, oid):
    exact = message.text
    msg   = bot.send_message(message.chat.id, "💳 Шаг 2 — введите реквизиты:")
    bot.register_next_step_handler(msg, op_ok_reqs, oid, exact)


def op_ok_reqs(message, oid, exact):
    order = next((o for o in db["orders"] if o["id"] == str(oid)), None)
    if not order:
        return
    reqs = message.text
    order["status"] = "Ожидает оплаты"
    save()

    user_mk = types.InlineKeyboardMarkup()
    user_mk.add(types.InlineKeyboardButton(
        "🧾 ОТПРАВИТЬ ЧЕК", callback_data=f"send_proof_{oid}"
    ))
    uid = order["uid"]
    try:
        sent = bot.send_message(
            uid,
            f"💳 *РЕКВИЗИТЫ ДЛЯ ОПЛАТЫ*\n\n"
            f"📦 Заказ: #{oid}\n"
            f"💰 Сумма: *{exact}*\n"
            f"🔢 Реквизиты: `{reqs}`\n\n"
            f"⚠️ *Важно:* у вас *10 минут* чтобы оплатить и прислать чек.\n"
            f"После истечения времени реквизиты удалятся, "
            f"а оплаты будут заблокированы на 4 часа.",
            parse_mode="Markdown",
            reply_markup=user_mk
        )
        _schedule_delete_payment_msg(int(uid), sent.message_id, str(oid), uid)
    except Exception as e:
        print(f"[op_ok_reqs] {e}")
    bot.send_message(message.chat.id, "✅ Реквизиты отправлены.")


@bot.callback_query_handler(func=lambda c: c.data.startswith("send_proof_"))
def send_proof(call):
    oid = call.data.replace("send_proof_", "")
    bot.answer_callback_query(call.id)
    bot.send_message(call.message.chat.id, "📸 Пришлите фото чека:")
    bot.register_next_step_handler(call.message, receive_proof, oid)


def receive_proof(message, oid):
    if message.content_type != 'photo':
        bot.send_message(message.chat.id, "❌ Пришлите именно фото!")
        return
    adm_mk = types.InlineKeyboardMarkup()
    adm_mk.add(
        types.InlineKeyboardButton("✅ ПОДТВЕРДИТЬ", callback_data=f"proof_ok_{oid}"),
        types.InlineKeyboardButton("❌ ФЕЙК",       callback_data=f"proof_no_{oid}")
    )
    try:
        bot.forward_message(ADMIN_ID, message.chat.id, message.id)
    except:
        pass
    notify_staff(f"🧾 *ЧЕК #{oid}*\n👤 Юзер: `{message.from_user.id}`", adm_mk)
    bot.send_message(message.chat.id, "✅ Чек отправлен! Ожидайте подтверждения.")


@bot.callback_query_handler(func=lambda c:
    c.data.startswith("proof_ok_") or c.data.startswith("proof_no_")
)
def proof_manage(call):
    ok  = call.data.startswith("proof_ok_")
    oid = call.data.replace("proof_ok_", "").replace("proof_no_", "")
    order = next((o for o in db["orders"] if o["id"] == oid), None)
    if not order:
        return

    if ok:
        order["status"] = "Оплачен, выдача"
        save()
        adm_mk = types.InlineKeyboardMarkup()
        adm_mk.add(types.InlineKeyboardButton(
            "🎁 ВЫДАТЬ ТОВАР", callback_data=f"op_deliver_{oid}"
        ))
        try:
            bot.send_message(
                order["uid"],
                "✅ *Оплата подтверждена! Ожидайте выдачи.*",
                parse_mode="Markdown"
            )
        except:
            pass
        try:
            bot.edit_message_text(
                f"✅ Оплата #{oid} подтверждена.",
                call.message.chat.id, call.message.id,
                reply_markup=adm_mk
            )
        except:
            pass
    else:
        order["status"] = "Чек не прошел"
        save()
        try:
            bot.send_message(
                order["uid"],
                f"❌ Чек по заказу #{oid} не прошел проверку."
            )
        except:
            pass
        try:
            bot.edit_message_text(
                f"❌ Чек #{oid} отклонен.",
                call.message.chat.id, call.message.id
            )
        except:
            pass


def op_deliver_photo(message, oid):
    if message.content_type != 'photo':
        bot.send_message(message.chat.id, "❌ Пришлите фото!")
        return
    photo_id = message.photo[-1].file_id
    msg      = bot.send_message(message.chat.id, "📍 Шаг 2 — введите адрес клада:")
    bot.register_next_step_handler(msg, op_deliver_text, oid, photo_id)


def op_deliver_text(message, oid, photo_id):
    order = next((o for o in db["orders"] if o["id"] == oid), None)
    if not order:
        return
    order["status"] = "Выдан"
    save()
    uid = order["uid"]
    try:
        bot.send_photo(
            uid, photo_id,
            caption=f"✅ *Заказ #{oid} готов!*\n\n📍 {message.text}",
            parse_mode="Markdown"
        )
    except Exception as e:
        print(f"[op_deliver_text] {e}")
    bot.send_message(message.chat.id, f"✅ Товар #{oid} выдан.")

# ════════════════════════════════════════════════
# /book — АКТИВНЫЕ БРОНИ
# ════════════════════════════════════════════════
def get_active_orders():
    return [o for o in db["orders"] if o.get("status") in ACTIVE_STATUSES]


def build_order_card(order, idx, total):
    icons = {
        "Ожидает подтверждения": "🟡",
        "Ожидает оплаты":       "🔵",
        "Оплачен, выдача":      "🟢",
        "Оплачено (Баланс)":    "🟢"
    }
    icon = icons.get(order.get("status"), "⚪")
    return (
        f"📋 *БРОНЬ #{order['id']}* ({idx + 1}/{total})\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"👤 {order.get('login', '—')} | 🆔 `{order.get('uid', '—')}`\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"📦 {order.get('item')} {order.get('weight')}\n"
        f"📍 {order.get('dist')}\n"
        f"💳 {order.get('method')}\n"
        f"💵 К оплате: *{order.get('final_pay')} грн*\n"
        f"📅 {order.get('date', '—')}\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"{icon} {order.get('status')}"
    )


@bot.message_handler(commands=['book'])
def cmd_book(message):
    if not is_operator_or_admin(message.from_user.id):
        return
    active = get_active_orders()
    if not active:
        return bot.send_message(
            message.chat.id,
            "✅ Активных броней нет.",
            parse_mode="Markdown"
        )
    order = active[0]
    bot.send_message(
        message.chat.id,
        build_order_card(order, 0, len(active)),
        parse_mode="Markdown",
        reply_markup=kb.book_nav_kb(0, len(active), order['id'], order['status'])
    )


@bot.callback_query_handler(func=lambda c: c.data.startswith("book_nav_"))
def book_navigate(call):
    if not is_operator_or_admin(call.from_user.id):
        return
    idx    = int(call.data.replace("book_nav_", ""))
    active = get_active_orders()
    if not active:
        return safe_edit(call, "✅ Активных броней нет.")
    idx   = max(0, min(idx, len(active) - 1))
    order = active[idx]
    safe_edit(
        call,
        build_order_card(order, idx, len(active)),
        kb.book_nav_kb(idx, len(active), order['id'], order['status'])
    )


@bot.callback_query_handler(func=lambda c: c.data == "book_refresh")
def book_refresh(call):
    if not is_operator_or_admin(call.from_user.id):
        return
    active = get_active_orders()
    if not active:
        return safe_edit(call, "✅ Активных броней нет.")
    order = active[0]
    safe_edit(
        call,
        build_order_card(order, 0, len(active)),
        kb.book_nav_kb(0, len(active), order['id'], order['status'])
    )
    bot.answer_callback_query(call.id, "🔄 Обновлено!")


@bot.callback_query_handler(func=lambda c: c.data == "book_noop")
def book_noop(call):
    bot.answer_callback_query(call.id)

# ════════════════════════════════════════════════
# КАБИНЕТ
# ════════════════════════════════════════════════
@bot.message_handler(func=lambda m: m.text == "👤 Кабинет")
def cabinet(message):
    acc = check_auth(message)
    if not acc:
        return
    uid = str(message.from_user.id)
    np  = acc.get("np_data", {})
    bonus_uah = round(acc.get('bonuses', 0) * 0.10, 2)
    txt = (
        f"👤 *АККАУНТ:* {acc['login']}\n"
        f"🆔 TID: `{uid}`\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"💰 Баланс: *{acc.get('balance', 0)} грн*\n"
        f"💎 Бонусы: {acc.get('bonuses', 0)} (~{bonus_uah} грн)\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"🛒 Покупок: {acc.get('purchases', 0)}\n"
        f"🔄 Перезакладов: {acc.get('pereklads', 0)}\n"
        f"❌ Ненаходов: {acc.get('nenahods', 0)}\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"🎁 Реф. код: `{acc.get('ref_code', '—')}`\n"
        f"👥 Рефералов: {len(acc.get('referrals', []))}\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"🚚 Данные НП:\n"
        f"📍 {np.get('city', '—')}\n"
        f"👤 {np.get('fio', '—')}\n"
        f"📱 {np.get('phone', '—')}\n"
        f"🏢 {np.get('post', '—')}\n"
        f"━━━━━━━━━━━━━━━━━━"
    )
    bot.send_message(
        message.chat.id, txt,
        parse_mode="Markdown",
        reply_markup=kb.cabinet_kb()
    )


@bot.callback_query_handler(func=lambda c: c.data == "show_ref")
def show_ref(call):
    acc = check_auth_call(call)
    if not acc:
        return
    bot.answer_callback_query(call.id)
    ref_code = acc.get("ref_code", "—")
    bot_info = bot.get_me()
    ref_link = f"https://t.me/{bot_info.username}?start={ref_code}"
    bot.send_message(
        call.message.chat.id,
        f"🎁 *РЕФЕРАЛЬНАЯ СИСТЕМА*\n\n"
        f"Твоя ссылка:\n`{ref_link}`\n\n"
        f"▸ За регистрацию друга: +4 бонуса (0.40 грн)\n"
        f"▸ За каждые 100 грн покупки друга: +20 бонусов (2 грн)\n\n"
        f"Отправь ссылку другу — получай бонусы автоматически!",
        parse_mode="Markdown"
    )

# ════════════════════════════════════════════════
# ДАННЫЕ НП
# ════════════════════════════════════════════════
@bot.callback_query_handler(func=lambda c: c.data == "edit_np")
def edit_np1(call):
    bot.answer_callback_query(call.id)
    bot.send_message(
        call.message.chat.id,
        "📍 Введите *Область и Город*:",
        parse_mode="Markdown"
    )
    bot.register_next_step_handler(call.message, edit_np2)


def edit_np2(msg):
    uid = str(msg.from_user.id)
    user_sessions[uid] = {'tmp_city': msg.text}
    bot.send_message(msg.chat.id, "👤 *ФИО получателя:*", parse_mode="Markdown")
    bot.register_next_step_handler(msg, edit_np3)


def edit_np3(msg):
    uid = str(msg.from_user.id)
    user_sessions[uid]['tmp_fio'] = msg.text
    bot.send_message(msg.chat.id, "📱 *Номер телефона:*", parse_mode="Markdown")
    bot.register_next_step_handler(msg, edit_np4)


def edit_np4(msg):
    uid = str(msg.from_user.id)
    user_sessions[uid]['tmp_phone'] = msg.text
    bot.send_message(msg.chat.id, "🏢 *Номер отделения НП:*", parse_mode="Markdown")
    bot.register_next_step_handler(msg, edit_np5)


def edit_np5(msg):
    uid  = str(msg.from_user.id)
    akey = database.get_active_key(db, uid)
    if not akey:
        return
    s = user_sessions.get(uid, {})
    db["users"][uid]["accounts"][akey]["np_data"] = {
        "city":  s.get('tmp_city', ''),
        "fio":   s.get('tmp_fio', ''),
        "phone": s.get('tmp_phone', ''),
        "post":  msg.text
    }
    save()
    user_sessions.pop(uid, None)
    bot.send_message(msg.chat.id, "✅ Данные НП сохранены!", reply_markup=kb.main_kb())

# ════════════════════════════════════════════════
# ПОПОЛНЕНИЕ БАЛАНСА
# ════════════════════════════════════════════════
@bot.callback_query_handler(func=lambda c: c.data == "topup_menu")
def topup_menu(call):
    bot.answer_callback_query(call.id)
    safe_edit(
        call,
        f"💰 *Выберите способ пополнения:*\n"
        f"💳 Карта: от *{MIN_TOPUP} грн*\n"
        f"🪙 Крипта: от *{MIN_TOPUP_CRYPTO} грн*",
        kb.topup_kb()
    )


@bot.callback_query_handler(func=lambda c: c.data == "back_to_cab")
def back_to_cab(call):
    bot.answer_callback_query(call.id)
    try:
        bot.delete_message(call.message.chat.id, call.message.id)
    except:
        pass
    cabinet(call.message)


@bot.callback_query_handler(func=lambda c: c.data.startswith("topup_method_"))
def topup_method(call):
    bot.answer_callback_query(call.id)
    uid     = str(call.from_user.id)
    is_card = "card" in call.data
    method  = "Карта" if is_card else "Крипто"
    minimum = MIN_TOPUP if is_card else MIN_TOPUP_CRYPTO
    user_sessions[uid] = {'topup_method': method, 'topup_min': minimum}
    bot.send_message(
        call.message.chat.id,
        f"💵 Введите сумму пополнения (грн):\n_Минимум: {minimum} грн_",
        parse_mode="Markdown"
    )
    bot.register_next_step_handler(call.message, topup_request)


def topup_request(message):
    uid = str(message.from_user.id)
    if not message.text.isdigit():
        bot.send_message(message.chat.id, "❌ Введите целое число.")
        return
    amount  = int(message.text)
    minimum = user_sessions.get(uid, {}).get('topup_min', MIN_TOPUP)
    if amount < minimum:
        bot.send_message(
            message.chat.id,
            f"❌ Минимальная сумма пополнения — *{minimum} грн*",
            parse_mode="Markdown"
        )
        return
    akey, acc = get_acc_by_tid(uid)
    if not acc:
        bot.send_message(message.chat.id, "❌ Ошибка авторизации.")
        return
    method = user_sessions.get(uid, {}).get('topup_method', '—')
    adm_mk = types.InlineKeyboardMarkup(row_width=1)
    adm_mk.add(
        types.InlineKeyboardButton(
            "📨 ПРИНЯТЬ И ДАТЬ РЕКВИЗИТЫ",
            callback_data=f"adm_top_req_{uid}_{amount}"
        ),
        types.InlineKeyboardButton(
            "❌ ОТКЛОНИТЬ",
            callback_data=f"adm_top_no_{uid}"
        )
    )
    notify_staff(
        f"💰 *ЗАЯВКА НА ПОПОЛНЕНИЕ*\n"
        f"👤 {acc['login']} | 🆔 `{uid}`\n"
        f"💵 {amount} грн\n"
        f"💳 {method}",
        adm_mk
    )
    bot.send_message(
        message.chat.id,
        "⏳ Заявка отправлена! Ожидайте реквизиты.",
        reply_markup=kb.main_kb()
    )


@bot.callback_query_handler(func=lambda c: c.data.startswith("adm_top_"))
def adm_top(call):
    if not is_operator_or_admin(call.from_user.id):
        return
    parts  = call.data.split("_")
    action = parts[2]
    target = parts[3]
    if action == "req":
        msg = bot.send_message(call.message.chat.id, "Шаг 1 — точная сумма к оплате:")
        bot.register_next_step_handler(msg, adm_top_amount, target)
    elif action == "no":
        try:
            bot.send_message(target, "❌ Заявка на пополнение отклонена.")
        except:
            pass
        try:
            bot.edit_message_text(
                f"❌ Пополнение {target} отклонено.",
                call.message.chat.id, call.message.id
            )
        except:
            pass


def adm_top_amount(message, target):
    exact = message.text
    msg   = bot.send_message(message.chat.id, "Шаг 2 — введите реквизиты:")
    bot.register_next_step_handler(msg, adm_top_reqs, target, exact)


def adm_top_reqs(message, target, exact):
    reqs    = message.text
    user_mk = types.InlineKeyboardMarkup()
    user_mk.add(types.InlineKeyboardButton(
        "🧾 ОТПРАВИТЬ ЧЕК", callback_data="send_receipt_topup"
    ))
    user_sessions[target] = {'topup_exact': exact}
    try:
        bot.send_message(
            int(target),
            f"💳 *РЕКВИЗИТЫ ДЛЯ ПОПОЛНЕНИЯ*\n\n"
            f"💰 Сумма: *{exact}*\n"
            f"🔢 Реквизиты: `{reqs}`\n\n"
            f"⚠️ У вас *10 минут* чтобы оплатить и прислать чек.",
            parse_mode="Markdown",
            reply_markup=user_mk
        )
    except Exception as e:
        print(f"[adm_top_reqs] {e}")
    bot.send_message(message.chat.id, "✅ Реквизиты отправлены.")


@bot.callback_query_handler(func=lambda c: c.data == "send_receipt_topup")
def receipt_step(call):
    bot.answer_callback_query(call.id)
    bot.send_message(call.message.chat.id, "📸 Пришлите фото чека:")
    bot.register_next_step_handler(call.message, receive_topup_receipt)


def receive_topup_receipt(message):
    uid = str(message.from_user.id)
    if message.content_type != 'photo':
        bot.send_message(message.chat.id, "❌ Пришлите фото!")
        return
    adm_mk = types.InlineKeyboardMarkup()
    adm_mk.add(
        types.InlineKeyboardButton("✅ ЗАЧИСЛИТЬ", callback_data=f"final_top_ok_{uid}"),
        types.InlineKeyboardButton("❌ ФЕЙК ЧЕК", callback_data=f"final_top_no_{uid}")
    )
    try:
        bot.forward_message(ADMIN_ID, message.chat.id, message.id)
    except:
        pass
    notify_staff(f"🧾 *ЧЕК НА ПОПОЛНЕНИЕ*\n👤 Юзер: `{uid}`", adm_mk)
    bot.send_message(message.chat.id, "✅ Чек получен! Ожидайте зачисления.")


@bot.callback_query_handler(func=lambda c: c.data.startswith("final_top_"))
def final_topup(call):
    if not is_operator_or_admin(call.from_user.id):
        return
    parts  = call.data.split("_")
    action = parts[2]
    target = parts[3]
    if action == "ok":
        msg = bot.send_message(call.message.chat.id, "💵 Сколько зачислить?")
        bot.register_next_step_handler(msg, apply_topup, target)
    else:
        try:
            bot.send_message(target, "❌ Чек не прошел проверку.")
        except:
            pass
        try:
            bot.edit_message_text(
                "❌ Чек отклонен.",
                call.message.chat.id, call.message.id
            )
        except:
            pass


def apply_topup(message, target):
    if not message.text.isdigit():
        bot.send_message(message.chat.id, "❌ Введите число.")
        return
    amount    = int(message.text)
    akey, acc = get_acc_by_tid(target)
    if acc:
        db["users"][target]["accounts"][akey]["balance"] += amount
        save()
        try:
            bot.send_message(
                int(target),
                f"✅ *Баланс пополнен на {amount} грн!*",
                parse_mode="Markdown"
            )
        except:
            pass
    bot.send_message(message.chat.id, f"✅ Зачислено {amount} грн.")
    log_channel(
        f"💰 *Пополнение баланса*\n"
        f"👤 {acc['login'] if acc else '—'} | 🆔 `{target}`\n"
        f"💵 +{amount} грн\n"
        f"📅 {datetime.now().strftime('%d.%m.%Y %H:%M')}"
    )

# ════════════════════════════════════════════════
# ПРОЧЕЕ (кнопки главного меню)
# ════════════════════════════════════════════════
@bot.message_handler(func=lambda m: m.text == "👨‍💻 Оператор")
def operator_btn(message):
    bot.send_message(message.chat.id, f"👨‍💻 Оператор: {OPERATOR_USER}")


@bot.message_handler(func=lambda m: m.text == "💼 Работа")
def work_info(message):
    bot.send_message(
        message.chat.id,
        f"💼 Залог от 10 000 грн. Писать: {OPERATOR_USER}"
    )


@bot.message_handler(func=lambda m: m.text == "❌ НЕ НАХОД?!")
def not_found(message):
    bot.send_message(message.chat.id, f"⚠️ Связь с оператором: {OPERATOR_USER}")

# ════════════════════════════════════════════════
# АДМИН-ПАНЕЛЬ (/admin)
# ════════════════════════════════════════════════
@bot.message_handler(commands=['admin'])
def admin_panel(message):
    if not is_operator_or_admin(message.from_user.id):
        return
    role = database.get_role(db, message.from_user.id)
    mk   = kb.admin_kb() if role == database.ROLE_ADMIN else kb.operator_kb()
    if role == database.ROLE_ADMIN:
        mk.add(types.InlineKeyboardButton(
            "⚙️ Настройки безопасности", callback_data="adm_security"
        ))
    bot.send_message(
        message.chat.id,
        "🛠 *ПАНЕЛЬ УПРАВЛЕНИЯ REX*",
        parse_mode="Markdown",
        reply_markup=mk
    )


@bot.callback_query_handler(func=lambda c: c.data == "adm_security")
def adm_security(call):
    if call.from_user.id != ADMIN_ID:
        return bot.answer_callback_query(call.id, "⛔ Только для админа", show_alert=True)
    status = "ВКЛЮЧЕНЫ" if db.get("security_reminders_enabled", True) else "ВЫКЛЮЧЕНЫ"
    mk = types.InlineKeyboardMarkup()
    mk.add(types.InlineKeyboardButton("🔄 Переключить", callback_data="toggle_reminders"))
    mk.add(types.InlineKeyboardButton("🔙 Назад", callback_data="adm_back"))
    bot.answer_callback_query(call.id)
    safe_edit(
        call,
        f"⚙️ *НАСТРОЙКИ БЕЗОПАСНОСТИ*\n\n"
        f"Напоминания каждые 10 мин: *{status}*",
        mk
    )


@bot.callback_query_handler(func=lambda c: c.data == "toggle_reminders")
def toggle_reminders(call):
    if call.from_user.id != ADMIN_ID:
        return bot.answer_callback_query(call.id, "⛔ Только для админа", show_alert=True)
    current = db.get("security_reminders_enabled", True)
    db["security_reminders_enabled"] = not current
    database.save_db(db)
    status = "ВКЛЮЧЕНЫ" if not current else "ВЫКЛЮЧЕНЫ"
    bot.answer_callback_query(call.id, f"✅ Напоминания {status}")
    mk = types.InlineKeyboardMarkup()
    mk.add(types.InlineKeyboardButton("🔄 Переключить", callback_data="toggle_reminders"))
    mk.add(types.InlineKeyboardButton("🔙 Назад", callback_data="adm_back"))
    try:
        bot.edit_message_text(
            f"⚙️ *НАСТРОЙКИ БЕЗОПАСНОСТИ*\n\n"
            f"Напоминания каждые 10 мин: *{status}*",
            call.message.chat.id, call.message.id,
            parse_mode="Markdown",
            reply_markup=mk
        )
    except:
        pass


@bot.callback_query_handler(func=lambda c: c.data == "adm_back")
def adm_back(call):
    if not is_operator_or_admin(call.from_user.id):
        return
    role = database.get_role(db, call.from_user.id)
    mk   = kb.admin_kb() if role == database.ROLE_ADMIN else kb.operator_kb()
    safe_edit(call, "🛠 *ПАНЕЛЬ УПРАВЛЕНИЯ REX*", mk)


@bot.callback_query_handler(func=lambda c: c.data == "adm_stats")
def adm_stats(call):
    if not is_operator_or_admin(call.from_user.id):
        return
    bot.answer_callback_query(call.id)
    total_acc    = sum(len(u["accounts"]) for u in db["users"].values())
    total_ord    = len(db.get("orders", []))
    total_bal    = sum(
        acc.get("balance", 0)
        for u in db["users"].values()
        for acc in u["accounts"].values()
    )
    active_ord   = len(get_active_orders())
    total_promos = len(db.get("promos", {}))
    bot.send_message(
        call.message.chat.id,
        f"📊 *СТАТИСТИКА REX SHOP:*\n\n"
        f"👥 Аккаунтов: *{total_acc}*\n"
        f"📦 Заказов всего: *{total_ord}*\n"
        f"🟡 Активных броней: *{active_ord}*\n"
        f"💰 Сумма балансов: *{total_bal} грн*\n"
        f"🎟 Промокодов: *{total_promos}*",
        parse_mode="Markdown"
    )


@bot.callback_query_handler(func=lambda c: c.data == "adm_export_excel")
def adm_export(call):
    if not is_operator_or_admin(call.from_user.id):
        return
    bot.answer_callback_query(call.id)
    bot.send_message(call.message.chat.id, "⏳ Генерирую Excel...")
    path = export_user_database_excel(db)
    with open(path, 'rb') as f:
        bot.send_document(call.message.chat.id, f, caption="📊 База REX SHOP")
    os.remove(path)

# ════════════════════════════════════════════════
# УПРАВЛЕНИЕ РОЛЯМИ (по ЛОГИНУ или TG ID)
# ════════════════════════════════════════════════
@bot.callback_query_handler(func=lambda c: c.data == "adm_roles")
def adm_roles(call):
    if call.from_user.id != ADMIN_ID:
        return bot.answer_callback_query(call.id, "⛔ Только для администратора", show_alert=True)
    bot.answer_callback_query(call.id)
    safe_edit(call, "👥 *Управление ролями*\nВыберите действие:", kb.roles_kb())


@bot.callback_query_handler(func=lambda c:
    c.data.startswith("role_set_") or
    c.data == "role_remove" or
    c.data == "role_list"
)
def roles_action(call):
    if call.from_user.id != ADMIN_ID:
        return bot.answer_callback_query(call.id, "⛔ Только для администратора", show_alert=True)
    bot.answer_callback_query(call.id)

    if call.data == "role_list":
        staff = database.get_all_staff(db)
        if not staff:
            return bot.send_message(call.message.chat.id, "📋 Персонал не назначен.")
        txt = "📋 *ПЕРСОНАЛ:*\n━━━━━━━━━━━━━━\n"
        for tid, role in staff.items():
            # Ищем логин
            login = "—"
            user = db["users"].get(tid)
            if user:
                for akey, acc in user.get("accounts", {}).items():
                    login = acc.get("login", "—")
                    break
            txt += f"🆔 `{tid}` | 👤 {login} — *{role}*\n"
        bot.send_message(call.message.chat.id, txt, parse_mode="Markdown")
        return

    if call.data == "role_set_operator":
        role_to_set = database.ROLE_OPERATOR
    elif call.data == "role_set_helper":
        role_to_set = database.ROLE_HELPER
    elif call.data == "role_remove":
        role_to_set = database.ROLE_USER
    else:
        return

    uid = str(call.from_user.id)
    user_sessions[uid] = {'role_to_set': role_to_set}
    action_txt = {
        database.ROLE_OPERATOR: "Назначить оператора",
        database.ROLE_HELPER:   "Назначить хелпера",
        database.ROLE_USER:     "Снять роль"
    }.get(role_to_set, "")

    msg = bot.send_message(
        call.message.chat.id,
        f"👤 *{action_txt}*\n\n"
        f"Введите *Логин в шопе* или *Telegram ID* пользователя:",
        parse_mode="Markdown"
    )
    bot.register_next_step_handler(msg, _role_apply)


def _role_apply(message):
    uid          = str(message.from_user.id)
    role         = user_sessions.get(uid, {}).get('role_to_set', database.ROLE_USER)
    target_input = message.text.strip()

    target_tid = None

    # 1. Ищем по логину
    for tid, udata in db["users"].items():
        for akey, acc in udata.get("accounts", {}).items():
            if acc.get("login") == target_input:
                target_tid = tid
                break
        if target_tid:
            break

    # 2. Если не нашли по логину — проверяем как ID
    if not target_tid and target_input.lstrip('-').isdigit():
        target_tid = target_input
    elif not target_tid:
        bot.send_message(
            message.chat.id,
            "❌ Пользователь не найден (ни по логину, ни по ID)."
        )
        user_sessions.pop(uid, None)
        return

    database.set_role(db, target_tid, role)

    role_labels = {
        database.ROLE_OPERATOR: "Оператор",
        database.ROLE_HELPER:   "Хелпер",
        database.ROLE_USER:     "Пользователь (роль снята)"
    }

    try:
        if role in (database.ROLE_ADMIN, database.ROLE_OPERATOR, database.ROLE_HELPER):
            _set_admin_commands(int(target_tid))
        else:
            _set_user_commands(int(target_tid))
    except Exception as e:
        print(f"[role commands update] {e}")

    try:
        bot.send_message(
            int(target_tid),
            f"🔔 Вам назначена роль: *{role_labels.get(role, role)}*",
            parse_mode="Markdown"
        )
    except:
        pass

    bot.send_message(
        message.chat.id,
        f"✅ Роль *{role_labels.get(role, role)}* назначена для `{target_tid}`",
        parse_mode="Markdown"
    )
    user_sessions.pop(uid, None)

# ════════════════════════════════════════════════
# ПРОМОКОДЫ (АДМИН — через панель)
# ════════════════════════════════════════════════
@bot.callback_query_handler(func=lambda c: c.data == "adm_promos")
def adm_promos(call):
    if not is_operator_or_admin(call.from_user.id):
        return
    bot.answer_callback_query(call.id)
    safe_edit(call, "🎟 *Управление промокодами*", kb.promos_admin_kb())


@bot.callback_query_handler(func=lambda c: c.data == "promo_create")
def promo_create_cb(call):
    if not is_operator_or_admin(call.from_user.id):
        return
    bot.answer_callback_query(call.id)
    bot.send_message(
        call.message.chat.id,
        "🎟 Введите данные: *СУММА КОЛИЧЕСТВО_АКТИВАЦИЙ*\n\n"
        "Пример: `500 10`",
        parse_mode="Markdown"
    )
    bot.register_next_step_handler(call.message, _mkpromo_step)


@bot.callback_query_handler(func=lambda c: c.data == "promo_list")
def promo_list_cb(call):
    if not is_operator_or_admin(call.from_user.id):
        return
    bot.answer_callback_query(call.id)
    promos = db.get("promos", {})
    if not promos:
        return bot.send_message(call.message.chat.id, "📋 Промокодов нет.")
    txt = "📋 *ПРОМОКОДЫ:*\n━━━━━━━━━━━━━━\n"
    for code, data in promos.items():
        status = "✅" if data["uses_left"] > 0 else "❌"
        txt += (
            f"{status} `{code}` — {data['amount']} грн | "
            f"{data['uses_left']}/{data['uses_total']}\n"
        )
    bot.send_message(call.message.chat.id, txt, parse_mode="Markdown")

# ════════════════════════════════════════════════
# /report — ОТЧЁТ
# ════════════════════════════════════════════════
@bot.message_handler(commands=['report'])
def cmd_report(message):
    if not is_operator_or_admin(message.from_user.id):
        return
    bot.send_message(
        message.chat.id,
        "📊 Выберите тип отчёта:",
        parse_mode="Markdown",
        reply_markup=kb.report_type_kb()
    )


@bot.callback_query_handler(func=lambda c: c.data == "adm_report_menu")
def adm_report_menu(call):
    if not is_operator_or_admin(call.from_user.id):
        return
    bot.answer_callback_query(call.id)
    bot.send_message(
        call.message.chat.id,
        "📊 Выберите тип отчёта:",
        parse_mode="Markdown",
        reply_markup=kb.report_type_kb()
    )


@bot.callback_query_handler(func=lambda c: c.data.startswith("rpt_type_"))
def report_type_cb(call):
    if not is_operator_or_admin(call.from_user.id):
        return
    uid  = str(call.from_user.id)
    kind = call.data.replace("rpt_type_", "")
    user_sessions[uid] = user_sessions.get(uid, {})
    user_sessions[uid]["report_kind"] = kind
    bot.answer_callback_query(call.id)
    if kind == "users":
        _generate_report(call.message.chat.id, "users", "all")
        return
    bot.send_message(
        call.message.chat.id,
        "📅 Выберите период отчёта:",
        parse_mode="Markdown",
        reply_markup=kb.report_period_kb()
    )


@bot.callback_query_handler(func=lambda c: c.data.startswith("rep_"))
def report_period_cb(call):
    if not is_operator_or_admin(call.from_user.id):
        return
    uid        = str(call.from_user.id)
    kind       = user_sessions.get(uid, {}).get("report_kind", "fin")
    period_map = {
        "rep_today":     "today",
        "rep_yesterday": "yesterday",
        "rep_week":      "week",
        "rep_month":     "month",
        "rep_all":       "all"
    }
    if call.data == "rep_manual":
        bot.answer_callback_query(call.id)
        bot.send_message(
            call.message.chat.id,
            "✍️ Введите диапазон дат:\n`18.04.2026-19.04.2026`",
            parse_mode="Markdown"
        )
        bot.register_next_step_handler(call.message, report_manual_dates, kind)
        return
    period = period_map.get(call.data, "all")
    bot.answer_callback_query(call.id, "⏳ Генерирую...")
    _generate_report(call.message.chat.id, kind, period)


def report_manual_dates(message, kind="fin"):
    raw = message.text.strip()
    try:
        sep_pos = raw.index("-", 10)
        d1      = parse_date(raw[:sep_pos])
        d2      = parse_date(raw[sep_pos + 1:])
    except Exception:
        d1 = d2 = None
    if not d1 or not d2:
        bot.send_message(
            message.chat.id,
            "❌ Неверный формат. Пример: `18.04.2026-19.04.2026`",
            parse_mode="Markdown"
        )
        return
    _generate_report(message.chat.id, kind, (d1, d2))


def _generate_report(chat_id, kind, period):
    bot.send_message(chat_id, "⏳ Генерирую отчёт...")
    try:
        if kind == "users":
            path = export_user_database_excel(db)
            with open(path, 'rb') as f:
                bot.send_document(
                    chat_id, f,
                    caption="👤 Пользовательская база REX SHOP",
                    parse_mode="Markdown"
                )
            os.remove(path)
            return
        if kind == "fin":
            path = export_finance_to_excel(db, period)
            with open(path, 'rb') as f:
                bot.send_document(
                    chat_id, f,
                    caption="💰 *Финансовый отчёт REX SHOP*",
                    parse_mode="Markdown"
                )
            os.remove(path)
            return
        if kind == "both":
            path_u = export_user_database_excel(db)
            path_f = export_finance_to_excel(db, period)
            with open(path_u, 'rb') as f:
                bot.send_document(
                    chat_id, f,
                    caption="👤 *Пользовательская база REX SHOP*",
                    parse_mode="Markdown"
                )
            with open(path_f, 'rb') as f:
                bot.send_document(
                    chat_id, f,
                    caption="💰 *Финансовый отчёт REX SHOP*",
                    parse_mode="Markdown"
                )
            os.remove(path_u)
            os.remove(path_f)
    except Exception as e:
        bot.send_message(chat_id, f"❌ Ошибка генерации: {e}")

# ════════════════════════════════════════════════
# РЕДАКТОР ТОВАРОВ
# ════════════════════════════════════════════════
@bot.message_handler(commands=['fin'])
def cmd_fin_editor(message):
    if not is_operator_or_admin(message.from_user.id):
        return
    bot.send_message(
        message.chat.id,
        "✏️ *РЕДАКТОР ТОВАРОВ REX*\nВыберите категорию:",
        parse_mode="Markdown",
        reply_markup=kb.product_list_kb(get_products())
    )


@bot.callback_query_handler(func=lambda c: c.data == "adm_products")
def adm_products(call):
    if not is_operator_or_admin(call.from_user.id):
        return
    safe_edit(
        call,
        "✏️ *РЕДАКТОР ТОВАРОВ REX*\nВыберите категорию:",
        kb.product_list_kb(get_products())
    )


@bot.callback_query_handler(func=lambda c: c.data.startswith("fc_"))
def fin_cat(call):
    if not is_operator_or_admin(call.from_user.id):
        return
    cat_idx = int(call.data.replace("fc_", ""))
    cat     = _get_cat_by_idx(cat_idx)
    if not cat:
        return bot.answer_callback_query(call.id, "Категория не найдена")
    uid = str(call.from_user.id)
    user_sessions.setdefault(uid, {})['fin_cat_idx'] = cat_idx
    safe_edit(
        call,
        f"✏️ *{cat}*\nВыберите фасовку:",
        kb.product_sizes_kb(cat_idx, get_products())
    )


@bot.callback_query_handler(func=lambda c: c.data.startswith("fs_"))
def fin_size(call):
    if not is_operator_or_admin(call.from_user.id):
        return
    uid      = str(call.from_user.id)
    size_idx = int(call.data.replace("fs_", ""))
    cat_idx  = user_sessions.get(uid, {}).get('fin_cat_idx', 0)
    cat      = _get_cat_by_idx(cat_idx)
    size     = _get_size_by_idx(cat, size_idx)
    if not cat or not size:
        return bot.answer_callback_query(call.id, "Ошибка")
    user_sessions[uid]['fin_size_idx'] = size_idx
    products = get_products()
    pdata    = products.get(cat, {}).get(size, {})
    price    = pdata.get("price", "?") if isinstance(pdata, dict) else pdata
    cost     = pdata.get("cost", "—")  if isinstance(pdata, dict) else "—"
    photo_ok = "✅ Есть" if (isinstance(pdata, dict) and pdata.get("photo_id")) else "❌ Нет"
    safe_edit(
        call,
        f"✏️ *{cat}* | {size}\n\n"
        f"💵 Цена продажи: *{price} грн*\n"
        f"💸 Закупочная: *{cost} грн*\n"
        f"📷 Фото: {photo_ok}\n\n"
        f"Что изменить?",
        kb.product_edit_kb(cat_idx, size_idx)
    )


@bot.callback_query_handler(func=lambda c: c.data.startswith("fe_"))
def fin_edit(call):
    if not is_operator_or_admin(call.from_user.id):
        return
    parts    = call.data.split("_")
    field    = parts[1]
    cat_idx  = int(parts[2])
    size_idx = int(parts[3])
    uid      = str(call.from_user.id)
    cat      = _get_cat_by_idx(cat_idx)
    size     = _get_size_by_idx(cat, size_idx)
    if not cat or not size:
        return bot.answer_callback_query(call.id, "Ошибка")
    user_sessions[uid] = {
        'fin_field':    field,
        'fin_cat_idx':  cat_idx,
        'fin_size_idx': size_idx
    }
    labels = {
        "price": "новую цену продажи (грн)",
        "cost":  "новую закупочную цену (грн)",
        "name":  "новое название фасовки",
        "photo": "фото (пришлите картинку)"
    }
    bot.answer_callback_query(call.id)
    if field == "photo":
        bot.send_message(
            call.message.chat.id,
            f"📷 Пришлите фото для *{cat} {size}*:",
            parse_mode="Markdown"
        )
        bot.register_next_step_handler(call.message, fin_save_photo)
    else:
        msg = bot.send_message(
            call.message.chat.id,
            f"✏️ Введите {labels.get(field, field)}:"
        )
        bot.register_next_step_handler(msg, fin_save)


def fin_save(message):
    uid      = str(message.from_user.id)
    s        = user_sessions.get(uid, {})
    field    = s.get('fin_field')
    cat_idx  = s.get('fin_cat_idx')
    size_idx = s.get('fin_size_idx')
    cat      = _get_cat_by_idx(cat_idx)
    size     = _get_size_by_idx(cat, size_idx)
    if not all([field, cat, size]):
        bot.send_message(message.chat.id, "❌ Ошибка сессии.")
        return
    products = get_products()
    if field in ("price", "cost"):
        if not message.text.strip().isdigit():
            bot.send_message(message.chat.id, "❌ Введите целое число.")
            return
        val = int(message.text.strip())
        if not isinstance(products[cat][size], dict):
            products[cat][size] = {"price": products[cat][size], "cost": 0}
        products[cat][size][field] = val
    elif field == "name":
        new_name = message.text.strip()
        if not new_name:
            bot.send_message(message.chat.id, "❌ Название не может быть пустым.")
            return
        old_data = products[cat].pop(size)
        products[cat][new_name] = old_data
    db["products"] = products
    save()
    user_sessions.pop(uid, None)
    bot.send_message(
        message.chat.id,
        "✅ Сохранено!",
        reply_markup=kb.product_list_kb(get_products())
    )


def fin_save_photo(message):
    uid  = str(message.from_user.id)
    s    = user_sessions.get(uid, {})
    cat  = _get_cat_by_idx(s.get('fin_cat_idx'))
    size = _get_size_by_idx(cat, s.get('fin_size_idx'))
    if message.content_type != 'photo':
        bot.send_message(message.chat.id, "❌ Пришлите именно фото!")
        return
    photo_id = message.photo[-1].file_id
    products = get_products()
    if not isinstance(products[cat][size], dict):
        products[cat][size] = {"price": products[cat][size], "cost": 0}
    products[cat][size]["photo_id"] = photo_id
    db["products"] = products
    save()
    user_sessions.pop(uid, None)
    bot.send_message(
        message.chat.id,
        f"✅ Фото для *{cat} {size}* сохранено!",
        parse_mode="Markdown"
    )

# ════════════════════════════════════════════════
# РАССЫЛКА (ПАНЕЛЬ)
# ════════════════════════════════════════════════
@bot.callback_query_handler(func=lambda c: c.data == "adm_broadcast")
def adm_broadcast(call):
    if not is_operator_or_admin(call.from_user.id):
        return
    bot.answer_callback_query(call.id)
    uid = str(call.from_user.id)
    user_sessions[uid] = {}
    bot.send_message(
        call.message.chat.id,
        "📢 Введите текст рассылки:",
        parse_mode="Markdown"
    )
    bot.register_next_step_handler(call.message, broadcast_text)


def broadcast_text(message):
    uid = str(message.from_user.id)
    user_sessions[uid] = {'broadcast_text': message.text}
    mk = types.InlineKeyboardMarkup(row_width=1)
    mk.add(
        types.InlineKeyboardButton("📸 Добавить фото",      callback_data="bc_add_photo"),
        types.InlineKeyboardButton("🚀 Отправить без фото", callback_data="bc_send_now")
    )
    bot.send_message(message.chat.id, "Добавить фото к рассылке?", reply_markup=mk)


@bot.callback_query_handler(func=lambda c: c.data == "bc_add_photo")
def bc_add_photo(call):
    bot.answer_callback_query(call.id)
    bot.send_message(call.message.chat.id, "📸 Пришлите фото:")
    bot.register_next_step_handler(call.message, broadcast_photo)


def broadcast_photo(message):
    uid = str(message.from_user.id)
    if message.content_type != 'photo':
        bot.send_message(message.chat.id, "❌ Пришлите фото!")
        return
    user_sessions[uid]['broadcast_photo'] = message.photo[-1].file_id
    _do_broadcast(message.chat.id, uid)


@bot.callback_query_handler(func=lambda c: c.data == "bc_send_now")
def bc_send_now(call):
    bot.answer_callback_query(call.id)
    _do_broadcast(call.message.chat.id, str(call.from_user.id))


def _do_broadcast(chat_id, uid):
    s       = user_sessions.get(uid, {})
    text    = s.get('broadcast_text', '')
    photo   = s.get('broadcast_photo')
    count   = 0
    blocked = 0
    for tid in list(db["users"].keys()):
        try:
            if photo:
                bot.send_photo(int(tid), photo, caption=text, parse_mode="Markdown")
            else:
                bot.send_message(int(tid), text, parse_mode="Markdown")
            count += 1
            time.sleep(0.04)
        except Exception as e:
            blocked += 1
            print(f"[broadcast] {tid}: {e}")
    user_sessions.pop(uid, None)
    bot.send_message(
        chat_id,
        f"✅ *Рассылка завершена!*\n\n"
        f"📤 Получили: *{count}* чел.\n"
        f"🚫 Не доставлено: *{blocked}* чел.",
        parse_mode="Markdown"
    )
    log_channel(f"📢 Рассылка: доставлено {count} | ошибок {blocked}")

# ════════════════════════════════════════════════
# ПОИСК ЮЗЕРА / ИЗМЕНЕНИЕ ЗНАЧЕНИЙ
# ════════════════════════════════════════════════
@bot.callback_query_handler(func=lambda c: c.data == "adm_search_user")
def adm_search(call):
    if not is_operator_or_admin(call.from_user.id):
        return
    bot.answer_callback_query(call.id)
    bot.send_message(
        call.message.chat.id,
        "🔍 Введите *Telegram ID* или *Логин*:",
        parse_mode="Markdown"
    )
    bot.register_next_step_handler(call.message, adm_search_exec)


def adm_search_exec(message):
    target_input = message.text.strip()
    found_uid    = None
    found_acc    = None

    # 1. Ищем по логину
    for tid, udata in db["users"].items():
        for akey, acc in udata["accounts"].items():
            if acc.get("login", "").lower() == target_input.lower():
                found_uid = tid
                found_acc = acc
                break
        if found_uid:
            break

    # 2. Если не нашли — по ID
    if not found_uid and target_input.lstrip('-').isdigit():
        for tid, udata in db["users"].items():
            if tid == target_input:
                akey = udata.get("active_key")
                if akey and akey in udata["accounts"]:
                    found_uid = tid
                    found_acc = udata["accounts"][akey]
                    break

    if not found_acc:
        bot.send_message(message.chat.id, "❌ Пользователь не найден.")
        return

    bonus_uah = round(found_acc.get('bonuses', 0) * 0.10, 2)
    txt = (
        f"👤 *ЮЗЕР REX:*\n"
        f"🆔 TID: `{found_uid}`\n"
        f"👤 Логин: `{found_acc.get('login')}`\n"
        f"💰 Баланс: `{found_acc.get('balance', 0)} грн`\n"
        f"💎 Бонусы: `{found_acc.get('bonuses', 0)}` (~{bonus_uah} грн)\n"
        f"📦 Покупок: `{found_acc.get('purchases', 0)}`\n"
        f"👥 Рефералов: `{len(found_acc.get('referrals', []))}`\n"
        f"📅 Рег: {found_acc.get('reg_date', '—')}"
    )
    bot.send_message(
        message.chat.id, txt,
        parse_mode="Markdown",
        reply_markup=kb.user_manage_kb(found_uid)
    )


@bot.callback_query_handler(func=lambda c: c.data.startswith("edit_val_"))
def edit_val_step1(call):
    if not is_operator_or_admin(call.from_user.id):
        return
    parts    = call.data.split("_")
    type_val = parts[2]
    target   = parts[3]
    names    = {
        "bal": "баланс (грн)",
        "bon": "бонусы",
        "ord": "кол-во покупок"
    }
    bot.answer_callback_query(call.id)
    bot.send_message(
        call.message.chat.id,
        f"✏️ Изменить {names.get(type_val, type_val)}\n"
        f"Введите число (можно с минусом, например -100):",
        parse_mode="Markdown"
    )
    bot.register_next_step_handler(call.message, edit_val_step2, type_val, target)


def edit_val_step2(message, type_val, target):
    try:
        amount  = int(message.text.strip())
        key_map = {"bal": "balance", "bon": "bonuses", "ord": "purchases"}
        field   = key_map[type_val]
        akey, acc = get_acc_by_tid(target)
        if not acc:
            bot.send_message(message.chat.id, "❌ Юзер не найден.")
            return
        new_val = max(0, acc.get(field, 0) + amount)
        db["users"][target]["accounts"][akey][field] = new_val
        save()
        bot.send_message(
            message.chat.id,
            f"✅ Готово. Новое значение: *{new_val}*",
            parse_mode="Markdown"
        )
        if type_val == "bal":
            sign = "+" if amount >= 0 else ""
            try:
                bot.send_message(
                    int(target),
                    f"🔔 Ваш баланс изменён на {sign}{amount} грн администратором.",
                    parse_mode="Markdown"
                )
            except:
                pass
    except (ValueError, KeyError):
        bot.send_message(message.chat.id, "❌ Введите целое число.")


@bot.callback_query_handler(func=lambda c: c.data == "adm_edit_bal")
def adm_edit_bal(call):
    if not is_operator_or_admin(call.from_user.id):
        return
    bot.answer_callback_query(call.id)
    bot.send_message(
        call.message.chat.id,
        "👤 Введите *ID* или *логин* пользователя:",
        parse_mode="Markdown"
    )
    bot.register_next_step_handler(call.message, adm_search_exec)

# ════════════════════════════════════════════════
# КНОПКА "НАЗАД" (Универсальная)
# ════════════════════════════════════════════════
@bot.callback_query_handler(func=lambda c: c.data == "go_back")
def go_back(call):
    bot.answer_callback_query(call.id)
    acc = database.get_active_account(db, call.from_user.id)
    if acc:
        try:
            bot.delete_message(call.message.chat.id, call.message.id)
        except:
            pass
        bot.send_message(
            call.message.chat.id,
            "🦖 *RexShop активен*\nВыбери раздел ниже 👇",
            parse_mode="Markdown",
            reply_markup=kb.main_kb()
        )
    else:
        try:
            bot.delete_message(call.message.chat.id, call.message.id)
        except:
            pass
        bot.send_message(
            call.message.chat.id,
            "Выберите действие:",
            reply_markup=kb.auth_kb()
        )

# ════════════════════════════════════════════════
# ЗАПУСК
# ════════════════════════════════════════════════
if __name__ == '__main__':
    print("🦖 REX SHOP ЗАПУЩЕН")
    while True:
        try:
            bot.infinity_polling(timeout=90, long_polling_timeout=10)
        except Exception as e:
            print(f"⚠️ Сбой: {e}. Рестарт через 5 сек...")
            logging.error(f"Polling crash: {e}")
            time.sleep(5)