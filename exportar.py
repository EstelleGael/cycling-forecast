"""Convierte las sesiones en archivos para Zwift (.zwo) y Garmin (.fit).

Cada sesión trae "bloques": (nombre, segundos, % FTP mínimo, % FTP máximo, intensidad)
con intensidad "calentar", "activo", "descanso" o "enfriar".
"""
import re
import struct
import tempfile
import time
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

import gradio as gr

INTENSIDAD_FIT = {"activo": 0, "descanso": 1, "calentar": 2, "enfriar": 3}
EPOCA_FIT = 631065600  # 1989-12-31, origen de las fechas FIT


def zwo(nombre, bloques):
    pasos = "\n".join(
        f'    <SteadyState Duration="{int(seg)}" Power="{(bajo + alto) / 2:.2f}"/>'
        for _, seg, bajo, alto, _ in bloques
    )
    return (f"<workout_file>\n  <author>Titanes Sport Clinic</author>\n"
            f"  <name>{escape(nombre)}</name>\n  <sportType>bike</sportType>\n"
            f"  <workout>\n{pasos}\n  </workout>\n</workout_file>\n")


def _crc(datos):
    tabla = [0x0000, 0xCC01, 0xD801, 0x1400, 0xF001, 0x3C00, 0x2800, 0xE401,
             0xA001, 0x6C00, 0x7800, 0xB401, 0x5000, 0x9C01, 0x8801, 0x4400]
    crc = 0
    for byte in datos:
        for mitad in (byte & 0xF, byte >> 4):
            tmp = tabla[crc & 0xF]
            crc = (crc >> 4) & 0x0FFF
            crc = crc ^ tmp ^ tabla[mitad]
    return crc


def _definicion(local, mensaje, campos):
    """campos: lista de (número, tamaño, tipo base)."""
    d = struct.pack("<BBBHB", 0x40 | local, 0, 0, mensaje, len(campos))
    return d + b"".join(struct.pack("<BBB", *c) for c in campos)


def _texto(s, largo):
    return s.encode("utf-8")[: largo - 1].decode("utf-8", "ignore").encode().ljust(largo, b"\0")


def fit(nombre, bloques, ftp):
    """Entrenamiento estructurado en formato FIT de Garmin."""
    ENUM, UINT16, UINT32, STRING = 0x00, 0x84, 0x86, 0x07
    cuerpo = _definicion(0, 0, [(0, 1, ENUM), (1, 2, UINT16), (2, 2, UINT16), (4, 4, UINT32)])
    cuerpo += struct.pack("<BBHHI", 0, 5, 255, 0, int(time.time()) - EPOCA_FIT)  # 5 = workout
    cuerpo += _definicion(1, 26, [(4, 1, ENUM), (6, 2, UINT16), (8, 32, STRING)])
    cuerpo += struct.pack("<BBH", 1, 2, len(bloques)) + _texto(nombre, 32)  # 2 = ciclismo
    cuerpo += _definicion(2, 27, [(254, 2, UINT16), (0, 24, STRING), (1, 1, ENUM), (2, 4, UINT32),
                                  (3, 1, ENUM), (4, 4, UINT32), (5, 4, UINT32), (6, 4, UINT32),
                                  (7, 1, ENUM)])
    for i, (paso, segundos, bajo, alto, intensidad) in enumerate(bloques):
        cuerpo += struct.pack("<BH", 2, i) + _texto(paso, 24)
        # duración por tiempo (ms) y objetivo de potencia; los watts se guardan como W + 1000
        cuerpo += struct.pack("<BIBIIIB", 0, int(segundos * 1000), 4, 0,
                              round(bajo * ftp) + 1000, round(alto * ftp) + 1000,
                              INTENSIDAD_FIT[intensidad])
    cabecera = struct.pack("<BBHI4s", 14, 0x10, 2100, len(cuerpo), b".FIT")
    cabecera += struct.pack("<H", _crc(cabecera))
    datos = cabecera + cuerpo
    return datos + struct.pack("<H", _crc(datos))


def _nombre_archivo(texto):
    texto = texto.translate(str.maketrans("áéíóúñÁÉÍÓÚÑ", "aeiounAEIOUN"))
    return re.sub(r"[^A-Za-z0-9]+", "_", texto).strip("_")


def empaquetar(sesiones, ftp, nombre_zip):
    """sesiones: lista de (nombre, bloques). Crea un .zip con .zwo y .fit de cada una."""
    ruta = Path(tempfile.mkdtemp()) / f"{nombre_zip}.zip"
    with zipfile.ZipFile(ruta, "w") as z:
        for nombre, bloques in sesiones:
            base = _nombre_archivo(nombre)
            z.writestr(f"Zwift/{base}.zwo", zwo(nombre, bloques))
            z.writestr(f"Garmin/{base}.fit", fit(nombre, bloques, ftp))
        z.writestr("LEEME.txt", (
            "ZWIFT: copia los archivos .zwo en Documentos/Zwift/Workouts/<tu numero>/\r\n"
            "y reinicia Zwift. Apareceran en 'Custom Workouts'.\r\n\r\n"
            "GARMIN: conecta tu ciclocomputador por USB y copia los archivos .fit en la\r\n"
            "carpeta Garmin/NewFiles. Apareceran en Entrenamientos.\r\n"))
    return str(ruta)


def exportar_semana(analisis, semana, dias):
    """Botón de la pestaña Mi plan."""
    if not analisis or "plan" not in analisis:
        raise gr.Error("Primero completa tu perfil y pulsa Analizar.")
    plan = analisis["plan"]
    n = int(semana or 1)
    if not 1 <= n <= len(plan):
        raise gr.Error(f"Elige una semana entre 1 y {len(plan)}.")
    sesiones = []
    for dia, lista in plan[n - 1]["dias"].items():
        # las claves pueden llegar como texto tras guardarse en la sesión del navegador
        for s in lista:
            if s.get("bloques"):
                sesiones.append((f"S{n} {int(dia) + 1} {dias[int(dia)]} {s['titulo']}", s["bloques"]))
    if not sesiones:
        raise gr.Error("Esa semana no tiene sesiones de bici.")
    return empaquetar(sesiones, analisis["ftp"], f"semana_{n}")
