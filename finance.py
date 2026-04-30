from telebot import types
import db as database

bot           = None
db            = None
ADMIN_ID      = None
user_sessions = None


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
        types.InlineKeyboardButton("📊 Месяц",           callback_data="fin_p_month"),
        types.InlineKeyboardButton("📊 Неделя",          callback_data="fin_p_week"),
        types.InlineKeyboardButton("📊 Сегодня",         callback_data="fin_p_today"),
        types.InlineKeyboardButton("📊 Всё время",       callback_data="fin_p_all"),
        types.InlineKeyboardButton("✏️ Закупочные цены", callback_data="fin_costs"),
        types.InlineKeyboardButton("📋 Список расходов", callback_data="fin_explist"),
        types.InlineKeyboardButton("💸 Внести расход",   callback_data="fin_addexp"),
        types.InlineKeyboardButton("👥 Персонал",        callback_data="fin_staff")
    )
    return mk


def _back_kb():
    mk = types.InlineKeyboardMarkup()
    mk.add(types.InlineKeyboardButton("🔙 Назад", callback_data="fin_back"))
    return mk


def _costs_kb():
    products = db.get("products", {})
    mk       = types.InlineKeyboardMarkup(row_width=1)
    for cat in products.keys():
        mk.add(types.InlineKeyboardButton(cat, callback_data=f"fin_costcat_{cat}"))
    mk.add(types.InlineKeyboardButton("🔙 Назад", callback_data="fin_back"))
    return mk


def _sizes_kb(cat):
    products = db.get("products", {})
    mk       = types.InlineKeyboardMarkup(row_width=2)
    for size, pdata in products.get(cat, {}).items():
        cost = pdata.get("cost", 0) if isinstance(pdata, dict) else 0
        mk.add(types.InlineKeyboardButton(
            f"{size}  (закуп: {cost} грн)",
            callback_data=f"fin_costedit_{cat}_{size}"
        ))
    mk.add(types.InlineKeyboardButton("🔙 Назад", callback_data="fin_costs"))
    return mk


def _exp_cat_kb():
    mk   = types.InlineKeyboardMarkup(row_width=1)
    cats = [
        ("💼 Операционные",   "ops"),
        ("🚗 Логистика",      "logistics"),
        ("🖥 Инфраструктура", "infra"),
        ("📦 Расходники",     "supplies"),
        ("🔧 Другое",         "other"),
    ]
    for label, code in cats:
        mk.add(types.InlineKeyboardButton(
            label, callback_data=f"fin_expcat_{code}"
        ))
    mk.add(types.InlineKeyboardButton("🔙 Назад", callback_data="fin_back"))
    return mk


def _explist_period_kb():
    mk = types.InlineKeyboardMarkup(row_width=2)
    mk.add(
        types.InlineKeyboardButton("Сегодня", callback_data="fin_expp_today"),
        types.InlineKeyboardButton("Неделя",  callback_data="fin_expp_week"),
        types.InlineKeyboardButton("Месяц",   callback_data="fin_expp_month"),
        types.InlineKeyboardButton("Всё",     callback_data="fin_expp_all")
    )
    mk.add(types.InlineKeyboardButton("🔙 Назад", callback_data="fin_back"))
    return mk
def _register_handlers():
    # ... тут уже есть какие-то регистрации (например, @bot.callback_query_handler) ...

    # ВОТ СЮДА ВСТАВЛЯЙ НОВЫЙ ХЕНДЛЕР:
    @bot.callback_query_handler(func=lambda c: c.data == "fin_add_exp")
    def fin_add_exp_start(call):
        if call.from_user.id != ADMIN_ID: return
        bot.answer_callback_query(call.id)
        msg = bot.send_message(call.message.chat.id, "💰 *Введите сумму расхода (число):*", parse_mode="Markdown")
        bot.register_next_step_handler(msg, _addexp_amount)

# А ЭТИ ФУНКЦИИ ВСТАВЛЯЙ СРАЗУ ПОСЛЕ БЛОКА _register_handlers (вне его):

def _addexp_amount(message):
    try:
        amount = int(message.text.strip())
        uid = str(message.from_user.id)
        user_sessions[uid] = {'exp_amount': amount}
        msg = bot.send_message(message.chat.id, "📝 *На что потратили?*")
        bot.register_next_step_handler(msg, _addexp_final)
    except:
        bot.send_message(message.chat.id, "❌ Введите только число!")

def _addexp_final(message):
    uid = str(message.from_user.id)
    amount = user_sessions.get(uid, {}).get('exp_amount')
    desc = message.text.strip()
    
    # Сохранение в базу
    database.add_expense(db, amount, desc, category="manual")
    
    bot.send_message(message.chat.id, f"✅ Расход учтен: {amount} грн", reply_markup=_main_kb())
    user_sessions.pop(uid, None)

# ══════════════════════════════════════════════════
# ФОРМАТИРОВАНИЕ
# ══════════════════════════════════════════════════

PERIOD_LABELS = {
    "today": "Сегодня",
    "week":  "Неделя",
    "month": "Текущий месяц",
    "all":   "Всё время"
}

CAT_ICONS = {
    "salary":    "👥",
    "ops":       "💼",
    "logistics": "🚗",
    "infra":     "🖥",
    "supplies":  "📦",
    "other":     "🔧"
}


def _fmt_dashboard(period="month"):
    s      = database.get_finance_summary(db, period)
    label  = PERIOD_LABELS.get(period, period)
    profit = s["net_profit"]
    margin = s["margin_pct"]
    trend  = "📈" if profit > 0 else ("📉" if profit < 0 else "➡️")

    return (
        f"💼 *ФИНАНСОВЫЙ ДАШБОРД*\n"
        f"📅 Период: *{label}*\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"📦 Закрытых заказов:  *{s['orders_count']}*\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"💵 Выручка (Gross):  `{s['revenue']:,} грн`\n"
        f"📦 Себестоимость:    `{s['cogs']:,} грн`\n"
        f"🔶 Валовая прибыль:  `{s['gross_profit']:,} грн`\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"👥 ЗП / Выплаты:    `{s['payouts_sum']:,} грн`\n"
        f"💸 Операц. расходы: `{s['op_expenses']:,} грн`\n"
        f"🔴 Итого расходов:  `{s['total_expenses']:,} грн`\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"{trend} *Чистая прибыль:* `{profit:,} грн`\n"
        f"📊 Чистая маржа:    *{margin}%*\n"
        f"━━━━━━━━━━━━━━━━━━━━"
    )


def _fmt_explist(period):
    exps  = database.get_expenses_by_period(db, period)
    label = PERIOD_LABELS.get(period, period)
    total = sum(e.get("amount", 0) for e in exps)

    txt = (
        f"📋 *РАСХОДЫ* | {label}\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
    )
    if not exps:
        txt += "_Расходов нет_\n"
    else:
        for e in exps[-20:]:
            icon = CAT_ICONS.get(e.get("category", "other"), "🔧")
            txt += (
                f"{icon} `{e['amount']:,} грн` — {e['description']}\n"
                f"   📅 {e['date']}\n"
            )
    txt += f"━━━━━━━━━━━━━━━━━━━━\n💸 Итого: *{total:,} грн*"
    return txt


def _fmt_staff():
    from work import ROLE_ICONS
    employees = database.get_employees(db, active_only=True)
    payouts   = db.get("payouts", [])

    txt = f"👥 *ПЕРСОНАЛ* ({len(employees)} чел.)\n━━━━━━━━━━━━━━━━━━━━\n"
    if not employees:
        return txt + "_Сотрудников нет_"

    for emp in employees:
        icon       = ROLE_ICONS.get(emp.get("role", ""), "👤")
        emp_pay    = [p for p in payouts if p.get("employee_id") == emp["id"]]
        total_paid = sum(p.get("amount", 0) for p in emp_pay)
        from work import SAL_LABELS
        sal_lbl = SAL_LABELS.get(emp.get("salary_type", "fixed"), "")
        txt += (
            f"{icon} *{emp['name']}* | {emp['role']}\n"
            f"   💵 {emp.get('rate', 0)} {sal_lbl}\n"
            f"   📤 Выплачено: `{total_paid:,} грн`\n"
            f"   ─────────────────\n"
        )
    return txt


# ══════════════════════════════════════════════════
# ХЭНДЛЕРЫ
# ══════════════════════════════════════════════════

def _register_handlers():

    @bot.message_handler(commands=['fin'])
    def cmd_fin(message):
        if message.from_user.id != ADMIN_ID:
            return
        bot.send_message(
            message.chat.id,
            _fmt_dashboard("month"),
            parse_mode="Markdown",
            reply_markup=_main_kb()
        )

    # ── Периоды ───────────────────────────────────

    @bot.callback_query_handler(func=lambda c: c.data.startswith("fin_p_"))
    def fin_period(call):
        if call.from_user.id != ADMIN_ID:
            return
        period = call.data.replace("fin_p_", "")
        bot.answer_callback_query(call.id)
        try:
            bot.edit_message_text(
                _fmt_dashboard(period),
                call.message.chat.id,
                call.message.id,
                parse_mode="Markdown",
                reply_markup=_main_kb()
            )
        except Exception as e:
            if "not modified" not in str(e):
                print(f"[fin_period] {e}")

    # ── Назад ─────────────────────────────────────

    @bot.callback_query_handler(func=lambda c: c.data == "fin_back")
    def fin_back(call):
        if call.from_user.id != ADMIN_ID:
            return
        bot.answer_callback_query(call.id)
        try:
            bot.edit_message_text(
                _fmt_dashboard("month"),
                call.message.chat.id,
                call.message.id,
                parse_mode="Markdown",
                reply_markup=_main_kb()
            )
        except Exception as e:
            if "not modified" not in str(e):
                bot.send_message(
                    call.message.chat.id,
                    _fmt_dashboard("month"),
                    parse_mode="Markdown",
                    reply_markup=_main_kb()
                )

    # ── Закупочные цены ───────────────────────────

    @bot.callback_query_handler(func=lambda c: c.data == "fin_costs")
    def fin_costs(call):
        if call.from_user.id != ADMIN_ID:
            return
        bot.answer_callback_query(call.id)
        try:
            bot.edit_message_text(
                "✏️ *Закупочные цены*\nВыберите категорию:",
                call.message.chat.id,
                call.message.id,
                parse_mode="Markdown",
                reply_markup=_costs_kb()
            )
        except Exception as e:
            if "not modified" not in str(e):
                bot.send_message(
                    call.message.chat.id,
                    "✏️ Выберите категорию:",
                    reply_markup=_costs_kb()
                )

    @bot.callback_query_handler(func=lambda c: c.data.startswith("fin_costcat_"))
    def fin_costcat(call):
        if call.from_user.id != ADMIN_ID:
            return
        cat = call.data.replace("fin_costcat_", "")
        bot.answer_callback_query(call.id)
        try:
            bot.edit_message_text(
                f"✏️ *{cat}*\nВыберите фасовку:",
                call.message.chat.id,
                call.message.id,
                parse_mode="Markdown",
                reply_markup=_sizes_kb(cat)
            )
        except Exception as e:
            if "not modified" not in str(e):
                print(f"[fin_costcat] {e}")

    @bot.callback_query_handler(func=lambda c: c.data.startswith("fin_costedit_"))
    def fin_costedit(call):
        if call.from_user.id != ADMIN_ID:
            return
        rest = call.data.replace("fin_costedit_", "")
        sep  = rest.rfind("_")
        cat  = rest[:sep]
        size = rest[sep + 1:]

        uid = str(call.from_user.id)
        user_sessions[uid] = {'fin_cat': cat, 'fin_size': size}
        bot.answer_callback_query(call.id)

        products = db.get("products", {})
        pdata    = products.get(cat, {}).get(size, {})
        cur_cost = pdata.get("cost", 0) if isinstance(pdata, dict) else 0

        msg = bot.send_message(
            call.message.chat.id,
            f"✏️ *{cat}* | {size}\n"
            f"Сейчас: *{cur_cost} грн*\n\n"
            f"Введите новую закупочную цену (грн):",
            parse_mode="Markdown"
        )
        bot.register_next_step_handler(msg, _fin_cost_save)

    def _fin_cost_save(message):
        uid = str(message.from_user.id)
        s   = user_sessions.get(uid, {})
        cat = s.get('fin_cat')
        size = s.get('fin_size')

        if not message.text.strip().isdigit():
            bot.send_message(message.chat.id, "❌ Введите целое число.")
            return

        new_cost = int(message.text.strip())
        products  = db.get("products", {})
        if not isinstance(products.get(cat, {}).get(size), dict):
            products[cat][size] = {"price": products[cat][size], "cost": 0}
        products[cat][size]["cost"] = new_cost
        db["products"] = products
        database.save_db(db)
        user_sessions.pop(uid, None)

        bot.send_message(
            message.chat.id,
            f"✅ *{cat}* | {size}\n"
            f"Закупочная цена обновлена: *{new_cost} грн*",
            parse_mode="Markdown",
            reply_markup=_costs_kb()
        )

    # ── Список расходов ───────────────────────────

    @bot.callback_query_handler(func=lambda c: c.data == "fin_explist")
    def fin_explist(call):
        if call.from_user.id != ADMIN_ID:
            return
        bot.answer_callback_query(call.id)
        try:
            bot.edit_message_text(
                "📋 Выберите период:",
                call.message.chat.id,
                call.message.id,
                reply_markup=_explist_period_kb()
            )
        except Exception as e:
            if "not modified" not in str(e):
                bot.send_message(
                    call.message.chat.id,
                    "📋 Выберите период:",
                    reply_markup=_explist_period_kb()
                )

    @bot.callback_query_handler(func=lambda c: c.data.startswith("fin_expp_"))
    def fin_expp(call):
        if call.from_user.id != ADMIN_ID:
            return
        period = call.data.replace("fin_expp_", "")
        bot.answer_callback_query(call.id)
        txt = _fmt_explist(period)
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

    # ── Внести расход ─────────────────────────────

    @bot.callback_query_handler(func=lambda c: c.data == "fin_addexp")
    def fin_addexp(call):
        if call.from_user.id != ADMIN_ID:
            return
        bot.answer_callback_query(call.id)
        try:
            bot.edit_message_text(
                "💸 *Внести расход*\nВыберите категорию:",
                call.message.chat.id,
                call.message.id,
                parse_mode="Markdown",
                reply_markup=_exp_cat_kb()
            )
        except Exception as e:
            if "not modified" not in str(e):
                bot.send_message(
                    call.message.chat.id,
                    "💸 Выберите категорию:",
                    reply_markup=_exp_cat_kb()
                )

    @bot.callback_query_handler(func=lambda c: c.data.startswith("fin_expcat_"))
    def fin_expcat(call):
        if call.from_user.id != ADMIN_ID:
            return
        category = call.data.replace("fin_expcat_", "")
        uid      = str(call.from_user.id)
        user_sessions[uid] = {'exp_cat': category}
        bot.answer_callback_query(call.id)
        msg = bot.send_message(
            call.message.chat.id,
            "💵 Введите *сумму* (грн):",
            parse_mode="Markdown"
        )
        bot.register_next_step_handler(msg, _addexp_amount)

    def _addexp_amount(message):
        uid = str(message.from_user.id)
        if not message.text.strip().isdigit():
            bot.send_message(message.chat.id, "❌ Введите число.")
            return
        user_sessions[uid]['exp_amount'] = int(message.text.strip())
        msg = bot.send_message(
            message.chat.id,
            "📝 Введите *описание*:\n"
            "_Например: Оплата сервера, Зипы, ЗП курьеру_",
            parse_mode="Markdown"
        )
        bot.register_next_step_handler(msg, _addexp_desc)

    def _addexp_desc(message):
        uid      = str(message.from_user.id)
        s        = user_sessions.get(uid, {})
        amount   = s.get('exp_amount', 0)
        category = s.get('exp_cat', 'other')
        desc     = message.text.strip()

        database.add_expense(db, amount, desc, category=category)
        user_sessions.pop(uid, None)

        bot.send_message(
            message.chat.id,
            f"✅ *Расход внесён!*\n\n"
            f"💸 Сумма: *{amount:,} грн*\n"
            f"📝 Описание: {desc}\n\n"
            f"_Учтено в аналитике /fin_",
            parse_mode="Markdown",
            reply_markup=_main_kb()
        )

    # ── Персонал ──────────────────────────────────

    @bot.callback_query_handler(func=lambda c: c.data == "fin_staff")
    def fin_staff(call):
        if call.from_user.id != ADMIN_ID:
            return
        bot.answer_callback_query(call.id)
        txt = _fmt_staff()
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