from telebot import types
import db as database
from datetime import datetime

bot           = None
db            = None
ADMIN_ID      = None
user_sessions = None

# ══════════════════════════════════════════════════
# РОЛИ (добавляй любые)
# ══════════════════════════════════════════════════

ROLES = [
    "Техспециалист",
    "Хост",
    "Саппорт",
    "Оператор",
    "Кладмен",
    "Курьер",
    "Склад",
    "HR",
    "Финансист",
    "Администратор",
    "Программист",
    "✍️ Своя роль"
]

ROLE_ICONS = {
    "Техспециалист": "🔧",
    "Хост":          "🖥",
    "Саппорт":       "🎧",
    "Оператор":      "📡",
    "Кладмен":       "📦",
    "Курьер":        "🚗",
    "Склад":         "🏭",
    "HR":            "🤝",
    "Финансист":     "💰",
    "Администратор": "👔",
    "Программист":   "💻",
}

SAL_LABELS = {
    "fixed":    "грн/мес",
    "per_klad": "грн/клад",
    "percent":  "% от продаж"
}


def init(bot_instance, db_instance, admin_id, sessions):
    global bot, db, ADMIN_ID, user_sessions
    bot           = bot_instance
    db            = db_instance
    ADMIN_ID      = admin_id
    user_sessions = sessions
    _register_handlers()


# ══════════════════════════════════════════════════
# КЛАВИАТУРЫ
# ══════════════════════════════════════════════════

def _main_kb():
    mk = types.InlineKeyboardMarkup(row_width=2)
    mk.add(
        types.InlineKeyboardButton("👥 Список сотрудников", callback_data="wrk_list"),
        types.InlineKeyboardButton("➕ Добавить",           callback_data="wrk_add"),
        types.InlineKeyboardButton("💸 Выплатить ЗП",       callback_data="wrk_pay"),
        types.InlineKeyboardButton("📋 История выплат",     callback_data="wrk_history"),
        types.InlineKeyboardButton("💼 Внести расход",      callback_data="wrk_expense"),
        types.InlineKeyboardButton("🗑 Деактивировать",     callback_data="wrk_remove")
    )
    return mk


def _back_kb():
    mk = types.InlineKeyboardMarkup()
    mk.add(types.InlineKeyboardButton("🔙 Назад", callback_data="wrk_back"))
    return mk


def _roles_kb():
    mk = types.InlineKeyboardMarkup(row_width=2)
    for role in ROLES:
        icon = ROLE_ICONS.get(role, "👤")
        mk.add(types.InlineKeyboardButton(
            f"{icon} {role}",
            callback_data=f"wrk_role_{role}"
        ))
    return mk


def _sal_type_kb():
    mk = types.InlineKeyboardMarkup(row_width=1)
    mk.add(
        types.InlineKeyboardButton("💵 Фикс (грн/мес)",     callback_data="wrk_sal_fixed"),
        types.InlineKeyboardButton("📦 За клад (грн/клад)", callback_data="wrk_sal_per_klad"),
        types.InlineKeyboardButton("📈 Процент (%)",         callback_data="wrk_sal_percent")
    )
    return mk


def _staff_kb(prefix):
    employees = database.get_employees(db, active_only=True)
    mk        = types.InlineKeyboardMarkup(row_width=1)
    if not employees:
        mk.add(types.InlineKeyboardButton(
            "⚠️ Нет сотрудников", callback_data="wrk_noop"
        ))
    else:
        for emp in employees:
            icon = ROLE_ICONS.get(emp.get("role", ""), "👤")
            mk.add(types.InlineKeyboardButton(
                f"{icon} {emp['name']} | {emp['role']}",
                callback_data=f"{prefix}_{emp['id']}"
            ))
    mk.add(types.InlineKeyboardButton("🔙 Назад", callback_data="wrk_back"))
    return mk


def _expense_cat_kb():
    mk = types.InlineKeyboardMarkup(row_width=1)
    cats = [
        ("💼 Операционные",   "ops"),
        ("🚗 Логистика",      "logistics"),
        ("🖥 Инфраструктура", "infra"),
        ("📦 Расходники",     "supplies"),
        ("🔧 Другое",         "other"),
    ]
    for label, code in cats:
        mk.add(types.InlineKeyboardButton(
            label, callback_data=f"wrk_expcat_{code}"
        ))
    mk.add(types.InlineKeyboardButton("🔙 Назад", callback_data="wrk_back"))
    return mk


def _history_period_kb():
    mk = types.InlineKeyboardMarkup(row_width=2)
    mk.add(
        types.InlineKeyboardButton("Сегодня", callback_data="wrk_hist_today"),
        types.InlineKeyboardButton("Неделя",  callback_data="wrk_hist_week"),
        types.InlineKeyboardButton("Месяц",   callback_data="wrk_hist_month"),
        types.InlineKeyboardButton("Всё",     callback_data="wrk_hist_all")
    )
    mk.add(types.InlineKeyboardButton("🔙 Назад", callback_data="wrk_back"))
    return mk


# ══════════════════════════════════════════════════
# ФОРМАТИРОВАНИЕ
# ══════════════════════════════════════════════════

def _fmt_all_staff():
    employees = database.get_employees(db, active_only=True)
    if not employees:
        return (
            "👥 *ПЕРСОНАЛ*\n\n"
            "_Сотрудников пока нет._\n"
            "Нажми *➕ Добавить* чтобы добавить первого."
        )
    txt = f"👥 *ПЕРСОНАЛ* — {len(employees)} чел.\n━━━━━━━━━━━━━━━━━━━━\n"
    for emp in employees:
        icon      = ROLE_ICONS.get(emp.get("role", ""), "👤")
        payouts   = database.get_employee_payouts(db, emp["id"])
        total_out = sum(p.get("amount", 0) for p in payouts)
        sal_lbl   = SAL_LABELS.get(emp.get("salary_type", "fixed"), "")
        txt += (
            f"{icon} *{emp['name']}*  |  {emp['role']}\n"
            f"   💵 Ставка: {emp.get('rate', 0)} {sal_lbl}\n"
            f"   📤 Выплачено: `{total_out:,} грн`\n"
            f"   🆔 TG: `{emp.get('tg_id', '—')}`\n"
            f"   📅 С: {emp.get('added_date', '—')}\n"
            f"   ─────────────────\n"
        )
    return txt


def _fmt_history(period):
    from datetime import timedelta
    now      = datetime.now()
    payouts  = db.get("payouts", [])
    emp_map  = {e["id"]: e for e in db.get("employees", [])}

    if period == "today":
        start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        label = "Сегодня"
    elif period == "week":
        start = now - timedelta(days=7)
        label = "Неделя"
    elif period == "month":
        start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        label = "Месяц"
    else:
        start = datetime(2000, 1, 1)
        label = "Всё время"

    filtered = []
    for p in payouts:
        try:
            pdate = datetime.strptime(p.get("date", ""), "%d.%m.%Y %H:%M")
            if pdate >= start:
                filtered.append(p)
        except Exception:
            pass

    total = sum(p.get("amount", 0) for p in filtered)
    txt   = (
        f"📋 *ИСТОРИЯ ВЫПЛАТ* | {label}\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
    )
    if not filtered:
        txt += "_Выплат нет за этот период_\n"
    else:
        for p in filtered[-25:]:
            emp  = emp_map.get(p.get("employee_id", -1), {})
            name = emp.get("name", "Неизвестно")
            icon = ROLE_ICONS.get(emp.get("role", ""), "👤")
            txt += (
                f"{icon} {name}: *{p['amount']:,} грн*\n"
                f"   📝 {p.get('comment', '—')}\n"
                f"   📅 {p.get('date', '—')}\n"
            )
    txt += f"━━━━━━━━━━━━━━━━━━━━\n💸 Итого: *{total:,} грн*"
    return txt


# ══════════════════════════════════════════════════
# ХЭНДЛЕРЫ
# ══════════════════════════════════════════════════

def _register_handlers():

    # ── /work ─────────────────────────────────────

    @bot.message_handler(commands=['work'])
    def cmd_work(message):
        if message.from_user.id != ADMIN_ID:
            return
        bot.send_message(
            message.chat.id,
            "👥 *УПРАВЛЕНИЕ ПЕРСОНАЛОМ*\nRexShop Staff Panel",
            parse_mode="Markdown",
            reply_markup=_main_kb()
        )

    # ── Назад ─────────────────────────────────────

    @bot.callback_query_handler(func=lambda c: c.data == "wrk_back")
    def wrk_back(call):
        if call.from_user.id != ADMIN_ID:
            return
        bot.answer_callback_query(call.id)
        try:
            bot.edit_message_text(
                "👥 *УПРАВЛЕНИЕ ПЕРСОНАЛОМ*\nRexShop Staff Panel",
                call.message.chat.id,
                call.message.id,
                parse_mode="Markdown",
                reply_markup=_main_kb()
            )
        except Exception as e:
            if "not modified" not in str(e):
                bot.send_message(
                    call.message.chat.id,
                    "👥 *УПРАВЛЕНИЕ ПЕРСОНАЛОМ*",
                    parse_mode="Markdown",
                    reply_markup=_main_kb()
                )

    @bot.callback_query_handler(func=lambda c: c.data == "wrk_noop")
    def wrk_noop(call):
        bot.answer_callback_query(call.id)

    # ── Список ────────────────────────────────────

    @bot.callback_query_handler(func=lambda c: c.data == "wrk_list")
    def wrk_list(call):
        if call.from_user.id != ADMIN_ID:
            return
        bot.answer_callback_query(call.id)
        txt = _fmt_all_staff()
        try:
            bot.edit_message_text(
                txt,
                call.message.chat.id,
                call.message.id,
                parse_mode="Markdown",
                reply_markup=_back_kb()
            )
        except Exception as e:
            if "not modified" not in str(e):
                bot.send_message(
                    call.message.chat.id,
                    txt,
                    parse_mode="Markdown",
                    reply_markup=_back_kb()
                )

    # ══════════════════════════════════════════════
    # ДОБАВЛЕНИЕ СОТРУДНИКА
    # ══════════════════════════════════════════════

    @bot.callback_query_handler(func=lambda c: c.data == "wrk_add")
    def wrk_add(call):
        if call.from_user.id != ADMIN_ID:
            return
        bot.answer_callback_query(call.id)
        uid = str(call.from_user.id)
        user_sessions[uid] = {'wrk_step': 'name'}
        msg = bot.send_message(
            call.message.chat.id,
            "➕ *Добавление сотрудника*\n\n"
            "Шаг 1/5 — Введите *имя* сотрудника:",
            parse_mode="Markdown"
        )
        bot.register_next_step_handler(msg, _step_name)

    def _step_name(message):
        uid  = str(message.from_user.id)
        name = message.text.strip()
        if not name:
            bot.send_message(message.chat.id, "❌ Имя не может быть пустым.")
            return
        user_sessions[uid]['new_name'] = name
        bot.send_message(
            message.chat.id,
            f"👤 Имя: *{name}*\n\n"
            f"Шаг 2/5 — Выберите *роль* сотрудника:",
            parse_mode="Markdown",
            reply_markup=_roles_kb()
        )

    @bot.callback_query_handler(func=lambda c: c.data.startswith("wrk_role_"))
    def wrk_role(call):
        if call.from_user.id != ADMIN_ID:
            return
        uid  = str(call.from_user.id)
        role = call.data.replace("wrk_role_", "")
        bot.answer_callback_query(call.id)

        if role == "✍️ Своя роль":
            msg = bot.send_message(
                call.message.chat.id,
                "✍️ Введите название роли вручную:\n"
                "_Например: Техспециалист, Хост, Менеджер_",
                parse_mode="Markdown"
            )
            bot.register_next_step_handler(msg, _step_custom_role)
            return

        user_sessions[uid]['new_role'] = role
        msg = bot.send_message(
            call.message.chat.id,
            f"🏷 Роль: *{role}*\n\n"
            f"Шаг 3/5 — Введите *Telegram ID* сотрудника\n"
            f"_(или 0 если неизвестно)_:",
            parse_mode="Markdown"
        )
        bot.register_next_step_handler(msg, _step_tgid)

    def _step_custom_role(message):
        uid  = str(message.from_user.id)
        role = message.text.strip()
        if not role:
            bot.send_message(message.chat.id, "❌ Роль не может быть пустой.")
            return
        user_sessions[uid]['new_role'] = role
        msg = bot.send_message(
            message.chat.id,
            f"🏷 Роль: *{role}*\n\n"
            f"Шаг 3/5 — Введите *Telegram ID* сотрудника\n"
            f"_(или 0 если неизвестно)_:",
            parse_mode="Markdown"
        )
        bot.register_next_step_handler(msg, _step_tgid)

    def _step_tgid(message):
        uid   = str(message.from_user.id)
        tg_id = message.text.strip()
        user_sessions[uid]['new_tgid'] = tg_id
        bot.send_message(
            message.chat.id,
            "💵 Шаг 4/5 — Выберите *тип оплаты*:",
            parse_mode="Markdown",
            reply_markup=_sal_type_kb()
        )

    @bot.callback_query_handler(func=lambda c: c.data.startswith("wrk_sal_"))
    def wrk_sal(call):
        if call.from_user.id != ADMIN_ID:
            return
        uid      = str(call.from_user.id)
        sal_type = call.data.replace("wrk_sal_", "")
        bot.answer_callback_query(call.id)
        user_sessions[uid]['new_sal_type'] = sal_type

        hints = {
            "fixed":    "фиксированную сумму в месяц (грн)",
            "per_klad": "ставку за один клад (грн)",
            "percent":  "процент от продаж (%)"
        }
        msg = bot.send_message(
            call.message.chat.id,
            f"📊 Шаг 5/5 — Введите *{hints[sal_type]}*:",
            parse_mode="Markdown"
        )
        bot.register_next_step_handler(msg, _step_rate)

    def _step_rate(message):
        uid = str(message.from_user.id)
        if not message.text.strip().isdigit():
            bot.send_message(message.chat.id, "❌ Введите число.")
            return

        s        = user_sessions.get(uid, {})
        rate     = int(message.text.strip())
        name     = s.get('new_name', '—')
        role     = s.get('new_role', '—')
        tg_id    = s.get('new_tgid', '0')
        sal_type = s.get('new_sal_type', 'fixed')
        sal_lbl  = SAL_LABELS.get(sal_type, "")
        icon     = ROLE_ICONS.get(role, "👤")

        emp = database.add_employee(db, tg_id, name, role, sal_type, rate)
        user_sessions.pop(uid, None)

        bot.send_message(
            message.chat.id,
            f"✅ *Сотрудник добавлен!*\n\n"
            f"{icon} Имя: *{name}*\n"
            f"🏷 Роль: {role}\n"
            f"💵 Ставка: {rate} {sal_lbl}\n"
            f"🆔 TG: `{tg_id}`\n"
            f"🔑 ID в системе: `{emp['id']}`",
            parse_mode="Markdown",
            reply_markup=_main_kb()
        )

    # ══════════════════════════════════════════════
    # ВЫПЛАТА ЗП
    # ══════════════════════════════════════════════

    @bot.callback_query_handler(func=lambda c: c.data == "wrk_pay")
    def wrk_pay(call):
        if call.from_user.id != ADMIN_ID:
            return
        bot.answer_callback_query(call.id)
        employees = database.get_employees(db, active_only=True)
        if not employees:
            bot.send_message(
                call.message.chat.id,
                "⚠️ Сначала добавьте сотрудника.",
                reply_markup=_main_kb()
            )
            return
        try:
            bot.edit_message_text(
                "💸 *Выплата ЗП*\nВыберите сотрудника:",
                call.message.chat.id,
                call.message.id,
                parse_mode="Markdown",
                reply_markup=_staff_kb("wrk_payemp")
            )
        except Exception as e:
            if "not modified" not in str(e):
                bot.send_message(
                    call.message.chat.id,
                    "💸 *Выплата ЗП*\nВыберите сотрудника:",
                    parse_mode="Markdown",
                    reply_markup=_staff_kb("wrk_payemp")
                )

    @bot.callback_query_handler(func=lambda c: c.data.startswith("wrk_payemp_"))
    def wrk_payemp(call):
        if call.from_user.id != ADMIN_ID:
            return
        emp_id = int(call.data.replace("wrk_payemp_", ""))
        emp    = database.find_employee(db, emp_id)
        if not emp:
            return bot.answer_callback_query(call.id, "Не найден")

        uid = str(call.from_user.id)
        user_sessions[uid] = {'pay_emp_id': emp_id}
        bot.answer_callback_query(call.id)

        payouts    = database.get_employee_payouts(db, emp_id)
        total_paid = sum(p.get("amount", 0) for p in payouts)
        sal_lbl    = SAL_LABELS.get(emp.get("salary_type", "fixed"), "")
        icon       = ROLE_ICONS.get(emp.get("role", ""), "👤")

        msg = bot.send_message(
            call.message.chat.id,
            f"💸 *Выплата сотруднику*\n\n"
            f"{icon} *{emp['name']}* | {emp['role']}\n"
            f"💵 Ставка: {emp.get('rate', 0)} {sal_lbl}\n"
            f"📊 Выплачено всего: *{total_paid:,} грн*\n\n"
            f"Введите *сумму выплаты* (грн):",
            parse_mode="Markdown"
        )
        bot.register_next_step_handler(msg, _pay_amount)

    def _pay_amount(message):
        uid = str(message.from_user.id)
        if not message.text.strip().isdigit():
            bot.send_message(message.chat.id, "❌ Введите число.")
            return
        user_sessions[uid]['pay_amount'] = int(message.text.strip())
        msg = bot.send_message(
            message.chat.id,
            "📝 Введите *комментарий*:\n"
            "_Например: ЗП за апрель, Бонус, Аванс_",
            parse_mode="Markdown"
        )
        bot.register_next_step_handler(msg, _pay_comment)

    def _pay_comment(message):
        uid    = str(message.from_user.id)
        s      = user_sessions.get(uid, {})
        emp_id = s.get('pay_emp_id')
        amount = s.get('pay_amount', 0)
        comment = message.text.strip()

        emp    = database.find_employee(db, emp_id)
        payout = database.add_payout(db, emp_id, amount, comment)
        user_sessions.pop(uid, None)

        name = emp.get("name", "—") if emp else "—"
        icon = ROLE_ICONS.get(emp.get("role", ""), "👤") if emp else "👤"

        # Уведомляем сотрудника
        if emp and emp.get("tg_id") and emp["tg_id"] not in ("0", ""):
            try:
                bot.send_message(
                    emp["tg_id"],
                    f"💸 *Тебе начислена выплата!*\n\n"
                    f"Сумма: *{amount:,} грн*\n"
                    f"Комментарий: {comment}\n"
                    f"📅 {payout['date']}",
                    parse_mode="Markdown"
                )
            except Exception as e:
                print(f"[work payout notify] {e}")

        bot.send_message(
            message.chat.id,
            f"✅ *Выплата зафиксирована!*\n\n"
            f"{icon} Сотрудник: *{name}*\n"
            f"💸 Сумма: *{amount:,} грн*\n"
            f"📝 Комментарий: {comment}\n"
            f"📅 {payout['date']}\n\n"
            f"_Расход автоматически записан в финансы_",
            parse_mode="Markdown",
            reply_markup=_main_kb()
        )

    # ══════════════════════════════════════════════
    # ИСТОРИЯ ВЫПЛАТ
    # ══════════════════════════════════════════════

    @bot.callback_query_handler(func=lambda c: c.data == "wrk_history")
    def wrk_history(call):
        if call.from_user.id != ADMIN_ID:
            return
        bot.answer_callback_query(call.id)
        try:
            bot.edit_message_text(
                "📋 *История выплат*\nВыберите период:",
                call.message.chat.id,
                call.message.id,
                parse_mode="Markdown",
                reply_markup=_history_period_kb()
            )
        except Exception as e:
            if "not modified" not in str(e):
                bot.send_message(
                    call.message.chat.id,
                    "📋 Выберите период:",
                    reply_markup=_history_period_kb()
                )

    @bot.callback_query_handler(func=lambda c: c.data.startswith("wrk_hist_"))
    def wrk_hist_period(call):
        if call.from_user.id != ADMIN_ID:
            return
        period = call.data.replace("wrk_hist_", "")
        bot.answer_callback_query(call.id)
        txt = _fmt_history(period)
        try:
            bot.edit_message_text(
                txt,
                call.message.chat.id,
                call.message.id,
                parse_mode="Markdown",
                reply_markup=_back_kb()
            )
        except Exception as e:
            if "not modified" not in str(e):
                bot.send_message(
                    call.message.chat.id,
                    txt,
                    parse_mode="Markdown",
                    reply_markup=_back_kb()
                )

    # ══════════════════════════════════════════════
    # РАСХОДЫ
    # ══════════════════════════════════════════════

    @bot.callback_query_handler(func=lambda c: c.data == "wrk_expense")
    def wrk_expense(call):
        if call.from_user.id != ADMIN_ID:
            return
        bot.answer_callback_query(call.id)
        try:
            bot.edit_message_text(
                "💼 *Внести расход*\nВыберите категорию:",
                call.message.chat.id,
                call.message.id,
                parse_mode="Markdown",
                reply_markup=_expense_cat_kb()
            )
        except Exception as e:
            if "not modified" not in str(e):
                bot.send_message(
                    call.message.chat.id,
                    "💼 Выберите категорию:",
                    reply_markup=_expense_cat_kb()
                )

    @bot.callback_query_handler(func=lambda c: c.data.startswith("wrk_expcat_"))
    def wrk_expcat(call):
        if call.from_user.id != ADMIN_ID:
            return
        category = call.data.replace("wrk_expcat_", "")
        uid      = str(call.from_user.id)
        user_sessions[uid] = {'exp_category': category}
        bot.answer_callback_query(call.id)

        msg = bot.send_message(
            call.message.chat.id,
            "💵 Введите *сумму расхода* (грн):",
            parse_mode="Markdown"
        )
        bot.register_next_step_handler(msg, _exp_amount)

    def _exp_amount(message):
        uid = str(message.from_user.id)
        if not message.text.strip().isdigit():
            bot.send_message(message.chat.id, "❌ Введите число.")
            return
        user_sessions[uid]['exp_amount'] = int(message.text.strip())
        msg = bot.send_message(
            message.chat.id,
            "📝 Введите *описание* расхода:\n"
            "_Например: ЗП курьеру, Оплата хостинга, Зипы_",
            parse_mode="Markdown"
        )
        bot.register_next_step_handler(msg, _exp_desc)

    def _exp_desc(message):
        uid      = str(message.from_user.id)
        s        = user_sessions.get(uid, {})
        amount   = s.get('exp_amount', 0)
        category = s.get('exp_category', 'other')
        desc     = message.text.strip()

        database.add_expense(db, amount, desc, category=category)
        user_sessions.pop(uid, None)

        cat_names = {
            "ops":       "💼 Операционные",
            "logistics": "🚗 Логистика",
            "infra":     "🖥 Инфраструктура",
            "supplies":  "📦 Расходники",
            "other":     "🔧 Другое"
        }
        bot.send_message(
            message.chat.id,
            f"✅ *Расход внесён!*\n\n"
            f"💸 Сумма: *{amount:,} грн*\n"
            f"📂 Категория: {cat_names.get(category, category)}\n"
            f"📝 Описание: {desc}\n\n"
            f"_Учтено в финансовой аналитике_",
            parse_mode="Markdown",
            reply_markup=_main_kb()
        )

    # ══════════════════════════════════════════════
    # ДЕАКТИВАЦИЯ
    # ══════════════════════════════════════════════

    @bot.callback_query_handler(func=lambda c: c.data == "wrk_remove")
    def wrk_remove(call):
        if call.from_user.id != ADMIN_ID:
            return
        bot.answer_callback_query(call.id)
        try:
            bot.edit_message_text(
                "🗑 *Деактивировать сотрудника*\nВыберите:",
                call.message.chat.id,
                call.message.id,
                parse_mode="Markdown",
                reply_markup=_staff_kb("wrk_deact")
            )
        except Exception as e:
            if "not modified" not in str(e):
                bot.send_message(
                    call.message.chat.id,
                    "🗑 Выберите сотрудника:",
                    reply_markup=_staff_kb("wrk_deact")
                )

    @bot.callback_query_handler(func=lambda c: c.data.startswith("wrk_deact_"))
    def wrk_deact(call):
        if call.from_user.id != ADMIN_ID:
            return
        emp_id = int(call.data.replace("wrk_deact_", ""))
        emp    = database.find_employee(db, emp_id)
        if not emp:
            return bot.answer_callback_query(call.id, "Не найден")

        database.deactivate_employee(db, emp_id)
        bot.answer_callback_query(call.id, f"✅ Деактивирован")

        try:
            bot.edit_message_text(
                f"✅ *{emp['name']}* деактивирован.\n"
                f"Он больше не отображается в списке.",
                call.message.chat.id,
                call.message.id,
                parse_mode="Markdown",
                reply_markup=_main_kb()
            )
        except Exception as e:
            if "not modified" not in str(e):
                bot.send_message(
                    call.message.chat.id,
                    f"✅ *{emp['name']}* деактивирован.",
                    parse_mode="Markdown",
                    reply_markup=_main_kb()
                )