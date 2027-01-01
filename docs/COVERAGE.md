# Phase 36 — Plus d’années et de départements améliorent-ils la prévision viticole ?

**L’élargissement du réseau ne suffit pas à améliorer les prévisions.**
Sur les mêmes 289 récoltes vérifiables, le modèle météo entraîné sur le
réseau élargi depuis 2014 repère 4 baisses sur 145 au seuil de 50 %.
Le modèle formé sur les 30 sites d’origine depuis 2018 en repère 8,
avec 5 fausses alertes. Tous deux manquent les 44 baisses de 2021
et les 28 de 2025. Les résultats restent insuffisants pour un service d’alerte.

La [phase 37](VINEYARDS.md) mesure les écarts aux printemps précédents à chaque station et compare les images de dix sites avec les déclarations de vigne de 2018.

## Explorer la carte

Ouvrir **Entraînement → Réseau** et choisir une campagne et un modèle.
Le clic sur un département affiche la station de référence, la météo,
la prévision du 1er juillet et le rendement observé après la récolte.
La carte de prévision affiche une probabilité. La carte d’observation
indique si le rendement par hectare a baissé d’au moins 10 % par rapport
à la moyenne des cinq campagnes précédentes. La carte d’erreur soustrait
à la probabilité le résultat observé, 100 % en cas de baisse et 0 % sinon.

- [Charente en 2024](http://127.0.0.1:8000/map/?view=reseau&crop=wine&zone=16&year=2024).
  Le réseau élargi estime le risque à 50,6 %. Le rendement diminue de
  25,2 %. La station de Limoges-Bellegarde, à 78,1 km du point de référence,
  donne les mêmes entrées à la Haute-Vienne et à la Creuse. La prévision
  en Creuse reste invérifiable.
- [Gironde en 2025](http://127.0.0.1:8000/map/?view=reseau&crop=wine&zone=33&year=2025&layer=error).
  Après entraînement sur 543 récoltes hors Nouvelle-Aquitaine, le risque
  est de 17,7 %. Le rendement baisse de 10,5 %. Le lien **Printemps**
  permet de revoir les images du site et le modèle satellite de la
  [phase 35](SPRING.md).

## Ce qui a changé

Le réseau météo passe de 30 sites à 96 départements métropolitains, Corse
comprise. L’historique des printemps couvre désormais 2014 à 2025 et les
simulations au 1er juillet commencent en 2021. Les 30 sites initiaux
conservent leurs coordonnées, leurs stations et leurs images. Les 66
départements supplémentaires utilisent la météo. Aucune trajectoire
satellite n’y est imputée.

Pour mesurer séparément l’effet des années et celui du nombre de sites,
on croise deux dates de début et deux réseaux d’apprentissage. Tous les
modèles météo sont testés sur les **mêmes** départements et années, y
compris dans les régions absentes du pilote initial. Chaque région cible
est entièrement exclue de son propre apprentissage. Les effectifs
d’apprentissage indiqués dans le tableau sont les médianes observées
sur les 289 prévisions vérifiées.

| Apprentissage | Exemples | Brier | Brier par station et année | Détections sur 145 | Fausses alertes |
| --- | ---: | ---: | ---: | ---: | ---: |
| Fréquence historique du réseau élargi | 439 | 0,3023 | 0,2870 | 0 | 0 |
| 30 sites depuis 2018 | 64 | 0,2949 | 0,2811 | 8 | 5 |
| 30 sites depuis 2014 | 156 | 0,2979 | 0,2833 | 7 | 2 |
| 96 sites depuis 2018 | 189 | 0,3226 | 0,3075 | 0 | 2 |
| 96 sites depuis 2014 | 439 | 0,2973 | 0,2860 | 4 | 0 |
| 96 sites depuis 2014, sans station commune | 420 | 0,2976 | 0,2861 | 6 | 0 |

Le Brier est la moyenne des écarts au carré entre probabilité et résultat
0 ou 1. Plus il est bas, plus les prévisions sont proches des observations.
La référence est toujours la part des baisses dans l’apprentissage du
réseau élargi depuis 2014, recalculée par campagne et région. Elle peut
donc différer de la fréquence du modèle d’origine dans Printemps.

Les 289 observations vérifiables proviennent de 75 départements, de
12 régions et de **131 couples station et année**. On a aussi calculé
l’erreur moyenne au sein de chaque couple puis la moyenne entre couples.
Le gain du réseau élargi par rapport à la fréquence tombe alors de 0,0050
à 0,0010. Cette pondération limite l’influence des stations partagées.
Les années et territoires proches peuvent toujours se ressembler.

## Résultats du réseau élargi depuis 2014

| Campagne | Prévisions sur 96 | Vérifiables | Baisses | Repérées | Brier | Brier de référence |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 2021 | 66 | 55 | 44 | 0 | 0,4349 | 0,4552 |
| 2022 | 72 | 58 | 6 | 0 | 0,1007 | 0,1112 |
| 2023 | 66 | 52 | 16 | 0 | 0,2253 | 0,2168 |
| 2024 | 84 | 65 | 51 | 4 | 0,3867 | 0,4246 |
| 2025 | 76 | 59 | 28 | 0 | 0,3272 | 0,2881 |
| Ensemble | 364 | 289 | 145 | 4 | 0,2973 | 0,3023 |

Sur 480 cas possibles, 36 manquent de surface viticole positive documentée
entre N−6 et N−2. Les données de pluie sont insuffisantes pour 72 autres
et les températures pour 8. Sur les 364 prévisions restantes, 75 n’ont
pas les six rendements nécessaires à la vérification. Parmi les cinq
alertes émises, quatre sont vérifiées et une demeure inconnue. Les
abstentions et les alertes invérifiables sont exclues des taux de succès.

Les détections du Cantal et de Haute-Loire reposent sur la station du
Puy-Loudes. Celles de Charente et de Haute-Vienne reposent sur
Limoges-Bellegarde. **Les quatre détections se concentrent donc sur deux
stations en 2024.** Trois concernent des surfaces historiques inférieures
à 15 ha. Pour les sites dont la dernière surface positive connue atteint
1 000 ha, le réseau élargi repère 1 baisse sur 76 parmi 147 récoltes
vérifiées. Sans les résultats de 2024, son Brier dépasse de 0,0046 celui
de la fréquence. Le gain varie de −0,0046 à +0,0163 lorsqu’on retire
une campagne à la fois, sans réentraîner.

### Comparaisons avec les phases précédentes

- Les 66 nouveaux départements apportent 199 récoltes vérifiables.
  Les 20 autres observations ajoutées aux 70 de la phase 35 viennent
  de la campagne 2021 des sites pilotes.
- Sur les 70 récoltes communes de 2022 à 2025, le modèle des 30 sites
  reproduit le Brier de la phase 35, soit 0,2130. Le modèle élargi
  atteint 0,2215. Le critère de surface viticole écarte deux prévisions
  anciennes sans résultat vérifiable.
- Sur les 47 récoltes avec suivi Sentinel-2, la trajectoire de la phase 35
  atteint 0,2509, la météo élargie 0,2690 et leur moyenne à parts égales
  0,2567. Cette combinaison manque les 20 baisses avec une fausse alerte.
  La trajectoire seule en repère cinq, toutes en 2024. Le mélange à
  poids fixes reste exploratoire.

## Sources et précautions

- Les printemps 2014–2025 utilisent 36 [archives SYNOP de Météo-France](https://www.data.gouv.fr/datasets/archive-synop-omm).
  Le calcul de la pluie, du gel et des températures suit les
  [règles de la phase 35](SPRING.md). Les mesures toutes les trois
  heures s’arrêtent le 31 mai à 21 h UTC. Le modèle utilise la moyenne
  de mai, le cumul de pluie sur les trois mois, le nombre de jours sous
  0 °C, le nombre de jours atteignant 25 °C et la plus longue série
  de ces jours chauds. Chaque mois doit couvrir 98 % des intervalles
  de pluie. Sur les 504 couples de station et année candidats, 422
  franchissent les contrôles de pluie et de température.
- En mars 2015 et mai 2016, les archives contiennent 44 horaires
  dupliqués. On conserve une mesure par horaire et on écarte les champs
  contradictoires. Les températures et pluies à trois heures concordent
  dans les doublons. Les éditions des fichiers sont figées par empreinte
  et date de modification. Les éditions 2014 et 2015 datent de 2015.
- La liste fixe comprend 42 stations actives en mai 2018 avec leurs
  [positions NOAA ISD](https://www.ncei.noaa.gov/pub/data/noaa/2018/)
  datées du 5 décembre 2020. Juillet 2021 est la première échéance retenue.
  On fixe la station la plus proche une fois pour toutes. 41 sont utilisées,
  dont 12 desservent plusieurs régions. Les distances vont de 5,0 à
  109,7 km, avec une médiane de 47,5 km. Une seule station peut mal
  représenter un vignoble départemental.
- Pour chaque nouveau site, le point de référence est le centroïde en
  Lambert-93 de la plus grande composante du département, avec repli
  sur un point intérieur dans les Hauts-de-Seine. Les [contours Etalab
  de 2019](https://etalab-datasets.geo.data.gouv.fr/contours-administratifs/2019/geojson/departements-1000m.geojson)
  sont simplifiés à 1 km. La copie a été modifiée le 4 mai 2026.
  C’est un découpage d’étude fixé après coup sans tenir compte des
  récoltes. Sa disponibilité historique à l’identique reste inconnue.
  L’interface conserve le fond schématique Etalab 2025 de Récoltes.
- Les [17 éditions des Douanes](https://www.douane.gouv.fr/la-douane/opendata/mots-cles/recolte)
  fournissent les rendements de 2009 à 2025. Une étiquette d’apprentissage
  exige six années de rendement disponibles avant le 1er juillet simulé.
  Les données d’apprentissage s’arrêtent au plus tard en N−2.
  La standardisation est ajustée uniquement dans chaque échantillon
  d’apprentissage. La régression logistique fixe C à 0,1, avec au moins
  dix exemples, deux classes et deux campagnes. Les résultats finaux
  rejoignent les prévisions après les calculs. Le blé, le maïs, la pomme
  de terre et la carotte ne disposent toujours pas d’éditions historiques
  suffisantes pour ce protocole.

## Utiliser les fichiers et reproduire le calcul

La commande suivante fonctionne hors ligne avec le paquet du projet.

```sh
python scripts/coverage_benchmark.py --output reports/phase36
```

Ouvrir `bilan.html` dans un navigateur. Les deux couches GeoJSON en
longitude et latitude WGS 84 sont lisibles dans un SIG. Filtrer
`predictions.geojson` sur `year` pour afficher une campagne à la fois.
Le champ `as_of` correspond au 1er juillet simulé. `p_full` donne le
risque entre 0 et 1. `actual` vaut 1 pour une baisse, 0 pour une absence
de baisse et reste vide si le résultat est inconnu. `stations.geojson`
localise les 504 observations des 42 stations candidates.

`coverage-wine.zip` contient ces couches, les tableaux CSV, les contours,
les versions des sources, les observations mensuelles, les 640 exemples
d’entraînement distincts et les 310 ajustements avec leurs coefficients.
Lire les codes départementaux et les identifiants de station comme du texte.
Le détail des colonnes se trouve dans `LIRE.txt`. L’API locale authentifiée
expose `GET /v2/coverage/wine` et `GET /v2/coverage/wine/export`.

Pour reconstruire depuis les sources, utiliser l’option Python `forecast`.
Les trois premières commandes complètent les caches si nécessaire.
Le dernier contrôle recalcule les prévisions hors ligne, vérifie les
contenus et laisse l’archive intacte.

```sh
python -m orbitrisk.catalog.coverage_sites
python -m orbitrisk.catalog.dated_weather
python -m orbitrisk.catalog.coverage_weather
python -m orbitrisk.catalog.coverage_build --verify
```

Les répertoires sont configurables par `ORBITRISK_COVERAGE_CACHE` et
`ORBITRISK_WEATHER_CACHE`. Une révision des fichiers par les fournisseurs
peut empêcher leur reproduction à l’identique.
