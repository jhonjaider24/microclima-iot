# Crea certificados y usuarios. La clave privada de la CA no se conserva.
set -e
[ -n "$MQTT_NODO_PASS" ] && [ -n "$MQTT_SERVICIO_PASS" ] || { echo "Faltan claves en .env"; exit 1; }
mkdir -p /salida/certs
T=$(mktemp -d)
cd "$T"
openssl req -x509 -newkey rsa:2048 -nodes -sha256 -days 365 -keyout ca.key -out ca.crt \
  -subj "/CN=CA Microclima" -addext "basicConstraints=critical,CA:TRUE" \
  -addext "keyUsage=critical,keyCertSign,cRLSign" 2>/dev/null
openssl req -newkey rsa:2048 -nodes -keyout server.key -out server.csr -subj "/CN=microclima-broker" 2>/dev/null
echo "subjectAltName=DNS:microclima-broker,DNS:mosquitto,DNS:localhost
basicConstraints=CA:FALSE
extendedKeyUsage=serverAuth" > ext
openssl x509 -req -in server.csr -CA ca.crt -CAkey ca.key -CAcreateserial -days 365 -sha256 \
  -extfile ext -out server.crt 2>/dev/null
openssl verify -CAfile ca.crt server.crt
mosquitto_passwd -b -c passwd nodo01 "$MQTT_NODO_PASS"
mosquitto_passwd -b passwd servicio "$MQTT_SERVICIO_PASS"
cp ca.crt server.crt server.key /salida/certs/
cp passwd /salida/config/passwd
# Solo el usuario mosquitto (1883) puede leer las claves.
chown 1883:1883 /salida/config/passwd /salida/certs/server.key
chmod 600 /salida/config/passwd /salida/certs/server.key
{
  echo "// Generado por seguridad/crear_seguridad.sh"
  echo "#pragma once"
  echo "const char CA_CERT[] = R\"PEM("
  cat ca.crt
  echo ")PEM\";"
} > /include/ca.h
rm -rf "$T"
echo "Listo: certificados, usuarios y firmware/include/ca.h"
