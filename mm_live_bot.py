import os
import json
import time
import threading
import requests
from datetime import datetime
import pytz

# ==========================================
# မိတ်ဆွေ၏ Bot Token တစ်ခုတည်းသာ ထည့်ရန်
# ==========================================
BOT_TOKEN = "9148526818:AAHkLaheN-INRXhsyRxg69L4EOOcGAHFlPM"

BASE_TG_URL = f"https://telegram.org{BOT_TOKEN}"
API_URL = "https://api.thaistock2d.com/live"
MM_TZ = pytz.timezone('Asia/Yangon')
CHANNELS_FILE = "channels.json"

# ==========================================
# Channel ID များကို Auto မှတ်သား/ဖျက်သိမ်းသည့် အပိုင်း
# ==========================================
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
    """Bot ကို Channel များတွင် Admin ခန့်/ဖြုတ် လုပ်သည်ကို အမြဲစောင့်ကြည့်မည်"""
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
                    
                    # Bot ၏ Admin အခြေအနေ ပြောင်းလဲမှုကို စစ်ဆေးခြင်း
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
                        elif new_status in ["left", "kicked", "member"]:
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
        # အကယ်၍ Bot ကို Channel မှ Kick/Ban လုပ်ထားပါက စာရင်းမှ ဖျက်မည်
        if r.status_code in [403, 400]:
            channels = load_channels()
            if chat_id in channels:
                channels.remove(chat_id)
                save_channels(channels)
    except Exception as e:
        print(f"Send Error ({chat_id}): {e}")

def broadcast_message(text):
    """Admin ပေးထားသော Channel အားလုံးသို့ စာပို့မည်"""
    channels = load_channels()
    for chat_id in list(channels):
        send_to_channel(chat_id, text)

# ==========================================
# 2D ဂဏန်းနှင့် မှန်ခြစ်အချိန် စစ်ဆေးသည့် အပိုင်း
# ==========================================
def is_active_time(now):
    if now.weekday() >= 5:  # စနေ၊ တနင်္ဂနွေ ပိတ်ရက်
        return False
    current_time = now.hour * 100 + now.minute
    morning = (1128 <= current_time <= 1205)
    evening = (1620 <= current_time <= 1635)
    return morning or evening

def main():
    # Channel Admin အသစ်များကို နောက်ကွယ်မှ စောင့်ကြည့်ရန် Thread ဖွင့်ခြင်း
    threading.Thread(target=listen_telegram_updates, daemon=True).start()
    print("MM Live 2D Multi-Channel Bot စတင်အလုပ်လုပ်နေပါပြီ...")

    last_live_number = None
    sent_1201_today = False
    sent_1630_today = False
    current_date = None

    while True:
        now = datetime.now(MM_TZ)
        today_str = now.strftime("%Y-%m-%d")

        # နေ့သစ်ကူးတိုင်း အတည်ပြုမှတ်တမ်းများကို Reset ချမည်
        if current_date != today_str:
            current_date = today_str
            sent_1201_today = False
            sent_1630_today = False
            last_live_number = None

        if is_active_time(now):
            try:
                response = requests.get(API_URL, timeout=5)
                if response.status_code == 200:
                    data = response.json()
                    
                    # ၁။ ပြောင်းလဲနေသော Live ဂဏန်း စစ်ဆေးခြင်း
                    live_num = data.get("live", {}).get("twod")
                    if live_num and live_num != "--" and live_num != last_live_number:
                        # မှန်ခြစ်ထွက်ပြီးသား အချိန်ဖြစ်နေလျှင် Live ဂဏန်း ထပ်မပို့တော့ပါ
                        is_morning = (now.hour < 13)
                        if (is_morning and not sent_1201_today) or (not is_morning and not sent_1630_today):
                            broadcast_message(f"MM=={live_num}")
                            print(f"[{now.strftime('%H:%M:%S')}] Live Sent: MM=={live_num}")
                            last_live_number = live_num

                    # ၂။ မှန်ခြစ် (အတည်ပြု) ထွက်ဂဏန်း စစ်ဆေးခြင်း
                    results = data.get("result", [])
                    for item in results:
                        open_time = item.get("open_time")
                        twod = item.get("twod")
                        
                        # မနက် 12:01 မှန်ခြစ် စစ်ဆေးခြင်း
                        if open_time == "12:01:00" and twod and twod != "--" and not sent_1201_today:
                            msg = f"12:01 ( {twod} )ထွက်ပါသည်။"
                            broadcast_message(msg)
                            print(f"[{now.strftime('%H:%M:%S')}] Final Sent: {msg}")
                            sent_1201_today = True

                        # ညနေ 4:30 မှန်ခြစ် စစ်ဆေးခြင်း
                        if open_time == "16:30:00" and twod and twod != "--" and not sent_1630_today:
                            msg = f"4:30 ( {twod} ) ထွက်ပါသည်။"
                            broadcast_message(msg)
                            print(f"[{now.strftime('%H:%M:%S')}] Final Sent: {msg}")
                            sent_1630_today = True

            except Exception as e:
                print(f"API Fetch Error: {e}")

            time.sleep(2)
        else:
            last_live_number = None
            time.sleep(10)

if __name__ == "__main__":
    main()
