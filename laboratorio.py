"""Cycling Digital Twin Lab: laboratorio de escenarios del gemelo (pantalla y guardado)."""
from datetime import date, datetime

import gradio as gr
import pandas as pd

import gemelo
import graficas
import motor
import nube

COLUMNAS = ["Plan", "Horas por semana", "Intensidad (IF)", "Días de descanso"]
# Ejemplos configurables, no recomendaciones: (nombre, factor de horas, IF, descanso)
EJEMPLOS = [("A · Más volumen", 1.3, 0.68, 1), ("B · Más intensidad", 1.0, 0.78, 2),
            ("C · Equilibrado", 1.1, 0.72, 1), ("D · Mantenimiento", 0.6, 0.65, 2)]
ESTADOS = {
    "sin_datos": "⚪ sin datos suficientes",
    "no_concluyente": "⚪ no concluyente (pocas pruebas)",
    "supera_al_base": "🟢 supera a «mi FTP no cambia»",
    "no_supera_al_base": "🟠 no supera a «mi FTP no cambia»: úsalo solo de referencia",
}


def plantilla(horas):
    horas = horas if horas and horas > 0 else 8
    return pd.DataFrame([[n, round(horas * f, 1), i, d] for n, f, i, d in EJEMPLOS],
                        columns=COLUMNAS)


def pruebas_ftp(sesion):
    """Todas las pruebas de FTP que registraste (medidas por ti, no estimadas)."""
    pruebas = []
    for o in nube.leer_objetivos(sesion):
        pruebas.append((date.fromisoformat(o["creado"][:10]), o["ftp_inicial"]))
        pruebas += [(date.fromisoformat(s["fecha"]), s["ftp"])
                    for s in nube.leer_seguimientos(sesion, o["id"]) if s.get("ftp")]
    return pruebas


def _gemelo_de(sesion, tipo, horas):
    """Constantes de recuperación: las aprendidas de la persona o las de su tipo de gemelo."""
    v = gemelo.versiones().loc[tipo]
    base = {"tau_fatiga": float(v["tau_fatiga"]), "tau_fitness": float(v["tau_fitness"])}
    if not sesion:
        return base, False
    try:
        a = gemelo.aprender(tipo, nube.leer_chequeos(sesion), nube.leer_actividades(sesion), horas)
    except nube.ErrorNube:
        return base, False
    return (a, True) if a["aprendio"] else (base, False)


def _numero(valor):
    """Acepta 0,72 y 0.72. Devuelve None si no es un número."""
    if isinstance(valor, str):
        valor = valor.strip().replace(",", ".")
    try:
        numero = float(valor)
    except (TypeError, ValueError):
        return None
    return None if numero != numero else numero  # descarta NaN


def _leer_tabla(tabla):
    filas = []
    for _, f in pd.DataFrame(tabla).iterrows():
        nombre = "" if pd.isna(f.iloc[0]) else str(f.iloc[0]).strip()
        nombre = nombre or "Plan"
        horas, intensidad, descanso = (_numero(f.iloc[1]), _numero(f.iloc[2]),
                                       _numero(f.iloc[3]))
        if horas is None or not 1 <= horas <= 30:
            raise gr.Error(f"«{nombre}»: las horas por semana deben ser un número entre 1 y 30.")
        if intensidad is None or not 0.5 <= intensidad <= 0.95:
            raise gr.Error(f"«{nombre}»: la intensidad (IF) debe ser un número entre 0,50 y 0,95 "
                           "(0,65 = suave, 0,75 = moderada, 0,85 = dura).")
        if descanso is None or not 0 <= descanso <= 5:
            raise gr.Error(f"«{nombre}»: los días de descanso deben ser un número entre 0 y 5.")
        filas.append((nombre, horas, intensidad, int(round(descanso))))
    return filas


def _dia_carrera(fecha_carrera, semanas):
    try:
        dias = (date.fromisoformat((fecha_carrera or "").strip()) - date.today()).days
    except ValueError:
        return None
    return dias if 0 <= dias < semanas * 7 else None


def simular(sesion, tipo, horas, ftp, peso, semanas, fecha_carrera, tabla):
    if not ftp or not 80 <= ftp <= 500:
        raise gr.Error("Revisa tu FTP en la pestaña Perfil (entre 80 y 500 W).")
    if not horas or not 1 <= horas <= 30:
        raise gr.Error("Revisa tus horas por semana en la pestaña Perfil.")
    definiciones = _leer_tabla(tabla)
    semanas = int(semanas)
    taus, personal = _gemelo_de(sesion, tipo, horas)
    actividades, pruebas, nota = [], [], ""
    if sesion:
        try:
            actividades = nube.leer_actividades(sesion)
            pruebas = pruebas_ftp(sesion)
        except nube.ErrorNube as e:
            nota = f"⚠️ No se pudieron leer tus datos guardados: {str(e)[:120]}\n\n"

    t = dict(tau_fitness=taus["tau_fitness"], tau_fatiga=taus["tau_fatiga"])
    estado = motor.estado_inicial(actividades, horas, **t)
    ajuste = motor.ajustar(pruebas, estado)
    validacion = motor.validar(pruebas, estado)
    conf = motor.confiabilidad(estado, ajuste, validacion)
    dia = _dia_carrera(fecha_carrera, semanas)
    try:
        resultados = motor.comparar(definiciones, semanas, estado, ajuste, float(ftp),
                                    peso if peso and peso > 0 else None, dia, **t)
    except ValueError as e:
        raise gr.Error(str(e))

    filas = []
    for r in resultados:
        p10, p50, p90 = r["ftp_final"]
        fila = [r["nombre"], f"{p50:.0f} W ({p10:.0f}–{p90:.0f})",
                f"{r['wkg_final'][1]:.2f}" if r["wkg_final"] else "—",
                f"{r['carga_total']:.0f}", f"{r['tsb_ultima_semana']:+.0f}",
                f"{r['pico_fatiga']:.2f}"]
        if dia is not None:
            fila.append(r["compatibilidad"])
        filas.append(fila)
    columnas = ["Plan", f"FTP en {semanas} sem. (rango 80 %)", "W/kg", "Carga total (TSS)",
                "Frescura última semana", "Fatiga máx./fitness"]
    if dia is not None:
        columnas.append("Para tu competencia")
    comparacion = pd.DataFrame(filas, columns=columnas)

    cabecera = (
        f"{nota}**Todos los planes parten del mismo estado:** fitness {estado['ctl']:.0f}, "
        f"fatiga {estado['atl']:.0f}, FTP {ftp:.0f} W "
        f"({'tu gemelo ya aprendió tus tiempos de recuperación' if personal else 'gemelo ' + tipo}).\n\n"
        "**Son hipótesis del modelo, no resultados garantizados.**")
    fiab = "### Qué tan fiable es\n" + "".join(f"- {a}\n" for a in conf["avisos"])
    if validacion["n_validadas"]:
        fiab += (f"\n**Validación hacia delante** ({validacion['n_validadas']} predicciones "
                 f"hechas solo con datos anteriores): estado {ESTADOS[validacion['estado']]}. "
                 f"Error medio del modelo {validacion['mae_modelo']:.2f} % frente a "
                 f"{validacion['mae_base']:.2f} % de «mi FTP no cambia»; "
                 f"el rango del 80 % acertó {validacion['cobertura']:.0f} % de las veces; "
                 f"sesgo {validacion['sesgo']:+.2f} %.\n")
    else:
        fiab += f"\n**Validación:** {ESTADOS[validacion['estado']]}.\n"

    por_que = "".join(f"#### {r['nombre']}\n\n{motor.explicar(r, ajuste, estado, validacion, float(ftp))}\n\n"
                      for r in resultados)

    guardable = {
        "parametros": {"definiciones": definiciones, "semanas": semanas, "ftp": float(ftp),
                       "peso": peso, "horas": horas, "tipo": tipo,
                       "fecha_carrera": (fecha_carrera or "").strip()},
        "resultados": [{"nombre": r["nombre"], "ftp_final": list(r["ftp_final"]),
                        "tsb_ultima_semana": r["tsb_ultima_semana"],
                        "carga_total": r["carga_total"]} for r in resultados],
        "modelo": {"r": ajuste["r"], "r_sd": ajuste["r_sd"], "sigma": ajuste["sigma"],
                   "pruebas": ajuste["pruebas"], "personal": ajuste["personal"],
                   "validacion": validacion["estado"], "n_validadas": validacion["n_validadas"],
                   "actividades": estado["actividades"], "taus": taus["tau_fatiga"],
                   "calculado": datetime.now().isoformat(timespec="minutes")},
    }
    return (cabecera, graficas.laboratorio_ftp(resultados, float(ftp)),
            graficas.laboratorio_forma(resultados, dia), comparacion, fiab, por_que, guardable)


# ---------- vista del entrenador ----------

def ver_atleta(sesion, atleta_id, semanas):
    """Gemelo de un atleta que autorizó al entrenador. Sin datos de salud (chequeos)."""
    vacio = ("", None, pd.DataFrame())
    if not sesion or not atleta_id:
        return ("Elige un atleta del panel.", *vacio[1:])
    try:
        d = nube.datos_gemelo_atleta(sesion, atleta_id)
    except nube.ErrorNube as e:
        raise gr.Error(str(e).replace("**", ""))
    pruebas = [(date.fromisoformat(p["fecha"]), p["ftp"]) for p in d["pruebas"]]
    if not pruebas:
        return ("Este atleta aún no tiene ninguna prueba de FTP registrada en Progreso; "
                "sin ella no se puede simular.", *vacio[1:])
    ftp = float(max(pruebas)[1])  # la prueba más reciente
    horas = float(d["horas"] or 8)
    estado = motor.estado_inicial(d["actividades"], horas)
    ajuste = motor.ajustar(pruebas, estado)
    validacion = motor.validar(pruebas, estado)
    conf = motor.confiabilidad(estado, ajuste, validacion)
    definiciones = [(n, h, i, x) for n, h, i, x in
                    _leer_tabla(plantilla(horas))]
    resultados = motor.comparar(definiciones, int(semanas), estado, ajuste, ftp)
    filas = [[r["nombre"], f"{r['ftp_final'][1]:.0f} W ({r['ftp_final'][0]:.0f}–{r['ftp_final'][2]:.0f})",
              f"{r['tsb_ultima_semana']:+.0f}", f"{r['pico_fatiga']:.2f}"] for r in resultados]
    tabla = pd.DataFrame(filas, columns=["Plan", f"FTP en {int(semanas)} sem. (rango 80 %)",
                                         "Frescura última semana", "Fatiga máx./fitness"])
    texto = (f"**Gemelo del atleta** · FTP más reciente {ftp:.0f} W · fitness {estado['ctl']:.0f}, "
             f"fatiga {estado['atl']:.0f} · {estado['actividades']} actividades · "
             f"{ajuste['pruebas']} pruebas de FTP · validación: {ESTADOS[validacion['estado']]}.\n\n"
             "No incluye sus datos de salud (chequeos), que son solo del atleta. "
             "**El atleta puede ver que consultaste sus datos.** Son hipótesis del modelo.\n\n"
             + "".join(f"- {a}\n" for a in conf["avisos"]))
    return texto, graficas.laboratorio_ftp(resultados, ftp), tabla


def mis_accesos(sesion):
    """Para el atleta: quién consultó su gemelo."""
    if not sesion:
        return "Inicia sesión para ver quién consultó tus datos."
    try:
        filas = nube.mis_accesos(sesion)
    except nube.ErrorNube:
        return "No se pudo leer el registro (¿ya ejecutaste gemelo_entrenador.sql?)."
    if not filas:
        return "Ningún entrenador ha consultado tus datos."
    return "\n".join(f"- {f['fecha'][:16].replace('T', ' ')} · {f['apodo']}" for f in filas)


# ---------- historial de simulaciones ----------

def _etiqueta(s):
    return f"{s['nombre']} · {s['creado'][:10]}"


def listar(sesion):
    if not sesion:
        return gr.Dropdown(choices=[], value=None)
    try:
        opciones = [(_etiqueta(s), s["id"]) for s in nube.leer_simulaciones(sesion)]
    except nube.ErrorNube:
        return gr.Dropdown(choices=[], value=None)
    return gr.Dropdown(choices=opciones, value=opciones[0][1] if opciones else None)


def guardar(sesion, nombre, guardable):
    if not sesion:
        raise gr.Error("Inicia sesión en Progreso para guardar simulaciones.")
    if not guardable:
        raise gr.Error("Primero simula tus planes.")
    nombre = (nombre or "").strip() or f"Simulación {date.today().isoformat()}"
    try:
        nube.guardar_simulacion(sesion, {"nombre": nombre[:80], **guardable})
    except nube.ErrorNube as e:
        raise gr.Error(str(e).replace("**", ""))
    gr.Info("Simulación guardada.")
    return listar(sesion)


def abrir(sesion, simulacion_id):
    """Carga una simulación guardada en el editor: sirve para consultarla o duplicarla."""
    if not sesion or not simulacion_id:
        raise gr.Error("Elige una simulación guardada.")
    try:
        s = next((x for x in nube.leer_simulaciones(sesion) if x["id"] == simulacion_id), None)
    except nube.ErrorNube as e:
        raise gr.Error(str(e).replace("**", ""))
    if s is None:
        raise gr.Error("Esa simulación ya no existe.")
    p = s["parametros"]
    tabla = pd.DataFrame(p["definiciones"], columns=COLUMNAS)
    return tabla, p["semanas"], f"{s['nombre']} (copia)"


def borrar(sesion, simulacion_id):
    if not sesion or not simulacion_id:
        raise gr.Error("Elige una simulación guardada.")
    try:
        nube.borrar_simulacion(sesion, simulacion_id)
    except nube.ErrorNube as e:
        raise gr.Error(str(e).replace("**", ""))
    return listar(sesion)

