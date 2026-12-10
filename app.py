"""Cycling Performance Forecast Pro: interfaz Gradio (módulo 9)."""
import os

import gradio as gr
import pandas as pd

import datos
import graficas
import modelo as m
import temporada as t
from modelo import pct

MODELO, METRICAS = m.entrenar(m.simular_poblacion())
ICONO_RIESGO = {"Bajo": "🟢", "Medio": "🟡", "Alto": "🔴"}


def _validar(a):
    limites = {
        "edad": ("La edad", 16, 80),
        "peso": ("El peso (kg)", 40, 150),
        "ftp": ("El FTP (W)", 80, 500),
        "horas": ("Las horas por semana", 1, 30),
        "experiencia": ("Los años de experiencia", 0, 60),
    }
    for clave, (nombre, minimo, maximo) in limites.items():
        if a[clave] is None or not minimo <= a[clave] <= maximo:
            raise gr.Error(f"{nombre} debe estar entre {minimo} y {maximo}.")
    if a["experiencia"] > a["edad"]:
        raise gr.Error("Los años de experiencia no pueden superar la edad.")


def analizar(edad, peso, ftp, horas, nivel, experiencia, objetivo, semanas,
             aumento, bloque, guardar):
    a = dict(edad=edad, peso=peso, ftp=ftp, horas=horas, experiencia=experiencia,
             objetivo=objetivo, semanas=int(semanas), nivel=nivel.lower())
    _validar(a)

    # Diagnóstico
    d = m.diagnostico(MODELO, a)
    realista = f"{d['realista']:.2f} W/kg" if d["realista"] else "Mantener tu nivel actual"
    diagnostico = f"""## Probabilidad: {pct(d['probabilidad'])}
**Objetivo:** {objetivo:.1f} W/kg en {a['semanas']} semanas · **Dificultad:** {d['dificultad']}

| Indicador | Valor |
|---|---|
| W/kg actual | {d['wkg']:.2f} |
| FTP objetivo | {d['ftp_objetivo']:.0f} W |
| Watts necesarios | {d['watts_faltantes']:.0f} W |
| Mejora requerida | {d['mejora_pct']:.1f} % |
| Objetivo realista recomendado | {realista} |
"""
    pronostico = graficas.pronostico(m.pronostico_ftp(a), d["ftp_objetivo"])

    # Escenarios y comparador
    esc = m.escenarios(MODELO, a)
    mejor = m.mejor_accion(esc)
    if d["probabilidad"] >= 1:
        texto_mejor = "### Ya alcanzaste este objetivo"
    elif mejor is None:
        texto_mejor = "### Ningún escenario cambia mucho la probabilidad"
    else:
        texto_mejor = (f"### Mejor acción: {mejor['escenario']}\n"
                       f"Probabilidad: {pct(d['probabilidad'])} → **{pct(mejor['probabilidad'])}**")
    tabla_esc = pd.DataFrame({
        "Escenario": esc["escenario"],
        "Probabilidad": esc["probabilidad"].map(pct),
        "Diferencia": (esc["diferencia"] * 100).map(lambda x: f"{x:+.0f} puntos"),
    })
    comparador = graficas.objetivos(m.comparar_objetivos(MODELO, a))

    # Temporada
    temp = t.simular_temporada(horas, a["semanas"], aumento, int(bloque))
    info = t.picos(temp)
    fatigadas = ", ".join(t.tramos(info["fatigadas"])) or "ninguno"
    optimas = ", ".join(t.tramos(info["optimas"])) or "ninguna"
    texto_picos = f"""🟢 **Semana pico:** {info['pico']} · **Ventana ideal para competir:** {info['ventana'][0]}-{info['ventana'][1]}

🟡 **Semanas óptimas para competir:** {optimas}

🔴 **Periodos de fatiga elevada:** {fatigadas}
"""
    tabla_temp = pd.DataFrame({
        "Semana": temp["semana"],
        "Fase": temp["fase"],
        "Horas": temp["horas"].round(1),
        "Fitness": temp["fitness"].round(0),
        "Fatiga": temp["fatiga"].round(0),
        "Preparación": temp["preparacion"].round(0),
        "Riesgo": temp["riesgo"].map(lambda r: f"{ICONO_RIESGO[r]} {r}"),
    })

    # Alertas y recomendaciones
    nivel_riesgo, interpretacion, detalle = t.alertas(temp)
    texto_alertas = (f"## {ICONO_RIESGO[nivel_riesgo]} Nivel de riesgo: {nivel_riesgo}\n"
                     f"{interpretacion}\n\n")
    if detalle:
        texto_alertas += "| Alerta | Semanas |\n|---|---|\n"
        texto_alertas += "".join(f"| {k} | {v} |\n" for k, v in detalle.items())
    texto_alertas += ("\n*Es una estimación de fatiga y sobrecarga a partir del plan. "
                      "No predice lesiones.*")
    recs = "## Recomendaciones\n\n" + "\n".join(
        f"- {r}" for r in t.recomendaciones(MODELO, a, temp)
    )

    if guardar:
        try:
            datos.guardar(a, d["probabilidad"])
        except Exception as e:  # el análisis se muestra aunque falle la base de datos
            gr.Warning(f"No se pudo guardar el análisis: {e}")

    return (
        diagnostico, pronostico, texto_mejor, tabla_esc, comparador,
        texto_picos, graficas.carga(temp, info), graficas.preparacion(temp, info),
        tabla_temp, texto_alertas, recs, gr.Tabs(selected="diagnostico"),
    )


def ver_analitica():
    r = datos.resumen()
    vacio = pd.DataFrame()
    if r is None:
        return "Todavía no hay análisis guardados.", vacio, vacio
    texto = (f"**Análisis guardados:** {r['total']} · **Peso medio:** {r['peso_medio']:.1f} kg · "
             f"**FTP medio:** {r['ftp_medio']:.0f} W")
    objetivos = pd.DataFrame({
        "Objetivo (W/kg)": r["objetivos"].index, "Análisis": r["objetivos"].values
    })
    niveles = pd.DataFrame({
        "Nivel": r["niveles"].index.str.capitalize(), "Análisis": r["niveles"].values
    })
    return texto, objetivos, niveles


with gr.Blocks(title="Cycling Performance Forecast Pro") as demo:
    gr.Markdown(
        "# 🚴 Cycling Performance Forecast Pro\n"
        "Planifica tu temporada: probabilidad de lograr tu objetivo, "
        "escenarios, forma semana a semana y riesgo de sobrecarga."
    )

    with gr.Tabs() as pestanas:
        with gr.Tab("1. Perfil", id="perfil"):
            with gr.Row():
                with gr.Column():
                    edad = gr.Number(label="Edad", value=30)
                    peso = gr.Number(label="Peso actual (kg)", value=70)
                    ftp = gr.Number(label="FTP actual (W)", value=240)
                    horas = gr.Number(label="Horas disponibles por semana", value=8)
                with gr.Column():
                    nivel = gr.Radio(["Principiante", "Intermedio", "Avanzado"],
                                     value="Intermedio", label="Nivel")
                    experiencia = gr.Number(label="Años entrenando", value=3)
                    objetivo = gr.Slider(2.5, 6.0, value=4.0, step=0.1, label="Objetivo (W/kg)")
                    semanas = gr.Radio(m.HORIZONTES, value=24, label="Horizonte (semanas)")
            with gr.Accordion("Ajustes del plan de entrenamiento", open=False):
                aumento = gr.Slider(0, 30, value=6, step=1,
                                    label="Aumento semanal de carga (%)")
                bloque = gr.Slider(0, 8, value=3, step=1,
                                   label="Semanas de carga antes de descansar (0 = sin descargas)")
            guardar = gr.Checkbox(
                value=False,
                label="Guardar este análisis para las estadísticas (sin nombre ni correo)",
            )
            boton = gr.Button("Analizar", variant="primary")

        with gr.Tab("2. Diagnóstico", id="diagnostico"):
            diagnostico = gr.Markdown("Completa tu perfil y pulsa **Analizar**.")
            plot_pronostico = gr.Plot(show_label=False)

        with gr.Tab("3. Escenarios", id="escenarios"):
            texto_mejor = gr.Markdown()
            tabla_esc = gr.Dataframe(interactive=False)
            gr.Markdown("Los escenarios de peso suponen que mantienes tu FTP.")
            plot_objetivos = gr.Plot(show_label=False)

        with gr.Tab("4. Evolución semanal", id="evolucion"):
            texto_picos = gr.Markdown()
            plot_carga = gr.Plot(show_label=False)
            plot_preparacion = gr.Plot(show_label=False)
            tabla_temp = gr.Dataframe(interactive=False)

        with gr.Tab("5. Alertas", id="alertas"):
            texto_alertas = gr.Markdown()

        with gr.Tab("6. Recomendaciones", id="recomendaciones"):
            texto_recs = gr.Markdown()

        with gr.Tab("Analítica", id="analitica") as tab_analitica:
            texto_analitica = gr.Markdown()
            with gr.Row():
                tabla_objetivos = gr.Dataframe(label="Objetivos más populares", interactive=False)
                tabla_niveles = gr.Dataframe(label="Distribución de niveles", interactive=False)

    with gr.Accordion("Cómo funciona", open=False):
        gr.Markdown(
            "Se simulan 10.000 ciclistas (Monte Carlo) y se entrena una regresión "
            "logística sobre ellos. En datos simulados no usados para entrenar: "
            f"AUC {METRICAS['auc']:.2f}, exactitud {METRICAS['accuracy']:.0%}. "
            "La temporada usa un modelo CTL/ATL simplificado.\n\n"
            "**Los datos son sintéticos:** los resultados son orientativos y no "
            "sustituyen a un entrenador ni a un profesional de la salud."
        )

    boton.click(
        analizar,
        inputs=[edad, peso, ftp, horas, nivel, experiencia, objetivo, semanas,
                aumento, bloque, guardar],
        outputs=[diagnostico, plot_pronostico, texto_mejor, tabla_esc, plot_objetivos,
                 texto_picos, plot_carga, plot_preparacion, tabla_temp,
                 texto_alertas, texto_recs, pestanas],
    )
    tab_analitica.select(
        ver_analitica, outputs=[texto_analitica, tabla_objetivos, tabla_niveles]
    )

if __name__ == "__main__":
    # Render indica el puerto en la variable PORT; en local se usa el de Gradio
    puerto = os.environ.get("PORT")
    if puerto:
        demo.launch(server_name="0.0.0.0", server_port=int(puerto))
    else:
        demo.launch()
