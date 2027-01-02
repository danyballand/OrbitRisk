# Observatoire agricole · phases 52 à 81

Lancer `./scripts/cadastre-local serve` depuis le dépôt sur le Mac configuré,
puis ouvrir [Évolutions → Observatoire](http://127.0.0.1:8000/map/?view=observatoire).
Chaque onglet conserve les paramètres de l’étude dans l’adresse. Pour
consulter les mêmes données sans serveur, ouvrir `bilan.html` dans le dossier
extrait de l’archive. Garder les 24 ZIP à côté du fichier HTML pour pouvoir
télécharger les données.

## Huit questions à explorer

### La météo améliore-t-elle les estimations d’un pays à l’autre ?

[Comparer le maïs brésilien et français](http://127.0.0.1:8000/map/?view=observatoire&tab=monde&crop=maize&iso=BRA&peer=FRA&year=2025&method=specific).
Le volet [International](INTERNATIONAL.md) relie les séries FAOSTAT de
1981 à 2025 aux calendriers régionaux et aux anomalies climatiques.
Comparer la météo par culture à la tendance étrangère sur les 21 campagnes
du bilan. Le gain moyen du maïs dépend fortement de 2022.
Les estimations sont rétrospectives.

### L’humidité du sol améliore-t-elle les estimations ?

[Comparer six méthodes sur le blé tendre](http://127.0.0.1:8000/map/?view=observatoire&tab=rendements&crop=wheat&zone=28&year=2024&month=7&panel=microwave).
Dans [Rendements](SEASON_YIELDS.md), choisir une culture, une date et un
département. Comparer les erreurs sur les mêmes récoltes et vérifier les
effets du retrait d’une campagne ou d’une région. Le sol et les mesures
satellite sont rétrospectifs. Seule la vigne offre ici un volet daté.

### Que pouvait-on estimer avant la récolte ?

[Rejouer les bulletins viticoles de Gironde en 2025](http://127.0.0.1:8000/map/?view=observatoire&tab=avant&zone=33&year=2025&month=7&panel=image).
Les [phases 67 à 71](PREHARVEST.md) estiment le rendement en hl/ha et le
risque de baisse aux 1er mai, juin et juillet. Comparer les sources datées
et les images Sentinel-2, puis révéler le résultat publié. La commande
locale accepte également de nouveaux relevés pour un bulletin individuel.

### Où le climat, le sol, le relief et l’eau sont-ils compatibles ?

[Explorer le potentiel agricole](http://127.0.0.1:8000/map/?view=observatoire&tab=potentiel&profile=potato&cell=3688&cap=300&period=2025).
Les [phases 62 à 66](LAND_POTENTIAL.md) croisent les conditions sur
2 424 mailles, comparent les cultures herbacées observées par Landsat et
testent des modèles sur 1 537 rendements départementaux français.
Faire varier le plafond de déficit moyen pour mesurer la sensibilité de la
carte. Les comparaisons de rendements restent indépendantes de ce seuil.

### Où les changements se maintiennent-ils sur deux décennies ?

[Explorer les territoires](http://127.0.0.1:8000/map/?view=observatoire&tab=territoires&profile=pinot&layer=persistent&cell=4049).
Choisir un profil, zoomer sur une zone puis consulter les écarts selon la
pondération de la température. La [grille de la phase 57](EARTH_GRID.md)
retient 2 598 mailles terrestres avec des observations suffisantes.
Les [phases 58 et 59](EARTH_SHIFT.md) distinguent les changements
persistants. Les [phases 60 et 61](CLIMATE_TERRITORIES.md) permettent d’explorer
la carte et de comparer les résultats aux points et aux études régionales.

### Le climat se rapproche-t-il des besoins d’une culture ?

[Comparer Dinard et le Bordelais](http://127.0.0.1:8000/map/?view=observatoire&tab=climat&profile=pinot&site=dinard&compare=bordeaux&year=2025).
Choisir le pinot noir, puis faire défiler les moyennes sur dix saisons.
Entre 1982–1991 et 2016–2025, la température d’avril à octobre augmente de
1,16 °C à Dinard et de 1,43 °C au point bordelais. Avec 70 % du poids donné
à la température, le score évolue de −0,11 et −23,46 points respectivement.
Passer au profil de vigne plus large ou changer le poids de la pluie pour
voir la sensibilité de ce résultat aux hypothèses.

La [phase 53](CLIMATE_SHIFT.md) rassemble 44 saisons de réanalyse en
28 points de 21 pays. La phase 56 applique quatre profils à ces séries.
Le sol, les pratiques et le rendement observé restent à étudier avant de
conclure sur le potentiel agricole d’un territoire.

### La végétation a-t-elle changé sur la même surface ?

[Examiner une vigne à Pézenas](http://127.0.0.1:8000/map/?view=observatoire&tab=parcelles&crop=wine&zone=34&year=2025&parcel=3846518)
puis [une rotation à Villars](http://127.0.0.1:8000/map/?view=observatoire&tab=parcelles&crop=wheat&zone=28&year=2025&parcel=2973043).
La [phase 54](PARCEL_CHANGE.md) suit 1 854 emprises de 2025 sur 30 sites
français avec 240 extraits Sentinel-2 de mai 2018 à mai 2025. La phase 55
sépare les changements de culture dominante des variations de l’indice de
végétation (NDVI) sur les pixels communs.

Sur 12 978 paires annuelles, 2 163 permettent cette comparaison optique.
Parmi elles, 253 baisses et 342 hausses atteignent le seuil de 0,15.
Les 874 changements de dominante sont comptés séparément. Les autres paires
manquent de données comparables. L’évolution de la végétation peut notamment
dépendre de la date de prise de vue.

### Une bonne prévision dépend-elle d’une seule année ?

[Tester le blé tendre](http://127.0.0.1:8000/map/?view=observatoire&tab=fiabilite&crop=wheat&model=boosting).
Le gain du Gradient Boosting sur la fréquence historique passe de +0,03300
à −0,00378 quand on retire 2024 du bilan. La [phase 52](CROP_ROBUSTNESS.md)
reprend 3 053 cas départementaux pour cinq cultures et contrôle séparément
58 cas viticoles avec images datées. Les deux ensembles peuvent se recouper.
Aucune méthode ne garde un avantage dans tous les contrôles rétrospectifs.
Aucune alerte automatique n’est activée.

## Reproduire l’édition hors ligne

Avec l’environnement Python du projet activé et les dépendances web déjà
installées, exécuter depuis la racine du dépôt les commandes suivantes.

```sh
python -m orbitrisk.catalog.climate_shift_build
python -m orbitrisk.catalog.parcel_change_build --verify
python -m pytest -q tests/unit/test_{climate_shift,parcel_change,crop_robustness,observatory}.py
python -m pytest -q tests/unit/test_earth*.py tests/unit/test_land.py tests/unit/test_preharvest.py tests/unit/test_season_*.py
python -m pytest -q tests/unit/test_global_*.py tests/unit/test_international.py
python scripts/observatory_benchmark.py --output reports/phases77-81
```

Le rapport embarque les données et les images. Les téléchargements associés
contiennent les tables de résultats, les sources et, selon l’étude, les
géométries GeoJSON ou les rasters GeoTIFF. Les fiches de méthode décrivent
les routes de l’API locale, les unités et les règles de comparaison.
