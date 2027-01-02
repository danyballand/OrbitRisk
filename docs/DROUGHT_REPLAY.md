# Sécheresse viticole, juillet–août 2021 à 2023

**10 déclenchements sur 13 cas évaluables hors sécheresse pluviométrique
(76,9 %).** Dans 4 de ces 13 cas (30,8 %), le rang du NDMI atteint aussi
le quart inférieur de l’historique pendant l’épisode. Le premier chiffre
mesure le signal absolu V2, le second sa coïncidence avec un rang bas.
La qualité des images est rapportée séparément. Ces désaccords avec la pluie
ne prouvent ni l’absence de stress de la vigne ni une erreur d’indemnisation.

[Protocole avant calcul](DROUGHT_PROTOCOL.md) · [30 cas](drought/cases.csv) ·
[10 comparaisons de 2023](drought/sensitivity.csv) · [Périodes](drought/periods.csv)

| Été | Référence | Déclenchements / évaluables | Dont rang bas | Hors sécheresse, déclenchements / évaluables | Dont rang bas |
|---|---|---:|---:|---:|---:|
| 2021 | 2018–2020 | 7/10 | 3 | 6/8 | 2 |
| 2022 | 2019–2021 | 9/10 | 8 | 2/3 | 2 |
| 2023 | 2020–2022 | 7/7 | 3 | 2/2 | 0 |
| **Total** | | **23/27** | **14** | **10/13** | **4** |

Sur les 30 couples parcelle–été, 12 sont secs au sens du protocole,
15 sont non secs et 3 sont sans station admissible. Parmi les 12 secs,
12 déclenchent et 9 ont aussi un rang bas. Deux des 15 non secs n’ont pas
de paire d’images exploitable. Le croisement complet porte donc sur **25 cas**.
Une parcelle sans station est aussi sans paire exploitable. Les dix cas de sensibilité 2023 ne s’ajoutent à aucun de ces dénominateurs.

## Les 30 cas, sans sélection sur le résultat

Le témoin est le cumul de pluie sur 62 jours, comparé au 20e percentile
(P20) des étés complets de 1991–2020 du même poste. Un cumul ≤ P20 donne
« sec ». Les millimètres figurent dans les deux colonnes de pluie.
Le rang est le minimum observé pendant un épisode. « Bas » signifie ≤ 0,25
sur les valeurs non arrondies. Un tiret indique l’absence d’épisode.
Un point d’interrogation signale une information insuffisante.

Sur les sept périodes attendues par été, **U** compte les utilisables,
**M** les manquantes et **R** les inutilisables. **F** compte uniquement
les utilisables de qualité faible ou moyenne, déjà incluses dans U.
Le [détail par période](drought/periods.csv) donne dates, pixels, nuages,
avertissements, NDMI, EMA, rang et nombre de comparaisons.

| Parcelle | Été | Pluie | P20 | Sec | Déclenchement | Rang | Bas | U | M | R | F |
|---|---:|---:|---:|---|---|---:|---|---:|---:|---:|---:|
| Bordeaux Rive Droite 01 | 2021 | ? | ? | ? | non | — | — | 5 | 0 | 2 | 1 |
| Bordeaux Rive Droite 01 | 2022 | ? | ? | ? | oui | 0,000 | oui | 6 | 0 | 1 | 0 |
| Bordeaux Rive Droite 01 | 2023 | ? | ? | ? | ? | ? | ? | 2 | 0 | 5 | 0 |
| Bordeaux Rive Droite 02 | 2021 | 65,7 | 50,34 | non | oui | 0,750 | non | 4 | 0 | 3 | 0 |
| Bordeaux Rive Droite 02 | 2022 | 25,8 | 50,34 | oui | oui | 0,000 | oui | 6 | 0 | 1 | 1 |
| Bordeaux Rive Droite 02 | 2023 | 55,9 | 50,34 | non | oui | 0,333 | non | 4 | 0 | 3 | 2 |
| Médoc 01 | 2021 | 93,9 | 61,72 | non | oui | 0,600 | non | 6 | 0 | 1 | 2 |
| Médoc 01 | 2022 | 40,3 | 61,72 | oui | oui | 0,000 | oui | 4 | 1 | 2 | 0 |
| Médoc 01 | 2023 | 94,8 | 61,72 | non | ? | ? | ? | 3 | 1 | 3 | 0 |
| Médoc 02 | 2021 | 93,9 | 61,72 | non | non | — | — | 4 | 0 | 3 | 1 |
| Médoc 02 | 2022 | 40,3 | 61,72 | oui | oui | 0,000 | oui | 5 | 0 | 2 | 0 |
| Médoc 02 | 2023 | 94,8 | 61,72 | non | ? | ? | ? | 3 | 1 | 3 | 0 |
| Sauternes 01 | 2021 | 68,0 | 59,9 | non | non | — | — | 4 | 0 | 3 | 0 |
| Sauternes 01 | 2022 | 38,1 | 59,9 | oui | oui | 0,000 | oui | 5 | 0 | 2 | 0 |
| Sauternes 01 | 2023 | 86,8 | 59,9 | non | oui | 0,429 | non | 4 | 1 | 2 | 0 |
| Pic Saint-Loup 01 | 2021 | 62,8 | 29,96 | non | oui | 0,300 | non | 6 | 0 | 1 | 0 |
| Pic Saint-Loup 01 | 2022 | 143,3 | 29,96 | non | oui | 0,100 | oui | 6 | 1 | 0 | 0 |
| Pic Saint-Loup 01 | 2023 | 12,2 | 29,96 | oui | oui | 0,700 | non | 5 | 2 | 0 | 1 |
| Pic Saint-Loup 02 | 2021 | 74,1 | 39,44 | non | oui | 0,455 | non | 6 | 0 | 1 | 0 |
| Pic Saint-Loup 02 | 2022 | 126,9 | 39,44 | non | oui | 0,000 | oui | 5 | 1 | 1 | 0 |
| Pic Saint-Loup 02 | 2023 | 14,0 | 39,44 | oui | oui | 0,500 | non | 4 | 2 | 1 | 0 |
| Minervois 01 | 2021 | 31,2 | 32,32 | oui | oui | 0,250 | oui | 4 | 0 | 3 | 0 |
| Minervois 01 | 2022 | 5,0 | 32,32 | oui | oui | 0,250 | oui | 6 | 1 | 0 | 1 |
| Minervois 01 | 2023 | 28,9 | 32,32 | oui | oui | 0,000 | oui | 5 | 1 | 1 | 2 |
| Minervois 02 | 2021 | 42,7 | 26,28 | non | oui | 0,000 | oui | 7 | 0 | 0 | 0 |
| Minervois 02 | 2022 | 7,0 | 26,28 | oui | oui | 0,556 | non | 6 | 1 | 0 | 1 |
| Minervois 02 | 2023 | 25,6 | 26,28 | oui | oui | 0,000 | oui | 5 | 1 | 1 | 2 |
| Béziers 01 | 2021 | 40,2 | 21,8 | non | oui | 0,000 | oui | 7 | 0 | 0 | 1 |
| Béziers 01 | 2022 | 25,6 | 21,8 | non | non | — | — | 6 | 1 | 0 | 1 |
| Béziers 01 | 2023 | 15,1 | 21,8 | oui | oui | 0,000 | oui | 5 | 1 | 1 | 1 |

Les 60 collectes parcelle–année ont abouti, sans échec ni nouvelle tentative au niveau du lot. Les 600 observations incluent
des acquisitions partagées entre parcelles. Sur les **210 périodes cibles**,
148 sont utilisables (131 bonnes, 1 moyenne, 16 faibles), 16 manquent et
46 sont inutilisables. Seuls deux cas ont les sept périodes utilisables.
En 2023, Bordeaux Rive Droite 01 et les deux parcelles du Médoc n’ont
aucune paire adjacente utilisable. On ne les compte pas comme négatives.
Pour les autres cas, des lacunes peuvent encore cacher un épisode.

En 2022, Béziers 01 ne déclenche pas. La rupture entre les deux premières
observations basses réinitialise le lissage. Ce résultat concorde avec
[l’audit temporel](TEMPORAL_AUDIT.md). Les verdicts historiques de la
première version restent archivés séparément.

## Effet de la sécheresse de 2022 dans la référence de 2023

Une année sèche peut abaisser la référence et masquer un signal relatif
en 2023. Le déclenchement absolu dépend seulement de l’EMA de la cible.
**Il reste à 7 sur 7**. Remplacer 2022 par 2019 porte de **3 à 5 sur 7**
le nombre de parcelles avec au moins un rang bas pendant un épisode.
Dans les deux cas qui changent, l’été 2023 est classé non sec par la pluie.
Le remplacement modifie à la fois l’année retirée et celle ajoutée. Il ne
permet pas d’attribuer causalement la différence à 2022 seule.

| Parcelle | Déclenchement dans les deux cas | Rang 2020–2022 | Bas | Rang 2019–2021 | Bas |
|---|---|---:|---|---:|---|
| Bordeaux Rive Droite 01 | ? | ? | ? | ? | ? |
| **Bordeaux Rive Droite 02** | oui | 0,333 | non | 0,000 | oui |
| Médoc 01 | ? | ? | ? | ? | ? |
| Médoc 02 | ? | ? | ? | ? | ? |
| **Sauternes 01** | oui | 0,429 | non | 0,000 | oui |
| Pic Saint-Loup 01 | oui | 0,700 | non | 0,500 | non |
| Pic Saint-Loup 02 | oui | 0,500 | non | 0,600 | non |
| Minervois 01 | oui | 0,000 | oui | 0,000 | oui |
| Minervois 02 | oui | 0,000 | oui | 0,000 | oui |
| Béziers 01 | oui | 0,000 | oui | 0,000 | oui |

## Pluviomètres et limites

Le poste est fixe sur les trois étés. Les [85 postes admissibles](drought/stations.csv)
proviennent des quatre départements prévus. Deux parcelles partagent Salaunes.
Pour Bordeaux Rive Droite 01, le poste admissible le plus proche est à 36,49 km,
au-delà de la limite de 30 km. Les résultats météo manquent pour ses trois étés.

| Parcelle | Poste Météo-France | Distance (km) | Étés de référence complets |
|---|---|---:|---:|
| Bordeaux Rive Droite 01 | Indisponible | ? | — |
| Bordeaux Rive Droite 02 | 33415001 ST GERVAIS | 25,048 | 25 |
| Médoc 01 | 33494001 SALAUNES | 25,471 | 30 |
| Médoc 02 | 33494001 SALAUNES | 18,818 | 30 |
| Sauternes 01 | 33504001 SAUTERNES | 6,58 | 30 |
| Pic Saint-Loup 01 | 34217001 PRADES LE LEZ | 12,019 | 28 |
| Pic Saint-Loup 02 | 30349001 VIC LE FESQ | 12,237 | 30 |
| Minervois 01 | 11185001 LAGRASSE | 5,311 | 29 |
| Minervois 02 | 11203004 LEZIGNAN-CORBIERES | 9,003 | 30 |
| Béziers 01 | 34209002 BEZIERS-VIAS | 7,872 | 27 |

Un orage peut relever le cumul de deux mois sans empêcher le stress hydrique
avant ou après sa survenue. Le sol, la chaleur, les pratiques culturales et
l’irrigation ne sont pas pris en compte par ce témoin. Les parcelles ont
été délimitées en 2023 et leur usage antérieur n’est pas garanti. Avec
dix parcelles voisines par groupes, huit postes et seulement trois étés
dont un déjà étudié, ces fréquences ne sont pas des taux généralisables.

## Vérification et provenance

Les [scènes](drought/scenes.csv) sont les identifiants Sentinel‑2 L2A
retenus sur [Planetary Computer](https://planetarycomputer.microsoft.com/dataset/sentinel-2-l2a).
Le cache local ne lit que B08, B11 et SCL, les trois bandes nécessaires
au NDMI masqué. Le pilote V2 applique ensuite ses propres règles aux pixels
et aux dates. Les [mesures avant composition](drought/observations.csv)
incluent aussi les images rejetées. Les [périodes](drought/periods.csv)
contiennent 210 lignes principales et 70 lignes de sensibilité, distinguées
par la référence. Chaque créneau de dix jours suit l’ancre du protocole. La première période peut commencer en juin. Seules les
images du 1er juillet au 31 août entrent dans la cible.

Le moteur compare chaque date aux observations valides à ±20 jours du
même rang calendaire parmi les trois années choisies, avec au moins trois
observations. Leur répartition entre années peut varier d’une période à
l’autre. Pour 2023 sans 2022, l’ancre recule de 37 pas de dix jours et
seules les images de 2019, 2020, 2021 et 2023 sont fournies au moteur.
Les deux versions partagent ainsi exactement les mêmes périodes cibles.
Les champs CSV vides de déclenchement ou de météo sont indéterminés.
Un rang vide est sans objet sans épisode, indéterminé si son support manque.

Les [relevés quotidiens](drought/daily_rain.csv) des étés complets retenus,
les [cumuls, appariements, URL et empreintes SHA-256](drought/weather.json)
permettent de vérifier les calculs sans réseau. Les archives QUOT de
[Météo-France](https://www.data.gouv.fr/datasets/donnees-climatologiques-de-base-quotidiennes)
sont celles de 1950–2024 datées de décembre 2026. RR suit le jour attribué
par Météo-France (06 h UTC à 06 h UTC le lendemain), avec QRR 0 ou 1
([descriptif des champs](https://meteofrance.s3.sbg.io.cloud.ovh.net/data/synchro_ftp/BASE/QUOT/Q_descriptif_champs_RR-T-Vent.csv)).
Ne pas substituer silencieusement les éditions suivantes si les URL tournent.

Depuis la racine du dépôt, après installation des dépendances de développement,
la vérification hors ligne reconstitue les sélections, l’EMA, les rangs,
les décisions et les contrôles météo.

```sh
python -m pytest -q tests/unit/test_drought_replay.py
```

Pour refaire les calculs sur les pixels, utiliser un répertoire neuf et
comparer les identifiants de scènes avant d’interpréter un écart. Relancer la
collecte dans ce même répertoire reprend les lots en échec. La commande de
rejeu conserve un cas par couple parcelle–été même si un lot manque.

```sh
work=$(mktemp -d)
python scripts/collect_drought.py "$work/scenes"
python scripts/replay_drought.py "$work/scenes" docs/drought/weather.json "$work/result"
diff docs/drought/scenes.csv "$work/result/scenes.csv"
diff docs/drought/cases.csv "$work/result/cases.csv"
diff docs/drought/sensitivity.csv "$work/result/sensitivity.csv"
```

Pour refaire également la sélection des stations depuis les quatre archives
originales, exécuter `python scripts/drought_weather.py CHEMIN_QUOT "$work/rain"`.
Les fichiers source complets et les rasters bruts ne sont pas redistribués.

Contient des données Copernicus Sentinel modifiées (2018–2023).
Contours et masques ASP / IGN, RPG 2023. Données météorologiques
Météo-France, Licence Ouverte 2.0. Collecte satellite du 2 janvier 2027.
