"""Pantalla del gemelo digital."""
from datetime import date

import gradio as gr
import pandas as pd

import gemelo
import graficas
import nube

COLORES = {"verde": ("#0ca30c", "🟢"), "amarillo": ("#fab219", "🟡"), "rojo": ("#d03b3b", "🔴")}


def tabla_versiones():
    v = gemelo.versiones()
    return pd.DataFrame({
        "Tipo de gemelo": v.index,
        "% de atletas": v["porcentaje"].round(0).astype(int),
        "Días de recuperación": v["tau_fatiga"].round(1),
        "Mejora en 12 semanas": v["mejora"].map(lambda x: f"{x:.1f} %"),
        "Días con sobrecarga": v["sobrecarga"].map(lambda x: f"{x:.0f} %"),
    })


def sugerir(edad, nivel):
    tipo = gemelo.tipo_sugerido(edad or 30, (nivel or "Intermedio").lower())
    return tipo, f"**Sugerido para ti: {tipo}.** {gemelo.TIPOS[tipo]}"


def describir(tipo):
    return f"**{tipo}.** {gemelo.TIPOS[tipo]}"


def _validar(chequeo):
    limites = {"hrv": ("La variabilidad cardiaca (ms)", 5, 250),
               "pulso": ("El pulso en reposo", 30, 120),
               "sueno": ("Las horas de sueño", 0, 16),
               "glucosa": ("La glucosa (mg/dL)", 30, 500)}
    for clave, (nombre, minimo, maximo) in limites.items():
        if chequeo[clave] is not None and not minimo <= chequeo[clave] <= maximo:
            raise gr.Error(f"{nombre} debe estar entre {minimo} y {maximo}.")


def cargar_reto(nombre):
    return gemelo.RETOS[nombre]


def _modelo_de(tipo):
    v = gemelo.versiones().loc[tipo]
    return {"tau_fatiga": float(v["tau_fatiga"]), "tau_fitness": float(v["tau_fitness"])}


def extremo(sesion, tipo, horas, horas_dia, esfuerzo, dias):
    """Pone al gemelo a hacer un reto extremo y compara los cuatro tipos."""
    if not horas or not 1 <= horas <= 30:
        raise gr.Error("Revisa tus horas por semana en la pestaña Perfil.")
    modelo_gemelo = _modelo_de(tipo)
    personal = False
    if sesion:  # si el gemelo ya aprendió de la persona, se usa el suyo
        try:
            aprendido = gemelo.aprender(tipo, nube.leer_chequeos(sesion),
                                        nube.leer_actividades(sesion), horas)
            if aprendido["aprendio"]:
                modelo_gemelo, personal = aprendido, True
        except nube.ErrorNube:
            pass  # sin datos guardados se usa el gemelo genérico

    r = gemelo.laboratorio(modelo_gemelo, horas, horas_dia, esfuerzo, int(dias))
    color, titulo = r["veredicto"]
    recuperacion = ("más de 6 semanas" if r["recuperacion"] is None
                    else f"{r['recuperacion']} días")
    texto = f"""## {COLORES[color][1]} {titulo}
{'Con **tu** gemelo, que ya aprendió de ti.' if personal else f'Con el gemelo **{tipo}**.'}

| Qué pasó | Resultado |
|---|---|
| Carga de cada día | {r['veces_normal']:.1f} veces lo que entrenas normalmente |
| Días en sobrecarga | {r['dias_rojos']} |
| Peor caída de rendimiento | {r['caida_maxima']:.0f} % |
| Tiempo para recuperarse | {recuperacion} |
| 6 semanas después, comparado con no haberlo hecho | {r['cambio_final']:+.0f} % de rendimiento |
"""
    if color == "rojo":
        texto += ("\n**No intentes esto.** Un bloque así necesita años de preparación y "
                  "supervisión de un profesional.")

    filas = []
    for nombre in gemelo.TIPOS:
        x = gemelo.laboratorio(_modelo_de(nombre), horas, horas_dia, esfuerzo, int(dias))
        filas.append([
            nombre, f"{COLORES[x['veredicto'][0]][1]} {x['veredicto'][1].replace('Tu gemelo ', '').capitalize()}",
            "Más de 6 semanas" if x["recuperacion"] is None else f"{x['recuperacion']} días",
            f"{x['caida_maxima']:.0f} %",
        ])
    comparacion = pd.DataFrame(filas, columns=["Tipo de gemelo", "Resultado",
                                               "Recuperación", "Peor caída"])
    return texto, graficas.extremo(r), comparacion


def consultar(sesion, tipo, horas, hrv, pulso, sueno, sensacion, glucosa, sesion_hoy, guardar):
    """Chequeo del día + simulación de lo que pasa según lo que entrene hoy."""
    if not horas or not 1 <= horas <= 30:
        raise gr.Error("Revisa tus horas por semana en la pestaña Perfil.")
    # un campo vacío llega como 0: significa que no hay dato
    chequeo = {"hrv": hrv or None, "pulso": pulso or None, "sueno": sueno or None,
               "glucosa": glucosa or None, "sensacion": int(sensacion)}
    _validar(chequeo)
    hoy = date.today().isoformat()

    actividades, anteriores, nota_datos = [], [], ""
    if sesion:
        try:
            actividades = nube.leer_actividades(sesion)
            anteriores = [c for c in nube.leer_chequeos(sesion) if c["fecha"] < hoy]
            if guardar:
                nube.guardar_chequeo(sesion, {**chequeo, "fecha": hoy})
        except nube.ErrorNube as e:
            nota_datos = f"⚠️ No se pudieron usar tus datos guardados: {str(e)[:150]}"

    recientes = [*anteriores, {**chequeo, "fecha": hoy}]
    modelo_gemelo = gemelo.aprender(tipo, recientes, actividades, horas)
    resultados, ratio_hoy = gemelo.simular(modelo_gemelo, actividades, horas, sesion_hoy)
    color, titulo, motivos = gemelo.semaforo(chequeo, anteriores, ratio_hoy)
    punto = COLORES[color][1]

    texto = f"## {punto} {titulo}\n" + "".join(f"- {m}\n" for m in motivos)
    aviso = gemelo.aviso_glucosa(chequeo["glucosa"])
    if aviso:
        texto += f"\n⚠️ **{aviso}**\n"
    if color != "verde" and gemelo.SESIONES_HOY[sesion_hoy] > 50:
        texto += (f"\n**Tu gemelo recomienda cambiar {sesion_hoy}** por "
                  f"{'descanso' if color == 'rojo' else 'un rodaje suave'}.\n")

    dias = modelo_gemelo["dias"]
    if not sesion:
        aprendizaje = ("**Modo de prueba:** estás usando el gemelo genérico. Inicia sesión en "
                       "**Progreso** para que aprenda de ti.")
    elif modelo_gemelo["aprendio"]:
        aprendizaje = (f"**Tu gemelo ya aprendió de ti:** tardas "
                       f"{modelo_gemelo['tau_fatiga']:.1f} días en recuperarte "
                       f"(el gemelo genérico de tu tipo: {modelo_gemelo['previo']:.1f}).")
    elif dias >= gemelo.DIAS_PARA_APRENDER:
        aprendizaje = ("Tengo tus chequeos, pero necesito más entrenamientos registrados en el "
                       "**Club** (o señales más claras) para ajustarme a ti.")
    else:
        aprendizaje = (f"**Estoy conociéndote:** {dias} de {gemelo.DIAS_PARA_APRENDER} días de "
                       "chequeo. Registra también tus entrenamientos en el **Club**.")
    if sesion and not guardar:
        aprendizaje += " El chequeo de hoy no se guardó (marca la casilla para guardarlo)."
    if nota_datos:
        aprendizaje = f"{nota_datos}\n\n{aprendizaje}"

    filas = []
    for nombre, r in resultados.items():
        ratio = r["ratio_manana"]
        fatiga = "🔴 Muy alta" if ratio > 1.4 else "🟡 Alta" if ratio > 1.15 else "🟢 Controlada"
        n = r["dias_recuperar"]
        recuperar = ("Más de 2 semanas" if n is None else "Al día siguiente" if n == 0
                     else f"{n + 1} días")
        filas.append([nombre, fatiga, f"{r['frescura_manana']:+.0f}", recuperar,
                      f"{r['fitness_final']:.1f}"])
    tabla = pd.DataFrame(filas, columns=["Opción", "Fatiga mañana", "Frescura mañana",
                                         "Recuperado en", "Fitness en 2 semanas"])
    return texto, tabla, graficas.gemelo(resultados), aprendizaje
