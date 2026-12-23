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
MM_ICON = "\u24c2\ufe0f\u24c2\ufe0f"
MONEY_ICON = "\U0001f4b8"

class HealthCheckHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"OK")
    def log_message(self, format, *args):
        pass

def start_dummy_server():
    port = int(os.environ.get("PORT", 10000))
    HTTPServer(("0.0.0.0", port), HealthCheckHandler).serve_forever()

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

def register_channel(chat_id):
    channels = load_channels()
    if chat_id not in channels:
        channels.add(chat_id)
        save_channels(channels)
        return True
    return False

def send_to_channel(chat_id, text):
    url = f"{BASE_TG_URL}/sendMessage"
    payload = {"chat_id": chat_id, "text": text, "parse_mode": "HTML"}
    try:
        r = requests.post(url, json=payload, timeout=5)
        if r.status_code in (400, 403):
            channels = load_channels()
            if chat_id in channels:
                channels.remove(chat_id)
                save_channels(channels)
    except Exception as e:
        print(f"Send Error: {e}")

def broadcast_message(text):
    for cid in list(load_channels()):
        send_to_channel(cid, text)

def fetch_modern_internet():
    res = {"0930": None, "1400": None}
    try:
        r = requests.get(MODERN_URL, headers={"User-Agent": "Mozilla/5.0"}, timeout=8)
        if r.status_code == 200:
            txt = " ".join(BeautifulSoup(r.text, "html.parser").get_text(" ").split())
            m1 = re.search(r"09:30\s*AM\s*(\d{2})\s*(\d{2})", txt)
            m2 = re.search(r"02:00\s*PM\s*(\d{2})\s*(\d{2})", txt)
            if m1: res["0930"] = (m1.group(1), m1.group(2))
            if m2: res["1400"] = (m2.group(1), m2.group(2))
    except Exception as e:
        print(f"Modern Error: {e}")
    return res

def send_all_today_results(chat_id):
    lines = []
    mi = fetch_modern_internet()
    if mi["0930"]:
        lines.append(f"<b>9:30 Modern ( {mi['0930'][0]} ) / Internet ( {mi['0930'][1]} ) ထွက်ပါသည်။</b>")
    if mi["1400"]:
        lines.append(f"<b>2:00 Modern ( {mi['1400'][0]} ) / Internet ( {mi['1400'][1]} ) ထွက်ပါသည်။</b>")
    try:
        r = requests.get(API_URL, timeout=5)
        if r.status_code == 200:
            labels = {"11:00:00": "11:00", "12:01:00": "12:01", "15:00:00": "3:00", "16:30:00": "4:30"}
            for item in r.json().get("result", []):
                ot, tw = item.get("open_time"), item.get("twod")
                if ot in labels and tw and tw != "--":
                    lines.append(f"<b>{labels[ot]} ( {tw} ) ထွက်ပါသည်။</b>")
    except Exception as e:
        print(f"API Error: {e}")
    if lines:
        send_to_channel(chat_id, "\n".join(lines) + PROMO_TEXT)
    else:
        send_to_channel(chat_id, "လက်ရှိ ထွက်ဂဏန်း မရှိသေးပါ။")

def listen_telegram_updates():
    offset = 0
    while True:
        try:
            params = {"offset": offset, "timeout": 30, "allowed_updates": json.dumps(["my_chat_member", "channel_post"])}
            resp = requests.get(f"{BASE_TG_URL}/getUpdates", params=params, timeout=35)
            if resp.status_code == 200:
                for u in resp.json().get("result", []):
                    offset = u["update_id"] + 1
                    if "my_chat_member" in u:
                        cm = u["my_chat_member"]
                        cid = cm.get("chat", {}).get("id")
                        st = cm.get("new_chat_member", {}).get("status")
                        if st == "administrator":
                            register_channel(cid)
                            send_to_channel(cid, "MM 2D Auto Bot ကို ချိတ်ဆက်ပြီးပါပြီ။")
                        elif st in ("left", "kicked", "member"):
                            ch = load_channels()
                            if cid in ch: ch.remove(cid); save_channels(ch)
                    if "channel_post" in u:
                        p = u["channel_post"]
                        cid = p.get("chat", {}).get("id")
                        txt = p.get("text", "").strip()
                        if register_channel(cid):
                            send_to_channel(cid, "Channel ID ကို ပြန်လည် ချိတ်ဆက်ပြီးပါပြီ။")
                        if txt == "/test":
                            try:
                                tw = requests.get(API_URL, timeout=5).json().get("live", {}).get("twod", "--")
                                send_to_channel(cid, f"Bot အလုပ်လုပ်နေပါသည် ({MM_ICON}---{tw}{MONEY_ICON})")
                            except Exception as e:
                                send_to_channel(cid, f"Error: {e}")
                        elif txt == "/now":
                            send_all_today_results(cid)
        except Exception:
            time.sleep(5)

def main():
    threading.Thread(target=start_dummy_server, daemon=True).start()
    threading.Thread(target=listen_telegram_updates, daemon=True).start()
    last_live = None
    s0930 = s1100 = s1201 = s1400 = s1500 = s1630 = False
    cur_date = None

    while True:
        hm = now.hour * 60 + now.minute
        if not ((715 <= hm <= 722) or (975 <= hm <= 991)): await asyncio.sleep(5); continue

        now = datetime.now(MM_TZ)
        today = now.strftime("%Y-%m-%d")
        t = now.hour * 100 + now.minute

        if cur_date != today:
            cur_date = today
            s0930 = s1100 = s1201 = s1400 = s1500 = s1630 = False
            last_live = None

        if now.weekday() < 5 and ((929 <= t <= 940) or (1058 <= t <= 1205) or (1359 <= t <= 1410) or (1458 <= t <= 1635)):
            if (929 <= t <= 940 and not s0930) or (1359 <= t <= 1410 and not s1400):
                mi = fetch_modern_internet()
                if mi["0930"] and not s0930:
                    broadcast_message(f"<b>9:30 Modern ( {mi['0930'][0]} ) / Internet ( {mi['0930'][1]} ) ထွက်ပါသည်။</b>{PROMO_TEXT}")
                    s0930 = True
                if mi["1400"] and not s1400:
                    broadcast_message(f"<b>2:00 Modern ( {mi['1400'][0]} ) / Internet ( {mi['1400'][1]} ) ထွက်ပါသည်။</b>{PROMO_TEXT}")
                    s1400 = True

            if (1058 <= t <= 1205) or (1458 <= t <= 1635):
                try:
                    resp = requests.get(API_URL, timeout=5)
                    if resp.status_code == 200:
                        data = resp.json()
                        if (1128 <= t <= 1205) or (1610 <= t <= 1635):
                            tw = data.get("live", {}).get("twod")
                            if tw and tw != "--" and tw != last_live:
                                if (now.hour < 13 and not s1201) or (now.hour >= 13 and not s1630):
                                    broadcast_message(f"{MM_ICON}---{tw}{MONEY_ICON}")
                                    last_live = tw
                        for item in data.get("result", []):
                            ot, tw = item.get("open_time"), item.get("twod")
                            if ot == "11:00:00" and tw and tw != "--" and not s1100:
                                broadcast_message(f"<b>11:00 ( {tw} ) ထွက်ပါသည်။</b>{PROMO_TEXT}"); s1100 = True
                            elif ot == "12:01:00" and tw and tw != "--" and not s1201:
                                broadcast_message(f"<b>12:01 ( {tw} )ထွက်ပါသည်။</b>{PROMO_TEXT}"); s1201 = True
                            elif ot == "15:00:00" and tw and tw != "--" and not s1500:
                                broadcast_message(f"<b>3:00 ( {tw} ) ထွက်ပါသည်။</b>{PROMO_TEXT}"); s1500 = True
                            elif ot == "16:30:00" and tw and tw != "--" and not s1630:
                                broadcast_message(f"<b>4:30 ( {tw} ) ထွက်ပါသည်။</b>{PROMO_TEXT}"); s1630 = True
                except Exception as e:
                    print(f"API Error: {e}")
            time.sleep(2)
        else:
            last_live = None
            time.sleep(10)

if __name__ == "__main__":
    main()
