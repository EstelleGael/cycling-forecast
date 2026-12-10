"""¿Qué tipo de ciclista eres?

Con datos de potencia se compara cada esfuerzo por kilo contra la escala del
perfil de potencia de Coggan (de ciclista no entrenado a clase mundial).
Sin ellos se hace una aproximación con peso, estatura, FTP y objetivo.
"""

AUTOMATICO = "Detectar automáticamente"
PERFILES = {
    "Sprinter": "Tu fuerte es la potencia máxima durante pocos segundos.",
    "Puncheur": "Tu fuerte son los ataques y repechos de 1 a 5 minutos.",
    "Escalador": "Tu fuerte son las subidas largas: mucha potencia para tu peso.",
    "Contrarrelojista": "Tu fuerte es sostener una potencia alta durante mucho tiempo.",
    "Todoterreno": "Rindes de forma parecida en todo tipo de esfuerzos.",
}

# W/kg aproximados en los extremos de la escala: (no entrenado, clase mundial)
ESCALA = {
    "Hombre": {"5s": (10.2, 24.0), "1min": (5.6, 11.5), "5min": (2.3, 7.6), "ftp": (1.9, 6.4)},
    "Mujer": {"5s": (8.1, 19.4), "1min": (4.4, 9.3), "5min": (1.8, 6.6), "ftp": (1.5, 5.7)},
}
NOMBRES = {"5s": "el sprint (5 s)", "1min": "1 minuto", "5min": "5 minutos",
           "ftp": "los esfuerzos largos (FTP)"}


def _con_datos(potencias, peso, estatura, sexo):
    puntos = {}
    for clave, watts in potencias.items():
        minimo, maximo = ESCALA[sexo][clave]
        puntos[clave] = (watts / peso - minimo) / (maximo - minimo)

    fuerte = max(puntos, key=puntos.get)
    debil = min(puntos, key=puntos.get)
    ligero = peso / (estatura / 100) ** 2 < 21.5

    if puntos[fuerte] - puntos[debil] < 0.08:
        return "Todoterreno", None, None
    if fuerte == "5s":
        nombre = "Sprinter"
    elif fuerte == "1min":
        nombre = "Puncheur"
    elif fuerte == "5min":
        nombre = "Escalador" if ligero else "Puncheur"
    else:
        nombre = "Escalador" if ligero else "Contrarrelojista"
    return nombre, fuerte, debil


def _aproximado(peso, estatura, ftp, tipo_objetivo):
    imc = peso / (estatura / 100) ** 2
    wkg = ftp / peso
    if imc < 21.5 and wkg >= 3.0:
        return "Escalador", "eres ligero para tu estatura y tienes buena relación watts/kilo"
    if imc >= 24 and peso >= 75:
        if tipo_objetivo == "Criterium":
            return "Sprinter", "tu complexión ayuda en el sprint y preparas criteriums"
        return "Contrarrelojista", "tu complexión favorece la potencia sostenida en llano"
    if tipo_objetivo == "Criterium":
        return "Puncheur", "preparas carreras con muchos cambios de ritmo"
    return "Todoterreno", "tus datos no apuntan claramente a una especialidad"


def detectar(peso, estatura, ftp, tipo_objetivo, sexo="Hombre", potencias=None,
             elegido=AUTOMATICO):
    """potencias: watts por duración, p. ej. {"5s": 900, "5min": 300}.

    Devuelve nombre, origen ("datos", "aproximado" o "elegido"), explicación,
    punto fuerte y punto débil (estos dos solo cuando hay datos).
    """
    potencias = {k: v for k, v in (potencias or {}).items() if v}
    fuerte = debil = None

    if len(potencias) >= 2:
        todas = {**potencias, "ftp": ftp}
        nombre, fuerte, debil = _con_datos(todas, peso, estatura, sexo)
        origen = "datos"
        explicacion = PERFILES[nombre]
        if fuerte:
            explicacion += (f" Punto fuerte: {NOMBRES[fuerte]}. "
                            f"Punto débil: {NOMBRES[debil]}.")
    else:
        nombre, motivo = _aproximado(peso, estatura, ftp, tipo_objetivo)
        origen = "aproximado"
        explicacion = (f"Lo estimamos porque {motivo}. Para saberlo con tus datos, añade al "
                       "menos dos potencias máximas (5 s, 1 min o 5 min).")

    if elegido != AUTOMATICO:
        nombre, origen = elegido, "elegido"
        explicacion = PERFILES[nombre]
        if debil:
            explicacion += f" Según tus datos, tu punto débil: {NOMBRES[debil]}."

    return {"nombre": nombre, "origen": origen, "explicacion": explicacion,
            "fuerte": fuerte, "debil": debil}
