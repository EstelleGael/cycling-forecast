"""Gemelo digital: una copia simulada del ciclista.

1. Se simulan 10.000 atletas que responden distinto al entrenamiento y se
   agrupan en tipos de gemelo.
2. El ciclista parte de un tipo y se simulan los próximos días según lo que
   decida entrenar hoy.
3. Con sus chequeos diarios, el gemelo aprende su velocidad de recuperación.

Es una estimación orientativa: no diagnostica sobreentrenamiento ni da
consejo médico.
"""
from datetime import date, timedelta
from functools import lru_cache

import numpy as np
import pandas as pd

TIPOS = {
    "Recuperación rápida": "Asimilas la fatiga en pocos días y toleras sesiones duras seguidas.",
    "Equilibrado": "Te recuperas a un ritmo normal: dos días duros por semana te van bien.",
    "Recuperación lenta": "La fatiga te dura más: necesitas más días suaves entre sesiones duras.",
    "Alto respondedor": "Mejoras mucho con poco entrenamiento adicional.",
}
SESIONES_HOY = {  # nombre: carga aproximada (TSS)
    "Descanso": 0,
    "Rodaje suave (60 min)": 42,
    "Tempo": 65,
    "Sweet spot": 75,
    "Umbral": 80,
    "VO2max": 85,
    "Salida larga (3 h)": 150,
    "Competencia": 200,
}
DIAS_PARA_APRENDER = 14
PESO_PREVIO = 21  # el tipo elegido pesa como 21 días de datos propios


# ---------- los 10.000 atletas ----------

def _series(cargas, tau_fitness, tau_fatiga, inicio):
    """Modelo de impulso-respuesta diario (Banister, forma CTL/ATL).

    Todos acumulan una fatiga parecida tras la misma sesión; quien se recupera
    lento (tau_fatiga alto) tarda más en quitársela.
    """
    fitness = np.zeros((len(cargas),) + np.shape(tau_fitness))
    fatiga = np.zeros_like(fitness)
    f = a = np.full(np.shape(tau_fitness), inicio, dtype=float)
    for i, carga in enumerate(cargas):
        f = f + (carga - f) / tau_fitness
        a = a + (carga - a) / tau_fatiga
        fitness[i] = f
        fatiga[i] = np.maximum(f + (a - f) * tau_fatiga / 7, 0)
    return fitness, fatiga


@lru_cache(maxsize=1)
def poblacion(n=10_000, semilla=11):
    """Cada atleta recibe el mismo plan de 12 semanas y responde a su manera."""
    rng = np.random.default_rng(semilla)
    edad = rng.integers(18, 66, n)
    tau_fatiga = np.clip(rng.lognormal(np.log(7), 0.22, n) + 0.04 * (edad - 35), 4, 14)
    tau_fitness = np.clip(rng.normal(42, 5, n), 30, 56)
    respuesta = np.clip(rng.normal(1.0, 0.25, n), 0.4, 1.8)

    semana = [0, 85, 40, 75, 0, 150, 50]  # lunes a domingo
    cargas = []
    for s in range(12):
        factor = 0.6 if s % 4 == 3 else 1 + 0.06 * (s % 4)
        cargas += [c * factor * (1 + 0.03 * s) for c in semana]

    fitness, fatiga = _series(cargas, tau_fitness, tau_fatiga, 45.0)
    df = pd.DataFrame({
        "edad": edad, "tau_fatiga": tau_fatiga, "tau_fitness": tau_fitness,
        "respuesta": respuesta,
        "mejora": (fitness[-1] / 45 - 1) * respuesta * 25,
        "sobrecarga": (fatiga / fitness > 1.3).mean(axis=0) * 100,
    })
    corte_rapido, corte_lento = df["tau_fatiga"].quantile([0.33, 0.70])
    df["tipo"] = np.select(
        [(df["respuesta"] > 1.25) & (df["tau_fatiga"] <= corte_lento),
         df["tau_fatiga"] <= corte_rapido,
         df["tau_fatiga"] > corte_lento],
        ["Alto respondedor", "Recuperación rápida", "Recuperación lenta"],
        "Equilibrado",
    )
    return df


@lru_cache(maxsize=1)
def versiones():
    """Resumen de cada tipo de gemelo."""
    df = poblacion()
    g = df.groupby("tipo")[["tau_fatiga", "tau_fitness", "respuesta", "mejora", "sobrecarga"]].mean()
    g["porcentaje"] = df["tipo"].value_counts(normalize=True) * 100
    return g.loc[list(TIPOS)]


def tipo_sugerido(edad, nivel):
    if edad >= 45:
        return "Recuperación lenta"
    if edad < 30 and nivel == "avanzado":
        return "Recuperación rápida"
    return "Equilibrado"


# ---------- historial del ciclista ----------

def carga_de_actividad(minutos, esfuerzo):
    """TSS estimado a partir de la duración y el esfuerzo percibido (1-10)."""
    intensidad = 0.45 + 0.055 * esfuerzo
    return minutos / 60 * intensidad ** 2 * 100


def historial(actividades, horas_semana, hoy=None, dias=90):
    """Carga diaria hasta ayer. Antes del primer registro se supone el hábito declarado."""
    hoy = hoy or date.today()
    habitual = horas_semana * 55 / 7
    por_dia = {}
    for a in actividades:
        d = date.fromisoformat(a["fecha"])
        por_dia[d] = por_dia.get(d, 0) + carga_de_actividad(a["minutos"], a["esfuerzo"])
    primero = min(por_dia) if por_dia else hoy
    fechas = [hoy - timedelta(days=i) for i in range(dias, 0, -1)]
    cargas = [por_dia.get(d, 0.0) if d >= primero else habitual for d in fechas]
    return fechas, cargas, habitual


# ---------- aprendizaje ----------

def _normal(chequeos, campo):
    """(promedio, variación habitual) de un dato. Necesita al menos 7 días."""
    valores = [c[campo] for c in chequeos if c.get(campo)]
    if len(valores) < 7:
        return None
    media = float(np.mean(valores))
    # La HRV cambia bastante de un día a otro aunque no pase nada
    minimo = {"hrv": 0.08, "pulso": 0.05}[campo] * media
    return media, max(float(np.std(valores)), minimo)


def fatiga_observada(chequeo, base_hrv, base_pulso):
    """Cuánto cansancio muestran las señales de un día (mayor = más cansado)."""
    senales = [(6 - chequeo["sensacion"]) / 2]
    if chequeo.get("sueno"):
        senales.append((7.5 - chequeo["sueno"]) / 1.2)
    if chequeo.get("hrv") and base_hrv:
        senales.append((base_hrv[0] - chequeo["hrv"]) / base_hrv[1])
    if chequeo.get("pulso") and base_pulso:
        senales.append((chequeo["pulso"] - base_pulso[0]) / base_pulso[1])
    return float(np.mean(senales))


def aprender(tipo, chequeos, actividades, horas_semana, hoy=None):
    """Ajusta los días de recuperación del gemelo con los datos propios.

    Busca la velocidad de recuperación cuya fatiga simulada mejor coincide con
    la fatiga que mostraron los chequeos. Con pocos datos manda el tipo elegido.
    """
    previo = float(versiones().loc[tipo, "tau_fatiga"])
    tau_fitness = float(versiones().loc[tipo, "tau_fitness"])
    resultado = {"tau_fatiga": previo, "tau_fitness": tau_fitness, "previo": previo,
                 "dias": len(chequeos), "aprendio": False}
    if len(chequeos) < DIAS_PARA_APRENDER or len(actividades) < 6:
        return resultado

    fechas, cargas, habitual = historial(actividades, horas_semana, hoy)
    base_hrv, base_pulso = _normal(chequeos, "hrv"), _normal(chequeos, "pulso")
    posicion = {d: i for i, d in enumerate(fechas)}
    # El chequeo de la mañana refleja la carga acumulada hasta el día anterior
    pares = [(posicion[d - timedelta(days=1)], fatiga_observada(c, base_hrv, base_pulso))
             for c in chequeos
             if (d := date.fromisoformat(c["fecha"])) - timedelta(days=1) in posicion]
    if len(pares) < DIAS_PARA_APRENDER:
        return resultado
    indices, observada = map(np.array, zip(*pares))
    if observada.std() == 0:
        return resultado

    # Exige una relación clara para no "aprender" del azar (más estricto con pocos datos)
    mejor, mejor_r = None, max(0.4, 2.6 / np.sqrt(len(pares)))
    for tau in np.arange(4, 14.5, 0.5):
        fitness, fatiga = _series(cargas, tau_fitness, tau, habitual)
        simulada = (fatiga - fitness)[indices]
        if simulada.std() == 0:
            continue
        r = np.corrcoef(simulada, observada)[0, 1]
        if r > mejor_r:
            mejor, mejor_r = float(tau), float(r)
    if mejor is None:
        return resultado
    n = len(pares)
    resultado.update(tau_fatiga=(PESO_PREVIO * previo + n * mejor) / (PESO_PREVIO + n),
                     aprendio=True, coincidencia=mejor_r)
    return resultado


# ---------- semáforo y simulación ----------

def semaforo(hoy_chequeo, anteriores, ratio_fatiga):
    """Devuelve (color, título, motivos). color: 'verde', 'amarillo' o 'rojo'."""
    base_hrv, base_pulso = _normal(anteriores, "hrv"), _normal(anteriores, "pulso")
    puntos, motivos = 0, []

    if hoy_chequeo.get("hrv") and base_hrv:
        z = (hoy_chequeo["hrv"] - base_hrv[0]) / base_hrv[1]
        if z < -1:
            puntos += 2 if z < -2 else 1
            motivos.append(f"Tu variabilidad cardiaca está por debajo de tu normal ({base_hrv[0]:.0f} ms)")
    if hoy_chequeo.get("pulso") and base_pulso:
        z = (hoy_chequeo["pulso"] - base_pulso[0]) / base_pulso[1]
        if z > 1.2:
            puntos += 2 if z > 2.5 else 1
            motivos.append(f"Tu pulso en reposo está más alto de lo normal ({base_pulso[0]:.0f} lpm)")
    if hoy_chequeo.get("sueno") and hoy_chequeo["sueno"] < 6:
        puntos += 2 if hoy_chequeo["sueno"] < 4.5 else 1
        motivos.append("Dormiste poco")
    if hoy_chequeo["sensacion"] <= 4:
        puntos += 2 if hoy_chequeo["sensacion"] <= 2 else 1
        motivos.append("Te sientes cansado")
    if ratio_fatiga > 1.3:
        puntos += 2 if ratio_fatiga > 1.5 else 1
        motivos.append("Tu gemelo acumula mucha fatiga de los últimos días")

    if puntos >= 3:
        return "rojo", "Descansa hoy", motivos
    if puntos >= 1:
        return "amarillo", "Baja la intensidad", motivos
    return "verde", "Entrena según el plan", motivos or ["Tus señales están en orden"]


def aviso_glucosa(glucosa):
    """Solo informa de valores fuera de rango; no cambia el entrenamiento."""
    if not glucosa:
        return ""
    if glucosa < 70:
        return ("Tu glucosa está baja. No entrenes en ayunas: come algo y, si te "
                "sientes mal o se repite, consulta a un médico.")
    if glucosa > 180:
        return "Tu glucosa está alta. Consulta a un médico antes de hacer esfuerzos intensos."
    return ""


# ---------- laboratorio extremo ----------

RETOS = {  # nombre: (horas por día, esfuerzo 1-10, días seguidos)
    "Concentración de 7 días (5 h diarias)": (5.0, 6, 7),
    "Gran Vuelta: 21 etapas": (4.5, 7, 21),
    "Everesting (un día de 12 horas)": (12.0, 7, 1),
    "30 días sin descansar": (2.5, 7, 30),
    "Semana de 40 horas": (5.7, 6, 7),
    "Dos semanas a tope": (3.0, 9, 14),
}
SOBRECARGA = 1.3      # fatiga 30 % por encima del fitness
DIAS_DESPUES = 42     # recuperación que se simula tras el reto


def laboratorio(modelo_gemelo, horas_semana, horas_dia, esfuerzo, dias):
    """Somete al gemelo a un reto y simula las 6 semanas siguientes.

    El modelo de fitness y fatiga por sí solo diría que entrenar más siempre
    mejora. Por eso se añaden dos reglas ilustrativas: el cuerpo solo aprovecha
    la carga hasta cierto límite, y cada día en sobrecarga acumula un "estrés"
    que, pasado un umbral, resta rendimiento y tarda semanas en irse.
    """
    habitual = horas_semana * 55 / 7
    carga_reto = carga_de_actividad(horas_dia * 60, esfuerzo)
    previos = 14  # días normales antes del reto, para ver el contraste
    suaves = 7 if carga_reto > habitual * 1.2 else 0  # semana suave solo tras un reto duro
    cargas = ([habitual] * previos + [carga_reto] * dias
              + [habitual * 0.4] * suaves + [habitual] * (DIAS_DESPUES - suaves))

    # Para ganar fitness, lo que pase de ~1,8 veces lo habitual casi no cuenta
    margen = habitual * 0.8
    aprovechada = [habitual + margen * np.tanh((c - habitual) / margen) if c > habitual else c
                   for c in cargas]
    tau_f, tau_a = modelo_gemelo["tau_fitness"], modelo_gemelo["tau_fatiga"]
    fitness = _series(aprovechada, tau_f, tau_a, habitual)[0]
    fatiga = _series(cargas, tau_f, tau_a, habitual)[1]
    ratio = fatiga / np.maximum(fitness, 1)
    lentitud = tau_a / 7  # quien recupera lento sufre más

    estres, dano, rendimiento, historia_estres = 0.0, 0.0, [], []
    for f, r in zip(fitness, ratio):
        if r > SOBRECARGA:
            estres += (r - SOBRECARGA) * lentitud
        else:
            estres *= 1 - 0.12 / lentitud
        # Un estrés muy alto deja una huella que se borra despacio
        dano = max(dano * (1 - 0.02 / lentitud), min(0.25, max(0.0, estres - 6) * 0.01))
        perdida = min(0.4, max(0.0, estres - 1.5) * 0.02 + dano)
        historia_estres.append(estres)
        rendimiento.append(f * (1 - perdida))
    rendimiento = np.array(rendimiento)
    # Comparación: qué habría pasado sin hacer el reto (entrenando normal)
    relativo = (rendimiento / habitual - 1) * 100

    fin = previos + dias
    recuperado = next(
        (i - fin + 1 for i in range(fin, len(cargas))
         if ratio[i] <= 1.05 and historia_estres[i] <= 1.5),
        None,
    )
    rojos = int((ratio[previos:] > SOBRECARGA).sum())
    pico_estres = max(historia_estres)
    if pico_estres > 6:
        veredicto = ("rojo", "Tu gemelo se rompió")
    elif pico_estres > 1.5:
        veredicto = ("amarillo", "Tu gemelo aguantó, pero pagó un precio")
    else:
        veredicto = ("verde", "Tu gemelo lo asimiló bien")

    return {
        "veredicto": veredicto,
        "carga_diaria": carga_reto,
        "veces_normal": carga_reto / habitual,
        "dias_rojos": rojos,
        "recuperacion": recuperado,
        "caida_maxima": min(0.0, float(relativo[previos:].min())),
        "cambio_final": float(relativo[-1]),
        "dia": [i - previos + 1 for i in range(len(cargas))],
        "fitness": fitness, "fatiga": fatiga, "rendimiento": rendimiento,
        "dias_reto": dias,
    }


def simular(modelo_gemelo, actividades, horas_semana, sesion_hoy, dias=14, hoy=None):
    """Compara tres decisiones para hoy y proyecta los próximos días."""
    fechas, cargas, habitual = historial(actividades, horas_semana, hoy)
    semana_tipo = np.array([0, 1.7, 0.8, 1.5, 0, 2.2, 0.8])  # reparto lunes a domingo
    hoy = hoy or date.today()
    siguientes = [habitual * semana_tipo[(hoy + timedelta(days=i)).weekday()]
                  for i in range(1, dias)]

    opciones = {f"Hacer: {sesion_hoy}": SESIONES_HOY[sesion_hoy]}
    for nombre in ("Rodaje suave (60 min)", "Descanso"):
        if nombre != sesion_hoy:
            opciones[f"Cambiar por: {nombre}"] = SESIONES_HOY[nombre]

    resultados = {}
    for nombre, carga_hoy in opciones.items():
        total = cargas + [carga_hoy] + siguientes
        fitness, fatiga = _series(total, modelo_gemelo["tau_fitness"],
                                  modelo_gemelo["tau_fatiga"], habitual)
        n = len(cargas)
        ratio = fatiga[n:] / np.maximum(fitness[n:], 1)
        resultados[nombre] = {
            "forma": fitness[n:] - fatiga[n:],
            "frescura_manana": float(fitness[n] - fatiga[n]),
            "ratio_manana": float(ratio[0]),
            "fitness_final": float(fitness[-1]),
        }
    # Recuperación: días hasta que casi no se nota la diferencia con haber descansado
    descanso = resultados.get("Cambiar por: Descanso") or resultados["Hacer: Descanso"]
    for r in resultados.values():
        diferencia = descanso["forma"] - r["forma"]
        r["dias_recuperar"] = next((i for i, d in enumerate(diferencia) if d < 8), None)
    fitness, fatiga = _series(cargas, modelo_gemelo["tau_fitness"],
                              modelo_gemelo["tau_fatiga"], habitual)
    return resultados, float(fatiga[-1] / max(fitness[-1], 1))
