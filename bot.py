import asyncio
import html
import json
import logging
import os
from datetime import datetime
from pathlib import Path

from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    BotCommand,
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

# Файл для хранения активных заявок (на постоянном диске контейнера)
REQUESTS_FILE = Path("active_requests.json")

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


# ==================== ХРАНИЛИЩЕ ЗАЯВОК ====================
def load_requests() -> list[dict]:
    if not REQUESTS_FILE.exists():
        return []
    try:
        data = json.loads(REQUESTS_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception as exc:
        logger.error("Ошибка чтения %s: %s", REQUESTS_FILE, exc)
        return []


def save_requests(items: list[dict]) -> None:
    try:
        REQUESTS_FILE.write_text(
            json.dumps(items, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    except Exception as exc:
        logger.error("Ошибка записи %s: %s", REQUESTS_FILE, exc)


def add_request(entry: dict) -> dict:
    items = load_requests()
    next_id = max((int(x.get("id", 0)) for x in items), default=0) + 1
    entry["id"] = next_id
    items.append(entry)
    save_requests(items)
    return entry


def get_active_requests(user_id: int) -> list[dict]:
    items = load_requests()
    if user_id == ADMIN_ID:
        return [x for x in items if x.get("status") == "active"]
    return [
        x for x in items
        if x.get("status") == "active" and int(x.get("user_id", 0)) == user_id
    ]


def close_request_by_id(req_id: int, requester_id: int) -> bool:
    items = load_requests()
    changed = False
    for item in items:
        if int(item.get("id", 0)) == req_id and item.get("status") == "active":
            if requester_id == ADMIN_ID or int(item.get("user_id", 0)) == requester_id:
                item["status"] = "closed"
                item["closed_at"] = datetime.now().strftime("%d.%m.%Y %H:%M")
                changed = True
                break
    if changed:
        save_requests(items)
    return changed


# ==================== УДАЛЕНИЕ СООБЩЕНИЙ ====================
async def safe_delete(bot: Bot, chat_id: int, message_id: int | None) -> None:
    """Безопасно удаляет сообщение (игнорирует ошибки, если старше 48 часов или уже удалено)."""
    if not message_id:
        return
    try:
        await bot.delete_message(chat_id=chat_id, message_id=message_id)
    except TelegramBadRequest:
        pass
    except Exception as exc:
        logger.debug("Не удалось удалить сообщение %s: %s", message_id, exc)


async def cleanup_tracked(bot: Bot, chat_id: int, state: FSMContext) -> None:
    """Удаляет все запомненные ранее сообщения текущей сессии."""
    data = await state.get_data()
    msg_ids = data.get("cleanup_ids", [])
    seen = set()
    for mid in msg_ids:
        if isinstance(mid, int) and mid not in seen:
            seen.add(mid)
            await safe_delete(bot, chat_id, mid)
    await state.update_data(cleanup_ids=[])


async def track_message(state: FSMContext, *message_ids: int | None) -> None:
    """Добавляет ID сообщений в список на автоудаление."""
    data = await state.get_data()
    msg_ids = list(data.get("cleanup_ids", []))
    for mid in message_ids:
        if isinstance(mid, int) and mid not in msg_ids:
            msg_ids.append(mid)
    await state.update_data(cleanup_ids=msg_ids)


# ==================== КЛАВИАТУРЫ ====================
def battery_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=f"🔋 АКБ {label}", callback_data=f"bat:{key}")]
            for key, label in BATTERIES.items()
        ]
        + [
            [InlineKeyboardButton(text="📋 Активные заявки", callback_data="active_list")]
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
            [InlineKeyboardButton(text="📋 Активные заявки", callback_data="active_list")],
            [InlineKeyboardButton(text="🔄 Оформить еще одну заявку", callback_data="restart")],
        ]
    )


def active_requests_kb(items: list[dict], is_admin: bool) -> InlineKeyboardMarkup:
    rows = []
    for item in items[-10:]:
        req_id = item.get("id")
        if is_admin:
            btn_text = f"✅ Закрыть №{req_id} ({item.get('battery', '')} / {item.get('phone', '')})"
        else:
            btn_text = f"❌ Отменить заявку №{req_id}"
        rows.append([InlineKeyboardButton(text=btn_text, callback_data=f"close_req:{req_id}")])
    rows.append([InlineKeyboardButton(text="⬅️ В главное меню", callback_data="restart")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def welcome_text() -> str:
    return (
        f"⚡ <b>Выкуп электровелосипеда {BIKE_MODEL}</b>\n\n"
        "Оформите заявку за 30 секунд — выберите емкость аккумулятора:"
    )


def format_active_list(user_id: int) -> tuple[str, InlineKeyboardMarkup]:
    is_admin = user_id == ADMIN_ID
    items = get_active_requests(user_id)
    if not items:
        text = (
            "📋 <b>Активные заявки</b>\n\n"
            "Сейчас активных заявок нет."
        )
        return text, active_requests_kb([], is_admin)

    header = (
        f"📋 <b>Активные заявки клиентов ({len(items)}):</b>\n\n"
        if is_admin
        else f"📋 <b>Ваши активные заявки ({len(items)}):</b>\n\n"
    )
    blocks = []
    for item in items[-10:]:
        req_id = item.get("id")
        bat = html.escape(str(item.get("battery", "—")))
        tariff = html.escape(str(item.get("tariff", "—")))
        created = html.escape(str(item.get("created_at", "—")))
        note = str(item.get("custom_note", "")).strip()
        note_str = f"\n   📝 Пожелание: {html.escape(note)}" if note else ""

        if is_admin:
            name = html.escape(str(item.get("user_name", "Без имени")))
            username = html.escape(str(item.get("username", "без username")))
            phone = html.escape(str(item.get("phone", "—")))
            uid = item.get("user_id")
            blocks.append(
                f"🔹 <b>Заявка №{req_id}</b> ({created})\n"
                f"   🚲 {BIKE_MODEL} | 🔋 {bat}\n"
                f"   💳 {tariff}{note_str}\n"
                f"   📞 <code>{phone}</code> — <a href=\"tg://user?id={uid}\">{name}</a> ({username})"
            )
        else:
            phone = html.escape(str(item.get("phone", "—")))
            blocks.append(
                f"🔹 <b>Заявка №{req_id}</b> от {created}\n"
                f"   🚲 {BIKE_MODEL} | 🔋 {bat}\n"
                f"   💳 {tariff}{note_str}\n"
                f"   📞 Телефон: <code>{phone}</code>\n"
                f"   ⏳ Статус: <i>в обработке</i>"
            )

    return header + "\n\n".join(blocks), active_requests_kb(items, is_admin)


# ==================== ОБРАБОТЧИКИ ====================
@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext, bot: Bot) -> None:
    chat_id = message.chat.id
    await cleanup_tracked(bot, chat_id, state)
    await safe_delete(bot, chat_id, message.message_id)
    await state.clear()
    await state.set_state(BuyoutForm.choosing_battery)
    sent = await message.answer(welcome_text(), reply_markup=battery_kb())
    await track_message(state, sent.message_id)


@router.message(Command("active"))
async def cmd_active(message: Message, state: FSMContext, bot: Bot) -> None:
    chat_id = message.chat.id
    await cleanup_tracked(bot, chat_id, state)
    await safe_delete(bot, chat_id, message.message_id)
    await state.clear()
    text, kb = format_active_list(message.from_user.id)
    sent = await message.answer(text, reply_markup=kb)
    await track_message(state, sent.message_id)


@router.callback_query(F.data == "active_list")
async def cb_active_list(callback: CallbackQuery, state: FSMContext) -> None:
    text, kb = format_active_list(callback.from_user.id)
    await callback.message.edit_text(text, reply_markup=kb)
    await track_message(state, callback.message.message_id)
    await callback.answer()


@router.callback_query(F.data.startswith("close_req:"))
async def cb_close_request(callback: CallbackQuery, state: FSMContext) -> None:
    raw_id = callback.data.split(":", 1)[1]
    if not raw_id.isdigit():
        await callback.answer("Некорректный номер заявки", show_alert=True)
        return

    req_id = int(raw_id)
    ok = close_request_by_id(req_id, callback.from_user.id)
    if ok:
        await callback.answer(f"Заявка №{req_id} закрыта")
    else:
        await callback.answer("Заявка уже закрыта или недоступна", show_alert=True)

    text, kb = format_active_list(callback.from_user.id)
    await callback.message.edit_text(text, reply_markup=kb)
    await track_message(state, callback.message.message_id)


@router.callback_query(F.data == "restart")
async def cb_restart(callback: CallbackQuery, state: FSMContext, bot: Bot) -> None:
    chat_id = callback.message.chat.id
    await cleanup_tracked(bot, chat_id, state)
    await safe_delete(bot, chat_id, callback.message.message_id)
    await state.clear()
    await state.set_state(BuyoutForm.choosing_battery)
    sent = await callback.message.answer(welcome_text(), reply_markup=battery_kb())
    await track_message(state, sent.message_id)
    await callback.answer()


@router.callback_query(F.data == "back:bat")
async def cb_back_battery(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(BuyoutForm.choosing_battery)
    await callback.message.edit_text(welcome_text(), reply_markup=battery_kb())
    await track_message(state, callback.message.message_id)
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
    await track_message(state, callback.message.message_id)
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
        await track_message(state, callback.message.message_id)
        await callback.answer()
        return

    await state.set_state(BuyoutForm.entering_phone)
    await callback.message.edit_text(
        f"🚲 Модель: <b>{BIKE_MODEL} (выкуп)</b>\n"
        f"🔋 Аккумулятор: <b>{bat_label}</b>\n"
        f"💳 Тариф: <b>{tariff['title']}</b>\n"
        f"{BILLING_NOTE}"
    )
    prompt_msg = await callback.message.answer(
        "Остался последний шаг — нажмите кнопку ниже, чтобы отправить номер телефона, "
        "или напишите его вручную в чат:",
        reply_markup=phone_kb(),
    )
    await track_message(state, callback.message.message_id, prompt_msg.message_id)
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
    prompt_msg = await callback.message.answer(
        "Нажмите кнопку ниже, чтобы отправить номер телефона, или напишите его вручную в чат:",
        reply_markup=phone_kb(),
    )
    await track_message(state, callback.message.message_id, prompt_msg.message_id)
    await callback.answer()


@router.message(BuyoutForm.entering_custom_note)
async def msg_receive_custom_note(message: Message, state: FSMContext, bot: Bot) -> None:
    if not message.text or not message.text.strip():
        warn = await message.answer(
            "Пожалуйста, напишите ваши пожелания текстом или нажмите кнопку «Пропустить» выше."
        )
        await track_message(state, message.message_id, warn.message_id)
        return

    note = message.text.strip()[:500]
    await safe_delete(bot, message.chat.id, message.message_id)
    await state.update_data(custom_note=note)
    await state.set_state(BuyoutForm.entering_phone)

    prompt_msg = await message.answer(
        "Пожелание записали! Остался последний шаг — нажмите кнопку ниже, "
        "чтобы отправить номер телефона, или напишите его вручную в чат:",
        reply_markup=phone_kb(),
    )
    await track_message(state, prompt_msg.message_id)


@router.message(F.text == "❌ Отмена")
async def msg_cancel(message: Message, state: FSMContext, bot: Bot) -> None:
    chat_id = message.chat.id
    await cleanup_tracked(bot, chat_id, state)
    await safe_delete(bot, chat_id, message.message_id)
    await state.clear()
    await state.set_state(BuyoutForm.choosing_battery)
    cancel_notice = await message.answer("Заявка отменена.", reply_markup=ReplyKeyboardRemove())
    await safe_delete(bot, chat_id, cancel_notice.message_id)
    sent = await message.answer(welcome_text(), reply_markup=battery_kb())
    await track_message(state, sent.message_id)


@router.message(BuyoutForm.entering_phone)
async def msg_receive_phone(message: Message, state: FSMContext, bot: Bot) -> None:
    chat_id = message.chat.id
    if message.contact and message.contact.phone_number:
        phone = message.contact.phone_number.strip()
        if not phone.startswith("+"):
            phone = "+" + phone
    elif message.text:
        phone = message.text.strip()
        digits = "".join(ch for ch in phone if ch.isdigit())
        if len(digits) < 7:
            warn = await message.answer(
                "Похоже, номер указан не полностью. "
                "Введите корректный номер телефона или нажмите кнопку «📱 Отправить мой номер телефона»."
            )
            await track_message(state, message.message_id, warn.message_id)
            return
    else:
        warn = await message.answer(
            "Пожалуйста, отправьте номер телефона кнопкой ниже или напишите его текстом."
        )
        await track_message(state, message.message_id, warn.message_id)
        return

    data = await state.get_data()
    user = message.from_user

    bat_raw = str(data.get("battery_label", "—"))
    tariff_raw = str(data.get("tariff_title", "—"))
    custom_note = str(data.get("custom_note", "")).strip()
    now_str = datetime.now().strftime("%d.%m.%Y %H:%M")
    username_raw = f"@{user.username}" if user.username else "без username"

    saved_req = add_request(
        {
            "user_id": user.id,
            "user_name": user.full_name or "Без имени",
            "username": username_raw,
            "model": BIKE_MODEL,
            "battery": bat_raw,
            "tariff": tariff_raw,
            "custom_note": custom_note,
            "phone": phone,
            "status": "active",
            "created_at": now_str,
        }
    )
    req_id = saved_req["id"]

    safe_name = html.escape(user.full_name or "Без имени")
    safe_username = html.escape(username_raw)
    safe_phone = html.escape(phone)
    safe_bat = html.escape(bat_raw)
    safe_tariff = html.escape(tariff_raw)

    note_line = (
        f"\n📝 <b>Пожелание:</b> {html.escape(custom_note)}"
        if custom_note
        else ""
    )

    admin_text = (
        f"🔥 <b>Новая заявка №{req_id} на выкуп {BIKE_MODEL}!</b>\n\n"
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

    # Удаляем все промежуточные сообщения шагов и сообщение клиента с номером
    await cleanup_tracked(bot, chat_id, state)
    await safe_delete(bot, chat_id, message.message_id)
    await state.clear()

    # Убираем обычную клавиатуру (ReplyKeyboard) временным сообщением и сразу удаляем его
    rm_msg = await message.answer("⏳", reply_markup=ReplyKeyboardRemove())
    await safe_delete(bot, chat_id, rm_msg.message_id)

    final_msg = await message.answer(
        f"✅ <b>Заявка №{req_id} принята!</b>\n\n"
        f"Вы выбрали <b>{BIKE_MODEL}</b> с АКБ <b>{safe_bat}</b> — <b>{safe_tariff}</b>.\n"
        f"{BILLING_NOTE}\n\n"
        "Мы скоро свяжемся с вами по указанному номеру.",
        reply_markup=restart_kb(),
    )
    await track_message(state, final_msg.message_id)


async def setup_bot_commands(bot: Bot) -> None:
    """Автоматически регистрирует команды в синей кнопке Меню Telegram."""
    try:
        await bot.set_my_commands(
            [
                BotCommand(command="start", description="Выбрать АКБ и оформить выкуп"),
                BotCommand(command="active", description="Активные заявки"),
            ]
        )
    except Exception as exc:
        logger.warning("Не удалось установить команды меню: %s", exc)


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

    await setup_bot_commands(bot)
    logger.info("Бот выкупа %s запускается (ADMIN_ID=%s)...", BIKE_MODEL, ADMIN_ID)
    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
