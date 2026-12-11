"""Gráficas interactivas con Plotly."""
import plotly.graph_objects as go

from modelo import pct

AZUL, NARANJA, GRIS = "#1457c0", "#eb6834", "#898781"
VERDE, AMARILLO, ROJO = "#0ca30c", "#fab219", "#d03b3b"


def _estilo(fig, titulo, eje_x, eje_y, alto=340):
    fig.update_layout(
        title=titulo, xaxis_title=eje_x, yaxis_title=eje_y, height=alto,
        template="plotly_white", margin=dict(l=50, r=20, t=70, b=50),
        legend=dict(orientation="h", y=1.02, yanchor="bottom", x=1, xanchor="right"),
        hovermode="x unified",
    )
    return fig


def objetivos(tabla):
    fig = go.Figure(go.Bar(
        x=[f"{o:.1f}" for o in tabla["objetivo"]],
        y=tabla["probabilidad"] * 100,
        text=[pct(p) for p in tabla["probabilidad"]],
        textposition="outside",
        marker=dict(color=AZUL, cornerradius=4),
        hovertemplate="Probabilidad: %{text}<extra></extra>",
    ))
    fig.update_yaxes(range=[0, 115])
    return _estilo(fig, "Probabilidad según el objetivo", "Objetivo (W/kg)", "Probabilidad (%)")


def pronostico(df, ftp_objetivo):
    fig = go.Figure()
    fig.add_scatter(x=df["semana"], y=df["p90"], line=dict(width=0),
                    showlegend=False, hoverinfo="skip")
    fig.add_scatter(x=df["semana"], y=df["p10"], line=dict(width=0), fill="tonexty",
                    fillcolor="rgba(42,120,214,0.15)", name="Rango del 80 %", hoverinfo="skip")
    fig.add_scatter(x=df["semana"], y=df["p50"], name="FTP más probable",
                    line=dict(color=AZUL, width=2), hovertemplate="%{y:.0f} W")
    fig.add_hline(y=ftp_objetivo, line=dict(color=GRIS, dash="dash"),
                  annotation_text=f"Objetivo: {ftp_objetivo:.0f} W")
    return _estilo(fig, "Pronóstico de FTP (Monte Carlo)", "Semana", "FTP (W)")


def progreso(df, puntos, ftp_meta):
    """Pronóstico original con las mediciones reales encima."""
    fig = pronostico(df, ftp_meta)
    if puntos:
        fig.add_scatter(
            x=[p["semana"] for p in puntos], y=[p["ftp"] for p in puntos],
            name="Tu FTP real", mode="lines+markers",
            line=dict(color=NARANJA, width=2), marker=dict(size=9),
            hovertemplate="%{y:.0f} W",
        )
    fig.update_layout(title="Tu progreso frente al pronóstico", hovermode="closest")
    return fig


def gemelo(resultados):
    """Frescura prevista de los próximos días para cada decisión de hoy."""
    fig = go.Figure()
    for (nombre, r), color in zip(resultados.items(), (NARANJA, AZUL, "#1baf7a")):
        fig.add_scatter(x=list(range(1, len(r["forma"]) + 1)), y=r["forma"], name=nombre,
                        line=dict(color=color, width=2), hovertemplate="%{y:.0f}")
    fig.add_hline(y=0, line=dict(color=GRIS, dash="dash"))
    _estilo(fig, "Tu gemelo en los próximos días", "Días desde hoy",
            "Frescura (arriba = descansado)", 400)
    fig.update_layout(legend=dict(orientation="h", y=-0.25, yanchor="top", x=0, xanchor="left"),
                      margin=dict(b=120, t=50))
    return fig


def extremo(r):
    """Fitness, fatiga y rendimiento antes, durante y después de un reto."""
    fig = go.Figure()
    for clave, nombre, color in (("fatiga", "Fatiga", NARANJA), ("fitness", "Fitness", AZUL),
                                 ("rendimiento", "Rendimiento real", "#1baf7a")):
        fig.add_scatter(x=r["dia"], y=r[clave], name=nombre,
                        line=dict(color=color, width=2), hovertemplate="%{y:.0f}")
    fig.add_vrect(x0=0.5, x1=r["dias_reto"] + 0.5, fillcolor=ROJO, opacity=0.10, line_width=0,
                  annotation_text="Reto", annotation_position="top left")
    _estilo(fig, "Qué le pasa a tu gemelo", "Día (0 = empieza el reto)", "Nivel", 420)
    fig.update_layout(legend=dict(orientation="h", y=-0.25, yanchor="top", x=0, xanchor="left"),
                      margin=dict(b=110, t=50))
    return fig


COLORES_LAB = (AZUL, NARANJA, "#1baf7a", GRIS)


def _tenue(color, alfa=0.12):
    r, g, b = (int(color[i:i + 2], 16) for i in (1, 3, 5))
    return f"rgba({r},{g},{b},{alfa})"


def laboratorio_ftp(resultados, ftp0):
    """FTP estimado por semana de cada plan, con su rango del 80 %."""
    fig = go.Figure()
    for r, color in zip(resultados, COLORES_LAB):
        sem = [0, *r["semana"]]
        fig.add_scatter(x=sem, y=[ftp0, *r["p90"]], line=dict(width=0), showlegend=False,
                        hoverinfo="skip", legendgroup=r["nombre"])
        fig.add_scatter(x=sem, y=[ftp0, *r["p10"]], line=dict(width=0), fill="tonexty",
                        fillcolor=_tenue(color), showlegend=False, hoverinfo="skip",
                        legendgroup=r["nombre"])
        fig.add_scatter(x=sem, y=[ftp0, *r["p50"]], name=r["nombre"], legendgroup=r["nombre"],
                        line=dict(color=color, width=2), hovertemplate="%{y:.0f} W")
    _estilo(fig, "FTP estimado (línea) y rango del 80 % (zona)", "Semana", "FTP (W)", 420)
    fig.update_layout(legend=dict(orientation="h", y=-0.2, yanchor="top", x=0, xanchor="left"),
                      margin=dict(b=100, t=50))
    return fig


def laboratorio_forma(resultados, dia_carrera=None):
    """Frescura (fitness − fatiga) diaria de cada plan."""
    fig = go.Figure()
    for r, color in zip(resultados, COLORES_LAB):
        fig.add_scatter(x=list(range(1, len(r["tsb"]) + 1)), y=r["tsb"], name=r["nombre"],
                        line=dict(color=color, width=2), hovertemplate="%{y:.0f}")
    fig.add_hline(y=0, line=dict(color=GRIS, dash="dash"))
    if dia_carrera is not None:
        fig.add_vline(x=dia_carrera + 1, line=dict(color=ROJO, dash="dot"),
                      annotation_text="Competencia")
    _estilo(fig, "Frescura diaria (arriba = descansado, abajo = cansado)", "Día desde hoy",
            "Frescura", 380)
    fig.update_layout(legend=dict(orientation="h", y=-0.25, yanchor="top", x=0, xanchor="left"),
                      margin=dict(b=100, t=50))
    return fig


def carga(df, info):
    fig = go.Figure()
    fig.add_scatter(x=df["semana"], y=df["fitness"], name="Fitness",
                    line=dict(color=AZUL, width=2), hovertemplate="%{y:.0f}")
    fig.add_scatter(x=df["semana"], y=df["fatiga"], name="Fatiga",
                    line=dict(color=NARANJA, width=2), hovertemplate="%{y:.0f}")
    for s in info["fatigadas"]:
        fig.add_vrect(x0=s - 0.5, x1=s + 0.5, fillcolor=ROJO, opacity=0.10, line_width=0)
    a, b = info["ventana"]
    fig.add_vrect(x0=a - 0.5, x1=b + 0.5, fillcolor=VERDE, opacity=0.12, line_width=0,
                  annotation_text="Competir", annotation_position="top left")
    return _estilo(fig, "Fitness y fatiga (zonas rojas: fatiga elevada)", "Semana",
                   "Carga diaria media")


def preparacion(df, info):
    colores, estados = [], []
    for s in df["semana"]:
        if s == info["pico"]:
            color, estado = VERDE, "Semana pico"
        elif s in info["fatigadas"]:
            color, estado = ROJO, "Fatiga elevada"
        elif s in info["optimas"]:
            color, estado = AMARILLO, "Óptima para competir"
        else:
            color, estado = "#c3c2b7", "Entrenamiento"
        colores.append(color)
        estados.append(estado)
    fig = go.Figure(go.Bar(
        x=df["semana"], y=df["preparacion"], customdata=estados,
        marker=dict(color=colores, cornerradius=3),
        hovertemplate="%{y:.0f} / 100 · %{customdata}<extra></extra>",
    ))
    fig.update_yaxes(range=[0, 105])
    return _estilo(fig, "Preparación para competir", "Semana", "Puntuación (0-100)", 300)
