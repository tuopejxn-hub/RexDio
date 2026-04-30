from telebot import types
import db as database
from datetime import datetime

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
# ФИНАНСОВАЯ ТАБЛИЦА
# ══════════════════════════════════════════════════

def _get_finance_table(period="month"):
    """Генерирует таблицу с расходами и прибылью."""
    summary = database.get_finance_summary(db, period)
    
    labels = {
        "today": "СЕГОДНЯ",
        "week":  "НЕДЕЛЯ",
        "month": "МЕСЯЦ",
        "all":   "ВСЁ ВРЕМЯ"
    }
    
    return (
        f"💼 *ФИНАНСОВАЯ ТАБЛИЦА* | {labels.get(period, period.upper())}\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"📦 *ПРОДАЖИ:*\n"
        f"   • Заказов: {summary['orders_count']} шт\n"
        f"   • Выручка: {summary['revenue']:,} грн\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"💸 *РАСХОДЫ:*\n"
        f"   • Закупка товара: {summary['cogs']:,} грн\n"
        f"   • ЗП персонала: {summary['payouts_sum']:,} грн\n"
        f"   • Операционные: {summary['op_expenses']:,} грн\n"
        f"   • **ИТОГО расходов:** {summary['total_expenses']:,} грн\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"📊 *ПРИБЫЛЬ:*\n"
        f"   • Валовая: {summary['gross_profit']:,} грн\n"
        f"   • **Чистая:** {summary['net_profit']:,} грн\n"
        f"   • Маржа: {summary['margin_pct']}%\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━━━━"
    )


def _period_kb():
    mk = types.InlineKeyboardMarkup(row_width=2)
    mk.add(
        types.InlineKeyboardButton("📅 Сегодня", callback_data="pay_today"),
        types.InlineKeyboardButton("📅 Неделя",  callback_data="pay_week"),
        types.InlineKeyboardButton("📅 Месяц",   callback_data="pay_month"),
        types.InlineKeyboardButton("📅 Всё",     callback_data="pay_all")
    )
    return mk


# ══════════════════════════════════════════════════
# ХЭНДЛЕРЫ
# ══════════════════════════════════════════════════

def _register_handlers():

    @bot.message_handler(commands=['pay'])
    def cmd_pay(message):
        if message.from_user.id != ADMIN_ID:
            return
        bot.send_message(
            message.chat.id,
            _get_finance_table("month"),
            parse_mode="Markdown",
            reply_markup=_period_kb()
        )

    @bot.callback_query_handler(func=lambda c: c.data.startswith("pay_") and c.data != "pay_choice")
    def pay_period(call):
        if call.from_user.id != ADMIN_ID:
            return
        
        # Извлекаем период из callback_data
        period = call.data.replace("pay_", "")
        bot.answer_callback_query(call.id)
        
        try:
            bot.edit_message_text(
                _get_finance_table(period),
                call.message.chat.id,
                call.message.id,
                parse_mode="Markdown",
                reply_markup=_period_kb()
            )
        except Exception as e:
            if "not modified" not in str(e):
                print(f"[pay] {e}")