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

BASE_TG_URL = "https://" + "api.telegram.org" + "/bot" + BOT_TOKEN
API_URL = "https://" + "api.thaistock2d.com" + "/live"
MODERN_URL = "https://" + "setlive.myanmarnode.com" + "/en/2d"
MM_TZ = pytz.timezone('Asia/Yangon')
CHANNELS_FILE = "channels.json"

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

def listen_telegram_updates():
    offset = 0
    while True:
        try:
            url = f"{BASE_TG_URL}/getUpdates"
            params = {
                "offset": offset,
                "timeout": 30,
                "allowed_updates": json.dumps(["my_chat_member", "message"])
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
                        
                        channels = load_channels()
                        if new_status == "administrator":
                            channels.add(chat_id)
                            save_channels(channels)
                            print(f"[+] Channel အသစ်ထည့်ပြီး: {chat_title} ({chat_id})")
                            send_to_channel(chat_id, "✅ MM 2D Auto Bot ကို အောင်မြင်စွာ ချိတ်ဆက်ပြီးပါပြီ။")
                        elif new_status in ("left", "kicked", "member"):
                            if chat_id in channels:
                                channels.remove(chat_id)
                                save_channels(channels)
                                print(f"[-] Channel မှ ဖယ်ရှားခံရသည်: {chat_title} ({chat_id})")
        except Exception as e:
            print(f"Update Listener Error: {e}")
            time.sleep(5)

def send_to_channel(chat_id, text):
    url = f"{BASE_TG_URL}/sendMessage"
    payload = {"chat_id": chat_id, "text": text}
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
    """SetLive မှ 09:30 AM နှင့် 02:00 PM Modern/Internet ဂဏန်းများ ဆွဲယူရန်"""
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
        print(f"Modern/Internet Fetch Error: {e}")
    return results

def is_active_time(now):
    if now.weekday() >= 5:
        return False
    current_time = now.hour * 100 + now.minute
    s_0930 = (929 <= current_time <= 940)
    s_1100 = (1058 <= current_time <= 1105)
    s_1201 = (1128 <= current_time <= 1205)
    s_1400 = (1359 <= current_time <= 1410)
    s_1500 = (1458 <= current_time <= 1505)
    s_1630 = (1620 <= current_time <= 1635)
    return s_0930 or s_1100 or s_1201 or s_1400 or s_1500 or s_1630

def is_live_broadcast_time(now):
    current_time = now.hour * 100 + now.minute
    morning_live = (1128 <= current_time <= 1205)
    evening_live = (1620 <= current_time <= 1635)
    return morning_live or evening_live

def main():
    threading.Thread(target=start_dummy_server, daemon=True).start()
    threading.Thread(target=listen_telegram_updates, daemon=True).start()
    print("MM Live 2D (All 6 Rounds) Bot စတင်အလုပ်လုပ်နေပါပြီ...")

    last_live_number = None
    sent_0930_today = False
    sent_1100_today = False
    sent_1201_today = False
    sent_1400_today = False
    sent_1500_today = False
    sent_1630_today = False
    current_date = None

    while True:
        now = datetime.now(MM_TZ)
        today_str = now.strftime("%Y-%m-%d")
        current_time = now.hour * 100 + now.minute

        if current_date != today_str:
            current_date = today_str
            sent_0930_today = False
            sent_1100_today = False
            sent_1201_today = False
            sent_1400_today = False
            sent_1500_today = False
            sent_1630_today = False
            last_live_number = None

        if is_active_time(now):
            # ၁။ 9:30 AM နှင့် 2:00 PM Modern / Internet စစ်ဆေးခြင်း
            if (929 <= current_time <= 940 and not sent_0930_today) or (1359 <= current_time <= 1410 and not sent_1400_today):
                mi_data = fetch_modern_internet()
                if mi_data["0930"] and not sent_0930_today:
                    mod, net = mi_data["0930"]
                    msg = f"9:30 Modern ( {mod} ) / Internet ( {net} ) ထွက်ပါသည်။"
                    broadcast_message(msg)
                    print(f"[{now.strftime('%H:%M:%S')}] Sent: {msg}")
                    sent_0930_today = True

                if mi_data["1400"] and not sent_1400_today:
                    mod, net = mi_data["1400"]
                    msg = f"2:00 Modern ( {mod} ) / Internet ( {net} ) ထွက်ပါသည်။"
                    broadcast_message(msg)
                    print(f"[{now.strftime('%H:%M:%S')}] Sent: {msg}")
                    sent_1400_today = True

            # ၂။ 11:00, 12:01, 3:00 (15:00), 4:30 (16:30) SET ဂဏန်းများ စစ်ဆေးခြင်း
            if (1058 <= current_time <= 1205) or (1458 <= current_time <= 1635):
                try:
                    response = requests.get(API_URL, timeout=5)
                    if response.status_code == 200:
                        data = response.json()
                        
                        if is_live_broadcast_time(now):
                            live_num = data.get("live", {}).get("twod")
                            if live_num and live_num != "--" and live_num != last_live_number:
                                is_morning = (now.hour < 13)
                                if (is_morning and not sent_1201_today) or (not is_morning and not sent_1630_today):
                                    broadcast_message(f"MM=={live_num}")
                                    print(f"[{now.strftime('%H:%M:%S')}] Live Sent: MM=={live_num}")
                                    last_live_number = live_num

                        results = data.get("result", [])
                        for item in results:
                            open_time = item.get("open_time")
                            twod = item.get("twod")
                            
                            if open_time == "11:00:00" and twod and twod != "--" and not sent_1100_today:
                                msg = f"11:00 ( {twod} ) ထွက်ပါသည်။"
                                broadcast_message(msg)
                                sent_1100_today = True

                            if open_time == "12:01:00" and twod and twod != "--" and not sent_1201_today:
                                msg = f"12:01 ( {twod} )ထွက်ပါသည်။"
                                broadcast_message(msg)
                                sent_1201_today = True

                            if open_time == "15:00:00" and twod and twod != "--" and not sent_1500_today:
                                msg = f"3:00 ( {twod} ) ထွက်ပါသည်။"
                                broadcast_message(msg)
                                sent_1500_today = True

                            if open_time == "16:30:00" and twod and twod != "--" and not sent_1630_today:
                                msg = f"4:30 ( {twod} ) ထွက်ပါသည်။"
                                broadcast_message(msg)
                                sent_1630_today = True

                except Exception as e:
                    print(f"API Fetch Error: {e}")

            time.sleep(2)
        else:
            last_live_number = None
            time.sleep(10)

if __name__ == "__main__":
    main()
