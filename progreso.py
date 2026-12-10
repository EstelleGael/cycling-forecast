"""Compara los seguimientos reales de un ciclista con lo que pronosticó la app."""
from datetime import date, datetime

import numpy as np

import modelo as m


def _inicio(objetivo):
    return datetime.fromisoformat(objetivo["creado"].replace("Z", "+00:00")).date()


def analizar(modelo, objetivo, seguimientos, hoy=None):
    """objetivo y seguimientos: filas tal como vienen de la base de datos."""
    hoy = hoy or date.today()
    inicio = _inicio(objetivo)
    perfil = dict(
        edad=objetivo["edad"], nivel=objetivo["nivel"], experiencia=objetivo["experiencia"],
        ftp=objetivo["ftp_inicial"], peso=objetivo["peso_inicial"],
        horas=objetivo["horas_plan"], semanas=objetivo["semanas"],
        factor_plan=objetivo["factor_plan"],
    )
    pronostico = m.pronostico_ftp(perfil)
    puntos = [
        {"semana": max((date.fromisoformat(s["fecha"]) - inicio).days / 7, 0), **s}
        for s in seguimientos
    ]
    resultado = {"pronostico": pronostico, "puntos": puntos,
                 "ftp_meta": objetivo["meta_wkg"] * objetivo["peso_inicial"]}
    if not puntos:
        resultado["texto"] = (
            f"**Meta:** {objetivo['meta_wkg']:.1f} W/kg en {objetivo['semanas']} semanas. "
            "Todavía no tienes seguimientos: registra tu FTP cada 4 a 6 semanas."
        )
        return resultado

    ultimo = puntos[-1]
    semana = ultimo["semana"]
    esperado = {c: float(np.interp(semana, pronostico["semana"], pronostico[c]))
                for c in ("p10", "p50", "p90")}
    if semana < 2:
        ritmo = "⚪ Es pronto para valorar tu ritmo."
    elif ultimo["ftp"] > esperado["p90"]:
        ritmo = "🟢 Vas muy por delante de lo previsto."
    elif ultimo["ftp"] >= esperado["p50"] - 2:
        ritmo = "🟢 Vas según lo previsto."
    elif ultimo["ftp"] >= esperado["p10"]:
        ritmo = "🟡 Vas un poco por debajo de lo previsto."
    else:
        ritmo = "🔴 Vas bastante por debajo de lo previsto. Revisa descanso, horas y salud."

    horas = [p["horas"] for p in puntos if p["horas"] is not None]
    horas_reales = float(np.mean(horas)) if horas else objetivo["horas_plan"]
    restantes = objetivo["semanas"] - (hoy - inicio).days / 7
    wkg = ultimo["ftp"] / ultimo["peso"]

    if wkg >= objetivo["meta_wkg"]:
        estado = "🎉 **¡Alcanzaste tu meta!**"
    elif restantes < 1:
        estado = "El plazo terminó. Guarda un nuevo objetivo para seguir avanzando."
    else:
        actual = {**perfil, "ftp": ultimo["ftp"], "peso": ultimo["peso"],
                  "horas": max(horas_reales, 1), "semanas": restantes}
        p = m.probabilidad(modelo, actual, objetivo["meta_wkg"])
        estado = (f"**Probabilidad actualizada:** {m.pct(p)} "
                  f"(al empezar: {m.pct(objetivo['probabilidad'])}) · "
                  f"quedan {restantes:.0f} semanas")

    texto = f"""## {wkg:.2f} W/kg de {objetivo['meta_wkg']:.1f}
{ritmo}

{estado}

**FTP:** {objetivo['ftp_inicial']:.0f} W → {ultimo['ftp']:.0f} W (previsto a estas alturas: {esperado['p50']:.0f} W)
"""
    if horas:
        texto += (f"\n**Horas reales:** {horas_reales:.1f} por semana "
                  f"(planeadas: {objetivo['horas_plan']:.1f})")
    resultado["texto"] = texto
    return resultado
