"""Simulador de temporada, picos de forma, alertas y recomendaciones
(módulos 5 a 8)."""
import numpy as np
import pandas as pd

import modelo as m

CARGA_POR_HORA = 55          # puntos de carga (tipo TSS) por hora de entrenamiento
INICIO = 0.7                 # la temporada arranca al 70 % de las horas disponibles
FATIGA_ALTA = 1.20           # fatiga 20 % por encima del fitness
FATIGA_MUY_ALTA = 1.35
SUBIDA_FITNESS_MAX = 6       # puntos de fitness por semana
VARIACION_MAX = 0.25         # +25 % frente a la media de las 3 semanas previas
SEMANAS_SIN_DESCARGA_MAX = 4


def plan_semanal(horas, semanas, aumento_pct, bloque):
    """Horas por semana: progresión, descargas periódicas y puesta a punto final.

    bloque = semanas de carga antes de cada descarga (0 = sin descargas).
    """
    puesta_a_punto = [0.65, 0.45] if semanas >= 12 else [0.55]
    construccion = semanas - len(puesta_a_punto)

    carga, tope = INICIO * horas, horas  # nunca más horas de las disponibles
    plan, en_bloque = [], 0
    for _ in range(construccion):
        if bloque and en_bloque == bloque:
            plan.append((carga * 0.6, "Descarga"))
            en_bloque = 0
        else:
            plan.append((carga, "Carga"))
            carga = min(carga * (1 + aumento_pct / 100), tope)
            en_bloque += 1
    plan += [(carga * f, "Puesta a punto") for f in puesta_a_punto]
    return plan


def simular_temporada(horas, semanas, aumento_pct=6, bloque=3):
    """Modelo CTL/ATL simplificado, actualizado semana a semana.

    Fitness = media exponencial de la carga a 42 días.
    Fatiga  = media exponencial de la carga a 7 días.
    """
    k_fitness = 1 - np.exp(-7 / 42)
    k_fatiga = 1 - np.exp(-7 / 7)
    fitness = fatiga = INICIO * horas * CARGA_POR_HORA / 7  # carga diaria de partida

    filas = []
    for semana, (h, fase) in enumerate(plan_semanal(horas, semanas, aumento_pct, bloque), 1):
        carga = h * CARGA_POR_HORA / 7
        anterior = fitness
        fitness += k_fitness * (carga - fitness)
        fatiga += k_fatiga * (carga - fatiga)
        ratio = fatiga / fitness
        filas.append({
            "semana": semana,
            "fase": fase,
            "horas": h,
            "fitness": fitness,
            "fatiga": fatiga,
            "ratio": ratio,
            "subida": fitness - anterior,
            "preparacion": float(np.clip(65 + 150 * (1 - ratio), 0, 100)),
            # Rendimiento: el fitness, ajustado por lo fresco que llegas
            "rendimiento": fitness * (1 + 0.5 * np.clip(1 - ratio, -0.5, 0.35)),
        })
    df = pd.DataFrame(filas)
    return _evaluar_riesgo(df, horas)


def _evaluar_riesgo(df, horas_base):
    motivos, niveles = [], []
    sin_descarga = 0
    historial = [INICIO * horas_base] * 3
    semanas_carga = [INICIO * horas_base] * 3  # sin contar descargas

    for fila in df.itertuples():
        previa = np.mean(historial[-3:])
        # Cuenta como descarga una semana claramente más ligera que las anteriores
        sin_descarga = 0 if fila.horas <= 0.8 * previa else sin_descarga + 1

        avisos = []
        if fila.ratio > FATIGA_ALTA:
            avisos.append("Fatiga muy por encima del fitness")
        if fila.subida > SUBIDA_FITNESS_MAX:
            avisos.append("Incremento de carga demasiado rápido")
        if fila.fase == "Carga":
            # Se compara con semanas de carga: volver tras una descarga no es un salto
            if fila.horas > np.mean(semanas_carga[-3:]) * (1 + VARIACION_MAX):
                avisos.append("Variación semanal excesiva")
            semanas_carga.append(fila.horas)
        if sin_descarga > SEMANAS_SIN_DESCARGA_MAX:
            avisos.append("Varias semanas seguidas sin descarga")
        historial.append(fila.horas)

        if fila.ratio > FATIGA_MUY_ALTA or len(avisos) >= 2:
            niveles.append("Alto")
        elif avisos:
            niveles.append("Medio")
        else:
            niveles.append("Bajo")
        motivos.append(avisos)

    df["riesgo"] = niveles
    df["motivos"] = motivos
    return df


def factor_plan(df, horas):
    """Cuánto aprovecha este plan el tiempo disponible (1 = plan de referencia).

    Compara el fitness acumulado con el de un plan equilibrado (6 % semanal y
    descarga cada 3 semanas) y descuenta las semanas con riesgo de sobrecarga.
    Es una regla orientativa, no un ajuste con datos reales.
    """
    referencia = simular_temporada(horas, len(df))
    volumen = df["fitness"].mean() / referencia["fitness"].mean()

    def penalizacion(d):
        return 1 - 0.6 * (d["riesgo"] == "Alto").mean() - 0.35 * (d["riesgo"] == "Medio").mean()

    return float(np.clip(volumen * penalizacion(df) / penalizacion(referencia), 0.4, 1.1))


def optimizar(horas, semanas):
    """Busca el aumento semanal y la frecuencia de descarga que dan el mejor pico.

    Prueba todas las combinaciones y elige, entre las que tienen menos semanas
    con riesgo, la que llega con mayor rendimiento a su mejor semana.
    """
    def puntuar(opcion):
        df = simular_temporada(horas, semanas, *opcion)
        riesgo = 3 * (df["riesgo"] == "Alto").sum() + (df["riesgo"] == "Medio").sum()
        return (-riesgo, round(df["rendimiento"].max(), 3), round(df["fitness"].mean(), 3))

    # Nunca más de un 10 % semanal, aunque la simulación permitiera más
    opciones = [(aumento, bloque) for aumento in range(3, 11) for bloque in (2, 3, 4)]
    return max(opciones, key=puntuar)


def picos(df):
    """Semana de mejor rendimiento, ventana de competición y periodos de fatiga."""
    pico = int(df.loc[df["rendimiento"].idxmax(), "semana"])
    optimas = df[
        (df["rendimiento"] >= 0.97 * df["rendimiento"].max()) & (df["preparacion"] >= 65)
    ]["semana"].tolist()
    ventana = (max(pico - 1, 1), min(pico + 1, int(df["semana"].max())))
    fatigadas = df[(df["ratio"] > FATIGA_ALTA) | (df["riesgo"] == "Alto")]["semana"].tolist()
    return {"pico": pico, "ventana": ventana, "optimas": optimas, "fatigadas": fatigadas}


def tramos(semanas):
    """[3,4,5,9] -> ['3-5', '9']"""
    grupos = []
    for s in semanas:
        if grupos and s == grupos[-1][1] + 1:
            grupos[-1][1] = s
        else:
            grupos.append([s, s])
    return [str(a) if a == b else f"{a}-{b}" for a, b in grupos]


def alertas(df):
    """Nivel de riesgo global, interpretación y detalle por tipo de alerta."""
    altas = df[df["riesgo"] == "Alto"]["semana"].tolist()
    medias = df[df["riesgo"] == "Medio"]["semana"].tolist()

    if altas:
        nivel = "Alto"
        texto = f"Existe un riesgo elevado de sobrecarga en las semanas {', '.join(tramos(altas))}."
    elif medias:
        nivel = "Medio"
        texto = f"Conviene vigilar la fatiga en las semanas {', '.join(tramos(medias))}."
    else:
        nivel = "Bajo"
        texto = "El plan no muestra señales relevantes de fatiga o sobrecarga."

    detalle = {}
    for fila in df.itertuples():
        for motivo in fila.motivos:
            detalle.setdefault(motivo, []).append(fila.semana)
    return nivel, texto, {k: ", ".join(tramos(v)) for k, v in detalle.items()}


def recomendaciones(modelo, a, df):
    lista = []
    objetivo = a["objetivo"]
    p = m.probabilidad(modelo, a, objetivo)
    nivel_riesgo, _, detalle = alertas(df)

    if p >= 1:
        lista.append("**Objetivo logrado.** Ya estás en esa cifra: fija una meta más alta.")
    else:
        mas_horas = m.probabilidad(modelo, a, objetivo, d_horas=4)
        if a["horas"] < 8 or mas_horas - p >= 0.05:
            lista.append("**Volumen.** Priorizar el aumento progresivo de horas semanales.")
        if p < 0.35:
            texto = "**Objetivo poco realista.** Reducir el objetivo o ampliar el horizonte temporal."
            realista = m.objetivo_realista(modelo, a)
            if realista:
                texto += f" Con tu plazo actual, una meta razonable es {realista:.2f} W/kg."
            plazo = next(
                (s for s in m.HORIZONTES
                 if s > a["semanas"] and m.probabilidad(modelo, a, objetivo, semanas=s) >= 0.5),
                None,
            )
            if plazo:
                texto += f" En {plazo} semanas, tu objetivo superaría el 50 % de probabilidad."
            lista.append(texto)
        mejor = m.mejor_accion(m.escenarios(modelo, a))
        if mejor is not None:
            despues = mejor["probabilidad"]
            efecto = ("alcanzarías el objetivo" if despues >= 1
                      else f"la probabilidad pasaría de {m.pct(p)} a {m.pct(despues)}")
            texto = f"**Mejor acción: {mejor['escenario']}.** Con ella {efecto}."
            if "kg" in mejor["escenario"]:
                texto += (" Perder peso solo ayuda si mantienes la potencia; "
                          "hazlo de forma gradual y con asesoría.")
            lista.append(texto)

    if a.get("factor_plan", 1) < 0.95:
        lista.insert(0, "**Ajusta el plan.** Tal como está, rinde menos que uno equilibrado: "
                        "prueba un aumento semanal del 6 % y una descarga cada 3 semanas.")

    if nivel_riesgo == "Alto" or "Fatiga muy por encima del fitness" in detalle:
        lista.append("**Fatiga.** Incluir una semana de descarga y suavizar la progresión.")
    if "Varias semanas seguidas sin descarga" in detalle:
        lista.append("**Descargas.** Programar una semana ligera cada 3 o 4 semanas.")
    if "Incremento de carga demasiado rápido" in detalle or "Variación semanal excesiva" in detalle:
        lista.append("**Progresión.** Subir la carga más despacio (en torno a un 5-8 % semanal).")

    info = picos(df)
    lista.append(
        f"**Competición.** Planifica tu prueba principal entre las semanas "
        f"{info['ventana'][0]} y {info['ventana'][1]}."
    )
    return lista
