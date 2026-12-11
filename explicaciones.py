"""Explica en palabras sencillas cada gráfica y cómo llegarías a una competencia."""
from datetime import date

import numpy as np

import temporada as t

GLOSARIO = """**Cómo leer esta tabla**
- **Fitness:** tu forma física acumulada (lo entrenado en las últimas 6 semanas). Sube y baja despacio.
- **Fatiga:** tu cansancio reciente (últimos 7 días). Sube y baja rápido.
- **Preparación:** de 0 a 100, qué tan listo estás para competir. Es alta cuando tienes buen fitness y poca fatiga.
- **Riesgo:** señales de que el plan te está cargando demasiado esa semana.
"""


def pronostico(df, ftp_actual, ftp_objetivo):
    fin = df.iloc[-1]
    if fin["p50"] >= ftp_objetivo:
        lectura = "La línea azul **cruza tu objetivo**: lo más probable es que lo logres."
    elif fin["p90"] >= ftp_objetivo:
        lectura = ("Tu objetivo queda **dentro de la zona sombreada** pero por encima de la línea "
                   "azul: es posible si respondes mejor que el promedio.")
    else:
        lectura = ("Tu objetivo queda **por encima de la zona sombreada**: en este plazo es muy "
                   "difícil. Amplía el plazo o baja la meta.")
    return f"""**Qué significa esta gráfica**
- La **línea azul** es tu FTP más probable semana a semana: de {ftp_actual:.0f} W a unos **{fin['p50']:.0f} W**.
- La **zona sombreada** son los resultados posibles: 8 de cada 10 veces terminarías entre {fin['p10']:.0f} y {fin['p90']:.0f} W.
- La **línea punteada** es tu meta: {ftp_objetivo:.0f} W.

{lectura}"""


def objetivos(tabla, elegido):
    alcanzables = tabla[tabla["probabilidad"] >= 0.5]["objetivo"]
    if len(alcanzables):
        lectura = (f"De estas metas, la más alta con al menos la mitad de probabilidad es "
                   f"**{alcanzables.max():.1f} W/kg**.")
    else:
        lectura = "Ninguna de estas metas llega al 50 %: conviene una meta intermedia más cercana."
    return f"""**Qué significa esta gráfica**
Cada barra es una meta distinta y su altura, la probabilidad de lograrla en tu plazo.
Mientras más alta la meta, más baja la barra. Tu meta actual es {elegido:.1f} W/kg.

{lectura}"""


def carga(temp, info):
    inicio = temp["fitness"].iloc[0]
    mejor = temp.loc[temp["fitness"].idxmax()]
    cansado = temp.loc[temp["fatiga"].idxmax()]
    rojas = ", ".join(t.tramos(info["fatigadas"]))
    zonas = (f"Las **franjas rojas** (semanas {rojas}) son momentos de fatiga elevada: ahí conviene "
             "cuidar el sueño y la comida." if rojas else
             "No hay franjas rojas: el plan no te sobrecarga en ninguna semana.")
    return f"""**Qué significa esta gráfica**
- La **línea azul (fitness)** es tu forma. Pasa de {inicio:.0f} a un máximo de **{mejor['fitness']:.0f}** en la semana {mejor['semana']:.0f} ({(mejor['fitness'] / inicio - 1) * 100:+.0f} %).
- La **línea naranja (fatiga)** es tu cansancio. Su punto más alto es la semana {cansado['semana']:.0f}.
- Cuando la naranja **baja** y cruza por debajo de la azul, estás descansado: son las semanas de descarga.
- La **franja verde** (semanas {info['ventana'][0]} a {info['ventana'][1]}) es tu mejor momento para competir.

{zonas}"""


def preparacion(temp, info):
    pico = temp.loc[temp["semana"] == info["pico"], "preparacion"].iloc[0]
    return f"""**Qué significa esta gráfica**
Cada barra es una semana; mientras más alta, más listo estás para competir.
- 🟢 **Verde:** tu mejor semana, la {info['pico']} ({pico:.0f} de 100).
- 🟡 **Amarillo:** otras semanas buenas para competir.
- 🔴 **Rojo:** semanas de cansancio; no pongas ahí una carrera importante.
- **Gris:** semanas normales de entrenamiento.

Es normal que baje en las semanas de carga fuerte: así es como se mejora."""


def semana_de_la_fecha(texto, total, hoy=None):
    """Número de semana del plan en la que cae una fecha."""
    try:
        dias = (date.fromisoformat(texto.strip()) - (hoy or date.today())).days
    except ValueError:
        raise ValueError("Escribe la fecha de la competencia como AAAA-MM-DD, por ejemplo 2027-03-15.")
    semana = dias // 7 + 1
    if dias < 0 or semana > total:
        raise ValueError(f"Esa competencia no cae dentro de tu plan de {total} semanas.")
    return semana


def competencia(temp, semana, pronostico_ftp, peso):
    """Cómo llegarías a una carrera en la semana indicada."""
    fila = temp.iloc[semana - 1]
    ftp = float(np.interp(semana, pronostico_ftp["semana"], pronostico_ftp["p50"]))
    forma = fila["fitness"] / temp["fitness"].max() * 100
    listo = fila["preparacion"]

    # Qué cambia si esa semana se entrena un 30 % menos
    anterior = temp.iloc[semana - 2] if semana > 1 else fila
    carga_suave = fila["horas"] * 0.7 * t.CARGA_POR_HORA / 7
    fitness = anterior["fitness"] + (1 - np.exp(-7 / 42)) * (carga_suave - anterior["fitness"])
    fatiga = anterior["fatiga"] + (1 - np.exp(-7 / 7)) * (carga_suave - anterior["fatiga"])
    listo_suave = float(np.clip(65 + 150 * (1 - fatiga / fitness), 0, 100))

    if listo >= 70:
        veredicto = "🟢 **Llegas fresco y en buena forma.**"
    elif listo >= 50:
        veredicto = "🟡 **Llegas en condición aceptable, con algo de cansancio.**"
    else:
        veredicto = "🔴 **Llegas cansado.**"

    texto = f"""### 🏁 Tu competencia de la semana {semana}
{veredicto}

| Cómo llegas | Siguiendo el plan | Si esa semana entrenas 30 % menos |
|---|---|---|
| Preparación (0-100) | {listo:.0f} | **{listo_suave:.0f}** |
| Fatiga | {fila['fatiga']:.0f} | {fatiga:.0f} |
| Fitness | {fila['fitness']:.0f} | {fitness:.0f} |

- Tu FTP estimado ese día: **{ftp:.0f} W** ({ftp / peso:.2f} W/kg).
- Tendrás el {forma:.0f} % del mejor fitness que alcanzarás en este plan.
"""
    if listo < 70 and listo_suave - listo >= 5:
        texto += ("\n**Recomendación:** entrena un 30 % menos esa semana, con salidas más "
                  "cortas y algún esfuerzo breve. Llegarás más fresco y casi no perderás forma.")
    elif listo >= 70:
        texto += "\n**Recomendación:** sigue el plan tal como está."
    if semana < len(temp) * 0.5:
        texto += ("\n\nCae en la primera mitad del plan: tómala como entrenamiento o prueba, no "
                  "como tu objetivo principal.")
    return texto
