# Escenario DESPUES: los mismos ataques contra el broker protegido.
BASE=usc/iot/microclima/aula01/nodo01
FALSA='{"temperatura":55.0,"humedad":20.0,"luz":100,"confort":"rojo"}'
CA=/certs/ca.crt

probar() {
  echo
  echo "== $1"
  shift
  if SALIDA=$(timeout 20 "$@" 2>&1); then COD=0; else COD=$?; fi
  [ -n "$SALIDA" ] && echo "$SALIDA"
  if [ "$COD" -eq 0 ] && ! echo "$SALIDA" | grep -qiE "not authorized|denied"; then
    echo "-> PERMITIDO"
  else
    echo "-> RECHAZADO"
  fi
}

probar "1. El mismo ataque de antes: puerto 1883 sin cifrar" \
  mosquitto_pub -h mosquitto -p 1883 -t "$BASE/telemetria" -m "$FALSA"
# Sin --cafile, mosquitto_pub usa TLS con las CA del sistema, que no incluyen la nuestra.
probar "2. Puerto 8883 sin el certificado de nuestra CA" \
  mosquitto_pub -h mosquitto -p 8883 -t "$BASE/telemetria" -m "$FALSA"
probar "3. Con TLS, sin usuario" \
  mosquitto_pub -h mosquitto -p 8883 --cafile $CA -t "$BASE/telemetria" -m "$FALSA"
probar "4. Con TLS y clave equivocada" \
  mosquitto_pub -h mosquitto -p 8883 --cafile $CA -u nodo01 -P incorrecta -t "$BASE/telemetria" -m "$FALSA"
probar "5. Espiar con TLS, sin usuario" \
  mosquitto_sub -h mosquitto -p 8883 --cafile $CA -t "$BASE/#" -C 1 -W 12
probar "6. ACL: nodo01 intenta publicar como nodo02" \
  mosquitto_pub -V 5 -q 1 -h mosquitto -p 8883 --cafile $CA -u nodo01 -P "$MQTT_NODO_PASS" \
  -t usc/iot/microclima/aula01/nodo02/telemetria -m "$FALSA"
probar "7. ACL: servicio (solo lectura) intenta publicar" \
  mosquitto_pub -V 5 -q 1 -h mosquitto -p 8883 --cafile $CA -u servicio -P "$MQTT_SERVICIO_PASS" \
  -t "$BASE/telemetria" -m "$FALSA"
probar "8. Control: servicio lee con su clave (debe ser PERMITIDO)" \
  mosquitto_sub -h mosquitto -p 8883 --cafile $CA -u servicio -P "$MQTT_SERVICIO_PASS" \
  -t "$BASE/telemetria" -C 1 -W 15
