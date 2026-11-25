# Muestra lo que ve alguien que captura el trafico que llega al broker.
PUERTO=${1:-1883}
SEG=${2:-30}
echo "== Captura de $SEG s en el puerto $PUERTO"
timeout "$SEG" tcpdump -l -A -n -s 0 -i eth0 "tcp dst port $PUERTO and tcp[tcpflags] & tcp-push != 0" 2>/dev/null
exit 0
