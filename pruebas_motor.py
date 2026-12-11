"""Pruebas del motor del gemelo con casos de respuesta conocida.

Ejecutar:  python pruebas_motor.py
"""
from datetime import date, timedelta

import numpy as np

import motor

HOY = date(2026, 6, 1)


def actividades(dias=200, minutos=90, esfuerzo=6, cada=2, semilla=1):
    rng = np.random.default_rng(semilla)
    return [{"fecha": (HOY - timedelta(days=i)).isoformat(),
             "minutos": float(minutos * rng.uniform(0.6, 1.4)),
             "esfuerzo": int(np.clip(esfuerzo + rng.integers(-2, 3), 1, 10))}
            for i in range(1, dias, cada)]


def pruebas_sinteticas(estado, r_real, n, ruido, semilla=3):
    """FTP generado con el propio modelo y un r conocido, cada ~3 semanas."""
    rng = np.random.default_rng(semilla)
    fechas = sorted(estado["ctl_serie"])[-n * 21::21][:n]
    c0 = estado["ctl_serie"][fechas[0]]
    return [(d, 250 * (1 + r_real * (motor.g(estado["ctl_serie"][d]) - motor.g(c0)))
             * (1 + rng.normal(0, ruido))) for d in fechas]


def prueba_ema():
    assert np.allclose(motor.ema([50] * 30, 42, 50), 50), "carga constante: no debe moverse"
    paso = motor.ema([100] * 42, 42, 0)[-1]
    assert abs(paso - 100 * (1 - (1 - 1 / 42) ** 42)) < 1e-9
    assert 60 < paso < 66, "tras una constante de tiempo debe llegar a ~63 %"


def prueba_recupera_respuesta_conocida():
    est = motor.estado_inicial(actividades(cada=1, esfuerzo=6) + actividades(cada=1, minutos=40),
                               8, HOY, dias=400)
    # fitness que cambia: mezcla de bloques
    obs = pruebas_sinteticas(est, 1.3, 12, 0.005)
    a = motor.ajustar(obs, est)
    assert a["personal"] and a["pruebas"] >= 6
    print(f"   r real 1.3 -> estimado {a['r']:.2f} ± {a['r_sd']:.2f} (a priori 1.00 ± 0.30)")
    assert a["r_sd"] < motor.R_PRIOR[1], "con datos la incertidumbre debe bajar"
    assert a["r"] > 1.0 and abs(a["r"] - 1.3) < 2.5 * a["r_sd"], "debe moverse hacia el valor real"


def prueba_sin_datos_manda_el_a_priori():
    est = motor.estado_inicial([], 8, HOY)
    a = motor.ajustar([], est)
    assert (a["r"], a["r_sd"], a["personal"]) == (*motor.R_PRIOR, False)
    v = motor.validar([], est)
    assert v["estado"] == "sin_datos"
    c = motor.confiabilidad(est, a, v, HOY)
    assert c["avisos"], "debe avisar que faltan datos"


def prueba_pocas_pruebas_no_es_concluyente():
    est = motor.estado_inicial(actividades(), 8, HOY)
    obs = pruebas_sinteticas(est, 1.2, 4, 0.01)
    assert motor.validar(obs, est)["estado"] in ("no_concluyente", "sin_datos")


def prueba_validacion_con_senal_y_sin_senal():
    est = motor.estado_inicial(actividades(cada=1, esfuerzo=6), 8, HOY, dias=400)
    con = motor.validar(pruebas_sinteticas(est, 1.5, 14, 0.004), est)
    print(f"   con señal: {con['estado']} MAE modelo {con['mae_modelo']:.2f} % "
          f"vs base {con['mae_base']:.2f} %, cobertura {con['cobertura']:.0f} %")
    # FTP que no depende de la carga: el modelo no debe presentarse como mejor
    rng = np.random.default_rng(5)
    fechas = sorted(est["ctl_serie"])[-14 * 21::21][:14]
    plano = [(d, 250 * (1 + rng.normal(0, 0.03))) for d in fechas]
    sin = motor.validar(plano, est)
    print(f"   sin señal: {sin['estado']} MAE modelo {sin['mae_modelo']:.2f} % vs base {sin['mae_base']:.2f} %")
    assert con["estado"] == "supera_al_base"
    assert sin["estado"] != "supera_al_base" or sin["mae_modelo"] > 0.9 * sin["mae_base"]


def prueba_escenarios():
    est = motor.estado_inicial(actividades(), 8, HOY)
    a = motor.ajustar([], est)
    copia = dict(est)
    defs = [("A", 10, 0.68, 1), ("B", 8, 0.80, 2), ("C", 9, 0.72, 1), ("D", 4, 0.62, 2)]
    res = motor.comparar(defs, 8, est, a, 250, 70, dia_carrera=40)
    assert est.keys() == copia.keys() and est["ctl"] == copia["ctl"], "el estado no debe cambiar"
    for r in res:
        assert np.all(r["p10"] <= r["p50"]) and np.all(r["p50"] <= r["p90"])
    ancho = res[0]["p90"] - res[0]["p10"]
    assert ancho.max() > ancho[0], "con un cambio de carga grande, la incertidumbre crece"
    assert res[0]["ctl"][-1] > res[3]["ctl"][-1], "más volumen -> más fitness que mantenimiento"
    assert res[0]["ftp_final"][1] > res[3]["ftp_final"][1]
    # dos escenarios idénticos dan resultados idénticos (mismo estado inicial)
    gemelos = motor.comparar([("X", 8, 0.7, 1), ("Y", 8, 0.7, 1)], 6, est, a, 250)
    assert np.allclose(gemelos[0]["p50"], gemelos[1]["p50"])
    assert all("compatibilidad" in r for r in res)


def prueba_descanso_total_da_error():
    est = motor.estado_inicial([], 8, HOY)
    try:
        motor.escenario("x", 8, 0.7, 7, 4, est, motor.ajustar([], est), 250)
    except ValueError:
        return
    raise AssertionError("debía fallar sin días de entreno")


def prueba_semanas_de_descarga():
    c = motor.plan_diario(10, 0.7, 1, 8, HOY)
    semanas = np.array(c).reshape(8, 7).sum(axis=1)
    assert np.isclose(semanas[3], semanas[0] * 0.6) and np.isclose(semanas[7], semanas[0])
    assert np.isclose(semanas[0], 10 * 100 * 0.7 ** 2)


if __name__ == "__main__":
    for nombre, f in sorted(globals().items()):
        if nombre.startswith("prueba_"):
            f()
            print("ok ", nombre)
    print("Todas las pruebas pasaron")
