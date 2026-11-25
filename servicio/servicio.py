"""Puente MQTT -> InfluxDB con deteccion de anomalias.

Topicos:
  usc/iot/microclima/<sala>/<dispositivo>/telemetria   JSON con las lecturas
  usc/iot/microclima/<sala>/<dispositivo>/estado       online | offline (retenido)
"""
import json
import logging
import math
import os
from datetime import datetime, timedelta, timezone

import paho.mqtt.client as mqtt
from influxdb_client import InfluxDBClient, Point, WritePrecision
from influxdb_client.client.write_api import SYNCHRONOUS

from detector import crear_detectores

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("servicio")

BASE = "usc/iot/microclima"
RANGOS = {"temperatura": (-40.0, 80.0), "humedad": (0.0, 100.0), "luz": (0.0, 100.0)}
CONFORT = {"verde": 0, "amarillo": 1, "rojo": 2}
EDAD_MAX_MS = 2 * 3600 * 1000

ORG = os.environ["INFLUX_ORG"]
BUCKET = os.environ["INFLUX_BUCKET"]
influx = InfluxDBClient(url=os.environ["INFLUX_URL"], token=os.environ["INFLUX_TOKEN"], org=ORG)
escritura = influx.write_api(write_options=SYNCHRONOUS)
detectores = {}  # (sala, dispositivo) -> {variable: Detector}

HISTORIA = """
from(bucket: b) |> range(start: -10m)
  |> filter(fn: (r) => r._measurement == "microclima"
      and r.sala == s and r.dispositivo == d and r._field == v)
  |> sort(columns: ["_time"])
"""


def numero(valor):
    return (isinstance(valor, (int, float)) and not isinstance(valor, bool)
            and math.isfinite(valor))


def validar(carga: bytes):
    """Devuelve (lecturas, confort, instante) o lanza ValueError."""
    datos = json.loads(carga)
    if not isinstance(datos, dict):
        raise ValueError("se esperaba un objeto JSON")
    lecturas = {}
    for var, (lo, hi) in RANGOS.items():
        if var not in datos:
            continue
        if not numero(datos[var]) or not lo <= datos[var] <= hi:
            raise ValueError(f"{var} fuera de rango: {datos[var]!r}")
        lecturas[var] = float(datos[var])
    if not lecturas:
        raise ValueError("no trae ninguna variable")
    # edad_ms: tiempo que la lectura espero en el nodo (por ejemplo, sin red).
    edad = datos.get("edad_ms", 0)
    if not numero(edad) or not 0 <= edad <= EDAD_MAX_MS:
        raise ValueError(f"edad_ms invalida: {edad!r}")
    confort = datos.get("confort")
    confort = CONFORT.get(confort) if isinstance(confort, str) else None
    instante = datetime.now(timezone.utc) - timedelta(milliseconds=edad)
    return lecturas, confort, instante


def obtener_detectores(sala, disp):
    clave = (sala, disp)
    if clave not in detectores:
        nuevos = crear_detectores()
        # Tras un reinicio se recupera la historia reciente para no empezar de cero.
        for var, det in nuevos.items():
            params = {"b": BUCKET, "s": sala, "d": disp, "v": var}
            for tabla in influx.query_api().query(HISTORIA, params=params):
                for fila in tabla.records:
                    det.evaluar(fila.get_value())
        detectores[clave] = nuevos
    return detectores[clave]


def procesar_telemetria(sala, disp, carga):
    lecturas, confort, instante = validar(carga)
    p = Point("microclima").tag("sala", sala).tag("dispositivo", disp)
    p.time(instante, WritePrecision.MS)
    for var, valor in lecturas.items():
        p.field(var, valor)
    if confort is not None:
        p.field("confort", confort)

    anomalias = []
    for var, det in obtener_detectores(sala, disp).items():
        if var not in lecturas:
            continue
        r = det.evaluar(lecturas[var])
        p.field(f"ewma_{var}", r.ewma).field(f"z_{var}", r.z).field(f"z_ewma_{var}", r.z_ewma)
        p.field(f"anomalia_{var}", int(r.anomalia))
        anomalias.append(r.anomalia)
        if r.anomalia:
            log.warning("ANOMALIA %s/%s %s=%.1f z=%.1f z_ewma=%.1f",
                        sala, disp, var, lecturas[var], r.z, r.z_ewma)
    if anomalias:  # sin datos del DHT22 no se puede afirmar que todo este normal
        p.field("anomalia", int(any(anomalias)))
    escritura.write(bucket=BUCKET, record=p)
    log.info("%s/%s %s", sala, disp, lecturas)


def procesar_estado(sala, disp, carga):
    estado = carga.decode("utf-8", "replace")
    if estado not in ("online", "offline"):
        raise ValueError(f"estado desconocido: {estado!r}")
    p = (Point("estado_nodo").tag("sala", sala).tag("dispositivo", disp)
         .field("online", int(estado == "online")))
    escritura.write(bucket=BUCKET, record=p)
    log.info("%s/%s %s", sala, disp, estado)


def al_conectar(cliente, _datos, _flags, codigo, _props):
    if codigo.is_failure:
        log.error("el broker rechazo la conexion: %s", codigo)
        return
    cliente.subscribe([(f"{BASE}/+/+/telemetria", 1), (f"{BASE}/+/+/estado", 1)])
    log.info("conectado al broker")


def al_desconectar(_cliente, _datos, _flags, codigo, _props):
    log.warning("desconectado del broker: %s", codigo)


def al_recibir(_cliente, _datos, msg):
    try:
        sala, disp, tipo = msg.topic.removeprefix(BASE + "/").split("/")
        if tipo == "telemetria":
            procesar_telemetria(sala, disp, msg.payload)
        else:
            procesar_estado(sala, disp, msg.payload)
    except ValueError as e:  # incluye JSON invalido
        log.warning("mensaje descartado en %s: %s", msg.topic, e)
    except Exception:
        log.exception("no se pudo procesar %s", msg.topic)


def main():
    c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="microclima-servicio")
    c.on_connect, c.on_disconnect, c.on_message = al_conectar, al_desconectar, al_recibir
    c.reconnect_delay_set(1, 5)  # menos que la espera del nodo (12 s)
    if os.environ.get("MQTT_CA"):  # verifica el certificado y el nombre del broker
        c.tls_set(ca_certs=os.environ["MQTT_CA"])
    if os.environ.get("MQTT_USER"):
        c.username_pw_set(os.environ["MQTT_USER"], os.environ.get("MQTT_PASS"))
    c.connect_async(os.environ["MQTT_HOST"], int(os.environ["MQTT_PORT"]), keepalive=30)
    c.loop_forever(retry_first_connection=True)


if __name__ == "__main__":
    main()
