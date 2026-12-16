import asyncio
import json
import os
import random
from datetime import datetime, timedelta
from urllib.parse import quote

from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    Message, CallbackQuery,
    ReplyKeyboardMarkup, KeyboardButton,
    InlineKeyboardMarkup, InlineKeyboardButton,
    LinkPreviewOptions,
    LabeledPrice,
)

# ================== НАСТРОЙКИ ==================
BOT_TOKEN = "9228819254:AAE3O-WAafYmWvZW6eoGVFSBoNJUy4-NOCw"
ADMIN_ID = 1624303064

PRICE_BOT = 100
PRICE_GAME = 150
PRICE_HOST = 50

STARS_BOT = 30
STARS_GAME = 50
STARS_HOST = 20

AD_PRICES = {1: 50, 2: 100, 3: 150}
AD_STARS  = {1: 50, 2: 100, 3: 150}

REQUISITES = "2202208902619742"
CHANNEL_URL = "https://t.me/xvavineza"
OWNER_USERNAME = "Xvivane"
HELPER_USERNAME = "Krytovakatya"

COOLDOWN_MINUTES = 30
DATA_FILE = "data.json"
# ==============================================


bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher(storage=MemoryStorage())


# ---------- хранилище ----------
def default_data():
    return {
        "orders": {}, "users": {}, "reviews": {}, "promos": {},
        "next_id": 1, "next_review_id": 1, "next_promo_id": 1,
        "used_codes": [],
        "ads": {},
        "next_ad_id": 1,
    }

def load_data():
    if not os.path.exists(DATA_FILE):
        return default_data()
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        return default_data()
    base = default_data()
    for k, v in base.items():
        if k not in data:
            data[k] = v
    return data

def save_data(d):
    try:
        with open(DATA_FILE, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print("save_data error:", e)

DATA = load_data()
save_data(DATA)


# ---------- генерация уникального кода ----------
def gen_code(kind: str) -> str:
    prefixes = {"bot": "бот", "game": "игр", "host": "хост", "ad": "рек"}
    prefix = prefixes.get(kind, "зак")
    for _ in range(1000):
        num = random.randint(1000, 9999)
        code = f"{prefix}{num}"
        if code not in DATA["used_codes"]:
            DATA["used_codes"].append(code)
            save_data(DATA)
            return code
    return f"{prefix}{random.randint(10000, 99999)}"


def new_order(user_id, kind, price, promo_code=None, discount=0, stars=0, ad_hours=None):
    oid = DATA["next_id"]
    DATA["next_id"] += 1

    if kind == "bot":
        base_price = PRICE_BOT
    elif kind == "game":
        base_price = PRICE_GAME
    elif kind == "host":
        base_price = PRICE_HOST
    elif kind == "ad":
        base_price = AD_PRICES.get(ad_hours, 50)
    else:
        base_price = 0

    DATA["orders"][str(oid)] = {
        "id": oid,
        "user_id": user_id,
        "kind": kind,
        "code": gen_code(kind),
        "price": price,
        "base_price": base_price,
        "promo_code": promo_code,
        "discount": discount,
        "stars": stars,
        "ad_hours": ad_hours,
        "screenshot": None,
        "description": None,
        "token": None,
        "html": None,
        "has_html": None,
        "status": "awaiting_screenshot",
        "created": datetime.now().isoformat(),
        "reject_reason": None,
        "cooldown_until": None,
        "screenshot_sent": False,
    }
    save_data(DATA)
    return oid


def delete_pending_order(oid):
    if oid is None:
        return
    o = DATA["orders"].get(str(oid))
    if not o:
        return
    if o["status"] in (
        "awaiting_screenshot", "awaiting_details", "awaiting_token",
        "awaiting_stars", "awaiting_ad_text", "ad_text_review",
        "awaiting_game_html_choice", "awaiting_html",
    ):
        DATA["orders"].pop(str(oid), None)
        save_data(DATA)


# ---------- клавиатуры (КОМПАКТНЫЕ) ----------
def user_kb(is_adm: bool = False):
    rows = [
        [KeyboardButton(text="🛒 Бот"), KeyboardButton(text="🎮 Игра")],
        [KeyboardButton(text="🖥 Хост"), KeyboardButton(text="📣 Реклама")],
        [KeyboardButton(text="🎟 Промокод"), KeyboardButton(text="Помощь")],
        [KeyboardButton(text="👤 Владелец")],
    ]
    if is_adm:
        rows.append([KeyboardButton(text="⚙️ Админ")])
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True)


def admin_kb():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="Ожидающие"), KeyboardButton(text="Боты")],
            [KeyboardButton(text="Игры"), KeyboardButton(text="Хосты")],
            [KeyboardButton(text="Рекламы"), KeyboardButton(text="Тексты")],
            [KeyboardButton(text="Отзывы"), KeyboardButton(text="Промокоды")],
            [KeyboardButton(text="Рассылка"), KeyboardButton(text="Юзеры")],
            [KeyboardButton(text="Меню")],
        ],
        resize_keyboard=True,
    )


def back_kb():
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="Отмена")]],
        resize_keyboard=True,
    )


def html_choice_kb():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="✅ Да, HTML есть"), KeyboardButton(text="❌ Нет, с нуля")],
            [KeyboardButton(text="Отмена")],
        ],
        resize_keyboard=True,
    )


def review_kb(rid):
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="Принять", callback_data=f"rev_ok:{rid}"),
        InlineKeyboardButton(text="Удалить", callback_data=f"rev_del:{rid}"),
    ]])


def pay_choice_kb(oid):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Карта", callback_data=f"pay_card:{oid}"),
         InlineKeyboardButton(text="Звёзды ⭐", callback_data=f"pay_stars:{oid}")],
        [InlineKeyboardButton(text="Отмена", callback_data=f"pay_cancel:{oid}")],
    ])


# ---------- состояния ----------
class BotOrder(StatesGroup):
    screenshot = State()
    description = State()
    token = State()

class GameOrder(StatesGroup):
    screenshot = State()
    html_choice = State()
    html = State()
    description = State()

class HostOrder(StatesGroup):
    screenshot = State()
    description = State()
    token = State()

class AdOrder(StatesGroup):
    screenshot = State()
    text = State()

class Broadcast(StatesGroup):
    text = State()

class RejectReason(StatesGroup):
    text = State()

class SendReady(StatesGroup):
    content = State()

class Review(StatesGroup):
    text = State()

class PromoInput(StatesGroup):
    code = State()

class PromoCreate(StatesGroup):
    code = State()
    discount = State()
    hours = State()


# ---------- утилиты ----------
def is_admin(uid: int) -> bool:
    return uid == ADMIN_ID

def fmt_dt(iso: str) -> str:
    return datetime.fromisoformat(iso).strftime("%d.%m.%Y %H:%M")

def check_promo(code: str):
    code = (code or "").strip().lower()
    if not code:
        return False, 0, "Пустой код"
    p = DATA["promos"].get(code)
    if not p:
        return False, 0, "Промокод не найден"
    if p.get("expires", "") < datetime.now().isoformat():
        return False, 0, "Срок действия истёк"
    return True, p.get("discount", 0), "OK"


def get_user_promo(user_id: int):
    uid = str(user_id)
    u = DATA["users"].get(uid)
    if not isinstance(u, dict) or not u.get("promo"):
        return None, 0
    ok, disc, _ = check_promo(u["promo"])
    if not ok:
        u.pop("promo", None)
        u.pop("promo_discount", None)
        save_data(DATA)
        return None, 0
    return u["promo"], disc


def format_order(o: dict) -> str:
    kind_map = {"bot": "Бот", "game": "Игра", "host": "Хост", "ad": "Реклама"}
    kind = kind_map.get(o["kind"], o["kind"])
    status_map = {
        "awaiting_screenshot": "Ждёт скриншот / оплату",
        "awaiting_stars": "Ждёт оплату звёздами",
        "payment_review": "Оплата на проверке",
        "awaiting_game_html_choice": "Ждёт ответ про HTML",
        "awaiting_ad_text": "Ждёт текст рекламы",
        "ad_text_review": "Текст рекламы на проверке",
        "awaiting_details": "Ждёт описание",
        "awaiting_html": "Ждёт HTML-код",
        "awaiting_token": "Ждёт токен",
        "details_review": "Данные на проверке",
        "accepted": "Принят (готовится)",
        "delivered": "Отправлен клиенту",
        "rejected": "Отклонён",
    }
    s = f"<b>Заказ #{o['id']}</b> — {kind}\n"
    s += f"Код: <code>{o['code']}</code>\n"
    s += f"Юзер: <code>{o['user_id']}</code>\n"
    if o["kind"] == "ad":
        s += f"⏱ Срок: <b>{o.get('ad_hours')} ч</b>\n"
    if o.get("stars"):
        s += f"Сумма: <b>{o['stars']} ⭐</b>\n"
    else:
        s += f"Сумма: <b>{o['price']}₽</b>\n"
        if o.get("promo_code"):
            s += f"🎁 Промокод: <code>{o['promo_code']}</code> (−{o.get('discount', 0)}%)\n"
    s += f"Создан: {fmt_dt(o['created'])}\n"
    s += f"Статус: {status_map.get(o['status'], o['status'])}\n"
    if o.get("has_html") is True:
        s += "📄 HTML: <b>есть у клиента</b>\n"
    elif o.get("has_html") is False:
        s += "📄 HTML: <b>делать с нуля</b>\n"
    if o.get("description"):
        s += f"\n📝 Описание:\n{o['description'][:400]}\n"
    return s


def format_review(r: dict) -> str:
    return (
        f"<b>Отзыв #{r['id']}</b>\n"
        f"Заказ: #{r['order_id']}\n"
        f"От: {r['name']} (@{r['username'] or '-'})\n"
        f"Дата: {fmt_dt(r['created'])}\n\n"
        f"{r['text']}"
    )


def active_ads():
    now_iso = datetime.now().isoformat()
    changed = False
    for k in list(DATA.get("ads", {}).keys()):
        if DATA["ads"][k].get("until", "") <= now_iso:
            DATA["ads"].pop(k, None)
            changed = True
    if changed:
        save_data(DATA)
    return DATA.get("ads", {})


def ad_line() -> str:
    ads = active_ads()
    if not ads:
        return ""
    lines = ["\n📣 <b>Реклама:</b>"]
    for ad in ads.values():
        lines.append(f"• {ad['text']}")
    return "\n".join(lines) + "\n"


# ========================================================
#                    ПОЛЬЗОВАТЕЛЬСКАЯ ЧАСТЬ
# ========================================================

@dp.message(CommandStart())
async def cmd_start(m: Message, state: FSMContext):
    await state.clear()
    uid = str(m.from_user.id)
    if uid not in DATA["users"] or isinstance(DATA["users"][uid], str):
        DATA["users"][uid] = {"name": m.from_user.first_name or "user"}
    save_data(DATA)

    text = (
        f"Привет, <b>{m.from_user.first_name}</b>!\n"
        f"{ad_line()}\n"
        "Здесь ты можешь заказать:\n"
        f"• Бота — <b>{PRICE_BOT}₽ / {STARS_BOT}⭐</b>\n"
        f"• Игру — <b>{PRICE_GAME}₽ / {STARS_GAME}⭐</b>\n"
        f"• Хост — <b>{PRICE_HOST}₽ / {STARS_HOST}⭐</b>\n"
        f"• Рекламу — <b>от {AD_PRICES[1]}₽</b>\n\n"
        f"<a href='{CHANNEL_URL}'>ТГ-канал</a>"
    )
    await m.answer(
        text,
        reply_markup=user_kb(is_admin(m.from_user.id)),
        link_preview_options=LinkPreviewOptions(is_disabled=True),
    )


@dp.message(F.text == "⚙️ Админ")
async def admin_panel_btn(m: Message, state: FSMContext):
    await state.clear()
    if not is_admin(m.from_user.id):
        await m.answer("Нет доступа.")
        return
    await m.answer("Админ-панель", reply_markup=admin_kb())


@dp.message(F.text == "👤 Владелец")
async def contact_owner(m: Message):
    await m.answer(
        f"Связь с владельцем: @{OWNER_USERNAME}\n"
        f"https://t.me/{OWNER_USERNAME}"
    )


# ---------- ПОМОЩЬ ----------
@dp.message(F.text == "Помощь")
async def help_start(m: Message, state: FSMContext):
    await state.clear()
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Проблема с ботом", callback_data="help_bot")],
        [InlineKeyboardButton(text="Проблема с игрой", callback_data="help_game")],
        [InlineKeyboardButton(text="Проблема с хостом", callback_data="help_host")],
        [InlineKeyboardButton(text="Проблема с рекламой", callback_data="help_ad")],
    ])
    await m.answer("🆘 <b>Помощь</b>\n\nВыбери, с чем проблема:", reply_markup=kb)


@dp.callback_query(F.data.in_({"help_bot", "help_game", "help_host", "help_ad"}))
async def help_choice(cq: CallbackQuery):
    uid = str(cq.from_user.id)
    if uid not in DATA["users"] or isinstance(DATA["users"][uid], str):
        DATA["users"][uid] = {"name": cq.from_user.first_name or "user"}
    save_data(DATA)

    kind_map = {
        "help_bot": "ботом", "help_game": "игрой",
        "help_host": "хостом", "help_ad": "рекламой",
    }
    kind = kind_map.get(cq.data, "заказом")
    user_id = cq.from_user.id

    text = f"У меня проблема мой id {user_id}\nПроблема с {kind}"
    url = f"https://t.me/{HELPER_USERNAME}?text={quote(text)}"

    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text=f"Написать @{HELPER_USERNAME}", url=url),
    ]])
    await cq.message.edit_text(
        f"🆘 <b>Обращение к поддержке</b>\n\n"
        f"👤 Твой ID: <code>{user_id}</code>\n"
        f"📝 Тема: <b>проблема с {kind}</b>\n\n"
        f"Нажми кнопку ниже — откроется чат с готовым сообщением:",
        reply_markup=kb,
    )
    await cq.answer()


# ---------- ПРОМОКОД ----------
@dp.message(F.text == "🎟 Промокод")
async def promo_start(m: Message, state: FSMContext):
    await state.clear()
    await m.answer("🎟 <b>Введи промокод</b> одним сообщением:", reply_markup=back_kb())
    await state.set_state(PromoInput.code)


@dp.message(PromoInput.code)
async def promo_input(m: Message, state: FSMContext):
    if m.text == "Отмена":
        await state.clear()
        await m.answer("Отменено.", reply_markup=user_kb(is_admin(m.from_user.id)))
        return

    ok, discount, reason = check_promo(m.text or "")
    if not ok:
        await m.answer(f"❌ Промокод не подошёл: {reason}")
        return

    uid = str(m.from_user.id)
    if uid not in DATA["users"] or isinstance(DATA["users"][uid], str):
        DATA["users"][uid] = {"name": m.from_user.first_name or "user"}
    DATA["users"][uid]["promo"] = (m.text or "").strip().lower()
    DATA["users"][uid]["promo_discount"] = discount
    save_data(DATA)

    await state.clear()
    await m.answer(f"✅ Промокод применён!\n🎁 Скидка: <b>{discount}%</b>",
                   reply_markup=user_kb(is_admin(m.from_user.id)))


# ---------- СОЗДАНИЕ ЗАКАЗА ----------
async def create_order_flow(m: Message, state: FSMContext, kind: str):
    await state.clear()

    cd = DATA["users"].get(str(m.from_user.id))
    if isinstance(cd, dict) and cd.get("cooldown_until"):
        until = datetime.fromisoformat(cd["cooldown_until"])
        if until > datetime.now():
            await m.answer(f"Вы заблокированы до <b>{fmt_dt(cd['cooldown_until'])}</b>.")
            return

    if kind == "bot":
        base, stars, title = PRICE_BOT, STARS_BOT, "Заказ бота"
    elif kind == "game":
        base, stars, title = PRICE_GAME, STARS_GAME, "Заказ игры"
    else:
        base, stars, title = PRICE_HOST, STARS_HOST, "Привязка к хосту"

    promo_code, discount = get_user_promo(m.from_user.id)
    price = base
    if promo_code:
        price = max(1, base - base * discount // 100)

    oid = new_order(m.from_user.id, kind, price, promo_code, discount, stars)
    await state.update_data(order_id=oid)

    promo_line = ""
    if promo_code:
        promo_line = f"\n🎁 Промокод: <code>{promo_code}</code> (−{discount}%)\n"

    await m.answer(
        f"<b>{title}</b>\n"
        f"🧾 Заказ: <b>#{oid}</b>\n"
        f"💰 Картой: <b>{price}₽</b>\n"
        f"⭐ Звёздами: <b>{stars}⭐</b>\n"
        f"{promo_line}\n"
        f"Выбери способ оплаты:",
        reply_markup=pay_choice_kb(oid),
    )


@dp.message(F.text == "🛒 Бот")
async def buy_bot(m: Message, state: FSMContext):
    await create_order_flow(m, state, "bot")


@dp.message(F.text == "🎮 Игра")
async def buy_game(m: Message, state: FSMContext):
    await create_order_flow(m, state, "game")


@dp.message(F.text == "🖥 Хост")
async def buy_host(m: Message, state: FSMContext):
    await create_order_flow(m, state, "host")


# ---------- КУПИТЬ РЕКЛАМУ ----------
@dp.message(F.text == "📣 Реклама")
async def buy_ad_start(m: Message, state: FSMContext):
    await state.clear()
    cd = DATA["users"].get(str(m.from_user.id))
    if isinstance(cd, dict) and cd.get("cooldown_until"):
        until = datetime.fromisoformat(cd["cooldown_until"])
        if until > datetime.now():
            await m.answer(f"Вы заблокированы до <b>{fmt_dt(cd['cooldown_until'])}</b>.")
            return

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text=f"1 час — {AD_PRICES[1]}₽ / {AD_STARS[1]}⭐",
            callback_data="adbuy:1"
        )],
        [InlineKeyboardButton(
            text=f"2 часа — {AD_PRICES[2]}₽ / {AD_STARS[2]}⭐",
            callback_data="adbuy:2"
        )],
        [InlineKeyboardButton(
            text=f"3 часа — {AD_PRICES[3]}₽ / {AD_STARS[3]}⭐",
            callback_data="adbuy:3"
        )],
    ])
    await m.answer("📣 <b>Реклама в боте</b>\n\nВыбери срок:", reply_markup=kb)


@dp.callback_query(F.data.startswith("adbuy:"))
async def adbuy_choice(cq: CallbackQuery, state: FSMContext):
    hours = int(cq.data.split(":")[1])
    if hours not in AD_PRICES:
        await cq.answer("Неверный срок", show_alert=True)
        return

    price = AD_PRICES[hours]
    stars = AD_STARS[hours]

    oid = new_order(cq.from_user.id, "ad", price, stars=stars, ad_hours=hours)
    o = DATA["orders"][str(oid)]
    o["status"] = "awaiting_screenshot"
    save_data(DATA)

    await state.update_data(order_id=oid)

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Карта", callback_data=f"ad_card:{oid}"),
         InlineKeyboardButton(text="Звёзды ⭐", callback_data=f"ad_stars:{oid}")],
        [InlineKeyboardButton(text="Отмена", callback_data=f"ad_cancel:{oid}")],
    ])
    await cq.message.edit_text(
        f"📣 <b>Реклама — {hours} ч</b>\n"
        f"🧾 Заказ: <b>#{oid}</b>\n"
        f"💰 Картой: <b>{price}₽</b>\n"
        f"⭐ Звёздами: <b>{stars}⭐</b>\n\n"
        f"Выбери способ оплаты:",
        reply_markup=kb,
    )
    await cq.answer()


@dp.callback_query(F.data.startswith("ad_card:"))
async def ad_card(cq: CallbackQuery, state: FSMContext):
    oid = cq.data.split(":")[1]
    o = DATA["orders"].get(oid)
    if not o or o["user_id"] != cq.from_user.id:
        await cq.answer("Заказ не найден", show_alert=True)
        return

    await state.update_data(order_id=o["id"])
    await state.set_state(AdOrder.screenshot)

    await cq.message.edit_text(
        f"<b>Реклама #{oid} — {o['ad_hours']} ч</b>\n\n"
        f"⚠️ <b>В случае неверного перевода возврат не предусмотрен.</b>\n\n"
        f"Переведи <b>{o['price']}₽</b> на карту:\n<code>{REQUISITES}</code>\n\n"
        f"<b>Под комментарием оплаты укажите:</b>\n<code>{o['code']}</code>\n\n"
        f"📸 После оплаты отправь <b>скриншот</b>."
    )
    await cq.answer()


@dp.callback_query(F.data.startswith("ad_stars:"))
async def ad_stars(cq: CallbackQuery):
    oid = cq.data.split(":")[1]
    o = DATA["orders"].get(oid)
    if not o or o["user_id"] != cq.from_user.id:
        await cq.answer("Заказ не найден", show_alert=True)
        return

    o["status"] = "awaiting_stars"
    save_data(DATA)

    await cq.message.edit_text(
        f"⭐ <b>Реклама — {o['ad_hours']} ч</b>\n"
        f"🧾 Заказ: <b>#{oid}</b>\n"
        f"💰 К оплате: <b>{o['stars']} ⭐</b>"
    )
    try:
        await bot.send_invoice(
            chat_id=cq.from_user.id,
            title=f"Реклама #{oid} — {o['ad_hours']} ч",
            description=f"Размещение рекламы на {o['ad_hours']} ч.",
            payload=f"stars_order:{oid}",
            provider_token="",
            currency="XTR",
            prices=[LabeledPrice(label=f"Реклама #{oid}", amount=o["stars"])],
        )
    except Exception as e:
        await cq.message.answer(f"Ошибка инвойса: {e}")
    await cq.answer()


@dp.callback_query(F.data.startswith("ad_cancel:"))
async def ad_cancel(cq: CallbackQuery, state: FSMContext):
    oid = cq.data.split(":")[1]
    delete_pending_order(oid)
    await state.clear()
    try:
        await cq.message.delete()
    except Exception:
        pass
    await bot.send_message(cq.from_user.id, "Отменено.",
                           reply_markup=user_kb(is_admin(cq.from_user.id)))
    await cq.answer("Отменено")


@dp.message(AdOrder.screenshot)
async def ad_screenshot(m: Message, state: FSMContext):
    if m.text == "Отмена":
        data = await state.get_data()
        delete_pending_order(data.get("order_id"))
        await state.clear()
        await m.answer("Отменено.", reply_markup=user_kb(is_admin(m.from_user.id)))
        return
    if not m.photo:
        await m.answer("Нужен именно скриншот (фото).")
        return

    data = await state.get_data()
    oid = data.get("order_id")
    o = DATA["orders"].get(str(oid))
    if not o:
        await m.answer("Заказ не найден.", reply_markup=user_kb(is_admin(m.from_user.id)))
        await state.clear()
        return

    if o.get("screenshot") or o.get("screenshot_sent"):
        await state.clear()
        await m.answer("Скриншот уже получен.",
                       reply_markup=user_kb(is_admin(m.from_user.id)))
        return

    o["screenshot"] = m.photo[-1].file_id
    o["status"] = "payment_review"
    o["screenshot_sent"] = True
    save_data(DATA)
    await state.clear()

    await m.answer(
        f"🧾 Скриншот получен. Реклама <b>#{oid}</b> на проверке.",
        reply_markup=user_kb(is_admin(m.from_user.id)),
    )

    await bot.send_photo(
        ADMIN_ID, m.photo[-1].file_id,
        caption=format_order(o) + "\nОжидает проверки оплаты",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="Оплата получена", callback_data=f"pay_ok:{oid}"),
            InlineKeyboardButton(text="Отклонить", callback_data=f"rej_menu:{oid}"),
        ]]),
    )


# ---------- ВЫБОР ОПЛАТЫ (бот/игра/хост) ----------
@dp.callback_query(F.data.startswith("pay_card:"))
async def pay_card(cq: CallbackQuery, state: FSMContext):
    oid = cq.data.split(":")[1]
    o = DATA["orders"].get(oid)
    if not o or o["user_id"] != cq.from_user.id:
        await cq.answer("Заказ не найден", show_alert=True)
        return

    o["status"] = "awaiting_screenshot"
    save_data(DATA)
    await state.update_data(order_id=o["id"])

    promo_line = ""
    if o.get("promo_code"):
        promo_line = f"\n🎁 Промокод: <code>{o['promo_code']}</code> (−{o.get('discount', 0)}%)\n"

    await cq.message.edit_text(
        f"<b>Заказ #{oid} — оплата картой</b>\n"
        f"{promo_line}\n"
        f"⚠️ <b>В случае неверного перевода возврат не предусмотрен.</b>\n\n"
        f"Переведи <b>{o['price']}₽</b> на карту:\n<code>{REQUISITES}</code>\n\n"
        f"<b>Под комментарием оплаты укажите:</b>\n<code>{o['code']}</code>\n\n"
        f"После оплаты отправь <b>скриншот</b>."
    )

    if o["kind"] == "bot":
        await state.set_state(BotOrder.screenshot)
    elif o["kind"] == "game":
        await state.set_state(GameOrder.screenshot)
    else:
        await state.set_state(HostOrder.screenshot)

    await cq.answer()


@dp.callback_query(F.data.startswith("pay_stars:"))
async def pay_stars(cq: CallbackQuery):
    oid = cq.data.split(":")[1]
    o = DATA["orders"].get(oid)
    if not o or o["user_id"] != cq.from_user.id:
        await cq.answer("Заказ не найден", show_alert=True)
        return

    o["status"] = "awaiting_stars"
    save_data(DATA)

    kind_title = {"bot": "Бот", "game": "Игра", "host": "Хост"}.get(o["kind"], "Заказ")
    await cq.message.edit_text(
        f"⭐ <b>Оплата звёздами — {kind_title}</b>\n"
        f"🧾 Заказ: <b>#{oid}</b>\n"
        f"💰 К оплате: <b>{o['stars']} ⭐</b>"
    )
    try:
        await bot.send_invoice(
            chat_id=cq.from_user.id,
            title=f"Заказ #{oid} — {kind_title}",
            description=f"Оплата заказа #{oid}.",
            payload=f"stars_order:{oid}",
            provider_token="",
            currency="XTR",
            prices=[LabeledPrice(label=f"Заказ #{oid}", amount=o["stars"])],
        )
    except Exception as e:
        await cq.message.answer(f"Ошибка инвойса: {e}")
    await cq.answer()


@dp.callback_query(F.data.startswith("pay_cancel:"))
async def pay_cancel(cq: CallbackQuery, state: FSMContext):
    oid = cq.data.split(":")[1]
    delete_pending_order(oid)
    await state.clear()
    try:
        await cq.message.delete()
    except Exception:
        pass
    await bot.send_message(cq.from_user.id, "Отменено.",
                           reply_markup=user_kb(is_admin(cq.from_user.id)))
    await cq.answer("Отменено")


# ---------- ОПЛАТА ЗВЁЗДАМИ ----------
@dp.pre_checkout_query()
async def pre_checkout(q):
    await q.answer(ok=True)


@dp.message(F.successful_payment)
async def successful_payment(m: Message, state: FSMContext):
    payload = m.successful_payment.invoice_payload
    if not payload.startswith("stars_order:"):
        return
    oid = payload.split(":")[1]
    o = DATA["orders"].get(oid)
    if not o:
        await m.answer("Заказ не найден.")
        return

    o["stars_paid"] = True
    save_data(DATA)

    await m.answer(
        f"✅ Оплата звёздами получена!\n\nЗаказ <b>#{oid}</b> передан админу.",
        reply_markup=user_kb(is_admin(m.from_user.id)),
    )

    await bot.send_message(
        ADMIN_ID,
        format_order(o) + f"\n⭐ Оплачено звёздами: <b>{o['stars']} ⭐</b>",
    )

    if o["kind"] == "ad":
        await ask_ad_text(o)
        return

    if o["kind"] == "game":
        await ask_game_html_choice(o)
        return

    o["status"] = "awaiting_details"
    save_data(DATA)

    ctx = dp.fsm.get_context(bot=bot, chat_id=o["user_id"], user_id=o["user_id"])
    await ctx.update_data(order_id=o["id"])

    if o["kind"] == "bot":
        await bot.send_message(
            o["user_id"],
            f"Оплата по заказу <b>#{oid}</b> подтверждена.\n\nОпиши, что должен делать твой бот:",
            reply_markup=back_kb(),
        )
        await ctx.set_state(BotOrder.description.state)
    else:
        await bot.send_message(
            o["user_id"],
            f"Оплата по заказу <b>#{oid}</b> подтверждена.\n\nОпиши, что нужно привязать к хосту:",
            reply_markup=back_kb(),
        )
        await ctx.set_state(HostOrder.description.state)


# ---------- ВОПРОС ПРО HTML ДЛЯ ИГРЫ ----------
async def ask_game_html_choice(o: dict):
    o["status"] = "awaiting_game_html_choice"
    save_data(DATA)
    ctx = dp.fsm.get_context(bot=bot, chat_id=o["user_id"], user_id=o["user_id"])
    await ctx.update_data(order_id=o["id"])
    await ctx.set_state(GameOrder.html_choice)
    await bot.send_message(
        o["user_id"],
        f"✅ Оплата по заказу <b>#{o['id']}</b> подтверждена!\n\n"
        f"📄 <b>У вас есть HTML-код игры?</b>",
        reply_markup=html_choice_kb(),
    )


@dp.message(GameOrder.html_choice)
async def game_html_choice(m: Message, state: FSMContext):
    if m.text == "Отмена":
        data = await state.get_data()
        delete_pending_order(data.get("order_id"))
        await state.clear()
        await m.answer("Отменено.", reply_markup=user_kb(is_admin(m.from_user.id)))
        return

    if m.text not in ("✅ Да, HTML есть", "❌ Нет, с нуля"):
        await m.answer("Выбери вариант кнопками 👇", reply_markup=html_choice_kb())
        return

    data = await state.get_data()
    oid = data.get("order_id")
    o = DATA["orders"].get(str(oid))
    if not o:
        await m.answer("Заказ не найден.", reply_markup=user_kb(is_admin(m.from_user.id)))
        await state.clear()
        return

    has_html = m.text == "✅ Да, HTML есть"
    o["has_html"] = has_html
    save_data(DATA)

    if has_html:
        o["status"] = "awaiting_html"
        save_data(DATA)
        await m.answer(
            "✅ Отлично!\n\n📄 Отправь <b>HTML-код</b> игры одним сообщением:",
            reply_markup=back_kb(),
        )
        await state.set_state(GameOrder.html)
    else:
        o["status"] = "awaiting_details"
        save_data(DATA)
        await m.answer(
            "👌 Понял, сделаем с нуля!\n\n📝 Опиши, какая должна быть игра:",
            reply_markup=back_kb(),
        )
        await state.set_state(GameOrder.description)


# ---------- ЗАПРОС ТЕКСТА РЕКЛАМЫ ----------
async def ask_ad_text(o: dict):
    o["status"] = "awaiting_ad_text"
    save_data(DATA)
    ctx = dp.fsm.get_context(bot=bot, chat_id=o["user_id"], user_id=o["user_id"])
    await ctx.update_data(order_id=o["id"])
    await ctx.set_state(AdOrder.text)
    await bot.send_message(
        o["user_id"],
        f"✅ Оплата рекламы <b>#{o['id']}</b> подтверждена!\n\n"
        f"✍️ <b>Напиши текст рекламы</b> одним сообщением:",
        reply_markup=back_kb(),
    )


@dp.message(AdOrder.text)
async def ad_text_input(m: Message, state: FSMContext):
    if m.text == "Отмена":
        data = await state.get_data()
        delete_pending_order(data.get("order_id"))
        await state.clear()
        await m.answer("Отменено.", reply_markup=user_kb(is_admin(m.from_user.id)))
        return

    text = (m.text or "").strip()
    if len(text) < 5:
        await m.answer("Слишком короткий текст рекламы (мин. 5 символов).")
        return

    data = await state.get_data()
    oid = data.get("order_id")
    o = DATA["orders"].get(str(oid))
    if not o:
        await m.answer("Заказ не найден.", reply_markup=user_kb(is_admin(m.from_user.id)))
        await state.clear()
        return

    o["description"] = text
    o["status"] = "ad_text_review"
    save_data(DATA)
    await state.clear()

    await m.answer(
        "✅ Текст рекламы отправлен админу на проверку.",
        reply_markup=user_kb(is_admin(m.from_user.id)),
    )

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Принять текст", callback_data=f"ad_text_ok:{oid}")],
        [InlineKeyboardButton(text="❌ Отклонить", callback_data=f"rej_menu:{oid}")],
    ])
    await bot.send_message(
        ADMIN_ID,
        f"📣 <b>Реклама #{oid} — текст на проверке</b>\n\n"
        f"👤 Юзер: <code>{o['user_id']}</code>\n"
        f"⏱ Срок: <b>{o.get('ad_hours')} ч</b>\n"
        f"💰 Оплата: {'звёзды' if o.get('stars') else str(o['price']) + '₽'}\n\n"
        f"📝 <b>Текст:</b>\n{o['description']}",
        reply_markup=kb,
    )


@dp.callback_query(F.data.startswith("ad_text_ok:"))
async def ad_text_ok(cq: CallbackQuery):
    if not is_admin(cq.from_user.id):
        await cq.answer("Нет доступа", show_alert=True)
        return
    oid = cq.data.split(":")[1]
    o = DATA["orders"].get(oid)
    if not o:
        await cq.answer("Заказ не найден", show_alert=True)
        return

    try:
        await cq.message.edit_reply_markup(reply_markup=None)
    except Exception:
        pass
    await cq.answer("Текст принят")

    await activate_ad_from_order(o)


async def activate_ad_from_order(o: dict):
    hours = o.get("ad_hours", 1)
    until = (datetime.now() + timedelta(hours=hours)).isoformat()
    aid = DATA["next_ad_id"]
    DATA["next_ad_id"] += 1
    DATA["ads"][str(aid)] = {
        "id": aid,
        "text": o.get("description") or "Реклама",
        "user_id": o["user_id"],
        "order_id": o["id"],
        "until": until,
        "created": datetime.now().isoformat(),
    }
    o["status"] = "accepted"
    save_data(DATA)

    await bot.send_message(
        o["user_id"],
        f"✅ <b>Реклама активирована!</b>\n\n"
        f"🧾 Заказ: <b>#{o['id']}</b>\n"
        f"⏱ Срок: <b>{hours} ч</b>\n"
        f"📅 До: <b>{fmt_dt(until)}</b>\n\n"
        f"📝 Текст:\n{o.get('description')}",
    )
    await bot.send_message(
        ADMIN_ID,
        f"📣 <b>Реклама активирована</b>\n"
        f"Заказ #{o['id']}, {hours} ч, до {fmt_dt(until)}\n\n"
        f"Текст:\n{o.get('description')}",
    )


# ---------- СКРИНШОТ ОПЛАТЫ ----------
async def handle_screenshot(m: Message, state: FSMContext):
    if m.text == "Отмена":
        data = await state.get_data()
        delete_pending_order(data.get("order_id"))
        await state.clear()
        await m.answer("Отменено.", reply_markup=user_kb(is_admin(m.from_user.id)))
        return
    if not m.photo:
        await m.answer("Нужен именно скриншот (фото).")
        return

    data = await state.get_data()
    oid = data.get("order_id")
    o = DATA["orders"].get(str(oid))
    if not o:
        await m.answer("Заказ не найден.", reply_markup=user_kb(is_admin(m.from_user.id)))
        await state.clear()
        return

    # ЖЁСТКАЯ ЗАЩИТА ОТ ДУБЛЯ
    if o.get("screenshot") or o.get("screenshot_sent"):
        await state.clear()
        await m.answer("Скриншот уже получен. Ожидай проверки.",
                       reply_markup=user_kb(is_admin(m.from_user.id)))
        return

    file_id = m.photo[-1].file_id
    o["screenshot"] = file_id
    o["status"] = "payment_review"
    o["screenshot_sent"] = True
    save_data(DATA)
    await state.clear()

    await m.answer(
        f"Скриншот получен. Заказ <b>#{oid}</b> на проверке у админа. Ожидай.",
        reply_markup=user_kb(is_admin(m.from_user.id)),
    )

    await bot.send_photo(
        ADMIN_ID, file_id,
        caption=format_order(o) + "\nОжидает проверки оплаты",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="Оплата получена", callback_data=f"pay_ok:{oid}"),
            InlineKeyboardButton(text="Отклонить", callback_data=f"rej_menu:{oid}"),
        ]]),
    )


@dp.message(BotOrder.screenshot)
async def bot_screenshot(m: Message, state: FSMContext):
    await handle_screenshot(m, state)


@dp.message(GameOrder.screenshot)
async def game_screenshot(m: Message, state: FSMContext):
    await handle_screenshot(m, state)


@dp.message(HostOrder.screenshot)
async def host_screenshot(m: Message, state: FSMContext):
    await handle_screenshot(m, state)


# ========================================================
#                    АДМИН — INLINE
# ========================================================

@dp.callback_query(F.data.startswith("pay_ok:"))
async def admin_pay_ok(cq: CallbackQuery):
    if not is_admin(cq.from_user.id):
        await cq.answer("Нет доступа", show_alert=True)
        return
    oid = cq.data.split(":")[1]
    o = DATA["orders"].get(oid)
    if not o:
        await cq.answer("Заказ не найден", show_alert=True)
        return

    if o["status"] != "payment_review":
        await cq.answer("Уже обработан", show_alert=True)
        return

    try:
        await cq.message.edit_caption(caption=format_order(o) + "\nОплата подтверждена")
    except Exception:
        pass
    await cq.answer("Оплата подтверждена")

    if o["kind"] == "ad":
        await ask_ad_text(o)
        return

    if o["kind"] == "game":
        await ask_game_html_choice(o)
        return

    o["status"] = "awaiting_details"
    save_data(DATA)

    ctx = dp.fsm.get_context(bot=bot, chat_id=o["user_id"], user_id=o["user_id"])
    await ctx.update_data(order_id=o["id"])

    if o["kind"] == "bot":
        await bot.send_message(
            o["user_id"],
            f"Оплата по заказу <b>#{oid}</b> подтверждена.\n\nОпиши, что должен делать твой бот:",
            reply_markup=back_kb(),
        )
        await ctx.set_state(BotOrder.description.state)
    else:
        await bot.send_message(
            o["user_id"],
            f"Оплата по заказу <b>#{oid}</b> подтверждена.\n\nОпиши, что нужно привязать к хосту:",
            reply_markup=back_kb(),
        )
        await ctx.set_state(HostOrder.description.state)


@dp.callback_query(F.data.startswith("rej_menu:"))
async def admin_reject_menu(cq: CallbackQuery):
    if not is_admin(cq.from_user.id):
        await cq.answer("Нет доступа", show_alert=True)
        return
    oid = cq.data.split(":")[1]
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Неверные данные", callback_data=f"rej:{oid}:0")],
        [InlineKeyboardButton(text="Нет оплаты", callback_data=f"rej:{oid}:1")],
        [InlineKeyboardButton(text="Подозрительный заказ", callback_data=f"rej:{oid}:2")],
        [InlineKeyboardButton(text="Своя причина", callback_data=f"rej_custom:{oid}")],
    ])
    try:
        await cq.message.edit_reply_markup(reply_markup=kb)
    except Exception:
        pass
    await cq.answer("Выбери причину")


REASONS = ["Неверные данные", "Нет оплаты", "Подозрительный заказ"]

@dp.callback_query(F.data.startswith("rej:"))
async def admin_reject_pick(cq: CallbackQuery):
    if not is_admin(cq.from_user.id):
        await cq.answer("Нет доступа", show_alert=True)
        return
    _, oid, idx = cq.data.split(":")
    await do_reject(oid, REASONS[int(idx)])
    await cq.answer("Отклонено")


@dp.callback_query(F.data.startswith("rej_custom:"))
async def admin_reject_custom(cq: CallbackQuery, state: FSMContext):
    if not is_admin(cq.from_user.id):
        await cq.answer("Нет доступа", show_alert=True)
        return
    oid = cq.data.split(":")[1]
    await state.update_data(reject_oid=oid)
    await state.set_state(RejectReason.text)
    await cq.message.answer(f"Введи причину отказа для заказа #{oid}:")
    await cq.answer()


@dp.message(RejectReason.text)
async def admin_reject_custom_text(m: Message, state: FSMContext):
    if not is_admin(m.from_user.id):
        return
    data = await state.get_data()
    oid = data.get("reject_oid")
    reason = (m.text or "").strip() or "Причина не указана"
    await state.clear()
    await do_reject(oid, reason)
    await m.answer(f"Заказ #{oid} отклонён.\nПричина: {reason}", reply_markup=admin_kb())


@dp.callback_query(F.data.startswith("final_ok:"))
async def admin_final_ok(cq: CallbackQuery):
    if not is_admin(cq.from_user.id):
        await cq.answer("Нет доступа", show_alert=True)
        return
    oid = cq.data.split(":")[1]
    o = DATA["orders"].get(oid)
    if not o:
        await cq.answer("Заказ не найден", show_alert=True)
        return

    o["status"] = "accepted"
    save_data(DATA)
    try:
        await cq.message.edit_reply_markup(reply_markup=None)
    except Exception:
        pass
    await cq.answer("Принято")

    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="Отправить готовый", callback_data=f"send_ready:{oid}"),
    ]])
    await bot.send_message(
        ADMIN_ID,
        format_order(o) + "\n\nЗаказ принят. Через 1-2 часа будет готово.",
        reply_markup=kb,
    )

    try:
        await bot.send_message(
            o["user_id"],
            f"Ваш заказ <b>#{oid}</b> принят.\n\n<b>Через 1-2 часа будет готово.</b>",
        )
    except Exception:
        pass


@dp.callback_query(F.data.startswith("send_ready:"))
async def admin_send_ready(cq: CallbackQuery, state: FSMContext):
    if not is_admin(cq.from_user.id):
        await cq.answer("Нет доступа", show_alert=True)
        return
    oid = cq.data.split(":")[1]
    await state.update_data(send_oid=oid)
    await state.set_state(SendReady.content)
    await cq.message.answer(
        f"Отправь готовый результат для заказа #{oid}.\n\nТекст, фото, .py, APK или видео."
    )
    await cq.answer()


@dp.message(SendReady.content)
async def admin_send_ready_content(m: Message, state: FSMContext):
    if not is_admin(m.from_user.id):
        return

    data = await state.get_data()
    oid = data.get("send_oid")
    o = DATA["orders"].get(str(oid))
    if not o:
        await state.clear()
        await m.answer("Заказ не найден.", reply_markup=admin_kb())
        return

    uid = o["user_id"]
    caption = f"Ваш заказ #{oid} готов!"

    try:
        if m.document:
            await bot.send_document(uid, m.document.file_id,
                                    caption=caption + (f"\n\n{m.caption}" if m.caption else ""))
        elif m.photo:
            await bot.send_photo(uid, m.photo[-1].file_id,
                                 caption=caption + (f"\n\n{m.caption}" if m.caption else ""))
        elif m.video:
            await bot.send_video(uid, m.video.file_id,
                                 caption=caption + (f"\n\n{m.caption}" if m.caption else ""))
        elif m.text:
            await bot.send_message(uid, caption + f"\n\n{m.text}")
        else:
            await m.answer("Отправь текст, фото, .py, APK или видео.")
            return
    except Exception as e:
        await m.answer(f"Не удалось отправить клиенту: {e}", reply_markup=admin_kb())
        await state.clear()
        return

    o["status"] = "delivered"
    save_data(DATA)
    await state.clear()
    await m.answer(f"Результат отправлен клиенту (заказ #{oid}).", reply_markup=admin_kb())

    await ask_review(uid, oid)


@dp.callback_query(F.data.startswith("ord_del:"))
async def admin_order_del(cq: CallbackQuery):
    if not is_admin(cq.from_user.id):
        await cq.answer("Нет доступа", show_alert=True)
        return
    oid = cq.data.split(":")[1]
    if oid in DATA["orders"]:
        DATA["orders"].pop(oid, None)
        save_data(DATA)
    try:
        await cq.message.edit_reply_markup(reply_markup=None)
    except Exception:
        pass
    await cq.message.answer(f"Заказ #{oid} удалён.")
    await cq.answer("Удалён")


# ---------- ОТЗЫВ ----------
async def ask_review(uid: int, oid):
    try:
        await bot.send_message(
            uid,
            f"Спасибо за заказ #{oid}!\n\nПожалуйста, оставь отзыв о работе.",
        )
        ctx = dp.fsm.get_context(bot=bot, chat_id=uid, user_id=uid)
        await ctx.set_state(Review.text.state)
        await ctx.update_data(review_order_id=oid)
    except Exception:
        pass


@dp.message(Review.text)
async def got_review(m: Message, state: FSMContext):
    text = (m.text or "").strip()
    if len(text) < 3:
        await m.answer("Отзыв слишком короткий.")
        return

    data = await state.get_data()
    oid = data.get("review_order_id")
    await state.clear()

    rid = DATA["next_review_id"]
    DATA["next_review_id"] += 1
    DATA["reviews"][str(rid)] = {
        "id": rid,
        "order_id": oid,
        "user_id": m.from_user.id,
        "username": m.from_user.username or "",
        "name": m.from_user.first_name or "user",
        "text": text,
        "created": datetime.now().isoformat(),
    }
    save_data(DATA)

    await m.answer("Спасибо за отзыв!", reply_markup=user_kb(is_admin(m.from_user.id)))

    await bot.send_message(
        ADMIN_ID,
        format_review(DATA["reviews"][str(rid)]),
        reply_markup=review_kb(rid),
    )


@dp.callback_query(F.data.startswith("rev_ok:"))
async def admin_review_accept(cq: CallbackQuery):
    if not is_admin(cq.from_user.id):
        await cq.answer("Нет доступа", show_alert=True)
        return
    rid = cq.data.split(":")[1]
    if rid in DATA["reviews"]:
        DATA["reviews"].pop(rid, None)
        save_data(DATA)
    try:
        await cq.message.edit_text(cq.message.text + "\n\nПринят и удалён")
    except Exception:
        pass
    await cq.answer("Принято")


@dp.callback_query(F.data.startswith("rev_del:"))
async def admin_review_del(cq: CallbackQuery):
    if not is_admin(cq.from_user.id):
        await cq.answer("Нет доступа", show_alert=True)
        return
    rid = cq.data.split(":")[1]
    DATA["reviews"].pop(rid, None)
    save_data(DATA)
    try:
        await cq.message.edit_text(cq.message.text + "\n\nУдалён")
    except Exception:
        pass
    await cq.answer("Удалён")


async def do_reject(oid: str, reason: str):
    o = DATA["orders"].get(oid)
    if not o:
        return

    o["status"] = "rejected"
    o["reject_reason"] = reason
    o["cooldown_until"] = (datetime.now() + timedelta(minutes=COOLDOWN_MINUTES)).isoformat()
    save_data(DATA)

    uid = str(o["user_id"])
    if uid not in DATA["users"] or isinstance(DATA["users"][uid], str):
        DATA["users"][uid] = {"cooldown_until": o["cooldown_until"]}
    else:
        DATA["users"][uid]["cooldown_until"] = o["cooldown_until"]
    save_data(DATA)

    await bot.send_message(ADMIN_ID, format_order(o) + f"\nПричина: {reason}")

    until = fmt_dt(o["cooldown_until"])
    try:
        await bot.send_message(
            o["user_id"],
            f"Ваш заказ <b>#{oid}</b> отклонён.\n\n<b>Причина:</b> {reason}\n\nНовый заказ доступен после <b>{until}</b>.",
        )
    except Exception:
        pass


# ========================================================
#                    АДМИН — REPLY
# ========================================================

PENDING_STATUSES = (
    "payment_review", "awaiting_details", "awaiting_token",
    "details_review", "awaiting_stars", "awaiting_ad_text", "ad_text_review",
    "awaiting_game_html_choice", "awaiting_html",
)


def order_actions_kb(oid, status):
    rows = []
    if status == "payment_review":
        rows.append([
            InlineKeyboardButton(text="Оплата получена", callback_data=f"pay_ok:{oid}"),
            InlineKeyboardButton(text="Отклонить", callback_data=f"rej_menu:{oid}"),
        ])
    elif status == "details_review":
        rows.append([
            InlineKeyboardButton(text="Принять заказ", callback_data=f"final_ok:{oid}"),
            InlineKeyboardButton(text="Отклонить", callback_data=f"rej_menu:{oid}"),
        ])
    elif status == "ad_text_review":
        rows.append([
            InlineKeyboardButton(text="Принять текст", callback_data=f"ad_text_ok:{oid}"),
            InlineKeyboardButton(text="Отклонить", callback_data=f"rej_menu:{oid}"),
        ])
    elif status == "accepted":
        rows.append([
            InlineKeyboardButton(text="Отправить готовый", callback_data=f"send_ready:{oid}"),
        ])
    rows.append([InlineKeyboardButton(text="Удалить заказ", callback_data=f"ord_del:{oid}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


@dp.message(F.text == "Ожидающие")
async def list_pending(m: Message, state: FSMContext):
    await state.clear()
    if not is_admin(m.from_user.id):
        return
    items = [o for o in DATA["orders"].values() if o["status"] in PENDING_STATUSES]
    if not items:
        await m.answer("Нет ожидающих заказов.")
        return
    items.sort(key=lambda x: x["id"], reverse=True)
    await m.answer(f"Ожидающие: {len(items)}")
    for o in items[:20]:
        await m.answer(format_order(o), reply_markup=order_actions_kb(o["id"], o["status"]))


@dp.message(F.text == "Боты")
async def list_bot_orders(m: Message, state: FSMContext):
    await state.clear()
    if not is_admin(m.from_user.id):
        return
    items = [o for o in DATA["orders"].values() if o["kind"] == "bot"]
    if not items:
        await m.answer("Нет заказов ботов.")
        return
    items.sort(key=lambda x: x["id"], reverse=True)
    for o in items[:20]:
        await m.answer(format_order(o), reply_markup=order_actions_kb(o["id"], o["status"]))


@dp.message(F.text == "Игры")
async def list_game_orders(m: Message, state: FSMContext):
    await state.clear()
    if not is_admin(m.from_user.id):
        return
    items = [o for o in DATA["orders"].values() if o["kind"] == "game"]
    if not items:
        await m.answer("Нет заказов игр.")
        return
    items.sort(key=lambda x: x["id"], reverse=True)
    for o in items[:20]:
        await m.answer(format_order(o), reply_markup=order_actions_kb(o["id"], o["status"]))


@dp.message(F.text == "Хосты")
async def list_host_orders(m: Message, state: FSMContext):
    await state.clear()
    if not is_admin(m.from_user.id):
        return
    items = [o for o in DATA["orders"].values() if o["kind"] == "host"]
    if not items:
        await m.answer("Нет заказов хостов.")
        return
    items.sort(key=lambda x: x["id"], reverse=True)
    for o in items[:20]:
        await m.answer(format_order(o), reply_markup=order_actions_kb(o["id"], o["status"]))


@dp.message(F.text == "Тексты")
async def list_ad_texts(m: Message, state: FSMContext):
    await state.clear()
    if not is_admin(m.from_user.id):
        return
    items = [o for o in DATA["orders"].values()
             if o["kind"] == "ad" and o["status"] == "ad_text_review"]
    if not items:
        await m.answer("Нет текстов реклам на проверке.")
        return
    items.sort(key=lambda x: x["id"], reverse=True)
    await m.answer(f"📝 Тексты реклам на проверке: {len(items)}")
    for o in items[:20]:
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="✅ Принять текст", callback_data=f"ad_text_ok:{o['id']}")],
            [InlineKeyboardButton(text="❌ Отклонить", callback_data=f"rej_menu:{o['id']}")],
        ])
        await m.answer(
            f"📣 <b>Реклама #{o['id']}</b>\n"
            f"Юзер: <code>{o['user_id']}</code>\n"
            f"Срок: <b>{o.get('ad_hours')} ч</b>\n\n"
            f"📝 {o.get('description')}",
            reply_markup=kb,
        )


@dp.message(F.text == "Рекламы")
async def list_ads(m: Message, state: FSMContext):
    await state.clear()
    if not is_admin(m.from_user.id):
        return
    ads = active_ads()
    if not ads:
        await m.answer("Активных реклам нет.")
        return
    text = f"📣 <b>Активные рекламы ({len(ads)})</b>\n\n"
    for ad in ads.values():
        text += (
            f"<b>#{ad['id']}</b> — юзер <code>{ad['user_id']}</code>\n"
            f"до {fmt_dt(ad['until'])}\n"
            f"{ad['text'][:200]}\n\n"
        )
    await m.answer(text)


@dp.message(F.text == "Отзывы")
async def list_reviews(m: Message, state: FSMContext):
    await state.clear()
    if not is_admin(m.from_user.id):
        return
    if not DATA["reviews"]:
        await m.answer("Отзывов пока нет.")
        return
    items = sorted(DATA["reviews"].values(), key=lambda x: x["id"], reverse=True)
    await m.answer(f"Отзывы: {len(items)}")
    for r in items[:20]:
        await m.answer(format_review(r), reply_markup=review_kb(r["id"]))


# ---------- ПРОМОКОДЫ ----------
@dp.message(F.text == "Промокоды")
async def list_promos(m: Message, state: FSMContext):
    await state.clear()
    if not is_admin(m.from_user.id):
        return

    kb_rows = [[InlineKeyboardButton(text="Создать промокод", callback_data="promo_new")]]

    if not DATA["promos"]:
        await m.answer("Промокодов нет.",
                       reply_markup=InlineKeyboardMarkup(inline_keyboard=kb_rows))
        return

    items = sorted(DATA["promos"].items(), key=lambda x: x[1]["expires"], reverse=True)
    text = f"Промокоды ({len(items)})\n\n"
    for code, p in items[:30]:
        active = p["expires"] > datetime.now().isoformat()
        status = "активен" if active else "истёк"
        text += f"<code>{code}</code> — −{p['discount']}% — {status}\nдо {fmt_dt(p['expires'])}\n\n"
        if len(kb_rows) < 10:
            kb_rows.append([InlineKeyboardButton(
                text=f"Удалить {code}", callback_data=f"promo_del:{code}"
            )])

    await m.answer(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=kb_rows))


@dp.callback_query(F.data == "promo_new")
async def promo_new_start(cq: CallbackQuery, state: FSMContext):
    if not is_admin(cq.from_user.id):
        await cq.answer("Нет доступа", show_alert=True)
        return
    await state.set_state(PromoCreate.code)
    await cq.message.answer("Введи код промокода (латиницей, без пробелов):")
    await cq.answer()


@dp.message(PromoCreate.code)
async def promo_new_code(m: Message, state: FSMContext):
    if not is_admin(m.from_user.id):
        return
    code = (m.text or "").strip().lower()
    if not code or " " in code or len(code) > 20:
        await m.answer("Код должен быть без пробелов, до 20 символов.")
        return
    if code in DATA["promos"]:
        await m.answer("Такой промокод уже существует.")
        return
    await state.update_data(promo_code=code)
    await m.answer("Введи скидку в % (1–90):")
    await state.set_state(PromoCreate.discount)


@dp.message(PromoCreate.discount)
async def promo_new_discount(m: Message, state: FSMContext):
    if not is_admin(m.from_user.id):
        return
    try:
        disc = int((m.text or "").strip())
        if not (1 <= disc <= 90):
            raise ValueError
    except ValueError:
        await m.answer("Нужно число от 1 до 90.")
        return
    await state.update_data(promo_discount=disc)
    await m.answer("Через сколько часов истечёт промокод? (например: 24)")
    await state.set_state(PromoCreate.hours)


@dp.message(PromoCreate.hours)
async def promo_new_hours(m: Message, state: FSMContext):
    if not is_admin(m.from_user.id):
        return
    try:
        hours = int((m.text or "").strip())
        if hours < 1:
            raise ValueError
    except ValueError:
        await m.answer("Нужно число больше 0.")
        return

    data = await state.get_data()
    code = data.get("promo_code")
    disc = data.get("promo_discount")
    expires = (datetime.now() + timedelta(hours=hours)).isoformat()

    pid = DATA["next_promo_id"]
    DATA["next_promo_id"] += 1
    DATA["promos"][code] = {
        "id": pid,
        "code": code,
        "discount": disc,
        "hours": hours,
        "expires": expires,
        "created": datetime.now().isoformat(),
    }
    save_data(DATA)
    await state.clear()

    await m.answer(
        f"Промокод создан!\n\nКод: <code>{code}</code>\nСкидка: <b>{disc}%</b>\nДействует до: <b>{fmt_dt(expires)}</b>",
        reply_markup=admin_kb(),
    )


@dp.callback_query(F.data.startswith("promo_del:"))
async def promo_del(cq: CallbackQuery):
    if not is_admin(cq.from_user.id):
        await cq.answer("Нет доступа", show_alert=True)
        return
    code = cq.data.split(":")[1]
    DATA["promos"].pop(code, None)
    save_data(DATA)
    await cq.answer("Удалён")
    try:
        await cq.message.edit_reply_markup(reply_markup=None)
    except Exception:
        pass
    await cq.message.answer(f"Промокод {code} удалён.")


@dp.message(F.text == "Юзеры")
async def show_users(m: Message, state: FSMContext):
    await state.clear()
    if not is_admin(m.from_user.id):
        return
    await m.answer(f"Пользователей: <b>{len(DATA['users'])}</b>")


@dp.message(F.text == "Рассылка")
async def broadcast_start(m: Message, state: FSMContext):
    await state.clear()
    if not is_admin(m.from_user.id):
        return
    await m.answer("Отправь текст рассылки:", reply_markup=back_kb())
    await state.set_state(Broadcast.text)


@dp.message(Broadcast.text)
async def broadcast_send(m: Message, state: FSMContext):
    if not is_admin(m.from_user.id):
        return
    if m.text == "Отмена":
        await state.clear()
        await m.answer("Отменено.", reply_markup=admin_kb())
        return

    text = m.text or ""
    await state.clear()

    users = list(DATA["users"].keys())
    sent, failed = 0, 0
    status_msg = await m.answer(f"Рассылка на {len(users)}...")
    for uid in users:
        try:
            await bot.send_message(int(uid), text)
            sent += 1
            await asyncio.sleep(0.05)
        except Exception:
            failed += 1

    await status_msg.edit_text(f"Готово.\nОтправлено: <b>{sent}</b>\nОшибок: <b>{failed}</b>")
    await m.answer("Админ-панель", reply_markup=admin_kb())


@dp.message(F.text == "Меню")
async def back_to_menu(m: Message, state: FSMContext):
    await state.clear()
    await m.answer("Главное меню", reply_markup=user_kb(is_admin(m.from_user.id)))


@dp.message(F.text == "Отмена")
async def cancel_any(m: Message, state: FSMContext):
    data = await state.get_data()
    oid = data.get("order_id")
    delete_pending_order(oid)
    await state.clear()
    await m.answer("Отменено.", reply_markup=user_kb(is_admin(m.from_user.id)))


# ========================================================
#       ПОЛЬЗОВАТЕЛЬСКИЕ СОСТОЯНИЯ (регистрируем ПОСЛЕДНИМИ)
# ========================================================

@dp.message(BotOrder.description)
async def bot_description(m: Message, state: FSMContext):
    if m.text == "Отмена":
        data = await state.get_data()
        delete_pending_order(data.get("order_id"))
        await state.clear()
        await m.answer("Отменено.", reply_markup=user_kb(is_admin(m.from_user.id)))
        return
    data = await state.get_data()
    oid = data.get("order_id")
    o = DATA["orders"].get(str(oid))
    if not o:
        await m.answer("Заказ не найден.", reply_markup=user_kb(is_admin(m.from_user.id)))
        await state.clear()
        return

    text = (m.text or "").strip()
    if len(text) < 10:
        await m.answer("Слишком короткое описание (мин. 10 символов).")
        return

    o["description"] = text
    o["status"] = "awaiting_token"
    save_data(DATA)

    await m.answer("Описание сохранено.\n\nТеперь отправь <b>токен</b> бота.",
                   reply_markup=back_kb())
    await state.set_state(BotOrder.token)


@dp.message(GameOrder.html)
async def got_game_html(m: Message, state: FSMContext):
    if m.text == "Отмена":
        data = await state.get_data()
        delete_pending_order(data.get("order_id"))
        await state.clear()
        await m.answer("Отменено.", reply_markup=user_kb(is_admin(m.from_user.id)))
        return
    html = m.text or ""
    if len(html) < 10:
        await m.answer("Слишком короткий HTML. Пришли полный код.")
        return

    data = await state.get_data()
    oid = data.get("order_id")
    o = DATA["orders"].get(str(oid))
    if not o:
        await m.answer("Заказ не найден.", reply_markup=user_kb(is_admin(m.from_user.id)))
        await state.clear()
        return

    o["html"] = html
    o["status"] = "details_review"
    save_data(DATA)
    await state.clear()

    await m.answer(
        f"✅ HTML-код получен! Заказ <b>#{oid}</b> отправлен админу.",
        reply_markup=user_kb(is_admin(m.from_user.id)),
    )

    text = format_order(o) + f"\n📄 HTML (фрагмент):\n<code>{o['html'][:300]}...</code>"
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="Принять заказ", callback_data=f"final_ok:{oid}"),
        InlineKeyboardButton(text="Отклонить", callback_data=f"rej_menu:{oid}"),
    ]])
    await bot.send_message(ADMIN_ID, text, reply_markup=kb)


@dp.message(GameOrder.description)
async def game_description(m: Message, state: FSMContext):
    if m.text == "Отмена":
        data = await state.get_data()
        delete_pending_order(data.get("order_id"))
        await state.clear()
        await m.answer("Отменено.", reply_markup=user_kb(is_admin(m.from_user.id)))
        return
    data = await state.get_data()
    oid = data.get("order_id")
    o = DATA["orders"].get(str(oid))
    if not o:
        await m.answer("Заказ не найден.", reply_markup=user_kb(is_admin(m.from_user.id)))
        await state.clear()
        return

    text = (m.text or "").strip()
    if len(text) < 10:
        await m.answer("Слишком короткое описание (мин. 10 символов).")
        return

    o["description"] = text
    o["status"] = "details_review"
    save_data(DATA)
    await state.clear()

    await m.answer(f"Описание сохранено. Заказ <b>#{oid}</b> отправлен админу.",
                   reply_markup=user_kb(is_admin(m.from_user.id)))

    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="Принять заказ", callback_data=f"final_ok:{oid}"),
        InlineKeyboardButton(text="Отклонить", callback_data=f"rej_menu:{oid}"),
    ]])
    await bot.send_message(ADMIN_ID, format_order(o), reply_markup=kb)


@dp.message(HostOrder.description)
async def host_description(m: Message, state: FSMContext):
    if m.text == "Отмена":
        data = await state.get_data()
        delete_pending_order(data.get("order_id"))
        await state.clear()
        await m.answer("Отменено.", reply_markup=user_kb(is_admin(m.from_user.id)))
        return
    data = await state.get_data()
    oid = data.get("order_id")
    o = DATA["orders"].get(str(oid))
    if not o:
        await m.answer("Заказ не найден.", reply_markup=user_kb(is_admin(m.from_user.id)))
        await state.clear()
        return

    text = (m.text or "").strip()
    if len(text) < 10:
        await m.answer("Слишком короткое описание (мин. 10 символов).")
        return

    o["description"] = text
    o["status"] = "awaiting_token"
    save_data(DATA)

    await m.answer("Описание сохранено.\n\nТеперь отправь <b>токен</b> бота (для привязки к хосту).",
                   reply_markup=back_kb())
    await state.set_state(HostOrder.token)


@dp.message(BotOrder.token)
async def got_bot_token(m: Message, state: FSMContext):
    if m.text == "Отмена":
        data = await state.get_data()
        delete_pending_order(data.get("order_id"))
        await state.clear()
        await m.answer("Отменено.", reply_markup=user_kb(is_admin(m.from_user.id)))
        return
    tok = (m.text or "").strip()
    if len(tok) < 20:
        await m.answer("Не похоже на токен. Попробуй ещё раз.")
        return

    data = await state.get_data()
    oid = data.get("order_id")
    o = DATA["orders"].get(str(oid))
    if not o:
        await m.answer("Заказ не найден.", reply_markup=user_kb(is_admin(m.from_user.id)))
        await state.clear()
        return

    o["token"] = tok
    o["status"] = "details_review"
    save_data(DATA)
    await state.clear()

    await m.answer(f"Токен получен. Заказ <b>#{oid}</b> отправлен админу.",
                   reply_markup=user_kb(is_admin(m.from_user.id)))

    text = format_order(o) + f"\nТокен:\n<code>{o['token']}</code>"
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="Принять заказ", callback_data=f"final_ok:{oid}"),
        InlineKeyboardButton(text="Отклонить", callback_data=f"rej_menu:{oid}"),
    ]])
    await bot.send_message(ADMIN_ID, text, reply_markup=kb)


@dp.message(HostOrder.token)
async def got_host_token(m: Message, state: FSMContext):
    if m.text == "Отмена":
        data = await state.get_data()
        delete_pending_order(data.get("order_id"))
        await state.clear()
        await m.answer("Отменено.", reply_markup=user_kb(is_admin(m.from_user.id)))
        return
    tok = (m.text or "").strip()
    if len(tok) < 20:
        await m.answer("Не похоже на токен. Попробуй ещё раз.")
        return

    data = await state.get_data()
    oid = data.get("order_id")
    o = DATA["orders"].get(str(oid))
    if not o:
        await m.answer("Заказ не найден.", reply_markup=user_kb(is_admin(m.from_user.id)))
        await state.clear()
        return

    o["token"] = tok
    o["status"] = "details_review"
    save_data(DATA)
    await state.clear()

    await m.answer(f"Токен получен. Заказ <b>#{oid}</b> отправлен админу.",
                   reply_markup=user_kb(is_admin(m.from_user.id)))

    text = format_order(o) + f"\nТокен:\n<code>{o['token']}</code>"
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="Принять заказ", callback_data=f"final_ok:{oid}"),
        InlineKeyboardButton(text="Отклонить", callback_data=f"rej_menu:{oid}"),
    ]])
    await bot.send_message(ADMIN_ID, text, reply_markup=kb)


# ---------- ЗАПУСК ----------
async def main():
    print("Bot started")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())