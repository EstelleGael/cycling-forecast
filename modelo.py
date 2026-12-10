"""Simulación Monte Carlo, modelo predictivo y escenarios (módulos 1 a 4)."""
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, roc_auc_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

OBJETIVOS = [3.5, 3.8, 4.0, 4.2, 4.5]
HORIZONTES = [8, 12, 24, 52]  # semanas
NIVELES = ["principiante", "intermedio", "avanzado"]
MEJORA_BASE = {"principiante": 0.10, "intermedio": 0.06, "avanzado": 0.03}  # en 26 semanas
HORAS_MAX_UTILES = 20  # a partir de aquí, más horas no suman en la simulación
RUIDO = 0.035          # variabilidad individual en 26 semanas
IMC_MINIMO = 20        # no se propone bajar de peso por debajo de este IMC

ESCENARIOS = [
    # nombre, horas extra, cambio de peso (kg)
    ("Actual", 0, 0),
    ("+2 horas", 2, 0),
    ("+4 horas", 4, 0),
    ("-2 kg", 0, -2),
    ("-4 kg", 0, -4),
    ("+2 horas y -2 kg", 2, -2),
]


def pct(p):
    """Evita mostrar 0 % o 100 % como si fueran certezas."""
    if p >= 1:
        return "Ya logrado"
    if p > 0.99:
        return ">99 %"
    if p < 0.01:
        return "<1 %"
    return f"{p * 100:.0f} %"


def mejora_esperada(edad, horas, semanas, nivel, experiencia):
    """Mejora relativa de FTP esperada según las reglas de la simulación."""
    base = pd.Series(np.atleast_1d(nivel)).map(MEJORA_BASE).to_numpy()
    t = np.asarray(semanas) / 26
    factor_experiencia = np.clip(1.15 - 0.05 * np.asarray(experiencia), 0.65, 1.15)
    return (
        base * factor_experiencia * np.sqrt(t)  # rendimientos decrecientes
        + 0.006 * (np.minimum(horas, HORAS_MAX_UTILES) - 8) * np.sqrt(t)
        - 0.0008 * (np.asarray(edad) - 35) * np.sqrt(t)
    )


def simular_poblacion(n=10_000, semilla=42):
    """Genera n ciclistas y simula cuánto mejora su FTP."""
    rng = np.random.default_rng(semilla)

    nivel = rng.choice(NIVELES, size=n, p=[0.40, 0.40, 0.20])
    edad = rng.integers(18, 66, size=n)
    peso = rng.normal(73, 9, size=n).clip(48, 110)
    horas = rng.gamma(shape=5, scale=1.8, size=n).clip(2, 25)
    semanas = rng.integers(8, 53, size=n)
    experiencia = rng.gamma(shape=2, scale=2, size=n).clip(0, 25)

    wkg_medio = pd.Series(nivel).map(
        {"principiante": 2.5, "intermedio": 3.2, "avanzado": 4.0}
    ).to_numpy()
    wkg_inicial = rng.normal(wkg_medio, 0.35).clip(1.5, 5.5)
    ftp_inicial = wkg_inicial * peso

    mejora = (
        mejora_esperada(edad, horas, semanas, nivel, experiencia)
        + rng.normal(0, RUIDO, size=n) * np.sqrt(semanas / 26)
    )
    ftp_final = ftp_inicial * (1 + mejora)

    return pd.DataFrame({
        "edad": edad,
        "peso": peso,
        "ftp_inicial": ftp_inicial,
        "horas_semana": horas,
        "semanas": semanas,
        "experiencia": experiencia,
        "nivel": nivel,
        "ftp_final": ftp_final,
        "wkg_inicial": wkg_inicial,
        "wkg_final": ftp_final / peso,
        "mejora_pct": mejora * 100,
        "ganancia_ftp": ftp_final - ftp_inicial,
    })


def _variables(wkg, objetivo, edad, horas, semanas, nivel, experiencia):
    """Variables del modelo. La principal es la mejora relativa que hace falta,
    escalada por el tiempo disponible."""
    nivel = np.asarray(nivel)
    s = np.sqrt(np.asarray(semanas) / 26)
    return np.column_stack(np.broadcast_arrays(
        (objetivo / wkg - 1) / s,
        np.minimum(horas, HORAS_MAX_UTILES),
        edad,
        np.minimum(experiencia, 10),
        (nivel == "principiante").astype(float),
        (nivel == "avanzado").astype(float),
    ))


def entrenar(df):
    """Una sola regresión logística para cualquier objetivo de W/kg.

    Cada ciclista se evalúa contra varios objetivos, así la probabilidad
    siempre baja al subir la meta. La separación train/test es por ciclista.
    """
    train, test = train_test_split(df, test_size=0.2, random_state=42)

    def preparar(d):
        X, y = [], []
        for objetivo in OBJETIVOS:
            X.append(_variables(
                d["wkg_inicial"].to_numpy(), objetivo, d["edad"].to_numpy(),
                d["horas_semana"].to_numpy(), d["semanas"].to_numpy(),
                d["nivel"].to_numpy(), d["experiencia"].to_numpy(),
            ))
            y.append((d["wkg_final"] >= objetivo).to_numpy())
        return np.vstack(X), np.concatenate(y)

    X_train, y_train = preparar(train)
    X_test, y_test = preparar(test)

    modelo = make_pipeline(StandardScaler(), LogisticRegression(C=10, max_iter=1000))
    modelo.fit(X_train, y_train)

    # Las métricas se miden solo en casos aún no logrados (los otros son triviales)
    pendiente = X_test[:, 0] > 0
    prob = modelo.predict_proba(X_test[pendiente])[:, 1]
    metricas = {
        "auc": roc_auc_score(y_test[pendiente], prob),
        "accuracy": accuracy_score(y_test[pendiente], prob >= 0.5),
    }
    return modelo, metricas


def probabilidad(modelo, a, objetivo, d_horas=0, d_peso=0, semanas=None):
    """a: diccionario con el perfil del atleta.

    a["factor_plan"] indica cuánto aprovecha el plan el tiempo disponible
    (1 = plan de referencia); se traduce en semanas efectivas de entrenamiento.
    """
    wkg = a["ftp"] / (a["peso"] + d_peso)
    if wkg >= objetivo:
        return 1.0
    X = _variables(
        wkg, objetivo, a["edad"], a["horas"] + d_horas,
        (semanas or a["semanas"]) * a.get("factor_plan", 1.0),
        a["nivel"], a["experiencia"],
    )
    return float(modelo.predict_proba(X)[0, 1])


def dificultad(mejora_pct):
    if mejora_pct <= 0:
        return "Objetivo ya alcanzado"
    if mejora_pct < 5:
        return "Baja"
    if mejora_pct < 10:
        return "Moderada"
    if mejora_pct < 20:
        return "Alta"
    return "Muy alta"


def diagnostico(modelo, a):
    ftp_objetivo = a["objetivo"] * a["peso"]
    faltan = max(ftp_objetivo - a["ftp"], 0)
    mejora_pct = faltan / a["ftp"] * 100
    return {
        "wkg": a["ftp"] / a["peso"],
        "ftp_objetivo": ftp_objetivo,
        "watts_faltantes": faltan,
        "mejora_pct": mejora_pct,
        "dificultad": dificultad(mejora_pct),
        "probabilidad": probabilidad(modelo, a, a["objetivo"]),
        "realista": objetivo_realista(modelo, a),
    }


def objetivo_realista(modelo, a):
    """Mayor objetivo por encima del nivel actual con al menos 50 % de éxito."""
    wkg = a["ftp"] / a["peso"]
    mejor = None
    for objetivo in np.arange(np.ceil(wkg * 20) / 20, 8.0, 0.05):
        if objetivo <= wkg:
            continue
        if probabilidad(modelo, a, objetivo) < 0.5:
            break
        mejor = float(objetivo)
    return mejor


def peso_saludable(a, d_peso):
    """¿Es razonable proponer este cambio de peso a este atleta?"""
    if d_peso >= 0:
        return True
    imc = (a["peso"] + d_peso) / (a["estatura"] / 100) ** 2
    return a["edad"] >= 18 and imc >= IMC_MINIMO


def escenarios(modelo, a):
    filas = []
    for nombre, d_horas, d_peso in ESCENARIOS:
        if not peso_saludable(a, d_peso):
            continue
        # Los escenarios de peso suponen que el FTP se mantiene
        p = probabilidad(modelo, a, a["objetivo"], d_horas, d_peso)
        filas.append({"escenario": nombre, "probabilidad": p})
    tabla = pd.DataFrame(filas)
    tabla["diferencia"] = tabla["probabilidad"] - tabla["probabilidad"].iloc[0]
    return tabla


def mejor_accion(tabla):
    """Devuelve la fila del mejor escenario, o None si ninguno aporta."""
    mejor = tabla.loc[tabla["diferencia"].idxmax()]
    return mejor if mejor["diferencia"] >= 0.01 else None


def comparar_objetivos(modelo, a):
    return pd.DataFrame({
        "objetivo": OBJETIVOS,
        "probabilidad": [probabilidad(modelo, a, o) for o in OBJETIVOS],
    })


def pronostico_ftp(a, n=3000, semilla=7):
    """Monte Carlo del FTP semana a semana: percentiles 10, 50 y 90."""
    rng = np.random.default_rng(semilla)
    semanas = np.arange(0, a["semanas"] + 1)
    efectivas = semanas * a.get("factor_plan", 1.0)
    esperada = np.array([
        mejora_esperada(a["edad"], a["horas"], s, a["nivel"], a["experiencia"])[0]
        for s in efectivas
    ])
    z = rng.normal(0, 1, size=(n, 1))  # cada simulación es un "tipo de respuesta"
    ftp = a["ftp"] * (1 + esperada + z * RUIDO * np.sqrt(efectivas / 26))
    p10, p50, p90 = np.percentile(ftp, [10, 50, 90], axis=0)
    return pd.DataFrame({"semana": semanas, "p10": p10, "p50": p50, "p90": p90})
