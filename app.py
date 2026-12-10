"""Cycling Performance Forecast Pro: interfaz Gradio."""
import os
from functools import partial

import gradio as gr
import pandas as pd

import cuenta
import graficas
import modelo as m
import plan
import temporada as t
from modelo import pct

MODELO, METRICAS = m.entrenar(m.simular_poblacion())
ICONO_RIESGO = {"Bajo": "🟢", "Medio": "🟡", "Alto": "🔴"}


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


def analizar(edad, peso, estatura, ftp, horas, nivel, experiencia, objetivo, semanas,
             aumento, bloque):
    a = dict(edad=edad, peso=peso, estatura=estatura, ftp=ftp, horas=horas,
             experiencia=experiencia, objetivo=objetivo, semanas=int(semanas),
             nivel=nivel.lower())
    _validar(a)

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
        accion = "Ya alcanzaste este objetivo. Fija una meta más alta."
    elif mejor is None:
        accion = "Ningún cambio aislado ayuda mucho: amplía el plazo o baja la meta."
    else:
        despues = "objetivo alcanzado" if mejor["probabilidad"] >= 1 else pct(mejor["probabilidad"])
        accion = f"**{mejor['escenario']}** ({pct(d['probabilidad'])} → {despues})"
    realista = f"{d['realista']:.2f} W/kg" if d["realista"] else "mantener tu nivel actual"
    resumen = f"""## Probabilidad de éxito: {pct(d['probabilidad'])}
Llegar a **{objetivo:.1f} W/kg** ({d['ftp_objetivo']:.0f} W) en {a['semanas']} semanas · Dificultad: **{d['dificultad']}**

| | |
|---|---|
| 💪 **Mejor acción** | {accion} |
| 🎯 **Meta realista** | {realista} |
| 📅 **Cuándo competir** | Semanas {info['ventana'][0]} a {info['ventana'][1]} |
| {ICONO_RIESGO[nivel_riesgo]} **Riesgo de sobrecarga** | {nivel_riesgo}. {interpretacion} |
"""
    if a["factor_plan"] < 0.95:
        resumen += ("\n⚠️ **Tu plan actual reduce la probabilidad:** aprovecha el "
                    f"{a['factor_plan']:.0%} de lo que lograría un plan equilibrado.\n")

    # Plan semanal
    tabla_plan = plan.crear_plan(temp, ftp)
    primera = tabla_plan.iloc[0]
    texto_plan = (f"**Tu primera semana ({primera['Horas']:g} h):** {primera['Intervalos']} · "
                  f"Salida larga: {primera['Salida larga']} · "
                  f"Rodajes suaves: {primera['Rodajes suaves']}")
    archivo = plan.exportar_csv(tabla_plan)

    # Detalle
    diagnostico = f"""| Indicador | Valor |
|---|---|
| W/kg actual | {d['wkg']:.2f} |
| FTP objetivo | {d['ftp_objetivo']:.0f} W |
| Watts necesarios | {d['watts_faltantes']:.0f} W |
| Mejora requerida | {d['mejora_pct']:.1f} % |
"""
    pronostico = graficas.pronostico(m.pronostico_ftp(a), d["ftp_objetivo"])
    tabla_esc = pd.DataFrame({
        "Escenario": esc["escenario"],
        "Probabilidad": esc["probabilidad"].map(pct),
        "Diferencia": (esc["diferencia"] * 100).map(lambda x: f"{x:+.0f} puntos"),
    })
    nota_peso = "Los escenarios de peso suponen que mantienes tu FTP."
    if len(esc) < len(m.ESCENARIOS):
        nota_peso += (" Se ocultan los que no son recomendables por tu edad o porque "
                      f"dejarían tu índice de masa corporal por debajo de {m.IMC_MINIMO}.")
    comparador = graficas.objetivos(m.comparar_objetivos(MODELO, a))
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
        texto_plan, tabla_plan, archivo,
        diagnostico, pronostico, tabla_esc, nota_peso, comparador,
        graficas.carga(temp, info), graficas.preparacion(temp, info), tabla_temp,
        texto_alertas,
        gr.Tabs(selected="resumen"),
        {**a, "probabilidad": d["probabilidad"]},  # por si el usuario quiere guardarlo
        "",
    )


with gr.Blocks(title="Cycling Performance Forecast Pro") as demo:
    gr.Markdown(
        "# 🚴 Cycling Performance Forecast Pro\n"
        "Descubre si puedes lograr tu objetivo y qué entrenar cada semana."
    )

    sesion = gr.State(None)           # una sesión por visitante
    ultimo_analisis = gr.State(None)

    with gr.Tabs() as pestanas:
        with gr.Tab("1. Tu perfil", id="perfil"):
            with gr.Row():
                with gr.Column():
                    edad = gr.Number(label="Edad", value=30)
                    peso = gr.Number(label="Peso (kg)", value=70)
                    estatura = gr.Number(label="Estatura (cm)", value=175)
                    ftp = gr.Number(label="FTP actual (W)", value=240)
                    horas = gr.Number(label="Horas disponibles por semana", value=8)
                with gr.Column():
                    nivel = gr.Radio(["Principiante", "Intermedio", "Avanzado"],
                                     value="Intermedio", label="Nivel")
                    experiencia = gr.Number(label="Años entrenando", value=3)
                    objetivo = gr.Slider(2.5, 6.0, value=4.0, step=0.1, label="Objetivo (W/kg)")
                    semanas = gr.Radio(m.HORIZONTES, value=24, label="Plazo (semanas)")
            with gr.Accordion("Ajustes del plan de entrenamiento", open=False):
                aumento = gr.Slider(0, 30, value=6, step=1,
                                    label="Aumento semanal de carga (%)")
                bloque = gr.Slider(0, 8, value=3, step=1,
                                   label="Semanas de carga antes de descansar (0 = sin descargas)")
            boton = gr.Button("Analizar", variant="primary")

        with gr.Tab("2. Resumen", id="resumen"):
            resumen = gr.Markdown("Completa tu perfil y pulsa **Analizar**.")
            recomendaciones = gr.Markdown()
            gr.Markdown("### Sigue tu progreso\nGuarda este objetivo (necesitas una cuenta).")
            investigacion = gr.Checkbox(
                value=False,
                label="Opcional: permito usar mis datos, sin mi correo, para mejorar las predicciones",
            )
            boton_guardar = gr.Button("Guardar mi objetivo")
            estado_guardar = gr.Markdown()

        with gr.Tab("3. Plan semanal", id="plan"):
            texto_plan = gr.Markdown("Completa tu perfil y pulsa **Analizar**.")
            descarga = gr.File(label="Descargar plan (se abre en Excel)")
            tabla_plan = gr.Dataframe(interactive=False, wrap=True)

        with gr.Tab("4. Detalle", id="detalle"):
            with gr.Accordion("Diagnóstico y pronóstico de FTP", open=True):
                diagnostico = gr.Markdown()
                plot_pronostico = gr.Plot(show_label=False)
            with gr.Accordion("Escenarios y comparador de objetivos", open=False):
                tabla_esc = gr.Dataframe(interactive=False)
                nota_peso = gr.Markdown()
                plot_objetivos = gr.Plot(show_label=False)
            with gr.Accordion("Evolución semanal", open=False):
                plot_carga = gr.Plot(show_label=False)
                plot_preparacion = gr.Plot(show_label=False)
                tabla_temp = gr.Dataframe(interactive=False)
            with gr.Accordion("Alertas", open=False):
                texto_alertas = gr.Markdown()

        with gr.Tab("5. Mi progreso", id="progreso") as tab_progreso:
            mis_objetivos = gr.Dropdown(label="Mi objetivo", choices=[], interactive=True)
            texto_progreso = gr.Markdown("Inicia sesión en **Mi cuenta** para ver tu progreso.")
            plot_progreso = gr.Plot(show_label=False)
            gr.Markdown("### Registrar avance de hoy\nHazlo cada 4 a 6 semanas.")
            with gr.Row():
                avance_ftp = gr.Number(label="FTP actual (W)", value=None)
                avance_peso = gr.Number(label="Peso actual (kg)", value=None)
                avance_horas = gr.Number(label="Horas por semana que has entrenado (opcional)",
                                         value=None)
            boton_avance = gr.Button("Guardar avance", variant="primary")

        with gr.Tab("Mi cuenta", id="cuenta"):
            estado_cuenta = gr.Markdown("No has iniciado sesión.")
            correo = gr.Textbox(label="Correo", type="email")
            clave = gr.Textbox(label="Contraseña (mínimo 8 caracteres)", type="password")
            with gr.Accordion("Aviso de privacidad", open=False):
                gr.Markdown(cuenta.PRIVACIDAD)
            acepta = gr.Checkbox(label="He leído y acepto el aviso de privacidad (para crear cuenta)")
            with gr.Row():
                boton_entrar = gr.Button("Entrar", variant="primary")
                boton_registrar = gr.Button("Crear cuenta")
                boton_salir = gr.Button("Cerrar sesión")
            with gr.Accordion("Borrar mi cuenta", open=False):
                confirmar = gr.Checkbox(label="Entiendo que se borran todos mis datos y no se puede deshacer")
                boton_borrar = gr.Button("Borrar mi cuenta", variant="stop")

        with gr.Tab("Comunidad", id="comunidad") as tab_comunidad:
            texto_comunidad = gr.Markdown()
            with gr.Row():
                tabla_objetivos = gr.Dataframe(label="Objetivos más populares", interactive=False)
                tabla_niveles = gr.Dataframe(label="Distribución de niveles", interactive=False)

    with gr.Accordion("Cómo funciona", open=False):
        gr.Markdown(
            "Se simulan 10.000 ciclistas (Monte Carlo) y se entrena una regresión "
            "logística sobre ellos. En datos simulados no usados para entrenar: "
            f"AUC {METRICAS['auc']:.2f}, exactitud {METRICAS['accuracy']:.0%}. "
            "La temporada usa un modelo CTL/ATL simplificado, y el efecto del plan "
            "sobre la probabilidad es una regla orientativa.\n\n"
            "**Los datos son sintéticos:** los resultados son orientativos y no "
            "sustituyen a un entrenador ni a un profesional de la salud."
        )

    boton.click(
        analizar,
        inputs=[edad, peso, estatura, ftp, horas, nivel, experiencia, objetivo, semanas,
                aumento, bloque],
        outputs=[resumen, recomendaciones, texto_plan, tabla_plan, descarga,
                 diagnostico, plot_pronostico, tabla_esc, nota_peso, plot_objetivos,
                 plot_carga, plot_preparacion, tabla_temp, texto_alertas, pestanas,
                 ultimo_analisis, estado_guardar],
    )

    ver = partial(cuenta.ver_progreso, MODELO)
    salida_progreso = [texto_progreso, plot_progreso]

    boton_entrar.click(
        cuenta.entrar, inputs=[correo, clave],
        outputs=[sesion, estado_cuenta, mis_objetivos, clave],
    )
    boton_registrar.click(
        cuenta.registrar, inputs=[correo, clave, acepta],
        outputs=[sesion, estado_cuenta, clave],
    )
    cierre = [sesion, estado_cuenta, mis_objetivos, texto_progreso, plot_progreso]
    boton_salir.click(cuenta.salir, outputs=cierre)
    boton_borrar.click(cuenta.borrar, inputs=[sesion, confirmar], outputs=cierre)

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
    tab_comunidad.select(
        cuenta.comunidad, inputs=[sesion],
        outputs=[texto_comunidad, tabla_objetivos, tabla_niveles],
    )

if __name__ == "__main__":
    # Render indica el puerto en la variable PORT; en local se usa el de Gradio
    puerto = os.environ.get("PORT")
    if puerto:
        demo.launch(server_name="0.0.0.0", server_port=int(puerto))
    else:
        demo.launch()
