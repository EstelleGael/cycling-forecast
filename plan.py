"""Convierte las horas de cada semana en sesiones concretas."""
import math
import tempfile
from pathlib import Path

import pandas as pd

# nombre, series, % de FTP (mínimo, máximo); cambia según avanza la temporada
INTERVALOS = [
    ("Sweet spot", "3×12 min", 0.88, 0.94),
    ("Umbral", "3×10 min", 0.95, 1.00),
    ("VO2max", "5×3 min", 1.08, 1.18),
]


def _duracion(horas):
    minutos = int(round(horas * 60 / 5) * 5)
    h, m = divmod(minutos, 60)
    if not h:
        return f"{m} min"
    return f"{h} h {m:02d}" if m else f"{h} h"


def semana_de_entrenamiento(horas, fase, avance, ftp):
    """avance: posición en la temporada, de 0 a 1."""
    nombre, series, bajo, alto = INTERVALOS[min(int(avance * 3), 2)]
    if fase == "Descarga":
        n_intervalos = 0
    elif fase == "Puesta a punto" or horas < 6:
        n_intervalos = 1
    else:
        n_intervalos = 2

    dur_intervalo = min(1.25, horas * 0.3)
    larga = min(5.0, max(dur_intervalo, horas * 0.38))
    resto = max(horas - n_intervalos * dur_intervalo - larga, 0)

    if resto < 0.5:  # muy poco para una sesión aparte
        larga += resto
        resto = 0
    n_suaves = min(math.ceil(resto / 1.75), 5)  # como mucho 5; si sobra, son más largos

    zona_suave = f"{0.56 * ftp:.0f}-{0.75 * ftp:.0f} W"
    if n_intervalos:
        intervalos = (f"{n_intervalos} × {nombre} {series} a {bajo * ftp:.0f}-{alto * ftp:.0f} W "
                      f"({_duracion(dur_intervalo)} por sesión)")
    else:
        intervalos = "Sin intervalos"
    suaves = f"{n_suaves} × {_duracion(resto / n_suaves)}" if n_suaves else "Ninguno"

    return {
        "Intervalos": intervalos,
        "Salida larga": f"{_duracion(larga)} a {zona_suave}",
        "Rodajes suaves": suaves,
    }


def crear_plan(temporada, ftp):
    """Tabla con una fila por semana a partir de la temporada simulada."""
    total = len(temporada)
    filas = []
    for s in temporada.itertuples():
        filas.append({
            "Semana": s.semana,
            "Fase": s.fase,
            "Horas": round(s.horas, 1),
            **semana_de_entrenamiento(s.horas, s.fase, (s.semana - 1) / total, ftp),
        })
    return pd.DataFrame(filas)


def exportar_csv(tabla):
    ruta = Path(tempfile.mkdtemp()) / "plan_de_entrenamiento.csv"
    tabla.to_csv(ruta, index=False, encoding="utf-8-sig")  # utf-8-sig para Excel
    return str(ruta)
