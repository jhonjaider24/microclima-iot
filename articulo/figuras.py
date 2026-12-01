"""Genera las graficas SVG del articulo a partir de evaluacion/lecturas.csv.

Uso: python articulo/figuras.py   (desde la raiz del proyecto, sin librerias externas)
"""
import csv
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SALIDA = Path(__file__).resolve().parent

AZUL, ROJO, NAR, GRIS, TXT = "#2563a8", "#c62828", "#e08a1e", "#9aa3ad", "#222"


def cargar(tramo):
    filas = []
    with open(RAIZ / "evaluacion" / "lecturas.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["tramo"] != tramo or not r["temperatura"]:
                continue
            t = datetime.strptime(r["hora"], "%Y-%m-%d %H:%M:%S")
            filas.append((t.hour * 60 + t.minute + t.second / 60, float(r["temperatura"]),
                          float(r["humedad"]), r["z-score y EWMA"] == "1"))
    return filas


def eventos():
    ev = []
    with open(RAIZ / "evaluacion" / "eventos.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            a = datetime.strptime(r["inicio"], "%Y-%m-%d %H:%M:%S")
            b = datetime.strptime(r["fin"], "%Y-%m-%d %H:%M:%S")
            ev.append((a.hour * 60 + a.minute + a.second / 60, b.hour * 60 + b.minute + b.second / 60 + 0.01,
                       r["accion"].split(" (")[0], r["esperado"] == "si"))
    return ev


def hhmm(m):
    return f"{int(m // 60):02d}:{int(m % 60):02d}"


def panel(filas, col, x0, x1, y0, y1, top, h, W, ML, MR, ylabel, ticks_y, bandas, ticks_x, mostrar_x):
    sx = lambda m: ML + (m - x0) / (x1 - x0) * (W - ML - MR)
    sy = lambda v: top + h - (v - y0) / (y1 - y0) * h
    s = []
    for a, b, nombre, esp in bandas:
        s.append(f'<rect x="{sx(a):.1f}" y="{top}" width="{max(sx(b) - sx(a), 2):.1f}" height="{h}" '
                 f'fill="{"#f4d9a8" if esp else "#dfe4ea"}"/>')
    for v in ticks_y:
        s.append(f'<line x1="{ML}" x2="{W - MR}" y1="{sy(v):.1f}" y2="{sy(v):.1f}" stroke="#e6e6e6"/>')
        s.append(f'<text x="{ML - 4}" y="{sy(v) + 3:.1f}" text-anchor="end">{v:g}</text>')
    for m in ticks_x:
        s.append(f'<line x1="{sx(m):.1f}" x2="{sx(m):.1f}" y1="{top + h}" y2="{top + h + 3}" stroke="{TXT}"/>')
        if mostrar_x:
            s.append(f'<text x="{sx(m):.1f}" y="{top + h + 13}" text-anchor="middle">{hhmm(m)}</text>')
    s.append(f'<rect x="{ML}" y="{top}" width="{W - ML - MR}" height="{h}" fill="none" stroke="#888"/>')
    pts = " ".join(f"{sx(f[0]):.1f},{sy(f[col]):.1f}" for f in filas)
    s.append(f'<polyline points="{pts}" fill="none" stroke="{AZUL}" stroke-width="1.2"/>')
    for f in filas:
        if f[3]:
            s.append(f'<circle cx="{sx(f[0]):.1f}" cy="{sy(f[col]):.1f}" r="1.9" fill="{ROJO}"/>')
    s.append(f'<text transform="translate(11,{top + h / 2}) rotate(-90)" text-anchor="middle">{ylabel}</text>')
    return s


def svg(W, H, cuerpo):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" '
            f'font-family="Arial, Helvetica, sans-serif" font-size="9" fill="{TXT}">' + "".join(cuerpo) + "</svg>")


def figura_eventos():
    f = cargar("prueba de eventos")
    ev = eventos()
    W, ML, MR = 520, 40, 8
    x0, x1 = f[0][0], f[-1][0]
    ticks = [m for m in range(int(x0) + 1, int(x1) + 1) if m % 5 == 0]
    c = panel(f, 2, x0, x1, 30, 75, 18, 95, W, ML, MR, "Humedad (%)", [30, 45, 60, 75], ev, ticks, False)
    c += panel(f, 1, x0, x1, 28, 50, 128, 85, W, ML, MR, "Temp. (°C)", [30, 40, 50], ev, ticks, True)
    sx = lambda m: ML + (m - x0) / (x1 - x0) * (W - ML - MR)
    for a, b, nombre, esp in ev:
        etiqueta = {"soplo 1": "S1", "soplo 2": "S2", "soplo 3": "S3", "secador": "Secador",
                    "luz apagada y ventilador encendido": "C1", "luz encendida sin ventilador": "C2"}.get(nombre, nombre)
        c.append(f'<text x="{sx((a + b) / 2):.1f}" y="13" text-anchor="middle" font-weight="bold">{etiqueta}</text>')
    y = 240
    c.append(f'<line x1="{ML}" x2="{ML + 16}" y1="{y}" y2="{y}" stroke="{AZUL}" stroke-width="1.5"/>'
             f'<text x="{ML + 20}" y="{y + 3}">Lectura</text>'
             f'<circle cx="{ML + 72}" cy="{y}" r="2.5" fill="{ROJO}"/><text x="{ML + 78}" y="{y + 3}">Anomalía</text>'
             f'<rect x="{ML + 128}" y="{y - 5}" width="12" height="10" fill="#f4d9a8"/>'
             f'<text x="{ML + 144}" y="{y + 3}">Evento provocado</text>'
             f'<rect x="{ML + 232}" y="{y - 5}" width="12" height="10" fill="#dfe4ea"/>'
             f'<text x="{ML + 248}" y="{y + 3}">Control (no debe alarmar)</text>')
    (SALIDA / "fig_eventos.svg").write_text(svg(W, 250, c), encoding="utf-8")


def figura_reposo():
    f = cargar("reposo tarde")
    W, ML, MR = 520, 40, 8
    x0, x1 = f[0][0], f[-1][0]
    ticks = [m for m in range(int(x0) + 1, int(x1) + 1) if m % 15 == 0]
    c = panel(f, 2, x0, x1, 60, 90, 8, 95, W, ML, MR, "Humedad (%)", [60, 70, 80, 90], [], ticks, True)
    (SALIDA / "fig_reposo.svg").write_text(svg(W, 122, c), encoding="utf-8")


if __name__ == "__main__":
    figura_eventos()
    figura_reposo()
    print("listo")
