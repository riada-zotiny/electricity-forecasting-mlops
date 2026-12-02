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