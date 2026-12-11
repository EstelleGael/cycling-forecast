"""Motor matemático del gemelo digital (sin interfaz).

Un solo modelo, interpretable y con un único parámetro individual:

    carga diaria  ->  CTL (fitness, media móvil exponencial de 42 días)
                      ATL (fatiga,  media móvil exponencial de 7 días)
    FTP(t) = FTP_ref · (1 + r · [g(CTL_t) − g(CTL_ref)])        g(c) = GMAX · (1 − e^(−c/CREF))

`r` es la respuesta individual al entrenamiento (1 = ciclista promedio del modelo).
Se estima con las pruebas de FTP de la persona (regresión bayesiana con un
a priori N(1, 0,3²)), de modo que con pocos datos manda el a priori y con muchos
mandan los datos. Un solo parámetro limita el sobreajuste.

Los supuestos GMAX, CREF y el a priori NO se han calibrado con datos reales de
atletas: son supuestos del modelo. La validación hacia delante (`validar`) dice,
con los datos de cada persona, si el modelo mejora a "mi FTP seguirá igual".
"""
from datetime import date, timedelta

import numpy as np

import gemelo

TAU_FITNESS = 42.0
TAU_FATIGA = 7.0
GMAX = 0.25           # ganancia máxima de FTP atribuible al fitness (25 %)
CREF = 80.0           # escala de saturación del fitness (TSS/día)
R_PRIOR = (1.0, 0.3)  # media y desviación del a priori de la respuesta individual
SIGMA_MEDIDA = 0.03   # error relativo supuesto al medir el FTP (3 %)
PRUEBAS_MINIMAS = 6   # pruebas necesarias para que la validación sea concluyente
MUESTRAS = 400
DESCARGA_CADA = 4     # una de cada 4 semanas es de descarga (60 % de la carga)

# peso de cada día (lunes..domingo) y orden en que se quitan días para descansar
PESOS_DIA = [1.0, 1.1, 0.8, 1.1, 0.6, 1.8, 1.2]
ORDEN_DESCANSO = [0, 4, 2, 1, 3, 6, 5]


# ---------- carga, fitness y fatiga ----------

def g(ctl):
    """Cuánto FTP aporta un nivel de fitness (saturante: cada vez cuesta más)."""
    return GMAX * (1 - np.exp(-np.asarray(ctl, dtype=float) / CREF))


def ema(cargas, tau, inicio):
    """Media móvil exponencial diaria. Si la carga es constante, no se mueve."""
    salida, valor = [], float(inicio)
    for c in cargas:
        valor += (c - valor) / tau
        salida.append(valor)
    return np.array(salida)


def estado_inicial(actividades, horas_semana, hoy=None, dias=120, tau_fitness=TAU_FITNESS,
                   tau_fatiga=TAU_FATIGA):
    """CTL y ATL de hoy a partir del historial, y de dónde salen los datos."""
    hoy = hoy or date.today()
    fechas, cargas, habitual = gemelo.historial(actividades, horas_semana,
                                                hoy + timedelta(days=1), dias)
    ctl = ema(cargas, tau_fitness, habitual)
    atl = ema(cargas, tau_fatiga, habitual)
    n = len(actividades)
    return {
        "ctl": float(ctl[-1]), "atl": float(atl[-1]), "hoy": hoy,
        "fechas": fechas, "ctl_serie": dict(zip(fechas, ctl)),
        "actividades": n,
        "origen": ("estimado: minutos y esfuerzo percibido de tus actividades del Club"
                   if n else "supuesto: tus horas por semana declaradas (aún sin actividades)"),
        "ultimo_dato": (max(date.fromisoformat(a["fecha"]) for a in actividades) if n else None),
    }


# ---------- aprender la respuesta individual ----------

def _puntos(pruebas, ctl_serie):
    """Pruebas de FTP ordenadas, con el fitness de ese día. Descarta las que quedan fuera."""
    por_dia = {}
    for fecha, ftp in pruebas:
        if ftp and ftp > 0:
            por_dia[fecha] = float(ftp)  # si hay dos el mismo día, vale la última
    return [(d, f, float(ctl_serie[d])) for d, f in sorted(por_dia.items()) if d in ctl_serie]


def _posterior(deltas_g, ys, sigma):
    """Posterior gaussiano conjugado de r en  y = r·Δg + ruido."""
    media0, sd0 = R_PRIOR
    x, y = np.asarray(deltas_g, dtype=float), np.asarray(ys, dtype=float)
    # el nivel de FTP de cada persona es libre: solo cuentan los cambios entre pruebas
    x, y = x - x.mean(), y - y.mean()
    precision = 1 / sd0 ** 2 + float(x @ x) / sigma ** 2
    media = (media0 / sd0 ** 2 + float(x @ y) / sigma ** 2) / precision
    return float(media), float(precision ** -0.5)


def ajustar(pruebas, estado):
    """Respuesta individual `r` con su incertidumbre. Sin pruebas devuelve el a priori."""
    pts = _puntos(pruebas, estado["ctl_serie"])
    resultado = {"r": R_PRIOR[0], "r_sd": R_PRIOR[1], "sigma": SIGMA_MEDIDA,
                 "pruebas": len(pts), "personal": False}
    if len(pts) < 2:
        return resultado
    x = np.array([float(g(c)) for _, _, c in pts])
    ftps = np.array([f for _, f, _ in pts])
    y = ftps / ftps.mean() - 1
    media, sd = _posterior(x, y, SIGMA_MEDIDA)
    if len(pts) >= 5:  # con datos suficientes, el ruido se ajusta a lo observado
        residuos = (y - y.mean()) - media * (x - x.mean())
        propio = float(np.sqrt(np.sum(residuos ** 2) / (len(y) - 2)))
        sigma = max(0.02, float(np.sqrt((3 * SIGMA_MEDIDA ** 2 + len(y) * propio ** 2)
                                        / (3 + len(y)))))
        media, sd = _posterior(x, y, sigma)
        resultado["sigma"] = sigma
    resultado.update(r=max(media, 0.0), r_sd=sd, personal=True)
    return resultado


# ---------- validación hacia delante ----------

def validar(pruebas, estado):
    """Predice cada prueba solo con lo anterior y compara con "el FTP no cambia".

    Devuelve errores (en %), sesgo, cobertura del intervalo del 80 % y un estado:
    sin_datos | no_concluyente | supera_al_base | no_supera_al_base.
    """
    pts = _puntos(pruebas, estado["ctl_serie"])
    vacio = {"n": len(pts), "n_validadas": 0, "estado": "sin_datos",
             "mae_modelo": None, "mae_base": None, "mae_promedio": None,
             "sesgo": None, "cobertura": None}
    if len(pts) < 3:
        return vacio
    e_modelo, e_base, e_prior, dentro = [], [], [], []
    for i in range(2, len(pts)):
        ajuste = ajustar([(d, f) for d, f, _ in pts[:i]], estado)
        d, real, c = pts[i]
        _, ultimo, c_ultimo = pts[i - 1]
        dg = float(g(c) - g(c_ultimo))
        pred = ultimo * (1 + ajuste["r"] * dg)
        e_modelo.append((pred - real) / real * 100)
        e_base.append((ultimo - real) / real * 100)
        e_prior.append((ultimo * (1 + R_PRIOR[0] * dg) - real) / real * 100)
        sd = ultimo * np.sqrt(2 * ajuste["sigma"] ** 2 + (dg * ajuste["r_sd"]) ** 2)
        dentro.append(abs(pred - real) <= 1.2816 * sd)
    mae = lambda e: float(np.mean(np.abs(e)))  # noqa: E731
    resultado = {"n": len(pts), "n_validadas": len(e_modelo),
                 "mae_modelo": mae(e_modelo), "mae_base": mae(e_base),
                 "mae_promedio": mae(e_prior), "sesgo": float(np.mean(e_modelo)),
                 "cobertura": float(np.mean(dentro) * 100)}
    if len(e_modelo) < PRUEBAS_MINIMAS - 2:
        resultado["estado"] = "no_concluyente"
    elif resultado["mae_modelo"] < resultado["mae_base"]:
        resultado["estado"] = "supera_al_base"
    else:
        resultado["estado"] = "no_supera_al_base"
    return resultado


# ---------- planes hipotéticos ----------

def plan_diario(horas, intensidad, descanso, semanas, inicio):
    """TSS de cada día. TSS semanal = horas · 100 · IF². Nada se guarda ni se modifica."""
    por_semana = horas * 100 * intensidad ** 2
    quitar = set(ORDEN_DESCANSO[:int(descanso)])
    pesos = np.array([0.0 if d in quitar else p for d, p in enumerate(PESOS_DIA)])
    if pesos.sum() == 0:
        return []
    pesos = pesos / pesos.sum()
    cargas = []
    for s in range(semanas):
        # la última semana no es de descarga, para comparar planes al final de un bloque de carga
        factor = 0.6 if (s + 1) % DESCARGA_CADA == 0 and s < semanas - 1 else 1.0
        for d in range(7):
            dia_semana = (inicio + timedelta(days=s * 7 + d)).weekday()  # 0 = lunes
            cargas.append(por_semana * factor * pesos[dia_semana])
    return cargas


def simular(estado, ajuste, ftp0, cargas, peso=None, semilla=7,
            tau_fitness=TAU_FITNESS, tau_fatiga=TAU_FATIGA):
    """Evolución de un plan desde el estado inicial. Devuelve bandas semanales del FTP.

    Todos los escenarios parten del mismo `estado`: así la comparación es válida.
    """
    ctl = ema(cargas, tau_fitness, estado["ctl"])
    atl = ema(cargas, tau_fatiga, estado["atl"])
    dg = g(ctl) - g(estado["ctl"])
    rng = np.random.default_rng(semilla)
    r = np.clip(rng.normal(ajuste["r"], ajuste["r_sd"], MUESTRAS), 0, None)
    ruido = rng.normal(0, ajuste["sigma"], MUESTRAS)
    ftp = ftp0 * (1 + np.outer(r, dg) + ruido[:, None])  # lo que medirías en una prueba
    semanas = len(cargas) // 7
    fin = [7 * (s + 1) - 1 for s in range(semanas)]
    p10, p50, p90 = np.percentile(ftp[:, fin], [10, 50, 90], axis=0)
    return {
        "semana": list(range(1, semanas + 1)), "p10": p10, "p50": p50, "p90": p90,
        "ctl": ctl, "atl": atl, "tsb": ctl - atl, "ftp_dia_p50": np.median(ftp, axis=0),
        "ftp_final": (float(p10[-1]), float(p50[-1]), float(p90[-1])),
        "wkg_final": None if not peso else tuple(float(v) / peso for v in (p10[-1], p50[-1], p90[-1])),
        "carga_total": float(np.sum(cargas)),
        "tsb_ultima_semana": float(np.mean((ctl - atl)[-7:])),
        "pico_fatiga": float(np.max(atl / np.maximum(ctl, 1))),
        # de dónde viene la incertidumbre al final (en vatios, 1 desviación típica)
        "sd_modelo": float(ftp0 * ajuste["r_sd"] * abs(dg[-1])),
        "sd_medida": float(ftp0 * ajuste["sigma"]),
        "ganancia_modelo": float(ftp0 * ajuste["r"] * dg[-1]),
    }


def compatibilidad(tsb):
    """Qué tal llegarías a la fecha de competencia según tu frescura (TSB)."""
    if tsb < -10:
        return "🟠 Llegarías cansado"
    if tsb > 25:
        return "🟡 Llegarías muy descansado (perderías forma)"
    return "🟢 Llegarías en buena frescura"


def escenario(nombre, horas, intensidad, descanso, semanas, estado, ajuste, ftp0, peso=None,
              tau_fitness=TAU_FITNESS, tau_fatiga=TAU_FATIGA):
    cargas = plan_diario(horas, intensidad, descanso, semanas, estado["hoy"])
    if not cargas:
        raise ValueError("Con ese número de días de descanso no queda ningún día de entreno.")
    r = simular(estado, ajuste, ftp0, cargas, peso, tau_fitness=tau_fitness,
                tau_fatiga=tau_fatiga)
    r.update(nombre=nombre, horas=horas, intensidad=intensidad, descanso=descanso)
    return r


def comparar(definiciones, semanas, estado, ajuste, ftp0, peso=None, dia_carrera=None,
             tau_fitness=TAU_FITNESS, tau_fatiga=TAU_FATIGA):
    """Simula cada definición (nombre, horas, IF, días de descanso) con el mismo estado."""
    resultados = []
    for nombre, horas, intensidad, descanso in definiciones:
        r = escenario(nombre, horas, intensidad, descanso, semanas, estado, ajuste, ftp0,
                      peso, tau_fitness, tau_fatiga)
        if dia_carrera is not None and 0 <= dia_carrera < len(r["tsb"]):
            r["tsb_carrera"] = float(r["tsb"][dia_carrera])
            r["ftp_carrera"] = float(r["ftp_dia_p50"][dia_carrera])
            r["compatibilidad"] = compatibilidad(r["tsb_carrera"])
        resultados.append(r)
    return resultados


# ---------- calidad de los datos ----------

def confiabilidad(estado, ajuste, validacion, hoy=None):
    """Qué tan fiable es el pronóstico, separando las causas de la incertidumbre."""
    hoy = hoy or date.today()
    antig = (hoy - estado["ultimo_dato"]).days if estado["ultimo_dato"] else None
    avisos = []
    if not ajuste["personal"]:
        avisos.append("Sin pruebas de FTP tuyas suficientes (mínimo 2 registros en **Progreso**): "
                      "el rango usa el promedio del modelo, que son supuestos y no datos reales.")
    if estado["actividades"] < 10:
        avisos.append("Pocas actividades en el **Club**: tu fitness y fatiga de hoy son una estimación gruesa.")
    if antig is not None and antig > 14:
        avisos.append(f"Tu última actividad registrada es de hace {antig} días: los datos están desactualizados.")
    est = validacion["estado"]
    if est == "sin_datos":
        avisos.append("Validación: sin datos suficientes (se necesitan al menos 3 pruebas de FTP).")
    elif est == "no_concluyente":
        avisos.append(f"Validación: **no concluyente** ({validacion['n_validadas']} predicciones "
                      f"comprobadas; hacen falta {PRUEBAS_MINIMAS - 2}).")
    elif est == "no_supera_al_base":
        avisos.append("Validación: con tus datos el modelo **no mejora** a suponer que tu FTP no cambia. "
                      "Tómalo solo como referencia.")
    return {"antiguedad": antig, "avisos": avisos}


def explicar(r, ajuste, estado, validacion, ftp0):
    """Texto de "¿Por qué el gemelo predice esto?" para un escenario."""
    p10, p50, p90 = r["ftp_final"]
    fuente = (f"aprendida de tus {ajuste['pruebas']} pruebas de FTP" if ajuste["personal"]
              else "tomada del promedio del modelo (aún sin pruebas tuyas suficientes)")
    lineas = [
        f"**Qué cambia:** tu fitness pasa de {estado['ctl']:.0f} a {r['ctl'][-1]:.0f} "
        f"(cada punto es una carga diaria promedio de ese nivel).",
        f"**Cómo se traduce en FTP:** respuesta individual r = {ajuste['r']:.2f} "
        f"(±{ajuste['r_sd']:.2f}), {fuente}. Aporta {r['ganancia_modelo']:+.0f} W sobre tus "
        f"{ftp0:.0f} W.",
        f"**Resultado:** {p50:.0f} W (rango del 80 %: {p10:.0f}–{p90:.0f} W).",
        f"**De dónde viene la incertidumbre:** {r['sd_modelo']:.1f} W por no conocer bien tu "
        f"respuesta y {r['sd_medida']:.1f} W por el error normal al medir el FTP.",
        f"**Datos usados:** {estado['actividades']} actividades ({estado['origen']}) y "
        f"{ajuste['pruebas']} pruebas de FTP.",
    ]
    return "\n\n".join(lineas) + ("\n\n*Importancia estadística no es causalidad: el modelo "
                                  "relaciona carga con FTP, no demuestra por qué mejoras.*")
