"""Evalua la deteccion de anomalias con eventos anotados a mano.

Lee de evaluacion/:
  tramos.csv   nombre,inicio,fin             periodos que se evaluan
  eventos.csv  inicio,fin,accion,esperado    esperado: si | no

Horas de Colombia, formato 2026-11-25 16:30:00. `esperado=no` es un cambio
anotado que el metodo no deberia marcar: si lo marca, es falsa alarma.

Repite las mismas lecturas con varios metodos, usando detector.py sin cambiar
sus parametros. Cada tramo se calienta con los 10 minutos anteriores.

  episodio     anomalias separadas por 30 s o menos
  detectado    hay un episodio que empieza entre el inicio del evento y
               TOLERANCIA despues de su fin
  falsa alarma episodio que no corresponde a ningun evento esperado

Uso (raiz del proyecto, con los contenedores encendidos):
  docker compose run --rm --no-deps --user 0 -v ./evaluacion:/ev -v ./servicio:/app:ro servicio python /ev/evaluar.py
"""
import csv
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, "/app")
from detector import crear_detectores  # noqa: E402
from influxdb_client import InfluxDBClient  # noqa: E402

AQUI = Path(__file__).parent
BOGOTA = timezone(timedelta(hours=-5))
TOLERANCIA = timedelta(seconds=60)
SEPARACION = timedelta(seconds=30)
CALENTAMIENTO = timedelta(minutes=10)
VARIABLES = ("temperatura", "humedad")
# Que se considera anomalo en cada metodo (None: umbral fijo, sin detector).
REGLAS = {
    "umbral fijo": None,
    "z-score": lambda z, e: z,
    "EWMA": lambda z, e: e,
    "z-score y EWMA": lambda z, e: z and e,
}
ELEGIDO = "z-score y EWMA"
# Limites rojos de confort, los mismos del firmware.
FIJO = {"temperatura": (20, 30), "humedad": (30, 80)}


def hora(texto):
    return datetime.strptime(texto.strip(), "%Y-%m-%d %H:%M:%S").replace(tzinfo=BOGOTA)


def leer(nombre):
    with open(AQUI / nombre, encoding="utf-8-sig", newline="") as f:
        return [x for x in csv.DictReader(f) if x["inicio"]]


def lecturas(cliente, inicio, fin):
    q = f"""from(bucket: "{os.environ['INFLUX_BUCKET']}")
      |> range(start: {inicio.isoformat()}, stop: {fin.isoformat()})
      |> filter(fn: (r) => r._measurement == "microclima" and r.dispositivo == "nodo01")
      |> pivot(rowKey: ["_time"], columnKey: ["_field"], valueColumn: "_value")
      |> group() |> sort(columns: ["_time"])"""
    return [(r.get_time().astimezone(BOGOTA), r.values)
            for t in cliente.query_api().query(q) for r in t.records]


def aplicar(filas, regla):
    """Marca True/False por lectura, con detectores nuevos y su propia ventana."""
    detectores = crear_detectores()
    if regla:
        for d in detectores.values():
            d.regla = regla
    marcas = []
    for _, v in filas:
        marca = False
        for var in VARIABLES:
            x = v.get(var)
            if x is None:
                continue
            if regla is None:
                marca |= not FIJO[var][0] <= x <= FIJO[var][1]
            else:
                marca |= detectores[var].evaluar(x).anomalia
        marcas.append(marca)
    return marcas


def agrupar(filas, marcas, desde):
    eps = []
    for (t, _), m in zip(filas, marcas):
        if not m or t < desde:
            continue
        if eps and t - eps[-1][1] <= SEPARACION:
            eps[-1][1] = t
        else:
            eps.append([t, t])
    return eps


def texto(x, d=2):
    return "-" if x is None else f"{x:.{d}f}"


def main():
    tramos = [(x["nombre"], hora(x["inicio"]), hora(x["fin"])) for x in leer("tramos.csv")]
    eventos = [(hora(x["inicio"]), hora(x["fin"]), x["accion"], x["esperado"].strip().lower())
               for x in leer("eventos.csv")]
    for ini, fin, accion, esperado in eventos:
        if esperado not in ("si", "no") or fin < ini:
            sys.exit(f"Evento mal escrito: {ini} {accion}")
        if not any(a <= ini and fin <= b for _, a, b in tramos):
            sys.exit(f"El evento {ini:%d/%m %H:%M:%S} no cae dentro de ningun tramo")

    total = {m: {"det": 0, "falsas": 0, "retardos": []} for m in REGLAS}
    horas = 0.0
    n_esperados = 0
    with InfluxDBClient(url=os.environ["INFLUX_URL"], token=os.environ["INFLUX_TOKEN"],
                        org=os.environ["INFLUX_ORG"]) as cliente, \
            open(AQUI / "lecturas.csv", "w", encoding="utf-8", newline="") as salida:
        w = csv.writer(salida)
        w.writerow(["tramo", "hora", "temperatura", "humedad", "luz", "anomalia_en_vivo", *REGLAS])
        for nombre, ini, fin in tramos:
            filas = lecturas(cliente, ini - CALENTAMIENTO, fin)
            dentro = [v for t, v in filas if t >= ini]
            sin_dht = sum(v.get("temperatura") is None for v in dentro)
            horas += (fin - ini).total_seconds() / 3600
            esperados = [e for e in eventos if ini <= e[0] <= fin and e[3] == "si"]
            n_esperados += len(esperados)
            print(f"\n== {nombre}: {ini:%d/%m %H:%M} a {fin:%H:%M}, {len(dentro)} lecturas "
                  f"({sin_dht} sin DHT22), {len(esperados)} eventos esperados")

            marcas = {m: aplicar(filas, regla) for m, regla in REGLAS.items()}
            distintas = 0
            for i, (t, v) in enumerate(filas):
                if t < ini:
                    continue
                w.writerow([nombre, f"{t:%Y-%m-%d %H:%M:%S}", v.get("temperatura"),
                            v.get("humedad"), v.get("luz"), v.get("anomalia"),
                            *(int(marcas[m][i]) for m in REGLAS)])
                if v.get("anomalia") is not None:
                    distintas += int(v["anomalia"]) != int(marcas[ELEGIDO][i])
            print(f"   lecturas donde la repeticion difiere de lo marcado en vivo: {distintas}")

            for m in REGLAS:
                eps = agrupar(filas, marcas[m], ini)
                usados = set()
                for a, b, accion, _ in esperados:
                    suyos = [k for k, e in enumerate(eps) if a <= e[0] <= b + TOLERANCIA]
                    usados.update(suyos)
                    if suyos:
                        total[m]["det"] += 1
                        total[m]["retardos"].append((eps[suyos[0]][0] - a).total_seconds())
                    if m == ELEGIDO:
                        print(f"   {a:%H:%M:%S} {accion}: "
                              + ("DETECTADO" if suyos else "no detectado"))
                falsas = [e for k, e in enumerate(eps) if k not in usados]
                total[m]["falsas"] += len(falsas)
                for a, b in falsas if m == ELEGIDO else []:
                    print(f"   {a:%H:%M:%S}-{b:%H:%M:%S} FALSA ALARMA")

    print(f"\n{horas:.2f} h evaluadas, {n_esperados} eventos esperados\n")
    print(f"{'metodo':<16}{'detectados':>12}{'omitidos':>10}{'falsas':>8}{'falsas/h':>10}"
          f"{'precision':>11}{'recall':>8}{'retardo s':>11}")
    for m, r in total.items():
        alarmas = r["det"] + r["falsas"]
        ret = sorted(r["retardos"])
        print(f"{m:<16}{r['det']:>12}{n_esperados - r['det']:>10}{r['falsas']:>8}"
              f"{texto(r['falsas'] / horas if horas else None):>10}"
              f"{texto(r['det'] / alarmas if alarmas else None):>11}"
              f"{texto(r['det'] / n_esperados if n_esperados else None):>8}"
              f"{texto(ret[len(ret) // 2] if ret else None, 0):>11}")


if __name__ == "__main__":
    main()
