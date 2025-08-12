#include <USB.h>
#include <USBHIDMouse.h>
#include <Adafruit_NeoPixel.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

// USB HID Mouse
USBHIDMouse Mouse;

// LED – WS2812 na pine 48
#define LED_PIN 48
#define LED_COUNT 1
Adafruit_NeoPixel led(LED_COUNT, LED_PIN, NEO_GRB + NEO_KHZ800);

// Recoil system parameters
const int MICRO_STEPS = 10;
#define RECOIL_SCALE 100

// AK-47 patterns (OPRAVENÉ - zrkadlovo obrátené)
int ak47_x[30] = {0, -35, -75, -103, -116, -96, -142, -116, -145, -119, -124, -177, -152, -187, -116, -176, -168, -148, -152, -186, -156, -121, -131, -114, -128, -174, -131, -186, -148, -183};
int ak47_y[30] = {228, 212, 188, 254, 222, 217, 221, 239, 199, 222, 193, 226, 222, 194, 257, 210, 255, 206, 233, 255, 200, 237, 220, 245, 195, 219, 237, 258, 215, 237};

// MP5 patterns (KOMPENZÁCIA - POZITÍVNE Y = pohyb NADOL) 
int mp5_x[30] = {-13, 10, -3, 1, 1, -10, 5, -3, 0, 1, -14, 2, -10, 27, 0, -2, -10, -20, 8, -1, -9, 11, -17, 4, 9, -14, -20, 15, 21, -3};
int mp5_y[30] = {105, 93, 95, 85, 107, 102, 79, 111, 93, 89, 97, 105, 86, 104, 84, 104, 85, 89, 107, 88, 115, 97, 110, 112, 88, 105, 104, 121, 96, 10};

// Custom SMG patterns (KOMPENZÁCIA - POZITÍVNE Y = pohyb NADOL)
int custom_smg_x[23] = {11, -1, -1, -6, -10, 9, -9, -4, -18, -3, 8, -3, -8, 12, -3, 12, 27, 5, 0, -1, 0, -4, 4};
int custom_smg_y[23] = {68, 68, 68, 69, 66, 66, 68, 63, 63, 67, 66, 64, 65, 66, 66, 69, 66, 68, 65, 55, 55, 58, 55};

// LR300 patterns (KOMPENZÁCIA - POZITÍVNE Y = pohyb NADOL)
int lr300_x[29] = {0, -6, 25, 24, -10, -11, -32, 18, -16, 29, -6, 13, 9, -7, 20, 22, -4, 7, -9, 10, 21, 2, 5, 5, -6, 9, 3, -27, -8};
int lr300_y[29] = {205, 190, 186, 194, 197, 189, 195, 188, 182, 199, 184, 189, 183, 181, 171, 179, 181, 176, 190, 197, 185, 173, 178, 189, 179, 192, 180, 199, 192};

// Thompson patterns (KOMPENZÁCIA - POZITÍVNE Y = pohyb NADOL)
int thompson_x[20] = {11, -1, -1, -6, -10, 9, -9, -4, -18, -3, 8, -3, -8, 12, -3, 12, 27, 5, -4, -4};
int thompson_y[20] = {68, 68, 68, 69, 66, 66, 68, 63, 63, 67, 66, 64, 65, 66, 66, 69, 66, 68, 65, 65};

// HMLMG patterns (KOMPENZÁCIA - POZITÍVNE Y = pohyb NADOL)
int hmlmg_x[60] = {0, 39, 73, 73, 73, 73, 73, 73, 73, 73, 73, 73, 73, 73, 73, 73, 73, 73, 73, 73, 73, 73, 73, 73, 73, 73, 73, 73, 73, 73, 73, 73, 73, 73, 73, 73, 73, 73, 73, 73, 73, 73, 73, 73, 73, 73, 73, 73, 73, 73, 73, 73, 73, 73, 73, 73, 73, 73, 73, 73};
int hmlmg_y[60] = {140, 140, 140, 140, 140, 140, 140, 140, 140, 140, 140, 140, 140, 140, 140, 140, 140, 140, 140, 140, 140, 140, 140, 140, 140, 140, 140, 140, 140, 140, 140, 140, 140, 140, 140, 140, 140, 140, 140, 140, 140, 140, 140, 140, 140, 140, 140, 140, 140, 140, 140, 140, 140, 140, 140, 140, 140, 140, 140, 140};

// M249 patterns (KOMPENZÁCIA - POZITÍVNE Y = pohyb NADOL)
int m249_x[95] = {0, -39, -72, -72, -72, -72, -72, -72, -72, -72, -72, -72, -72, -72, -72, -72, -72, -72, -72, -72, -72, -72, -72, -72, -72, -72, -72, -72, -72, -72, -72, -72, -72, -72, -72, -72, -72, -72, -72, -72, -72, -72, -72, -72, -72, -72, -72, -72, -72, -72, -72, -72, -72, -72, -72, -72, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0};
int m249_y[95] = {149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149, 149};

// Single shot weapons (KOMPENZÁCIA - POZITÍVNE Y = pohyb NADOL)
int semi_auto_rifle_x[1] = {0};
int semi_auto_rifle_y[1] = {140};

int revolver_x[1] = {0};
int revolver_y[1] = {170};

int semi_pistol_x[1] = {0};
int semi_pistol_y[1] = {95};

int m92_x[1] = {0};
int m92_y[1] = {300};

int m39_x[1] = {-90};
int m39_y[1] = {160};

int python_x[1] = {0};
int python_y[1] = {580};

int nailgun_x[1] = {-20};
int nailgun_y[1] = {210};

// Weapon structure
struct Weapon {
  const char* name;
  const char* shortName;
  int* recoil_x;
  int* recoil_y;
  int bulletCount;
  int rpm;
  int bulletInterval;
  float baseSensitivity;
};

// Weapon array
Weapon weapons[15] = {
  {"AK-47", "AK", ak47_x, ak47_y, 30, 450, 133, 15.0},
  {"MP5A4", "MP5", mp5_x, mp5_y, 30, 600, 100, 12.0},
  {"Custom SMG", "SMG", custom_smg_x, custom_smg_y, 23, 667, 90, 12.0},
  {"LR-300", "LR", lr300_x, lr300_y, 29, 500, 150, 18.0},
  {"Thompson", "Tommy", thompson_x, thompson_y, 20, 667, 90, 12.0},
  {"HMLMG", "LMG", hmlmg_x, hmlmg_y, 60, 600, 120, 20.0},  // Spomalené z 100 na 150ms
  {"M249", "M2", m249_x, m249_y, 95, 600, 150, 22.0},     // Spomalené z 100 na 120ms
  {"Semi Auto Rifle", "Semi", semi_auto_rifle_x, semi_auto_rifle_y, 1, 343, 125, 8.0},
  {"Revolver", "Rev", revolver_x, revolver_y, 1, 343, 175, 10.0},
  {"Semi Pistol", "Pistol", semi_pistol_x, semi_pistol_y, 1, 400, 150, 6.0},
  {"M92", "M92", m92_x, m92_y, 1, 400, 150, 8.0},
  {"M39", "M39", m39_x, m39_y, 1, 343, 175, 9.0},
  {"Python", "Python", python_x, python_y, 1, 400, 150, 12.0},
  {"Nail Gun", "Nail", nailgun_x, nailgun_y, 1, 400, 150, 8.0},
  {"NONE", "None", nullptr, nullptr, 0, 0, 0, 0.0}
};

// Attachment structure
struct Attachment {
  float x_mult;
  float y_mult;
  float rpm_mult;
  bool enabled;
  const char* name;
};

// Attachment array
Attachment attachments[10] = {
  {1.0, 1.0, 1.0, true, "NONE"},
  {0.9, 1.0, 1.0, false, "MUZZLE_BOOST"},
  {1.0, 1.0, 1.0, false, "MUZZLE_BRAKE"},
  {0.9, 0.9, 1.0, false, "SILENCER"},
  {1.1, 1.1, 0.8, false, "GAS_OVERLOAD"},
  {0.85, 0.85, 1.0, false, "LASER_SIGHT"},
  {1.0, 1.0, 1.0, false, "IRON_SIGHT"},
  {1.25, 1.25, 1.0, false, "HOLOSIGHT"},
  {7.5, 7.5, 1.0, false, "SCOPE8X"},
  {0.85, 0.85, 1.0, false, "LASER+HOLO"}
};

// Current selections
int current_weapon = 0;
int current_attachment = 0;

// Calculated values
float current_sensitivity;
float current_rpm;
unsigned long current_bullet_interval;
float current_micro_delay;
int current_bullets;

// State variables
volatile bool fire = false;
volatile bool usbReady = false;
volatile bool recoilEnabled = false;
volatile bool aimbotEnabled = false;

// ================= LED =================
void setLED(uint8_t r, uint8_t g, uint8_t b) {
  led.setPixelColor(0, led.Color(r, g, b));
  led.show();
}

// ================= Calculations =================
void calculateValues() {
  if (current_weapon < 0 || current_weapon >= 15) {
    current_weapon = 0;
  }
  if (current_attachment < 0 || current_attachment >= 10) {
    current_attachment = 0;
  }
  
  Weapon& weapon = weapons[current_weapon];
  Attachment& att = attachments[current_attachment];
  
  current_sensitivity = weapon.baseSensitivity;
  current_rpm = weapon.rpm * att.rpm_mult;
  current_bullet_interval = weapon.bulletInterval;
  current_micro_delay = current_bullet_interval / MICRO_STEPS;
  current_bullets = weapon.bulletCount;
}

void setWeapon(int index) {
  if (index >= 0 && index < 15) {
    current_weapon = index;
    calculateValues();
  }
}

void setAttachment(int index) {
  if (index >= 0 && index < 10) {
    current_attachment = index;
    calculateValues();
  }
}

// ========== AIMBOT FUNCTIONS ==========
void performAimbotMove(int deltaX, int deltaY) {
  if (!usbReady) return;

  // Smooth aimbot movement with micro steps
  const int aimbot_steps = 5;
  float stepX = deltaX / (float)aimbot_steps;
  float stepY = deltaY / (float)aimbot_steps;

  float accX = 0.0;
  float accY = 0.0;

  for (int i = 0; i < aimbot_steps; i++) {
    accX += stepX;
    accY += stepY;

    int moveX = (int)accX;
    int moveY = (int)accY;

    if (moveX != 0 || moveY != 0) {
      Mouse.move(moveX, moveY);
      accX -= moveX;
      accY -= moveY;
    }

    delay(2); // Smooth movement
  }
}

// ========== TASK: Serial communication ==========
void serialTask(void* parameter) {
  while (true) {
    if (Serial.available()) {
      String input = Serial.readStringUntil('\n');
      input.trim();
      
      if (input == "1") {
        fire = true;
        Serial.println("FIRE_ON");
      } 
      else if (input == "0") {
        fire = false;
        Serial.println("FIRE_OFF");
      } 
      else if (input == "toggle") {
        recoilEnabled = !recoilEnabled;
        Serial.println(recoilEnabled ? "RECOIL_ON" : "RECOIL_OFF");
      }
      else if (input == "aimbot_toggle") {
        aimbotEnabled = !aimbotEnabled;
        Serial.println(aimbotEnabled ? "AIMBOT_ON" : "AIMBOT_OFF");
      }
      else if (input == "status") {
        Serial.print("STATUS:");
        Serial.print(recoilEnabled ? "1" : "0");
        Serial.print(":");
        Serial.print(aimbotEnabled ? "1" : "0");
        Serial.print(":");
        Serial.print(current_weapon);
        Serial.print(":");
        Serial.println(current_attachment);
      }
      else if (input.startsWith("weapon_")) {
        int weapon_index = input.substring(7).toInt();
        if (weapon_index >= 0 && weapon_index < 15) {
          setWeapon(weapon_index);
          Serial.print("WEAPON_SET:");
          Serial.print(weapon_index);
          Serial.print(":");
          Serial.println(weapons[current_weapon].name);
          
          setLED(0, 255, 255); delay(100);
          setLED(recoilEnabled ? 255 : 255, recoilEnabled ? 0 : 165, recoilEnabled ? 0 : 0);
        }
      }
      else if (input.startsWith("att_")) {
        int att_index = input.substring(4).toInt();
        if (att_index >= 0 && att_index < 10) {
          setAttachment(att_index);
          Serial.print("ATT_SET:");
          Serial.print(att_index);
          Serial.print(":");
          Serial.println(attachments[current_attachment].name);
          
          setLED(0, 0, 255); delay(100);
          setLED(recoilEnabled ? 255 : 255, recoilEnabled ? 0 : 165, recoilEnabled ? 0 : 0);
        }
      }
      else if (input.startsWith("aimbot_")) {
        // Parse aimbot command: aimbot_deltaX_deltaY
        int firstUnderscore = input.indexOf('_', 7);
        int secondUnderscore = input.indexOf('_', firstUnderscore + 1);

        if (firstUnderscore > 0 && secondUnderscore > 0) {
          int deltaX = input.substring(7, firstUnderscore).toInt();
          int deltaY = input.substring(firstUnderscore + 1, secondUnderscore).toInt();

          if (aimbotEnabled) {
            performAimbotMove(deltaX, deltaY);
            Serial.print("AIMBOT_MOVE:");
            Serial.print(deltaX);
            Serial.print(":");
            Serial.println(deltaY);

            // Visual feedback
            setLED(255, 0, 255); delay(50); // Magenta flash
            setLED(recoilEnabled ? 255 : 255, recoilEnabled ? 0 : 165, recoilEnabled ? 0 : 0);
          } else {
            Serial.println("AIMBOT_DISABLED");
          }
        }
      }
    }
    
    vTaskDelay(20 / portTICK_PERIOD_MS);
  }
}

// ========== TASK: Mouse movement + LED ==========
void recoilTask(void* parameter) {
  while (!usbReady) {
    delay(100);
  }
  
  Serial.println("Logitech G502 HERO ready for RUST");
  calculateValues();
  setLED(255, 165, 0);

  while (true) {
    // LED status
    if (!fire) {
      if (recoilEnabled && aimbotEnabled) {
        setLED(0, 255, 255);  // Cyan - both enabled
      } else if (recoilEnabled) {
        setLED(255, 0, 0);    // Red - recoil only
      } else if (aimbotEnabled) {
        setLED(255, 0, 255);  // Magenta - aimbot only
      } else {
        setLED(255, 165, 0);  // Orange - disabled
      }
    }
    
    if (fire && recoilEnabled) {
      setLED(0, 255, 0);  // Green - active compensation
      
      Weapon& weapon = weapons[current_weapon];
      Attachment& att = attachments[current_attachment];
      
      if (weapon.recoil_x == nullptr || weapon.recoil_y == nullptr) {
        delay(100);
        continue;
      }
      
      float accumulatorX = 0.0;
      float accumulatorY = 0.0;

      for (int bullet = 0; bullet < current_bullets && fire; bullet++) {
        float total_dx = (weapon.recoil_x[bullet] / (float)RECOIL_SCALE) * current_sensitivity * att.x_mult;
        float total_dy = (weapon.recoil_y[bullet] / (float)RECOIL_SCALE) * current_sensitivity * att.y_mult;

        float micro_dx = total_dx / MICRO_STEPS;
        float micro_dy = total_dy / MICRO_STEPS;

        for (int micro_step = 0; micro_step < MICRO_STEPS && fire; micro_step++) {
          accumulatorX += micro_dx;
          accumulatorY += micro_dy;

          float jitterX = (random(-50, 51) / 100.0) * 0.3;
          float jitterY = (random(-50, 51) / 100.0) * 0.3;

          int moveX = (int)(accumulatorX + jitterX);
          int moveY = (int)(accumulatorY + jitterY);

          if (moveX != 0 || moveY != 0) {
            Mouse.move(moveX, moveY);
            accumulatorX -= moveX;
            accumulatorY -= moveY;
          }

          delay((int)current_micro_delay);
        }
      }

      setLED(0, 0, 255); delay(50);  // Blue - reload
    } 
    else if (fire && !recoilEnabled) {
      setLED(255, 255, 0);
      while (fire) {
        delay(50);
        setLED(255, 255, 0);
        delay(50);
        setLED(255, 165, 0);
      }
    }
    
    while (fire) delay(5);
    delay(5);
  }
}

// ========== SETUP ==========
void setup() {
  USB.VID(0x046D);           // Logitech Vendor ID
  USB.PID(0xC098);           // G502 X HERO Product ID (aktuálny)
  USB.manufacturerName("Logitech");
  USB.productName("G502 X");
  USB.serialNumber("2C5B3A9E4F2D");  // Realistický sériový
  USB.usbVersion(0x0210);    // USB 2.1
  USB.usbPower(500);         // 500mA (realistické pre gaming mouse) 
  USB.usbClass(0x03);        // HID Class
  USB.usbSubClass(0x01);     // Boot Interface Subclass
  USB.usbProtocol(0x02);     // Mouse Protocol
  USB.enableDFU();
  USB.begin();
  
  delay(1000);
  Serial.begin(115200);
  Mouse.begin();
  delay(3000);
  usbReady = true;
  
  led.begin();
  led.clear();
  led.show();
  randomSeed(analogRead(0));

  Serial.println("=== Logitech G502 HERO (RUST COMPLETE SYSTEM) ===");
  Serial.println("WEAPONS + ATTACHMENTS with MICRO STEPS");
  Serial.printf("Current: %s + %s | Bullets: %d | RPM: %.0f\n", 
                weapons[current_weapon].name, attachments[current_attachment].name,
                current_bullets, current_rpm);
  Serial.printf("Sensitivity: %.1f | Micro steps: %d | Micro delay: %.1fms\n", 
                current_sensitivity, MICRO_STEPS, current_micro_delay);
  Serial.println("Commands: toggle, status, weapon_X (0-14), att_X (0-9)");
  Serial.println("=====================================================");

  setLED(255, 0, 0); delay(200);
  setLED(0, 255, 0); delay(200);
  setLED(0, 0, 255); delay(200);
  setLED(255, 165, 0);

  xTaskCreatePinnedToCore(serialTask, "SerialTask", 2048, NULL, 1, NULL, 0);
  xTaskCreatePinnedToCore(recoilTask, "RecoilTask", 4096, NULL, 1, NULL, 1);
}

void loop() {
  static unsigned long lastBlink = 0;
  if (millis() - lastBlink > 15000) {
    if (!fire) {
      setLED(255, 255, 0); delay(100);
      if (recoilEnabled) setLED(255, 0, 0);
      else setLED(255, 165, 0);
    }
    lastBlink = millis();
  }
  delay(1000);
}