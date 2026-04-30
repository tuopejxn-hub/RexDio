import json
import os
import random
import string
from datetime import datetime

DB_FILE = 'users_db.json'

BONUS_RATE         = 0.10
REF_REG_BONUS      = 4
REF_PURCHASE_BONUS = 20
CASHBACK_PER_100   = 0  # кэшбек отключён

# Роли
ROLE_ADMIN    = "admin"
ROLE_OPERATOR = "operator"
ROLE_HELPER   = "helper"
ROLE_USER     = "user"

# Оператор по умолчанию (логин в системе)
DEFAULT_OPERATOR_LOGIN = "RexOperator"

# Лимиты пополнения
MIN_TOPUP_CARD   = 1000
MIN_TOPUP_CRYPTO = 500

# Минимум для НП
MIN_NP_ORDER = 900

# Автоудаление реквизитов (секунды)
PAYMENT_MSG_TTL = 600  # 10 минут

# Бан оплат после просрочки (секунды)
PAYMENT_BAN_TTL = 4 * 3600  # 4 часа


def load_db():
    default = {
        "users":         {},
        "orders":        [],
        "order_counter": 1,
        "helpers":       [],
        # ── РОЛИ ─────────────────────────────────
        "roles": {
            # tid -> role (admin"ТУТ_TELEGRAM_ID_ОПЕРАТОРА": "operator"/ope"ТУТ_TELEGRAM_ID_ОПЕРАТОРА": "operator"rator/helper/user)
        },
        # ── ПРОМОКОДЫ ────────────────────────────
        "promos": {},
        # ── ФИНАНСЫ ──────────────────────────────
        "expenses":        [],
        "expense_counter": 1,
        # ── ПЕРСОНАЛ ─────────────────────────────
        "employees":        [],
        "employee_counter": 1,
        # ── ВЫПЛАТЫ ──────────────────────────────
        "payouts":        [],
        "payout_counter": 1,
        # ── ГРУППЫ ЗАКАЗОВ (для системы подтверждения позиций) ───
        "order_groups": {},
        # ── ТОВАРЫ ───────────────────────────────
        "products": {
            "🍀 Шишки": {
                "1г":  {"price": 420,  "cost": 200},
                "2г":  {"price": 820,  "cost": 390},
                "3г":  {"price": 1150, "cost": 550},
                "5г":  {"price": 1700, "cost": 800}
            },
            "🍫 Гашиш": {
                "1г":  {"price": 500,  "cost": 250},
                "2г":  {"price": 980,  "cost": 480},
                "3г":  {"price": 1420, "cost": 680},
                "5г":  {"price": 2370, "cost": 1100}
            },
            "💎 Мефедрон": {
                "0.5г": {"price": 550,  "cost": 270},
                "1г":   {"price": 900,  "cost": 430},
                "2г":   {"price": 1700, "cost": 810},
                "3г":   {"price": 2400, "cost": 1150}
            },
            "⚡️ Альфа-PvP": {
                "0.5г": {"price": 500,  "cost": 240},
                "1г":   {"price": 850,  "cost": 410},
                "2г":   {"price": 1600, "cost": 770},
                "3г":   {"price": 2200, "cost": 1050}
            }
        }
    }

    if not os.path.exists(DB_FILE):
        save_db(default)
        return default

    try:
        with open(DB_FILE, 'r', encoding='utf-8') as f:
            data = json.load(f)
        for key, val in default.items():
            if key not in data:
                data[key] = val
        return data
    except Exception:
        return default


def save_db(data):
    with open(DB_FILE, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=4, ensure_ascii=False)
        
# ══════════════════════════════════════════════════
# РОЛИ
# ══════════════════════════════════════════════════

def get_role(db, tid):
    """Возвращает роль пользователя по tid."""
    tid = str(tid)
    return db.get("roles", {}).get(tid, ROLE_USER)


def set_role(db, tid, role):
    tid = str(tid)
    if "roles" not in db:
        db["roles"] = {}
    db["roles"][tid] = role
    save_db(db)


def is_admin(db, tid):
    return get_role(db, tid) == ROLE_ADMIN


def is_operator(db, tid):
    role = get_role(db, tid)
    return role in (ROLE_ADMIN, ROLE_OPERATOR)


def is_helper(db, tid):
    role = get_role(db, tid)
    return role in (ROLE_ADMIN, ROLE_OPERATOR, ROLE_HELPER)


def get_all_staff(db):
    """Возвращает всех с ролью выше user."""
    result = {}
    for tid, role in db.get("roles", {}).items():
        if role != ROLE_USER:
            result[tid] = role
    return result


# ══════════════════════════════════════════════════
# ГЕНЕРАТОРЫ ID
# ══════════════════════════════════════════════════

def gen_key():
    p = lambda k: ''.join(random.choices(string.ascii_uppercase + string.digits, k=k))
    return f"{p(5)}-{p(5)}-{p(5)}-{p(5)}-{p(2)}-{p(3)}"


def gen_ref_code():
    return ''.join(random.choices(string.ascii_uppercase + string.digits, k=8))


def get_next_oid(db):
    num = str(db["order_counter"]).zfill(6)
    db["order_counter"] += 1
    save_db(db)
    return num


def get_next_expense_id(db):
    eid = db.get("expense_counter", 1)
    db["expense_counter"] = eid + 1
    return eid


def get_next_employee_id(db):
    eid = db.get("employee_counter", 1)
    db["employee_counter"] = eid + 1
    return eid


def get_next_payout_id(db):
    pid = db.get("payout_counter", 1)
    db["payout_counter"] = pid + 1
    return pid


# ══════════════════════════════════════════════════
# ПОЛЬЗОВАТЕЛИ
# ══════════════════════════════════════════════════

def register_user(db, tid, login, password, ref_code=None):
    tid    = str(tid)
    key    = gen_key()
    my_ref = gen_ref_code()

    account = {
        "login":      login,
        "password":   password,
        "key":        key,
        "balance":    0,
        "bonuses":    0,
        "purchases":  0,
        "pereklads":  0,
        "nenahods":   0,
        "cart":       [],
        "orders":     [],
        "city":       None,   # выбранный город (Люботин / Харьков)
        "reg_date":   datetime.now().strftime("%d.%m.%Y %H:%M"),
        "ref_code":   my_ref,
        "invited_by": None,
        "referrals":  [],
        "payment_ban_until": None,  # бан на оплату до этого времени
        "np_data": {
            "city":  "",
            "fio":   "Не указано",
            "phone": "Не указано",
            "post":  ""
        }
    }

    if tid not in db["users"]:
        db["users"][tid] = {"tid": tid, "accounts": {}, "active_key": None}

    db["users"][tid]["accounts"][key] = account
    db["users"][tid]["active_key"]    = key

    # Автоназначение оператора по логину
    if login == DEFAULT_OPERATOR_LOGIN:
        set_role(db, tid, ROLE_OPERATOR)

    if ref_code:
        for uid, udata in db["users"].items():
            for akey, acc in udata["accounts"].items():
                if acc.get("ref_code") == ref_code:
                    acc["bonuses"] = acc.get("bonuses", 0) + REF_REG_BONUS
                    account["invited_by"] = uid
                    acc.setdefault("referrals", []).append(tid)
                    break

    save_db(db)
    return key, account


def get_active_account(db, tid):
    tid  = str(tid)
    user = db["users"].get(tid)
    if not user or not user.get("active_key"):
        return None
    return user["accounts"].get(user["active_key"])


def get_active_key(db, tid):
    tid  = str(tid)
    user = db["users"].get(tid)
    if not user:
        return None
    return user.get("active_key")


def login_user(db, tid, login, password):
    tid = str(tid)
    for uid, udata in db["users"].items():
        for key, acc in udata["accounts"].items():
            if acc["login"] == login and acc["password"] == password:
                if tid not in db["users"]:
                    db["users"][tid] = {"tid": tid, "accounts": {}, "active_key": None}
                db["users"][tid]["active_key"] = key
                if key not in db["users"][tid]["accounts"]:
                    db["users"][tid]["accounts"][key] = acc
                # Автоназначение оператора при входе
                if login == DEFAULT_OPERATOR_LOGIN:
                    set_role(db, tid, ROLE_OPERATOR)
                save_db(db)
                return key, acc
    return None, None


def login_by_key(db, tid, key):
    tid = str(tid)
    key = key.strip()
    for uid, udata in db["users"].items():
        if key in udata["accounts"]:
            acc = udata["accounts"][key]
            if tid not in db["users"]:
                db["users"][tid] = {"tid": tid, "accounts": {}, "active_key": None}
            db["users"][tid]["active_key"] = key
            if key not in db["users"][tid]["accounts"]:
                db["users"][tid]["accounts"][key] = acc
            if acc.get("login") == DEFAULT_OPERATOR_LOGIN:
                set_role(db, tid, ROLE_OPERATOR)
            save_db(db)
            return key, acc
    return None, None


def logout_user(db, tid):
    tid = str(tid)
    if tid in db["users"]:
        db["users"][tid]["active_key"] = None
        save_db(db)


# ══════════════════════════════════════════════════
# ГОРОД
# ══════════════════════════════════════════════════

def set_user_city(db, tid, city):
    tid  = str(tid)
    akey = get_active_key(db, tid)
    if akey:
        db["users"][tid]["accounts"][akey]["city"] = city
        save_db(db)


def get_user_city(db, tid):
    acc = get_active_account(db, tid)
    if acc:
        return acc.get("city")
    return None


# ══════════════════════════════════════════════════
# БАН ОПЛАТ
# ══════════════════════════════════════════════════

def set_payment_ban(db, tid):
    """Ставит бан на оплату на 4 часа."""
    tid  = str(tid)
    akey = get_active_key(db, tid)
    if not akey:
        return
    from datetime import timedelta
    ban_until = (datetime.now() + timedelta(seconds=PAYMENT_BAN_TTL)).strftime("%d.%m.%Y %H:%M")
    db["users"][tid]["accounts"][akey]["payment_ban_until"] = ban_until
    save_db(db)


def check_payment_ban(db, tid):
    """Проверяет, забанен ли юзер. Возвращает (True/False, время_до_снятия)."""
    acc = get_active_account(db, tid)
    if not acc:
        return False, None
    ban_until_str = acc.get("payment_ban_until")
    if not ban_until_str:
        return False, None
    try:
        ban_until = datetime.strptime(ban_until_str, "%d.%m.%Y %H:%M")
        if datetime.now() < ban_until:
            return True, ban_until_str
        else:
            # Бан истёк — снимаем
            tid  = str(tid)
            akey = get_active_key(db, tid)
            if akey:
                db["users"][tid]["accounts"][akey]["payment_ban_until"] = None
                save_db(db)
            return False, None
    except Exception:
        return False, None


# ══════════════════════════════════════════════════
# БОНУСНАЯ СИСТЕМА
# ══════════════════════════════════════════════════

def get_bonus_discount(account, total_price):
    bonuses   = account.get("bonuses", 0)
    bonus_uah = bonuses * BONUS_RATE
    max_disc  = total_price * 0.5
    actual    = min(bonus_uah, max_disc)
    to_burn   = int(actual / BONUS_RATE)
    return round(actual, 2), to_burn


def calc_final_price(base_price, method_key):
    if method_key in ("USDT_TRC20", "USDT_BEP20", "TON", "LTC"):
        return round(base_price * 0.98, 2)
    elif method_key == "bal":
        return round(base_price * 0.95, 2)
    else:
        return round(base_price * 1.07, 2)


def add_cashback(db, tid, key, purchase_amount):
    # Кэшбек отключён
    return 0


def add_referral_purchase_bonus(db, tid, purchase_amount=0):
    """
    За каждые 100 грн покупки реферала — +20 бонусов пригласившему.
    """
    tid = str(tid)
    acc = get_active_account(db, tid)
    if not acc:
        return
    inviter_tid = acc.get("invited_by")
    if not inviter_tid:
        return
    inviter_data = db["users"].get(str(inviter_tid))
    if not inviter_data:
        return
    ikey = inviter_data.get("active_key")
    if not ikey:
        return
    inviter_acc = inviter_data["accounts"].get(ikey)
    if inviter_acc and purchase_amount > 0:
        bonus = (int(purchase_amount) // 100) * REF_PURCHASE_BONUS
        if bonus > 0:
            inviter_acc["bonuses"] = inviter_acc.get("bonuses", 0) + bonus


def is_np_ready(account):
    np = account.get("np_data", {})
    return (
        np.get("fio",   "Не указано") != "Не указано" and
        np.get("phone", "Не указано") != "Не указано" and
        bool(np.get("city", "")) and
        bool(np.get("post", ""))
    )


# ══════════════════════════════════════════════════
# ПРОМОКОДЫ
# ══════════════════════════════════════════════════

def create_promo(db, amount, uses, promo_type="balance"):
    """
    promo_type: "balance" — зачисляется на баланс, "discount" — скидка на заказ
    """
    import random
    import string
    code = ''.join(random.choices(string.ascii_uppercase + string.digits, k=8))
    if "promos" not in db:
        db["promos"] = {}
    db["promos"][code] = {
        "amount":       amount,
        "type":         promo_type,
        "uses_left":    uses,
        "uses_total":   uses,
        "created":      datetime.now().strftime("%d.%m.%Y %H:%M"),
        "activated_by": []
    }
    save_db(db)
    return code


def activate_promo(db, tid, code):
    """
    Возвращает (success, message, amount).
    """
    tid    = str(tid)
    promos = db.get("promos", {})
    promo  = promos.get(code.upper().strip())

    if not promo:
        return False, "❌ Промокод не найден.", 0
    if promo["uses_left"] <= 0:
        return False, "❌ Промокод уже исчерпан.", 0
    if tid in promo.get("activated_by", []):
        return False, "❌ Вы уже использовали этот промокод.", 0

    amount = promo["amount"]
    akey   = get_active_key(db, tid)
    if not akey:
        return False, "❌ Ошибка авторизации.", 0

    if promo["type"] == "balance":
        db["users"][tid]["accounts"][akey]["balance"] += amount

    promo["uses_left"] -= 1
    promo["activated_by"].append(tid)
    save_db(db)
    return True, f"✅ Промокод активирован! +{amount} грн на баланс.", amount


# ══════════════════════════════════════════════════
# ФИНАНСОВАЯ АНАЛИТИКА
# ══════════════════════════════════════════════════

def get_finance_summary(db, period="month"):
    from datetime import timedelta
    now    = datetime.now()
    orders = db.get("orders", [])

    if period == "today":
        start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    elif period == "week":
        start = now - timedelta(days=7)
    elif period == "month":
        start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    else:
        start = datetime(2000, 1, 1)

    done_statuses = {"Выдан", "Оплачено (Баланс)"}
    filtered      = []
    for o in orders:
        if o.get("status") not in done_statuses:
            continue
        try:
            odate = datetime.strptime(o.get("date", ""), "%d.%m.%Y %H:%M")
            if odate >= start:
                filtered.append(o)
        except Exception:
            pass

    revenue  = sum(o.get("final_pay", 0) for o in filtered)
    products = db.get("products", {})
    cogs     = 0
    for o in filtered:
        item = o.get("item", "")
        wgt  = o.get("weight", "")
        if item in products and wgt in products[item]:
            pdata = products[item][wgt]
            cogs += pdata.get("cost", 0) if isinstance(pdata, dict) else 0

    expenses_list = db.get("expenses", [])
    op_expenses   = 0
    for exp in expenses_list:
        try:
            edate = datetime.strptime(exp.get("date", ""), "%d.%m.%Y %H:%M")
            if edate >= start:
                op_expenses += exp.get("amount", 0)
        except Exception:
            pass

    payouts_list = db.get("payouts", [])
    payouts_sum  = 0
    for p in payouts_list:
        try:
            pdate = datetime.strptime(p.get("date", ""), "%d.%m.%Y %H:%M")
            if pdate >= start:
                payouts_sum += p.get("amount", 0)
        except Exception:
            pass

    total_expenses = op_expenses + payouts_sum
    gross_profit   = revenue - cogs
    net_profit     = gross_profit - total_expenses
    margin_pct     = round((net_profit / revenue * 100), 1) if revenue > 0 else 0

    return {
        "period":         period,
        "orders_count":   len(filtered),
        "revenue":        revenue,
        "cogs":           cogs,
        "gross_profit":   gross_profit,
        "op_expenses":    op_expenses,
        "payouts_sum":    payouts_sum,
        "total_expenses": total_expenses,
        "net_profit":     net_profit,
        "margin_pct":     margin_pct
    }


# ══════════════════════════════════════════════════
# СОТРУДНИКИ
# ══════════════════════════════════════════════════

def add_employee(db, tg_id, name, role, salary_type="fixed", rate=0):
    emp = {
        "id":          get_next_employee_id(db),
        "tg_id":       str(tg_id),
        "name":        name,
        "role":        role,
        "salary_type": salary_type,
        "rate":        rate,
        "added_date":  datetime.now().strftime("%d.%m.%Y %H:%M"),
        "active":      True
    }
    db["employees"].append(emp)
    save_db(db)
    return emp


def get_employees(db, active_only=True):
    emps = db.get("employees", [])
    if active_only:
        return [e for e in emps if e.get("active", True)]
    return emps


def find_employee(db, emp_id):
    for e in db.get("employees", []):
        if e["id"] == emp_id:
            return e
    return None


def deactivate_employee(db, emp_id):
    for e in db.get("employees", []):
        if e["id"] == emp_id:
            e["active"] = False
    save_db(db)


# ══════════════════════════════════════════════════
# РАСХОДЫ И ВЫПЛАТЫ
# ══════════════════════════════════════════════════

def add_expense(db, amount, description, category="other", employee_id=None):
    if "expenses" not in db:
        db["expenses"] = []
    exp = {
        "id":          db.get("expense_counter", 1),
        "amount":      amount,
        "description": description,
        "category":    category,
        "employee_id": employee_id,
        "date":        datetime.now().strftime("%d.%m.%Y %H:%M")
    }
    db["expenses"].append(exp)
    db["expense_counter"] = db.get("expense_counter", 1) + 1
    save_db(db)
    return exp


def add_payout(db, employee_id, amount, comment):
    payout = {
        "id":          get_next_payout_id(db),
        "employee_id": employee_id,
        "amount":      amount,
        "comment":     comment,
        "date":        datetime.now().strftime("%d.%m.%Y %H:%M")
    }
    db["payouts"].append(payout)
    add_expense(
        db, amount,
        f"ЗП/выплата сотруднику (ID {employee_id}): {comment}",
        category="salary",
        employee_id=employee_id
    )
    save_db(db)
    return payout


def get_employee_payouts(db, employee_id):
    return [p for p in db.get("payouts", []) if p.get("employee_id") == employee_id]


def get_expenses_by_period(db, period="month"):
    from datetime import timedelta
    now  = datetime.now()
    exps = db.get("expenses", [])

    if period == "today":
        start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    elif period == "week":
        start = now - timedelta(days=7)
    elif period == "month":
        start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    else:
        return exps

    result = []
    for e in exps:
        try:
            edate = datetime.strptime(e.get("date", ""), "%d.%m.%Y %H:%M")
            if edate >= start:
                result.append(e)
        except Exception:
            pass
    return result