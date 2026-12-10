"""Identidad visual: Titanes Sport Clinic (azul, blanco y detalles en rojo)."""
from html import escape

import gradio as gr

MARCA = "Titanes Sport Clinic"
AUTOR = "Gael Estelle Márquez"
INICIALES = "GEM"

tema = gr.themes.Base(
    primary_hue=gr.themes.colors.blue,
    neutral_hue=gr.themes.colors.slate,
    font=[gr.themes.GoogleFont("Inter"), "system-ui", "sans-serif"],
    radius_size=gr.themes.sizes.radius_md,
).set(
    body_background_fill="#f4f6fa",
    body_text_color="#14213d",
    block_background_fill="#ffffff",
    block_border_color="#e3e8f0",
    block_label_text_color="#475569",
    block_title_text_color="#14213d",
    block_title_text_weight="600",
    input_background_fill="#ffffff",
    input_border_color="#cbd5e1",
    input_border_color_focus="#0b3d91",
    button_primary_background_fill="#0b3d91",
    button_primary_background_fill_hover="#08306f",
    button_primary_text_color="#ffffff",
    button_secondary_background_fill="#ffffff",
    button_secondary_border_color="#0b3d91",
    button_secondary_text_color="#0b3d91",
    slider_color="#0b3d91",
    checkbox_background_color_selected="#0b3d91",
    checkbox_label_background_fill_selected="#0b3d91",
    checkbox_label_text_color_selected="#ffffff",
    color_accent="#d7263d",
)

# La app usa siempre el tema claro para respetar los colores de la marca
FORZAR_CLARO = """() => {
  const url = new URL(window.location);
  if (url.searchParams.get('__theme') !== 'light') {
    url.searchParams.set('__theme', 'light');
    window.location.replace(url);
  }
}"""

CSS = """
.gradio-container { max-width: 1100px !important; width: 100% !important; margin: 0 auto !important; }
.gradio-container .main, .gradio-container .wrap, .gradio-container .contain { min-width: 0 !important; }

.cabecera { background: linear-gradient(120deg, #06245c 0%, #0b3d91 60%, #1457c0 100%);
  border-radius: 14px; padding: 26px 28px; border-bottom: 4px solid #d7263d;
  display: flex; justify-content: space-between; align-items: center; gap: 16px; flex-wrap: wrap; }
.cabecera * { color: #fff !important; }
.cabecera .marca { font-size: 13px; font-weight: 700; letter-spacing: .18em; text-transform: uppercase; opacity: .85; }
.cabecera h1 { font-size: 30px; font-weight: 800; margin: 4px 0; line-height: 1.15; }
.cabecera p { margin: 0; opacity: .85; font-size: 15px; }
.firma { display: flex; align-items: center; gap: 10px; }
.monograma { width: 44px; height: 44px; border-radius: 50%; background: #fff; display: flex;
  align-items: center; justify-content: center; font-weight: 800; font-size: 13px;
  border: 3px solid #d7263d; flex-shrink: 0; }
.cabecera .monograma { color: #0b3d91 !important; }
.firma small { display: block; opacity: .75; font-size: 11px; text-transform: uppercase; letter-spacing: .1em; }
.firma strong { font-size: 14px; }

button[role="tab"] { font-weight: 600 !important; font-size: 15px !important; }
button[role="tab"][aria-selected="true"] { color: #0b3d91 !important; }

.seccion { font-size: 12px; font-weight: 700; letter-spacing: .12em; text-transform: uppercase;
  color: #0b3d91; border-left: 3px solid #d7263d; padding-left: 8px; margin: 6px 0; }

.heroe { background: #fff; border: 1px solid #e3e8f0; border-radius: 14px; padding: 22px 24px; }
.heroe .etiqueta, .tarjeta .etiqueta { font-size: 11px; font-weight: 700; letter-spacing: .12em;
  text-transform: uppercase; color: #64748b; }
.heroe .cifra { font-size: 64px; font-weight: 800; color: #0b3d91; line-height: 1.05; }
.heroe .detalle { color: #475569; font-size: 15px; }
.barra { height: 8px; background: #e8edf5; border-radius: 8px; margin: 12px 0; overflow: hidden; }
.barra div { height: 100%; background: #0b3d91; border-radius: 8px; }
.tarjetas { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; margin-top: 12px; }
.tarjeta { background: #fff; border: 1px solid #e3e8f0; border-top: 3px solid #0b3d91;
  border-radius: 12px; padding: 14px 16px; }
.tarjeta .valor { font-size: 23px; font-weight: 800; color: #14213d; margin: 6px 0 2px; line-height: 1.2; }
.tarjeta .nota { font-size: 13px; color: #64748b; }
.punto { display: inline-block; width: 11px; height: 11px; border-radius: 50%; margin-right: 7px; }
.aviso { background: #fff1f2; border-left: 4px solid #d7263d; border-radius: 8px;
  padding: 12px 16px; margin-top: 12px; color: #14213d; font-size: 14px; }

.perfil { background: #fff; border: 1px solid #e3e8f0; border-left: 5px solid #0b3d91;
  border-radius: 12px; padding: 14px 18px; margin-top: 12px; }
.perfil.estimado { border-left: 5px dashed #94a3b8; }
.perfil .etiqueta { font-size: 11px; font-weight: 700; letter-spacing: .12em; text-transform: uppercase; color: #64748b; }
.perfil .valor { font-size: 23px; font-weight: 800; color: #14213d; margin: 4px 0; }
.perfil .nota { font-size: 14px; color: #475569; }
.origen { font-size: 11px; font-weight: 700; text-transform: uppercase; border-radius: 20px;
  padding: 3px 10px; margin-left: 10px; vertical-align: middle; background: #0b3d91; color: #fff; }
.perfil.estimado .origen { background: #fff; color: #475569; border: 1px solid #94a3b8; }

.calendario { display: flex; flex-direction: column; gap: 8px; }
.semana { background: #fff; border: 1px solid #e3e8f0; border-left: 5px solid #0b3d91;
  border-radius: 10px; color: #334155; }
.semana.descarga { border-left-color: #93b4e8; background: #f6f9ff; }
.semana.puesta { border-left-color: #d7263d; }
.semana summary { cursor: pointer; padding: 12px 16px; display: flex; justify-content: space-between;
  gap: 10px; flex-wrap: wrap; font-size: 14px; }
.semana summary b { color: #14213d; font-size: 15px; }
.semana .cifras { font-weight: 700; color: #0b3d91; }
.dias { display: grid; grid-template-columns: repeat(auto-fill, minmax(210px, 1fr)); gap: 8px;
  padding: 0 12px 12px; }
.dia { border: 1px solid #e3e8f0; border-radius: 8px; padding: 10px 12px; background: #fff; font-size: 13px; }
.dia.clave { border-top: 3px solid #d7263d; }
.dia.libre { background: #f8fafc; color: #94a3b8; }
.dia .nombre { font-size: 11px; font-weight: 700; letter-spacing: .1em; text-transform: uppercase;
  color: #64748b; margin-bottom: 4px; }
.dia b { color: #14213d; }
.dia.libre b { color: #94a3b8; }
.dia .meta { color: #0b3d91; font-weight: 600; font-size: 12px; }
.dia ul { margin: 6px 0 8px; padding-left: 16px; }
.dia li { margin: 2px 0; }
.insignia { background: #d7263d; color: #fff; font-size: 10px; font-weight: 700; border-radius: 20px;
  padding: 2px 8px; margin-left: 6px; text-transform: uppercase; }
.insignia.azul { background: #0b3d91; }

.pie { text-align: center; color: #64748b; font-size: 13px; padding: 14px 0 4px; }
.pie b { color: #0b3d91; }

@media (max-width: 760px) {
  .gradio-container .main { padding-left: 12px !important; padding-right: 12px !important; }
  /* Incluye la copia oculta que Gradio usa para medir si las pestañas caben */
  .tab-container button { font-size: 13px !important; padding-left: 6px !important; padding-right: 6px !important; }
  .tarjetas { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .cabecera { padding: 20px; }
  .cabecera h1 { font-size: 23px; }
  .heroe .cifra { font-size: 50px; }
  .tarjeta .valor { font-size: 19px; }
}
"""


def cabecera():
    return f"""<div class="cabecera">
  <div>
    <div class="marca">{MARCA}</div>
    <h1>Cycling Performance Forecast</h1>
    <p>Descubre si puedes lograr tu objetivo y qué entrenar cada semana.</p>
  </div>
  <div class="firma">
    <div class="monograma">{INICIALES}</div>
    <div><small>Desarrollado por</small><strong>{AUTOR}</strong></div>
  </div>
</div>"""


def pie():
    return f'<div class="pie"><b>{MARCA}</b> · Diseño y desarrollo: {AUTOR}</div>'


def seccion(titulo):
    return f'<div class="seccion">{escape(titulo)}</div>'


def _tarjeta(etiqueta, valor, nota, color=None):
    punto = f'<span class="punto" style="background:{color}"></span>' if color else ""
    return (f'<div class="tarjeta"><div class="etiqueta">{escape(etiqueta)}</div>'
            f'<div class="valor">{punto}{escape(valor)}</div>'
            f'<div class="nota">{escape(nota)}</div></div>')


def resumen(probabilidad, texto_probabilidad, detalle, tarjetas, aviso=None):
    """tarjetas: lista de (etiqueta, valor, nota, color_del_punto)."""
    html = (f'<div class="heroe"><div class="etiqueta">Probabilidad de éxito</div>'
            f'<div class="cifra">{escape(texto_probabilidad)}</div>'
            f'<div class="barra"><div style="width:{min(probabilidad, 1) * 100:.0f}%"></div></div>'
            f'<div class="detalle">{escape(detalle)}</div></div>'
            f'<div class="tarjetas">{"".join(_tarjeta(*t) for t in tarjetas)}</div>')
    if aviso:
        html += f'<div class="aviso">{escape(aviso)}</div>'
    return html


def _dia(nombre, sesiones):
    if not sesiones:
        return f'<div class="dia libre"><div class="nombre">{nombre}</div><b>Descanso</b></div>'
    bloques = []
    for s in sesiones:
        meta = f'{round(s["minutos"])} min · TSS {s["tss"]:.0f}' if s["minutos"] else "30-45 min"
        pasos = "".join(f"<li>{escape(p)}</li>" for p in s["pasos"])
        bloques.append(f'<b>{escape(s["titulo"])}</b><div class="meta">{meta}</div><ul>{pasos}</ul>')
    clase = "clave" if any(s["clave"] for s in sesiones) else ""
    return f'<div class="dia {clase}"><div class="nombre">{nombre}</div>{"".join(bloques)}</div>'


def perfil(p):
    """Tarjeta con el tipo de ciclista y de dónde sale ese dato."""
    etiquetas = {"datos": "Basado en tus datos", "aproximado": "Aproximado",
                 "elegido": "Elegido por ti"}
    clase = "estimado" if p["origen"] == "aproximado" else ""
    return (f'<div class="perfil {clase}"><div class="etiqueta">Tu perfil de ciclista</div>'
            f'<div class="valor">{escape(p["nombre"])}'
            f'<span class="origen">{etiquetas[p["origen"]]}</span></div>'
            f'<div class="nota">{escape(p["explicacion"])}</div></div>')


def calendario(plan, nombres_dias, ventana):
    """Una fila desplegable por semana, con los siete días dentro."""
    clases = {"Carga": "", "Descarga": "descarga", "Puesta a punto": "puesta"}
    semanas = []
    for s in plan:
        n = s["semana"]
        insignias = ""
        if s["test"]:
            insignias += '<span class="insignia azul">Test FTP</span>'
        if ventana[0] <= n <= ventana[1]:
            insignias += '<span class="insignia">Competir</span>'
        dias = "".join(_dia(nombres_dias[i], s["dias"][i]) for i in range(7))
        semanas.append(
            f'<details class="semana {clases[s["carga"]]}" {"open" if n == 1 else ""}>'
            f'<summary><span><b>Semana {n}</b> · {s["fase"]} · {s["carga"]}{insignias}</span>'
            f'<span class="cifras">{s["horas"]:.1f} h · TSS {s["tss"]:.0f} · '
            f'{s["suave"]:.0%} suave</span></summary>'
            f'<div class="dias">{dias}</div></details>'
        )
    return f'<div class="calendario">{"".join(semanas)}</div>'
