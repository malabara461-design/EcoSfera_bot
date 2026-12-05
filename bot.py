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
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError, TelegramRetryAfter
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    BotCommand,
    BotCommandScopeAllPrivateChats,
    BotCommandScopeDefault,
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    MenuButtonCommands,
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

# Интерактивные ответы на частые вопросы (FAQ)
FAQ_ITEMS = {
    "q1": {
        "button": "📄 Документы и требования",
        "title": "📄 Документы и требования",
        "answer": (
            "• Нужен <b>паспорт</b>.\n"
            "• Минимальный возраст — <b>от 18 лет</b>.\n"
            "• Ограничений по гражданству <b>нет</b>."
        ),
    },
    "q2": {
        "button": "💵 Оплата при получении",
        "title": "💵 Оплата при получении",
        "answer": (
            "При получении вы оплачиваете <b>только первую неделю</b>."
        ),
    },
    "q3": {
        "button": "🗓 График и способы оплаты",
        "title": "🗓 График и способы оплаты",
        "answer": (
            "• Оплата происходит <b>раз в 7 дней</b> (расчет идет по календарным неделям).\n"
            "• Способы оплаты: <b>перевод</b> или <b>наличные</b>."
        ),
    },
    "q4": {
        "button": "🔧 Ремонт и обслуживание",
        "title": "🔧 Ремонт и обслуживание",
        "answer": (
            "Электровелосипед выдается <b>абсолютно новым</b>.\n"
            "Все поломки и обслуживание в процессе эксплуатации оплачивает клиент."
        ),
    },
    "q5": {
        "button": "🎒 Что входит в комплект",
        "title": "🎒 Что входит в комплект",
        "answer": (
            "В комплект входят:\n"
            "• <b>Зарядное устройство</b>\n"
            "• <b>Аккумулятор (АКБ)</b>\n"
            "• <b>Багажник</b> (если нужно)"
        ),
    },
    "q6": {
        "button": "⚡ Досрочный выкуп и возврат",
        "title": "⚡ Досрочный выкуп и возврат",
        "answer": (
            "• <b>Досрочный выкуп:</b> закрыть раньше срока можно, скидка обговаривается индивидуально.\n"
            "• <b>Возврат раньше срока:</b> ранее оплаченная сумма идет в счет арендной платы и не возвращается."
        ),
    },
    "q7": {
        "button": "📍 Где и когда забирать",
        "title": "📍 Где и когда забирать",
        "answer": (
            "• <b>Адрес:</b> г. Челябинск, микрорайон Парковый 1.\n"
            "• <b>График работы:</b> круглосуточно (24/7)."
        ),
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


class AdminForm(StatesGroup):
    entering_stock_count = State()


# ==================== ХРАНИЛИЩЕ ЗАЯВОК И СТАТУСА (RAM + ДИСК) ====================
REQUESTS_CACHE: list[dict] = []
REQUESTS_FILE: Path | None = None

BOT_STATE: dict = {
    "in_stock": True,
    "stock_count": None,
    "subscribers": [],
}
STATE_FILE: Path | None = None


def _candidate_storage_paths(filename: str) -> list[Path]:
    base_dir = Path(__file__).resolve().parent
    return [
        base_dir / filename,
        Path.cwd() / filename,
        Path("/tmp") / f"ecosfera_{filename}",
    ]


def _init_json_file(filename: str, default_value):
    loaded = default_value
    for path in _candidate_storage_paths(filename):
        if path.exists():
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(raw, type(default_value)):
                    loaded = raw
                    break
            except Exception as exc:
                logger.warning("Не удалось прочитать %s: %s", path, exc)

    chosen_path = None
    for path in _candidate_storage_paths(filename):
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(
                json.dumps(loaded, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            chosen_path = path
            break
        except Exception as exc:
            logger.warning("Путь %s недоступен для записи: %s", path, exc)

    return loaded, chosen_path


def init_storage() -> None:
    """Находит доступные для записи файлы и загружает заявки, наличие и подписчиков."""
    global REQUESTS_CACHE, REQUESTS_FILE, BOT_STATE, STATE_FILE

    REQUESTS_CACHE, REQUESTS_FILE = _init_json_file("active_requests.json", [])
    raw_state, STATE_FILE = _init_json_file(
        "bot_state.json",
        {"in_stock": True, "stock_count": None, "subscribers": []},
    )

    in_stock = bool(raw_state.get("in_stock", True))
    raw_count = raw_state.get("stock_count", None)
    if isinstance(raw_count, int) and not isinstance(raw_count, bool) and raw_count >= 0:
        stock_count: int | None = raw_count
        in_stock = stock_count > 0
    else:
        stock_count = 0 if not in_stock else None

    subs_set: set[int] = set()
    for uid in raw_state.get("subscribers", []):
        if isinstance(uid, int) and uid > 0 and uid != ADMIN_ID:
            subs_set.add(uid)

    # Подтягиваем всех клиентов, которые уже оставляли заявки ранее
    for req in REQUESTS_CACHE:
        uid = req.get("user_id")
        if isinstance(uid, int) and uid > 0 and uid != ADMIN_ID:
            subs_set.add(uid)

    BOT_STATE = {
        "in_stock": in_stock,
        "stock_count": stock_count,
        "subscribers": sorted(subs_set),
    }
    save_bot_state()

    logger.info(
        "Хранилище готово | заявки: %d (%s) | наличие: %s (кол-во: %s) | подписчиков: %d (%s)",
        len(REQUESTS_CACHE),
        REQUESTS_FILE or "RAM",
        "да" if BOT_STATE["in_stock"] else "нет",
        BOT_STATE["stock_count"],
        len(BOT_STATE["subscribers"]),
        STATE_FILE or "RAM",
    )


def save_requests() -> None:
    if REQUESTS_FILE is None:
        return
    try:
        REQUESTS_FILE.write_text(
            json.dumps(REQUESTS_CACHE, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    except Exception as exc:
        logger.error("Ошибка записи %s: %s", REQUESTS_FILE, exc)


def save_bot_state() -> None:
    if STATE_FILE is None:
        return
    try:
        STATE_FILE.write_text(
            json.dumps(BOT_STATE, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    except Exception as exc:
        logger.error("Ошибка записи %s: %s", STATE_FILE, exc)


def get_stock_count() -> int | None:
    val = BOT_STATE.get("stock_count", None)
    if isinstance(val, int) and not isinstance(val, bool) and val >= 0:
        return val
    return None


def is_in_stock() -> bool:
    count = get_stock_count()
    if count is not None:
        return count > 0
    return bool(BOT_STATE.get("in_stock", True))


def set_stock_count(count: int) -> None:
    safe_count = max(0, int(count))
    BOT_STATE["stock_count"] = safe_count
    BOT_STATE["in_stock"] = safe_count > 0
    save_bot_state()


def set_stock_status(in_stock: bool) -> None:
    flag = bool(in_stock)
    BOT_STATE["in_stock"] = flag
    if not flag:
        BOT_STATE["stock_count"] = 0
    else:
        cur = get_stock_count()
        if cur == 0:
            BOT_STATE["stock_count"] = None
    save_bot_state()


def format_stock_status_admin() -> str:
    count = get_stock_count()
    if not is_in_stock():
        return "🔴 Закончились (0 шт.)"
    if count is not None:
        return f"🟢 В наличии ({count} шт.)"
    return "🟢 В наличии (кол-во не указано)"


def register_subscriber(user_id: int | None) -> None:
    """Сохраняет ID клиента в базу для оповещений о наличии велосипедов."""
    if not isinstance(user_id, int) or user_id <= 0 or user_id == ADMIN_ID:
        return
    subs = BOT_STATE.setdefault("subscribers", [])
    if user_id not in subs:
        subs.append(user_id)
        save_bot_state()


def get_subscribers() -> list[int]:
    return [
        uid for uid in BOT_STATE.get("subscribers", [])
        if isinstance(uid, int) and uid > 0 and uid != ADMIN_ID
    ]


def add_request(entry: dict) -> dict:
    next_id = max((int(x.get("id", 0)) for x in REQUESTS_CACHE), default=0) + 1
    record = dict(entry)
    record["id"] = next_id
    REQUESTS_CACHE.append(record)
    save_requests()
    return record


def get_active_requests(user_id: int) -> list[dict]:
    if user_id == ADMIN_ID:
        return [x for x in REQUESTS_CACHE if x.get("status") == "active"]
    return [
        x for x in REQUESTS_CACHE
        if x.get("status") == "active" and int(x.get("user_id", 0)) == user_id
    ]


def close_request_by_id(req_id: int, requester_id: int) -> dict | None:
    """Закрывает активную заявку и возвращает ее данные (или None, если недоступна)."""
    for item in REQUESTS_CACHE:
        if int(item.get("id", 0)) == req_id and item.get("status") == "active":
            if requester_id == ADMIN_ID or int(item.get("user_id", 0)) == requester_id:
                item["status"] = "closed"
                item["closed_at"] = datetime.now().strftime("%d.%m.%Y %H:%M")
                item["closed_by"] = "admin" if requester_id == ADMIN_ID else "client"
                save_requests()
                return dict(item)
    return None


# ==================== УВЕДОМЛЕНИЯ И РАССЫЛКА ====================
async def notify_client_closed(bot: Bot, item: dict) -> bool:
    """Отправляет клиенту уведомление о том, что администратор закрыл его заявку."""
    target_user_id = item.get("user_id")
    if not isinstance(target_user_id, int) or target_user_id <= 0:
        return False

    req_id = item.get("id", "—")
    model = html.escape(str(item.get("model", BIKE_MODEL)))
    bat = html.escape(str(item.get("battery", "—")))
    tariff = html.escape(str(item.get("tariff", "—")))

    text = (
        f"✅ <b>Ваша заявка №{req_id} закрыта администратором</b>\n\n"
        f"🚲 <b>Модель:</b> {model}\n"
        f"🔋 <b>АКБ:</b> {bat}\n"
        f"💳 <b>Тариф:</b> {tariff}\n\n"
        "Спасибо за обращение! Если захотите оформить новую заявку, нажмите кнопку ниже."
    )

    try:
        await bot.send_message(
            chat_id=target_user_id,
            text=text,
            reply_markup=restart_kb(),
        )
        return True
    except (TelegramForbiddenError, TelegramBadRequest) as exc:
        logger.warning("Не удалось уведомить клиента %s по заявке №%s: %s", target_user_id, req_id, exc)
        return False
    except Exception as exc:
        logger.error("Ошибка уведомления клиента %s по заявке №%s: %s", target_user_id, req_id, exc)
        return False


async def broadcast_stock_status(bot: Bot, in_stock: bool) -> tuple[int, int, int]:
    """Оповещает всех сохраненных клиентов об изменении наличия велосипедов."""
    subscribers = get_subscribers()
    total = len(subscribers)
    delivered = 0
    failed = 0

    if in_stock:
        count = get_stock_count()
        count_line = f"\n📦 <b>Свободно сейчас:</b> {count} шт." if (count is not None and count > 0) else ""
        text = (
            f"🟢 <b>Электровелосипеды {BIKE_MODEL} снова в наличии!</b>{count_line}\n\n"
            "Свободные велосипеды готовы к выдаче. "
            "Нажмите кнопку ниже, чтобы выбрать АКБ и оформить заявку."
        )
        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="⚡ Выбрать АКБ и оформить заявку", callback_data="restart")]
            ]
        )
    else:
        text = (
            f"⛔ <b>Электровелосипеды {BIKE_MODEL} временно закончились</b>\n\n"
            "Все свободные велосипеды сейчас разобраны. "
            "Как только появятся новые — мы сразу сообщим вам в этом чате!"
        )
        kb = None

    for uid in subscribers:
        try:
            await bot.send_message(chat_id=uid, text=text, reply_markup=kb)
            delivered += 1
        except TelegramRetryAfter as exc:
            await asyncio.sleep(exc.retry_after + 0.5)
            try:
                await bot.send_message(chat_id=uid, text=text, reply_markup=kb)
                delivered += 1
            except Exception:
                failed += 1
        except (TelegramForbiddenError, TelegramBadRequest):
            failed += 1
        except Exception as exc:
            logger.warning("Ошибка рассылки пользователю %s: %s", uid, exc)
            failed += 1

        # Защита от лимитов Telegram (~20 сообщений/сек)
        await asyncio.sleep(0.05)

    return delivered, failed, total


# ==================== УДАЛЕНИЕ И РЕДАКТИРОВАНИЕ СООБЩЕНИЙ ====================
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


async def safe_edit_text(
    message: Message,
    text: str,
    reply_markup: InlineKeyboardMarkup | None = None,
) -> Message:
    """Редактирует сообщение; если не удалось (устарело/не изменилось) — отправляет новое."""
    try:
        await message.edit_text(text, reply_markup=reply_markup)
        return message
    except TelegramBadRequest as exc:
        if "message is not modified" in str(exc).lower():
            return message
        return await message.answer(text, reply_markup=reply_markup)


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
def battery_kb(user_id: int) -> InlineKeyboardMarkup:
    is_admin = user_id == ADMIN_ID
    rows: list[list[InlineKeyboardButton]] = []

    if is_in_stock() or is_admin:
        for key, label in BATTERIES.items():
            rows.append([InlineKeyboardButton(text=f"🔋 АКБ {label}", callback_data=f"bat:{key}")])

    rows.append([InlineKeyboardButton(text="📋 Активные заявки", callback_data="active_list")])
    rows.append([InlineKeyboardButton(text="❓ Частые вопросы", callback_data="faq:menu")])

    if is_admin:
        count = get_stock_count()
        count_btn_label = (
            f"🔢 Количество в наличии: {count} шт."
            if count is not None
            else "🔢 Указать количество в наличии"
        )
        rows.append([InlineKeyboardButton(text=count_btn_label, callback_data="stock:count_menu")])
        rows.append([
            InlineKeyboardButton(text="🔴 Закончились", callback_data="stock:out"),
            InlineKeyboardButton(text="🟢 Появились", callback_data="stock:in"),
        ])

    return InlineKeyboardMarkup(inline_keyboard=rows)


def faq_menu_text() -> str:
    return (
        "❓ <b>Частые вопросы</b>\n\n"
        "Выберите интересующий вопрос, чтобы посмотреть ответ:"
    )


def faq_menu_kb() -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text=item["button"], callback_data=f"faq:{key}")]
        for key, item in FAQ_ITEMS.items()
    ]
    rows.append([InlineKeyboardButton(text="⬅️ В главное меню", callback_data="back:bat")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def faq_answer_kb() -> InlineKeyboardMarkup:
    main_btn_label = "⚡ Перейти к выбору АКБ" if is_in_stock() else "⬅️ В главное меню"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="⬅️ К списку вопросов", callback_data="faq:menu")],
            [InlineKeyboardButton(text=main_btn_label, callback_data="back:bat")],
        ]
    )


def stock_count_menu_text() -> str:
    return (
        f"🔢 <b>Количество велосипедов {BIKE_MODEL} в наличии</b>\n\n"
        f"📦 Текущий статус: <b>{format_stock_status_admin()}</b>\n\n"
        "Используйте кнопки ниже или просто <b>напишите нужное число</b> в чат "
        "(например, <code>5</code> или <code>0</code>, если закончились)."
    )


def stock_count_kb() -> InlineKeyboardMarkup:
    notify_action = "in" if is_in_stock() else "out"
    notify_label = (
        "📢 Оповестить клиентов (в наличии)"
        if is_in_stock()
        else "📢 Оповестить клиентов (закончились)"
    )
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="➖ 1", callback_data="stock_adj:-1"),
                InlineKeyboardButton(text="➕ 1", callback_data="stock_adj:+1"),
                InlineKeyboardButton(text="0️⃣ Ноль", callback_data="stock_adj:0"),
            ],
            [InlineKeyboardButton(text=notify_label, callback_data=f"stock:{notify_action}")],
            [InlineKeyboardButton(text="⬅️ В главное меню", callback_data="back:bat")],
        ]
    )


def stock_confirm_kb(action: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="✅ Да, оповестить всех клиентов", callback_data=f"stock_confirm:{action}")],
            [InlineKeyboardButton(text="⬅️ Отмена", callback_data="back:bat")],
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
            [InlineKeyboardButton(text="❓ Частые вопросы", callback_data="faq:menu")],
            [InlineKeyboardButton(text="🔄 В главное меню", callback_data="restart")],
        ]
    )


def admin_card_kb(req_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=f"✅ Закрыть заявку №{req_id}", callback_data=f"close_card:{req_id}")]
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


def welcome_text(user_id: int) -> str:
    is_admin = user_id == ADMIN_ID
    count = get_stock_count()

    if is_in_stock():
        stock_line = f"\n📦 В наличии сейчас: <b>{count} шт.</b>" if (count is not None and count > 0) else ""
        base = (
            f"⚡ <b>Выкуп электровелосипеда {BIKE_MODEL}</b>{stock_line}\n\n"
            "Оформите заявку за 30 секунд — выберите емкость аккумулятора:"
        )
    else:
        base = (
            f"⛔ <b>Электровелосипеды {BIKE_MODEL} временно закончились</b>\n\n"
            "Сейчас все свободные велосипеды разобраны.\n"
            "Как только появятся новые — бот сразу пришлет вам уведомление в этот чат!"
        )

    if is_admin:
        subs_count = len(get_subscribers())
        base += (
            f"\n\n⚙️ <i>Админ-панель:</i>\n"
            f"📦 Статус: <b>{format_stock_status_admin()}</b>\n"
            f"👥 Клиентов в базе оповещений: <b>{subs_count}</b>"
        )
    return base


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
    user_id = message.from_user.id
    register_subscriber(user_id)
    chat_id = message.chat.id
    await cleanup_tracked(bot, chat_id, state)
    await safe_delete(bot, chat_id, message.message_id)
    await state.clear()
    await state.set_state(BuyoutForm.choosing_battery)
    sent = await message.answer(welcome_text(user_id), reply_markup=battery_kb(user_id))
    await track_message(state, sent.message_id)


@router.message(Command("active"))
async def cmd_active(message: Message, state: FSMContext, bot: Bot) -> None:
    user_id = message.from_user.id
    register_subscriber(user_id)
    chat_id = message.chat.id
    await cleanup_tracked(bot, chat_id, state)
    await safe_delete(bot, chat_id, message.message_id)
    await state.clear()
    text, kb = format_active_list(user_id)
    sent = await message.answer(text, reply_markup=kb)
    await track_message(state, sent.message_id)


@router.message(Command("faq"))
async def cmd_faq(message: Message, state: FSMContext, bot: Bot) -> None:
    user_id = message.from_user.id
    register_subscriber(user_id)
    chat_id = message.chat.id
    await cleanup_tracked(bot, chat_id, state)
    await safe_delete(bot, chat_id, message.message_id)
    await state.clear()
    await state.set_state(BuyoutForm.choosing_battery)
    sent = await message.answer(faq_menu_text(), reply_markup=faq_menu_kb())
    await track_message(state, sent.message_id)


@router.callback_query(F.data == "faq:menu")
async def cb_faq_menu(callback: CallbackQuery, state: FSMContext) -> None:
    register_subscriber(callback.from_user.id)
    await state.set_state(BuyoutForm.choosing_battery)
    msg = await safe_edit_text(callback.message, faq_menu_text(), reply_markup=faq_menu_kb())
    await track_message(state, msg.message_id)
    await callback.answer()


@router.callback_query(F.data.startswith("faq:"))
async def cb_faq_item(callback: CallbackQuery, state: FSMContext) -> None:
    register_subscriber(callback.from_user.id)
    key = callback.data.split(":", 1)[1]
    item = FAQ_ITEMS.get(key)
    if not item:
        await callback.answer("Вопрос не найден", show_alert=True)
        return

    await state.set_state(BuyoutForm.choosing_battery)
    text = f"<b>{item['title']}</b>\n\n{item['answer']}"
    msg = await safe_edit_text(callback.message, text, reply_markup=faq_answer_kb())
    await track_message(state, msg.message_id)
    await callback.answer()


@router.callback_query(F.data == "stock:count_menu")
async def cb_stock_count_menu(callback: CallbackQuery, state: FSMContext) -> None:
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("Недостаточно прав", show_alert=True)
        return

    await state.set_state(AdminForm.entering_stock_count)
    msg = await safe_edit_text(
        callback.message,
        stock_count_menu_text(),
        reply_markup=stock_count_kb(),
    )
    await track_message(state, msg.message_id)
    await callback.answer()


@router.callback_query(F.data.startswith("stock_adj:"))
async def cb_stock_adjust(callback: CallbackQuery, state: FSMContext) -> None:
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("Недостаточно прав", show_alert=True)
        return

    delta = callback.data.split(":", 1)[1]
    current = get_stock_count()

    if delta == "0":
        new_count = 0
    elif delta == "+1":
        new_count = (current if current is not None else 0) + 1
    elif delta == "-1":
        new_count = max(0, (current if current is not None else 1) - 1)
    else:
        await callback.answer("Неизвестная команда", show_alert=True)
        return

    set_stock_count(new_count)
    await state.set_state(AdminForm.entering_stock_count)
    msg = await safe_edit_text(
        callback.message,
        stock_count_menu_text(),
        reply_markup=stock_count_kb(),
    )
    await track_message(state, msg.message_id)
    await callback.answer(f"В наличии: {new_count} шт.")


@router.callback_query(F.data.startswith("stock:"))
async def cb_stock_prompt(callback: CallbackQuery, state: FSMContext) -> None:
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("Недостаточно прав", show_alert=True)
        return

    action = callback.data.split(":", 1)[1]
    if action not in ("in", "out"):
        await callback.answer("Неизвестное действие", show_alert=True)
        return

    await state.set_state(BuyoutForm.choosing_battery)
    subs_count = len(get_subscribers())
    count = get_stock_count()

    if action == "out":
        target_text = "🔴 <b>Велосипеды закончились (0 шт.)</b>"
        already_note = (
            "\n<i>(Сейчас уже стоит статус «Закончились» — уведомление уйдет повторно.)</i>"
            if not is_in_stock()
            else ""
        )
    else:
        count_suffix = f" ({count} шт.)" if (count is not None and count > 0) else ""
        target_text = f"🟢 <b>Велосипеды появились{count_suffix}</b>"
        already_note = (
            "\n<i>(Сейчас уже стоит статус «В наличии» — уведомление уйдет повторно.)</i>"
            if is_in_stock()
            else ""
        )

    msg = await safe_edit_text(
        callback.message,
        f"📢 <b>Подтверждение оповещения</b>\n\n"
        f"Действие: {target_text}\n"
        f"Получателей в базе: <b>{subs_count}</b>{already_note}\n\n"
        "Переключить статус и отправить уведомление всем клиентам?",
        reply_markup=stock_confirm_kb(action),
    )
    await track_message(state, msg.message_id)
    await callback.answer()


@router.callback_query(F.data.startswith("stock_confirm:"))
async def cb_stock_confirm(callback: CallbackQuery, state: FSMContext, bot: Bot) -> None:
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("Недостаточно прав", show_alert=True)
        return

    action = callback.data.split(":", 1)[1]
    if action not in ("in", "out"):
        await callback.answer("Неизвестное действие", show_alert=True)
        return

    new_in_stock = action == "in"
    set_stock_status(new_in_stock)

    await callback.answer("Отправляю уведомления клиентам...")
    msg = await safe_edit_text(
        callback.message,
        "⏳ <b>Отправляю оповещение клиентам...</b>",
        reply_markup=None,
    )

    delivered, failed, total = await broadcast_stock_status(bot, new_in_stock)

    report_text = (
        f"✅ <b>Статус обновлен: {format_stock_status_admin()}</b>\n\n"
        f"👥 Всего клиентов в базе: <b>{total}</b>\n"
        f"📩 Доставлено: <b>{delivered}</b>\n"
        f"⚠️ Не доставлено (бот заблокирован): <b>{failed}</b>"
    )
    msg = await safe_edit_text(
        msg,
        report_text,
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="⬅️ В главное меню", callback_data="back:bat")]
            ]
        ),
    )
    await track_message(state, msg.message_id)


@router.callback_query(F.data == "active_list")
async def cb_active_list(callback: CallbackQuery, state: FSMContext) -> None:
    register_subscriber(callback.from_user.id)
    await state.set_state(BuyoutForm.choosing_battery)
    text, kb = format_active_list(callback.from_user.id)
    msg = await safe_edit_text(callback.message, text, reply_markup=kb)
    await track_message(state, msg.message_id)
    await callback.answer()


@router.callback_query(F.data.startswith("close_req:"))
async def cb_close_request(callback: CallbackQuery, state: FSMContext, bot: Bot) -> None:
    register_subscriber(callback.from_user.id)
    raw_id = callback.data.split(":", 1)[1]
    if not raw_id.isdigit():
        await callback.answer("Некорректный номер заявки", show_alert=True)
        return

    req_id = int(raw_id)
    is_admin = callback.from_user.id == ADMIN_ID
    closed_item = close_request_by_id(req_id, callback.from_user.id)

    if not closed_item:
        await callback.answer("Заявка уже закрыта или недоступна", show_alert=True)
    elif is_admin:
        notified = await notify_client_closed(bot, closed_item)
        if notified:
            await callback.answer(f"Заявка №{req_id} закрыта, клиент уведомлен")
        else:
            await callback.answer(f"Заявка №{req_id} закрыта (не удалось отправить уведомление клиенту)", show_alert=True)
    else:
        await callback.answer(f"Заявка №{req_id} отменена")
        try:
            await bot.send_message(
                chat_id=ADMIN_ID,
                text=(
                    f"ℹ️ <b>Клиент отменил заявку №{req_id}</b>\n"
                    f"🔋 АКБ: {html.escape(str(closed_item.get('battery', '—')))} | "
                    f"📞 <code>{html.escape(str(closed_item.get('phone', '—')))}</code>"
                ),
            )
        except Exception as exc:
            logger.warning("Не удалось уведомить админа об отмене №%s: %s", req_id, exc)

    text, kb = format_active_list(callback.from_user.id)
    msg = await safe_edit_text(callback.message, text, reply_markup=kb)
    await track_message(state, msg.message_id)


@router.callback_query(F.data.startswith("close_card:"))
async def cb_close_request_from_card(callback: CallbackQuery, bot: Bot) -> None:
    """Закрытие заявки напрямую из карточки уведомления администратору."""
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("Недостаточно прав", show_alert=True)
        return

    raw_id = callback.data.split(":", 1)[1]
    if not raw_id.isdigit():
        await callback.answer("Некорректный номер заявки", show_alert=True)
        return

    req_id = int(raw_id)
    closed_item = close_request_by_id(req_id, callback.from_user.id)

    if not closed_item:
        await callback.answer("Заявка уже закрыта", show_alert=True)
        try:
            await callback.message.edit_reply_markup(reply_markup=None)
        except TelegramBadRequest:
            pass
        return

    notified = await notify_client_closed(bot, closed_item)
    status_line = (
        "\n\n✅ <b>Статус: закрыта (клиент уведомлен)</b>"
        if notified
        else "\n\n✅ <b>Статус: закрыта (уведомление клиенту не доставлено)</b>"
    )
    current_html = callback.message.html_text or ""
    try:
        await callback.message.edit_text(current_html + status_line, reply_markup=None)
    except TelegramBadRequest:
        pass

    if notified:
        await callback.answer(f"Заявка №{req_id} закрыта, клиент уведомлен")
    else:
        await callback.answer(f"Заявка №{req_id} закрыта (клиент не получил уведомление)", show_alert=True)


@router.callback_query(F.data == "restart")
async def cb_restart(callback: CallbackQuery, state: FSMContext, bot: Bot) -> None:
    user_id = callback.from_user.id
    register_subscriber(user_id)
    chat_id = callback.message.chat.id
    await cleanup_tracked(bot, chat_id, state)
    await safe_delete(bot, chat_id, callback.message.message_id)
    await state.clear()
    await state.set_state(BuyoutForm.choosing_battery)
    sent = await callback.message.answer(welcome_text(user_id), reply_markup=battery_kb(user_id))
    await track_message(state, sent.message_id)
    await callback.answer()


@router.callback_query(F.data == "back:bat")
async def cb_back_battery(callback: CallbackQuery, state: FSMContext) -> None:
    user_id = callback.from_user.id
    register_subscriber(user_id)
    await state.set_state(BuyoutForm.choosing_battery)
    msg = await safe_edit_text(callback.message, welcome_text(user_id), reply_markup=battery_kb(user_id))
    await track_message(state, msg.message_id)
    await callback.answer()


@router.callback_query(F.data.startswith("bat:"))
async def cb_select_battery(callback: CallbackQuery, state: FSMContext) -> None:
    user_id = callback.from_user.id
    register_subscriber(user_id)

    if not is_in_stock() and user_id != ADMIN_ID:
        await callback.answer("Сейчас все велосипеды разобраны. Мы сообщим, когда они появятся!", show_alert=True)
        msg = await safe_edit_text(callback.message, welcome_text(user_id), reply_markup=battery_kb(user_id))
        await track_message(state, msg.message_id)
        return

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

    msg = await safe_edit_text(
        callback.message,
        f"🚲 Модель: <b>{BIKE_MODEL} (выкуп)</b>\n"
        f"🔋 Аккумулятор: <b>{bat_label}</b>\n"
        f"{BILLING_NOTE}\n\n"
        "Выберите удобный тариф выкупа:",
        reply_markup=tariff_kb(bat_key),
    )
    await track_message(state, msg.message_id)
    await callback.answer()


@router.callback_query(F.data.startswith("tar:"))
async def cb_select_tariff(callback: CallbackQuery, state: FSMContext) -> None:
    user_id = callback.from_user.id
    register_subscriber(user_id)

    if not is_in_stock() and user_id != ADMIN_ID:
        await callback.answer("Сейчас все велосипеды разобраны. Мы сообщим, когда они появятся!", show_alert=True)
        msg = await safe_edit_text(callback.message, welcome_text(user_id), reply_markup=battery_kb(user_id))
        await track_message(state, msg.message_id)
        return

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
        msg = await safe_edit_text(
            callback.message,
            f"🚲 Модель: <b>{BIKE_MODEL} (выкуп)</b>\n"
            f"🔋 Аккумулятор: <b>{bat_label}</b>\n"
            f"🤝 Тариф: <b>{tariff['title']}</b>\n"
            f"{BILLING_NOTE}\n\n"
            "Напишите в чат ваши пожелания по условиям (например, удобный платеж или срок), "
            "либо нажмите кнопку «Пропустить»:",
            reply_markup=custom_note_kb(bat_key),
        )
        await track_message(state, msg.message_id)
        await callback.answer()
        return

    await state.set_state(BuyoutForm.entering_phone)
    msg = await safe_edit_text(
        callback.message,
        f"🚲 Модель: <b>{BIKE_MODEL} (выкуп)</b>\n"
        f"🔋 Аккумулятор: <b>{bat_label}</b>\n"
        f"💳 Тариф: <b>{tariff['title']}</b>\n"
        f"{BILLING_NOTE}",
    )
    prompt_msg = await callback.message.answer(
        "Остался последний шаг — нажмите кнопку ниже, чтобы отправить номер телефона, "
        "или напишите его вручную в чат:",
        reply_markup=phone_kb(),
    )
    await track_message(state, msg.message_id, prompt_msg.message_id)
    await callback.answer()


@router.callback_query(BuyoutForm.entering_custom_note, F.data == "custom:skip")
async def cb_skip_custom_note(callback: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    bat_label = data.get("battery_label", "—")
    tariff_title = data.get("tariff_title", "Индивидуальное предложение")

    await state.update_data(custom_note="")
    await state.set_state(BuyoutForm.entering_phone)

    msg = await safe_edit_text(
        callback.message,
        f"🚲 Модель: <b>{BIKE_MODEL} (выкуп)</b>\n"
        f"🔋 Аккумулятор: <b>{bat_label}</b>\n"
        f"🤝 Тариф: <b>{tariff_title}</b>\n"
        f"{BILLING_NOTE}",
    )
    prompt_msg = await callback.message.answer(
        "Нажмите кнопку ниже, чтобы отправить номер телефона, или напишите его вручную в чат:",
        reply_markup=phone_kb(),
    )
    await track_message(state, msg.message_id, prompt_msg.message_id)
    await callback.answer()


@router.message(F.text == "❌ Отмена")
async def msg_cancel(message: Message, state: FSMContext, bot: Bot) -> None:
    user_id = message.from_user.id
    register_subscriber(user_id)
    chat_id = message.chat.id
    await cleanup_tracked(bot, chat_id, state)
    await safe_delete(bot, chat_id, message.message_id)
    await state.clear()
    await state.set_state(BuyoutForm.choosing_battery)
    cancel_notice = await message.answer("Заявка отменена.", reply_markup=ReplyKeyboardRemove())
    await safe_delete(bot, chat_id, cancel_notice.message_id)
    sent = await message.answer(welcome_text(user_id), reply_markup=battery_kb(user_id))
    await track_message(state, sent.message_id)


@router.message(AdminForm.entering_stock_count)
async def msg_receive_stock_count(message: Message, state: FSMContext, bot: Bot) -> None:
    if message.from_user.id != ADMIN_ID:
        await state.clear()
        return

    chat_id = message.chat.id
    raw = (message.text or "").strip()
    await safe_delete(bot, chat_id, message.message_id)

    if not raw.isdigit() or int(raw) > 9999:
        warn = await message.answer(
            "Пожалуйста, введите целое число от 0 до 9999 (например, <code>5</code> или <code>0</code>)."
        )
        await track_message(state, warn.message_id)
        return

    new_count = int(raw)
    set_stock_count(new_count)

    await cleanup_tracked(bot, chat_id, state)
    await state.set_state(AdminForm.entering_stock_count)
    sent = await message.answer(
        stock_count_menu_text(),
        reply_markup=stock_count_kb(),
    )
    await track_message(state, sent.message_id)


@router.message(BuyoutForm.entering_custom_note)
async def msg_receive_custom_note(message: Message, state: FSMContext, bot: Bot) -> None:
    register_subscriber(message.from_user.id)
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


@router.message(BuyoutForm.entering_phone)
async def msg_receive_phone(message: Message, state: FSMContext, bot: Bot) -> None:
    user = message.from_user
    register_subscriber(user.id)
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
        await bot.send_message(
            chat_id=ADMIN_ID,
            text=admin_text,
            reply_markup=admin_card_kb(req_id),
        )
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
    commands = [
        BotCommand(command="start", description="Выбрать АКБ и оформить выкуп"),
        BotCommand(command="active", description="Активные заявки"),
        BotCommand(command="faq", description="Частые вопросы"),
    ]
    try:
        await bot.set_my_commands(commands, scope=BotCommandScopeDefault())
        await bot.set_my_commands(commands, scope=BotCommandScopeAllPrivateChats())
        await bot.set_chat_menu_button(menu_button=MenuButtonCommands())
        logger.info("Команды синего меню успешно установлены.")
    except Exception as exc:
        logger.warning("Не удалось установить команды меню: %s", exc)


async def main() -> None:
    if not BOT_TOKEN or BOT_TOKEN == "ВСТАВЬТЕ_СЮДА_НОВЫЙ_ТОКЕН":
        raise RuntimeError(
            "Не указан BOT_TOKEN! Задайте переменную окружения BOT_TOKEN на хостинге "
            "(или впишите токен в bot.py)."
        )

    init_storage()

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
