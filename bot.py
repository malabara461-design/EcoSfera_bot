import asyncio
import html
import logging
import os
from datetime import datetime

from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
)

# ==================== НАСТРОЙКИ ====================
# Вставьте новый токен от @BotFather вместо текста в кавычках
# (либо задайте переменную окружения BOT_TOKEN в настройках хостинга)
BOT_TOKEN = os.getenv("BOT_TOKEN", "ВСТАВЬТЕ_СЮДА_НОВЫЙ_ТОКЕН").strip()

# Ваш Telegram ID (куда будут приходить заявки от клиентов)
ADMIN_ID = 1442356114

BIKE_MODEL = "U2 Pro"

# Показывать ли итоговую сумму?
# False — итоговая сумма вообще не пишется (указывается только ставка/нед и срок)
# True  — итоговая сумма считается по календарным неделям (52 недели в году)
SHOW_TOTAL = False

# Варианты АКБ и доплата к еженедельному платежу (в рублях)
BATTERIES = {
    "30ah": {"label": "30Ah", "extra_weekly": 0},
    "45ah": {"label": "45Ah", "extra_weekly": 500},
}

# Базовые тарифы (для АКБ 30Ah); для 45Ah автоматически добавляется +500 ₽/нед
TARIFFS = {
    "6000_6m": {
        "base_weekly": 6000,
        "months": 6,
        "period_label": "6 месяцев",
    },
    "8000_4m": {
        "base_weekly": 8000,
        "months": 4,
        "period_label": "4 месяца",
    },
}
# ===================================================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("ecosfera_bot")
router = Router()


class BuyoutForm(StatesGroup):
    choosing_battery = State()
    choosing_tariff = State()
    entering_phone = State()


def format_rub(amount: int) -> str:
    return f"{amount:,}".replace(",", " ") + " ₽"


def calendar_weeks(months: int) -> int:
    # Точное количество календарных недель исходя из 52 недель в году
    return round((months * 52) / 12)


def calc_tariff(bat_key: str, tar_key: str) -> dict:
    battery = BATTERIES[bat_key]
    tariff = TARIFFS[tar_key]
    extra_weekly = battery["extra_weekly"]
    weekly = tariff["base_weekly"] + extra_weekly
    months = tariff["months"]
    weeks = calendar_weeks(months)
    total = weekly * weeks
    period_label = tariff["period_label"]
    return {
        "battery_label": battery["label"],
        "extra_weekly": extra_weekly,
        "weekly": weekly,
        "months": months,
        "weeks": weeks,
        "period_label": period_label,
        "total": total,
        "button_text": f"💳 {format_rub(weekly)}/нед — {period_label}",
        "title": f"{format_rub(weekly)}/неделя на {period_label}",
    }


def battery_kb() -> InlineKeyboardMarkup:
    rows = []
    for key, info in BATTERIES.items():
        extra = info["extra_weekly"]
        suffix = f" (+{format_rub(extra)}/нед)" if extra > 0 else ""
        rows.append(
            [InlineKeyboardButton(text=f"🔋 АКБ {info['label']}{suffix}", callback_data=f"bat:{key}")]
        )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def tariff_kb(bat_key: str) -> InlineKeyboardMarkup:
    rows = []
    for tar_key in TARIFFS:
        details = calc_tariff(bat_key, tar_key)
        rows.append(
            [
                InlineKeyboardButton(
                    text=details["button_text"],
                    callback_data=f"tar:{bat_key}:{tar_key}",
                )
            ]
        )
    rows.append(
        [InlineKeyboardButton(text="⬅️ Назад к выбору АКБ", callback_data="back:bat")]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def phone_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="📱 Отправить мой номер телефона", request_contact=True)],
            [KeyboardButton(text="❌ Отмена")],
        ],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


def restart_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🔄 Оформить еще одну заявку", callback_data="restart")]
        ]
    )


def welcome_text() -> str:
    extra_45 = BATTERIES["45ah"]["extra_weekly"]
    return (
        f"⚡ <b>Выкуп электровелосипеда {BIKE_MODEL}</b>\n\n"
        "Оформите заявку за 30 секунд — выберите емкость аккумулятора:\n\n"
        f"⚠️ <i>Обратите внимание: с АКБ 45Ah цена дороже на {format_rub(extra_45)} в неделю.</i>"
    )


def format_total_line(weeks: int, total_sum: int) -> str:
    if not SHOW_TOTAL:
        return ""
    return f"\n💰 <b>Итого (~{weeks} календарных нед):</b> {format_rub(total_sum)}"


@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    await state.set_state(BuyoutForm.choosing_battery)
    await message.answer(welcome_text(), reply_markup=battery_kb())


@router.callback_query(F.data == "restart")
async def cb_restart(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await state.set_state(BuyoutForm.choosing_battery)
    await callback.message.answer(welcome_text(), reply_markup=battery_kb())
    await callback.answer()


@router.callback_query(F.data == "back:bat")
async def cb_back_battery(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(BuyoutForm.choosing_battery)
    await callback.message.edit_text(welcome_text(), reply_markup=battery_kb())
    await callback.answer()


@router.callback_query(F.data.startswith("bat:"))
async def cb_select_battery(callback: CallbackQuery, state: FSMContext) -> None:
    bat_key = callback.data.split(":", 1)[1]
    if bat_key not in BATTERIES:
        await callback.answer("Неизвестный вариант АКБ", show_alert=True)
        return

    battery = BATTERIES[bat_key]
    await state.update_data(
        battery_key=bat_key,
        battery_label=battery["label"],
        extra_weekly=battery["extra_weekly"],
    )
    await state.set_state(BuyoutForm.choosing_tariff)

    extra_note = ""
    if battery["extra_weekly"] > 0:
        extra_note = (
            f"\n⚠️ <i>Цены ниже указаны с учетом доплаты +{format_rub(battery['extra_weekly'])}/нед за АКБ {battery['label']}.</i>\n"
        )

    await callback.message.edit_text(
        f"🚲 Модель: <b>{BIKE_MODEL} (выкуп)</b>\n"
        f"🔋 Аккумулятор: <b>{battery['label']}</b>"
        f"{extra_note}\n"
        "Выберите удобный тариф выкупа:",
        reply_markup=tariff_kb(bat_key),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("tar:"))
async def cb_select_tariff(callback: CallbackQuery, state: FSMContext) -> None:
    parts = callback.data.split(":")
    if len(parts) != 3:
        await callback.answer("Некорректные данные тарифа", show_alert=True)
        return

    _, bat_key, tar_key = parts
    if bat_key not in BATTERIES or tar_key not in TARIFFS:
        await callback.answer("Неизвестный тариф", show_alert=True)
        return

    details = calc_tariff(bat_key, tar_key)

    await state.update_data(
        battery_key=bat_key,
        battery_label=details["battery_label"],
        extra_weekly=details["extra_weekly"],
        tariff_key=tar_key,
        tariff_title=details["title"],
        weekly=details["weekly"],
        months=details["months"],
        weeks=details["weeks"],
        total_sum=details["total"],
    )
    await state.set_state(BuyoutForm.entering_phone)

    extra_line = (
        f" (включая +{format_rub(details['extra_weekly'])}/нед за АКБ {details['battery_label']})"
        if details["extra_weekly"] > 0
        else ""
    )
    total_line = format_total_line(details["weeks"], details["total"])

    await callback.message.edit_text(
        f"🚲 Модель: <b>{BIKE_MODEL} (выкуп)</b>\n"
        f"🔋 Аккумулятор: <b>{details['battery_label']}</b>\n"
        f"💳 Тариф: <b>{details['title']}</b>{extra_line}"
        f"{total_line}"
    )
    await callback.message.answer(
        "Остался последний шаг — нажмите кнопку ниже, чтобы отправить номер телефона, "
        "или напишите его вручную в чат:",
        reply_markup=phone_kb(),
    )
    await callback.answer()


@router.message(F.text == "❌ Отмена")
async def msg_cancel(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer("Заявка отменена.", reply_markup=ReplyKeyboardRemove())
    await cmd_start(message, state)


@router.message(BuyoutForm.entering_phone)
async def msg_receive_phone(message: Message, state: FSMContext, bot: Bot) -> None:
    if message.contact and message.contact.phone_number:
        phone = message.contact.phone_number.strip()
        if not phone.startswith("+"):
            phone = "+" + phone
    elif message.text:
        phone = message.text.strip()
        digits = "".join(ch for ch in phone if ch.isdigit())
        if len(digits) < 7:
            await message.answer(
                "Похоже, номер указан не полностью. "
                "Введите корректный номер телефона или нажмите кнопку «📱 Отправить мой номер телефона»."
            )
            return
    else:
        await message.answer(
            "Пожалуйста, отправьте номер телефона кнопкой ниже или напишите его текстом."
        )
        return

    data = await state.get_data()
    user = message.from_user

    safe_name = html.escape(user.full_name or "Без имени")
    safe_username = f"@{html.escape(user.username)}" if user.username else "без username"
    safe_phone = html.escape(phone)
    safe_bat = html.escape(str(data.get("battery_label", "—")))
    safe_tariff = html.escape(str(data.get("tariff_title", "—")))
    extra_weekly = int(data.get("extra_weekly", 0))
    total_sum = int(data.get("total_sum", 0))
    weeks = int(data.get("weeks", 0))
    now_str = datetime.now().strftime("%d.%m.%Y %H:%M")

    extra_note = f" (+{format_rub(extra_weekly)}/нед)" if extra_weekly > 0 else ""
    total_line = format_total_line(weeks, total_sum)

    admin_text = (
        f"🔥 <b>Новая заявка на выкуп {BIKE_MODEL}!</b>\n\n"
        f"🚲 <b>Модель:</b> {BIKE_MODEL}\n"
        f"🔋 <b>АКБ:</b> {safe_bat}{extra_note}\n"
        f"💳 <b>Тариф:</b> {safe_tariff}"
        f"{total_line}\n\n"
        f"📞 <b>Телефон:</b> <code>{safe_phone}</code>\n"
        f"👤 <b>Клиент:</b> {safe_name} ({safe_username})\n"
        f"🔗 <a href=\"tg://user?id={user.id}\">Написать клиенту в Telegram</a>\n"
        f"🕒 <i>{now_str}</i>"
    )

    try:
        await bot.send_message(chat_id=ADMIN_ID, text=admin_text)
    except Exception as exc:
        logger.error("Ошибка отправки уведомления админу (ADMIN_ID=%s): %s", ADMIN_ID, exc)

    await state.clear()
    await message.answer(
        "✅ <b>Заявка принята!</b>\n\n"
        f"Вы выбрали <b>{BIKE_MODEL}</b> с АКБ <b>{safe_bat}</b> по тарифу <b>{safe_tariff}</b>.\n"
        "Мы скоро свяжемся с вами по указанному номеру.",
        reply_markup=ReplyKeyboardRemove(),
    )
    await message.answer(
        "Если захотите оформить еще одну заявку, нажмите кнопку ниже:",
        reply_markup=restart_kb(),
    )


async def main() -> None:
    if not BOT_TOKEN or BOT_TOKEN == "ВСТАВЬТЕ_СЮДА_НОВЫЙ_ТОКЕН":
        raise RuntimeError(
            "Не указан BOT_TOKEN! Откройте bot.py и вставьте ваш новый токен от @BotFather "
            "(или задайте переменную окружения BOT_TOKEN на хостинге)."
        )

    bot = Bot(
        token=BOT_TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher()
    dp.include_router(router)

    logger.info("Бот выкупа %s запускается (ADMIN_ID=%s)...", BIKE_MODEL, ADMIN_ID)
    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
