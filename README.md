# Monitor inteligente de microclima

ESP32 (DHT22 + LDR + LED + OLED) → MQTT → Mosquitto → servicio Python → InfluxDB → Grafana

## Requisitos

Docker Desktop y VS Code con PlatformIO.

## 1. Servidor

1. Copiar `.env.example` como `.env` y cambiar las claves.
2. Con Docker Desktop abierto, ejecutar en esta carpeta:

   ```
   docker compose up -d
   docker compose ps
   ```

3. Abrir Grafana en <http://localhost:3000> con `GRAFANA_USER` y `GRAFANA_PASSWORD` de `.env`.

Para que el ESP32 llegue al broker, usar `MQTT_BIND=0.0.0.0` en `.env`, ejecutar
`docker compose up -d` y permitir el puerto 8883 en el firewall. El 1883 solo se abre en este PC.
En el escenario sin seguridad, cualquiera en la red puede publicar por el 8883: usarlo solo en una red de confianza.

## 2. Nodo

1. Copiar `firmware/include/config.example.h` como `config.h` y completar WiFi e IP del PC.
2. Abrir `firmware` en PlatformIO, compilar, subir y abrir el monitor a 115200.

| Componente | Pin |
|---|---|
| DHT22 DATA | GPIO 4 |
| LDR (divisor con 10 kΩ) | GPIO 34 |
| LED RGB automático de 2 patas (330 Ω en serie) | GPIO 25 a la pata larga; pata corta a GND |
| OLED SSD1306 (I2C) SDA, SCL | GPIO 21, 22 (VCC a 3V3) |

LED: apagado, confortable; parpadeo lento, en el límite; fijo, fuera de rango; parpadeo rápido,
fallo del DHT22. El LED cambia de color solo; el nivel de confort se lee en la pantalla.

## Tópicos MQTT

| Tópico | Contenido |
|---|---|
| `usc/iot/microclima/<sala>/<dispositivo>/telemetria` | JSON con `temperatura`, `humedad`, `luz`, `confort`, `edad_ms` |
| `usc/iot/microclima/<sala>/<dispositivo>/estado` | `online` u `offline`, retenido; `offline` es la última voluntad |

`edad_ms` es el tiempo que la lectura esperó en el nodo. El servicio lo resta de la hora de
llegada, así que las lecturas guardadas sin conexión conservan su hora real (hasta 1 hora).

## Modelo de datos (bucket `microclima`)

| Medición | Etiquetas | Campos |
|---|---|---|
| `microclima` | `sala`, `dispositivo` | `temperatura`, `humedad`, `luz`, `confort` (0 verde, 1 amarillo, 2 rojo), `ewma_*`, `z_*`, `z_ewma_*`, `anomalia_*`, `anomalia` |
| `estado_nodo` | `sala`, `dispositivo` | `online` (0 o 1) |

Los campos con `*` existen para `temperatura` y `humedad`.

## Detección de anomalías

Con las últimas 30 lecturas normales se calculan un z-score móvil y una carta EWMA (λ = 0,2).
Hay anomalía cuando ambos superan 3. Necesita 15 lecturas (2,5 minutos) de calentamiento.
Los valores anómalos no entran en la ventana. Si el cambio dura 30 lecturas (5 minutos), pasa
a ser el nuevo comportamiento normal. Limitación: no detecta cambios muy lentos.

### Evaluación

Se anotan los periodos en `evaluacion/tramos.csv` y los eventos provocados en `evaluacion/eventos.csv`.
El script compara umbral fijo, z-score, EWMA y la combinación:

```
docker compose run --rm --no-deps --user 0 -v ./evaluacion:/ev -v ./servicio:/app:ro servicio python /ev/evaluar.py
```

Resultados del 25 de noviembre (3,32 h, 4 eventos provocados, en `evaluacion/resultados.txt`):

| Método | Detectados | Falsas alarmas | Precisión | Recall |
|---|---|---|---|---|
| Umbral fijo (confort rojo) | 1 de 4 | 5 | 0,17 | 0,25 |
| z-score | 3 de 4 | 2 | 0,60 | 0,75 |
| EWMA | 3 de 4 | 2 | 0,60 | 0,75 |
| z-score y EWMA | 3 de 4 | 2 | 0,60 | 0,75 |

Son pocos eventos: los porcentajes son orientativos. Las dos falsas alarmas son subidas rápidas de
humedad sin causa confirmada. En esta prueba, combinar los métodos no mejoró frente a usar solo uno.

## Seguridad

Antes del primer arranque, crear certificados y usuarios. Copia `MQTT_NODO_PASS` de `.env` a
`config.h`. Si se vuelve a ejecutar, hay que cargar otra vez el firmware (cambia la CA):

```
docker compose run --rm crear-seguridad
```

`MOSQUITTO_CONF` en `.env` elige el escenario. Aplicar con `docker compose up -d`:

| Valor | Escenario |
|---|---|
| `mosquitto.inseguro.conf` | Antes: 1883 sin cifrar, sin usuario y sin ACL |
| `mosquitto.seguro.conf` | Después: solo 8883 con TLS, usuario y ACL |

Demostración (`antes.sh` inyecta lecturas falsas en `nodo01`):

```
docker compose run --rm atacante /demo/antes.sh
docker compose run --rm atacante /demo/despues.sh
docker compose run --rm captura /demo/captura.sh 1883 30
docker compose run --rm captura /demo/captura.sh 8883 30
```

Limitaciones: el ESP32 no comprueba la fecha de vencimiento del certificado, su clave está en
la flash sin cifrar, y Grafana usa HTTP (por eso solo escucha en este PC).

## Prueba sin ESP32

Solo en el escenario inseguro. Publica datos falsos en la sala `pruebas`, dispositivo `simulador`:

```
docker compose exec servicio python simulador.py --lecturas 60 --pico 3
```
