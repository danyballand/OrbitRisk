# Phases 47 à 51 — Comparer les risques de baisse des récoltes

[Explorer le blé tendre en Ille-et-Vilaine en 2024](http://127.0.0.1:8000/map/?view=comparateur&crop=wheat&zone=35&year=2024&model=boosting&layer=risk&scope=annual)
dans **Entraînement → Comparatif**. La question au **1er juillet** est identique
pour les cinq cultures. Le rendement par hectare du département baissera-t-il
d’au moins 10 % par rapport à la moyenne des cinq campagnes précédentes ?

Le test rétrospectif couvre 96 départements métropolitains et les campagnes
2019 à 2025. Les 3 360 combinaisons de culture, département et campagne donnent
**3 142 estimations, dont 3 053 vérifiables et 702 baisses**. Un département
sans surface positive documentée deux ans auparavant ou sans toutes les
observations requises reste visible. Une récolte finale inconnue n’empêche
pas l’estimation mais elle sort du calcul de l’erreur.

- [Phases 47 et 48](CROP_MODELS.md) — La correction du risque sur les campagnes
  passées et deux modèles à arbres, ExtraTrees et Gradient Boosting.
- [Phases 49 et 50](CROP_OBSERVATIONS.md) — Les 21 indicateurs de météo, de
  végétation et d’eau du sol, les surfaces et la couverture par culture.
- **Phase 51** — La carte, la lecture des campagnes, les comparaisons à
  échantillon constant, le rapport autonome et les exports par culture.

## Comment lire la carte

1. Choisir la culture, le département et un modèle. **Lire les années** fait
   défiler les campagnes. Cliquer sur une année de la chronologie la fixe.
2. Comparer le risque estimé avec la baisse constatée et l’écart de rendement.
   La carte de correction montre l’écart entre les deux logistiques sur les
   seuls cas réellement recalibrés. Les cartes de pluie, température, NDVI et
   eau du sol sont des écarts aux conditions locales des cinq années précédentes.
3. Dans **Bilan national**, comparer les méthodes sur toute la période, une
   année ou les seuls cas recalibrés. La série annuelle permet de repérer une
   campagne atypique. Le détail de stabilité retire chaque année à tour de rôle
   du calcul du score, sans modifier les modèles déjà ajustés.
4. Pour la vigne, ouvrir également le contrôle Sentinel‑2 daté. Ses récoltes
   peuvent déjà figurer dans le bilan rétrospectif. Garder les deux volets séparés.

## Six méthodes sur les mêmes cas vérifiables

Le score de Brier est la moyenne des écarts au carré entre probabilité et
résultat binaire. **Plus il est faible, mieux c’est.** Comparer les méthodes
sur une même ligne. Le taux de base et les années admissibles varient entre
cultures. Une probabilité constante de 50 % donne toujours 0,25.

| Culture | Cas | Fréquence | Météo | Logistique enrichie | Recalibrée¹ | ExtraTrees | Gradient Boosting |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Vigne | 500 | 0,25844 | 0,27266 | 0,29604 | 0,24648 | 0,26082 | 0,28199 |
| Blé tendre | 649 | 0,17299 | 0,20101 | 0,17827 | 0,17413 | 0,15277 | 0,13999 |
| Maïs grain | 630 | 0,20993 | 0,29184 | 0,34698 | 0,19613 | 0,24292 | 0,26247 |
| Pomme de terre | 649 | 0,13549 | 0,13752 | 0,13566 | 0,14431 | 0,13865 | 0,13898 |
| Carotte | 625 | 0,09392 | 0,10387 | 0,10813 | 0,09555 | 0,09388 | 0,10331 |

¹ Quand la validation temporelle est insuffisante, la colonne reprend la
fréquence historique. Quand elle suffit, la correction peut attribuer un poids
nul au signal local et ajuster uniquement la fréquence. Un poids positif ne
permet pas d’isoler l’effet du satellite parmi toutes les mesures.

| Culture | Repli sur la fréquence | Fréquence ajustée seule | Mesures locales conservées |
| --- | ---: | ---: | ---: |
| Vigne | 72 | 261 | 167 |
| Blé tendre | 184 | 241 | 224 |
| Maïs grain | 179 | 451 | 0 |
| Pomme de terre | 186 | 64 | 399 |
| Carotte | 179 | 157 | 289 |

**Blé tendre.** Le Gradient Boosting devance la fréquence sur quatre des
sept campagnes. En 2024, il prévoit en moyenne 59,4 % de baisses et on
en observe 60 sur 93, soit 64,5 %. En retirant cette seule année du bilan,
son score passe à 0,13673, contre 0,13295 pour la fréquence. Le classement
s’inverse. En Ille-et-Vilaine en 2024, le modèle indique un risque de 47,4 %
et le rendement baisse de 18,62 %. Ces chiffres mesurent deux choses différentes.

**Maïs grain.** La correction de fréquence garde un avantage moyen après
chaque retrait d’une année. Elle écarte les mesures locales dans les 65
ajustements où le recul est suffisant. Ce résultat ne démontre donc aucun
apport spatial supplémentaire. Pour la pomme de terre la fréquence est en
tête. Pour la carotte, l’écart entre ExtraTrees et la fréquence est inférieur
à 0,00005 et varie de signe suivant les années retenues.

## Contrôle distinct sur les vignes de la phase 46

[Ouvrir la vigne en Gironde](http://127.0.0.1:8000/map/?view=comparateur&crop=wine&zone=33&year=2024&model=calibrated).
Le volet daté réutilise les fenêtres de vignes, les modèles météo, les indices
NDVI et NDMI de mai, les exclusions de stations partagées et les 62 estimations
du [réseau de 35 départements](WINE_NETWORK.md). Le calcul vérifie les trois
probabilités de référence une par une avant d’accepter la nouvelle édition.

| Campagne | Cas | Baisses réelles | Risque moyen initial | Après correction ou repli | Brier après correction ou repli |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2023 | 18 | 33,3 % | 25,6 % | 19,0 % | 0,25168 |
| 2024 | 18 | 72,2 % | 22,5 % | 47,8 % | 0,26534 |
| 2025 | 22 | 59,1 % | 17,1 % | 40,3 % | 0,32243 |
| Ensemble | 58 | 55,2 % | 21,4 % | 36,0 % | 0,28276 |

Sur ces 58 cas de 30 départements, les scores sont de 0,32820 pour la
fréquence, 0,40045 pour la météo, 0,41000 pour la logistique avec Sentinel‑2,
0,28276 après correction ou repli, 0,38731 pour ExtraTrees et 0,38508 pour
le Gradient Boosting. Les 18 cas de 2023 reprennent la fréquence. Sur les
40 corrections effectives, 22 ajustent la fréquence seule et 18 conservent
le signal local. La sous-estimation demeure importante en 2024 et en 2025.

## Limites et reproduction

Les modèles de chaque campagne excluent la région évaluée et utilisent les
rendements connus dans le jeu d’apprentissage jusqu’à N−2. Les données
rétrospectives ont pu être révisées depuis la date simulée. La date de
publication des séries Agreste manque. Les mesures MODIS et hydriques
décrivent l’environnement départemental, y compris les zones non cultivées.
Le contrôle daté impose des éditions météo et Sentinel‑2 antérieures au test
externe. Les simulations internes conservent ces éditions, y compris celles
révisées après leur propre campagne. Les dates de publication des masques
de vigne restent incertaines.

Les années de test ont déjà servi à explorer des hypothèses. Les départements
peuvent subir les mêmes chocs et les petites surfaces comptent autant que les
grandes. Le classement observé ne constitue pas un choix validé pour le
futur. Aucun seuil d’alerte n’est activé.

Depuis le dépôt avec le paquet et l’option Python `forecast` installés,
le calcul et les exports s’exécutent hors ligne.

```sh
python -m orbitrisk.catalog.crop_comparison_build --verify
python scripts/crop_comparison_benchmark.py --output reports/phases47-51
```

Ouvrir `bilan.html` dans un navigateur. Les deux CSV rassemblent les résultats
des cinq cultures et le contrôle daté. Filtrer `panel` avant tout calcul. Les
ZIP par culture contiennent les prédictions CSV et GeoJSON, les observations,
les découpages d’apprentissage, les paramètres, les scores annuels, les
tranches de fiabilité et les empreintes des fichiers. Les données de la vigne
incluent les entrées exactes des ajustements Sentinel‑2.

L’API locale authentifiée expose `GET /v2/crop-comparison/{crop}` et
`GET /v2/crop-comparison/{crop}/export` pour `wine`, `wheat`, `maize`,
`potato` et `carrot`. Elle sert l’édition archivée sans réentraîner les
modèles à chaque requête.
