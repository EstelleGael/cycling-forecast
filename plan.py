"""Plan de entrenamiento día a día.

Fuentes de los principios (el plan completo de ningún equipo profesional es público):
- Sesiones publicadas de Tadej Pogačar, diseñadas con su entrenador Javier Sola
  (MyWhoosh / Cyclingnews, 2024): VO2max 4×3 min al 110 %, tempo 3×15 min al 80 %,
  sprints de 15 s dentro del fondo, cambios de ritmo y fuerza en gimnasio.
- Allen y Coggan, "Training and Racing with a Power Meter": zonas, TSS y test de 20 min.
- Friel, "The Cyclist's Training Bible": periodización por fases y semanas de descarga.
- Seiler: distribución polarizada (alrededor del 80 % del tiempo suave).
- Rønnestad: series cortas 30/15 y entrenamiento de fuerza para ciclistas.
Las progresiones y el reparto por día son una adaptación propia de esos principios.
"""
import tempfile
from pathlib import Path

import pandas as pd

DIAS = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]
OBJETIVOS_TIPO = ["Subir mi FTP", "Montaña", "Gran fondo", "Criterium"]

# días de entrenamiento según cuántos puede el ciclista (0 = lunes)
DIAS_DE_BICI = {3: [1, 3, 5], 4: [1, 3, 5, 6], 5: [1, 2, 3, 5, 6], 6: [1, 2, 3, 4, 5, 6]}
DIA_LARGO = 5  # sábado

# Cada tipo: progresión de (repeticiones, minutos), % de FTP, descanso y nota
SESIONES = {
    "tempo": dict(nombre="Tempo", pasos=[(2, 12), (3, 10), (3, 12), (3, 15), (3, 18), (2, 30)],
                  zona=(0.76, 0.85), descanso=4, nota="Cadencia cómoda"),
    "sweetspot": dict(nombre="Sweet spot", pasos=[(3, 8), (3, 10), (3, 12), (3, 15), (2, 20), (3, 20)],
                      zona=(0.88, 0.94), descanso=5, nota="Exigente pero controlado"),
    "umbral": dict(nombre="Umbral", pasos=[(3, 6), (3, 8), (3, 10), (4, 10), (3, 15), (2, 20)],
                   zona=(0.95, 1.00), descanso=5, nota="Ritmo parejo, sin empezar demasiado fuerte"),
    "vo2": dict(nombre="VO2max", pasos=[(3, 3), (4, 3), (5, 3), (4, 4), (5, 4), (6, 4)],
                zona=(1.08, 1.12), descanso=4, nota="Cadencia alta (95-105 rpm)"),
    "torque": dict(nombre="Fuerza en bici (torque)", pasos=[(3, 4), (4, 4), (4, 5), (4, 6), (5, 6), (4, 8)],
                   zona=(0.78, 0.85), descanso=4,
                   nota="Cadencia baja (55-65 rpm), sentado. Detente si molesta la rodilla"),
    "cambios": dict(nombre="Cambios de ritmo", pasos=[(2, 10), (2, 12), (2, 15), (3, 12), (3, 15), (2, 20)],
                    zona=(0.82, 1.00), descanso=6,
                    nota="Alterna 2 min al 100 % y 3 min al 82 %, sin parar"),
    "cortas": dict(nombre="Series 30/15", pasos=[(2, 6), (3, 6), (3, 7), (3, 8), (3, 9), (4, 8)],
                   zona=(1.15, 1.25), descanso=3,
                   nota="30 s fuerte y 15 s suave durante cada bloque"),
    # Cada "serie" es 1 minuto: 15 s a tope y 45 s suaves
    "sprint": dict(nombre="Sprints", pasos=[(5, 1), (6, 1), (8, 1), (9, 1), (10, 1), (12, 1)],
                   zona=(0.85, 0.95), descanso=3,
                   nota="Sal desde baja velocidad y pedalea al máximo"),
}

# Sesión característica de cada perfil y sesión que trabaja cada punto débil
SESION_PERFIL = {"Sprinter": "sprint", "Puncheur": "cortas", "Escalador": "torque",
                 "Contrarrelojista": "umbral"}
SESION_DEBIL = {"5s": "sprint", "1min": "cortas", "5min": "vo2", "ftp": "umbral"}

# dos sesiones clave por fase: (Base, Construcción, Específico)
ENFOQUE = {
    "Subir mi FTP": [("sweetspot", "torque"), ("umbral", "vo2"), ("vo2", "cambios")],
    "Montaña": [("sweetspot", "torque"), ("umbral", "torque"), ("cambios", "vo2")],
    "Gran fondo": [("tempo", "sweetspot"), ("sweetspot", "umbral"), ("tempo", "cambios")],
    "Criterium": [("sweetspot", "cortas"), ("vo2", "cortas"), ("cortas", "vo2")],
}
CONSEJO_LARGA = {
    "Subir mi FTP": "Incluye 6 sprints de 15 s, uno cada 10 minutos",
    "Montaña": "Busca puertos o subidas largas, sin pasar de zona 2",
    "Gran fondo": "Practica comer y beber cada 20-30 minutos",
    "Criterium": "Incluye 6 sprints de 15 s saliendo de curvas",
}
FASES = ["Base", "Construcción", "Específico"]
INICIO_POR_NIVEL = {"principiante": 0, "intermedio": 1, "avanzado": 2}


def _duracion(minutos):
    h, m = divmod(int(round(minutos / 5) * 5), 60)
    if not h:
        return f"{m} min"
    return f"{h} h {m:02d}" if m else f"{h} h"


def _watts(ftp, bajo, alto):
    return f"{bajo * ftp:.0f}-{alto * ftp:.0f} W"


def _tss(minutos, intensidad):
    """TSS de Coggan: horas × intensidad² × 100."""
    return minutos / 60 * intensidad ** 2 * 100


def _sesion(titulo, minutos, pasos, tss, intensos=0, clave=False, bloques=()):
    return dict(titulo=titulo, minutos=minutos, pasos=pasos, tss=tss, intensos=intensos,
                clave=clave, bloques=list(bloques))


def _bloques_intervalos(tipo, reps, minutos, bajo, alto, descanso):
    """Pasos con tiempos y potencia, para exportar a Zwift y Garmin."""
    bloques = [("Calentamiento", 900, 0.50, 0.70, "calentar")]
    for i in range(reps):
        if tipo == "sprint":
            bloques += [("Sprint", 15, 1.50, 2.00, "activo"), ("Suave", 45, 0.40, 0.55, "descanso")]
        elif tipo == "cortas":
            for _ in range(int(minutos * 60 // 45)):
                bloques += [("Fuerte", 30, bajo, alto, "activo"), ("Suave", 15, 0.40, 0.55, "descanso")]
        else:
            bloques.append((f"Serie {i + 1}", minutos * 60, bajo, alto, "activo"))
        if i < reps - 1:
            bloques.append(("Descanso", descanso * 60, 0.40, 0.55, "descanso"))
    bloques.append(("Vuelta a la calma", 600, 0.40, 0.55, "enfriar"))
    return bloques


def _intervalos(tipo, paso, ftp, recorte=1.0):
    s = SESIONES[tipo]
    reps, minutos = s["pasos"][min(paso, len(s["pasos"]) - 1)]
    reps = max(2, round(reps * recorte))
    trabajo = reps * minutos
    descansos = (reps - 1) * s["descanso"]
    total = 15 + trabajo + descansos + 10
    bajo, alto = s["zona"]
    pasos = [
        f"Calentamiento: 15 min a {_watts(ftp, 0.50, 0.70)}",
        (f"{reps} sprints de 15 s a tope, cada uno seguido de 45 s suaves"
         if tipo == "sprint" else f"{reps} × {minutos} min a {_watts(ftp, bajo, alto)}"),
        (f"Recupera {s['descanso'] + 1} min suaves entre un sprint y otro" if tipo == "sprint"
         else f"Descanso entre series: {s['descanso']} min suaves"),
        s["nota"],
        f"Vuelta a la calma: 10 min a {_watts(ftp, 0.40, 0.55)}",
    ]
    tss = _tss(15, 0.6) + _tss(trabajo, (bajo + alto) / 2) + _tss(descansos, 0.5) + _tss(10, 0.5)
    return _sesion(s["nombre"], total, pasos, tss, intensos=trabajo, clave=True,
                   bloques=_bloques_intervalos(tipo, reps, minutos, bajo, alto, s["descanso"]))


def _test_ftp(ftp):
    pasos = [
        f"Calentamiento: 20 min a {_watts(ftp, 0.50, 0.70)}",
        "5 min fuertes y 10 min suaves",
        "20 min al máximo que puedas mantener de forma pareja",
        "Tu nuevo FTP = potencia media de esos 20 min × 0.95",
        "Vuelta a la calma: 10 min. Registra el resultado en la pestaña Progreso",
    ]
    bloques = [("Calentamiento", 1200, 0.50, 0.70, "calentar"),
               ("5 min fuertes", 300, 0.95, 1.05, "activo"),
               ("Suave", 600, 0.40, 0.55, "descanso"),
               ("20 min al maximo", 1200, 1.00, 1.10, "activo"),
               ("Vuelta a la calma", 600, 0.40, 0.55, "enfriar")]
    return _sesion("Test de FTP", 65, pasos, _tss(20, 0.6) + _tss(25, 0.9) + _tss(20, 0.5),
                   intensos=25, clave=True, bloques=bloques)


def _fondo(titulo, minutos, ftp, extra=None):
    pasos = [f"{_duracion(minutos)} en zona 2: {_watts(ftp, 0.56, 0.75)}",
             "Deberías poder conversar"]
    if extra:
        pasos.append(extra)
    return _sesion(titulo, minutos, pasos, _tss(minutos, 0.65),
                   bloques=[("Zona 2", round(minutos) * 60, 0.56, 0.75, "activo")])


def _gimnasio(fase):
    series = "3 × 10 con peso moderado" if fase == "Base" else "3 × 5 pesado y con buena técnica"
    return _sesion("Fuerza en gimnasio", 0, [
        f"Sentadilla, peso muerto y zancadas: {series}",
        "Plancha: 3 × 40 s",
        "Si no tienes experiencia, aprende la técnica con un entrenador",
    ], 0)


def sesiones_clave(tipo, fase, perfil=None):
    """Las dos sesiones intensas de la fase, adaptadas al perfil del ciclista.

    Base: se trabaja el punto débil (si se conoce por sus datos).
    Construcción y Específico: se potencia la especialidad.
    """
    primera, segunda = ENFOQUE[tipo][FASES.index(fase)]
    if not perfil:
        return [primera, segunda]
    especial = SESION_PERFIL.get(perfil["nombre"])
    if fase == "Base" and perfil["debil"]:
        especial = SESION_DEBIL[perfil["debil"]]
    if not especial:
        return [primera, segunda]
    if especial == primera:
        primera = segunda
    return [primera, especial]


def semana_de_entrenamiento(horas, fase_carga, fase, paso, ftp, nivel, dias, tipo, test=False,
                            perfil=None):
    """Devuelve {número_de_día: [sesiones]} para una semana."""
    dias_bici = DIAS_DE_BICI[dias]
    total = horas * 60
    claves = sesiones_clave(tipo, fase, perfil)

    if fase_carga == "Descarga":
        n_clave = 0
    elif fase_carga == "Puesta a punto" or nivel == "principiante" or horas < 5:
        n_clave = 1
    else:
        n_clave = 2
    # Con una sola sesión intensa, se alterna entre las dos semana a semana
    if n_clave == 1 and paso % 2:
        claves = claves[::-1]
    recorte = 0.6 if fase_carga == "Puesta a punto" else 1.0

    clave = []
    if test:
        clave.append(_test_ftp(ftp))
        n_clave = max(n_clave - 1, 0)
    # Con pocas horas, la progresión se detiene antes: cada sesión tiene un tope
    tope = max(70, total * 0.25)
    for nombre in claves[:n_clave]:
        escalon = paso
        sesion = _intervalos(nombre, escalon, ftp, recorte)
        while escalon > 0 and sesion["minutos"] > tope:
            escalon -= 1
            sesion = _intervalos(nombre, escalon, ftp, recorte)
        clave.append(sesion)
    # Las sesiones intensas no pueden ocupar casi toda la semana
    while len(clave) > 1 and sum(s["minutos"] for s in clave) > total * 0.65:
        clave.pop()
    if clave and clave[0]["minutos"] > total * 0.65 and not test:
        clave = [_intervalos(claves[0], 0, ftp, 0.6)]

    semana = {d: [] for d in range(7)}
    huecos = [d for d in (1, 3) if d in dias_bici]
    for dia, sesion in zip(huecos, clave):
        semana[dia].append(sesion)

    libres = [d for d in dias_bici if not semana[d]]
    resto = max(total - sum(s["minutos"] for s in clave), 0)
    parte_larga = 0.60 if tipo == "Gran fondo" else 0.48
    otros = [d for d in libres if d != DIA_LARGO]
    # La salida larga debe ser claramente más larga que cada rodaje
    parte_larga = max(parte_larga, 1.4 / (len(otros) + 1.4))
    if resto >= 30:
        larga =min(resto if not otros else max(resto * parte_larga, min(resto, 60)), 330)
        semana[DIA_LARGO].append(_fondo("Salida larga", larga, ftp, CONSEJO_LARGA[tipo]))
        sobrante = resto - larga
        # Rodajes de al menos 30 min: si no alcanza para todos, quedan días libres
        n = min(len(otros), int(sobrante // 30))
        for dia in otros[:n]:
            semana[dia].append(_fondo("Rodaje suave", min(sobrante / n, 180), ftp))

    # Fuerza: dos días en la fase base, uno después y ninguno antes de competir
    if fase_carga != "Puesta a punto":
        veces = 2 if fase == "Base" and fase_carga == "Carga" else 1
        for dia in (0, 4)[:veces]:
            if dia not in dias_bici:
                semana[dia].append(_gimnasio(fase))
    return semana


def crear_plan(temporada, ftp, nivel, dias, tipo, perfil=None):
    """Lista de semanas con sus sesiones, a partir de la temporada simulada."""
    total = len(temporada)
    plan, ultimo_test, paso, fase_anterior, anterior = [], 0, 0, None, None
    for s in temporada.itertuples():
        avance = (s.semana - 1) / total
        fase = FASES[0] if avance < 0.4 else FASES[1] if avance < 0.75 else FASES[2]
        if fase != fase_anterior:
            paso, fase_anterior = INICIO_POR_NIVEL[nivel], fase

        # Test cada 6-8 semanas, preferiblemente fresco tras una descarga
        desde = s.semana - ultimo_test
        test = s.fase == "Carga" and ((desde >= 6 and anterior == "Descarga") or desde >= 8)
        if test:
            ultimo_test = s.semana

        sesiones = semana_de_entrenamiento(s.horas, s.fase, fase, paso, ftp, nivel, dias, tipo,
                                           test, perfil)
        todas = [x for lista in sesiones.values() for x in lista]
        minutos = sum(x["minutos"] for x in todas)
        plan.append({
            "semana": s.semana, "fase": fase, "carga": s.fase, "test": test,
            "horas": minutos / 60, "tss": sum(x["tss"] for x in todas),
            "suave": 1 - sum(x["intensos"] for x in todas) / minutos if minutos else 1,
            "dias": sesiones,
        })
        if s.fase == "Carga":
            paso += 1  # progresión: cada semana de carga sube un escalón
        anterior = s.fase
    return plan


def tabla(plan):
    """Una fila por sesión, para exportar."""
    filas = []
    for semana in plan:
        for dia, sesiones in semana["dias"].items():
            for s in sesiones:
                filas.append({
                    "Semana": semana["semana"], "Fase": semana["fase"],
                    "Tipo de semana": semana["carga"], "Día": DIAS[dia], "Sesión": s["titulo"],
                    "Minutos": round(s["minutos"]) or "", "TSS": round(s["tss"]) or "",
                    "Instrucciones": " | ".join(s["pasos"]),
                })
    return pd.DataFrame(filas)


def exportar_csv(plan):
    ruta = Path(tempfile.mkdtemp()) / "plan_de_entrenamiento.csv"
    tabla(plan).to_csv(ruta, index=False, encoding="utf-8-sig")  # utf-8-sig para Excel
    return str(ruta)
