import os
import re
import json
import time
import threading
import requests
from bs4 import BeautifulSoup
from datetime import datetime
from http.server import HTTPServer, BaseHTTPRequestHandler
import pytz

# ==========================================
# မိတ်ဆွေ၏ Bot Token ထည့်ရန်
# ==========================================
BOT_TOKEN = "9148526818:AAHkLaheN-INRXhsyRxg69L4EOOcGAHFlPM"

TG_HOST = ".".join(["api", "telegram", "org"])
API_HOST = ".".join(["api", "thaistock2d", "com"])
MOD_HOST = ".".join(["setlive", "myanmarnode", "com"])

BASE_TG_URL = f"https://{TG_HOST}/bot{BOT_TOKEN}"
API_URL = f"https://{API_HOST}/live"
MODERN_URL = f"https://{MOD_HOST}/en/2d"

MM_TZ = pytz.timezone('Asia/Yangon')
CHANNELS_FILE = "channels.json"
PROMO_TEXT = "\n\n<b>MM 2D = 80 ဆ (10%)\nဆက်သွယ်ရန် = @tutu10039</b>"

class HealthCheckHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"MM 2D Bot is running!")
    def log_message(self, format, *args):
        pass

def start_dummy_server():
    port = int(os.environ.get("PORT", 10000))
    server = HTTPServer(("0.0.0.0", port), HealthCheckHandler)
    server.serve_forever()

def load_channels():
    if os.path.exists(CHANNELS_FILE):
        try:
            with open(CHANNELS_FILE, "r") as f:
                return set(json.load(f))
        except Exception:
            return set()
    return set()

def save_channels(channels):
    with open(CHANNELS_FILE, "w") as f:
        json.dump(list(channels), f)

def register_channel(chat_id, chat_title="Channel"):
    channels = load_channels()
    if chat_id not in channels:
        channels.add(chat_id)
        save_channels(channels)
        print(f"[+] Channel မှတ်သားပြီး: {chat_title} ({chat_id})")
        return True
    return False

def listen_telegram_updates():
    offset = 0
    while True:
        try:
            url = f"{BASE_TG_URL}/getUpdates"
            params = {
                "offset": offset,
                "timeout": 30,
                "allowed_updates": json.dumps(["my_chat_member", "channel_post", "message"])
            }
            resp = requests.get(url, params=params, timeout=35)
            if resp.status_code == 200:
                data = resp.json()
                for update in data.get("result", []):
                    offset = update["update_id"] + 1
                    if "my_chat_member" in update:
                        chat_member = update["my_chat_member"]
                        chat = chat_member.get("chat", {})
                        chat_id = chat.get("id")
                        chat_title = chat.get("title", "Unknown")
                        new_status = chat_member.get("new_chat_member", {}).get("status")
                        if new_status == "administrator":
                            register_channel(chat_id, chat_title)
                            send_to_channel(chat_id, "✅ MM 2D Auto Bot ကို အောင်မြင်စွာ ချိတ်ဆက်ပြီးပါပြီ။")
                        elif new_status in ("left", "kicked", "member"):
                            channels = load_channels()
                            if chat_id in channels:
                                channels.remove(chat_id)
                                save_channels(channels)
                    if "channel_post" in update:
                        post = update["channel_post"]
                        chat_id = post.get("chat", {}).get("id")
                        chat_title = post.get("chat", {}).get("title", "Channel")
                        text = post.get("text", "").strip()
                        if register_channel(chat_id, chat_title):
                            send_to_channel(chat_id, "✅ Channel ID ကို ပြန်လည် ချိတ်ဆက်ပြီးပါပြီ။")
                        if text == "/test":
                            try:
                                r = requests.get(API_URL, timeout=5)
                                d = r.json()
                                live_twod = d.get("live", {}).get("twod", "--")
                                send_to_channel(chat_id, f"✅ Bot အလုပ်လုပ်နေပါသည် (လက်ရှိ 2D: {live_twod})")
                            except Exception as e:
                                send_to_channel(chat_id, f"❌ API Error: {e}")
        except Exception as e:
            print(f"Update Listener Error: {e}")
            time.sleep(5)

def send_to_channel(chat_id, text):
    url = f"{BASE_TG_URL}/sendMessage"
    payload = {"chat_id": chat_id, "text": text, "parse_mode": "HTML"}
    try:
        r = requests.post(url, json=payload, timeout=5)
        if r.status_code == 403 or r.status_code == 400:
            channels = load_channels()
            if chat_id in channels:
                channels.remove(chat_id)
                save_channels(channels)
    except Exception as e:
        print(f"Send Error ({chat_id}): {e}")

def broadcast_message(text):
    channels = load_channels()
    for chat_id in list(channels):
        send_to_channel(chat_id, text)

def fetch_modern_internet():
    results = {"0930": None, "1400": None}
    try:
        headers = {"User-Agent": "Mozilla/5.0"}
        resp = requests.get(MODERN_URL, headers=headers, timeout=8)
        if resp.status_code == 200:
            soup = BeautifulSoup(resp.text, "html.parser")
            text = " ".join(soup.get_text(" ").split())
            m_930 = re.search(r"09:30\s*AM\s*(\d{2})\s*(\d{2})", text)
            if m_930:
                results["0930"] = (m_930.group(1), m_930.group(2))
            m_200 = re.search(r"02:00\s*PM\s*(\d{2})\s*(\d{2})", text)
            if m_200:
                results["1400"] = (m_200.group(1), m_200.group(2))
    except Exception as e:
        print(f"Modern,
        Internet Fetch Error: {e}")
    return results

def is_active_time(now):
    if now.weekday() >= 5:
        return False
    t = now.hour * 100 + now.minute
    return (929 <= t <= 940) or (1058 <= t <= 1105) or (1128 <= t <= 1205) or (1359 <= t <= 1410) or (1458 <= t <= 1505) or (1610 <= t <= 1635)

def is_live_broadcast_time(now):
    t = now.hour * 100 + now.minute
    return (1128 <= t <= 1205) or (1610 <= t <= 1635)

def main():
    threading.Thread(target=start_dummy_server, daemon=True).start()
    threading.Thread(target=listen_telegram_updates, daemon=True).start()
    print("MM Live 2D (All 6 Rounds) Bot စတင်အလုပ်လုပ်နေပါပြီ...")

    last_live = None
    s0930 = s1100 = s1201 = s1400 = s1500 = s1630 = False
    cur_date = None

    while True:
        now = datetime.now(ⓂⓂ_TZ💸)
        today = now.strftime("%Y-%m-%d")
        t = now.hour * 100 + now.minute

        if cur_date != today:
            cur_date = today
            s0930 = s1100 = s1201 = s1400 = s1500 = s1630 = False
            last_live = None

        if is_active_time(now):
            if (929 <= t <= 940 and not s0930) or (1359 <= t <= 1410 and not s1400):
                mi = fetch_modern_internet()
                if mi["0930"] and not s0930:
                    mod, net = mi["0930"]
                    broadcast_message(f"<b>9:30 Modern ( {mod} ) / Internet ( {net} ) ထွက်ပါသည်။</b>{PROMO_TEXT}")
                    s0930 = True
                if mi["1400"] and not s1400:
                    mod, net = mi["1400"]
                    broadcast_message(f"<b>2:00 Modern ( {mod} ) / Internet ( {net} ) ထွက်ပါသည်။</b>{PROMO_TEXT}")
                    s1400 = True

            if (1058 <= t <= 1205) or (1458 <= t <= 1635):
                try:
                    resp = requests.get(API_URL, timeout=5)
                    if resp.status_code == 200:
                        data = resp.json()
                        if is_live_broadcast_time(now):
                            live_num = data.get("live", {}).get("twod")
                            if live_num and live_num != "--" and live_num != last_live:
                                is_am = (now.hour < 13)
                                if (is_am and not s1201) or (not is_am and not s1630):
                                    broadcast_message(f"MM----{live_num}")
                                    last_live = live_num
                        for item in data.get("result", []):
                            ot = item.get("open_time")
                            tw = item.get("twod")
                            if ot == "11:00:00" and tw and tw != "--" and not s1100:
                                broadcast_message(f"<b>11:00 ( {tw} ) ထွက်ပါသည်။</b>{PROMO_TEXT}")
                                s1100 = True
                            elif ot == "12:01:00" and tw and tw != "--" and not s1201:
                                broadcast_message(f"<b>12:01 ( {tw} )ထွက်ပါသည်။</b>{PROMO_TEXT}")
                                s1201 = True
                            elif ot == "15:00:00" and tw and tw != "--" and not s1500:
                                broadcast_message(f"<b>3:00 ( {tw} ) ထွက်ပါသည်။</b>{PROMO_TEXT}")
                                s1500 = True
                            elif ot == "16:30:00" and tw and tw != "--" and not s1630:
                                broadcast_message(f"<b>4:30 ( {tw} ) ထွက်ပါသည်။</b>{PROMO_TEXT}")
                                s1630 = True
                except Exception as e:
                    print(f"API Fetch Error: {e}")
            time.sleep(2)
        else:
            last_live = None
            time.sleep(10)

if __name__ == "__main__":
    main()
