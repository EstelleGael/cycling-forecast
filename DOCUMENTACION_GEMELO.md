# Cycling Digital Twin Lab — auditoría, modelo y estado

## 1. Auditoría del gemelo existente (antes de esta etapa)

| Parte | Estado |
|---|---|
| Tipos de gemelo (`gemelo.py`): 10.000 atletas simulados → 4 tipos | Operativo. **Son datos simulados con supuestos propios**, no atletas reales. |
| Modelo CTL/ATL (Banister, `_series`) | Operativo y probado. Fatiga = f + (a−f)·τ/7 (fórmula propia, documentada en el código). |
| Aprendizaje de la recuperación (`aprender`) | Operativo: ajusta τ con chequeos diarios; exige ≥14 chequeos, ≥6 actividades y correlación ≥ max(0,4; 2,6/√n). |
| Semáforo, aviso de glucosa, laboratorio extremo | Operativos. Alertas informativas, no diagnósticas. |
| Pronóstico de FTP del gemelo | **No existía**: el gemelo hablaba de fitness/fatiga, no predecía FTP ni comparaba planes. |
| Validación fuera de muestra del gemelo | **No existía** (el AUC de `modelo.py` es sobre datos simulados). |
| Integraciones | Solo **importación de archivos** FIT/TCX/GPX y exportación ZWO/FIT. **No hay conexión API con Strava, Garmin o Zwift.** |
| Seguridad | Supabase Auth + RLS en todas las tablas; chequeos solo visibles por su dueño. Falta: registro de accesos, consentimiento retirable por módulo, exportación de datos. |

## 2. Qué se construyó en esta etapa

- `motor.py`: motor matemático (sin interfaz).
- `laboratorio.py` + pestaña **Gemelo → Digital Twin Lab**: 4 planes editables, mismo estado inicial, bandas de incertidumbre, compatibilidad con la fecha de competencia, explicación, fiabilidad y validación, historial guardable/duplicable.
- `laboratorio.sql`: tabla `simulaciones` con Row Level Security.
- `pruebas_motor.py`: 8 pruebas con casos de respuesta conocida (`python pruebas_motor.py`).

## 3. Modelo (reproducible)

1. Carga diaria `c_t` (TSS **estimado** de minutos y esfuerzo percibido; si no hay actividades, se supone el hábito declarado: horas·55/7).
2. `CTL_t = CTL_{t−1} + (c_t − CTL_{t−1})/τ_f` (τ_f = 42 d, o el del tipo de gemelo); `ATL` igual con τ_a = 7 d. Frescura `TSB = CTL − ATL`.
3. `g(c) = GMAX·(1 − e^(−c/CREF))`, GMAX = 0,25, CREF = 80 (**supuestos no calibrados con atletas reales**).
4. `FTP_t = FTP_0 · (1 + r · [g(CTL_t) − g(CTL_0)] + ε)`, ε ~ N(0, σ²), σ = 3 % (error de medir el FTP), ajustado a los datos con ≥5 pruebas.
5. `r` (respuesta individual): regresión bayesiana conjugada con a priori N(1; 0,3²), nivel de FTP libre (solo cuentan los cambios entre pruebas). Sin pruebas manda el a priori; con muchas, los datos.
6. Incertidumbre: 400 muestras de `r` y `ε` → percentiles 10/50/90. Se separa la parte por desconocer `r` de la parte por error de medida.
7. Plan hipotético: TSS semanal = horas·100·IF²; reparto por día de la semana; descarga (60 %) cada 4.ª semana salvo la última.

## 4. Validación

`motor.validar` predice cada prueba de FTP **solo con datos anteriores** y compara con el modelo base «mi FTP no cambia». Informa MAE, sesgo y cobertura del intervalo del 80 %. Estados: sin datos / no concluyente (< 4 predicciones comprobadas) / supera / no supera al base. No se generan datos ficticios para validar; las pruebas sintéticas solo comprueban el código.

## 5. Limitaciones conocidas

- GMAX, CREF y el a priori son supuestos; **el modelo no está validado con atletas reales**. La app lo avisa.
- Un solo parámetro individual: no distingue entre respuesta a esfuerzos intensos y extensivos.
- La carga es estimada (no hay potencia por segundo en las actividades del Club).
- El FTP depende de que la persona registre pruebas en **Progreso**; con pocas, la validación es «no concluyente».
- Peso supuesto constante en W/kg.

## 6. Pendiente (del documento de requisitos, NO implementado todavía)

Integraciones API (Garmin/Strava/Zwift), curva potencia-duración, simulador de periodización por fases, comparar varios atletas a la vez en el panel del entrenador (la vista de un atleta ya existe, ver `gemelo_entrenador.sql`: solo atletas que compartieron, sin datos de salud y con registro de accesos), modelos ML (Random Forest/XGBoost/SHAP: con tan pocos datos por persona no se justifican), predicción de recuperación con confianza calibrada, registro de accesos, retirada de consentimiento y exportación de datos, bitácora de predicciones vs. resultados (aprendizaje en línea), pruebas de integración y móvil automatizadas.
