// Copiar como config.h y completar. config.h no se sube al repositorio.
#pragma once

#define WIFI_SSID "tu_red_2.4GHz"
#define WIFI_PASS "tu_clave"

// IP del PC donde corre Docker (ipconfig -> Direccion IPv4 del Wi-Fi)
#define MQTT_HOST "192.168.0.10"
#define MQTT_PORT 8883
#define MQTT_USER "nodo01"
#define MQTT_PASS "MQTT_NODO_PASS_de_.env"

#define SALA "aula01"
#define DISPOSITIVO "nodo01"

#define PIN_DHT 4
#define PIN_LDR 34
#define PIN_LED 25  // LED RGB automatico de dos patas, con 330 ohm en serie

// Pantalla OLED 0.96 SSD1306 (I2C)
#define PIN_SDA 21
#define PIN_SCL 22
