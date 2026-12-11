"""Cuentas y datos de los usuarios en Supabase.

La clave "publishable" puede estar en el código: no da acceso a nada por sí sola.
Cada petición lleva la sesión del usuario y la base de datos solo le deja ver
sus propias filas (Row Level Security). Nunca pongas aquí la clave "secret".
"""
import os

import httpx

URL = os.environ.get("SUPABASE_URL", "https://tzfkscsiqeoycycrkfgz.supabase.co")
CLAVE = os.environ.get("SUPABASE_KEY", "sb_publishable_Juo0b8v4U2r1yVltWhD6ig_snh12Oyd")


class ErrorNube(Exception):
    """Error con un mensaje que se puede mostrar al usuario."""


MENSAJES = {
    "invalid_credentials": "Correo o contraseña incorrectos.",
    "email_not_confirmed": "Primero confirma tu cuenta con el enlace que te llegó por correo.",
    "user_already_exists": "Ya existe una cuenta con ese correo.",
    "weak_password": "La contraseña es demasiado débil: usa al menos 8 caracteres.",
    "over_email_send_rate_limit": "Se enviaron demasiados correos. Espera una hora e inténtalo de nuevo.",
    "email_address_invalid": "Ese correo no es válido.",
}


def _pedir(metodo, ruta, token=None, **kwargs):
    cabeceras = {"apikey": CLAVE, **kwargs.pop("headers", {})}
    if token:
        cabeceras["Authorization"] = f"Bearer {token}"
    try:
        r = httpx.request(metodo, URL + ruta, headers=cabeceras, timeout=20, **kwargs)
    except httpx.HTTPError:
        raise ErrorNube("No se pudo conectar con la base de datos. Inténtalo en un momento.")
    if r.status_code >= 400:
        try:
            cuerpo = r.json()
        except ValueError:
            cuerpo = {}
        codigo = cuerpo.get("error_code") or cuerpo.get("code")
        texto = MENSAJES.get(codigo) or cuerpo.get("msg") or cuerpo.get("message") or r.text
        error = ErrorNube(texto)
        error.estado = r.status_code
        raise error
    return r.json() if r.content else None


def _sesion(respuesta):
    return {
        "token": respuesta["access_token"],
        "refresco": respuesta["refresh_token"],
        "correo": respuesta["user"]["email"],
        "id": respuesta["user"]["id"],
    }


def registrar(correo, clave):
    """Devuelve la sesión, o None si hay que confirmar el correo antes de entrar."""
    r = _pedir("POST", "/auth/v1/signup", json={"email": correo, "password": clave})
    return _sesion(r) if r.get("access_token") else None


def entrar(correo, clave):
    r = _pedir("POST", "/auth/v1/token?grant_type=password",
               json={"email": correo, "password": clave})
    return _sesion(r)


def _con_sesion(sesion, metodo, ruta, **kwargs):
    """Petición autenticada; renueva la sesión si caducó (duran 1 hora)."""
    if not sesion:
        raise ErrorNube("Primero inicia sesión en la pestaña **Progreso**.")
    try:
        return _pedir(metodo, ruta, sesion["token"], **kwargs)
    except ErrorNube as e:
        estado = getattr(e, "estado", None)
        # el servicio de cuentas responde 403 (no 401) cuando la sesión caducó
        if estado != 401 and not (estado == 403 and ruta.startswith("/auth/")):
            raise
    sesion.update(reanudar(sesion["refresco"]))
    return _pedir(metodo, ruta, sesion["token"], **kwargs)


def reanudar(refresco):
    """Abre de nuevo una sesión con el código que quedó guardado en el navegador."""
    return _sesion(_pedir("POST", "/auth/v1/token?grant_type=refresh_token",
                          json={"refresh_token": refresco}))


def cerrar_sesion(sesion):
    """Anula la sesión en el servidor. Si falla, igualmente se olvida en la app."""
    if not sesion:
        return
    try:
        _pedir("POST", "/auth/v1/logout?scope=local", sesion["token"])
    except ErrorNube:
        pass


def guardar_formulario(sesion, datos):
    """Guarda los datos del perfil junto a la cuenta del usuario."""
    _con_sesion(sesion, "PUT", "/auth/v1/user", json={"data": {"formulario": datos}})


def leer_formulario(sesion):
    usuario = _con_sesion(sesion, "GET", "/auth/v1/user")
    return (usuario.get("user_metadata") or {}).get("formulario")


def guardar_perfil(sesion, perfil):
    _con_sesion(sesion, "POST", "/rest/v1/perfiles",
                json={**perfil, "user_id": sesion["id"] if sesion else None},
                headers={"Prefer": "resolution=merge-duplicates"})


def leer_perfil(sesion):
    filas = _con_sesion(sesion, "GET", "/rest/v1/perfiles?select=*")
    return filas[0] if filas else None


def crear_objetivo(sesion, objetivo):
    _con_sesion(sesion, "POST", "/rest/v1/objetivos", json=objetivo)


def leer_objetivos(sesion):
    return _con_sesion(sesion, "GET", "/rest/v1/objetivos?select=*&order=creado.desc")


def guardar_seguimiento(sesion, seguimiento):
    """Un registro por objetivo y día: si se repite, se actualiza."""
    _con_sesion(sesion, "POST", "/rest/v1/seguimientos?on_conflict=objetivo_id,fecha",
                json=seguimiento, headers={"Prefer": "resolution=merge-duplicates"})


def leer_seguimientos(sesion, objetivo_id):
    return _con_sesion(sesion, "GET", "/rest/v1/seguimientos",
                       params={"select": "*", "objetivo_id": f"eq.{objetivo_id}",
                               "order": "fecha.asc"})


def estadisticas(sesion):
    return _con_sesion(sesion, "POST", "/rest/v1/rpc/estadisticas", json={})


def leer_miembro(sesion):
    filas = _con_sesion(sesion, "GET", "/rest/v1/miembros?select=*")
    return filas[0] if filas else None


def guardar_miembro(sesion, miembro):
    try:
        _con_sesion(sesion, "POST", "/rest/v1/miembros?on_conflict=user_id",
                    json={**miembro, "user_id": sesion["id"] if sesion else None},
                    headers={"Prefer": "resolution=merge-duplicates"})
    except ErrorNube as e:
        if getattr(e, "estado", None) == 409:
            raise ErrorNube("Ese apodo ya está en uso. Elige otro.")
        raise


def guardar_actividad(sesion, actividad):
    """Una por día y tipo: si se repite, se actualiza."""
    _con_sesion(sesion, "POST", "/rest/v1/actividades?on_conflict=user_id,fecha,tipo",
                json={**actividad, "user_id": sesion["id"] if sesion else None},
                headers={"Prefer": "resolution=merge-duplicates"})


def leer_actividades(sesion):
    return _con_sesion(sesion, "GET", "/rest/v1/actividades?select=*&order=fecha.desc&limit=1000")


def guardar_competencia(sesion, competencia):
    _con_sesion(sesion, "POST", "/rest/v1/competencias?on_conflict=user_id,nombre,fecha",
                json={**competencia, "user_id": sesion["id"] if sesion else None},
                headers={"Prefer": "resolution=merge-duplicates"})


def leer_competencias(sesion):
    return _con_sesion(sesion, "GET", "/rest/v1/competencias?select=*&order=fecha.asc")


def ranking(sesion):
    return _con_sesion(sesion, "POST", "/rest/v1/rpc/ranking", json={})


def es_entrenador(sesion):
    return bool(_con_sesion(sesion, "GET", "/rest/v1/entrenadores?select=user_id"))


def panel_entrenador(sesion):
    return _con_sesion(sesion, "POST", "/rest/v1/rpc/panel_entrenador", json={})


def guardar_chequeo(sesion, chequeo):
    """Un chequeo por día: si se repite, se actualiza."""
    _con_sesion(sesion, "POST", "/rest/v1/chequeos?on_conflict=user_id,fecha",
                json={**chequeo, "user_id": sesion["id"] if sesion else None},
                headers={"Prefer": "resolution=merge-duplicates"})


def leer_chequeos(sesion):
    filas = _con_sesion(sesion, "GET", "/rest/v1/chequeos?select=*&order=fecha.desc&limit=90")
    return filas[::-1]


def datos_gemelo_atleta(sesion, atleta_id):
    """Entrenamientos y pruebas de FTP de un atleta que autorizó al entrenador."""
    return _con_sesion(sesion, "POST", "/rest/v1/rpc/datos_gemelo_atleta",
                       json={"atleta": atleta_id})


def mis_accesos(sesion):
    return _con_sesion(sesion, "POST", "/rest/v1/rpc/mis_accesos", json={})


def guardar_simulacion(sesion, simulacion):
    _con_sesion(sesion, "POST", "/rest/v1/simulaciones", json=simulacion)


def leer_simulaciones(sesion):
    return _con_sesion(sesion, "GET", "/rest/v1/simulaciones?select=*&order=creado.desc&limit=50")


def borrar_simulacion(sesion, simulacion_id):
    _con_sesion(sesion, "DELETE", "/rest/v1/simulaciones", params={"id": f"eq.{simulacion_id}"})


def mis_atletas(sesion):
    return _con_sesion(sesion, "POST", "/rest/v1/rpc/mis_atletas", json={})


def asignar(sesion, asignacion):
    """Una sesión por atleta y día: asignar otra la reemplaza."""
    _con_sesion(sesion, "POST", "/rest/v1/asignaciones?on_conflict=atleta_id,fecha",
                json={**asignacion, "entrenador_id": sesion["id"] if sesion else None},
                headers={"Prefer": "resolution=merge-duplicates"})


def leer_asignaciones(sesion, atleta_id, desde):
    return _con_sesion(sesion, "GET", "/rest/v1/asignaciones",
                       params={"select": "*", "atleta_id": f"eq.{atleta_id}",
                               "fecha": f"gte.{desde}", "order": "fecha.asc"})


def quitar_asignacion(sesion, atleta_id, fecha):
    _con_sesion(sesion, "DELETE", "/rest/v1/asignaciones",
                params={"atleta_id": f"eq.{atleta_id}", "fecha": f"eq.{fecha}"})


def borrar_cuenta(sesion):
    """Borra la cuenta y, en cascada, todos sus datos."""
    _con_sesion(sesion, "POST", "/rest/v1/rpc/borrar_mi_cuenta", json={})
