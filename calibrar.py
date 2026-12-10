"""¿Acierta la app? Compara las probabilidades con lo que pasó de verdad.

1. En Supabase abre SQL Editor y ejecuta:  select * from analitica.resultados;
2. Descarga el resultado como CSV.
3. Ejecuta:  python calibrar.py resultados.csv
"""
import sys

import pandas as pd

MINIMO = 20


def informe(df):
    df = df.dropna(subset=["logrado"])
    if len(df) < MINIMO:
        return (f"Hay {len(df)} objetivos con resultado. Con menos de {MINIMO} "
                "no se puede sacar ninguna conclusión todavía.")

    grupos = pd.cut(df["probabilidad"], [0, 0.2, 0.4, 0.6, 0.8, 1.0], include_lowest=True,
                    labels=["0-20 %", "20-40 %", "40-60 %", "60-80 %", "80-100 %"])
    tabla = df.groupby(grupos, observed=True).agg(
        casos=("logrado", "size"),
        la_app_decia=("probabilidad", "mean"),
        lo_lograron=("logrado", "mean"),
    )
    error = ((df["probabilidad"] - df["logrado"]) ** 2).mean()
    sesgo = df["probabilidad"].mean() - df["logrado"].mean()

    if abs(sesgo) < 0.07:
        lectura = "En promedio, la app está bien calibrada."
    elif sesgo > 0:
        lectura = f"La app es optimista: sobrestima en {sesgo * 100:.0f} puntos."
    else:
        lectura = f"La app es pesimista: subestima en {-sesgo * 100:.0f} puntos."

    return (f"Objetivos con resultado: {len(df)}\n\n"
            f"{tabla.to_string(float_format=lambda x: f'{x:.0%}')}\n\n"
            f"Puntuación de Brier: {error:.3f} (0 es perfecto; 0.25 es como lanzar una moneda)\n"
            f"{lectura}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    print(informe(pd.read_csv(sys.argv[1])))
