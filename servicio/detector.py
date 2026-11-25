"""Deteccion de anomalias con z-score movil y carta de control EWMA.

Para cada lectura nueva x se calcula, con las ultimas `ventana` lecturas
normales (sin incluir x):

  media, sigma = estadisticos de la ventana (sigma nunca menor a sigma_min)
  z      = (x - media) / sigma
  ewma   = lam * x + (1 - lam) * ewma_anterior
  z_ewma = (ewma - media) / (sigma * sqrt(lam / (2 - lam)))

La lectura es anomala cuando |z| y |z_ewma| superan `umbral`. Exigir los dos
reduce las falsas alarmas: el z-score solo mira la lectura actual y el EWMA
exige que el cambio sea grande o que se mantenga.

sigma_min evita que, en un cuarto muy estable, el ruido propio del DHT22
(resolucion de 0,1) se marque como anomalia.
"""
from collections import deque
from dataclasses import dataclass
from math import sqrt
from statistics import fmean, pstdev


@dataclass
class Resultado:
    z: float
    ewma: float
    z_ewma: float
    supera_z: bool
    supera_ewma: bool
    anomalia: bool


class Detector:
    def __init__(self, sigma_min, ventana=30, minimo=15, umbral=3.0, lam=0.2,
                 max_consecutivas=30, regla=None):
        self.sigma_min = sigma_min
        self.minimo = minimo
        self.umbral = umbral
        self.lam = lam
        self.max_consecutivas = max_consecutivas
        # Solo se cambia en evaluacion/, para comparar metodos.
        self.regla = regla or (lambda z, e: z and e)
        self.normales = deque(maxlen=ventana)
        self.recientes = deque(maxlen=ventana)
        self.ewma = None
        self.consecutivas = 0

    def evaluar(self, x: float) -> Resultado:
        self.recientes.append(x)
        self.ewma = x if self.ewma is None else self.lam * x + (1 - self.lam) * self.ewma

        # Calentamiento: todavia no hay historia para comparar.
        if len(self.normales) < self.minimo:
            self.normales.append(x)
            return Resultado(0.0, self.ewma, 0.0, False, False, False)

        media = fmean(self.normales)
        sigma = max(pstdev(self.normales), self.sigma_min)
        z = (x - media) / sigma
        z_ewma = (self.ewma - media) / (sigma * sqrt(self.lam / (2 - self.lam)))
        supera_z = abs(z) > self.umbral
        supera_ewma = abs(z_ewma) > self.umbral
        anomalia = self.regla(supera_z, supera_ewma)

        if anomalia:
            # Un valor anomalo no entra a la ventana, para no contaminarla.
            self.consecutivas += 1
            if self.consecutivas >= self.max_consecutivas:
                # El cambio se mantuvo: es el nuevo comportamiento normal.
                self.normales.clear()
                self.normales.extend(self.recientes)
                self.consecutivas = 0
        else:
            self.consecutivas = 0
            self.normales.append(x)

        return Resultado(z, self.ewma, z_ewma, supera_z, supera_ewma, anomalia)


def crear_detectores():
    """Un detector por variable. sigma_min en las unidades de la variable."""
    return {"temperatura": Detector(sigma_min=0.3), "humedad": Detector(sigma_min=1.0)}
