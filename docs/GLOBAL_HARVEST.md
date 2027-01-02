# Phase 77 · Rendements nationaux de cinq cultures

En 2025, le rendement du blé atteint **7,2691 t/ha en France** et
**3,5837 t/ha aux États-Unis** dans l’édition FAOSTAT retenue. Un écart
entre pays peut refléter les variétés, l’irrigation, les pratiques agricoles
ou les méthodes statistiques. Ces moyennes ne permettent pas d’en attribuer
la cause au climat seul.

## Couverture

L’extrait couvre 45 années, de 1981 à 2025. Les 27 372 rendements renseignés
concernent 186 pays ou territoires. Ces nombres décrivent le catalogue,
avant les contrôles du calendrier, de la météo et de la profondeur d’historique.

| Produit FAOSTAT | Code produit | Identifiant | Territoires avec au moins une valeur | Valeurs sur 45 ans | Valeurs en 2025 |
| --- | ---: | --- | ---: | ---: | ---: |
| Blé | 15 | `wheat` | 124 | 5 131 | 120 |
| Maïs | 56 | `maize` | 166 | 6 844 | 161 |
| Riz | 27 | `rice` | 124 | 5 054 | 115 |
| Soja | 236 | `soy` | 109 | 3 872 | 101 |
| Pomme de terre | 116 | `potato` | 158 | 6 471 | 151 |

Les définitions des produits nationaux peuvent être plus larges que celles
des [séries départementales Agreste](HARVESTS.md). Le blé, par exemple,
couvre l’ensemble du produit FAOSTAT. Les rendements nationaux ne doivent
pas être raccordés aux séries de blé tendre comme s’il s’agissait d’une
même observation.

## Valeurs, drapeaux et éditions

L’[archive FAOSTAT QCL](https://bulks-faostat.fao.org/production/Production_Crops_Livestock_E_All_Data.zip)
est datée du 31 décembre 2026 dans le [catalogue des éditions](https://bulks-faostat.fao.org/production/datasets_E.json).
Cette édition révisée sert à des **comparaisons rétrospectives**.
La date à laquelle chaque valeur historique aurait pu être utilisée
pour une prévision reste inconnue.

L’élément 5412 porte l’unité `kg/ha` dans le fichier téléchargé.
Le lecteur vérifie cette unité et divise par 1 000 pour obtenir des tonnes
par hectare. L’année est celle de la ligne FAOSTAT. Les observations
de plusieurs saisons d’une même année ne sont pas séparées.

Le champ `flag` restitue le statut du fournisseur, conservé dans chaque
enregistrement de `global_harvest.load()["records"]` avec `iso`, `crop`,
`year` et `value`.

| Statut | Nombre | Interprétation |
| --- | ---: | --- |
| A | 21 130 | Chiffre officiel |
| E | 5 618 | Estimation du fournisseur |
| X | 624 | Organisme externe |
| L | 8 | Données non collectées, valeur nulle au sens JSON |
| Vide | 3 535 | Case vide, valeur nulle au sens JSON |

Les 687 séries de la source donnent 30 915 cellules. Une série absente
pour une culture et un pays ne produit aucune ligne. Pour les séries
présentes, les cases non renseignées restent à `null`, sans interpolation.
Les quatre rendements explicitement nuls du blé en Somalie de 1981 à 1984
sont des estimations marquées E. Ils restent à zéro. La Guadeloupe et
Sainte-Lucie figurent parmi les 188 territoires catalogués mais leurs
séries sont entièrement vides sur cet intervalle.

## Rattachement géographique

Les pays sont appariés par numéro M49 à la [table française de l’ONU](https://unstats.un.org/unsd/methodology/m49/overview/).
Le dictionnaire `names` contient les libellés français par code ISO3.
Le champ `meta.areas` conserve le numéro M49, le code d’aire de la FAO
et le nom d’origine. Le périmètre CHN correspond à la Chine continentale
(M49 156). L’agrégat Chine (159) est exclu.

Le filtre écarte les groupements FAOSTAT et les numéros sans correspondance
dans cette table (058, 158, 159, 200, 230, 736, 810, 890 et 891).
Les rendements des anciennes entités politiques ne sont pas répartis
rétroactivement entre les pays actuels. Un code ISO3 commun ne garantit
pas que les limites ou les périmètres statistiques soient restés constants.

## Contrôles et reproduction

Le contrôle des cinq cultures françaises en 2025 retrouve les rendements
publiés en divisant la production (élément 5510, tonnes) par la surface
récoltée (5312, hectares), à l’arrondi de 0,1 kg/ha près. Pour le blé,
34 263 790 t divisées par 4 713 630 ha donnent 7,2691 t/ha.

La vérification initiale des 27 372 mesures retrouve toutes les valeurs
et tous les drapeaux dans la [diffusion normalisée de la FAO](https://bulks-faostat.fao.org/production/Production_Crops_Livestock_E_All_Data_(Normalized).zip).
Le SHA-256 de cette diffusion était
`063a73195644a9dcbe4cfe72e9a9d66306eb0dc016bcb8628169622e589fa0d1`.

La consultation habituelle lit uniquement l’extrait local
`src/orbitrisk/catalog/global_harvest.json.gz`. Pour reproduire cet extrait,
lancer depuis le dépôt dans l’environnement Python du projet.

```sh
python -m orbitrisk.catalog.global_harvest --output /tmp/global_harvest.json.gz
python -m pytest -q tests/unit/test_global_harvest.py
```

La commande de reconstruction télécharge le ZIP de la FAO et le référentiel
M49. Les options `--archive` et `--territories` acceptent respectivement un
ZIP et une page HTML déjà téléchargés. Une modification de l’archive source
ou du résultat interrompt la reconstruction avant écriture.
Le champ `meta.sha256` porte l’empreinte du ZIP source. Le champ `version`
porte celle du JSON décompressé.

## Attribution

FAO. 2026. [FAOSTAT · Production, Crops and livestock products](https://www.fao.org/faostat/en/#data/QCL).
Consulté le 2 janvier 2027. Licence [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
[Conditions des bases statistiques de la FAO](https://www.fao.org/contact-us/terms/db-terms-of-use/en).
OrbitRisk sélectionne les séries, convertit les unités et ajoute les
correspondances de la Division de statistique des Nations Unies.
