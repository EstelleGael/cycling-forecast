"""Cycling Performance Forecast · Titanes Sport Clinic: interfaz Gradio."""
import os
from datetime import date
from functools import partial

import gradio as gr
import pandas as pd

import club
import cuenta
import equipo
import estilo
import explicaciones
import exportar
import gemelo
import gemelo_vista
import laboratorio
import graficas
import importar
import modelo as m
import perfil
import plan
import recordar
import temporada as t
from modelo import pct

MODELO, METRICAS = m.entrenar(m.simular_poblacion())
ICONO_RIESGO = {"Bajo": "🟢", "Medio": "🟡", "Alto": "🔴"}
COLOR_RIESGO = {"Bajo": "#0ca30c", "Medio": "#fab219", "Alto": "#d03b3b"}


def _validar(a):
    limites = {
        "edad": ("La edad", 16, 80),
        "peso": ("El peso (kg)", 40, 150),
        "estatura": ("La estatura (cm)", 130, 220),
        "ftp": ("El FTP (W)", 80, 500),
        "horas": ("Las horas por semana", 1, 30),
        "experiencia": ("Los años de experiencia", 0, 60),
    }
    for clave, (nombre, minimo, maximo) in limites.items():
        if a[clave] is None or not minimo <= a[clave] <= maximo:
            raise gr.Error(f"{nombre} debe estar entre {minimo} y {maximo}.")
    if a["experiencia"] > a["edad"]:
        raise gr.Error("Los años de experiencia no pueden superar la edad.")


def _validar_potencias(p5s, p1m, p5m, ftp):
    """Devuelve las potencias informadas. Un campo vacío o en 0 se ignora."""
    campos = [("5s", "5 segundos", p5s, 200, 2500), ("1min", "1 minuto", p1m, 100, 1200),
              ("5min", "5 minutos", p5m, 80, 700)]
    potencias = {}
    for clave, nombre, valor, minimo, maximo in campos:
        if not valor:
            continue
        if not minimo <= valor <= maximo:
            raise gr.Error(f"La potencia de {nombre} debe estar entre {minimo} y {maximo} W.")
        potencias[clave] = valor
    # A menor duración, más potencia
    en_orden = [*potencias.values(), ftp]
    if any(corta < larga for corta, larga in zip(en_orden, en_orden[1:])):
        raise gr.Error("Revisa tus potencias: en esfuerzos más cortos debe haber más watts "
                       "(5 s > 1 min > 5 min > FTP).")
    return potencias


def semanas_hasta(fecha_carrera, hoy=None):
    """Semanas de plan hasta una competencia, para terminar justo esa semana."""
    try:
        dias = (date.fromisoformat(fecha_carrera.strip()) - (hoy or date.today())).days
    except ValueError:
        raise gr.Error("Escribe la fecha como AAAA-MM-DD, por ejemplo 2027-03-15.")
    if not 21 <= dias <= 364:
        raise gr.Error("Para armar el plan, la competencia debe estar entre 3 y 52 semanas.")
    return -(-dias // 7)  # redondeo hacia arriba


def analizar(edad, peso, estatura, ftp, horas, nivel, experiencia, objetivo, semanas,
             aumento, bloque, dias, tipo, optimizar,
             p5s=None, p1m=None, p5m=None, sexo="Hombre", perfil_elegido=perfil.AUTOMATICO,
             fecha_carrera="", fecha_intermedia=""):
    if (fecha_carrera or "").strip():
        semanas = semanas_hasta(fecha_carrera)  # la competencia manda sobre el plazo
    a = dict(edad=edad, peso=peso, estatura=estatura, ftp=ftp, horas=horas,
             experiencia=experiencia, objetivo=objetivo, semanas=int(semanas),
             nivel=nivel.lower())
    _validar(a)
    potencias = _validar_potencias(p5s, p1m, p5m, ftp)
    ciclista = perfil.detectar(peso, estatura, ftp, tipo, sexo, potencias, perfil_elegido)

    if optimizar:
        aumento, bloque = t.optimizar(horas, a["semanas"])

    # El plan se simula primero porque afecta a la probabilidad
    temp = t.simular_temporada(horas, a["semanas"], aumento, int(bloque))
    a["factor_plan"] = t.factor_plan(temp, horas)
    info = t.picos(temp)
    nivel_riesgo, interpretacion, detalle = t.alertas(temp)

    d = m.diagnostico(MODELO, a)
    esc = m.escenarios(MODELO, a)
    mejor = m.mejor_accion(esc)
    recs = t.recomendaciones(MODELO, a, temp)

    # Resumen: lo esencial de un vistazo
    if d["probabilidad"] >= 1:
        accion = ("Subir la meta", "Ya alcanzaste este objetivo")
    elif mejor is None:
        accion = ("Más plazo", "Ningún cambio aislado ayuda mucho")
    else:
        despues = "objetivo alcanzado" if mejor["probabilidad"] >= 1 else pct(mejor["probabilidad"])
        accion = (mejor["escenario"], f"{pct(d['probabilidad'])} → {despues}")
    realista = f"{d['realista']:.2f} W/kg" if d["realista"] else "Tu nivel actual"
    aviso = None
    if a["factor_plan"] < 0.95:
        aviso = (f"Tu plan actual reduce la probabilidad: aprovecha el {a['factor_plan']:.0%} "
                 "de lo que lograría un plan equilibrado.")
    resumen = estilo.resumen(
        d["probabilidad"],
        pct(d["probabilidad"]),
        f"Llegar a {objetivo:.1f} W/kg ({d['ftp_objetivo']:.0f} W) en {a['semanas']} semanas"
        f" · Dificultad: {d['dificultad']}",
        [
            ("Mejor acción", *accion, None),
            ("Meta realista", realista, f"Hoy: {d['wkg']:.2f} W/kg", None),
            ("Cuándo competir", f"Sem. {info['ventana'][0]}-{info['ventana'][1]}",
             "Tu mejor momento de forma", None),
            ("Riesgo de sobrecarga", nivel_riesgo, interpretacion, COLOR_RIESGO[nivel_riesgo]),
        ],
        aviso,
    ) + estilo.perfil(ciclista)

    # Plan semanal
    semanas_plan = plan.crear_plan(temp, ftp, a["nivel"], int(dias), tipo, ciclista)
    tests = [str(s["semana"]) for s in semanas_plan if s["test"]]
    origen = "Calculado para ti" if optimizar else "Con tus ajustes"
    descarga_texto = f"una semana de descarga cada {int(bloque)} de carga" if bloque else "sin descargas"
    texto_plan = (
        f"### Plan {tipo.lower() if tipo != 'Subir mi FTP' else 'para subir tu FTP'} · {int(dias)} días por semana\n"
        f"**{origen}:** subida de carga del {aumento:g} % semanal y {descarga_texto}.\n\n"
        f"**Test de FTP:** {'semanas ' + ', '.join(tests) if tests else 'no hay en un plazo tan corto'}. "
        "Pulsa cada semana para ver sus días."
    )
    nota_perfil = " (aproximado)" if ciclista["origen"] == "aproximado" else ""
    texto_plan += f"\n\n**Adaptado a tu perfil:** {ciclista['nombre']}{nota_perfil}."
    if ciclista["debil"]:
        texto_plan += " En la fase base trabajas tu punto débil y después potencias tu fortaleza."
    maximo = max(s["horas"] for s in semanas_plan)
    if maximo < temp["horas"].max() * 0.85:
        texto_plan += (f"\n\n⚠️ En {int(dias)} días caben unas {maximo:.0f} horas semanales, "
                       f"no {horas:g}. Añade un día para aprovechar todo tu tiempo.")
    archivo = plan.exportar_csv(semanas_plan)

    # Detalle
    diagnostico = f"""| Indicador | Valor |
|---|---|
| W/kg actual | {d['wkg']:.2f} |
| FTP objetivo | {d['ftp_objetivo']:.0f} W |
| Watts necesarios | {d['watts_faltantes']:.0f} W |
| Mejora requerida | {d['mejora_pct']:.1f} % |
"""
    curva_ftp = m.pronostico_ftp(a)
    pronostico = graficas.pronostico(curva_ftp, d["ftp_objetivo"])
    fig_carga, fig_preparacion = graficas.carga(temp, info), graficas.preparacion(temp, info)
    texto_competencia = ""
    if (fecha_intermedia or "").strip():
        try:
            semana_carrera = explicaciones.semana_de_la_fecha(fecha_intermedia, len(temp))
        except ValueError as e:
            raise gr.Error(str(e))
        texto_competencia = explicaciones.competencia(temp, semana_carrera, curva_ftp, peso)
        for figura in (fig_carga, fig_preparacion):
            figura.add_vline(x=semana_carrera, line=dict(color="#14213d", width=2, dash="dot"),
                             annotation_text="🏁 Carrera", annotation_position="bottom right")
    tabla_esc = pd.DataFrame({
        "Escenario": esc["escenario"],
        "Probabilidad": esc["probabilidad"].map(pct),
        "Diferencia": (esc["diferencia"] * 100).map(lambda x: f"{x:+.0f} puntos"),
    })
    nota_peso = "Los escenarios de peso suponen que mantienes tu FTP."
    if len(esc) < len(m.ESCENARIOS):
        nota_peso += (" Se ocultan los que no son recomendables por tu edad o porque "
                      f"dejarían tu índice de masa corporal por debajo de {m.IMC_MINIMO}.")
    metas = m.comparar_objetivos(MODELO, a)
    comparador = graficas.objetivos(metas)
    tabla_temp = pd.DataFrame({
        "Semana": temp["semana"],
        "Fitness": temp["fitness"].round(0),
        "Fatiga": temp["fatiga"].round(0),
        "Preparación": temp["preparacion"].round(0),
        "Riesgo": temp["riesgo"].map(lambda r: f"{ICONO_RIESGO[r]} {r}"),
    })
    texto_alertas = f"{interpretacion}\n\n"
    if detalle:
        texto_alertas += "| Alerta | Semanas |\n|---|---|\n"
        texto_alertas += "".join(f"| {k} | {v} |\n" for k, v in detalle.items())
    texto_alertas += ("\n*Es una estimación de fatiga y sobrecarga a partir del plan. "
                      "No predice lesiones.*")

    return (
        resumen,
        "### Qué hacer\n\n" + "\n".join(f"- {r}" for r in recs),
        texto_plan, estilo.calendario(semanas_plan, plan.DIAS, info["ventana"]), archivo,
        diagnostico, pronostico, tabla_esc, nota_peso, comparador,
        fig_carga, fig_preparacion, tabla_temp,
        texto_alertas,
        gr.Tabs(selected="resumen"),
        # por si el usuario quiere guardar el objetivo o exportar el plan
        {**a, "probabilidad": d["probabilidad"], "plan": semanas_plan},
        "",
        texto_competencia,
        explicaciones.pronostico(curva_ftp, ftp, d["ftp_objetivo"]),
        explicaciones.objetivos(metas, objetivo),
        explicaciones.carga(temp, info),
        explicaciones.preparacion(temp, info),
    )


with gr.Blocks(title=f"Cycling Forecast · {estilo.MARCA}") as demo:
    gr.HTML(estilo.cabecera())

    sesion = gr.State(None)           # una sesión por visitante
    ultimo_analisis = gr.State(None)
    # se queda en el navegador para no pedir la contraseña cada vez
    sesion_navegador = gr.BrowserState(None, storage_key="titanes_sesion",
                                       secret=recordar.SECRETO)

    with gr.Tabs() as pestanas:
        with gr.Tab("Perfil", id="perfil"):
            with gr.Row():
                with gr.Column(min_width=270):
                    gr.HTML(estilo.seccion("Sobre ti"))
                    edad = gr.Number(label="Edad", value=30)
                    peso = gr.Number(label="Peso (kg)", value=70)
                    estatura = gr.Number(label="Estatura (cm)", value=175)
                with gr.Column(min_width=270):
                    gr.HTML(estilo.seccion("Tu rendimiento"))
                    ftp = gr.Number(
                        label="FTP actual (W)", value=240,
                        info="La potencia máxima que puedes sostener durante una hora",
                    )
                    horas = gr.Number(label="Horas disponibles por semana", value=8)
                    experiencia = gr.Number(label="Años entrenando", value=3)
                    nivel = gr.Radio(["Principiante", "Intermedio", "Avanzado"],
                                     value="Intermedio", label="Nivel")
                with gr.Column(min_width=270):
                    gr.HTML(estilo.seccion("Tu meta"))
                    objetivo = gr.Slider(
                        2.5, 6.0, value=3.6, step=0.1, label="Objetivo (W/kg)",
                        info="Watts de FTP por cada kilo de peso",
                    )
                    semanas = gr.Radio(m.HORIZONTES, value=24, label="Plazo (semanas)")
                    fecha_carrera = gr.Textbox(
                        label="Fecha de tu competencia (opcional)", placeholder="2027-03-15",
                        info="Tu carrera principal: el plan termina ese día y reemplaza el plazo",
                    )
                    fecha_intermedia = gr.Textbox(
                        label="¿Otra carrera antes? (opcional)", placeholder="2027-02-10",
                        info="Una competencia a mitad del plan: te diremos cómo llegarás",
                    )
                    tipo = gr.Dropdown(plan.OBJETIVOS_TIPO, value="Subir mi FTP",
                                       label="¿Para qué entrenas?")
                    dias = gr.Slider(3, 6, value=4, step=1, label="Días de bici por semana")
                    with gr.Accordion("Ajustes del plan", open=False):
                        optimizar = gr.Checkbox(
                            value=True,
                            label="Calcular automáticamente la mejor progresión (recomendado)",
                        )
                        gr.Markdown("Desmárcalo para usar tus propios valores:")
                        aumento = gr.Slider(0, 30, value=6, step=1,
                                            label="Aumento semanal de carga (%)")
                        bloque = gr.Slider(0, 8, value=3, step=1,
                                           label="Semanas de carga antes de descansar",
                                           info="0 = sin semanas de descarga")
            with gr.Accordion("¿Qué tipo de ciclista eres? (opcional)", open=False):
                gr.Markdown(
                    "Si conoces tus **mejores potencias** (aparecen en la curva de potencia de "
                    "TrainingPeaks, Strava o Garmin), escribe al menos dos. Si no, deja los "
                    "campos vacíos y estimaremos tu perfil de forma aproximada."
                )
                with gr.Row():
                    p5s = gr.Number(label="Mejor potencia en 5 segundos (W)", value=None)
                    p1m = gr.Number(label="Mejor potencia en 1 minuto (W)", value=None)
                    p5m = gr.Number(label="Mejor potencia en 5 minutos (W)", value=None)
                with gr.Row():
                    sexo = gr.Radio(["Hombre", "Mujer"], value="Hombre",
                                    label="Tabla de referencia")
                    perfil_elegido = gr.Dropdown(
                        [perfil.AUTOMATICO, *perfil.PERFILES], value=perfil.AUTOMATICO,
                        label="Mi perfil",
                    )
            boton = gr.Button("Analizar mi rendimiento", variant="primary", size="lg")

        with gr.Tab("Resumen", id="resumen"):
            resumen = gr.HTML(
                '<div class="heroe">Completa tu perfil y pulsa <b>Analizar mi rendimiento</b>.</div>'
            )
            resumen_competencia = gr.Markdown()
            recomendaciones = gr.Markdown()
            with gr.Group():
                investigacion = gr.Checkbox(
                    value=False,
                    label="Opcional: permito usar mis datos, sin mi correo, para mejorar las predicciones",
                )
                boton_guardar = gr.Button("Guardar mi objetivo", variant="secondary")
            estado_guardar = gr.Markdown()

            with gr.Accordion("Diagnóstico y pronóstico de FTP", open=False):
                diagnostico = gr.Markdown()
                plot_pronostico = gr.Plot(show_label=False)
                explica_pronostico = gr.Markdown()
            with gr.Accordion("Escenarios y comparador de objetivos", open=False):
                tabla_esc = gr.Dataframe(interactive=False)
                nota_peso = gr.Markdown()
                plot_objetivos = gr.Plot(show_label=False)
                explica_objetivos = gr.Markdown()
            with gr.Accordion("Evolución semanal", open=False):
                plot_carga = gr.Plot(show_label=False)
                explica_carga = gr.Markdown()
                plot_preparacion = gr.Plot(show_label=False)
                explica_preparacion = gr.Markdown()
                gr.Markdown(explicaciones.GLOSARIO)
                tabla_temp = gr.Dataframe(interactive=False)
            with gr.Accordion("Alertas", open=False):
                texto_alertas = gr.Markdown()

        with gr.Tab("Mi plan", id="plan"):
            texto_plan = gr.Markdown("Completa tu perfil y pulsa **Analizar mi rendimiento**.")
            calendario = gr.HTML()
            descarga = gr.File(label="Descargar plan (se abre en Excel)")
            with gr.Accordion("⌚ Enviar una semana a Zwift o Garmin", open=False):
                semana_exportar = gr.Number(label="Número de semana", value=1, precision=0)
                boton_exportar = gr.Button("Crear archivos")
                archivo_exportado = gr.File(label="Archivos de la semana (.zip con instrucciones)")

        with gr.Tab("Progreso", id="progreso") as tab_progreso:
            with gr.Accordion("Mi cuenta", open=True):
                estado_cuenta = gr.Markdown("Inicia sesión o crea una cuenta para guardar tu avance.")
                with gr.Row():
                    correo = gr.Textbox(label="Correo", type="email")
                    clave = gr.Textbox(label="Contraseña (mínimo 8 caracteres)", type="password")
                acepta = gr.Checkbox(
                    label="He leído y acepto el aviso de privacidad (para crear cuenta)"
                )
                with gr.Row():
                    boton_entrar = gr.Button("Entrar", variant="primary")
                    boton_registrar = gr.Button("Crear cuenta")
                    boton_salir = gr.Button("Cerrar sesión")
                with gr.Accordion("Aviso de privacidad", open=False):
                    gr.Markdown(cuenta.PRIVACIDAD)
                with gr.Accordion("Borrar mi cuenta", open=False):
                    confirmar = gr.Checkbox(
                        label="Entiendo que se borran todos mis datos y no se puede deshacer"
                    )
                    boton_borrar = gr.Button("Borrar mi cuenta", variant="stop")

            gr.HTML(estilo.seccion("Mi evolución"))
            mis_objetivos = gr.Dropdown(label="Mi objetivo", choices=[], interactive=True)
            texto_progreso = gr.Markdown("Inicia sesión para ver tu progreso.")
            plot_progreso = gr.Plot(show_label=False)

            gr.HTML(estilo.seccion("Registrar avance de hoy (cada 4 a 6 semanas)"))
            with gr.Row():
                avance_ftp = gr.Number(label="FTP actual (W)", value=None)
                avance_peso = gr.Number(label="Peso actual (kg)", value=None)
                avance_horas = gr.Number(label="Horas por semana (opcional)", value=None)
            boton_avance = gr.Button("Guardar avance", variant="primary")

            with gr.Accordion("Comunidad Titanes", open=False) as ver_comunidad:
                texto_comunidad = gr.Markdown()
                with gr.Row():
                    tabla_objetivos = gr.Dataframe(label="Objetivos más populares",
                                                   interactive=False)
                    tabla_niveles = gr.Dataframe(label="Distribución de niveles",
                                                 interactive=False)

        with gr.Tab("Club", id="club") as tab_club:
            mi_club = gr.Markdown("Inicia sesión en **Progreso** para usar el club.")

            with gr.Accordion("👟 Sesiones de mi entrenador", open=False) as ver_asignadas_mias:
                texto_mis_sesiones = gr.Markdown()
                archivo_mis_sesiones = gr.File(label="Archivos para Zwift y Garmin")

            with gr.Accordion("📥 Importar de Strava o Garmin", open=False):
                gr.Markdown(
                    "Descarga tus entrenamientos y súbelos aquí (**.fit, .tcx o .gpx**):\n"
                    "- **Strava** (en la web): abre la actividad → **⋯** → **Exportar original**.\n"
                    "- **Garmin Connect** (en la web): abre la actividad → engrane ⚙️ → "
                    "**Exportar archivo**."
                )
                archivos_importar = gr.File(label="Tus archivos", file_count="multiple",
                                            file_types=[".fit", ".tcx", ".gpx", ".gz"])
                boton_importar = gr.Button("Importar", variant="primary")
                texto_importar = gr.Markdown()
                tabla_importar = gr.Dataframe(interactive=False)

            with gr.Accordion("✅ Registrar entrenamiento a mano", open=True):
                with gr.Row():
                    act_tipo = gr.Dropdown(club.TIPOS_SESION, value="Rodaje suave",
                                           label="¿Qué hiciste?")
                    act_fecha = gr.Textbox(label="Fecha", placeholder="Vacío = hoy")
                with gr.Row():
                    act_minutos = gr.Number(label="Duración (minutos)", value=60)
                    act_km = gr.Number(label="Kilómetros", value=0)
                act_esfuerzo = gr.Slider(1, 10, value=5, step=1, label="¿Cómo te sentiste?",
                                         info="1 = muy fácil · 10 = agotado")
                boton_actividad = gr.Button("Hecho", variant="primary")

            with gr.Accordion("🏁 Mis competencias", open=False) as ver_carreras:
                texto_carreras = gr.Markdown()
                with gr.Row():
                    comp_nombre = gr.Textbox(label="Nombre")
                    comp_fecha = gr.Textbox(label="Fecha", placeholder="2027-03-15")
                with gr.Row():
                    comp_km = gr.Number(label="Distancia (km)", value=0)
                    comp_resultado = gr.Textbox(label="Resultado (cuando termine)",
                                                placeholder="3.º de mi categoría, 2 h 45")
                boton_carrera = gr.Button("Guardar competencia")
                tabla_carreras = gr.Dataframe(interactive=False)

            with gr.Accordion("🏆 Clasificación Titanes", open=False) as ver_tabla:
                orden = gr.Radio(list(club.ORDENES), value="Racha", label="Ordenar por")
                texto_ranking = gr.Markdown()
                tabla_clasificacion = gr.Dataframe(interactive=False)
                gr.HTML(estilo.seccion("Mi participación"))
                apodo = gr.Textbox(label="Apodo", max_length=20)
                en_ranking = gr.Checkbox(label="Aparecer en la clasificación")
                comparte = gr.Checkbox(
                    label="Compartir mi actividad con los entrenadores de Titanes"
                )
                boton_preferencias = gr.Button("Guardar preferencias")
                estado_preferencias = gr.Markdown()
                boton_accesos = gr.Button("Ver quién consultó mis datos")
                texto_accesos = gr.Markdown()

            with gr.Accordion("📋 Panel del equipo (entrenadores)", open=False) as ver_entrenador:
                texto_panel = gr.Markdown()
                tabla_panel = gr.Dataframe(interactive=False)
                enlace_resumen = gr.Markdown()
                gr.HTML(estilo.seccion("Asignar o cambiar una sesión"))
                with gr.Row():
                    atleta = gr.Dropdown(label="Atleta", choices=[], interactive=True)
                    asig_fecha = gr.Textbox(label="Fecha", placeholder="Vacío = mañana")
                    asig_tipo = gr.Dropdown(equipo.TIPOS, value="Sweet spot", label="Sesión")
                with gr.Row():
                    asig_escalon = gr.Slider(1, 6, value=3, step=1,
                                             label="Dificultad (para intervalos)")
                    asig_minutos = gr.Number(label="Minutos (para rodajes)", value=90)
                asig_notas = gr.Textbox(label="Nota para el atleta", max_length=500)
                with gr.Row():
                    boton_asignar = gr.Button("Asignar sesión", variant="primary")
                    boton_quitar = gr.Button("Quitar la de esa fecha")
                texto_asignar = gr.Markdown()
                tabla_asignadas = gr.Dataframe(label="Próximas sesiones de este atleta",
                                               interactive=False, wrap=True)
                gr.HTML(estilo.seccion("Gemelo del atleta seleccionado"))
                gr.Markdown("Simula cómo respondería con los 4 planes de ejemplo. Usa solo sus "
                            "entrenamientos y pruebas de FTP (nunca sus chequeos de salud) y "
                            "**queda registrado: el atleta ve que lo consultaste**.")
                with gr.Row():
                    ent_semanas = gr.Slider(4, 16, value=8, step=1, label="Semanas a simular")
                    boton_ent_gemelo = gr.Button("Ver gemelo del atleta", variant="primary")
                ent_texto = gr.Markdown()
                ent_plot = gr.Plot(show_label=False)
                ent_tabla = gr.Dataframe(interactive=False, wrap=True)

        with gr.Tab("Gemelo", id="gemelo") as tab_gemelo:
            gr.Markdown(
                "## Tu gemelo digital · beta\n"
                "Una copia simulada de ti: prueba en ella el entrenamiento antes de hacerlo."
            )
            gr.HTML(estilo.seccion("1. Elige tu gemelo"))
            tipo_gemelo = gr.Radio(list(gemelo.TIPOS), value="Equilibrado", label="Tipo de gemelo")
            texto_tipo = gr.Markdown(gemelo_vista.describir("Equilibrado"))
            with gr.Accordion("Ver las versiones (10.000 atletas simulados)", open=False):
                gr.Dataframe(gemelo_vista.tabla_versiones(), interactive=False)
                gr.Markdown("Todos entrenaron el mismo plan de 12 semanas; cada tipo respondió distinto.")

            gr.HTML(estilo.seccion("2. ¿Cómo amaneciste?"))
            gr.Markdown("Los datos de tu reloj son opcionales. Deja en 0 lo que no tengas.")
            with gr.Row():
                chq_hrv = gr.Number(label="Variabilidad cardiaca, HRV (ms)", value=0)
                chq_pulso = gr.Number(label="Pulso en reposo (lpm)", value=0)
                chq_sueno = gr.Number(label="Horas de sueño", value=7.5)
                chq_glucosa = gr.Number(label="Glucosa en ayunas (mg/dL)", value=0)
            chq_sensacion = gr.Slider(1, 10, value=7, step=1, label="¿Cómo te sientes?",
                                      info="1 = agotado · 10 = excelente")

            gr.HTML(estilo.seccion("3. Pon a tu gemelo a entrenar"))
            chq_sesion = gr.Dropdown(list(gemelo.SESIONES_HOY), value="VO2max",
                                     label="¿Qué toca hoy en tu plan?")
            chq_guardar = gr.Checkbox(
                value=False,
                label="Guardar mi chequeo de hoy para que el gemelo aprenda de mí (datos de salud)",
            )
            boton_gemelo = gr.Button("Consultar a mi gemelo", variant="primary", size="lg")
            texto_gemelo = gr.Markdown()
            tabla_gemelo = gr.Dataframe(interactive=False, wrap=True)
            plot_gemelo = gr.Plot(show_label=False)
            gr.Markdown(
                "**Cómo leerla:** cada línea es una decisión para hoy. Mientras más **arriba**, "
                "más descansado estarás ese día; por debajo de la línea punteada, vas cansado. "
                "Donde las líneas se juntan, ya no se nota lo que hiciste hoy."
            )
            texto_aprendizaje = gr.Markdown()
            gr.Markdown("*Estimación orientativa. No diagnostica sobreentrenamiento ni sustituye "
                        "a un médico.*")

            with gr.Accordion("🔥 Laboratorio extremo: rompe a tu gemelo", open=False):
                gr.Markdown("Ponlo a hacer locuras y mira qué le pasa. "
                            "**Es una simulación: no lo intentes tú.**")
                reto = gr.Dropdown(list(gemelo.RETOS), value="Gran Vuelta: 21 etapas",
                                   label="Elige un reto")
                gr.Markdown("O inventa el tuyo:")
                with gr.Row():
                    reto_horas = gr.Slider(0.5, 16, value=4.5, step=0.5, label="Horas por día")
                    reto_esfuerzo = gr.Slider(1, 10, value=7, step=1, label="Intensidad (1-10)")
                    reto_dias = gr.Slider(1, 60, value=21, step=1, label="Días seguidos")
                boton_extremo = gr.Button("Poner a prueba a mi gemelo", variant="stop")
                texto_extremo = gr.Markdown()
                plot_extremo = gr.Plot(show_label=False)
                gr.Markdown(
                    "**Cómo leerla:** la zona rosa es el reto. La **naranja** es la fatiga, la "
                    "**azul** la forma que ganas y la **verde** lo que de verdad podrías rendir. "
                    "Si la verde cae por debajo de donde empezó, el reto te costó más de lo que te dio."
                )
                tabla_extremo = gr.Dataframe(label="¿Cómo le iría a cada tipo?",
                                             interactive=False, wrap=True)

            with gr.Accordion("🧪 Digital Twin Lab: compara planes de entrenamiento", open=False):
                gr.Markdown(
                    "Crea hasta cuatro planes hipotéticos y mira cómo respondería tu gemelo. "
                    "**Todos parten de tu mismo estado de hoy** y **no cambian tu plan real**. "
                    "El FTP se estima con un modelo de un solo parámetro (tu respuesta al "
                    "entrenamiento) que aprende de las pruebas de FTP que registras en "
                    "**Progreso**. La intensidad se mide con IF (0,65 = suave, 0,75 = moderada, "
                    "0,85 = dura).")
                lab_tabla = gr.Dataframe(
                    laboratorio.plantilla(8), headers=laboratorio.COLUMNAS,
                    datatype=["str", "number", "number", "number"], interactive=True,
                    row_count=(4, "fixed"), col_count=(4, "fixed"), label="Tus planes (editables)")
                with gr.Row():
                    lab_semanas = gr.Slider(4, 16, value=8, step=1, label="Semanas a simular")
                    boton_lab = gr.Button("Simular y comparar", variant="primary")
                lab_texto = gr.Markdown()
                lab_plot_ftp = gr.Plot(show_label=False)
                lab_comparacion = gr.Dataframe(interactive=False, wrap=True,
                                               label="Comparación (mismo punto de partida)")
                lab_plot_forma = gr.Plot(show_label=False)
                lab_fiabilidad = gr.Markdown()
                with gr.Accordion("¿Por qué el gemelo predice esto?", open=False):
                    lab_por_que = gr.Markdown()
                lab_resultado = gr.State(None)
                gr.Markdown("### Historial de simulaciones")
                with gr.Row():
                    lab_nombre = gr.Textbox(label="Nombre para guardar", scale=2)
                    boton_lab_guardar = gr.Button("Guardar esta simulación")
                with gr.Row():
                    lab_guardadas = gr.Dropdown([], label="Simulaciones guardadas", scale=2)
                    boton_lab_abrir = gr.Button("Abrir / duplicar")
                    boton_lab_borrar = gr.Button("Borrar", variant="stop")
                gr.Markdown(
                    "*Estimación orientativa basada en un modelo con supuestos propios "
                    "(carga → fitness → FTP). No es un diagnóstico ni sustituye a un entrenador "
                    "o profesional de la salud. Las simulaciones guardadas solo las ves tú.*")

    with gr.Accordion("Cómo funciona", open=False):
        gr.Markdown(
            "Se simulan 10.000 ciclistas (Monte Carlo) y se entrena una regresión "
            "logística sobre ellos. En datos simulados no usados para entrenar: "
            f"AUC {METRICAS['auc']:.2f}, exactitud {METRICAS['accuracy']:.0%}. "
            "La temporada usa un modelo CTL/ATL simplificado, y el efecto del plan "
            "sobre la probabilidad es una regla orientativa.\n\n"
            "**El plan de entrenamiento** se inspira en sesiones publicadas de Tadej "
            "Pogačar y su entrenador Javier Sola, y en los principios de Allen y Coggan, "
            "Friel, Seiler y Rønnestad. No es el plan de ningún equipo profesional ni "
            "está avalado por ellos. La progresión semanal se elige simulando 24 "
            "combinaciones de carga y descanso.\n\n"
            "**Los datos son sintéticos:** los resultados son orientativos y no "
            "sustituyen a un entrenador ni a un profesional de la salud. Consulta a un "
            "médico antes de empezar un plan intenso."
        )
    gr.HTML(estilo.pie())

    # Mismo orden que recordar.CAMPOS
    campos_perfil = [edad, peso, estatura, ftp, horas, nivel, experiencia, objetivo, semanas,
                     fecha_carrera, fecha_intermedia, tipo, dias, optimizar, aumento, bloque,
                     p5s, p1m, p5m, sexo, perfil_elegido]

    analisis_listo = boton.click(
        analizar,
        inputs=[edad, peso, estatura, ftp, horas, nivel, experiencia, objetivo, semanas,
                aumento, bloque, dias, tipo, optimizar,
                p5s, p1m, p5m, sexo, perfil_elegido, fecha_carrera, fecha_intermedia],
        outputs=[resumen, recomendaciones, texto_plan, calendario, descarga,
                 diagnostico, plot_pronostico, tabla_esc, nota_peso, plot_objetivos,
                 plot_carga, plot_preparacion, tabla_temp, texto_alertas, pestanas,
                 ultimo_analisis, estado_guardar, resumen_competencia, explica_pronostico,
                 explica_objetivos, explica_carga, explica_preparacion],
    )

    ver = partial(cuenta.ver_progreso, MODELO)
    salida_progreso = [texto_progreso, plot_progreso]

    # El perfil se guarda solo cada vez que se analiza con la sesión iniciada
    analisis_listo.success(recordar.guardar_perfil, inputs=[sesion, *campos_perfil])

    boton_entrar.click(
        cuenta.entrar, inputs=[correo, clave],
        outputs=[sesion, estado_cuenta, mis_objetivos, clave],
    ).success(
        recordar.recordar_sesion, inputs=[sesion], outputs=[sesion_navegador]
    ).then(recordar.cargar_perfil, inputs=[sesion], outputs=campos_perfil)
    boton_registrar.click(
        cuenta.registrar, inputs=[correo, clave, acepta],
        outputs=[sesion, estado_cuenta, clave],
    ).success(
        recordar.recordar_sesion, inputs=[sesion], outputs=[sesion_navegador]
    ).then(recordar.guardar_perfil, inputs=[sesion, *campos_perfil])
    cierre = [sesion, estado_cuenta, mis_objetivos, texto_progreso, plot_progreso]
    boton_salir.click(cuenta.salir, inputs=[sesion], outputs=cierre).success(
        lambda: "", outputs=[sesion_navegador])
    boton_borrar.click(cuenta.borrar, inputs=[sesion, confirmar], outputs=cierre).success(
        lambda: "", outputs=[sesion_navegador])

    # Al abrir la app, recupera la sesión y el perfil guardados
    demo.load(
        recordar.restaurar, inputs=[sesion_navegador],
        outputs=[sesion, estado_cuenta, mis_objetivos, sesion_navegador],
    ).then(recordar.cargar_perfil, inputs=[sesion], outputs=campos_perfil)
    gr.Timer(60).tick(recordar.sincronizar, inputs=[sesion, sesion_navegador],
                      outputs=[sesion_navegador], show_progress="hidden")

    boton_guardar.click(
        cuenta.guardar_objetivo, inputs=[sesion, ultimo_analisis, investigacion],
        outputs=[estado_guardar, mis_objetivos],
    )
    tab_progreso.select(ver, inputs=[sesion, mis_objetivos], outputs=salida_progreso)
    mis_objetivos.change(ver, inputs=[sesion, mis_objetivos], outputs=salida_progreso)
    boton_avance.click(
        partial(cuenta.registrar_avance, MODELO),
        inputs=[sesion, mis_objetivos, avance_ftp, avance_peso, avance_horas],
        outputs=salida_progreso,
    )
    # Club
    tab_club.select(club.mi_resumen, inputs=[sesion], outputs=[mi_club])
    tab_club.select(club.mis_preferencias, inputs=[sesion],
                    outputs=[apodo, en_ranking, comparte])
    boton_actividad.click(
        club.registrar_actividad,
        inputs=[sesion, act_fecha, act_tipo, act_minutos, act_km, act_esfuerzo],
        outputs=[mi_club],
    )
    salida_carreras = [texto_carreras, tabla_carreras, fecha_carrera]
    ver_carreras.expand(club.lista_competencias, inputs=[sesion], outputs=salida_carreras)
    boton_carrera.click(
        club.guardar_competencia,
        inputs=[sesion, comp_nombre, comp_fecha, comp_km, comp_resultado],
        outputs=salida_carreras,
    )
    salida_ranking = [texto_ranking, tabla_clasificacion]
    ver_tabla.expand(club.ver_ranking, inputs=[sesion, orden], outputs=salida_ranking)
    orden.change(club.ver_ranking, inputs=[sesion, orden], outputs=salida_ranking)
    boton_preferencias.click(
        club.guardar_preferencias, inputs=[sesion, apodo, en_ranking, comparte],
        outputs=[estado_preferencias],
    ).success(club.ver_ranking, inputs=[sesion, orden], outputs=salida_ranking)
    ver_entrenador.expand(equipo.ver_equipo, inputs=[sesion],
                          outputs=[texto_panel, tabla_panel, enlace_resumen, atleta])
    atleta.change(equipo.ver_asignadas, inputs=[sesion, atleta], outputs=[tabla_asignadas])
    boton_asignar.click(
        equipo.asignar,
        inputs=[sesion, atleta, asig_fecha, asig_tipo, asig_escalon, asig_minutos, asig_notas],
        outputs=[texto_asignar, tabla_asignadas],
    )
    boton_quitar.click(equipo.quitar, inputs=[sesion, atleta, asig_fecha],
                       outputs=[texto_asignar, tabla_asignadas])
    ver_asignadas_mias.expand(equipo.mis_sesiones, inputs=[sesion, ftp],
                              outputs=[texto_mis_sesiones, archivo_mis_sesiones])

    # Importar y exportar
    boton_importar.click(importar.importar, inputs=[sesion, archivos_importar, ftp],
                         outputs=[texto_importar, tabla_importar]
                         ).success(club.mi_resumen, inputs=[sesion], outputs=[mi_club])
    boton_exportar.click(
        partial(exportar.exportar_semana, dias=plan.DIAS),
        inputs=[ultimo_analisis, semana_exportar], outputs=[archivo_exportado],
    )

    # Gemelo digital
    tab_gemelo.select(gemelo_vista.sugerir, inputs=[edad, nivel],
                      outputs=[tipo_gemelo, texto_tipo])
    tipo_gemelo.input(gemelo_vista.describir, inputs=[tipo_gemelo], outputs=[texto_tipo])
    boton_gemelo.click(
        gemelo_vista.consultar,
        inputs=[sesion, tipo_gemelo, horas, chq_hrv, chq_pulso, chq_sueno, chq_sensacion,
                chq_glucosa, chq_sesion, chq_guardar],
        outputs=[texto_gemelo, tabla_gemelo, plot_gemelo, texto_aprendizaje],
    )

    reto.input(gemelo_vista.cargar_reto, inputs=[reto],
               outputs=[reto_horas, reto_esfuerzo, reto_dias])
    boton_extremo.click(
        gemelo_vista.extremo,
        inputs=[sesion, tipo_gemelo, horas, reto_horas, reto_esfuerzo, reto_dias],
        outputs=[texto_extremo, plot_extremo, tabla_extremo],
    )

    boton_ent_gemelo.click(laboratorio.ver_atleta, inputs=[sesion, atleta, ent_semanas],
                           outputs=[ent_texto, ent_plot, ent_tabla])
    boton_accesos.click(laboratorio.mis_accesos, inputs=[sesion], outputs=[texto_accesos])
    # Digital Twin Lab
    tab_gemelo.select(laboratorio.listar, inputs=[sesion], outputs=[lab_guardadas])
    boton_lab.click(
        laboratorio.simular,
        inputs=[sesion, tipo_gemelo, horas, ftp, peso, lab_semanas, fecha_carrera, lab_tabla],
        outputs=[lab_texto, lab_plot_ftp, lab_plot_forma, lab_comparacion, lab_fiabilidad,
                 lab_por_que, lab_resultado],
    )
    boton_lab_guardar.click(laboratorio.guardar, inputs=[sesion, lab_nombre, lab_resultado],
                            outputs=[lab_guardadas])
    boton_lab_abrir.click(laboratorio.abrir, inputs=[sesion, lab_guardadas],
                          outputs=[lab_tabla, lab_semanas, lab_nombre])
    boton_lab_borrar.click(laboratorio.borrar, inputs=[sesion, lab_guardadas],
                           outputs=[lab_guardadas])

    ver_comunidad.expand(
        cuenta.comunidad, inputs=[sesion],
        outputs=[texto_comunidad, tabla_objetivos, tabla_niveles],
    )

APARIENCIA = dict(theme=estilo.tema, css=estilo.CSS, js=estilo.FORZAR_CLARO)

if __name__ == "__main__":
    # Render indica el puerto en la variable PORT; en local se usa el de Gradio
    puerto = os.environ.get("PORT")
    if puerto:
        demo.launch(server_name="0.0.0.0", server_port=int(puerto), **APARIENCIA)
    else:
        demo.launch(**APARIENCIA)



