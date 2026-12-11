# 🚴 Cycling Performance Forecast · Titanes Sport Clinic

Diseño y desarrollo: **Gael Estelle Márquez**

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
| **Mi progreso** | FTP real frente al pronóstico, ritmo y probabilidad actualizada |
| **Mi cuenta** | Registro, inicio de sesión, aviso de privacidad y borrado de la cuenta |
| **Comunidad** | Peso y FTP medios, objetivos más populares y distribución de niveles |
| **Club** | Registro de entrenamientos, racha, medallas, reto del mes, competencias, clasificación y panel del entrenador |

### Equipo e integraciones

- **Importar de Strava o Garmin:** archivos `.fit`, `.tcx` o `.gpx` que cada
  persona descarga de su cuenta.
- **Exportar a Zwift y Garmin:** cualquier semana del plan en `.zwo` y `.fit`.
- **Panel del equipo:** quién muestra fatiga, quién dejó de entrenar y quién va bien.
- **Sesiones asignadas:** el entrenador asigna o cambia sesiones a quienes le dieron
  permiso. Requiere ejecutar `equipo.sql` en Supabase.
- **WhatsApp:** enlaces con el mensaje ya escrito (resumen del equipo y aviso de
  sesión). No se envía nada automáticamente.

### Gemelo digital (beta)

- Se simulan 10.000 atletas con distinta velocidad de recuperación y respuesta al
  entrenamiento, y se agrupan en cuatro tipos de gemelo.
- Antes de entrenar, el ciclista ve qué pasaría si hace la sesión del plan, un
  rodaje suave o descansa.
- Un semáforo diario compara su variabilidad cardiaca, pulso en reposo, sueño y
  sensaciones con sus propios valores normales.
- Con al menos 14 chequeos y entrenamientos registrados, el gemelo ajusta los días
  de recuperación a los datos de esa persona. Solo lo hace si la relación es clara.
- La glucosa es opcional y solo genera un aviso cuando está fuera de rango.
- **Laboratorio extremo:** somete al gemelo a retos como una Gran Vuelta o una
  semana de 40 horas y muestra cuándo se sobrecarga y cuánto tarda en recuperarse.
  El límite de adaptación y la pérdida por sobrecarga son reglas ilustrativas.

No diagnostica sobreentrenamiento ni sustituye a un médico. Requiere ejecutar
`gemelo.sql` en Supabase.

### Club Titanes

- La **racha** cuenta semanas seguidas con al menos 2 días de entrenamiento, para
  que descansar no la rompa.
- La **clasificación** es voluntaria y muestra solo apodo y cifras de constancia
  y progreso, nunca correo, peso ni edad.
- El **panel del entrenador** muestra solo a quienes lo autorizan. Para nombrar a
  un entrenador, ejecuta en el editor SQL de Supabase:

  ```sql
  insert into public.entrenadores
  select id from auth.users where email = 'correo-del-entrenador@ejemplo.com';
  ```

- Al escribir la fecha de una competencia, el plan de entrenamiento termina ese día.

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

## Planes de entrenamiento

- Calendario de lunes a domingo, de 3 a 6 días de bici por semana.
- Sesiones completas con calentamiento, series, descansos y vuelta a la calma en watts.
- Progresión semana a semana, ajustada al nivel y a las horas disponibles.
- Cuatro enfoques: subir FTP, montaña, gran fondo y criterium.
- Test de FTP cada 6 a 8 semanas.
- Perfil de ciclista (sprinter, puncheur, escalador, contrarrelojista o
  todoterreno). Con potencias de 5 s, 1 min o 5 min se calcula a partir de la
  escala de Coggan; sin ellas se muestra como **aproximado**. El plan trabaja el
  punto débil en la fase base y potencia la especialidad después.
- La subida de carga y la frecuencia de descarga se calculan simulando
  combinaciones y eligiendo la de mayor rendimiento sin semanas de riesgo.

Se inspira en sesiones publicadas de Tadej Pogačar y su entrenador Javier Sola, y
en los principios de Allen y Coggan, Friel, Seiler y Rønnestad. No es el plan de
ningún equipo profesional ni está avalado por ellos.

## Estructura

| Archivo | Responsabilidad |
|---|---|
| `app.py` | Interfaz Gradio |
| `estilo.py` | Identidad visual: tema, tarjetas y calendario |
| `modelo.py` | Simulación, regresión logística y escenarios |
| `temporada.py` | Simulador de temporada, picos de forma, alertas y recomendaciones |
| `plan.py` | Plan semanal de sesiones y exportación a CSV |
| `graficas.py` | Gráficas interactivas con Plotly |
| `cuenta.py` | Pantallas de cuenta, progreso y comunidad |
| `club.py` | Rachas, medallas, competencias, clasificación y panel del entrenador |
| `perfil.py` | Detección del perfil de ciclista |
| `explicaciones.py` | Explicación de cada gráfica y análisis de competencias intermedias |
| `recordar.py` | Mantiene la sesión iniciada y guarda el perfil |
| `motor.py`, `laboratorio.py` | Digital Twin Lab: modelo de FTP, validación y comparador de planes (ver `DOCUMENTACION_GEMELO.md`) |
| `pruebas_motor.py` | Pruebas del motor: `python pruebas_motor.py` |
| `importar.py` | Lectura de archivos de Strava y Garmin |
| `exportar.py` | Archivos para Zwift y Garmin |
| `equipo.py` | Panel del equipo, sesiones asignadas y WhatsApp |
| `gemelo.py` | Gemelo digital: simulación, aprendizaje y semáforo |
| `gemelo_vista.py` | Pantalla del gemelo digital |
| `nube.py` | Conexión con Supabase (autenticación y datos) |
| `progreso.py` | Comparación de resultados reales con el pronóstico |
| `calibrar.py` | Mide si las probabilidades aciertan, con resultados reales |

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

- La app se puede usar sin cuenta; en ese caso no se guarda nada.
- Con cuenta, cada persona solo puede ver y modificar sus datos (Row Level
  Security en Supabase) y puede borrarlos todos cuando quiera.
- Los datos solo se usan para mejorar el modelo si la persona lo autoriza.
- Las estadísticas de la comunidad son agregadas y requieren al menos 5 personas.

## Validación con datos reales

En el editor SQL de Supabase, ejecuta `select * from analitica.resultados;`,
descarga el CSV y ejecuta `python calibrar.py resultados.csv`.

## Limitaciones

- **Los datos son sintéticos.** El modelo aprende las reglas de la simulación, no
  el comportamiento de ciclistas reales, y sus métricas solo indican qué tan bien
  recupera esas reglas.
- Las alertas estiman fatiga y sobrecarga. No predicen lesiones.
- En el plan gratuito, Supabase pausa el proyecto tras una semana sin actividad.

## Próximos pasos

- Reentrenar el modelo cuando haya suficientes resultados reales.
- Importar actividades desde Strava o Garmin.
- Panel para entrenadores con todos sus ciclistas.

## Tecnologías

Python · NumPy · Pandas · scikit-learn · Plotly · Supabase (PostgreSQL) · Gradio
