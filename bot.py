import telebot, requests, json, os, time
from telebot import types

TELEGRAM_TOKEN = os.getenv('API_TOKEN') or os.getenv('BOT_TOKEN', '')
ADMIN_ID = 5270529564
GEMINI_API_KEY = os.getenv('GEMINI_API_KEY', '').strip()

bot = telebot.TeleBot(TELEGRAM_TOKEN)  

BASE_DIR = os.getenv('DATA_DIR') or os.path.dirname(os.path.abspath(__file__))
os.makedirs(BASE_DIR, exist_ok=True)
CAT_FILE = os.path.join(BASE_DIR, 'catalog.json')
SET_FILE = os.path.join(BASE_DIR, 'settings.json')

DEF_CAT = {
    "steam": {"title": "🎮 Steam", "items": {"i1": {"name": "Услуга пополнения Steam (500 ₽)", "price": "580 ₽", "desc": "Техническая помощь в пополнении по логину РФ/КЗ."}}},
    "consoles": {"title": "🕹 Консоли", "items": {"i2": {"name": "Услуга подключения PS Plus Extra (1 мес)", "price": "1150 ₽", "desc": "Помощь в подключении за 15-25 мин."}}},
    "services": {"title": "🎧 Сервисы", "items": {"i3": {"name": "Настройка подписки Spotify Premium (1 мес)", "price": "350 ₽", "desc": "Техническая помощь в подключении подписки."}}}
}

TERMS_TEXT = (
    "📄 Публичная оферта и правила Loot Pass Play\n\n"
    "Оформляя заказ и оплачивая услугу, вы принимаете условия публичной оферты.\n\n"
    "🔗 Полный текст оферты и условия возврата:\n"
    "ВСТАВЬ_ССЫЛКУ_НА_ОФЕРТУ\n\n"
    "Исполнитель: Самозанятый (ФИО и ИНН)\n"
    "Поддержка: @контакт_поддержки"
)

DEF_SET = {
    "requisites": "💳 Оплата заказа производится онлайн. Ожидайте ссылку от оператора или проверьте реквизиты в админ-панели.",
    "secret_menu": "🕵️‍♂️ СЕКРЕТНОЕ МЕНЮ:\nСпециальные тарифы и бонусы для постоянных клиентов!"
}

SYS_PROMPT = (
    "Ты ИИ-консультант сервиса цифровых услуг Loot Pass Play. Каталог — в «🛒 Каталог товаров». "
    "Выполнение за 10-25 мин. Редкие игры и подписки — в «💡 Предложить товар». НЕ упоминай секретное меню. "
    "Отвечай коротко (2-3 предложения). Если просят человека или проблема — напиши «Зову оператора!» и добавь [CALL_ADMIN]."
)

def load_j(fn, d):
    if not os.path.exists(fn):
        with open(fn, 'w', encoding='utf-8') as f:
            json.dump(d, f, ensure_ascii=False, indent=2)
    with open(fn, 'r', encoding='utf-8') as f:
        return json.load(f)

def save_j(fn, d):
    with open(fn, 'w', encoding='utf-8') as f:
        json.dump(d, f, ensure_ascii=False, indent=2)

CATALOG, SETTINGS = load_j(CAT_FILE, DEF_CAT), load_j(SET_FILE, DEF_SET)
human_users, wait_suggest, adm_state = set(), set(), {}
reply_to_uid = None

def ask_cloud_ai(user_text):
    d, s = chr(46), chr(47)
    url = f"https:{s}{s}generativelanguage{d}googleapis{d}com{s}v1beta{s}interactions"
    headers = {
        "Content-Type": "application/json",
        "x-goog-api-key": GEMINI_API_KEY
    }
    payload = {
        "model": "gemini-3.5-flash-lite",
        "system_instruction": SYS_PROMPT,
        "input": user_text
    }
    r = requests.post(url, headers=headers, json=payload, timeout=45)
    data = r.json()

    if r.status_code != 200:
        payload2 = {
            "model": "gemini-3.5-flash-lite",
            "input": f"{SYS_PROMPT}\n\nВопрос клиента: {user_text}"
        }
        r = requests.post(url, headers=headers, json=payload2, timeout=45)
        data = r.json()

    def find_text(obj):
        found = []
        if isinstance(obj, dict):
            if obj.get("type") == "text" and isinstance(obj.get("text"), str):
                found.append(obj["text"])
            for v in obj.values():
                found.extend(find_text(v))
        elif isinstance(obj, list):
            for x in obj:
                found.extend(find_text(x))
        return found

    texts = find_text(data)
    if texts:
        return texts[-1].strip()

    print("ОТВЕТ GEMINI API:", data, flush=True)
    raise ValueError(str(data))
def main_kb(cid):
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True)
    kb.row("🛒 Каталог товаров", "💡 Предложить товар")
    kb.row("👨‍💻 Позвать оператора", "🤖 Вернуть ИИ-бота")
    kb.row("📄 Правила и гарантии")
    if cid == ADMIN_ID:
        kb.row("⚙️ Админ-панель")
    return kb

def cats_kb():
    m = types.InlineKeyboardMarkup()
    for k, c in CATALOG.items():
        m.add(types.InlineKeyboardButton(c["title"], callback_data=f"cat:{k}"))
    return m

def adm_kb(uid):
    m = types.InlineKeyboardMarkup()
    m.row(
        types.InlineKeyboardButton("✍️ Ответить", callback_data=f"ans:{uid}"),
        types.InlineKeyboardButton("🤖 Перевести на бота", callback_data=f"toai:{uid}")
    )
    return m

def panel_kb():
    mk = types.InlineKeyboardMarkup()
    mk.row(
        types.InlineKeyboardButton("➕ Товар", callback_data="adm_add"),
        types.InlineKeyboardButton("🗑 Товар", callback_data="adm_del")
    )
    mk.row(
        types.InlineKeyboardButton("📁 +Раздел", callback_data="adm_addcat"),
        types.InlineKeyboardButton("🗑 Раздел", callback_data="adm_delcat")
    )
    mk.row(
        types.InlineKeyboardButton("💳 Реквизиты", callback_data="adm_req"),
        types.InlineKeyboardButton("🕵️ Секрет-меню", callback_data="adm_sec")
    )
    return mk
@bot.message_handler(commands=['start'])
def start_cmd(m):
    global reply_to_uid
    cid = m.chat.id
    args = m.text.split()
    if len(args) > 1 and cid != ADMIN_ID:
        utag = f"@{m.from_user.username}" if m.from_user.username else m.from_user.first_name
        bot.send_message(ADMIN_ID, f"📈 Новый клиент с рекламы [{args[1]}]: {utag} ({cid})")
    human_users.discard(cid)
    wait_suggest.discard(cid)
    if cid == ADMIN_ID:
        reply_to_uid = None
        adm_state.clear()
    bot.send_message(cid, "Привет! Добро пожаловать в Loot Pass Play 🎮", reply_markup=main_kb(cid))

@bot.callback_query_handler(func=lambda c: True)
def callbacks(call):
    global reply_to_uid
    d, cid, mid = call.data, call.message.chat.id, call.message.message_id
    utag = f"@{call.from_user.username}" if call.from_user.username else call.from_user.first_name
    try:
        bot.answer_callback_query(call.id)
    except Exception:
        pass

    if d == "back":
        bot.edit_message_text("📂 Выберите раздел:", cid, mid, reply_markup=cats_kb())
    elif d == "sec_ord":
        human_users.add(cid)
        bot.send_message(cid, "🕵️‍♂️ Заказ из секрет-меню! Напишите, что хотите забрать:")
        bot.send_message(ADMIN_ID, f"🕵️‍♂️ СЕКРЕТ-ЗАКАЗ от {utag} ({cid})!", reply_markup=adm_kb(cid))
    elif d.startswith("cat:") and d.split(":")[1] in CATALOG:
        k = d.split(":")[1]
        m = types.InlineKeyboardMarkup()
        for iid, it in CATALOG[k]["items"].items():
            m.add(types.InlineKeyboardButton(f"{it['name']} — {it['price']}", callback_data=f"it:{k}:{iid}"))
        m.add(types.InlineKeyboardButton("⬅️ Назад", callback_data="back"))
        bot.edit_message_text(f"{CATALOG[k]['title']}:", cid, mid, reply_markup=m)
    elif d.startswith("it:"):
        _, k, iid = d.split(":")
        it = CATALOG.get(k, {}).get("items", {}).get(iid)
        if it:
            m = types.InlineKeyboardMarkup()
            m.add(types.InlineKeyboardButton("💳 Купить", callback_data=f"buy:{k}:{iid}"))
            m.add(types.InlineKeyboardButton("⬅️ Назад", callback_data=f"cat:{k}"))
            bot.edit_message_text(f"📦 {it['name']}\n💰 Цена: {it['price']}\n\nℹ️ {it['desc']}", cid, mid, reply_markup=m)
    elif d.startswith("buy:"):
        _, k, iid = d.split(":")
        it = CATALOG.get(k, {}).get("items", {}).get(iid)
        if it:
            human_users.add(cid)
            bot.send_message(
                cid,
                f"✅ Вы выбрали: {it['name']} ({it['price']})\n\n"
                f"{SETTINGS['requisites']}\n\n"
                f"ℹ️ Оплачивая заказ, вы принимаете «📄 Правила и гарантии» магазина."
            )
            bot.send_message(
                ADMIN_ID,
                f"🛍 ЗАКАЗ от {utag} ({cid}):\n{it['name']} ({it['price']})",
                reply_markup=adm_kb(cid)
            )
    elif cid == ADMIN_ID:
        if d.startswith("ans:"):
            reply_to_uid = int(d.split(":")[1])
            human_users.add(reply_to_uid)
            bot.send_message(ADMIN_ID, f"✍️ Напиши ответ для {reply_to_uid}:")
        elif d.startswith("toai:"):
            uid = int(d.split(":")[1])
            human_users.discard(uid)
            if reply_to_uid == uid:
                reply_to_uid = None
            bot.send_message(ADMIN_ID, f"🤖 Клиент {uid} на ИИ.")
            bot.send_message(uid, "🤖 Диалог снова ведет ИИ-помощник!")
        elif d == "adm_add":
            m = types.InlineKeyboardMarkup()
            for k, c in CATALOG.items():
                m.add(types.InlineKeyboardButton(c["title"], callback_data=f"addc:{k}"))
            bot.edit_message_text("➕ Выбери раздел:" if CATALOG else "⚠️ Создай раздел!", ADMIN_ID, mid, reply_markup=m)
        elif d.startswith("addc:"):
            adm_state.update({"mode": "in", "cat": d.split(":")[1]})
            bot.edit_message_text("1️⃣ Введи название товара:", ADMIN_ID, mid)
        elif d == "adm_del":
            m = types.InlineKeyboardMarkup()
            for k, c in CATALOG.items():
                for iid, it in c["items"].items():
                    m.add(types.InlineKeyboardButton(f"🗑 {it['name']}", callback_data=f"del:{k}:{iid}"))
            bot.edit_message_text("🗑 Удалить товар:", ADMIN_ID, mid, reply_markup=m)
        elif d.startswith("del:"):
            _, k, iid = d.split(":")
            if iid in CATALOG.get(k, {}).get("items", {}):
                nm = CATALOG[k]["items"].pop(iid)["name"]
                save_j(CAT_FILE, CATALOG)
                bot.edit_message_text(f"✅ Удалено: {nm}", ADMIN_ID, mid)
        elif d == "adm_addcat":
            adm_state.update({"mode": "nc"})
            bot.edit_message_text("📁 Введи название нового раздела:", ADMIN_ID, mid)
        elif d == "adm_delcat":
            m = types.InlineKeyboardMarkup()
            for k, c in CATALOG.items():
                m.add(types.InlineKeyboardButton(f"🗑 {c['title']}", callback_data=f"dcat:{k}"))
            bot.edit_message_text("🗑 Какой раздел удалить?", ADMIN_ID, mid, reply_markup=m)
        elif d.startswith("dcat:"):
            k = d.split(":")[1]
            if k in CATALOG:
                t = CATALOG.pop(k)["title"]
                save_j(CAT_FILE, CATALOG)
                bot.edit_message_text(f"✅ Раздел «{t}» удален!", ADMIN_ID, mid)
        elif d == "adm_req":
            adm_state.update({"mode": "req"})
            bot.edit_message_text(f"Текущие:\n{SETTINGS['requisites']}\n\n✍️ Введи новые реквизиты:", ADMIN_ID, mid)
        elif d == "adm_sec":
            adm_state.update({"mode": "sec"})
            bot.edit_message_text(f"Текущее:\n{SETTINGS['secret_menu']}\n\n✍️ Введи новый текст секрет-меню:", ADMIN_ID, mid)
@bot.message_handler(content_types=['text', 'photo', 'document'])
def handle_msg(m):
    global reply_to_uid
    cid = m.chat.id
    txt = (m.text or m.caption or "").strip()
    utag = f"@{m.from_user.username}" if m.from_user.username else m.from_user.first_name
    btns = [
        "🛒 Каталог товаров",
        "💡 Предложить товар",
        "👨‍💻 Позвать оператора",
        "🤖 Вернуть ИИ-бота",
        "📄 Правила и гарантии",
        "⚙️ Админ-панель"
    ]

    if m.content_type in ['photo', 'document'] and cid != ADMIN_ID:
        bot.forward_message(ADMIN_ID, cid, m.message_id)
        bot.send_message(ADMIN_ID, f"🧾 Чек от {utag} ({cid})", reply_markup=adm_kb(cid))
        bot.send_message(cid, "✅ Чек передан оператору!")
        return

    if txt in btns:
        adm_state.clear()
        wait_suggest.discard(cid)
        if cid == ADMIN_ID:
            reply_to_uid = None
        if txt == "⚙️ Админ-панель" and cid == ADMIN_ID:
            bot.send_message(ADMIN_ID, "⚙️ Админ-панель:", reply_markup=panel_kb())
        elif txt == "🛒 Каталог товаров":
            bot.send_message(cid, "📂 Выберите раздел:", reply_markup=cats_kb())
        elif txt == "💡 Предложить товар":
            wait_suggest.add(cid)
            bot.send_message(cid, "✍️ Напишите название игры или подписки:")
        elif txt == "👨‍💻 Позвать оператора":
            human_users.add(cid)
            bot.send_message(cid, "👨‍💻 Оператор подключен!")
            bot.send_message(ADMIN_ID, f"🔔 ВЫЗОВ от {utag} ({cid})", reply_markup=adm_kb(cid))
        elif txt == "🤖 Вернуть ИИ-бота":
            human_users.discard(cid)
            bot.send_message(cid, "🤖 ИИ снова на связи!")
        elif txt == "📄 Правила и гарантии":
            bot.send_message(cid, TERMS_TEXT)
        return

    if cid == ADMIN_ID and "mode" in adm_state:
        md = adm_state["mode"]
        if md == "in":
            adm_state.update({"name": txt, "mode": "ip"})
            bot.send_message(ADMIN_ID, "2️⃣ Введи цену:")
        elif md == "ip":
            adm_state.update({"price": txt, "mode": "id"})
            bot.send_message(ADMIN_ID, "3️⃣ Введи описание:")
        elif md == "id":
            CATALOG[adm_state["cat"]]["items"][f"i_{os.urandom(2).hex()}"] = {
                "name": adm_state["name"],
                "price": adm_state["price"],
                "desc": txt
            }
            save_j(CAT_FILE, CATALOG)
            bot.send_message(ADMIN_ID, "✅ Товар добавлен!")
            adm_state.clear()
        elif md == "nc":
            CATALOG[f"c_{os.urandom(2).hex()}"] = {"title": txt, "items": {}}
            save_j(CAT_FILE, CATALOG)
            bot.send_message(ADMIN_ID, f"📁 Раздел «{txt}» создан!")
            adm_state.clear()
        elif md == "req":
            SETTINGS["requisites"] = txt
            save_j(SET_FILE, SETTINGS)
            bot.send_message(ADMIN_ID, "✅ Реквизиты обновлены!")
            adm_state.clear()
        elif md == "sec":
            SETTINGS["secret_menu"] = txt
            save_j(SET_FILE, SETTINGS)
            bot.send_message(ADMIN_ID, "🕵️ Секрет-меню обновлено!")
            adm_state.clear()
        return

    if txt.lower() == "portal 2":
        mk = types.InlineKeyboardMarkup()
        mk.add(types.InlineKeyboardButton("👨‍💻 Заказать из секрет-меню", callback_data="sec_ord"))
        bot.send_message(cid, SETTINGS["secret_menu"], reply_markup=mk)
        return

    if cid == ADMIN_ID and reply_to_uid:
        uid, reply_to_uid = reply_to_uid, None
        bot.send_message(uid, f"👨‍💻 Оператор:\n{txt}")
        bot.send_message(ADMIN_ID, "✅ Отправлено!", reply_markup=adm_kb(uid))
        return

    if cid in wait_suggest:
        wait_suggest.discard(cid)
        bot.send_message(cid, "🎉 Заявка передана админу!")
        bot.send_message(ADMIN_ID, f"💡 ПРЕДЛОЖКА от {utag} ({cid}):\n{txt}", reply_markup=adm_kb(cid))
        return

    if cid in human_users and cid != ADMIN_ID:
        bot.send_message(ADMIN_ID, f"📩 От {utag} ({cid}):\n{txt}", reply_markup=adm_kb(cid))
        return
    try:
        ans = ask_cloud_ai(txt)
        if "[CALL_ADMIN]" in ans:
            human_users.add(cid)
            bot.send_message(cid, ans.replace("[CALL_ADMIN]", "").strip() or "Зову оператора!")
            bot.send_message(ADMIN_ID, f"🚨 ИИ позвал тебя ({utag}, {cid}):\n{txt}", reply_markup=adm_kb(cid))
        else:
            bot.send_message(cid, ans)
    except Exception as e:

        print("ТОЧНАЯ ОШИБКА ИИ:", repr(e), flush=True)
        bot.send_message(cid, "👨‍💻 Нажмите «Позвать оператора», и мы быстро поможем!")

if __name__ == '__main__':
    print("🚀 Loot Pass Play запущен 24/7 на Bothost!", flush=True)
    while True:
        try:
            bot.remove_webhook()
            bot.polling(none_stop=True, interval=1, timeout=30)
        except Exception as e:
            print(f"⚠️ Переподключение через 5 сек... ({e})", flush=True)
            time.sleep(5)
