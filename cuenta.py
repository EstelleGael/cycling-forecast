"""Pantallas de cuenta, progreso y comunidad, y lo que hace cada botón."""
from datetime import date

import gradio as gr
import pandas as pd

import graficas
import nube
import progreso

CONTACTO = "quien administra esta aplicación"

PRIVACIDAD = f"""**Qué guardamos:** tu correo y los datos de tu perfil (edad, estatura, peso, FTP, horas, nivel, experiencia, potencias y metas), que se guardan al analizar con la sesión iniciada para no tener que escribirlos otra vez. También los avances que registres.

**En este navegador:** guardamos un código para que no tengas que escribir tu contraseña cada vez. Si usas una computadora compartida, pulsa *Cerrar sesión* al terminar.

**Para qué:** para mostrarte tu progreso. Solo si marcas la segunda casilla, usamos tus datos sin tu correo para comprobar y mejorar las predicciones.

**En el Club:** también guardamos tus entrenamientos, kilómetros, nivel de esfuerzo y competencias.

**En el Gemelo digital:** solo si marcas la casilla, guardamos tu chequeo diario (variabilidad cardiaca, pulso, sueño, cómo te sientes y, si la escribes, glucosa). Son datos de salud: solo los ves tú; ni los entrenadores ni otros usuarios tienen acceso.

**Quién los ve:** tú. Y solo si lo activas en el Club:
- *Clasificación:* los demás ven tu apodo, racha, número de sesiones, kilómetros y porcentaje de mejora. Nunca tu correo, peso ni edad.
- *Entrenadores de Titanes:* ven tu apodo, actividad reciente, esfuerzo, racha y próxima competencia.

Las estadísticas de la comunidad son promedios y solo aparecen con 5 personas o más. No vendemos tus datos.

**Dónde:** en Supabase (servidores en Estados Unidos).

**Tus derechos:** puedes borrar tu cuenta y todos tus datos desde esta pantalla en cualquier momento. Dudas: {CONTACTO}.
"""


def _fallo(e):
    raise gr.Error(str(e).replace("**", ""))


def _etiqueta(o):
    return f"{o['meta_wkg']:.1f} W/kg en {o['semanas']} semanas (desde {o['creado'][:10]})"


def _lista_objetivos(sesion):
    objetivos = nube.leer_objetivos(sesion)
    opciones = [(_etiqueta(o), o["id"]) for o in objetivos]
    return gr.Dropdown(choices=opciones, value=opciones[0][1] if opciones else None)


# ---------- cuenta ----------

def entrar(correo, clave):
    if not correo or not clave:
        raise gr.Error("Escribe tu correo y tu contraseña.")
    try:
        sesion = nube.entrar(correo.strip(), clave)
        objetivos = _lista_objetivos(sesion)
    except nube.ErrorNube as e:
        _fallo(e)
    return sesion, f"✅ Sesión iniciada como **{sesion['correo']}**", objetivos, ""


def registrar(correo, clave, acepta):
    if not correo or not clave:
        raise gr.Error("Escribe tu correo y una contraseña.")
    if len(clave) < 8:
        raise gr.Error("La contraseña debe tener al menos 8 caracteres.")
    if not acepta:
        raise gr.Error("Para crear una cuenta debes aceptar el aviso de privacidad.")
    try:
        sesion = nube.registrar(correo.strip(), clave)
    except nube.ErrorNube as e:
        _fallo(e)
    if sesion is None:
        mensaje = "📧 Revisa tu correo y confirma la cuenta. Después pulsa **Entrar**."
    else:
        mensaje = f"✅ Cuenta creada: **{sesion['correo']}**"
    return sesion, mensaje, ""


def salir(sesion):
    nube.cerrar_sesion(sesion)
    return None, "Sesión cerrada.", gr.Dropdown(choices=[], value=None), "", None


def borrar(sesion, confirmar):
    if not confirmar:
        raise gr.Error("Marca la casilla de confirmación para borrar tu cuenta.")
    try:
        nube.borrar_cuenta(sesion)
    except nube.ErrorNube as e:
        _fallo(e)
    return None, "Tu cuenta y tus datos se borraron.", gr.Dropdown(choices=[], value=None), "", None


# ---------- objetivos y progreso ----------

def guardar_objetivo(sesion, analisis, investigacion):
    if not analisis:
        raise gr.Error("Primero completa tu perfil y pulsa Analizar.")
    if analisis["edad"] < 18:
        raise gr.Error("Solo guardamos datos de personas de 18 años o más.")
    try:
        nube.guardar_perfil(sesion, {
            "edad": int(analisis["edad"]), "estatura": analisis["estatura"],
            "nivel": analisis["nivel"], "experiencia": analisis["experiencia"],
            "acepta_investigacion": bool(investigacion),
        })
        nube.crear_objetivo(sesion, {
            "edad": int(analisis["edad"]), "nivel": analisis["nivel"],
            "experiencia": analisis["experiencia"], "ftp_inicial": analisis["ftp"],
            "peso_inicial": analisis["peso"], "horas_plan": analisis["horas"],
            "meta_wkg": round(analisis["objetivo"], 2), "semanas": analisis["semanas"],
            "factor_plan": analisis["factor_plan"], "probabilidad": analisis["probabilidad"],
        })
        objetivos = _lista_objetivos(sesion)
    except nube.ErrorNube as e:
        _fallo(e)
    return "✅ Objetivo guardado. Registra tus avances en **Progreso**.", objetivos


def ver_progreso(modelo, sesion, objetivo_id):
    if not sesion:
        return "Inicia sesión para ver tu progreso.", None
    try:
        objetivo = next((o for o in nube.leer_objetivos(sesion) if o["id"] == objetivo_id), None)
        if objetivo is None:
            return "Todavía no has guardado un objetivo. Hazlo desde **Resumen**.", None
        seguimientos = nube.leer_seguimientos(sesion, objetivo_id)
    except nube.ErrorNube as e:
        _fallo(e)
    r = progreso.analizar(modelo, objetivo, seguimientos)
    return r["texto"], graficas.progreso(r["pronostico"], r["puntos"], r["ftp_meta"])


def registrar_avance(modelo, sesion, objetivo_id, ftp, peso, horas):
    if not sesion:
        raise gr.Error("Primero inicia sesión en Progreso.")
    if not objetivo_id:
        raise gr.Error("Primero guarda un objetivo desde Resumen.")
    if ftp is None or not 80 <= ftp <= 500:
        raise gr.Error("El FTP debe estar entre 80 y 500 W.")
    if peso is None or not 40 <= peso <= 150:
        raise gr.Error("El peso debe estar entre 40 y 150 kg.")
    if horas is not None and not 0 <= horas <= 40:
        raise gr.Error("Las horas deben estar entre 0 y 40.")
    horas = horas or None  # el campo vacío llega como 0: significa "no lo sé"
    try:
        nube.guardar_seguimiento(sesion, {
            "objetivo_id": objetivo_id, "fecha": date.today().isoformat(),
            "ftp": ftp, "peso": peso, "horas": horas,
        })
    except nube.ErrorNube as e:
        _fallo(e)
    gr.Info("Avance guardado.")
    return ver_progreso(modelo, sesion, objetivo_id)


# ---------- comunidad ----------

def comunidad(sesion):
    vacio = pd.DataFrame()
    if not sesion:
        return "Inicia sesión para ver las estadísticas.", vacio, vacio
    try:
        r = nube.estadisticas(sesion)
    except nube.ErrorNube as e:
        _fallo(e)
    if not r["suficientes"]:
        return ("Aún no hay suficientes ciclistas. Las estadísticas aparecen cuando "
                "5 o más comparten sus datos."), vacio, vacio
    texto = (f"**Ciclistas:** {r['usuarios']} · **Peso medio:** {r['peso_medio']:.1f} kg · "
             f"**FTP medio:** {r['ftp_medio']:.0f} W")
    objetivos = pd.DataFrame(r["objetivos"] or [], columns=["meta", "total"])
    objetivos.columns = ["Objetivo (W/kg)", "Ciclistas"]
    niveles = pd.DataFrame(r["niveles"], columns=["nivel", "total"])
    niveles.columns = ["Nivel", "Ciclistas"]
    return texto, objetivos, niveles
