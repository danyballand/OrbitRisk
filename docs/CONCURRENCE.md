# OrbitRisk face aux outils de recherche de territoires comparables

Étude documentaire du 31 décembre 2026. Les fonctionnalités et tarifs ci-dessous proviennent des publications des chercheurs et des éditeurs. Les offres commerciales n’ont pas fait l’objet d’un essai indépendant.

**La recherche d’analogues climatiques existe déjà, y compris pour la vigne.** Un analogue est un lieu dont le climat ressemble à celui d’un territoire de référence, aujourd’hui ou à une autre époque. OrbitRisk pourrait aider un conseiller agricole à comprendre pourquoi deux territoires au climat proche conviennent à des cultures différentes. Reste à mesurer le gain de temps et la qualité des décisions.

## Les solutions les plus proches

**UNIGE et Agroscope — Analogues climatiques – Vignes.** Cette [application mobile gratuite](https://www.unige.ch/sciences/physique/actualites/une-application-mobile-predit-les-vignobles-de-demain) cherche où trouver aujourd’hui les conditions attendues dans un vignoble européen. Elle couvre 57 régions viticoles et plus de 20 000 parcelles, avec des projections jusqu’en 2090. Ses [six indices](https://www.unige.ch/lejournal/recherche/printemps-2026/analogues-vignes/) portent sur la chaleur, le gel et la pression de maladies. C’est le premier outil auquel comparer une recherche viticole. Une correspondance climatique laisse à vérifier le sol, l’accès à l’eau et le cépage.

**ClimateAi — ClimateLens.** La [démonstration destinée aux entreprises](https://get-access.climate.ai/experience-climateai) présente la comparaison de scénarios et la recherche d’autres sites de production. L’éditeur propose un outil dédié, [Climate Analogs](https://get-access.climate.ai/hubfs/ClimateAi_eBook_ClimResilience_R6.pdf#page=21). Dans le [cas de The Wonderful Company](https://get-access.climate.ai/hubfs/ClimateAi_eBook_ClimResilience_R6.pdf#page=14), il décrit une sélection de sites viticoles selon le climat, les sols, les maladies et l’eau disponible. Il a aussi mobilisé les données internes de l’entreprise. La précision obtenue ailleurs et le prix de cette prestation restent à vérifier.

**FAO et IIASA — GAEZ v5.** Ce [portail mondial en accès libre](https://www.fao.org/statistics/highlights-archive/highlights-detail/what-s-new-in-gaez-v5/en) cartographie l’aptitude des terres et les rendements atteignables à environ 1 km pour les principaux résultats. Il compare notamment les climats de 1981–2000 et 2001–2020 à plusieurs scénarios futurs. Le [module V](https://github.com/un-fao/gaezv5/wiki/14.-Appendix-4%E2%80%901-Crops) inclut la carotte et la pomme de terre. La vigne n’y dispose pas de modèle dédié. Les [hypothèses d’irrigation et de niveau d’intrants](https://github.com/un-fao/gaezv5/wiki/21.-GAEZ-v5-Platform-User-Guide) permettent de comparer des pratiques. La maille limite les conclusions sur une parcelle.

**Météo-France et Solagro — Climadiag Agriculture et Forêt.** Ce [service web gratuit en France](https://meteofrance.com/changement-climatique/climadiag-agriculture-et-foret-un-service-pour-adapter-le-secteur-agricole-et) permet d’étudier localement la chaleur disponible pour la vigne ou la fraîcheur des nuits avant les vendanges. Il offre un point de comparaison pour les indicateurs qu’un conseiller peut déjà consulter directement.

## Les méthodes et les outils généralistes

| Référence | Ce qu’on peut déjà faire | Accès et limites |
|---|---|---|
| [CGIAR – CCAFS, 2011](https://ccafs.cgiar.org/resources/publications/climate-analogues) | Mesurer les écarts climatiques entre lieux et périodes, puis confronter les résultats au terrain. | Méthode publiée sous R. La disponibilité actuelle de l’ancienne interface web reste à vérifier. |
| [ArcGIS Online](https://doc.arcgis.com/fr/arcgis-online/analyze/find-similar-locations-mv.htm) | Classer des sites candidats à partir de champs numériques standardisés. | Plusieurs licences professionnelles donnent accès à l’outil. Le lancement depuis sa fenêtre consomme des crédits. Il faut préparer les variables. |
| [Earth Blox](https://www.earthblox.io/product) | Choisir une zone et une analyse prédéfinie ou assembler un traitement par glisser-déposer avec des données publiques et commerciales. | [Démonstration et abonnement](https://www.earthblox.io/demo). Aucun prix affiché sur ces pages. La pertinence agronomique dépend du traitement choisi. |
| [Google Earth Engine](https://cloud.google.com/earth-engine/pricing) | Traiter plus de quarante ans d’archives satellitaires via des interfaces de programmation. | [Quotas gratuits pour les projets non commerciaux vérifiés](https://developers.google.com/earth-engine/guides/noncommercial_tiers). Offre Limited à l’usage sous conditions. Basic à 500 USD par mois avec crédits inclus, puis facturation des dépassements. |

## Trois essais avant d’élargir la couverture

1. **Vérifier le classement sur le passé.** Pour dix vignobles, sélectionner les analogues sur une période ancienne. Réserver les années suivantes pour comparer gel, chaleur et déficit hydrique observés. Mesurer l’erreur des trois premiers candidats face à deux méthodes simples, la proximité géographique et la température moyenne seule.
2. **Tester la stabilité des résultats.** Refaire la recherche pour la carotte et la pomme de terre en faisant varier les poids, puis en retirant une donnée de sol. Compter les sites qui restent parmi les cinq premiers. Montrer les écarts par critère, la couverture et les cas où les données empêchent de conclure.
3. **Mesurer l’utilité des explications.** Faire examiner les mêmes sites à cinq conseillers, tantôt avec le classement seul, tantôt avec les écarts, sources et incertitudes. Alterner l’ordre. Mesurer le temps nécessaire pour repérer les sites à écarter et les contraintes oubliées. Vérifier leurs choix contre des dossiers de terrain indépendants.

La décision d’étendre OrbitRisk devrait s’appuyer sur ces résultats. Le premier bénéfice à démontrer serait d’aider un conseiller à choisir **quels sites visiter et quoi vérifier sur place**.
