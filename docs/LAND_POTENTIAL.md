# Phases 62 à 66 · Où les conditions agricoles évoluent-elles ensemble ?

[Explorer la maille du nord de la Bretagne](http://127.0.0.1:8000/map/?view=observatoire&tab=potentiel&profile=potato&cell=3688&cap=300&period=2025).
Dans **Potentiel**, choisir une culture, une décennie et un plafond de déficit.
La carte donne la part de la surface étudiée qui satisfait simultanément
les critères. Les barres indiquent quelle part reste après chaque filtre.

La maille 3688, centrée sur 49° N et 3° O, illustre la sensibilité de la
réponse. Elle couvre des terres au-delà d’une seule commune. Le calcul porte
sur 20 421 km², soit 91,09 % de sa surface terrestre dans la grille.

| Pomme de terre | 1982–1991 | 2016–2025 |
| --- | ---: | ---: |
| Score climatique moyen ≥ 70 | 39,92 % | 89,92 % |
| Avec les critères de sol et de pente | 9,88 % | 49,80 % |
| Avec en plus un déficit moyen ≤ 300 mm | 9,88 % | 49,80 % |
| Avec un plafond ramené à 200 mm | 9,88 % | 29,94 % |

Le changement de seuil représente près de 20 points sur la dernière
décennie. Aucune de ces parts ne mesure la surface effectivement plantée.
Elles servent à repérer des zones où une étude agronomique plus fine serait utile.

## Une surface commune pendant 44 saisons

La [grille climatique](EARTH_GRID.md) retient au départ 31 615 pixels de
0,5° avec suffisamment de stations. On garde les 29 616 pixels où les
couches obligatoires sont disponibles sur toutes les périodes. Par exemple,
317 pixels manquent d’évapotranspiration sur toute la série. Les exclusions
peuvent se recouper. Les moyennes spatiales tiennent compte de la latitude.

Le croisement couvre **62 060 413 km²**, soit **42,40 %** des terres de
la grille CRU. Il reste 2 424 mailles de 2° avec au moins un pixel commun.
Les 2 795 autres mailles terrestres sont grisées. Une part faible de
couverture invite à la prudence. Le pays sert de repère géographique.
Les calculs continuent de part et d’autre d’une frontière.

Chaque pixel est évalué avant le regroupement par maille. Dans l’onglet
[Territoires](CLIMATE_TERRITORIES.md), les températures et les pluies sont
d’abord regroupées. Les résultats peuvent donc différer même pour une
culture et une décennie identiques.

## Phases 62 et 63 · Sol et relief

Les hypothèses de départ reprennent les profils du projet. Les bornes
sont incluses. Le sol et le relief restent fixes pour toute la comparaison.

| Profil | Température de saison | Pluie annuelle | pH | Argile | Pente maximale |
| --- | ---: | ---: | ---: | ---: | ---: |
| Pinot noir | 14–16 °C | 700–850 mm | 5,5–7,5 | 10–35 % | 12° |
| Vigne à plage large | 13–21 °C | 700–850 mm | 5,5–7,5 | 10–35 % | 12° |
| Pomme de terre | 15–20 °C | 500–800 mm | 5–6,2 | 5–25 % | 5° |
| Carotte | 15–24 °C | 600–1 200 mm | 5,8–6,8 | 5–20 % | 5° |

Chaque année, la température apporte jusqu’à 70 points et la pluie
jusqu’à 30. Hors de chaque intervalle, la contribution baisse linéairement
jusqu’à zéro à 4 °C ou 400 mm de la limite la plus proche. On conserve
les pixels dont le score moyen atteint 70 sur les dix saisons étudiées.
Les fenêtres sont 1982–1991, 1996–2005, 2006–2015 et 2016–2025.

Le pH, l’argile et les classes de capacité de rétention proviennent de
[GGCMI, HWSD 1.2 via ISIMIP](https://doi.org/10.48364/ISIMIP.942125).
Seuls les pixels identifiés comme sols sont retenus. Les classes de
rétention nulles ou absentes ne contribuent pas à cette moyenne indicative.

L’altitude provient du relief [WorldClim 2.1 dérivé de SRTM](https://www.worldclim.org/data/worldclim21.html)
à 2,5 minutes d’arc. On estime la pente par différences centrées sur les
deux axes, avec correction de la distance selon la latitude. La moyenne
lisse les pentes locales. Seule la pente intervient dans le filtre de
relief. L’altitude et la rétention restent consultables séparément.

## Phase 64 · Déficit climatique saisonnier

Pour chaque mois, on multiplie l’évapotranspiration potentielle de
[CRU-TS v4.10](https://crudata.uea.ac.uk/cru/data/hrg/cru_ts_4.10/) en mm/jour
par le nombre de jours du mois. On cumule les différences positives entre
cette valeur et la pluie mensuelle. Un excédent en avril ne compense donc
pas automatiquement un manque en juillet.

La vigne utilise sept mois, d’avril à octobre au nord et d’octobre à avril
au sud. Les deux autres profils utilisent les quatre premiers mois de ces
saisons. L’année désigne la fin de saison. Le score climatique utilise en
parallèle la pluie de l’année civile entière.

Les quatre plafonds exploratoires de 100, 200, 300 et 400 mm s’appliquent
à la moyenne sur dix saisons de chaque pixel. Le graphique affiche les
valeurs annuelles moyennes sur la maille. Le calcul ignore l’irrigation,
les nappes et la dynamique des réserves du sol. Le déficit ne donne donc
pas le volume d’eau à apporter à la culture.

## Phase 65 · Confronter les scénarios à l’occupation observée

Les cartes [GLAD de l’Université du Maryland](https://www.glad.umd.edu/dataset/croplands)
dérivées de Landsat donnent la part de cultures herbacées pendant cinq
périodes de quatre ans, de 2000–2003 à 2016–2019. On agrège les valeurs
du produit à 0,025° en tenant compte des surfaces. Son emprise géographique
contribue à définir la zone commune. Le pourcentage observé reste indépendant
du calcul de potentiel et des modèles de rendement.

Choisir **Cultures herbacées observées**, puis la période Landsat.
Ces données ne distinguent pas la pomme de terre de la carotte et excluent
les cultures ligneuses comme la vigne. Aucun report de 2019 vers 2025
n’est appliqué.

## Phase 66 · Les données supplémentaires réduisent-elles l’erreur ?

Le tableau compare des rendements annuels français de 2020 à 2025.
Les limites départementales [Etalab 2019](https://etalab-datasets.geo.data.gouv.fr/contours-administratifs/2019/geojson/departements-1000m.geojson)
sont intersectées avec les pixels de 0,5°. Les pondérations utilisent les
surfaces d’intersection en projection équivalente EPSG:6933, toutes
occupations du sol confondues. Un département doit être couvert à 70 %
au moins. Il faut le rendement de l’année testée et cinq rendements
précédents dont la moyenne est strictement positive.

| Profil et unité | Départements | Cas | Moyenne sur 5 ans | Climat | Climat + eau | Climat + eau + sol et pente |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Vigne à plage large · hl/ha | 77 | 434 | **8,823** | 9,787 | 8,931 | 8,876 |
| Pinot noir · hl/ha | 77 | 434 | **8,823** | 9,311 | 8,959 | 8,909 |
| Pomme de terre · t/ha | 94 | 562 | 2,973 | 2,955 | **2,949** | 2,961 |
| Carotte · t/ha | 91 | 541 | **3,552** | 3,839 | 4,002 | 4,025 |

Chaque case donne l’erreur absolue moyenne. Chaque couple département et
campagne a le même poids. Les deux profils de vigne partagent les mêmes
434 rendements DGDDI, tous vins confondus. Avec les rendements Agreste
des deux autres cultures, on obtient **1 537 observations distinctes**.

Le modèle climat et eau réduit l’erreur de **0,81 %** pour la pomme de
terre. Il fait mieux que la moyenne en 2020, 2021, 2023 et 2024. Avec six
campagnes seulement, cet avantage modeste ne suffit pas à démontrer sa
stabilité. Pour la carotte et la vigne, la référence reste la plus précise
sur l’ensemble des campagnes.

### Méthode de calcul

1. Chaque année, calculer les écarts du score et du déficit par rapport
   aux cinq années précédentes. Calculer deux autres variables en appliquant
   d’abord à ces signaux le masque conjoint de sol et de pente sur chaque
   pixel, puis en les agrégeant à l’échelle départementale.
2. Ajuster trois régressions ridge sur une, deux puis quatre variables.
   La cible est l’écart relatif du rendement à sa moyenne sur cinq ans.
   Les données de 2015 à l’année précédant la campagne testée déterminent
   la normalisation et les coefficients. La pénalité est fixée à 10,
   la constante est libre et le rendement estimé est borné à zéro.
3. Évaluer les trois modèles et la moyenne sur les mêmes observations.
   Le plafond de déficit de la carte ne modifie pas ces régressions.

**Limite temporelle** — La pluie annuelle peut inclure des mois postérieurs
à la récolte. Les bases révisées ne reproduisent pas les informations
disponibles à une date d’émission. Cette étude rétrospective ne démontre
donc pas une capacité de prévision avant récolte. Pour les contrôles par
date de disponibilité, voir [Fiabilité des prévisions](CROP_ROBUSTNESS.md).

## Données, contrôles et reconstruction

Le serveur local expose `GET /v2/observatory/land` et
`GET /v2/observatory/land/export` avec la même clé que l’observatoire.
Le ZIP contient les séries annuelles, les parts par scénario et les
résultats par campagne en CSV. Les six GeoTIFF WGS84 couvrent le support,
les données de site et les quatre profils. La valeur −9999 marque les
données manquantes. Le manifeste JSON reprend les versions, les sources et
les empreintes. L’édition hors ligne se reconstruit avec les archives du
dépôt et les dépendances web installées.

```sh
python -m pytest -q tests/unit/test_land.py tests/unit/test_observatory.py
python scripts/observatory_benchmark.py --output reports/phases62-66
```

Seule la reconstruction des couches à partir des sources requiert
l’option Python `land` du projet. Le premier passage avec `--collect`
récupère les fichiers publics manquants et vérifie leurs empreintes.
Retirer cette option pour travailler depuis les caches locaux.

```sh
python -m orbitrisk.catalog.land_build \
  --folder "$HOME/Library/Caches/OrbitRisk/soil-water" \
  --climate "$HOME/Library/Caches/OrbitRisk/cru-ts-4.10" \
  --collect --output /tmp/land_inputs.zip
cmp /tmp/land_inputs.zip src/orbitrisk/catalog/land_inputs.zip
```

Les conditions de la base climatique sont rappelées dans le ZIP et dans
[la documentation de la grille](EARTH_GRID.md). Les fichiers d’origine
et leurs empreintes figurent dans `land_inputs.json` et les manifestes des
archives climatiques. Les sources de récolte sont détaillées dans
`harvestSources` du manifeste du rapport.
