# 🚴 Cycling Performance Forecast Pro

Aplicación web de analítica deportiva para que ciclistas, entrenadores y clubes
planifiquen una temporada. Combina simulación Monte Carlo, machine learning y un
modelo de carga de entrenamiento.

Responde a cuatro preguntas:

- ¿Qué tan lejos estoy de mi objetivo?
- ¿Qué probabilidad tengo de alcanzarlo?
- ¿Qué acción me aporta más beneficio?
- ¿Cuándo llegaré en mi mejor forma y cuándo corro riesgo de sobrecarga?

## Funcionalidades

| Pantalla | Contenido |
|---|---|
| **Perfil** | Datos del atleta, objetivo en W/kg y horizonte (8, 12, 24 o 52 semanas) |
| **Diagnóstico** | Probabilidad de éxito, dificultad, objetivo realista y pronóstico de FTP |
| **Escenarios** | Efecto de entrenar más horas o perder peso, y comparador de objetivos |
| **Evolución semanal** | Fitness, fatiga, preparación, semana pico y ventana de competición |
| **Alertas** | Riesgo de fatiga o sobrecarga: bajo, medio o alto |
| **Recomendaciones** | Consejos según el estado del ciclista |
| **Analítica** | Peso y FTP medios, objetivos más populares y distribución de niveles |

## Cómo funciona

1. **Simulación Monte Carlo** de 10.000 ciclistas. La mejora de FTP depende del
   nivel, las horas semanales, la edad, la experiencia, el plazo y la respuesta
   individual.
2. **Regresión logística** que estima la probabilidad de alcanzar un objetivo.
   Su variable principal es la mejora relativa necesaria, ajustada por el tiempo
   disponible, por lo que un solo modelo sirve para cualquier objetivo.
3. **Modelo CTL/ATL simplificado** que simula la temporada semana a semana, con
   progresión de carga, semanas de descarga y puesta a punto final.
4. **Reglas de riesgo:** fatiga muy por encima del fitness, subidas rápidas de
   carga, saltos de volumen y falta de descargas.

## Estructura

| Archivo | Responsabilidad |
|---|---|
| `app.py` | Interfaz Gradio |
| `modelo.py` | Simulación, regresión logística y escenarios |
| `temporada.py` | Simulador de temporada, picos de forma, alertas y recomendaciones |
| `graficas.py` | Gráficas interactivas con Plotly |
| `datos.py` | Analítica de usuarios en SQLite |

## Ejecutar en local

Requiere Python 3.12 o superior.

```bash
pip install -r requirements.txt
python app.py
```

Después abre http://127.0.0.1:7860

## Desplegar en Render

El archivo `render.yaml` ya contiene la configuración.

1. En [Render](https://render.com), elige **New → Blueprint**.
2. Conecta este repositorio.
3. Pulsa **Apply** y espera a que termine el despliegue.

## Privacidad

Un análisis solo se guarda si el usuario marca la casilla. No se piden nombres ni
correos, y la pantalla de analítica muestra únicamente cifras agregadas.

## Limitaciones

- **Los datos son sintéticos.** El modelo aprende las reglas de la simulación, no
  el comportamiento de ciclistas reales, y sus métricas solo indican qué tan bien
  recupera esas reglas.
- Las alertas estiman fatiga y sobrecarga. No predicen lesiones.
- En el plan gratuito de Render, la base de datos se borra cuando el servicio se
  reinicia o se queda inactivo.

## Próximos pasos

- Calibrar el modelo con datos reales de entrenamiento.
- Importar actividades desde Strava o Garmin.
- Guardar el historial en una base de datos persistente.

## Tecnologías

Python · NumPy · Pandas · scikit-learn · Plotly · SQLite · Gradio
