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
# Токен автоматически берется из переменной окружения BOT_TOKEN на хостинге
# (или можно вписать вручную вместо заглушки ниже)
BOT_TOKEN = os.getenv("BOT_TOKEN", "ВСТАВЬТЕ_СЮДА_НОВЫЙ_ТОКЕН").strip()

# Ваш Telegram ID (куда будут приходить заявки от клиентов)
ADMIN_ID = 1442356114

BIKE_MODEL = "U2 Pro"

BILLING_NOTE = "📅 <i>Расчет идет по календарным неделям.</i>"

BATTERIES = {
    "30ah": "30Ah",
    "45ah": "45Ah",
}

# Индивидуальные тарифные сетки для каждой емкости АКБ
TARIFFS_BY_BATTERY = {
    "30ah": {
        "5500_7m": {
            "button": "💳 5 500 ₽/нед — 7 месяцев",
            "title": "5 500 ₽/неделя (в течение 7 месяцев)",
            "is_custom": False,
        },
        "6000_6m": {
            "button": "💳 6 000 ₽/нед — 6 месяцев",
            "title": "6 000 ₽/неделя (в течение 6 месяцев)",
            "is_custom": False,
        },
        "7000_5m": {
            "button": "💳 7 000 ₽/нед — 5 месяцев",
            "title": "7 000 ₽/неделя (в течение 5 месяцев)",
            "is_custom": False,
        },
        "8000_4m": {
            "button": "💳 8 000 ₽/нед — 4 месяца",
            "title": "8 000 ₽/неделя (в течение 4 месяцев)",
            "is_custom": False,
        },
        "custom": {
            "button": "🤝 Индивидуальное предложение",
            "title": "Индивидуальное предложение",
            "is_custom": True,
        },
    },
    "45ah": {
        "6000_8m": {
            "button": "💳 6 000 ₽/нед — 8 месяцев",
            "title": "6 000 ₽/неделя (в течение 8 месяцев)",
            "is_custom": False,
        },
        "6500_7m": {
            "button": "💳 6 500 ₽/нед — 7 месяцев",
            "title": "6 500 ₽/неделя (в течение 7 месяцев)",
            "is_custom": False,
        },
        "7500_6m": {
            "button": "💳 7 500 ₽/нед — 6 месяцев",
            "title": "7 500 ₽/неделя (в течение 6 месяцев)",
            "is_custom": False,
        },
        "8500_5m": {
            "button": "💳 8 500 ₽/нед — 5 месяцев",
            "title": "8 500 ₽/неделя (в течение 5 месяцев)",
            "is_custom": False,
        },
        "custom": {
            "button": "🤝 Индивидуальное предложение",
            "title": "Индивидуальное предложение",
            "is_custom": True,
        },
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
    entering_custom_note = State()
    entering_phone = State()


def battery_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=f"🔋 АКБ {label}", callback_data=f"bat:{key}")]
            for key, label in BATTERIES.items()
        ]
    )


def tariff_kb(bat_key: str) -> InlineKeyboardMarkup:
    tariffs = TARIFFS_BY_BATTERY[bat_key]
    rows = [
        [
            InlineKeyboardButton(
                text=info["button"],
                callback_data=f"tar:{bat_key}:{tar_key}",
            )
        ]
        for tar_key, info in tariffs.items()
    ]
    rows.append(
        [InlineKeyboardButton(text="⬅️ Назад к выбору АКБ", callback_data="back:bat")]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def custom_note_kb(bat_key: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="⏭ Пропустить и указать телефон", callback_data="custom:skip")],
            [InlineKeyboardButton(text="⬅️ Назад к выбору тарифа", callback_data=f"bat:{bat_key}")],
        ]
    )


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
    return (
        f"⚡ <b>Выкуп электровелосипеда {BIKE_MODEL}</b>\n\n"
        "Оформите заявку за 30 секунд — выберите емкость аккумулятора:"
    )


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
    if bat_key not in BATTERIES or bat_key not in TARIFFS_BY_BATTERY:
        await callback.answer("Неизвестный вариант АКБ", show_alert=True)
        return

    bat_label = BATTERIES[bat_key]
    await state.update_data(
        battery_key=bat_key,
        battery_label=bat_label,
        custom_note="",
    )
    await state.set_state(BuyoutForm.choosing_tariff)

    await callback.message.edit_text(
        f"🚲 Модель: <b>{BIKE_MODEL} (выкуп)</b>\n"
        f"🔋 Аккумулятор: <b>{bat_label}</b>\n"
        f"{BILLING_NOTE}\n\n"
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
    if bat_key not in TARIFFS_BY_BATTERY or tar_key not in TARIFFS_BY_BATTERY[bat_key]:
        await callback.answer("Неизвестный тариф", show_alert=True)
        return

    bat_label = BATTERIES[bat_key]
    tariff = TARIFFS_BY_BATTERY[bat_key][tar_key]

    await state.update_data(
        battery_key=bat_key,
        battery_label=bat_label,
        tariff_key=tar_key,
        tariff_title=tariff["title"],
        is_custom=tariff["is_custom"],
        custom_note="",
    )

    if tariff["is_custom"]:
        await state.set_state(BuyoutForm.entering_custom_note)
        await callback.message.edit_text(
            f"🚲 Модель: <b>{BIKE_MODEL} (выкуп)</b>\n"
            f"🔋 Аккумулятор: <b>{bat_label}</b>\n"
            f"🤝 Тариф: <b>{tariff['title']}</b>\n"
            f"{BILLING_NOTE}\n\n"
            "Напишите в чат ваши пожелания по условиям (например, удобный платеж или срок), "
            "либо нажмите кнопку «Пропустить»:",
            reply_markup=custom_note_kb(bat_key),
        )
        await callback.answer()
        return

    await state.set_state(BuyoutForm.entering_phone)
    await callback.message.edit_text(
        f"🚲 Модель: <b>{BIKE_MODEL} (выкуп)</b>\n"
        f"🔋 Аккумулятор: <b>{bat_label}</b>\n"
        f"💳 Тариф: <b>{tariff['title']}</b>\n"
        f"{BILLING_NOTE}"
    )
    await callback.message.answer(
        "Остался последний шаг — нажмите кнопку ниже, чтобы отправить номер телефона, "
        "или напишите его вручную в чат:",
        reply_markup=phone_kb(),
    )
    await callback.answer()


@router.callback_query(BuyoutForm.entering_custom_note, F.data == "custom:skip")
async def cb_skip_custom_note(callback: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    bat_label = data.get("battery_label", "—")
    tariff_title = data.get("tariff_title", "Индивидуальное предложение")

    await state.update_data(custom_note="")
    await state.set_state(BuyoutForm.entering_phone)

    await callback.message.edit_text(
        f"🚲 Модель: <b>{BIKE_MODEL} (выкуп)</b>\n"
        f"🔋 Аккумулятор: <b>{bat_label}</b>\n"
        f"🤝 Тариф: <b>{tariff_title}</b>\n"
        f"{BILLING_NOTE}"
    )
    await callback.message.answer(
        "Нажмите кнопку ниже, чтобы отправить номер телефона, или напишите его вручную в чат:",
        reply_markup=phone_kb(),
    )
    await callback.answer()


@router.message(BuyoutForm.entering_custom_note)
async def msg_receive_custom_note(message: Message, state: FSMContext) -> None:
    if not message.text or not message.text.strip():
        await message.answer(
            "Пожалуйста, напишите ваши пожелания текстом или нажмите кнопку «Пропустить» выше."
        )
        return

    note = message.text.strip()[:500]
    await state.update_data(custom_note=note)
    await state.set_state(BuyoutForm.entering_phone)

    await message.answer(
        "Пожелание записали! Остался последний шаг — нажмите кнопку ниже, "
        "чтобы отправить номер телефона, или напишите его вручную в чат:",
        reply_markup=phone_kb(),
    )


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
    custom_note = str(data.get("custom_note", "")).strip()
    now_str = datetime.now().strftime("%d.%m.%Y %H:%M")

    note_line = (
        f"\n📝 <b>Пожелание:</b> {html.escape(custom_note)}"
        if custom_note
        else ""
    )

    admin_text = (
        f"🔥 <b>Новая заявка на выкуп {BIKE_MODEL}!</b>\n\n"
        f"🚲 <b>Модель:</b> {BIKE_MODEL}\n"
        f"🔋 <b>АКБ:</b> {safe_bat}\n"
        f"💳 <b>Тариф:</b> {safe_tariff}"
        f"{note_line}\n\n"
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
        f"Вы выбрали <b>{BIKE_MODEL}</b> с АКБ <b>{safe_bat}</b> — <b>{safe_tariff}</b>.\n"
        f"{BILLING_NOTE}\n\n"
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
            "Не указан BOT_TOKEN! Задайте переменную окружения BOT_TOKEN на хостинге "
            "(или впишите токен в bot.py)."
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
