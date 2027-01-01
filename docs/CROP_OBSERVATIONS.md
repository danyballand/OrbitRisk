# Phases 49 et 50 — Observer le printemps de cinq cultures

Dans **Entraînement → Comparatif**, ouvrir
[le blé en Ille-et-Vilaine en 2024](http://127.0.0.1:8000/map/?view=comparateur&crop=wheat&zone=35&year=2024&layer=rain_anomaly).
Le printemps a reçu 92 mm de pluie de plus que la moyenne des cinq printemps
précédents. En mai, le stock d’eau du sol dépassait sa référence de 49,4 mm
et le NDVI de 0,025. Le rendement du blé a finalement reculé de 18,62 %.
Ces observations ne suffisent pas à attribuer la baisse à la pluie.

En Gironde en 2025, les mêmes observations environnementales accompagnent
une baisse de 10,54 % pour [la vigne](http://127.0.0.1:8000/map/?view=comparateur&crop=wine&zone=33&year=2025)
et une hausse de 14,85 % pour [la carotte](http://127.0.0.1:8000/map/?view=comparateur&crop=carrot&zone=33&year=2025).
Les mesures décrivent le département. Chaque culture a sa propre série de
rendements et ses propres modèles.

## Phase 49 — Ajouter les écarts locaux et l’évolution de l’eau du sol

La simulation du 1er juillet utilise les observations de janvier à mai.
Les 18 mesures départementales de la [phase 30](SIGNALS.md) sont complétées
par trois écarts locaux calculés sur les cinq printemps précédents.

- `temp_anomaly` compare la température moyenne de mars à mai, pondérée par
  le nombre de jours, à la moyenne des cinq mêmes périodes, en °C.
- `rain_anomaly` applique ce calcul aux précipitations cumulées de mars à mai,
  en mm.
- `soil_change_anomaly` compare la variation du stock d’eau du sol entre mars
  et mai à celle des cinq printemps antérieurs, en mm. Une valeur négative peut
  signaler une diminution plus forte ou une reconstitution plus faible du stock.

Les valeurs viennent des [archives d’entraînement](TRAINING.md) et des
[séries hydriques et journalières](SIGNALS.md#eau-et-météo-quotidienne).
L’expérience réutilise les éditions intégrées au projet. Elle ne suppose
pas qu’une édition corrigée était disponible le 1er juillet de l’année étudiée.

| Groupe | Variables | Mesure |
| --- | ---: | --- |
| Météo TerraClimate | 8 | Température, pluie, déficit hydrique et rayonnement de janvier à mai, température et pluie de mai, deux écarts de printemps |
| Météo NASA POWER | 4 | Gel depuis mars, chaleur, plus longue série de jours chauds et fortes pluies depuis janvier |
| Végétation MODIS Aqua | 4 | NDVI de mai, variation depuis avril, écarts locaux des deux valeurs |
| Eau du sol TerraClimate | 3 | Stock modélisé en mai, écart de ce stock et écart de variation depuis mars |
| Eau du sol NASA POWER | 2 | Saturation racinaire de mai sur 0 à 100 cm et écart en points |

La référence météo utilise les 12 premières variables. Les modèles enrichis
utilisent les 21 variables. Les deux groupes sont évalués sur les mêmes cas.
L’écart entre les deux logistiques mesure l’effet conjoint de la végétation
et de l’eau du sol.

Les mois TerraClimate exigent au moins 70 % de couverture. Les seuils de NASA
POWER s’appliquent en un point fixe par département, en jours UTC. Le gel
correspond à un minimum inférieur à 0 °C, la chaleur à un maximum d’au moins
30 °C et les fortes pluies à au moins 20 mm par jour. Pour MODIS, les mois
d’avril et mai et leurs pixels communs exigent chacun au moins 70 % de
couverture et dix centres de pixels. Les écarts MODIS tolèrent trois à cinq
années valides parmi les cinq précédentes. Les autres écarts exigent les cinq.

Le NDVI est estimé depuis les images de visualisation NASA GIBS sur toute la
végétation du département. Les cultures voisines et les forêts influencent
donc la mesure. L’expérience [Sentinel-2 sur vignobles](WINE_NETWORK.md)
reste distincte.

## Phase 50 — Relier les mesures aux récoltes

La grille locale couvre 96 départements, cinq cultures et douze campagnes
de 2014 à 2025, soit 5 760 lignes. Les archives environnementales commencent
en 2009. Le calcul conserve les observations partielles. Les 70 lignes
incomplètes concernent les mesures ou l’historique MODIS de la Savoie et
des Hautes-Alpes. Une valeur absente reste vide.

Les [récoltes des Douanes et d’Agreste](HARVESTS.md) permettent de calculer
le rendement par hectare. La cible vaut 1 lorsque le rendement est inférieur
ou égal à 90 % de la moyenne des cinq rendements précédents, 0 au-dessus de
ce seuil. Sans les six rendements ou avec une référence nulle, la cible reste
inconnue. Les premières cibles sont disponibles en 2014 pour la vigne et en
2015 pour les autres cultures.

Le tableau porte uniquement sur les campagnes de test 2019 à 2025, avant
toute estimation. Chaque culture représente 672 couples département et année.
La colonne « Admissibles » exige les 21 variables et une surface positive
deux ans auparavant. La colonne « Vérifiables » exige aussi une cible connue.

| Culture | Admissibles | Vérifiables | Baisses ≥ 10 % | Vérifiables sous 10 ha en N−2 |
| --- | ---: | ---: | ---: | ---: |
| Vins et moûts | 573 | 500 | 207 | 44 |
| Blé tendre | 651 | 649 | 147 | 6 |
| Maïs grain | 636 | 630 | 185 | 4 |
| Pomme de terre de consommation | 651 | 649 | 99 | 14 |
| Carotte | 631 | 625 | 64 | 114 |
| **Ensemble** | **3 142** | **3 053** | **702** | **182** |

Une faible surface peut rendre le rendement départemental très variable.
Pour la carotte, 114 des 625 cas vérifiables concernaient moins de 10 ha
deux ans auparavant. Chaque cas pèse autant dans le bilan, quelle que soit
sa surface. Une simulation au 1er juillet peut aussi intervenir après le
début de certaines récoltes.

`reference_ha` indique la surface de N−2. Le calcul l’écarte si sa date
de publication connue atteint ou dépasse le 1er juillet de N. Les dates de
publication des séries Agreste restent inconnues. `area_ha` donne la surface
effective de N pour information. Les deux surfaces restent hors des 21
variables du modèle. La surface effective de N et la cible ne conditionnent
jamais la présence d’une estimation pour cette campagne.

## Reproduire les observations hors ligne

Depuis le dépôt avec le paquet installé, lancer le contrôle suivant.

```sh
python -m pytest -q tests/unit/test_crop_observations.py
```

La fonction `orbitrisk.catalog.crop_observations.observations()` lit
`harvest.json`, `training.json.gz`, `soil_water.json.gz` et
`daily_signals.json.gz`. Les noms de départements proviennent de
`coverage.zip`. Les jointures conservent les codes INSEE sous forme de
texte, y compris les zéros initiaux, 2A et 2B.
