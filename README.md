# electricity-forecasting-mlops

Pipeline MLOps pour préparer des données de consommation électrique française (RTE
éCO2mix) et de météo (Open-Meteo), puis construire des prévisions horaires.

## Sources des données

- RTE éCO2mix : https://www.rte-france.com/donnees-publications/eco2mix-donnees-temps-reel
- Open-Meteo : https://open-meteo.com/en/docs

## Lancer le pipeline local

Python 3.10 ou plus récent est requis.

```powershell
python -m pip install -e ".[dev]"
python -m electricity_forecasting.pipeline
pytest
```

Le pipeline lit `data/eco2mix_data.csv` et `data/weather_data.csv`, ramène la
consommation éCO2mix au pas horaire (moyenne des mesures au quart d'heure), joint
la température sur les horodatages UTC et interpole uniquement les trous météo
intérieurs d'au plus deux heures. Il écrit le jeu préparé en
`data/processed/consumption_weather.parquet` et le rapport de contrôles en
`data/processed/quality_report.json`. Une consommation négative/manquante, des
horodatages invalides ou dupliqués, ou plus de 10 % de températures manquantes
font échouer le contrôle qualité.

## Évaluer la baseline hebdomadaire

Une première baseline prédit chaque heure avec la consommation observée à la même
heure la semaine précédente. L'évaluation utilise les dernières heures comme jeu
de test, dans l'ordre chronologique, et correspond à une prévision glissante à
un pas (les observations précédentes du jeu de test sont donc disponibles).
L'évaluateur exige un historique horaire continu et calcule MAE, RMSE et MAPE
(les observations réelles nulles sont ignorées pour la MAPE).

```python
import pandas as pd

from electricity_forecasting.modeling import evaluate_weekly_baseline

dataset = pd.read_parquet("data/processed/consumption_weather.parquet")
predictions, metrics = evaluate_weekly_baseline(dataset, test_size=24 * 7)
print(metrics)
predictions.to_csv("data/processed/weekly_baseline_predictions.csv", index=False)
```