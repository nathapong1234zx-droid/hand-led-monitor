import cv2  # นำเข้า OpenCV สำหรับจัดการกล้องและภาพ
import mediapipe as mp  # นำเข้า MediaPipe สำหรับ AI ตรวจจับ

# --- ส่วนตั้งค่า (Configuration) ---

# เรียกใช้ฟังก์ชันตรวจจับมือ
mp_hands = mp.solutions.hands
# เรียกใช้ฟังก์ชันวาดเส้น (เพื่อให้เห็นโครงกระดูกมือ)
mp_drawing = mp.solutions.drawing_utils
mp_drawing_styles = mp.solutions.drawing_styles

# กำหนดค่าโมเดล AI
hands = mp_hands.Hands(
    static_image_mode=False,       # False = โหมดวิดีโอ (เร็วกว่า), True = โหมดภาพนิ่ง
    max_num_hands=2,               # จำนวนมือสูงสุดที่จะตรวจจับ
    min_detection_confidence=0.5,  # ค่าความมั่นใจขั้นต่ำ (50%) ถ้าน้อยกว่านี้จะไม่นับว่าเป็นมือ
    min_tracking_confidence=0.5    # ค่าความมั่นใจในการติดตามมือต่อ
)

# --- เริ่มการทำงานกับกล้อง ---

# เปิดกล้อง (0 = กล้องตัวแรก, 1 = กล้องตัวถัดไป)
cap = cv2.VideoCapture(0)

print("ระบบกำลังทำงาน... กดปุ่ม 'q' เพื่อออกจากโปรแกรม")

# ลูปทำงานตลอดเวลาตราบใดที่กล้องยังเปิดอยู่
while cap.isOpened():
    # 1. อ่านภาพจากกล้อง
    # success: สถานะการอ่าน (True/False), image: ข้อมูลภาพ
    success, image = cap.read()
    
    if not success:
        print("ไม่สามารถรับภาพจากกล้องได้ (กล้องหลุดหรือเปล่า?)")
        # ถ้าเป็นวิดีโอไฟล์อาจจะใช้ break แต่ถ้ากล้องสดใช้ continue เพื่อลองอ่านเฟรมถัดไป
        continue

    # 2. เตรียมภาพก่อนส่งให้ AI
    # OpenCV ใช้ระบบสี BGR แต่ MediaPipe ชอบ RGB เราต้องแปลงก่อน
    image.flags.writeable = False # ล็อกภาพเพื่อประสิทธิภาพที่เร็วขึ้นเล็กน้อย
    image_rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
    
    # 3. ส่งภาพให้ AI ประมวลผล (หาจุดมือ)
    results = hands.process(image_rgb)

    # ปลดล็อกภาพเพื่อให้เราวาดทับได้
    image.flags.writeable = True
    # แปลงสีกลับเป็น BGR เพื่อให้แสดงผลบนจอได้ถูกต้อง
    image = cv2.cvtColor(image_rgb, cv2.COLOR_RGB2BGR)

    # 4. ตรวจสอบและวาดผลลัพธ์
    # results.multi_hand_landmarks จะเก็บข้อมูลจุดต่างๆ ของทุกมือที่เจอ
    if results.multi_hand_landmarks:
        # วนลูปทีละมือ (เพราะอาจเจอหลายมือ)
        for hand_landmarks in results.multi_hand_landmarks:
            
            # วาดจุด (Landmarks) และเส้นเชื่อม (Connections) ลงบนภาพ
            mp_drawing.draw_landmarks(
                image,
                hand_landmarks,
                mp_hands.HAND_CONNECTIONS, # บอกให้วาดเส้นเชื่อมระหว่างนิ้ว
                mp_drawing_styles.get_default_hand_landmarks_style(), # สไตล์จุด
                mp_drawing_styles.get_default_hand_connections_style() # สไตล์เส้น
            )
            
            # (เพิ่มเติม) ถ้าอยากได้พิกัดนิ้วชี้ (จุดที่ 8)
            # index_finger = hand_landmarks.landmark[8]
            # print(f"นิ้วชี้อยู่ที่: x={index_finger.x}, y={index_finger.y}")

    # 5. แสดงผลขึ้นหน้าจอ
    # cv2.flip(image, 1) คือการกลับภาพซ้ายขวา (Mirror) เพื่อให้เหมือนส่องกระจก
    cv2.imshow('MediaPipe Hand Tracking (กด q เพื่อออก)', cv2.flip(image, 1))

    # รอรับปุ่มกด (Delay 5ms)
    # ถ้ากด 'q' หรือปุ่ม ESC (27) ให้หยุดลูป
    if cv2.waitKey(5) & 0xFF == ord('q'):
        break

# --- จบการทำงาน ---
# ปิดกล้อง
cap.release()
# ปิดหน้าต่างโปรแกรมทั้งหมด
cv2.destroyAllWindows()
print("จบการทำงาน")