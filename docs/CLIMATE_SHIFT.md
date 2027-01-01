# Phases 53 et 56 — Un climat plus proche des besoins d’une culture ?

[Comparer le pays de Dinard au Bordelais](http://127.0.0.1:8000/map/?view=observatoire&tab=climat&profile=pinot&site=dinard&compare=bordeaux&year=2025)
dans **Observatoire → Climat mondial**. La carte compare quatre profils
agricoles en **28 points fixes dans 21 pays**. Un point décrit la météo
d’une maille de réanalyse. L’étude ne mesure ni la surface exploitable d’une
région ni le rendement d’une culture.

## Essayer la comparaison

Sélectionner le profil **Vigne · pinot noir** et la période 2016–2025.
La référence est 1982–1991. Chaque valeur est une moyenne de dix saisons.
Les températures et les journées chaudes concernent la saison d’avril à
octobre, les précipitations couvrent toute l’année civile.

| Point et période | Température | Jours à 30 °C ou plus | Pluie | Saturation racinaire | Compatibilité sur 100 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Pays de Dinard, 1982–1991 | 14,52 °C | 1,0 | 707,1 mm | 55,3 % | 93,72 |
| Pays de Dinard, 2016–2025 | 15,68 °C | 3,4 | 704,3 mm | 49,8 % | 93,61 |
| Bordelais, 1982–1991 | 17,09 °C | 29,5 | 764,8 mm | 57,6 % | 75,42 |
| Bordelais, 2016–2025 | 18,52 °C | 46,0 | 727,2 mm | 54,7 % | 51,96 |

**Le choix du profil change la lecture.** Près de Dinard, la température
moyenne de saison augmente de 1,16 °C. Elle était déjà dans la plage cible
du pinot noir pendant la première période. Le score reste presque constant
alors que la saturation racinaire diminue de 5,54 points. Dans le Bordelais,
la baisse de 23,46 points pour le pinot noir disparaît si on élargit
[l’intervalle de température de la vigne](http://127.0.0.1:8000/map/?view=observatoire&tab=climat&profile=wine&site=bordeaux&compare=dinard&year=2025).
Cela ne permet pas de déduire une évolution de la qualité des vins.

Comparer ensuite [la pomme de terre à Dinard et à Trèves](http://127.0.0.1:8000/map/?view=observatoire&tab=climat&profile=potato&site=dinard&compare=trier&year=2025).
Le calendrier raccourci et les autres seuils conduisent à un résultat
différent. Voici les changements de score en points entre les deux périodes.
Les chiffres sont arrondis après soustraction.

| Point | Pinot noir | Vigne, plage large | Pomme de terre | Carotte |
| --- | ---: | ---: | ---: | ---: |
| Pays de Dinard, France | −0,11 | +2,35 | +18,26 | +16,89 |
| Bordelais, France | −23,46 | +0,26 | +0,27 | −2,08 |
| Trèves, Allemagne | +19,94 | +6,51 | +33,78 | +32,66 |
| Salem, États-Unis | +4,30 | −0,72 | +15,35 | +12,06 |
| Serra Gaúcha, Brésil | −2,13 | +1,26 | −2,27 | +5,38 |
| Curicó, Chili | −19,15 | −17,80 | −14,29 | −16,55 |
| Meknès, Maroc | −4,15 | −26,57 | −33,13 | −4,72 |

## Phase 53 — Des séries comparables dans les deux hémisphères

Les [coordonnées du réseau](../src/orbitrisk/catalog/climate_shift_build.py)
sont fixes sur toute la période. Les points permettent de comparer des lieux
en Europe, en Asie, en Afrique, en Amérique du Nord et du Sud et en Océanie.
Ils n’ont pas été pondérés par les surfaces cultivées. Le Bordelais et le
pays de Dinard reprennent les coordonnées de [Satellite et météo](WORLD.md).

Le [connecteur existant](../src/orbitrisk/catalog/world_weather.py) utilise
[NASA POWER](https://power.larc.nasa.gov/docs/services/api/temporal/daily/)
et la réanalyse MERRA-2, du 1er janvier 1981 au 31 décembre 2025 en UTC.
Il vérifie les coordonnées demandées, la source, les unités, les dates et
les valeurs de remplissage. Une série journalière lacunaire empêche la
construction de l’édition. Aucune valeur manquante n’est remplacée par zéro.

Les 15 120 observations mensuelles conservent quatre mesures.

- `temp` est la température moyenne à 2 m (T2M) en °C.
- `rain` est le cumul des précipitations corrigées (PRECTOTCORR) en mm,
  arrondi au centième à l’échelle du mois.
- `hot` compte les jours dont la maximale à 2 m (T2M_MAX) atteint 30 °C.
- `soil` est la saturation relative de la zone racinaire de 0 à 100 cm
  (GWETROOT), en fraction dans les observations mensuelles et en pourcentage
  dans les résultats saisonniers.

Les moyennes de température et de saturation pondèrent les mois par le nombre
de jours, y compris les 29 février. Les jours chauds sont additionnés sur la
saison. La pluie reste celle de janvier à décembre de l’année indiquée, même
si certains mois suivent la récolte. L’étude est donc rétrospective.

## Phase 56 — Calculer puis suivre la compatibilité climatique

Les [profils de l’Atlas régional](ATLAS.md) définissent les intervalles
suivants. L’Atlas utilise TerraClimate et des mailles différentes. On peut
comparer les hypothèses, mais il faut éviter de raccorder les séries des deux
sources pour calculer un changement.

| Profil | Température cible | Pluie cible | Nord | Sud |
| --- | ---: | ---: | --- | --- |
| Vigne · pinot noir | 14–16 °C | 700–850 mm | avril–octobre | octobre–avril |
| Vigne · plage large | 13–21 °C | 700–850 mm | avril–octobre | octobre–avril |
| Pomme de terre | 15–20 °C | 500–800 mm | avril–juillet | octobre–janvier |
| Carotte | 15–24 °C | 600–1 200 mm | avril–juillet | octobre–janvier |

Dans l’hémisphère Sud, la saison est attribuée à l’année de son dernier mois.
Ainsi, à [Serra Gaúcha au Brésil](http://127.0.0.1:8000/map/?view=observatoire&tab=climat&profile=wine&site=serra&compare=bordeaux&year=2025)
la saison viticole 1982 commence en octobre 1981 et s’achève en avril 1982. Les séries comparées
commencent en 1982 pour tous les sites et comprennent 44 saisons complètes.

Pour chaque année, dT et dP mesurent la distance à l’intervalle de température
et de pluie. La distance vaut zéro lorsque la valeur appartient à l’intervalle.
Le score attribue par défaut un poids w de 70 à la température.

```text
score = w × max(0, 1 − dT / 4) + (100 − w) × max(0, 1 − dP / 400)
```

On moyenne les scores annuels de dix saisons successives. Noter la moyenne
décennale de température et de pluie directement masquerait les années
défavorables. Deux fenêtres décalées d’une seule année partagent neuf
saisons. Une comparaison avec 1982–1991 est sans chevauchement à partir de
1992–2001. Les changements observés ne constituent pas un test statistique.

Le résultat dépend du poids retenu. Avec 50 % pour la température, le score
du pinot noir à Dinard progresse de 2,16 points. À 90 %, il perd 2,38 points.
Le signe de l’écart est donc sensible au réglage. Dans le Bordelais, la baisse
demeure dans les deux scénarios, de 16,51 à 30,41 points.

La chaleur extrême et la saturation du sol sont des diagnostics distincts du
score. Le maillage de la réanalyse peut lisser le relief et les contrastes
côtiers. La variété, le sol, l’irrigation, le gel tardif et les pratiques
agricoles peuvent modifier profondément la réponse locale. La présence d’une
culture sur le point étudié n’est pas requise.

## Export et vérification

L’API locale authentifiée expose `GET /v2/observatory/climate` et
`GET /v2/observatory/climate/export`. Dans le ZIP, `annual.csv` contient
4 928 lignes de résultats et `windows.csv` les 3 920 moyennes glissantes.
Le fichier `changes.geojson` rassemble 112 points avec un profil par ligne.
Filtrer sur `profile`. Les clés `score50` et `score90` décrivent les deux
pondérations supplémentaires. Le fichier `sources.json` conserve les URL
et les empreintes des réponses journalières. Les agrégats mensuels suffisent
pour recalculer les résultats.

Depuis le dépôt, ces commandes vérifient hors ligne les données embarquées
et les exports.

```sh
python -m orbitrisk.catalog.climate_shift_build
python -m pytest -q tests/unit/test_climate_shift.py
```

Pour reconstruire l’édition à partir du cache journalier local
`data/cache/world/weather`, ajouter `--collect` à la première commande.
Cette option peut interroger NASA POWER si une réponse manque. Le fournisseur
peut réviser les observations.
