import cv2
import mediapipe as mp
import serial
import serial.tools.list_ports
import math
import time
import json
import os
import threading
import urllib.request
import urllib.error
from datetime import datetime, timezone

# =============================================================
#  Hand Controller + Arduino LED + Supabase Logger
#  - นิ้วโป้ง (landmark 4) กับ นิ้วชี้ (landmark 8)
#  - ห่างกัน  → LED สว่างมาก  (PWM สูง / 100%)
#  - ชิดกัน  → LED สว่างน้อย (PWM ต่ำ / 0%)
#  - ส่งค่า analog 0-255 ไปยัง Arduino Uno
#  - ส่งค่า 0-100% + เวลา ไปยังฐานข้อมูล Supabase
# =============================================================

# --- โหลดการตั้งค่า Supabase ---
CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "supabase_config.json")

def load_supabase_config():
    """โหลดค่า Supabase URL และ Key จากไฟล์ supabase_config.json"""
    if not os.path.exists(CONFIG_PATH):
        return None
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            cfg = json.load(f)
        url = cfg.get("supabase_url", "").strip().rstrip("/")
        key = cfg.get("supabase_key", "").strip()
        table = cfg.get("table_name", "led_logs").strip()
        interval = float(cfg.get("send_interval_sec", 1.0))
        if not url or not key or "YOUR_PROJECT_ID" in url or "YOUR_SUPABASE_ANON_KEY" in key:
            return None
        return {"url": url, "key": key, "table": table, "interval": interval}
    except Exception as e:
        print(f"อ่านไฟล์ supabase_config.json ไม่สำเร็จ: {e}")
        return None

supabase_cfg = load_supabase_config()
if supabase_cfg:
    print(f">>> เชื่อมต่อ Supabase: {supabase_cfg['url']} (ตาราง {supabase_cfg['table']}) <<<")
else:
    print("ยังไม่ได้ตั้งค่า Supabase ใน supabase_config.json — จะข้ามการส่งข้อมูลขึ้นคลาวด์")

def send_to_supabase_async(cfg, percent_val, pwm_val):
    """ส่งข้อมูลความสว่าง (%) และเวลาไปยัง Supabase แบบไม่บล็อกหน้าจอกล้อง"""
    def _worker():
        endpoint = f"{cfg['url']}/rest/v1/{cfg['table']}"
        payload = json.dumps({
            "brightness_percent": percent_val,
            "pwm_value": pwm_val,
            "created_at": datetime.now(timezone.utc).isoformat()
        }).encode("utf-8")
        req = urllib.request.Request(
            endpoint,
            data=payload,
            method="POST",
            headers={
                "apikey": cfg["key"],
                "Authorization": f"Bearer {cfg['key']}",
                "Content-Type": "application/json",
                "Prefer": "return=minimal"
            }
        )
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                if resp.status not in (200, 201, 204):
                    print(f"Supabase status: {resp.status}")
        except urllib.error.HTTPError as e:
            print(f"Supabase HTTP error: {e.code} {e.read().decode('utf-8', errors='ignore')}")
        except Exception as e:
            print(f"Supabase error: {e}")

    threading.Thread(target=_worker, daemon=True).start()

# --- ค้นหาและเชื่อมต่อ Arduino อัตโนมัติ ---
def find_arduino():
    """ค้นหาพอร์ต Arduino อัตโนมัติ"""
    ports = serial.tools.list_ports.comports()
    for port in ports:
        desc = (port.description + " " + (port.manufacturer or "")).lower()
        if any(keyword in desc for keyword in ["arduino", "ch340", "cp210", "ftdi", "usb-serial", "usb serial"]):
            return port.device, port.description
    if ports:
        return ports[0].device, ports[0].description
    return None, None

print("--- กำลังเชื่อมต่อ Arduino ---")
port_name, port_desc = find_arduino()
ser = None

if port_name:
    print(f"เจออุปกรณ์ {port_name} -> {port_desc}")
    try:
        ser = serial.Serial(port_name, 9600, timeout=1)
        time.sleep(2)  # รอ Arduino reset
        print(f">>> เปิดใช้พอร์ต: {port_name} <<<")
    except Exception as e:
        print(f"เปิดพอร์ตไม่ได้: {e}")
        ser = None
else:
    print("ไม่พบ Arduino — โปรแกรมจะทำงานแบบไม่ส่งค่า (แสดงผลบนจออย่างเดียว)")

# --- ตั้งค่า MediaPipe Hands ---
mp_hands = mp.solutions.hands
mp_drawing = mp.solutions.drawing_utils
mp_drawing_styles = mp.solutions.drawing_styles

hands = mp_hands.Hands(
    static_image_mode=False,
    max_num_hands=1,
    min_detection_confidence=0.7,
    min_tracking_confidence=0.6
)

# --- เปิดกล้อง ---
cap = cv2.VideoCapture(0)
cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

print("เริ่มทำงาน... กด 'q' เพื่อออก")

# ค่าคงที่สำหรับคำนวณ
MIN_DIST = 20    # ระยะพิกเซลขั้นต่ำ (นิ้วชิดกัน)
MAX_DIST = 200   # ระยะพิกเซลสูงสุด (นิ้วห่างกัน)
last_supabase_send = 0.0

while cap.isOpened():
    success, image = cap.read()
    if not success:
        continue

    # กลับภาพซ้าย-ขวาเหมือนกระจกก่อนประมวลผล เพื่อให้ตัวหนังสือไม่กลับด้าน
    image = cv2.flip(image, 1)
    h, w, _ = image.shape

    # แปลงสี BGR → RGB สำหรับ MediaPipe
    image.flags.writeable = False
    image_rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
    results = hands.process(image_rgb)
    image.flags.writeable = True

    brightness = 0  # ค่า PWM เริ่มต้น (0-255)
    percent = 0

    if results.multi_hand_landmarks:
        for hand_landmarks in results.multi_hand_landmarks:
            # วาดโครงกระดูกมือ
            mp_drawing.draw_landmarks(
                image,
                hand_landmarks,
                mp_hands.HAND_CONNECTIONS,
                mp_drawing_styles.get_default_hand_landmarks_style(),
                mp_drawing_styles.get_default_hand_connections_style()
            )

            # Landmark 4 = ปลายนิ้วโป้ง, Landmark 8 = ปลายนิ้วชี้
            thumb_tip = hand_landmarks.landmark[4]
            index_tip = hand_landmarks.landmark[8]

            x1, y1 = int(thumb_tip.x * w), int(thumb_tip.y * h)
            x2, y2 = int(index_tip.x * w), int(index_tip.y * h)

            distance = math.hypot(x2 - x1, y2 - y1)

            # แปลงระยะห่าง → ค่า PWM (0-255) และ เปอร์เซ็นต์ (0-100%)
            brightness = int(max(0, min(255,
                (distance - MIN_DIST) / (MAX_DIST - MIN_DIST) * 255
            )))
            percent = int(round(brightness / 255 * 100))

            # วาดจุดปลายนิ้วและเส้นเชื่อม
            cv2.circle(image, (x1, y1), 12, (0, 255, 0), cv2.FILLED)
            cv2.circle(image, (x2, y2), 12, (0, 255, 0), cv2.FILLED)
            cv2.line(image, (x1, y1), (x2, y2), (255, 0, 255), 3)

            cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
            color = (0, 255, 0) if distance > 50 else (0, 0, 255)
            cv2.circle(image, (cx, cy), 10, color, cv2.FILLED)

    # --- ส่วนแสดงผลกราฟิก (UI) ---
    bar_x, bar_y, bar_w, bar_h = 50, 150, 30, 250
    cv2.rectangle(image, (bar_x, bar_y), (bar_x + bar_w, bar_y + bar_h), (200, 200, 200), 2)
    fill_h = int(bar_h * brightness / 255)
    cv2.rectangle(image, (bar_x, bar_y + bar_h - fill_h),
                  (bar_x + bar_w, bar_y + bar_h), (0, 255, 0), cv2.FILLED)
    cv2.putText(image, f'{percent}%', (bar_x - 10, bar_y + bar_h + 35),
                cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)
    cv2.putText(image, f'LED: {brightness}', (bar_x - 10, bar_y - 15),
                cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)

    # --- ส่งค่า PWM (0-255) ไปยัง Arduino ---
    if ser and ser.is_open:
        try:
            ser.write(f'{brightness}\n'.encode())
        except Exception as e:
            print(f"Serial error: {e}")

    # --- ส่งค่า 0-100% + เวลา ไปยัง Supabase ตามช่วงเวลาที่กำหนด ---
    now = time.time()
    if supabase_cfg and (now - last_supabase_send >= supabase_cfg["interval"]):
        last_supabase_send = now
        send_to_supabase_async(supabase_cfg, percent, brightness)

    cv2.imshow('Hand Controller (Final)', image)

    if cv2.waitKey(5) & 0xFF == ord('q'):
        break

# --- จบการทำงาน ---
cap.release()
cv2.destroyAllWindows()
if ser and ser.is_open:
    ser.write(b'0\n')
    ser.close()
print("จบการทำงาน")
