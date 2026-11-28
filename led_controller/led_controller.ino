// ==============================================
//  Arduino LED Controller
//  รับค่า PWM (0-255) ผ่าน Serial จาก Python
//  ควบคุมความสว่าง LED ตามระยะห่างนิ้วโป้ง-นิ้วชี้
// ==============================================

const int LED_PIN = 3;  // ต่อ LED ที่ขา 3 (PWM)

void setup() {
  Serial.begin(9600);
  pinMode(LED_PIN, OUTPUT);
  analogWrite(LED_PIN, 0);  // เริ่มต้นปิด LED
}

void loop() {
  if (Serial.available() > 0) {
    String data = Serial.readStringUntil('\n');
    data.trim();
    
    int pwmValue = data.toInt();
    
    // จำกัดค่าให้อยู่ในช่วง 0-255
    pwmValue = constrain(pwmValue, 0, 255);
    
    // เขียนค่า PWM ไปที่ LED
    analogWrite(LED_PIN, pwmValue);
  }
}

