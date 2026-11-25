# Análisis de la superficie de ataque

Borrador para revisión del grupo. Metodología: STRIDE para identificar amenazas y OWASP IoT
Top 10 (2018) como lista de control. Alcance: un nodo, el servidor en contenedores y la red local.

**Estado** de cada medida: *probada* (hay evidencia), *aplicada* (configurada, sin prueba propia)
o *pendiente* (solo propuesta).

## 1. Activos

| # | Activo | Qué se protege | Importancia |
|---|---|---|---|
| A1 | Lecturas e histórico | Integridad: con datos falsos se toman malas decisiones | Alta |
| A2 | Credenciales MQTT, InfluxDB y Grafana | Confidencialidad | Alta |
| A3 | Clave del WiFi guardada en el nodo | Confidencialidad: da acceso a la red del lugar | Alta |
| A4 | Clave privada del broker (`server.key`) | Confidencialidad: permite suplantar el broker | Alta |
| A5 | Disponibilidad del broker, la base y el dashboard | Disponibilidad | Media |
| A6 | Firmware y montaje del nodo | Integridad | Media |
| A7 | Privacidad de los ocupantes | Luz y temperatura permiten inferir si hay personas | Media |

## 2. Puntos de entrada

| # | Punto de entrada | Tipo | Exposición actual |
|---|---|---|---|
| E1 | Puerto USB/serie del ESP32 | Dispositivo | Acceso físico, sin protección |
| E2 | Sensores DHT22 y LDR | Dispositivo | Acceso físico |
| E3 | Red WiFi | Comunicación | WPA2-Personal; red aparte en la presentación |
| E4 | MQTT con TLS, puerto 8883 | Comunicación / servicio | Red local, con usuario y ACL |
| E5 | MQTT sin cifrar, puerto 1883 | Servicio | Cerrado en modo seguro. En modo inseguro, solo desde el propio PC |
| E6 | InfluxDB, puerto 8086 | Servicio | Solo desde el propio PC; pide credenciales |
| E7 | Grafana, puerto 3000 | Aplicación | Solo desde el propio PC; pide credenciales; HTTP |
| E8 | PC anfitrión, Docker y archivos del proyecto | Servicio | `.env`, certificados y `config.h` están en disco |
| E9 | Librerías e imágenes de contenedor | Cadena de suministro | Descargadas de repositorios públicos |

Comprobado el 25 de noviembre: desde la IP de la red local, 1883, 3000 y 8086 no aceptan conexiones
y 8883 sí. Grafana e InfluxDB responden 401 sin credenciales.

## 3. Amenazas (STRIDE) y mitigaciones

Probabilidad (P) e impacto (I): A alta, M media, B baja. Se estiman **sin** la mitigación.

| # | Amenaza | STRIDE | Entrada | P | I | Mitigación | Estado |
|---|---|---|---|---|---|---|---|
| T1 | Un cliente no autorizado publica lecturas falsas como si fuera el nodo | S, T | E4, E5 | A | A | Usuario y clave, sin acceso anónimo, 1883 cerrado | Probada |
| T2 | Se captura el tráfico y se leen datos y tópicos | I | E3, E4 | A | M | TLS 1.2 o superior | Probada |
| T3 | Un cliente se suscribe y espía los datos | I | E4 | A | M | Usuario, clave y ACL | Probada (sin usuario) |
| T4 | Con la clave de un nodo se suplanta a otro | S, E | E4 | M | A | ACL: `nodo01` solo publica en sus tópicos | Probada |
| T5 | Con la clave del servicio se publican datos | E, T | E4 | B | A | ACL: `servicio` solo lee | Probada |
| T6 | Un broker falso se hace pasar por el real | S, I | E3, E4 | M | A | El nodo y el servicio verifican la CA y el nombre del broker | Aplicada |
| T7 | Se adivina una clave por fuerza bruta | S | E4, E6, E7 | M | A | Claves aleatorias largas. Falta limitar intentos en el broker | Aplicada en parte |
| T8 | Se roba la placa y se extraen la clave del WiFi y la de MQTT de la flash | I | E1 | M | A | Cifrado de flash y NVS, arranque seguro | Pendiente |
| T9 | Se carga otro firmware por USB | T, E | E1 | M | A | Arranque seguro, caja cerrada | Pendiente |
| T10 | Se altera el sensor (calor, aliento, tapar el LDR) | T | E2 | A | M | Detección de anomalías; ubicación protegida | Probada en parte |
| T11 | Datos falsos verosímiles enviados con una clave robada | T | E4 | B | A | Revocar y cambiar claves; la detección de anomalías **no** basta | Pendiente |
| T12 | Saturar el broker con conexiones o mensajes | D | E4 | M | M | Límites de conexiones y tamaño de mensaje en Mosquitto | Pendiente |
| T13 | Interferir o desautenticar el WiFi | D | E3 | M | M | Reconexión automática y cola local de 1 hora | Probada con broker apagado |
| T14 | Cae el broker o el servidor | D | E4, E8 | M | M | Reinicio automático, última voluntad, cola en el nodo | Probada (broker, 1 minuto) |
| T15 | Mensajes malformados o fuera de rango | T, D | E4 | M | M | Validación de tipo, rango y `edad_ms`; descarte sin detener el servicio | Probada |
| T16 | Se accede al dashboard o a la base sin permiso | I, E | E6, E7 | M | A | Solo escuchan en el PC; piden credenciales | Probada |
| T17 | Se filtran `.env`, `config.h` o `server.key` | I | E8 | M | A | Excluidos del repositorio. La carpeta está en OneDrive: usar una fuera de la nube | Aplicada en parte |
| T18 | El servicio comprometido administra toda la base, porque usa el token de administrador | E | E6, E8 | B | A | Token limitado a leer y escribir en el bucket `microclima` | Pendiente |
| T19 | Alguien niega haber hecho un cambio | R | E4, E7 | B | B | Registros del broker con usuario; falta conservarlos | Aplicada en parte |
| T20 | Dependencia o imagen vulnerable | T, E | E9 | B | M | Versiones fijadas en parte; actualizar periódicamente | Aplicada en parte |
| T21 | Se reenvía un mensaje capturado | T, S | E4 | B | M | TLS evita la repetición dentro del canal | Aplicada |
| T22 | Se inyectan datos por el modo inseguro en una red ajena | S, T | E4, E5 | M | A | Usar ese modo solo en un hotspot propio durante la demostración | Aplicada (procedimiento) |

Sobre T22: la regla "Docker Desktop Backend" del firewall de Windows admite conexiones entrantes en
redes públicas, y en modo inseguro el 8883 acepta clientes anónimos.

## 4. Componente demostrado: MQTT con TLS, autenticación y ACL

Responde a T1 a T5. Evidencias en `evidencias/`.

| Prueba | Antes | Después | Evidencia |
|---|---|---|---|
| Publicar datos falsos sin credenciales | Aceptado: 3 lecturas de 55 °C guardadas (25 nov, 01:10) | Rechazado | `antes_ataque.txt`, `01_grafana_ataque.png`, `02_ataque_rechazado.png` |
| Espiar los tópicos sin credenciales | Permitido | Rechazado | `antes_ataque.txt`, `02_ataque_rechazado.png` |
| Leer el tráfico capturado | Tópico y valores legibles | Contenido ilegible | `antes_captura_1883.txt`, `06_trafico_cifrado.png` |
| Conectar sin nuestra CA | No había certificados | Conexión fallida: el cliente no confía en el broker | `02_ataque_rechazado.png` |
| Clave equivocada | No había claves | Rechazado | `02_ataque_rechazado.png` |
| `nodo01` publica como `nodo02` | Sin restricción | Rechazado por la ACL | `02_ataque_rechazado.png` |
| `servicio` intenta publicar | Sin restricción | Rechazado por la ACL | `02_ataque_rechazado.png` |
| Lectura autorizada (control) | – | Permitida | `02_ataque_rechazado.png` |

El atacante se ejecutó en un contenedor de la misma red Docker que el broker.

## 5. OWASP IoT Top 10 (2018)

| Categoría | Situación en el proyecto |
|---|---|
| I1 Contraseñas débiles o fijas | Claves aleatorias; la del nodo queda compilada en el firmware |
| I2 Servicios de red inseguros | Solo 8883 expuesto, con TLS y usuario |
| I3 Interfaces inseguras | Grafana e InfluxDB solo locales, pero por HTTP |
| I4 Sin actualización segura | No hay OTA: se actualiza por USB |
| I5 Componentes inseguros u obsoletos | Versiones conocidas; sin revisión automática |
| I6 Privacidad insuficiente | No se guardan datos personales; se puede inferir presencia |
| I7 Transferencia y almacenamiento inseguros | Tránsito nodo–broker cifrado; flash y base sin cifrar |
| I8 Falta de gestión de dispositivos | Estado en línea por última voluntad; sin inventario ni revocación |
| I9 Configuración insegura por defecto | El modo por defecto de la plantilla es el seguro |
| I10 Falta de protección física | Placa y USB expuestos |

## 6. Riesgos que quedan

1. **Acceso físico (T8, T9).** Es el mayor riesgo restante: quien tenga la placa puede leer sus claves.
2. **Clave robada con datos verosímiles (T11).** Los pasaría la autenticación y quizá el detector.
3. **Token de administrador (T18)** en el servicio y en Grafana.
4. **El ESP32 no comprueba la fecha** de vencimiento del certificado.
5. **Grafana por HTTP:** antes de abrirlo a otros equipos necesita HTTPS.
6. **Saturación (T12):** no se probó ni se limitó.

Mejoras propuestas, en orden: token limitado de InfluxDB, límites en Mosquitto, cifrado de flash y
NVS, HTTPS en Grafana y actualización OTA firmada.
