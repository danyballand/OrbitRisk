# Étape 3 de #27 — protocole fixé avant calcul

Base `a2438c3`. Rejouer les dix identifiants, polygones et masques du
[manifeste RPG 2023](../examples/rpg_2023_vineyard_candidate_manifest.json)
du 1er juillet au 31 août inclus en 2021, 2022 et 2023. Les résultats
historiques de 2022 sont déjà connus. Aucun réglage sur ces trois étés.

- Reprendre [le pilote V2](../scripts/check_seasonal_pilot.py). Sentinel-2 L2A
  de Planetary Computer, juin–août, couverture nuageuse de scène < 100 %,
  au plus dix scènes réparties par année (40 sur quatre ans). Même sélection
  pour une année réutilisée. Conserver les observations ou les erreurs.
  Grille 10 m, retrait 10 m, masque cultural et exclusions SCL du manifeste,
  minimum 20 pixels, fraction claire 0,70. Ne pas écarter les images de
  qualité faible que V2 conserve. Distinguer qualité, rejets et lacunes.
- Composites P10D ancrés au 1er juin de N−3. EMA du NDMI, α = 0,35,
  réinitialisée après lacune ou rejet. Déclenchement dès deux périodes
  consécutives à EMA ≤ 0,15. À part, percentile bas si au moins une
  observation d'un épisode a un rang ≤ 0,25 (rang strict V2 à ±20 jours,
  au moins trois observations historiques valides). Sans épisode le critère
  est sans objet. Aucun test de persistance du percentile.
- Références 2018–2020, 2019–2021, 2020–2022 respectivement. La sécheresse
  de 2022 peut masquer un rang bas en 2023. En sensibilité, remplacer 2022
  par 2019, soit 2019–2021, en prolongeant la grille 2023 par pas entiers
  vers le passé. Garder les mêmes images cibles, EMA, épisodes et météo.
- Témoin indépendant du satellite, [Météo-France QUOT](https://www.data.gouv.fr/datasets/donnees-climatologiques-de-base-quotidiennes)
  (RR-T-Vent, départements 11, 30, 33 et 34). Pour chaque polygone, poste
  le plus proche du centroïde WGS84 à 30 km au plus (distance géodésique,
  puis numéro croissant), commun aux trois étés, avec au moins 25 étés
  complets en 1991–2020 et les trois étés cibles complets. Exiger 62 jours
  de pluie RR finie ≥ 0 mm, QRR 0 ou 1, sans doublon. Position du poste au
  31 août 2023. À défaut, météo indéterminée. Été sec si cumul juillet–août
  ≤ 20e percentile linéaire des cumuls historiques complets du poste.
  Ce critère décrit la pluie, pas la réserve en eau ni une perte de récolte.
- Publier les 30 cas et la sensibilité séparément. Échec de collecte ou
  absence de paire adjacente exploitable = déclenchement indéterminé.
  Référence incomplète ou aucun rang disponible pendant un épisode =
  rang indéterminé. Compter les déclenchements hors sécheresse parmi les
  seuls étés classés non secs et évaluables, puis ceux avec rang bas.
  Afficher les dénominateurs et les cas exclus. Ne pas assimiler les
  parcelles voisines ou les années partagées à des essais indépendants.
