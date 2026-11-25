// Prueba de componentes, sin WiFi: LED, DHT22 y LDR. Usa los pines de config.h.
#include <Arduino.h>
#include <DHT.h>

#include "config.h"

DHT dht(PIN_DHT, DHT22);

void mostrar(const char* estado, uint8_t nivel) {
  Serial.printf("[LED]   debe verse: %s\n", estado);
  digitalWrite(PIN_LED, nivel);
  delay(3000);
}

void setup() {
  Serial.begin(115200);
  pinMode(PIN_LED, OUTPUT);
  dht.begin();
  Serial.println("\n=== Prueba de componentes ===");
  Serial.printf("DHT22=GPIO%d LDR=GPIO%d LED=GPIO%d\n", PIN_DHT, PIN_LDR, PIN_LED);
}

void loop() {
  static int ldrMin = 4095, ldrMax = 0;
  Serial.println("\n--- nueva vuelta ---");
  mostrar("ENCENDIDO (cambia de color solo)", HIGH);
  mostrar("APAGADO", LOW);

  const float t = dht.readTemperature();
  const float h = dht.readHumidity();
  if (isnan(t) || isnan(h)) {
    Serial.println("[DHT22] FALLA: revisar DATA, 3V3, GND y la resistencia de 10k");
  } else {
    Serial.printf("[DHT22] OK: %.1f C, %.1f %%\n", t, h);
  }

  const int crudo = analogRead(PIN_LDR);
  ldrMin = min(ldrMin, crudo);
  ldrMax = max(ldrMax, crudo);
  Serial.printf("[LDR]   %ld %% (crudo %d, min %d, max %d) %s\n", map(crudo, 0, 4095, 0, 100),
                crudo, ldrMin, ldrMax,
                ldrMax - ldrMin > 400 ? "OK: responde a la luz" : "-> tapalo e iluminalo con la linterna");
}
