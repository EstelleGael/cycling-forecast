"""Que la app recuerde a la persona: su sesión en el navegador y los datos de su perfil."""
import os

import gradio as gr

import cuenta
import nube

# Cifra lo que se guarda en el navegador. Debe ser fijo para que la sesión
# sobreviva a los reinicios del servidor; puede cambiarse en Render.
SECRETO = os.environ.get("SECRETO_SESION", "titanes-cycling-forecast")

# El orden debe coincidir con la lista de componentes de la pestaña Perfil
CAMPOS = ["edad", "peso", "estatura", "ftp", "horas", "nivel", "experiencia", "objetivo",
          "semanas", "fecha_carrera", "fecha_intermedia", "tipo", "dias", "optimizar",
          "aumento", "bloque", "p5s", "p1m", "p5m", "sexo", "perfil_elegido"]


def guardar_perfil(sesion, *valores):
    """Guarda el formulario si hay sesión. Un fallo aquí no interrumpe al usuario."""
    if not sesion:
        return
    try:
        nube.guardar_formulario(sesion, dict(zip(CAMPOS, valores)))
    except nube.ErrorNube:
        gr.Warning("No se pudo guardar tu perfil. Inténtalo de nuevo más tarde.")


def cargar_perfil(sesion):
    """Rellena el formulario con lo último que guardó la persona."""
    sin_cambios = [gr.skip()] * len(CAMPOS)
    if not sesion:
        return sin_cambios
    try:
        datos = nube.leer_formulario(sesion)
    except nube.ErrorNube:
        return sin_cambios
    if not datos:
        return sin_cambios
    return [datos[c] if c in datos else gr.skip() for c in CAMPOS]


def recordar_sesion(sesion):
    """Lo que se guarda en el navegador: solo el código para reabrir la sesión."""
    return sesion["refresco"] if sesion else ""


def sincronizar(sesion, guardado):
    """El código cambia cada vez que la sesión se renueva: hay que actualizarlo."""
    if sesion and sesion["refresco"] != guardado:
        return sesion["refresco"]
    return gr.skip()


def restaurar(guardado):
    """Al abrir la app: vuelve a iniciar sesión sin pedir la contraseña."""
    nada = (gr.skip(), gr.skip(), gr.skip(), gr.skip())
    if not guardado:
        return nada
    try:
        sesion = nube.reanudar(guardado)
    except nube.ErrorNube as e:
        # Si el código ya no sirve se borra; si solo falló la conexión, se conserva
        caducado = getattr(e, "estado", 500) in (400, 401, 403)
        return gr.skip(), gr.skip(), gr.skip(), "" if caducado else gr.skip()
    try:
        objetivos = cuenta._lista_objetivos(sesion)
    except nube.ErrorNube:
        objetivos = gr.skip()
    return (sesion, f"✅ Sesión iniciada como **{sesion['correo']}**", objetivos,
            sesion["refresco"])
