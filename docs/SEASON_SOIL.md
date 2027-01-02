# Phase 72 — Humidité de surface et réserve d’eau du sol

En Gironde en mai 2024, les observations satellitaires conduisent à une
humidité de surface de **0,261476 m³/m³**, soit environ **26,15 % du volume**.
Trente jours ont une couverture suffisante. Ils couvrent en moyenne 67,33 %
du département. Sur le même mois, le stock d’eau modélisé par TerraClimate
atteint **121,84 mm**. Ces grandeurs décrivent des profondeurs et des
processus différents. On ne peut pas convertir l’une en l’autre sans
information supplémentaire sur le sol et la profondeur étudiée.

Les deux sources servent au **bilan rétrospectif**. Le [jeu de données ESA
CCI COMBINED v09.2](https://doi.org/10.5285/d4e66299f5054129b8076fb7502949e1)
est daté du 13 avril 2026. Ses éditions contemporaines de chaque prévision
restent inconnues. L’archive TerraClimate ne donne pas non plus de date
de disponibilité pour chaque millésime historique. Ces mesures sont donc
exclues du [rejeu avec éditions datées](PREHARVEST.md).

## Ce qu’on mesure

- `moisture` estime l’humidité volumique **en surface** à partir de
  micro-ondes actives et passives. La grille ESA CCI est quotidienne,
  au pas de 0,25°. Ce produit combine plusieurs instruments, dont ASCAT,
  SMOS et SMAP selon la période. Il ne donne ni l’eau accessible aux
  racines ni une mesure de terrain pour chaque parcelle.
- `soil_mm` reprend le stock hydrique modélisé de
  [TerraClimate](https://www.climatologylab.org/terraclimate.html).
  `coverage` donne le pourcentage de surface représentée pour ce stock.
  La méthode est décrite dans [Signaux](SIGNALS.md).
- Chaque moyenne porte sur le département entier, à limites fixes
  [Etalab 2025](https://etalab-datasets.geo.data.gouv.fr/contours-administratifs/2025/geojson/departements-1000m.geojson),
  sous licence ouverte Etalab. Les cinq cultures reçoivent la même
  observation pour un département et un mois donnés. Une maille peut
  recouper plusieurs départements voisins.

## Filtrer les observations

1. Vérifier la période, les coordonnées et l’ordre des champs des deux
   grilles `sm` et `flag`. Garder les valeurs de 0 à 1 avec `flag = 0`.
   Les cellules absentes ou signalées comme problématiques sont écartées.
2. Pour chaque jour, pondérer chaque maille par sa surface d’intersection
   avec le département en projection équivalente EPSG:6933. N’utiliser
   que les jours couvrant **au moins 60 %** du département.
3. Donner le même poids à chaque jour retenu. Exiger au moins **dix jours**,
   dont trois au minimum du 1er au 15 et trois du 16 à la fin du mois.
   Ces seuils sont des choix d’étude. Une période de beau temps ou
   des jours manquants peuvent encore biaiser la moyenne.
4. Conserver `moisture_days` pour le nombre de jours retenus,
   `moisture_early` pour ceux de la première quinzaine et
   `moisture_coverage` pour le pourcentage moyen de surface sur ces jours.
   Si le nombre de jours ou leur répartition est insuffisant, `moisture`
   vaut `null`. Zéro jour donne une couverture de 0 %.

## Couverture contrôlée

Pour les 96 départements, le fichier couvre mars, avril et mai de 2014 à
2025. Les 3 456 lignes ont un stock TerraClimate. L’édition ESA CCI s’arrête
au 31 décembre 2024. Les 288 lignes de 2025 n’ont aucune valeur ESA CCI.

| Mois de 2014 à 2024 | Moyennes ESA CCI retenues | Possibles |
| --- | ---: | ---: |
| Mars | 830 | 1 056 |
| Avril | 862 | 1 056 |
| Mai | 935 | 1 056 |
| Ensemble | 2 627 | 3 168 |

Les observations retenues concernent 90 départements. Les Hautes-Alpes,
le Finistère, les deux départements corses, la Manche et la Savoie ne
franchissent jamais tous les seuils. En 2019, seuls 158 mois-départements
sur 288 sont utilisables. Il faut comparer les modèles sur les mêmes cas
pour éviter de confondre l’effet de cette sélection avec celui du satellite.

## Reproduire et vérifier les résultats

L’API utilise les moyennes locales de `season_soil.json.gz` et
`soil_water.json.gz`, sans téléchargement. La commande de reconstruction
ci-dessous reprend les 33 sous-ensembles mensuels
[OPeNDAP du CEDA](https://data.cci.ceda.ac.uk/thredds/dodsC/esacci.SOILMOISTURE.day.L3S.SSMV.multi-sensor.multi-platform.COMBINED.v09-2.r1.html).
Les coordonnées des centres vont de 5,375° O à 9,875° E et de 51,125° N
à 41,125° N. Les URL et empreintes des réponses figurent dans
`meta.esa_cci.requests`. Seuls les agrégats et les références sont archivés.

```sh
python -m orbitrisk.catalog.season_soil --output /tmp/season_soil.json.gz
python -m pytest -q tests/unit/test_season_soil.py
```

Le SHA-256 du JSON décompressé de l’édition utilisée est
`456ac87376788cda86315e79ac3863b332c67df5072cbce2f4a580a1fc1cd8f8`.
La vérification du 13 mai 2024 sur le
[fichier NetCDF quotidien](https://data.cci.ceda.ac.uk/thredds/fileServer/esacci/soil_moisture/data/daily_files/COMBINED/v09.2/2024/ESACCI-SOILMOISTURE-L3S-SSMV-COMBINED-20240513000000-fv09.2.nc)
retrouve exactement les 1 574 valeurs retenues et les masques de la fenêtre
OPeNDAP. Ce contrôle porte sur le décodage, il ne mesure pas l’exactitude
des observations sur le terrain.

## Crédits et conditions

ESA Climate Change Initiative et Soil Moisture CCI, TU Wien, VanderSat,
Planet, CESBIO et EODC. [Conditions de réutilisation du CEDA](https://artefacts.ceda.ac.uk/licences/specific_licences/esacci_soilmoisture_terms_and_conditions_v2.pdf).

- W. Dorigo, W. Preimesberger, S. Hahn, R. Van der Schalie, R. De Jeu,
  R. Kidd, N. Rodriguez-Fernandez, M. Hirschi, P. Stradiotti, T. Frederikse,
  A. Gruber et D. Duchemin (2026). [ESA Soil Moisture Climate Change
  Initiative, COMBINED v09.2](https://doi.org/10.5285/d4e66299f5054129b8076fb7502949e1).
  NERC EDS Centre for Environmental Data Analysis.
- A. Gruber, T. Scanlon, R. van der Schalie, W. Wagner et W. Dorigo (2019).
  [Fusion des séries satellitaires](https://doi.org/10.5194/essd-11-717-2019),
  Earth System Science Data 11, 717–739.
- W. Dorigo et coll. (2017). [Apports scientifiques de l’humidité ESA CCI](https://doi.org/10.1016/j.rse.2017.07.001),
  Remote Sensing of Environment.
- W. Preimesberger, T. Scanlon, C.-H. Su, A. Gruber et W. Dorigo (2021).
  [Homogénéisation des ruptures dans les séries](https://doi.org/10.1109/TGRS.2020.3012896),
  IEEE Transactions on Geoscience and Remote Sensing 59, 2845–2862.
