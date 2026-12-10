"""Club Titanes: entrenamientos, rachas, medallas, competencias,
clasificación y panel del entrenador."""
import re
from datetime import date, timedelta

import gradio as gr
import pandas as pd

import nube

TIPOS_SESION = ["Salida larga", "Rodaje suave", "Intervalos", "Test de FTP",
                "Fuerza en gimnasio", "Competencia"]
ORDENES = {"Racha": "racha", "Constancia (28 días)": "sesiones",
           "Mejora de FTP": "mejora_ftp", "Km del mes": "km_mes"}
RETO_KM = 300
DIAS_PARA_RACHA = 2


def _fallo(e):
    raise gr.Error(str(e).replace("**", ""))


def _fecha(texto, vacio=None):
    texto = (texto or "").strip()
    if not texto:
        if vacio:
            return vacio
        raise gr.Error("Escribe la fecha como AAAA-MM-DD, por ejemplo 2027-03-15.")
    try:
        return date.fromisoformat(texto)
    except ValueError:
        raise gr.Error("Escribe la fecha como AAAA-MM-DD, por ejemplo 2027-03-15.")


def _lunes(d):
    return d - timedelta(days=d.weekday())


def racha(actividades, hoy=None):
    """Semanas seguidas con al menos 2 días de entrenamiento.
    La semana en curso no rompe la racha si todavía no llega a 2."""
    hoy = hoy or date.today()
    dias = {date.fromisoformat(a["fecha"]) for a in actividades}
    por_semana = {}
    for d in dias:
        if d <= hoy:
            por_semana[_lunes(d)] = por_semana.get(_lunes(d), 0) + 1
    cumplidas = {s for s, n in por_semana.items() if n >= DIAS_PARA_RACHA}
    semana = _lunes(hoy)
    if semana not in cumplidas:
        semana -= timedelta(weeks=1)
    total = 0
    while semana in cumplidas:
        total += 1
        semana -= timedelta(weeks=1)
    return total


def medallas(actividades, mejora_watts, hoy=None):
    """Lista de (nombre, descripción, conseguida)."""
    n = len(actividades)
    r = racha(actividades, hoy)
    km = sum(a["km"] for a in actividades)
    return [
        ("Primer paso", "Registra tu primer entrenamiento", n >= 1),
        ("Constante", "4 semanas seguidas", r >= 4),
        ("Imparable", "10 semanas seguidas", r >= 10),
        ("50 sesiones", "Registra 50 entrenamientos", n >= 50),
        ("1.000 km", "Acumula 1.000 kilómetros", km >= 1000),
        ("Más fuerte", "Sube tu FTP 10 W", mejora_watts >= 10),
        ("Competidor", "Registra una sesión de competencia",
         any(a["tipo"] == "Competencia" for a in actividades)),
    ]


def aviso_de_cansancio(actividades, hoy=None):
    hoy = hoy or date.today()
    recientes = [a["esfuerzo"] for a in actividades
                 if 0 <= (hoy - date.fromisoformat(a["fecha"])).days < 7]
    if len(recientes) >= 3 and sum(recientes) / len(recientes) >= 8:
        return ("⚠️ Llevas varios días con un esfuerzo muy alto. Considera descansar o "
                "hacer solo rodajes suaves. Si te sientes mal, consulta a un profesional.")
    return ""


def _mejora_watts(sesion):
    objetivos = nube.leer_objetivos(sesion)
    if not objetivos:
        return 0
    primero = objetivos[-1]  # vienen del más reciente al más antiguo
    seguimientos = nube.leer_seguimientos(sesion, primero["id"])
    return seguimientos[-1]["ftp"] - primero["ftp_inicial"] if seguimientos else 0


def mi_resumen(sesion):
    """Racha, reto del mes y medallas."""
    if not sesion:
        return "Inicia sesión en **Progreso** para usar el club."
    try:
        actividades = nube.leer_actividades(sesion)
        mejora = _mejora_watts(sesion)
    except nube.ErrorNube as e:
        _fallo(e)
    hoy = date.today()
    mes = hoy.isoformat()[:7]
    km_mes = sum(a["km"] for a in actividades if a["fecha"].startswith(mes))
    avance = min(km_mes / RETO_KM, 1)
    barra = "🟦" * round(avance * 10) + "⬜" * (10 - round(avance * 10))
    esta_semana = len({a["fecha"] for a in actividades
                       if date.fromisoformat(a["fecha"]) >= _lunes(hoy)})
    semanas = racha(actividades)
    texto = (f"## 🔥 Racha: {semanas} {'semana' if semanas == 1 else 'semanas'}\n"
             f"Esta semana llevas **{esta_semana}** días (con {DIAS_PARA_RACHA} cuenta para la racha).\n\n"
             f"**Reto del mes: {RETO_KM} km** {barra} {km_mes:.0f} km\n\n"
             "### Medallas\n")
    for nombre, descripcion, lograda in medallas(actividades, mejora):
        texto += f"- {'🏅' if lograda else '🔒'} **{nombre}** · {descripcion}\n"
    aviso = aviso_de_cansancio(actividades)
    return f"{aviso}\n\n{texto}" if aviso else texto


def registrar_actividad(sesion, fecha, tipo, minutos, km, esfuerzo):
    if not sesion:
        raise gr.Error("Primero inicia sesión en Progreso.")
    dia = _fecha(fecha, vacio=date.today())
    if dia > date.today():
        raise gr.Error("No puedes registrar un entrenamiento futuro.")
    if dia < date.today() - timedelta(days=60):
        raise gr.Error("Solo se pueden registrar entrenamientos de los últimos 60 días.")
    if not minutos or not 1 <= minutos <= 720:
        raise gr.Error("La duración debe estar entre 1 y 720 minutos.")
    if not 0 <= (km or 0) <= 400:
        raise gr.Error("Los kilómetros deben estar entre 0 y 400.")
    try:
        nube.guardar_actividad(sesion, {
            "fecha": dia.isoformat(), "tipo": tipo, "minutos": int(minutos),
            "km": km or 0, "esfuerzo": int(esfuerzo),
        })
    except nube.ErrorNube as e:
        _fallo(e)
    gr.Info("¡Entrenamiento registrado!")
    return mi_resumen(sesion)


# ---------- competencias ----------

def lista_competencias(sesion):
    """Texto con la cuenta regresiva, tabla y fecha de la próxima carrera."""
    vacio = pd.DataFrame(columns=["Fecha", "Competencia", "Km", "Resultado"])
    if not sesion:
        return "Inicia sesión en **Progreso** para guardar tus competencias.", vacio, gr.skip()
    try:
        filas = nube.leer_competencias(sesion)
    except nube.ErrorNube as e:
        _fallo(e)
    tabla = pd.DataFrame(
        [[c["fecha"], c["nombre"], c["distancia_km"] or "", c["resultado"] or ""] for c in filas],
        columns=vacio.columns,
    )
    proximas = [c for c in filas if date.fromisoformat(c["fecha"]) >= date.today()]
    if not proximas:
        return "No tienes competencias próximas.", tabla, gr.skip()
    c = proximas[0]
    faltan = (date.fromisoformat(c["fecha"]) - date.today()).days
    nombre = re.sub(r"[*_`\[\]<>#|]", "", c["nombre"])
    texto = (f"## 🏁 Faltan {faltan} días para {nombre}\n"
             "La fecha ya está en tu **Perfil**: pulsa *Analizar mi rendimiento* "
             "para que el plan termine justo ese día.")
    return texto, tabla, c["fecha"]


def guardar_competencia(sesion, nombre, fecha, km, resultado):
    if not sesion:
        raise gr.Error("Primero inicia sesión en Progreso.")
    if not (nombre or "").strip():
        raise gr.Error("Escribe el nombre de la competencia.")
    if not 0 <= (km or 0) <= 2000:
        raise gr.Error("La distancia debe estar entre 0 y 2000 km.")
    try:
        nube.guardar_competencia(sesion, {
            "nombre": nombre.strip()[:80], "fecha": _fecha(fecha).isoformat(),
            "distancia_km": km or None, "resultado": (resultado or "").strip()[:120] or None,
        })
    except nube.ErrorNube as e:
        _fallo(e)
    gr.Info("Competencia guardada.")
    return lista_competencias(sesion)


# ---------- clasificación ----------

def mis_preferencias(sesion):
    if not sesion:
        return gr.skip(), gr.skip(), gr.skip()
    try:
        m = nube.leer_miembro(sesion)
    except nube.ErrorNube as e:
        _fallo(e)
    if not m:
        return gr.skip(), gr.skip(), gr.skip()
    return m["apodo"], m["en_ranking"], m["comparte_entrenador"]


def guardar_preferencias(sesion, apodo, en_ranking, comparte):
    if not sesion:
        raise gr.Error("Primero inicia sesión en Progreso.")
    apodo = (apodo or "").strip()
    if not re.fullmatch(r"[\w .-]{3,20}", apodo):
        raise gr.Error("El apodo debe tener de 3 a 20 letras o números.")
    try:
        nube.guardar_miembro(sesion, {
            "apodo": apodo, "en_ranking": bool(en_ranking),
            "comparte_entrenador": bool(comparte),
        })
    except nube.ErrorNube as e:
        _fallo(e)
    return "✅ Preferencias guardadas."


def tabla_ranking(filas, orden):
    columna = ORDENES[orden]
    filas = sorted(filas, key=lambda f: (f[columna] is not None, f[columna] or 0), reverse=True)
    medalla = ["🥇", "🥈", "🥉"]
    return pd.DataFrame(
        [[
            medalla[i] if i < 3 else str(i + 1),
            f"{f['apodo']} (tú)" if f["soy_yo"] else f["apodo"],
            f"{f['racha']} sem.",
            f["sesiones"],
            "—" if f["mejora_ftp"] is None else f"{f['mejora_ftp']:+.1f} %",
            round(f["km_mes"]),
        ] for i, f in enumerate(filas)],
        columns=["#", "Ciclista", "Racha", "Sesiones (28 días)", "Mejora FTP", "Km del mes"],
    )


def ver_ranking(sesion, orden):
    if not sesion:
        return "Inicia sesión en **Progreso** para ver la clasificación.", tabla_ranking([], orden)
    try:
        filas = nube.ranking(sesion)
    except nube.ErrorNube as e:
        _fallo(e)
    if not filas:
        return "Todavía nadie participa. ¡Sé el primero!", tabla_ranking([], orden)
    km = sum(f["km_mes"] for f in filas)
    return (f"**{len(filas)} participantes** · Juntos llevan **{km:.0f} km** este mes.",
            tabla_ranking(filas, orden))


# ---------- panel del entrenador ----------

def estado_atleta(f, hoy=None):
    hoy = hoy or date.today()
    if f["sesiones_7"] >= 3 and (f["esfuerzo_7"] or 0) >= 8:
        return "🔴 Posible fatiga"
    if not f["ultima"] or (hoy - date.fromisoformat(f["ultima"])).days > 10:
        return "🟡 Dejó de entrenar"
    return "🟢 Bien"


def ver_panel(sesion):
    vacio = pd.DataFrame()
    if not sesion:
        return "Inicia sesión en **Progreso**.", vacio
    try:
        if not nube.es_entrenador(sesion):
            return "Este panel es solo para los entrenadores de Titanes.", vacio
        filas = nube.panel_entrenador(sesion)
    except nube.ErrorNube as e:
        _fallo(e)
    if not filas:
        return "Ningún atleta ha autorizado todavía compartir sus datos.", vacio
    filas.sort(key=lambda f: estado_atleta(f).startswith("🟢"))  # primero quien necesita atención
    tabla = pd.DataFrame(
        [[
            f["apodo"], estado_atleta(f), f["ultima"] or "Nunca", f["sesiones_14"],
            "—" if f["esfuerzo_7"] is None else f"{f['esfuerzo_7']:.1f}",
            f"{f['racha']} sem.", f["proxima_competencia"] or "—",
        ] for f in filas],
        columns=["Atleta", "Estado", "Último entreno", "Sesiones (14 días)",
                 "Esfuerzo medio (7 días)", "Racha", "Próxima competencia"],
    )
    return f"**Atletas que comparten sus datos contigo:** {len(filas)}", tabla
