# Phase 52 — Le gain de prévision résiste-t-il à une mauvaise campagne ?

[Ouvrir le contrôle du blé tendre](http://127.0.0.1:8000/map/?view=observatoire&tab=fiabilite&crop=wheat&model=boosting).
Les six méthodes de la [phase 51](CROP_COMPARISON.md) reprennent exactement
les mêmes probabilités au 1er juillet et les mêmes récoltes. Un septième
résultat teste le choix d’une méthode sur le seul passé. L’objectif reste une
baisse du rendement départemental par hectare d’au moins 10 % par rapport à
la moyenne des cinq campagnes précédentes.

Un **gain positif** signifie que l’erreur quadratique moyenne sur les
probabilités, ou score de Brier, est plus faible que celle de la fréquence
historique des baisses. Les gains sont calculés avant arrondi. Le biais est
le risque moyen estimé moins la proportion de baisses constatées. Une valeur
négative indique une sous-estimation.

## Les campagnes changent le classement

Le tableau retient pour chaque culture la méthode fixe ayant le plus faible
Brier sur toute la période, fréquence comprise. Ce classement est rétrospectif.
Les deux dernières colonnes donnent les centiles de sensibilité par campagne
et le gain minimal après le retrait d’une région du bilan.

| Culture et méthode | Cas | Gain | Centiles 5 à 95 | Minimum sans une région |
| --- | ---: | ---: | ---: | ---: |
| Vigne · recalibrée | 500 | +0,01195 | −0,02545 à +0,05235 | +0,00999 |
| Blé tendre · Gradient Boosting | 649 | +0,03300 | −0,01317 à +0,10260 | +0,02559 |
| Maïs grain · recalibrée | 630 | +0,01379 | −0,00293 à +0,03246 | +0,01291 |
| Pomme de terre · fréquence | 649 | 0 | 0 à 0 | 0 |
| Carotte · ExtraTrees | 625 | +0,00005 | −0,00198 à +0,00198 | −0,00097 |

**Aucune des méthodes étudiées sur les cinq cultures entre 2019 et 2025
ne conserve un gain positif dans tous les contrôles.** Pour le blé, le
Gradient Boosting résiste au retrait de chaque région mais perd son avantage
quand on retire 2024. Son gain passe alors à −0,00378. Pour le maïs, la
logistique recalibrée corrige uniquement le niveau de la fréquence. Sur
les 451 cas où le recul permet le recalibrage, le signal local a toujours
un poids nul. Voir la [méthode de recalibrage](CROP_MODELS.md).

### Contrôle distinct sur les vignes avec images datées

Les 58 cas vérifiés en 2023–2025 reprennent les données du [réseau de
vignes](WINE_NETWORK.md). Ils peuvent aussi apparaître dans le bilan
rétrospectif. Les deux volets ne s’additionnent pas.

La correction du risque donne un Brier de 0,28276 contre 0,32820 pour la
fréquence. Le gain de 0,04544 reste positif après le retrait de chaque
campagne ou région. Les centiles 5 et 95 valent +0,00670 et +0,08418.
**Ce test repose sur trois campagnes seulement.** Sur 58 cas, la correction
reprend la fréquence sans ajustement dans 18 cas, corrige cette fréquence
seule dans 22 cas et garde le signal local dans 18 cas. Le risque moyen
reste inférieur de 19,1 points au taux de baisse constaté. Le Brier reste
supérieur à celui d’une probabilité constante de 50 %, soit 0,25.

## Ce que l’on retire et ce que l’on conserve

1. Chaque couple département et campagne vérifiable reçoit le même poids,
   quelle que soit sa superficie. Une estimation dont le rendement final
   manque est comptée dans les émissions et exclue du score pour tous les
   modèles. Les prévisions d’une même récolte restent groupées.
2. On retire tour à tour une campagne entière, puis une région entière,
   sans réentraîner les modèles ni recalculer les choix passés. On mesure
   le changement du gain national sur les couples restants.
3. On rééchantillonne des **campagnes entières avec remise**. Pour sept
   campagnes, chaque tirage comporte sept campagnes. Une année tirée deux
   fois conserve deux fois l’ensemble de ses départements. Les effectifs
   peuvent donc varier entre les tirages. Le score de chaque tirage donne
   le même poids à chaque récolte tirée, répétitions comprises.
4. Le calcul couvre les 823 543 tirages ordonnés possibles sur sept
   campagnes en regroupant les 1 716 combinaisons par leur multiplicité.
   Pour trois campagnes il y a 27 tirages ordonnés. Chaque centile est la
   première valeur dont la fréquence cumulée atteint la proportion visée.

Un gain est qualifié de stable sur ce test si le gain global, son centile 5,
le minimum sans une région et le minimum sans une campagne sont tous
strictement positifs. Un autre gain positif est qualifié de fragile.
L’égalité avec la fréquence est classée sans gain. Ces critères décrivent
la sensibilité du bilan. Les années peuvent être corrélées et partager des
historiques communs. Les centiles ne constituent pas une garantie statistique
sur la prochaine campagne.

## Choisir sur le passé

Pour une campagne N, la règle nationale compare les six méthodes fixes
sur les campagnes jusqu’à N−2. Il faut au moins deux campagnes de scores
antérieurs. Chaque campagne passée compte autant que les autres pour la
sélection. La règle retient le plus faible Brier annuel moyen. Elle reprend
la fréquence si le recul est insuffisant ou si la fréquence arrive à égalité
en tête. Les autres égalités suivent l’ordre des méthodes de la phase 51.
La sélection intervient avant la lecture des résultats de N.

Les modèles d’origine excluent la région qu’ils évaluent. **Le choix national
peut utiliser les scores d’anciennes campagnes de cette région.** Le test porte
donc sur un choix au fil du temps. Il ne valide pas le transfert vers une région
sans aucun historique. Les observations rétrospectives ont pu être révisées
après l’échéance simulée, en particulier les statistiques Agreste dont la date
de publication n’est pas garantie. Dans le contrôle daté, les éditions météo
et Sentinel‑2 sont antérieures au test externe. Les éditions des simulations
internes et la datation des masques conservent les limites de la phase 51.
La règle de sélection reste sur la fréquence pour les trois campagnes datées
faute de deux scores antérieurs admissibles.

Sur les cinq cultures rétrospectives, les gains de cette sélection sont
de −0,01137 pour la vigne, +0,00074 pour le blé, +0,00907 pour le maïs,
−0,00977 pour la pomme de terre et +0,00026 pour la carotte. Aucune
alerte n’est activée.

## Export et contrôle

L’API locale authentifiée expose `GET /v2/observatory/reliability/{crop}`
et son suffixe `/export` pour `wine`, `wheat`, `maize`, `potato` et `carrot`.
Le ZIP contient les probabilités émises, les scores globaux, le choix annuel,
les retraits de régions et de campagnes et la version du comparatif d’origine.
Filtrer la colonne `panel` pour séparer les deux volets de la vigne.

Le calcul utilise les archives du projet et fonctionne hors ligne. Pour
vérifier les choix, les centiles et la reconstruction des scores, lancer
`python -m pytest -q tests/unit/test_crop_robustness.py`.

Pour retrouver l’interface et ces résultats sans lancer le serveur, installer
les dépendances du dossier `web`, puis exécuter depuis la racine du dépôt
`python scripts/observatory_benchmark.py --output reports/phases67-71`.
Ouvrir `bilan.html` dans le navigateur et choisir **Fiabilité des prévisions**.
Le rapport embarque les six vues, les observations et les images. Pour que
les téléchargements restent accessibles, conserver les quatorze ZIP à côté du
fichier HTML lors d’un déplacement.
