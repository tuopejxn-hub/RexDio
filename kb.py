from telebot import types

CITIES = ["🏙 Харьков", "🌆 Люботин"]

DISTRICTS_KHARKOV = [
    "⛰ Холодная гора", "🏢 Алексеевка",
    "🏘 Салтовка",      "🏙 Центр",
    "🏭 ХТЗ"
]

DISTRICTS_LUBOTY = [
    "🏘 Центр Люботина", "🏡 Северный",
    "🏗 Южный"
]

DELIVERY_TYPES = {
    "klad":  "📍 Клад (район)",
    "np":    "📦 Новая Почта"
}

BANKS       = ["MonoBank", "PrivatBank", "A-Bank"]
CRYPTO_NETS = ["USDT_TRC20", "USDT_BEP20", "TON", "LTC"]

PAYMENT_NAMES = {
    "bal":        "Баланс (-5%)",
    "MonoBank":   "MonoBank (+7%)",
    "PrivatBank": "PrivatBank (+7%)",
    "A-Bank":     "A-Bank (+7%)",
    "TON":        "TON (-2%)",
    "LTC":        "Litecoin (-2%)",
    "USDT_TRC20": "USDT TRC20 (-2%)",
    "USDT_BEP20": "USDT BEP20 (-2%)"
}

SITE_URL = "https://rxshop.netlify.app/"


def _d_map_for_city(city):
    if "Люботин" in city:
        return {str(i): d for i, d in enumerate(DISTRICTS_LUBOTY)}
    return {str(i): d for i, d in enumerate(DISTRICTS_KHARKOV)}


D_MAP = {str(i): d for i, d in enumerate(DISTRICTS_KHARKOV + DISTRICTS_LUBOTY)}


def get_c_map(products):
    return {str(i): c for i, c in enumerate(products.keys())}


# ══════════════════════════════════════════════════
# REPLY-КЛАВИАТУРЫ
# ══════════════════════════════════════════════════

def main_kb():
    mk = types.ReplyKeyboardMarkup(resize_keyboard=True)
    mk.row("🦖 Ассортимент", "👤 Кабинет")
    mk.row("🛒 Корзина",     "👨‍💻 Оператор")
    mk.row("💼 Работа",      "❌ НЕ НАХОД?!")
    return mk


def auth_kb():
    mk = types.InlineKeyboardMarkup(row_width=1)
    mk.add(
        types.InlineKeyboardButton("🔑 Войти",          callback_data="auth_login"),
        types.InlineKeyboardButton("📝 Регистрация",     callback_data="auth_reg"),
        types.InlineKeyboardButton("🗝 Войти по ключу",  callback_data="auth_by_key"),
        types.InlineKeyboardButton("🌐 Инфо о магазине", url=SITE_URL)
    )
    return mk


def cancel_kb():
    mk = types.ReplyKeyboardMarkup(resize_keyboard=True)
    mk.add(types.KeyboardButton("❌ Отмена"))
    return mk


# ══════════════════════════════════════════════════
# ВЫБОР ГОРОДА
# ══════════════════════════════════════════════════

def city_kb():
    mk = types.InlineKeyboardMarkup(row_width=1)
    for city in CITIES:
        safe = city.replace(" ", "_")
        mk.add(types.InlineKeyboardButton(city, callback_data=f"city_{safe}"))
    return mk


# ══════════════════════════════════════════════════
# ВИТРИНА
# ══════════════════════════════════════════════════

def delivery_type_kb():
    """Выбор типа доставки: клад или НП."""
    mk = types.InlineKeyboardMarkup(row_width=1)
    mk.add(
        types.InlineKeyboardButton("📍 Клад (район)",  callback_data="dlv_klad"),
        types.InlineKeyboardButton("📦 Новая Почта",   callback_data="dlv_np")
    )
    return mk


def districts_kb(city=None):
    mk   = types.InlineKeyboardMarkup(row_width=2)
    dmap = _d_map_for_city(city) if city else {str(i): d for i, d in enumerate(DISTRICTS_KHARKOV)}
    for i, d in dmap.items():
        mk.add(types.InlineKeyboardButton(d, callback_data=f"sh_d_{i}"))
    return mk


def categories_kb(d_idx, products):
    c_map = get_c_map(products)
    mk    = types.InlineKeyboardMarkup(row_width=1)
    for i, cat in c_map.items():
        mk.add(types.InlineKeyboardButton(cat, callback_data=f"sh_c_{d_idx}_{i}"))
    mk.add(types.InlineKeyboardButton("🔙 Назад", callback_data="back_to_dists"))
    return mk


def products_kb(d_idx, c_idx, products):
    c_map = get_c_map(products)
    cat   = c_map[str(c_idx)]
    mk    = types.InlineKeyboardMarkup(row_width=2)
    for w_idx, (w, data) in enumerate(products[cat].items()):
        p = data["price"] if isinstance(data, dict) else data
        mk.add(types.InlineKeyboardButton(
            f"{w} — {p} грн",
            callback_data=f"b_i_{d_idx}_{c_idx}_{w_idx}"
        ))
    mk.add(types.InlineKeyboardButton("🔙 Назад", callback_data=f"sh_d_{d_idx}"))
    return mk


# ══════════════════════════════════════════════════
# КОРЗИНА И ОПЛАТА
# ══════════════════════════════════════════════════

def cart_kb(total):
    mk = types.InlineKeyboardMarkup(row_width=1)
    mk.add(
        types.InlineKeyboardButton(
            f"🤝 ЗАБРОНИРОВАТЬ ({total} грн)",
            callback_data="order_pay_choice"
        ),
        types.InlineKeyboardButton("🗑 ОЧИСТИТЬ", callback_data="cart_clear")
    )
    return mk


def pay_kb(base_total, discount=0, burn=0, applied=0):
    mk        = types.InlineKeyboardMarkup(row_width=1)
    effective = base_total - applied

    if discount > 0 and applied == 0:
        mk.add(types.InlineKeyboardButton(
            f"💎 Применить бонусы (-{discount} грн)",
            callback_data=f"apply_bon_{discount}_{burn}"
        ))

    mk.add(
        types.InlineKeyboardButton(
            f"🏦 Карта  → {round(effective * 1.07)} грн (+7%)",
            callback_data="p_bank_list"
        ),
        types.InlineKeyboardButton(
            f"🪙 Крипта → {round(effective * 0.98)} грн (-2%)",
            callback_data="p_crypto_list"
        ),
        types.InlineKeyboardButton(
            f"💰 Баланс → {round(effective * 0.95)} грн (-5%)",
            callback_data="p_final_bal"
        ),
        types.InlineKeyboardButton("🔙 Назад в корзину", callback_data="back_to_cart")
    )
    return mk


def bank_kb():
    mk = types.InlineKeyboardMarkup(row_width=1)
    for b in BANKS:
        mk.add(types.InlineKeyboardButton(f"🏦 {b}", callback_data=f"p_final_{b}"))
    mk.add(types.InlineKeyboardButton("🔙 Назад", callback_data="order_pay_choice"))
    return mk


def crypto_kb():
    mk   = types.InlineKeyboardMarkup(row_width=1)
    lbls = {
        "USDT_TRC20": "USDT (TRC20)",
        "USDT_BEP20": "USDT (BEP20)",
        "TON":        "TON",
        "LTC":        "LTC"
    }
    for key, label in lbls.items():
        mk.add(types.InlineKeyboardButton(label, callback_data=f"p_final_{key}"))
    mk.add(types.InlineKeyboardButton("🔙 Назад", callback_data="order_pay_choice"))
    return mk


def cart_min_order_kb(need_more):
    mk = types.InlineKeyboardMarkup(row_width=1)
    mk.add(
        types.InlineKeyboardButton("🛍 Добавить товар",  callback_data="go_to_shop"),
        types.InlineKeyboardButton(
            f"💡 Округлить (+{need_more} грн)",
            callback_data=f"round_order_{need_more}"
        ),
        types.InlineKeyboardButton("🗑 Очистить корзину", callback_data="cart_clear")
    )
    return mk


# ══════════════════════════════════════════════════
# ОПЕРАТОР: подтверждение позиций заказа
# ══════════════════════════════════════════════════

def operator_booking_kb(oid, items):
    """
    Для каждой позиции — два столбика: ✅ Есть | ❌ Нет
    items: список {"n": name, "w": weight, ...}
    """
    mk = types.InlineKeyboardMarkup(row_width=2)
    for idx, item in enumerate(items):
        label = f"{item['n']} {item['w']}"
        mk.add(
            types.InlineKeyboardButton(f"✅ {label}",  callback_data=f"bk_ok_{oid}_{idx}"),
            types.InlineKeyboardButton(f"❌ Нет",      callback_data=f"bk_no_{oid}_{idx}")
        )
    mk.add(
        types.InlineKeyboardButton("✅ ВСЁ ЕСТЬ — ПРИНЯТЬ",  callback_data=f"bk_all_ok_{oid}"),
        types.InlineKeyboardButton("❌ ОТМЕНИТЬ ЗАКАЗ",       callback_data=f"bk_cancel_{oid}")
    )
    return mk


def client_confirm_kb(oid):
    """Клиент подтверждает остаток или отказывается."""
    mk = types.InlineKeyboardMarkup(row_width=1)
    mk.add(
        types.InlineKeyboardButton("✅ Подтвердить остаток", callback_data=f"cl_confirm_{oid}"),
        types.InlineKeyboardButton("❌ Отказ",               callback_data=f"cl_cancel_{oid}")
    )
    return mk


# ══════════════════════════════════════════════════
# КАБИНЕТ
# ══════════════════════════════════════════════════

def cabinet_kb():
    mk = types.InlineKeyboardMarkup(row_width=1)
    mk.add(
        types.InlineKeyboardButton("📝 ДАННЫЕ НП",          callback_data="edit_np"),
        types.InlineKeyboardButton("💵 ПОПОЛНИТЬ БАЛАНС",   callback_data="topup_menu"),
        types.InlineKeyboardButton("🎁 РЕФЕРАЛЬНАЯ ССЫЛКА", callback_data="show_ref"),
        types.InlineKeyboardButton("🚪 Сменить аккаунт",    callback_data="logout")
    )
    return mk


def topup_kb():
    mk = types.InlineKeyboardMarkup(row_width=1)
    mk.add(
        types.InlineKeyboardButton("💳 Карта (от 1000 грн)",   callback_data="topup_method_card"),
        types.InlineKeyboardButton("🪙 Крипта (от 500 грн)",   callback_data="topup_method_crypto"),
        types.InlineKeyboardButton("🔙 Назад",                 callback_data="back_to_cab")
    )
    return mk


# ══════════════════════════════════════════════════
# БЕЗОПАСНОСТЬ
# ══════════════════════════════════════════════════

def security_reminder_kb():
    mk = types.InlineKeyboardMarkup(row_width=1)
    mk.add(
        types.InlineKeyboardButton("🚪 /exit — Выйти и очистить", callback_data="do_exit")
    )
    return mk


# ══════════════════════════════════════════════════
# АДМИН-ПАНЕЛЬ
# ══════════════════════════════════════════════════

def admin_kb():
    mk = types.InlineKeyboardMarkup(row_width=2)
    mk.add(
        types.InlineKeyboardButton("📊 Статистика",       callback_data="adm_stats"),
        types.InlineKeyboardButton("🔍 Пробив юзера",     callback_data="adm_search_user"),
        types.InlineKeyboardButton("💰 Изменить баланс",  callback_data="adm_edit_bal"),
        types.InlineKeyboardButton("📢 Рассылка",         callback_data="adm_broadcast"),
        types.InlineKeyboardButton("📥 Выгрузить Excel",  callback_data="adm_export_excel"),
        types.InlineKeyboardButton("📋 Активные брони",   callback_data="book_refresh"),
        types.InlineKeyboardButton("✏️ Редактор товаров", callback_data="adm_products"),
        types.InlineKeyboardButton("📊 Отчёт",            callback_data="adm_report_menu"),
        types.InlineKeyboardButton("👥 Управление ролями",callback_data="adm_roles"),
        types.InlineKeyboardButton("🎟 Промокоды",        callback_data="adm_promos")
    )
    mk.add(types.InlineKeyboardButton("🌐 REX SHOP", url=SITE_URL))
    return mk


def operator_kb():
    """Панель оператора — все функции кроме ролей."""
    mk = types.InlineKeyboardMarkup(row_width=2)
    mk.add(
        types.InlineKeyboardButton("📊 Статистика",       callback_data="adm_stats"),
        types.InlineKeyboardButton("🔍 Пробив юзера",     callback_data="adm_search_user"),
        types.InlineKeyboardButton("💰 Изменить баланс",  callback_data="adm_edit_bal"),
        types.InlineKeyboardButton("📋 Активные брони",   callback_data="book_refresh"),
        types.InlineKeyboardButton("✏️ Редактор товаров", callback_data="adm_products"),
        types.InlineKeyboardButton("📢 Рассылка",         callback_data="adm_broadcast"),
        types.InlineKeyboardButton("📊 Отчёт",            callback_data="adm_report_menu")
    )
    mk.add(types.InlineKeyboardButton("🌐 REX SHOP", url=SITE_URL))
    return mk


def roles_kb():
    mk = types.InlineKeyboardMarkup(row_width=1)
    mk.add(
        types.InlineKeyboardButton("➕ Назначить оператора", callback_data="role_set_operator"),
        types.InlineKeyboardButton("➕ Назначить хелпера",   callback_data="role_set_helper"),
        types.InlineKeyboardButton("➖ Снять роль",          callback_data="role_remove"),
        types.InlineKeyboardButton("📋 Список персонала",    callback_data="role_list"),
        types.InlineKeyboardButton("🔙 Назад",               callback_data="adm_back")
    )
    return mk


def user_manage_kb(found_uid):
    mk = types.InlineKeyboardMarkup(row_width=2)
    mk.add(
        types.InlineKeyboardButton("💵 Баланс",  callback_data=f"edit_val_bal_{found_uid}"),
        types.InlineKeyboardButton("💎 Бонусы",  callback_data=f"edit_val_bon_{found_uid}"),
        types.InlineKeyboardButton("🛍 Покупки", callback_data=f"edit_val_ord_{found_uid}"),
        types.InlineKeyboardButton("🔙 Назад",   callback_data="adm_stats")
    )
    return mk


def book_nav_kb(current, total, oid, status):
    mk  = types.InlineKeyboardMarkup(row_width=3)
    nav = []
    if current > 0:
        nav.append(types.InlineKeyboardButton(
            "⬅️", callback_data=f"book_nav_{current - 1}"
        ))
    nav.append(types.InlineKeyboardButton(
        f"{current + 1}/{total}", callback_data="book_noop"
    ))
    if current < total - 1:
        nav.append(types.InlineKeyboardButton(
            "➡️", callback_data=f"book_nav_{current + 1}"
        ))
    mk.row(*nav)

    if status == "Ожидает подтверждения":
        mk.add(
            types.InlineKeyboardButton("✅ ДАТЬ РЕКВИЗИТЫ", callback_data=f"op_ok_{oid}"),
            types.InlineKeyboardButton("❌ ОТМЕНИТЬ",        callback_data=f"op_no_{oid}")
        )
    elif status == "Ожидает оплаты":
        mk.add(types.InlineKeyboardButton("❌ ОТМЕНИТЬ", callback_data=f"op_no_{oid}"))
    elif status in ("Оплачен, выдача", "Оплачено (Баланс)"):
        mk.add(types.InlineKeyboardButton(
            "🎁 ВЫДАТЬ ТОВАР", callback_data=f"op_deliver_{oid}"
        ))

    mk.add(types.InlineKeyboardButton("🌐 REX SHOP",        url=SITE_URL))
    mk.add(types.InlineKeyboardButton("🔄 Обновить список", callback_data="book_refresh"))
    return mk


def report_period_kb():
    mk = types.InlineKeyboardMarkup(row_width=2)
    mk.add(
        types.InlineKeyboardButton("📅 Сегодня",  callback_data="rep_today"),
        types.InlineKeyboardButton("📅 Вчера",    callback_data="rep_yesterday"),
        types.InlineKeyboardButton("📅 Неделя",   callback_data="rep_week"),
        types.InlineKeyboardButton("📅 Месяц",    callback_data="rep_month"),
        types.InlineKeyboardButton("📅 Всё время",callback_data="rep_all"),
        types.InlineKeyboardButton("✍️ Вручную",  callback_data="rep_manual")
    )
    return mk


def report_type_kb():
    mk = types.InlineKeyboardMarkup(row_width=1)
    mk.add(
        types.InlineKeyboardButton("👤 Пользовательская БД",    callback_data="rpt_type_users"),
        types.InlineKeyboardButton("💰 Финансовый отчёт",       callback_data="rpt_type_fin"),
        types.InlineKeyboardButton("📦 Полный пакет (2 файла)", callback_data="rpt_type_both")
    )
    return mk


# ══════════════════════════════════════════════════
# РЕДАКТОР ТОВАРОВ — ИНДЕКСНЫЙ ПОДХОД
# ══════════════════════════════════════════════════

def product_list_kb(products):
    mk = types.InlineKeyboardMarkup(row_width=1)
    for i, cat in enumerate(products.keys()):
        mk.add(types.InlineKeyboardButton(cat, callback_data=f"fc_{i}"))
    mk.add(types.InlineKeyboardButton("🔙 Назад", callback_data="adm_back"))
    return mk


def product_sizes_kb(cat_idx, products):
    cats = list(products.keys())
    cat  = cats[cat_idx] if cat_idx < len(cats) else None
    mk   = types.InlineKeyboardMarkup(row_width=2)
    if cat:
        for j, size in enumerate(products[cat].keys()):
            mk.add(types.InlineKeyboardButton(size, callback_data=f"fs_{j}"))
    mk.add(types.InlineKeyboardButton("🔙 Назад", callback_data="adm_products"))
    return mk


def product_edit_kb(cat_idx, size_idx):
    mk = types.InlineKeyboardMarkup(row_width=1)
    mk.add(
        types.InlineKeyboardButton("💵 Цена продажи",    callback_data=f"fe_price_{cat_idx}_{size_idx}"),
        types.InlineKeyboardButton("💸 Закупочная цена", callback_data=f"fe_cost_{cat_idx}_{size_idx}"),
        types.InlineKeyboardButton("📝 Название фасовки",callback_data=f"fe_name_{cat_idx}_{size_idx}"),
        types.InlineKeyboardButton("📷 Обновить фото",   callback_data=f"fe_photo_{cat_idx}_{size_idx}"),
        types.InlineKeyboardButton("🔙 Назад",           callback_data=f"fc_{cat_idx}")
    )
    return mk


# ══════════════════════════════════════════════════
# ПРОМОКОДЫ
# ══════════════════════════════════════════════════

def promos_admin_kb():
    mk = types.InlineKeyboardMarkup(row_width=1)
    mk.add(
        types.InlineKeyboardButton("➕ Создать промокод",  callback_data="promo_create"),
        types.InlineKeyboardButton("📋 Список промокодов", callback_data="promo_list"),
        types.InlineKeyboardButton("🔙 Назад",             callback_data="adm_back")
    )
    return mk