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
| **Tu perfil** | Datos del atleta, objetivo en W/kg y plazo (8, 12, 24 o 52 semanas) |
| **Resumen** | Probabilidad de éxito, mejor acción, cuándo competir, riesgo y recomendaciones |
| **Plan semanal** | Intervalos en watts, salida larga y rodajes de cada semana, descargable |
| **Detalle** | Pronóstico de FTP, escenarios, comparador de objetivos, fitness, fatiga y alertas |
| **Analítica** | Peso y FTP medios, objetivos más populares y distribución de niveles |

El plan elegido afecta a la probabilidad: uno sin descargas o con subidas
bruscas la reduce. Los escenarios de pérdida de peso no se proponen a menores de
edad ni cuando dejarían el índice de masa corporal por debajo de 20.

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
| `plan.py` | Plan semanal de sesiones y exportación a CSV |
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
