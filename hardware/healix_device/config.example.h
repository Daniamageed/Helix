// Copy this file to config.h and fill it in. config.h holds your Wi-Fi password and device key:
// it is in .gitignore, so never share it.
#pragma once

#define WIFI_NAME     "your-wifi"            // 2.4 GHz only; the ESP32 cannot see 5 GHz networks
#define WIFI_PASSWORD "your-password"
#define SERVER        "http://192.168.0.10:8000"   // the computer that runs the API, not "localhost"
#define DEVICE_KEY    "hx_..."               // website > Reminders > Home device

// Only for an https:// server: the root certificate of its authority, as PEM text.
#define ROOT_CA ""

// Wiring: GPIO numbers as printed on the terminal board. Avoid 35-37 (memory), 0/3/45/46 (boot), 19/20 (USB).
#define PIN_LCD_RS 4
#define PIN_LCD_E  5
#define PIN_LCD_D4 6
#define PIN_LCD_D5 7
#define PIN_LCD_D6 15
#define PIN_LCD_D7 16
#define PIN_BUZZER 17
#define PIN_BUTTON 18                        // optional extra button to GND; not needed, the BOOT button works

#define BUZZER_ACTIVE 1                      // 1: beeps by itself when it gets power. 0: passive, needs a tone
