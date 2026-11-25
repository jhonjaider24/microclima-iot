// Monitor de microclima: DHT22 + LDR -> MQTT, con LED y pantalla de confort.
//
// El sensado y el LED no dependen de la red: si se cae el WiFi o el broker, las
// lecturas se guardan en una cola y se envian, en orden, al recuperar la conexion.
#include <Arduino.h>
#include <ArduinoJson.h>
#include <DHT.h>
#include <PubSubClient.h>
#include <U8g2lib.h>
#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <Wire.h>

#include "ca.h"
#include "config.h"

const uint32_t PERIODO_LECTURA_MS = 10000;
const uint32_t PERIODO_REINTENTO_MS = 5000;
const uint32_t PERIODO_ENVIO_COLA_MS = 100;
// Tras reconectar, espera a que el servicio tambien vuelva al broker antes de enviar.
const uint32_t ESPERA_TRAS_CONECTAR_MS = 12000;
const size_t COLA_MAX = 360;  // 1 hora de lecturas sin conexion

const char* const BASE = "usc/iot/microclima/" SALA "/" DISPOSITIVO;
const String TOPIC_TELEMETRIA = String(BASE) + "/telemetria";
const String TOPIC_ESTADO = String(BASE) + "/estado";

enum Confort : uint8_t { VERDE, AMARILLO, ROJO, SIN_DATOS };
const char* const NOMBRE_CONFORT[] = {"verde", "amarillo", "rojo", "sin_datos"};

struct Lectura {
  uint32_t instante;  // millis() en el momento de medir
  float temperatura, humedad;  // NAN si fallo el DHT22
  uint8_t luz;
  Confort confort;
};

Lectura cola[COLA_MAX];
Confort confortActual = VERDE;  // apagado hasta la primera lectura
size_t colaInicio = 0, colaLargo = 0;
uint32_t instanteConexion = 0;

DHT dht(PIN_DHT, DHT22);
// TLS: verifica que el broker tenga un certificado firmado por nuestra CA y emitido
// para NOMBRE_BROKER. Asi el certificado sirve aunque cambie la IP del PC.
const char* const NOMBRE_BROKER = "microclima-broker";
class ClienteTLS : public WiFiClientSecure {
 public:
  using WiFiClientSecure::connect;
  int connect(const char* host, uint16_t puerto) override {
    IPAddress ip;
    if (!WiFi.hostByName(host, ip)) return 0;
    return WiFiClientSecure::connect(ip, puerto, NOMBRE_BROKER, CA_CERT, nullptr, nullptr);
  }
};

ClienteTLS red;
PubSubClient mqtt(red);
U8G2_SSD1306_128X64_NONAME_F_HW_I2C pantalla(U8G2_R0, U8X8_PIN_NONE, PIN_SCL, PIN_SDA);
uint8_t dirPantalla = 0;  // 0 = no hay pantalla

Confort calcularConfort(float t, float h) {
  if (isnan(t) || isnan(h)) return SIN_DATOS;
  if (t < 20 || t > 30 || h < 30 || h > 80) return ROJO;
  if (t < 22 || t > 28 || h < 40 || h > 70) return AMARILLO;
  return VERDE;
}

// El LED cambia de color solo, asi que el estado se indica con la forma de encender.
// El color de confort se escribe en la pantalla.
void actualizarLed() {
  const uint32_t t = millis();
  bool encendido = false;
  switch (confortActual) {
    case VERDE: encendido = false; break;
    case AMARILLO: encendido = t % 2000 < 300; break;  // parpadeo lento
    case ROJO: encendido = true; break;
    case SIN_DATOS: encendido = t % 300 < 150; break;  // parpadeo rapido: revisar el DHT22
  }
  digitalWrite(PIN_LED, encendido);
}

void encolar(const Lectura& l) {
  if (colaLargo == COLA_MAX) {  // llena: se descarta la mas antigua
    colaInicio = (colaInicio + 1) % COLA_MAX;
    colaLargo--;
  }
  cola[(colaInicio + colaLargo) % COLA_MAX] = l;
  colaLargo++;
}

bool respondeI2C(uint8_t dir) {
  Wire.beginTransmission(dir);
  return Wire.endTransmission() == 0;
}

void iniciarPantalla() {
  Wire.begin(PIN_SDA, PIN_SCL);
  for (uint8_t dir : {0x3C, 0x3D}) {
    if (respondeI2C(dir)) {
      dirPantalla = dir;
      break;
    }
  }
  if (dirPantalla == 0) {
    Serial.printf("OLED no encontrada (SDA=GPIO%d SCL=GPIO%d)\n", PIN_SDA, PIN_SCL);
    return;
  }
  Serial.printf("OLED encontrada en 0x%02X\n", dirPantalla);
  pantalla.setI2CAddress(dirPantalla << 1);
  pantalla.begin();
  pantalla.setFont(u8g2_font_6x12_tf);
  pantalla.drawStr(0, 12, "Monitor microclima");
  pantalla.drawStr(0, 30, "Iniciando...");
  pantalla.sendBuffer();
}

void mostrarPantalla(const Lectura& l) {
  // Si se desconecta, se omite: el nodo debe seguir midiendo y enviando.
  if (dirPantalla == 0 || !respondeI2C(dirPantalla)) return;
  const char* conexion = mqtt.connected() ? "MQTT OK" : WiFi.status() == WL_CONNECTED ? "SIN MQTT" : "SIN WIFI";
  char texto[24];
  pantalla.clearBuffer();
  pantalla.setFont(u8g2_font_6x12_tf);
  pantalla.drawStr(0, 10, DISPOSITIVO);
  pantalla.drawStr(128 - pantalla.getStrWidth(conexion), 10, conexion);
  pantalla.drawHLine(0, 13, 128);
  if (l.confort == SIN_DATOS) {
    pantalla.drawStr(0, 36, "Fallo del DHT22");
  } else {
    pantalla.setFont(u8g2_font_helvB14_tf);
    snprintf(texto, sizeof(texto), "%.1f\xb0" "C", l.temperatura);
    pantalla.drawStr(0, 36, texto);
    snprintf(texto, sizeof(texto), "%.0f%%", l.humedad);
    pantalla.drawStr(128 - pantalla.getStrWidth(texto), 36, texto);
    pantalla.setFont(u8g2_font_6x12_tf);
  }
  snprintf(texto, sizeof(texto), "Luz %u%%", l.luz);
  pantalla.drawStr(0, 60, texto);
  const char* confort = NOMBRE_CONFORT[l.confort];
  pantalla.drawStr(128 - pantalla.getStrWidth(confort), 60, confort);
  pantalla.sendBuffer();
}

void medir() {
  Lectura l;
  l.instante = millis();
  l.temperatura = dht.readTemperature();
  l.humedad = dht.readHumidity();
  l.luz = map(analogRead(PIN_LDR), 0, 4095, 0, 100);
  l.confort = calcularConfort(l.temperatura, l.humedad);
  confortActual = l.confort;
  encolar(l);
  mostrarPantalla(l);
  if (l.confort == SIN_DATOS) Serial.println("ERROR: fallo la lectura del DHT22");
  Serial.printf("T=%.1f H=%.1f luz=%u confort=%s en cola=%u\n", l.temperatura, l.humedad,
                l.luz, NOMBRE_CONFORT[l.confort], (unsigned)colaLargo);
}

bool publicar(const Lectura& l) {
  JsonDocument doc;
  if (!isnan(l.temperatura)) doc["temperatura"] = serialized(String(l.temperatura, 1));
  if (!isnan(l.humedad)) doc["humedad"] = serialized(String(l.humedad, 1));
  doc["luz"] = l.luz;
  doc["confort"] = NOMBRE_CONFORT[l.confort];
  doc["edad_ms"] = millis() - l.instante;
  char carga[192];
  serializeJson(doc, carga, sizeof(carga));
  return mqtt.publish(TOPIC_TELEMETRIA.c_str(), carga);
}

void enviarCola() {
  static uint32_t ultimo = 0;
  if (colaLargo == 0 || millis() - ultimo < PERIODO_ENVIO_COLA_MS) return;
  if (millis() - instanteConexion < ESPERA_TRAS_CONECTAR_MS) return;
  ultimo = millis();
  if (publicar(cola[colaInicio])) {
    colaInicio = (colaInicio + 1) % COLA_MAX;
    colaLargo--;
  }
}

void mantenerConexion() {
  static uint32_t ultimoIntento = 0;
  static bool habiaWifi = false;
  const bool hayWifi = WiFi.status() == WL_CONNECTED;
  if (hayWifi != habiaWifi) {
    habiaWifi = hayWifi;
    if (hayWifi) {
      Serial.printf("WiFi conectado. IP %s, RSSI %d dBm\n", WiFi.localIP().toString().c_str(), WiFi.RSSI());
    } else {
      Serial.println("WiFi desconectado, reintentando...");
    }
  }
  if (!hayWifi || mqtt.connected()) return;
  if (ultimoIntento != 0 && millis() - ultimoIntento < PERIODO_REINTENTO_MS) return;

  Serial.printf("Conectando a %s:%d... ", MQTT_HOST, MQTT_PORT);
  // Ultima voluntad: si el nodo se cae, el broker publica "offline" retenido.
  if (mqtt.connect("microclima-" DISPOSITIVO, MQTT_USER, MQTT_PASS, TOPIC_ESTADO.c_str(), 1, true, "offline")) {
    instanteConexion = millis();
    mqtt.publish(TOPIC_ESTADO.c_str(), "online", true);
    Serial.println("conectado con TLS");
  } else {
    char error[80] = "";
    if (mqtt.state() == MQTT_CONNECT_FAILED) red.lastError(error, sizeof(error));
    Serial.printf("fallo (estado %d) %s\n", mqtt.state(), error);
  }
  ultimoIntento = millis();
}

void setup() {
  Serial.begin(115200);
  Serial.println("\n=== Monitor de microclima ===");
  pinMode(PIN_LED, OUTPUT);
  for (int i = 0; i < 3; i++) {  // tres destellos al arrancar: prueba del LED
    digitalWrite(PIN_LED, HIGH);
    delay(400);
    digitalWrite(PIN_LED, LOW);
    delay(400);
  }
  dht.begin();
  iniciarPantalla();
  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(true);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  red.setTimeout(4);  // segundos: que un broker caido no frene las lecturas
  red.setHandshakeTimeout(8);
  mqtt.setServer(MQTT_HOST, MQTT_PORT);
  mqtt.setBufferSize(512);
  mqtt.setKeepAlive(15);
  mqtt.setSocketTimeout(3);
  Serial.printf("Topic base: %s\n", BASE);
}

void loop() {
  static uint32_t ultimaLectura = 0;
  if (millis() - ultimaLectura >= PERIODO_LECTURA_MS) {
    ultimaLectura = millis();
    medir();
  }
  actualizarLed();
  mantenerConexion();
  if (mqtt.connected()) {
    mqtt.loop();
    enviarCola();
  }
}
