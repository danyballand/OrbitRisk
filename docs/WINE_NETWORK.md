# Phase 46 — Davantage de vignobles améliorent-ils les prévisions ?

[Explorer le Beaujolais au 1er juillet 2024](http://127.0.0.1:8000/map/?view=reseau-vigne&crop=wine&zone=69&year=2024&panel=dated).
Dans **Entraînement → Multirisque**, ouvrir **Comparer avec le sol et les images
satellites** puis **Réseau viticole élargi**. Choisir un département sur la carte
ou dans la liste. La chronologie permet de passer de mai 2018 à mai 2025.
Le bilan peut être limité aux nouveaux sites, aux anciens ou à une campagne.

**Le réseau passe de 10 à 35 départements. Le petit gain observé en juillet
sur le premier réseau ne se confirme pas.** Les 25 nouvelles zones ajoutent
47 récoltes vérifiables aux 11 de la [phase 45](WINE_FUSION.md). Sur ces 58 cas,
la météo avec Sentinel‑2 estime moins bien le risque que la météo seule ou la
fréquence historique des baisses. Aucune alerte n’est activée.

Les [phases 47 à 51](CROP_COMPARISON.md) reprennent ces mêmes 58 récoltes pour vérifier le recalibrage des probabilités, puis étudient cinq cultures dans une analyse rétrospective distincte.

## Ce que l’on compare

Pour chaque simulation au 1er juillet, l’événement est une baisse du rendement
viticole départemental par hectare **d’au moins 10 %** par rapport à la moyenne
des cinq campagnes précédentes. L’image concerne la vigne dans une petite zone.
Le résultat de vérification concerne le département entier.

Le choix du mois reprend le résultat le plus encourageant de la phase 45.
L’étude est donc exploratoire. Les trois probabilités sont calculées sur
les mêmes exemples d’apprentissage et comparées sur les mêmes récoltes.

- **Fréquence** donne la part des baisses observées en apprentissage.
- **Météo** reprend les neuf mesures de gel, chaleur, sécheresse et pluie
  forte de la [phase 44](WINE_RISKS.md) entre mars et mai.
- **Météo + images** ajoute deux indices de mai à la météo.

Le score de Brier est la moyenne des erreurs de probabilité au carré.
Un score bas est préférable. Le gain affiché est le score du repère moins
celui du modèle avec images. Une estimation constante de 50 % donne toujours
un Brier de 0,25 pour cet événement binaire. Les trois méthodes donnent
une erreur supérieure à ce repère sur les 58 vérifications datées.

## Sentinel‑2 avec des éditions antérieures à la simulation

Sur 280 couples département et campagne, 95 ont une mesure de mai admissible à
l’échéance. Après contrôle de la météo, des surfaces et de l’apprentissage,
62 estimations restent possibles. Quatre manquent de rendement de vérification.
Les **58 récoltes vérifiées** couvrent 30 départements et 37 couples station
et année. Les huit campagnes ne fournissent que trois années de test daté.

| Campagne | Avec image | Estimations | Vérifiées | Baisses | Fréquence | Météo | Météo + images |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2023 | 30 | 19 | 18 | 6 | 0,25168 | 0,25879 | 0,26288 |
| 2024 | 30 | 19 | 18 | 13 | 0,39017 | 0,47090 | 0,49393 |
| 2025 | 35 | 24 | 22 | 13 | 0,34009 | 0,45871 | 0,46169 |
| Ensemble | 95 | 62 | 58 | 32 | 0,32820 | 0,40045 | 0,41000 |
| Nouveaux sites seuls | 67 | 51 | 47 | 27 | 0,34107 | 0,40033 | 0,40976 |

L’erreur augmente avec les images chacune des trois années. En retirant
tour à tour une campagne du bilan, sans réentraîner, la dégradation face à
la météo va de 0,00348 à 0,01356. En donnant le même poids à chaque couple
station et campagne, les scores valent 0,33054, 0,41667 et 0,42700. Ces
contrôles ne rendent pas les départements indépendants.

Les probabilités sont particulièrement basses en 2024 et 2025. En 2024,
parmi les cas vérifiables, le risque moyen estimé avec Sentinel‑2 était de
**22,5 %**, pour 13 baisses sur 18, soit **72,2 %**. En 2025, ces chiffres
étaient de 17,1 % et 59,1 %. Même les fréquences historiques sous-estiment
l’ampleur de ces campagnes. Une erreur commune à de nombreux départements
peut peser lourd dans le bilan.

### Que change le seul élargissement de l’apprentissage ?

Les 11 récoltes de juillet de l’ancien test restent toutes vérifiables.
Leurs indices de vigne et les rendements de vérification sont identiques.
Le tableau isole l’effet d’ajouter des données d’apprentissage en maintenant
le même ensemble de test.

| Apprentissage | Vérifiées | Fréquence | Météo | Météo + Sentinel‑2 |
| --- | ---: | ---: | ---: | ---: |
| Sites initiaux | 11 | 0,26031 | 0,30207 | 0,29202 |
| Réseau élargi | 11 | 0,27320 | 0,40095 | 0,41102 |

[En Gironde en 2024](http://127.0.0.1:8000/map/?view=reseau-vigne&crop=wine&zone=33&year=2024&panel=dated),
le NDVI de 0,664 et le NDMI de 0,258 proviennent toujours des images des 9
et 24 mai. L’apprentissage passe de 21 à 96 exemples. Le risque du modèle
avec images passe de 40,5 % à 10,1 %, pour une baisse réelle de 11,7 % du
rendement. La probabilité diminue alors que l’événement s’est produit.

[Dans la Marne en 2025](http://127.0.0.1:8000/map/?view=reseau-vigne&crop=wine&zone=51&year=2025&panel=dated),
les observations du 1er et du 16 mai font passer le risque de 49,2 % avec
la météo seule à 50,4 % avec les images. Le rendement a reculé de 20,8 %.
Ces deux exemples locaux ne déterminent aucun seuil d’alerte.

## Deux séries rétrospectives plus longues

| Source | Années vérifiées | Mesures sur 280 | Estimations | Vérifiées | Fréquence | Météo | Météo + images |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Sentinel‑2, rééditions incluses | 2021–2025 | 271 | 115 | 107 | 0,32772 | 0,39185 | 0,39526 |
| MODIS, végétation départementale | 2019–2025 | 272 | 181 | 170 | 0,28876 | 0,29348 | 0,30658 |

- [Les vignes en mai 2018](http://127.0.0.1:8000/map/?view=reseau-vigne&crop=wine&zone=69&year=2018&panel=retrospective&layer=ndvi)
  sont visibles grâce aux éditions récentes. Les premières images de 2018 et
  2019 ne permettent un apprentissage avec deux campagnes jusqu’à N−2
  qu’à partir de 2021. Les rééditions sont utilisées seulement dans ce volet.
- [Les écarts de végétation de mai 2019](http://127.0.0.1:8000/map/?view=reseau-vigne&crop=wine&zone=69&year=2019&panel=modis&layer=ndvi_anomaly)
  reposent sur les images MODIS Aqua de NASA GIBS. Ces anomalies décrivent
  toute la végétation départementale. Le NDVI de mai et sa variation depuis
  avril sont comparés aux mêmes mois sur au moins trois années valides parmi
  les cinq précédentes. La série remonte à 2009. Le contrôle qualité demande
  70 % de couverture et dix échantillons, y compris pour la paire avril-mai.
  Les versions historiques exactes de MODIS restent inconnues.
- Les **24 groupes régionaux supplémentaires** de 2019 et 2020 conservent
  les éditions SYNOP et Douanes antérieures au 1er juillet. Les stations ont
  été choisies à partir d’un fichier daté du 5 décembre 2020. Leur choix
  est donc rétrospectif pour ces deux années. En 2018 les éditions de récolte
  et de surface nécessaires n’étaient pas encore publiées.

Les trois volets ont des dates, des périmètres et des exemples admissibles
différents. Comparer les modèles **au sein d’une ligne**. Les mêmes récoltes
peuvent figurer dans plusieurs volets.

## Origine et contrôle des images

Les 10 sites initiaux conservent leurs trois fenêtres candidates. Chacun des
25 nouveaux départements a un carré fixe de 2,56 km de côté. Les centres ont
été choisis dans des zones viticoles sans utiliser les rendements. Quatre
centres (02, 47, 51 et 86) ont été recentrés d’après la présence de vigne
dans le registre de 2016. Les centres et coordonnées figurent dans `sites.csv`.
Les carrés échantillonnent le vignoble sans découpage à la limite du département.

Sur les 25 sites ajoutés, le registre parcellaire graphique de l’IGN de N−2
fournit 200 masques de vigne. Les contours sont érodés de 10 m et les cellules
de 20 m doivent être entièrement intérieures à la vigne. La date de publication
des masques reste incertaine. Les surfaces sont susceptibles de changer.
La chronologie ne suit donc pas nécessairement les mêmes ceps.

Le catalogue Earth Search et les bandes Sentinel‑2 L2A hébergées sur AWS
fournissent les prises de mai. Sur 3 554 candidatures compatibles avec les
fenêtres et les projections, la tuile la moins nuageuse de chaque quinzaine
est retenue, avec départage par proximité du 8 ou du 23 puis par identifiant.
Les **400 extraits supplémentaires** proviennent de 316 scènes distinctes.
Le contrôle exige au moins 25 cellules exploitables et 60 % des cellules
du masque. Il reste 319 extraits clairs, dont 104 avec une édition antérieure
au 1er juillet de l’année correspondante. Ces extraits couvrent 192 couples
département et année en rétrospective, dont 67 dans le test daté.

Le NDVI renseigne sur la végétation et le NDMI sur l’humidité du couvert.
Pour chaque date, les fenêtres admissibles ont le même poids. Les dates ont
ensuite le même poids dans la moyenne de mai. La vignette montre la fenêtre
de la dernière date ayant le plus de cellules exploitables. Les grilles
d’affichage sont quantifiées au centième. Les modèles utilisent les moyennes
avant cette quantification.

Le contrôle daté exige que la prise, la création et la mise à jour de la
fiche et la dernière modification des quatre bandes précèdent toutes la date
de simulation. Le filtre précède chaque moyenne, y compris sur les campagnes
d’apprentissage. Une image ancienne rééditée peut servir lors d’une simulation
ultérieure si cette édition était déjà disponible à cette nouvelle échéance.
La sélection des quinzaines a été reconstituée après coup. Le catalogue complet
visible à l’époque n’est pas garanti et aucune substitution n’est faite en cas
d’édition tardive.

## Reproduire et exporter

La région évaluée et toutes ses stations sont retirées de l’apprentissage.
Il faut au moins 95 % des jours complets pour la pluie et la température.
Les rendements des Douanes sont arrêtés à N−2 au plus tard. Il faut dix
exemples, deux campagnes et les deux classes. Les régressions logistiques
utilisent C = 0,1 et standardisent les données sur l’apprentissage seul.
Les résultats de vérification sont joints après calcul des estimations.
Un rendement manquant reste en dehors du score.

Avec le paquet installé et l’option Python `forecast`, ces commandes
recalculent le test hors ligne et génèrent les tableaux et le bilan autonome.

```sh
python -m orbitrisk.catalog.wine_network_build --verify
python scripts/wine_network_benchmark.py --output reports/phase46
```

La commande `python -m orbitrisk.catalog.network_imagery_build --verify`
contrôle aussi les masques et les indices à partir du cache brut local
`~/Library/Caches/OrbitRisk/wine-network` (variable `ORBITRISK_WINE_NETWORK_CACHE`).
Seul le collecteur séparé `python -m orbitrisk.catalog.network_collect --workers 6`
interroge les fournisseurs publics en cas de fichiers manquants. Les éditions
distantes peuvent changer.

Ouvrir `reports/phase46/bilan.html` hors ligne. Les 277 aperçus distincts
sont intégrés dans les deux indices. Le guide de `wine-network.zip` précise les
jointures et les clés de `folds.json`, `models.json`, `sentinel.json` et
`modis.json`. Les 840 lignes du CSV et du GeoJSON incluent les abstentions.
Filtrer par `panel` et `year`. Les empreintes SHA‑256 sont dans `manifest.json`.

L’API locale authentifiée expose `GET /v2/wine-network/wine`. Sous ce
préfixe, `/export` sert le ZIP et `/image/{code}/{year}/{panel}/{index}.png`
sert les cartes NDVI et NDMI pour les volets `dated` et `retrospective`.
Une image indisponible renvoie HTTP 404.
