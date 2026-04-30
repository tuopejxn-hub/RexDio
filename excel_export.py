import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from datetime import datetime, timedelta
import db as database  # ← ВОТ СЮДА


def parse_date(s: str):
    """Парсит дату формата ДД.ММ.ГГГГ."""
    try:
        return datetime.strptime(s.strip(), "%d.%m.%Y")
    except Exception:
        return None


def filter_orders(db, period):
    """
    Фильтрует заказы по периоду.
    period: "today" | "yesterday" | "week" | "month" | "all" | (datetime, datetime)
    """
    orders = db.get("orders", [])
    now    = datetime.now()

    if period == "today":
        start = now.replace(hour=0,  minute=0,  second=0,  microsecond=0)
        end   = now
    elif period == "yesterday":
        y     = now - timedelta(days=1)
        start = y.replace(hour=0,  minute=0,  second=0,  microsecond=0)
        end   = y.replace(hour=23, minute=59, second=59, microsecond=0)
    elif period == "week":
        start = now - timedelta(days=7)
        end   = now
    elif period == "month":
        start = now - timedelta(days=30)
        end   = now
    elif isinstance(period, tuple):
        start, end = period
        # конец дня для конечной даты
        end = end.replace(hour=23, minute=59, second=59)
    else:
        # "all" — возвращаем все
        return orders

    result = []
    for o in orders:
        date_str = o.get("date", "")
        try:
            odate = datetime.strptime(date_str, "%d.%m.%Y %H:%M")
            if start <= odate <= end:
                result.append(o)
        except Exception:
            pass
    return result


def _apply_header(ws, headers, widths, h_fill, h_font, border, center):
    """Применяет стиль заголовков к первой строке листа."""
    for ci, h in enumerate(headers, 1):
        cell           = ws.cell(row=1, column=ci, value=h)
        cell.font      = h_font
        cell.fill      = h_fill
        cell.alignment = center
        cell.border    = border
        ws.column_dimensions[get_column_letter(ci)].width = widths[ci - 1]
    ws.row_dimensions[1].height = 22


def _style_row(ws, rn, row_data, fills, border, center):
    """Записывает строку данных с чередующимися заливками."""
    fill = fills[rn % 2]
    for ci, v in enumerate(row_data, 1):
        c           = ws.cell(row=rn, column=ci, value=v)
        c.fill      = fill
        c.border    = border
        c.alignment = center


def export_users_to_excel(db, period="all") -> str:
    """
    Генерирует Excel-отчёт и возвращает путь к файлу.
    Листы: Пользователи | Заказы | Финансы
    """
    wb = openpyxl.Workbook()

    # Стили
    h_fill  = PatternFill("solid", fgColor="1a1a2e")
    h_font  = Font(color="ffffff", bold=True, size=11)
    e_fill  = PatternFill("solid", fgColor="f0f4ff")
    o_fill  = PatternFill("solid", fgColor="ffffff")
    g_fill  = PatternFill("solid", fgColor="d4edda")   # зелёный для прибыли
    r_fill  = PatternFill("solid", fgColor="f8d7da")   # красный для убытка
    border  = Border(
        left=Side(style='thin',   color='cccccc'),
        right=Side(style='thin',  color='cccccc'),
        top=Side(style='thin',    color='cccccc'),
        bottom=Side(style='thin', color='cccccc')
    )
    center  = Alignment(horizontal='center', vertical='center')
    fills   = {0: o_fill, 1: e_fill}

    # ── Лист 1: Пользователи ─────────────────────
    ws      = wb.active
    ws.title = "👥 Пользователи"

    headers = [
        "TID", "Логин", "Ключ", "Баланс", "Бонусы",
        "Покупок", "Перезакладов", "Ненаходов",
        "Дата рег.", "Реф. код", "Рефералов",
        "Город НП", "ФИО НП", "Телефон", "Отделение НП"
    ]
    widths  = [14, 20, 44, 12, 10, 10, 14, 12, 18, 14, 10, 20, 28, 16, 16]
    _apply_header(ws, headers, widths, h_fill, h_font, border, center)

    rn = 2
    for tid, udata in db["users"].items():
        for key, acc in udata.get("accounts", {}).items():
            np  = acc.get("np_data", {})
            row = [
                tid,
                acc.get("login"),
                key,
                acc.get("balance",  0),
                acc.get("bonuses",  0),
                acc.get("purchases", 0),
                acc.get("pereklads", 0),
                acc.get("nenahods",  0),
                acc.get("reg_date", "—"),
                acc.get("ref_code", "—"),
                len(acc.get("referrals", [])),
                np.get("city",  "—"),
                np.get("fio",   "—"),
                np.get("phone", "—"),
                np.get("post",  "—")
            ]
            _style_row(ws, rn, row, fills, border, center)
            rn += 1
    ws.freeze_panes = "A2"

    # ── Лист 2: Заказы ───────────────────────────
    ws2       = wb.create_sheet("📦 Заказы")
    o_headers = [
        "ID", "TID", "Логин", "Товар", "Вес", "Район",
        "База (грн)", "К оплате (грн)", "Метод", "Статус",
        "Бонусов списано", "Дата"
    ]
    o_widths  = [10, 14, 18, 18, 8, 20, 12, 14, 18, 22, 16, 18]
    _apply_header(ws2, o_headers, o_widths, h_fill, h_font, border, center)

    filtered = filter_orders(db, period)
    for rn, order in enumerate(filtered, 2):
        row = [
            order.get("id"),
            order.get("uid"),
            order.get("login"),
            order.get("item"),
            order.get("weight"),
            order.get("dist"),
            order.get("price_uah",    0),
            order.get("final_pay",    0),
            order.get("method"),
            order.get("status"),
            order.get("used_bonuses", 0),
            order.get("date", "—")
        ]
        _style_row(ws2, rn, row, fills, border, center)
    ws2.freeze_panes = "A2"

    # ── Лист 3: Финансы ──────────────────────────
    ws3      = wb.create_sheet("💰 Финансы")
    products = db.get("products", {})

    revenue = sum(o.get("final_pay", 0) for o in filtered)
    cost    = 0
    for o in filtered:
        item = o.get("item",   "")
        wgt  = o.get("weight", "")
        if item in products and wgt in products[item]:
            pdata = products[item][wgt]
            cost += pdata["cost"] if isinstance(pdata, dict) else 0
    profit  = revenue - cost

    # Метрики по периоду
    if isinstance(period, tuple):
        period_label = (
            f"{period[0].strftime('%d.%m.%Y')} — {period[1].strftime('%d.%m.%Y')}"
        )
    else:
        period_label = str(period)

    total_accs   = sum(len(u["accounts"]) for u in db["users"].values())
    total_orders = len(db.get("orders", []))

    fin_data = [
        ("📅 Период",                   period_label),
        ("📦 Заказов за период",         len(filtered)),
        ("📦 Заказов всего",             total_orders),
        ("👥 Аккаунтов всего",           total_accs),
        ("💵 Оборот за период (грн)",    revenue),
        ("💸 Закупка за период (грн)",   cost),
        ("📈 Прибыль за период (грн)",   profit),
    ]

    ws3.column_dimensions["A"].width = 30
    ws3.column_dimensions["B"].width = 24

    for ri, (label, val) in enumerate(fin_data, 1):
        lc = ws3.cell(row=ri, column=1, value=label)
        vc = ws3.cell(row=ri, column=2, value=val)

        lc.font      = Font(bold=True)
        lc.fill      = e_fill
        lc.border    = border
        lc.alignment = center

        # Цветовая индикация прибыли
        if label.startswith("📈"):
            vc.fill = g_fill if profit >= 0 else r_fill
        else:
            vc.fill = o_fill
        vc.border    = border
        vc.alignment = center

    ws3.freeze_panes = "A2"

    fname = f"rex_report_{datetime.now().strftime('%d%m%Y_%H%M%S')}.xlsx"
    wb.save(fname)
    return fname
    import db as database


def export_user_database_excel(db) -> str:
    wb     = openpyxl.Workbook()
    h_fill = PatternFill("solid", fgColor="1a1a2e")
    h_font = Font(color="ffffff", bold=True, size=11)
    e_fill = PatternFill("solid", fgColor="f0f4ff")
    o_fill = PatternFill("solid", fgColor="ffffff")
    border = Border(
        left=Side(style='thin', color='cccccc'), right=Side(style='thin', color='cccccc'),
        top=Side(style='thin', color='cccccc'),  bottom=Side(style='thin', color='cccccc')
    )
    center = Alignment(horizontal='center', vertical='center', wrap_text=True)
    fills  = {0: o_fill, 1: e_fill}

    ws       = wb.active
    ws.title = "Пользователи"

    headers = [
        "Telegram ID", "Логин", "Ключ", "Баланс", "Бонусы",
        "Покупок", "Перезакладов", "Ненаходов",
        "Дата регистрации", "Реф. код", "Приглашён от",
        "Кол-во рефералов", "Город", "ФИО", "Телефон", "Отделение НП"
    ]
    widths = [16, 18, 42, 12, 10, 10, 14, 12, 18, 12, 14, 12, 22, 24, 16, 18]
    _apply_header(ws, headers, widths, h_fill, h_font, border, center)

    rn         = 2
    seen_keys  = set()

    for tid, udata in db.get("users", {}).items():
        for key, acc in udata.get("accounts", {}).items():
            if key in seen_keys:
                continue
            seen_keys.add(key)

            np  = acc.get("np_data", {})
            row = [
                tid,
                acc.get("login", "—"),
                key,
                acc.get("balance", 0),
                acc.get("bonuses", 0),
                acc.get("purchases", 0),
                acc.get("pereklads", 0),
                acc.get("nenahods", 0),
                acc.get("reg_date", "—"),
                acc.get("ref_code", "—"),
                acc.get("invited_by", "—"),
                len(acc.get("referrals", [])),
                np.get("city", "—"),
                np.get("fio", "—"),
                np.get("phone", "—"),
                np.get("post", "—"),
            ]
            _style_row(ws, rn, row, fills, border, center)
            rn += 1

    ws.freeze_panes = "A2"
    fname = f"user_db_{datetime.now().strftime('%d%m%Y_%H%M%S')}.xlsx"
    wb.save(fname)
    return fname


def export_finance_to_excel(db, period="all") -> str:
    wb     = openpyxl.Workbook()
    h_fill = PatternFill("solid", fgColor="1a1a2e")
    h_font = Font(color="ffffff", bold=True, size=11)
    e_fill = PatternFill("solid", fgColor="f0f4ff")
    o_fill = PatternFill("solid", fgColor="ffffff")
    g_fill = PatternFill("solid", fgColor="d4edda")
    r_fill = PatternFill("solid", fgColor="f8d7da")
    border = Border(
        left=Side(style='thin', color='cccccc'), right=Side(style='thin', color='cccccc'),
        top=Side(style='thin', color='cccccc'),  bottom=Side(style='thin', color='cccccc')
    )
    center  = Alignment(horizontal='center', vertical='center', wrap_text=True)
    fills   = {0: o_fill, 1: e_fill}
    summary = database.get_finance_summary(db, period)

    # ── ЛИСТ 1: СВОДКА ──────────────────────────
    ws       = wb.active
    ws.title = "Сводка"
    ws.column_dimensions["A"].width = 30
    ws.column_dimensions["B"].width = 20

    profit_val = summary["net_profit"]
    svodka = [
        ("Период",               str(period)),
        ("Заказов",              summary["orders_count"]),
        ("Выручка (грн)",        summary["revenue"]),
        ("Себестоимость (грн)",  summary["cogs"]),
        ("Валовая прибыль (грн)",summary["gross_profit"]),
        ("ЗП / выплаты (грн)",   summary["payouts_sum"]),
        ("Операц. расходы (грн)",summary["op_expenses"]),
        ("Все расходы (грн)",    summary["total_expenses"]),
        ("Чистая прибыль (грн)", profit_val),
        ("Маржа (%)",            summary["margin_pct"]),
    ]

    for ri, (label, val) in enumerate(svodka, 1):
        c1 = ws.cell(row=ri, column=1, value=label)
        c2 = ws.cell(row=ri, column=2, value=val)
        for c in (c1, c2):
            c.border    = border
            c.alignment = center
        c1.font = Font(bold=True)
        c1.fill = e_fill
        if label == "Чистая прибыль (грн)":
            c2.fill = g_fill if profit_val >= 0 else r_fill
            c2.font = Font(bold=True)
        else:
            c2.fill = o_fill

    # ── ЛИСТ 2: ЗАКАЗЫ ──────────────────────────
    ws2       = wb.create_sheet("Заказы")
    headers2  = ["ID", "TID", "Логин", "Товар", "Вес", "Район",
                 "База", "К оплате", "Метод", "Статус", "Бонусов списано", "Дата"]
    widths2   = [10, 14, 16, 18, 10, 18, 12, 12, 18, 20, 16, 18]
    _apply_header(ws2, headers2, widths2, h_fill, h_font, border, center)

    for rn, o in enumerate(filter_orders(db, period), 2):
        _style_row(ws2, rn, [
            o.get("id"),         o.get("uid"),
            o.get("login"),      o.get("item"),
            o.get("weight"),     o.get("dist"),
            o.get("price_uah",0),o.get("final_pay",0),
            o.get("method"),     o.get("status"),
            o.get("used_bonuses",0), o.get("date","—")
        ], fills, border, center)
    ws2.freeze_panes = "A2"

    # ── ЛИСТ 3: РАСХОДЫ ─────────────────────────
    ws3       = wb.create_sheet("Расходы")
    headers3  = ["ID", "Сумма", "Категория", "Описание", "Сотрудник ID", "Дата"]
    widths3   = [8, 12, 16, 36, 14, 18]
    _apply_header(ws3, headers3, widths3, h_fill, h_font, border, center)

    period_str = period if isinstance(period, str) else "all"
    for rn, exp in enumerate(database.get_expenses_by_period(db, period_str), 2):
        _style_row(ws3, rn, [
            exp.get("id"),
            exp.get("amount", 0),
            exp.get("category", "—"),
            exp.get("description", "—"),
            exp.get("employee_id", "—"),
            exp.get("date", "—")
        ], fills, border, center)
    ws3.freeze_panes = "A2"

    # ── ЛИСТ 4: СОТРУДНИКИ ──────────────────────
    ws4      = wb.create_sheet("Сотрудники")
    headers4 = ["ID", "TG ID", "Имя", "Роль", "Тип оплаты", "Ставка", "Добавлен", "Активен"]
    widths4  = [8, 14, 18, 18, 14, 12, 18, 10]
    _apply_header(ws4, headers4, widths4, h_fill, h_font, border, center)

    for rn, emp in enumerate(db.get("employees", []), 2):
        _style_row(ws4, rn, [
            emp.get("id"),
            emp.get("tg_id", "—"),
            emp.get("name", "—"),
            emp.get("role", "—"),
            emp.get("salary_type", "—"),
            emp.get("rate", 0),
            emp.get("added_date", "—"),
            "Да" if emp.get("active", True) else "Нет"
        ], fills, border, center)
    ws4.freeze_panes = "A2"

    # ── ЛИСТ 5: ВЫПЛАТЫ ─────────────────────────
    ws5      = wb.create_sheet("Выплаты")
    headers5 = ["ID", "Employee ID", "Сумма", "Комментарий", "Дата"]
    widths5  = [8, 12, 12, 36, 18]
    _apply_header(ws5, headers5, widths5, h_fill, h_font, border, center)

    for rn, p in enumerate(db.get("payouts", []), 2):
        _style_row(ws5, rn, [
            p.get("id"),
            p.get("employee_id"),
            p.get("amount", 0),
            p.get("comment", "—"),
            p.get("date", "—")
        ], fills, border, center)
    ws5.freeze_panes = "A2"

    # ── ЛИСТ 6: ТОВАРЫ ──────────────────────────
    ws6      = wb.create_sheet("Товары")
    headers6 = ["Категория", "Фасовка", "Продажа", "Закупка", "Маржа", "Маржа %"]
    widths6  = [22, 12, 12, 12, 12, 10]
    _apply_header(ws6, headers6, widths6, h_fill, h_font, border, center)

    rn = 2
    for cat, items in db.get("products", {}).items():
        for size, pdata in items.items():
            price      = pdata.get("price", 0) if isinstance(pdata, dict) else pdata
            cost       = pdata.get("cost",  0) if isinstance(pdata, dict) else 0
            margin     = price - cost
            margin_pct = round(margin / price * 100, 1) if price else 0
            _style_row(ws6, rn, [cat, size, price, cost, margin, margin_pct],
                       fills, border, center)
            rn += 1
    ws6.freeze_panes = "A2"

    fname = f"finance_{datetime.now().strftime('%d%m%Y_%H%M%S')}.xlsx"
    wb.save(fname)
    return fname