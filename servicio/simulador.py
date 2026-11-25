"""Publica lecturas FALSAS para probar el sistema sin el ESP32.

Solo funciona en el escenario inseguro: en el seguro no tiene permiso para publicar.

Usa la sala "pruebas" para no mezclarlas con los datos reales.
  docker compose exec servicio python simulador.py --lecturas 60 --pico 3
"""
import argparse
import json
import os
import random
import time

import paho.mqtt.client as mqtt

ap = argparse.ArgumentParser()
ap.add_argument("--lecturas", type=int, default=60)
ap.add_argument("--pico", type=int, default=0, help="lecturas anomalas al final")
a = ap.parse_args()

base = "usc/iot/microclima/pruebas/simulador"
c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
c.connect(os.environ["MQTT_HOST"], 1883)
c.loop_start()
c.publish(f"{base}/estado", "online", qos=1, retain=True).wait_for_publish()
for i in range(a.lecturas):
    pico = i >= a.lecturas - a.pico
    c.publish(f"{base}/telemetria", json.dumps({
        "temperatura": round(25 + random.gauss(0, 0.1) + (6 if pico else 0), 1),
        "humedad": round(58 + random.gauss(0, 0.4) + (20 if pico else 0), 1),
        "luz": random.randint(40, 45),
        "confort": "rojo" if pico else "verde",
        "edad_ms": (a.lecturas - 1 - i) * 10000,  # una lectura cada 10 s hacia atras
    }), qos=1).wait_for_publish()
time.sleep(1)
c.loop_stop()
c.disconnect()
