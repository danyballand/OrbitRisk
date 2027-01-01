# Suivre la saison agricole

Dans [Saison](http://127.0.0.1:8000/map/?view=saison&crop=wheat&zone=28&year=2025),
sélectionner un site, une campagne et un mois. Les deux cartes montrent
les pixels effectivement observés à deux dates. Le graphique suit six mois
et la grille compare les huit campagnes, de 2018 à 2025. Le sélecteur
**Valeurs** permet de retrouver la mesure derrière un écart.

La vue [Cultures](FIELDS.md) étend la comparaison à 30 sites de mars à juin.
Elle mesure l’effet du découpage des parcelles sur les prévisions à dates identiques.

À Villars, les 9 et 16 mai 2025, respectivement 4 091 et 4 361 cellules
de blé tendre sont exploitables sur 4 361. Le NDVI passe de 0,886 à 0,856.
Sa moyenne de mai atteint 0,871 et le NDMI moyen atteint 0,526. Le
déficit hydrique du département est de 36,1 mm pour le mois entier.
Ces mesures ont des échelles spatiales et temporelles différentes.

Le cas de la [vigne en Gironde](http://127.0.0.1:8000/map/?view=saison&crop=wine&zone=33&year=2025)
permet de faire la même lecture sur une autre culture. Une couleur plus
sèche peut aussi résulter du stade de végétation, du sol visible entre
les rangs ou d'une intervention agricole. Elle ne suffit pas à diagnostiquer
un stress hydrique.

## Résultats du pilote

**Les probabilités s'améliorent face à la météo seule, mais les alertes
manquent la plupart des baisses.** Au 1er juin, ajouter les trajectoires
de végétation et d'humidité réduit le score de Brier de 4,5 % pour le
blé et de 6,4 % pour la vigne. Cet écart relatif porte sur l'erreur
des probabilités. Il ne correspond pas au pourcentage de baisses détectées.

| Culture et échéance | Fréquence | Météo | Météo et lacunes | Dernier NDVI | Série NDVI | Série NDVI et NDMI | Détections à 50 % | Fausses alertes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Blé · juin | 0,2161 | 0,2054 | 0,2063 | 0,2067 | 0,2012 | **0,1961** | 0/14 | 0 |
| Blé · juillet | **0,2161** | 0,2303 | 0,2311 | 0,2278 | 0,2232 | 0,2173 | 0/14 | 0 |
| Blé · août | 0,2161 | 0,2265 | 0,2281 | 0,2223 | 0,2178 | **0,2084** | 0/14 | 0 |
| Vigne · juin | 0,2795 | 0,2909 | 0,2862 | 0,2803 | 0,2744 | **0,2722** | 3/18 | 5 |
| Vigne · juillet | 0,2795 | 0,2843 | 0,2792 | 0,2830 | **0,2721** | 0,2730 | 1/18 | 1 |
| Vigne · août | **0,2795** | 0,3153 | 0,3026 | 0,3067 | 0,2987 | 0,3021 | 1/18 | 6 |

Les trois colonnes faisant appel aux indices comprennent aussi la météo.
Les détections et fausses alertes concernent la série à deux indices.
Pour la vigne, l'ajout du NDMI à la série NDVI améliore le score de juin
sur quatre années sur cinq. En juillet et août, il dégrade le score global.
Ces écarts restent exploratoires et ne justifient pas de choisir le seuil
ou le calendrier sur ces mêmes campagnes.

- **Blé tendre** — 57 cas en 2022–2025. En 2021, aucun exemple de baisse
  parmi les 29 cas d'apprentissage. Sur les quatre campagnes suivantes,
  trois sites-années manquent d'images exploitables en mars et avril.
  Le modèle apprend sur seulement 3 à 5 baisses selon l'année. Chaque cas
  d'apprentissage comporte au moins une date de publication inconnue.
- **Vigne** — 40 cas en 2021–2025. Les 8 sites sont utilisables sur chaque
  campagne testée. L'apprentissage comprend 4 à 14 baisses selon l'année.

Les 2 208 créneaux contiennent 2 191 observations provenant de 1 684 scènes
Sentinel-2 distinctes. Une scène peut couvrir plusieurs sites. La couverture
locale permet d'en retenir 1 731. Les 17 créneaux sans acquisition compatible
sont gardés dans les exports, de même que les 460 observations écartées.

| Culture | Mois avec 2 dates | Mois avec 1 date | Mois sans mesure | Dates retenues |
| --- | ---: | ---: | ---: | ---: |
| Blé tendre | 424 | 236 | 60 | 1 084 |
| Vigne | 274 | 99 | 11 | 647 |

## Mesures et couverture

Les carrés de 2,56 km de côté proviennent de [Parcelles](PARCEL_SCENES.md).
Le premier essai sur 16 sites donnait très peu d'exemples de baisse du blé
en apprentissage. Pour élargir le pilote, on a retenu tous les sites
où la surface intérieure complète couvre chaque année au moins 50 ha
de blé tendre (15 sites) ou 25 ha de vigne (8 sites). Ce choix dépend de
l'ensemble de la période. Il favorise les grands bassins déjà cultivés.
Ce panel ne représente donc ni la France entière ni les nouveaux terroirs.

- Les masques annuels du [RPG IGN / ASP](https://www.data.gouv.fr/datasets/rpg)
  utilisent les codes BTH et BTP pour le blé tendre, VRC pour la vigne.
  L'usage vinicole de toutes les vignes ne peut pas être confirmé.
  Les parcelles et leur proportion dans le carré peuvent changer d'année
  en année. Une cellule de 20 m exige quatre centres de pixels de 10 m
  à l'intérieur du masque après retrait des bordures.
- Chaque mois de mars à août comporte deux créneaux, du 1 au 15 et du 16
  au dernier jour. Dans chaque créneau, la scène Sentinel-2 L2A ayant
  la plus faible couverture nuageuse sur sa tuile est retenue. Les égalités
  sont résolues par proximité du 8 ou du 23, puis par identifiant.
  Les coordonnées UTM et l'emprise de chaque bande doivent correspondre
  à la grille du masque. Les nuages locaux peuvent encore masquer le site.
- Le lecteur [Earth Search](https://github.com/Element84/earth-search/blob/main/docs/collections/sentinel-2-l2a.md)
  vérifie les échelles et les corrections radiométriques. Les réflectances
  de B04 et B08 à 10 m sont moyennées par blocs de quatre avant le calcul
  des indices. B11 et la classification SCL ont un pas natif de 20 m.
  Les trois bandes doivent être valides sur le bloc entier. On conserve
  les [classes SCL 4, 5 et 6](https://custom-scripts.sentinel-hub.com/custom-scripts/sentinel-2/scene-classification/)
  pour ne pas sélectionner uniquement de la végétation verte.
- Le [NDVI](https://custom-scripts.sentinel-hub.com/custom-scripts/sentinel-2/ndvi/)
  vaut `(B08 − B04) / (B08 + B04)`. Le [NDMI](https://custom-scripts.sentinel-hub.com/sentinel-2/ndmi/)
  vaut ici `(B08 − B11) / (B08 + B11)`. Ils sont calculés aux mêmes endroits.
  La moyenne spatiale exige au moins 25 cellules claires et 60 % des cellules
  du masque. En dessous de ce seuil, les cellules claires restent visibles
  mais la mesure est absente. La carte distingue les pixels invalides en gris
  et l'extérieur du masque en transparent.
- Le mois est la moyenne des dates valides à poids égal. Une seule date
  peut donc représenter le mois. Sans date valide, aucune mesure n'est
  affichée. La valeur de mai peut différer de celle de l'onglet Parcelles
  qui utilise une seule date et des pixels à 10 m.
- Le déficit hydrique climatique mensuel est une moyenne départementale
  issue de [TerraClimate](TRAINING.md). Chaque écart correspond à la
  valeur du mois moins la moyenne du même mois sur les campagnes antérieures
  disponibles depuis 2018. Il faut deux années de référence au minimum.
  La référence météo est indépendante des nuages. Ces écarts servent à
  l'exploration. Les modèles utilisent les valeurs des mois admissibles.

## Que pouvait-on estimer au fil de la saison ?

La cible vaut 1 quand le [rendement départemental](HARVESTS.md) est inférieur
ou égal à 90 % de sa moyenne sur les cinq campagnes précédentes. Un cas
est un couple département et année. Les observations satellitaires ne
couvrent qu'un site par département. Une baisse régionale de production
peut aussi provenir d'une réduction de la surface cultivée, ce que cet
indicateur de rendement ne mesure pas.

| Date simulée | Météo admise | Série satellite admise | Dernier mois NDVI |
| --- | --- | --- | --- |
| 1er juin | janvier à avril | mars et avril | avril |
| 1er juillet | janvier à mai | mars à mai | mai |
| 1er août | janvier à juin | mars à juin | juin |

Un mois entier sépare les observations et l'émission simulée.
Les mesures de juillet et août servent à l'exploration. Le calendrier
réel des récoltes varie et une simulation d'août peut déjà être tardive
pour le blé. Une même échéance ne garantit donc pas partout le même
délai avant récolte.

Pour chaque année test de 2021 à 2025, l'apprentissage s'arrête à N−2.
Les dates de publication connues pour les récoltes d'apprentissage et
leurs cinq antécédents sont contrôlées au 1er juin. Les dates inconnues
restent admises et sont comptées dans `unknown_included`. Il faut deux
années, dix cas et les deux classes. Les mois de mars et avril doivent
fournir au moins une mesure pour que le site entre dans la comparaison.
Les scores sont calculés sur l'intersection des cas effectivement prédits
aux trois dates.

La fréquence historique des baisses fournit un premier repère. Les quatre
autres colonnes utilisent les [six variables météo](TRAINING.md) et
la même régression logistique standardisée avec pénalisation L2, C = 0,1.
Elles ajoutent successivement au modèle météo le NDVI du dernier mois
admissible, la série NDVI depuis mars ou les deux séries NDVI et NDMI.
La médiane d'apprentissage du mois et de l'indice comble une absence
pour le modèle uniquement. Un indicateur signale cette absence. Une
variable entièrement absente en apprentissage est ignorée.

Le détail dépliable et les CSV incluent un contrôle supplémentaire
(`availability`). Il utilise la météo et les mêmes indicateurs de lacunes
que le modèle à deux indices, sans accéder à leurs valeurs. La différence
avec la météo seule inclut en effet l’information que peut apporter
l’absence d’une image exploitable.

Le score de Brier est la moyenne de `(probabilité − résultat observé)²`.
Plus il est bas, mieux c'est. Le gain publié est le Brier du modèle de
référence moins celui du modèle combinant les deux indices. Les bornes
recalculent le gain en retirant successivement chaque année de test,
sans réentraîner. Elles décrivent une sensibilité aux campagnes.
Les alertes sont comptées au seuil fixe de 50 %.

**Ces résultats sont rétrospectifs.** Le [RPG 2025 a été publié en 2026](https://cartes.gouv.fr/aide/fr/partenaires/ign/generalites-ign/actualites/2026-10-rpg2025/).
Les éditions révisées de la météo et des récoltes peuvent aussi différer
des données disponibles au jour simulé. Les départements voisins partagent
parfois la même météo et les mêmes scènes. La fiabilité sur une autre région
ou lors d'une campagne future reste à tester.

## Accès local et reproduction

Le lanceur local expose les routes ci-dessous avec la même clé API et les
mêmes contrôles d'accès que l'Atlas. La consultation fonctionne hors ligne.

| Requête GET | Résultat |
| --- | --- |
| `/v2/season/wheat` ou `/v2/season/wine` | Séries, critères, observations et résultats détaillés |
| `/v2/season/wheat/image/28/2025/5/1/ndmi.png` | Carte du premier créneau de mai, indice `ndmi` ou `ndvi` |
| `/v2/season/wheat/export` ou `/v2/season/wine/export` | Archive par culture, CSV, GeoTIFF et provenance |

Chaque GeoTIFF conserve la projection de la campagne. Les bandes 1 à 24
alternent NDVI et NDMI dans l'ordre des douze quinzaines. Les descriptions
et les métadonnées donnent la date, la scène et la qualité. Si le lecteur
n'applique pas l'échelle et le décalage, utiliser `valeur brute × 0,01 − 1`.
La valeur 255 désigne une absence. La bande 25 indique la culture (0 ou 1).
Les mesures sont calculées avant l'arrondi au centième des cartes.
Conserver les codes départementaux comme texte.

Pour rejouer les simulations et comparer les sorties au jeu embarqué,
utiliser les versions de calcul du pilote.

```sh
python -m pip install -e ".[forecast]" "scikit-learn==1.8.0" "numpy==2.4.6" "scipy==1.17.1"
python scripts/season_benchmark.py --output reports/phase27
```

Pour reconstruire aussi les séries, la première commande interroge le
catalogue et télécharge des fenêtres des quatre bandes. Le cache par défaut
est `data/cache/parcel-series`, configurable par `ORBITRISK_SERIES_CACHE`.
Relancer la collecte pour reprendre un transfert interrompu. Les catalogues
distants peuvent évoluer. Conserver le cache pour reproduire une édition.

```sh
python -m orbitrisk.catalog.season_collect --workers 4
python -m orbitrisk.catalog.season_build
```

Les archives contiennent des données Copernicus Sentinel modifiées
(2018–2025), le RPG IGN / ASP sous Licence Ouverte 2.0, les données
TerraClimate et les sources de récolte détaillées dans `sources.json`.
