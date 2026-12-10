"""Analítica de usuarios en SQLite (módulo 10). No guarda nombres ni correos."""
import os
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path

import pandas as pd

RUTA = Path(os.environ.get("CYCLING_DB", Path(__file__).parent / "usuarios.db"))


def _conectar():
    con = sqlite3.connect(RUTA)
    con.execute(
        """CREATE TABLE IF NOT EXISTS analisis (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            fecha TEXT, edad REAL, peso REAL, ftp REAL, horas REAL,
            nivel TEXT, objetivo REAL, resultado REAL
        )"""
    )
    return con


def guardar(a, resultado):
    with closing(_conectar()) as con, con:
        con.execute(
            "INSERT INTO analisis (fecha, edad, peso, ftp, horas, nivel, objetivo, resultado) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (datetime.now().isoformat(timespec="seconds"), a["edad"], a["peso"], a["ftp"],
             a["horas"], a["nivel"], a["objetivo"], resultado),
        )


def leer():
    with closing(_conectar()) as con:
        return pd.read_sql("SELECT * FROM analisis", con)


def resumen():
    """Solo cifras agregadas; nunca registros individuales."""
    df = leer()
    if df.empty:
        return None
    return {
        "total": len(df),
        "peso_medio": df["peso"].mean(),
        "ftp_medio": df["ftp"].mean(),
        "objetivos": df["objetivo"].round(1).value_counts().head(5),
        "niveles": df["nivel"].value_counts(),
    }
