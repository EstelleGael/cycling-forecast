"""Importa entrenamientos desde archivos de Strava o Garmin (.fit, .tcx, .gpx).

Son archivos que la propia persona descarga de su cuenta, así que no hace falta
permiso de Strava ni de Garmin.
"""
import gzip
import io
import math
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta
from pathlib import Path

import fitdecode
import gradio as gr
import pandas as pd

import nube

TAMANO_MAXIMO = 25 * 1024 * 1024
DIAS_MAXIMOS = 90
MAXIMO_ARCHIVOS = 50


def _leer_bytes(ruta):
    ruta = Path(ruta)
    if ruta.stat().st_size > TAMANO_MAXIMO:
        raise ValueError("el archivo es demasiado grande")
    datos = ruta.read_bytes()
    nombre = ruta.name.lower()
    if nombre.endswith(".gz"):  # Strava entrega algunos archivos comprimidos
        with gzip.GzipFile(fileobj=io.BytesIO(datos)) as f:
            datos = f.read(TAMANO_MAXIMO + 1)
        if len(datos) > TAMANO_MAXIMO:
            raise ValueError("el archivo es demasiado grande")
        nombre = nombre[:-3]
    return datos, Path(nombre).suffix


def _fecha(texto):
    return datetime.fromisoformat(texto.strip().replace("Z", "+00:00"))


def _desde_fit(datos):
    with fitdecode.FitReader(io.BytesIO(datos)) as lector:
        for marco in lector:
            if marco.frame_type == fitdecode.FIT_FRAME_DATA and marco.name == "session":
                def valor(campo):
                    return marco.get_value(campo, fallback=None)
                return {
                    "inicio": valor("start_time"),
                    "segundos": valor("total_timer_time"),
                    "metros": valor("total_distance") or 0,
                    "watts": valor("avg_power"),
                }
    raise ValueError("no contiene un entrenamiento")


def _xml(datos):
    if b"<!DOCTYPE" in datos[:2000] or b"<!ENTITY" in datos:
        raise ValueError("formato no permitido")
    raiz = ET.fromstring(datos.lstrip())
    for e in raiz.iter():
        e.tag = e.tag.split("}")[-1]  # quita el espacio de nombres
    return raiz


def _desde_tcx(datos):
    vueltas = _xml(datos).findall(".//Lap")
    if not vueltas:
        raise ValueError("no contiene un entrenamiento")
    watts = [float(w.text) for v in vueltas for w in v.iter("Watts")]
    return {
        "inicio": _fecha(vueltas[0].get("StartTime")),
        "segundos": sum(float(v.findtext("TotalTimeSeconds", "0")) for v in vueltas),
        "metros": sum(float(v.findtext("DistanceMeters", "0")) for v in vueltas),
        "watts": sum(watts) / len(watts) if watts else None,
    }


def _desde_gpx(datos):
    puntos = [(float(p.get("lat")), float(p.get("lon")), p.findtext("time"))
              for p in _xml(datos).iter("trkpt")]
    tiempos = [_fecha(t) for _, _, t in puntos if t]
    if len(tiempos) < 2:
        raise ValueError("no tiene horas registradas")
    metros = 0.0
    for (la1, lo1, _), (la2, lo2, _) in zip(puntos, puntos[1:]):
        p1, p2 = math.radians(la1), math.radians(la2)
        a = (math.sin((p2 - p1) / 2) ** 2
             + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lo2 - lo1) / 2) ** 2)
        metros += 2 * 6_371_000 * math.asin(math.sqrt(a))
    return {"inicio": tiempos[0], "segundos": (tiempos[-1] - tiempos[0]).total_seconds(),
            "metros": metros, "watts": None}


def leer_archivo(ruta, ftp):
    """Devuelve una actividad lista para guardar."""
    datos, extension = _leer_bytes(ruta)
    lectores = {".fit": _desde_fit, ".tcx": _desde_tcx, ".gpx": _desde_gpx}
    if extension not in lectores:
        raise ValueError("solo se aceptan .fit, .tcx o .gpx")
    s = lectores[extension](datos)
    if not s["inicio"] or not s["segundos"]:
        raise ValueError("le faltan la fecha o la duración")

    minutos = min(max(round(s["segundos"] / 60), 1), 720)
    # Esfuerzo (1-10) a partir de la potencia media; sin potencia se supone moderado
    esfuerzo = 5
    if s["watts"] and ftp:
        esfuerzo = int(min(max(round((s["watts"] / ftp - 0.45) / 0.055), 1), 10))
    if esfuerzo >= 7:
        tipo = "Intervalos"
    elif minutos >= 150:
        tipo = "Salida larga"
    else:
        tipo = "Rodaje suave"
    inicio = s["inicio"].astimezone() if s["inicio"].tzinfo else s["inicio"]
    return {"fecha": inicio.date().isoformat(), "tipo": tipo, "minutos": minutos,
            "km": round(min(s["metros"] / 1000, 400), 1), "esfuerzo": esfuerzo}


def juntar(actividades):
    """La base guarda una fila por día y tipo: las repetidas del mismo día se suman."""
    juntas = {}
    for a in actividades:
        clave = (a["fecha"], a["tipo"])
        if clave not in juntas:
            juntas[clave] = dict(a)
            continue
        b = juntas[clave]
        total = b["minutos"] + a["minutos"]
        b["esfuerzo"] = round((b["esfuerzo"] * b["minutos"] + a["esfuerzo"] * a["minutos"]) / total)
        b["minutos"] = min(total, 720)
        b["km"] = round(min(b["km"] + a["km"], 400), 1)
    return sorted(juntas.values(), key=lambda a: a["fecha"], reverse=True)


def importar(sesion, archivos, ftp):
    if not archivos:
        raise gr.Error("Primero elige uno o varios archivos.")
    if len(archivos) > MAXIMO_ARCHIVOS:
        raise gr.Error(f"Sube como máximo {MAXIMO_ARCHIVOS} archivos a la vez.")
    leidas, problemas = [], []
    limite = date.today() - timedelta(days=DIAS_MAXIMOS)
    for ruta in archivos:
        nombre = Path(ruta).name
        try:
            a = leer_archivo(ruta, ftp)
        except Exception as e:  # un archivo dañado no debe frenar a los demás
            problemas.append(f"{nombre}: {str(e)[:80]}")
            continue
        if not limite.isoformat() <= a["fecha"] <= (date.today() + timedelta(1)).isoformat():
            problemas.append(f"{nombre}: tiene más de {DIAS_MAXIMOS} días")
            continue
        if a not in leidas:  # el mismo entrenamiento subido dos veces cuenta una
            leidas.append(a)

    actividades = juntar(leidas)
    guardado = False
    if sesion and actividades:
        try:
            for a in actividades:
                nube.guardar_actividad(sesion, a)
            guardado = True
        except nube.ErrorNube as e:
            problemas.append(f"No se pudo guardar: {str(e)[:100]}")

    if not actividades:
        texto = "No se pudo importar ningún entrenamiento."
    elif guardado:
        texto = f"✅ **Entrenamientos guardados: {len(actividades)}.** Ya cuentan para tu racha y tu gemelo."
    else:
        texto = (f"Se leyeron {len(actividades)} entrenamientos, pero **no se guardaron**. "
                 "Inicia sesión en **Progreso** y vuelve a importar.")
    if problemas:
        texto += "\n\n" + "\n".join(f"- ⚠️ {p}" for p in problemas[:10])
    tabla = pd.DataFrame(
        [[a["fecha"], a["tipo"], a["minutos"], a["km"], a["esfuerzo"]] for a in actividades],
        columns=["Fecha", "Tipo", "Minutos", "Km", "Esfuerzo estimado"],
    )
    return texto, tabla
