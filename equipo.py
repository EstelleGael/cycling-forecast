"""Equipo: resumen para el entrenador, sesiones asignadas y avisos por WhatsApp."""
import re
from datetime import date, timedelta
from urllib.parse import quote

import gradio as gr
import pandas as pd

import club
import exportar
import nube
import plan

# nombre visible -> tipo de sesión en plan.py
INTERVALOS = {"Tempo": "tempo", "Sweet spot": "sweetspot", "Umbral": "umbral", "VO2max": "vo2",
              "Torque": "torque", "Cambios de ritmo": "cambios", "Series 30/15": "cortas",
              "Sprints": "sprint"}
TIPOS = ["Rodaje suave", "Salida larga", *INTERVALOS, "Test de FTP", "Descanso"]


def construir(asignacion, ftp):
    """Convierte una asignación en una sesión completa con los watts del atleta."""
    tipo = asignacion["tipo"]
    if tipo in INTERVALOS:
        return plan._intervalos(INTERVALOS[tipo], asignacion["escalon"] - 1, ftp)
    if tipo == "Test de FTP":
        return plan._test_ftp(ftp)
    if tipo == "Descanso":
        return plan._sesion("Descanso", 0, ["Día libre: recupera"], 0)
    return plan._fondo(tipo, asignacion["minutos"], ftp)


def _whatsapp(mensaje, etiqueta):
    return f"[📲 {etiqueta}](https://wa.me/?text={quote(mensaje)})"


def _limpio(texto):
    """Quita símbolos de formato de textos escritos por usuarios."""
    return re.sub(r"[*_`\[\]<>#|()]", " ", texto or "").strip()


# ---------- panel del equipo ----------

def aviso_del_dia(filas, hoy=None):
    """Mensaje corto con quién necesita atención."""
    hoy = hoy or date.today()
    grupos = {"🔴": [], "🟡": [], "🟢": []}
    for f in filas:
        grupos[club.estado_atleta(f, hoy)[0]].append(f["apodo"])
    lineas = [f"Titanes · resumen del {hoy:%d/%m}"]
    if grupos["🔴"]:
        lineas.append(f"🔴 Posible fatiga: {', '.join(grupos['🔴'])}")
    if grupos["🟡"]:
        lineas.append(f"🟡 Sin entrenar: {', '.join(grupos['🟡'])}")
    lineas.append(f"🟢 Van bien: {len(grupos['🟢'])}")
    return "\n".join(lineas), grupos


def ver_equipo(sesion):
    """Resumen, tabla, enlace de WhatsApp y lista de atletas para asignar."""
    vacio, sin_atletas = pd.DataFrame(), gr.Dropdown(choices=[], value=None)
    texto, tabla = club.ver_panel(sesion)
    if tabla.empty:
        return texto, vacio, "", sin_atletas
    try:
        filas = nube.panel_entrenador(sesion)
    except nube.ErrorNube as e:
        club._fallo(e)
    mensaje, g = aviso_del_dia(filas)
    resumen = (f"### 🔴 {len(g['🔴'])} con posible fatiga · 🟡 {len(g['🟡'])} sin entrenar · "
               f"🟢 {len(g['🟢'])} bien")
    try:
        atletas = [(a["apodo"], a["user_id"]) for a in nube.mis_atletas(sesion)]
    except nube.ErrorNube:
        atletas = []
        resumen += "\n\n⚠️ Para asignar sesiones, ejecuta `equipo.sql` en Supabase."
    lista = gr.Dropdown(choices=atletas, value=atletas[0][1] if atletas else None)
    return resumen, tabla, _whatsapp(mensaje, "Enviar resumen por WhatsApp"), lista


# ---------- asignar sesiones ----------

def _tabla_asignadas(sesion, atleta_id):
    filas = nube.leer_asignaciones(sesion, atleta_id, date.today().isoformat())
    return pd.DataFrame(
        [[a["fecha"], a["tipo"],
          f"Nivel {a['escalon']}" if a["tipo"] in INTERVALOS
          else f"{a['minutos']} min" if a["tipo"] in ("Rodaje suave", "Salida larga") else "",
          a["notas"] or ""] for a in filas],
        columns=["Fecha", "Sesión", "Detalle", "Notas"],
    )


def ver_asignadas(sesion, atleta_id):
    if not sesion or not atleta_id:
        return pd.DataFrame()
    try:
        return _tabla_asignadas(sesion, atleta_id)
    except nube.ErrorNube as e:
        club._fallo(e)


def asignar(sesion, atleta_id, fecha, tipo, escalon, minutos, notas):
    if not sesion or not atleta_id:
        raise gr.Error("Elige un atleta.")
    dia = club._fecha(fecha, vacio=date.today() + timedelta(1))
    if not date.today() <= dia <= date.today() + timedelta(365):
        raise gr.Error("La fecha debe ser de hoy en adelante.")
    if not minutos or not 20 <= minutos <= 480:
        raise gr.Error("La duración debe estar entre 20 y 480 minutos.")
    nueva = {"atleta_id": atleta_id, "fecha": dia.isoformat(), "tipo": tipo,
             "escalon": int(escalon), "minutos": int(minutos),
             "notas": (notas or "").strip()[:500] or None}
    try:
        nube.asignar(sesion, nueva)
        tabla = _tabla_asignadas(sesion, atleta_id)
    except nube.ErrorNube as e:
        club._fallo(e)
    mensaje = f"Titanes: te asigné «{tipo}» para el {dia:%d/%m}."
    if nueva["notas"]:
        mensaje += f" Nota: {nueva['notas']}"
    mensaje += " Ábrelo en la app, pestaña Club."
    return "✅ Sesión asignada. " + _whatsapp(mensaje, "Avisarle por WhatsApp"), tabla


def quitar(sesion, atleta_id, fecha):
    if not sesion or not atleta_id:
        raise gr.Error("Elige un atleta.")
    dia = club._fecha(fecha)
    try:
        nube.quitar_asignacion(sesion, atleta_id, dia.isoformat())
        tabla = _tabla_asignadas(sesion, atleta_id)
    except nube.ErrorNube as e:
        club._fallo(e)
    return "Listo: ya no hay sesión asignada ese día.", tabla


# ---------- lo que ve el atleta ----------

def mis_sesiones(sesion, ftp):
    """Sesiones que le asignó su entrenador, con archivos para Zwift y Garmin."""
    if not sesion:
        return "Inicia sesión en **Progreso** para ver tus sesiones.", None
    try:
        filas = nube.leer_asignaciones(sesion, sesion["id"], date.today().isoformat())
    except nube.ErrorNube as e:
        club._fallo(e)
    if not filas:
        return "Tu entrenador no te ha asignado sesiones próximas.", None
    if not ftp or not 80 <= ftp <= 500:
        raise gr.Error("Revisa tu FTP en la pestaña Perfil.")
    texto, archivos = "", []
    for a in filas[:14]:
        s = construir(a, ftp)
        texto += f"### {a['fecha']} · {s['titulo']}"
        texto += f" ({round(s['minutos'])} min)\n" if s["minutos"] else "\n"
        texto += "".join(f"- {p}\n" for p in s["pasos"])
        if a["notas"]:
            texto += f"\n> 💬 Tu entrenador: {_limpio(a['notas'])}\n"
        if s["bloques"]:
            archivos.append((f"{a['fecha']} {s['titulo']}", s["bloques"]))
    archivo = exportar.empaquetar(archivos, ftp, "sesiones_del_entrenador") if archivos else None
    return texto, archivo
