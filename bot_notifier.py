import asyncio
import json
import os
from datetime import datetime, timezone
from telethon import TelegramClient
import requests

API_ID = 611335
API_HASH = "d524b414d21f4d37f08684c1df41ac9c"
PHONE_NUMBER = '+79210287748'
BOT_TARGET = '@koupons_and_promocodes_bot'
MONITORING_BOT_TOKEN = '8322081127:AAG7qaWEqkDNJtsVkYiMLT93xxz1JJUvKTM'

GREEN_WORDS = [
    'Чикенбургер', 'Чизбургер', 'Гамбургер', 'Двойной чизбургер',
    'Биг Хит', 'Чикен Премьер', 'Наггетсы', 'Стрипсы', 'Куриные крылышки',
    'Картофель', 'Яблочный сок', 'Апельсиновый сок',
    'Пирожок', 'Мороженое', 'Американо', 'Капучино', 'Латте',
    'Чай', 'Добрый', 'Рожок', 'Липтон Лимон',
    'Айс де люкс', 'Чикен хит', 'Молочный коктейль', 'Овощной салат',
    'Цезарь ролл', 'Салат Цезарь', 'Гранд', 'Фиш бургер',
    'Салат Цезарь с креветками', 'Большие креветки', 'Гранд де люкс',
    'Двойной фишбургер', 'Биг спешиал ролл', 'Биг чикен бургер',
    'Шримп ролл', 'Двойной биг хит', 'Двойной Гранд', 'Биг спешиал',
    'Двойной биг смешиал'
]

STOP_PHRASES = [
    'добрый (сред.) на выбор за 72₽',
    'добрый (сред.) за 72₽',
    'добрый (бол.) за 79₽',
    'продукт за 1₽ от 249₽',
    'персональные акции',
    'капучино (сред.) или латте (сред.) за 85₽',
    'капучино (бол.) или латте (бол.) за 99₽'
]

USERS_FILE = 'users.json'
SENT_FILE = 'sent_positions.json'

def load_json(filename, default=None):
    if default is None:
        default = {} if 'sent' in filename else []
    if os.path.exists(filename):
        with open(filename, 'r', encoding='utf-8') as f:
            return json.load(f)
    return default

def save_json(filename, data):
    with open(filename, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def parse_position(line):
    import re
    match = re.match(r'^(.*)\s*\|\s*(\d+)\s*шт$', line)
    if match:
        key = match.group(1).strip()
        qty = int(match.group(2))
        return key, qty
    return line.strip(), 0

def filter_lines(text):
    if not text:
        return []
    lines = text.split('\n')
    result = []
    for line in lines:
        line_lower = line.lower()
        if any(green_word.lower() in line_lower for green_word in GREEN_WORDS):
            if not any(stop_phrase.lower() in line_lower for stop_phrase in STOP_PHRASES):
                if line.strip():
                    result.append(line.strip())
    return result

def send_via_bot(text):
    url = f"https://api.telegram.org/bot{MONITORING_BOT_TOKEN}/sendMessage"
    users = load_json(USERS_FILE, [])
    for user_id in users:
        try:
            requests.post(url, json={"chat_id": user_id, "text": text}, timeout=3, proxies={"http": None, "https": None})
        except:
            pass

async def update_users_from_bot():
    url = f"https://api.telegram.org/bot{MONITORING_BOT_TOKEN}/getUpdates"
    try:
        resp = requests.get(url, timeout=5, proxies={"http": None, "https": None})
        data = resp.json()
        if data["ok"]:
            current_users = set(load_json(USERS_FILE, []))
            new_users = set()
            for update in data["result"]:
                if "message" in update and "from" in update["message"]:
                    chat_id = str(update["message"]["from"]["id"])
                    new_users.add(chat_id)
            added = new_users - current_users
            if added:
                all_users = list(current_users.union(new_users))
                save_json(USERS_FILE, all_users)
                for uid in added:
                    send_via_bot("🤖 Вы подписались на уведомления о выгодных позициях.")
    except:
        pass

async def main():
    client = TelegramClient('session_' + PHONE_NUMBER.replace('+', ''), API_ID, API_HASH)
    await client.start(phone=PHONE_NUMBER)
    print(f"✓ Авторизация {PHONE_NUMBER}")
    
    await update_users_from_bot()
    sent = load_json(SENT_FILE, {})
    
    last_id = 0
    
    while True:
        try:
            await update_users_from_bot()
            await client.send_message(BOT_TARGET, "🛒 Товары")
            print(f"[{datetime.now().strftime('%H:%M:%S')}] Команда отправлена, ждём ответ 30 сек...")
            
            start_wait = datetime.now(timezone.utc)
            response = None
            while (datetime.now(timezone.utc) - start_wait).total_seconds() < 30:
                async for message in client.iter_messages(BOT_TARGET, limit=1):
                    if message.out or message.id <= last_id:
                        continue
                    if message.text:
                        response = message.text
                        last_id = message.id
                        break
                if response:
                    break
                await asyncio.sleep(1)
            
            if response:
                lines = filter_lines(response)
                current = {}
                for line in lines:
                    key, qty = parse_position(line)
                    current[key] = qty
                
                old_keys = set(sent.keys())
                new_keys = set(current.keys())
                
                for key in new_keys - old_keys:
                    msg = f"🟢 Появилось: {key} | {current[key]} шт"
                    send_via_bot(msg)
                    print(f"📤 Появилось: {key} | {current[key]} шт")
                    sent[key] = current[key]
                
                for key in old_keys - new_keys:
                    msg = f"🔴 Пропало: {key}"
                    send_via_bot(msg)
                    print(f"📉 Пропало: {key}")
                    del sent[key]
                
                for key in new_keys & old_keys:
                    if current[key] != sent[key]:
                        msg = f"🟡 Изменилось количество: {key}\nБыло: {sent[key]} шт → Стало: {current[key]} шт"
                        send_via_bot(msg)
                        print(f"📊 Изменение: {key}: {sent[key]} -> {current[key]}")
                        sent[key] = current[key]
                
                if not (new_keys - old_keys or old_keys - new_keys):
                    changed = any(current[key] != sent[key] for key in new_keys & old_keys)
                    if not changed:
                        print("Новых позиций нет")
                
                save_json(SENT_FILE, sent)
            else:
                print("Ответ не получен за 30 секунд")
        
        except Exception as e:
            print(f"✗ Ошибка: {e}")
        
        await asyncio.sleep(30)

if __name__ == '__main__':
    asyncio.run(main())