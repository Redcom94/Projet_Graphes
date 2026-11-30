# Résultats — V8Prime

## 1. Résultats des neuf instances

Campagne du **29 novembre 2026** : neuf instances exécutées avec `--all`, quatre workers, un plafond de 20 minutes par instance et un arrêt sur stagnation après au moins 10 minutes de recherche. Les neuf exécutions se sont terminées normalement. Le score retenu est le **minimum observé**.

| Instance | Score obtenu | Temps du meilleur score (s) | Temps total (s) | Évaluations |
|:---:|---:|---:|---:|---:|
| 1 | **21** | 8,2 | 600,47 | 24 812 |
| 2 | **59** | 1,7 | 606,12 | 3 424 |
| 3 | **109** | 178,1 | 602,28 | 10 111 |
| 4 | **27** | 28,0 | 600,85 | 25 572 |
| 5 | **311** | 126,5 | 603,30 | 6 415 |
| 6 | **25** | 1,4 | 600,79 | 17 565 |
| 7 | **22** | 1,6 | 600,46 | 18 407 |
| 8 | **18** | 120,9 | 601,49 | 13 775 |
| 9 | **36** | 65,0 | 601,14 | 16 352 |

**Bilan :** 9/9 instances terminées, 136 433 évaluations, 120 061 allocations distinctes et environ 1 h 30 min 17 s de temps d’optimisation cumulé.

## 2. Comparaison des scores

Plus le score est faible, meilleur est le résultat. La référence du professeur est le meilleur score entre SABRE et GRASP.

| Instance | Professeur | V7 | V8 | V8Prime (campagne) | V8Prime (meilleur essai) |
|:---:|---:|---:|---:|---:|---:|
| 1 | 31 | **20** | 21 | 21 | **20** |
| 2 | **59** | **59** | **59** | **59** | **59** |
| 3 | 108 | **106** | 108 | 109 | 108 |
| 4 | 30 | 29 | 29 | **27** | **27** |
| 5 | 308 | 314 | **307** | 311 | **307** |
| 6 | **25** | **25** | **25** | **25** | **25** |
| 7 | **22** | **22** | **22** | **22** | **22** |
| 8 | **17** | **17** | 18 | 18 | 18 |
| 9 | **36** | 38 | 47 | **36** | **36** |

Les meilleurs scores de chaque ligne sont en **gras**. La dernière colonne inclut les essais V8Prime précédents, dont certains ont été interrompus. Les scores V7 et V8 sont les minima bruts observés, non les médianes exportées. Les durées de recherche diffèrent selon les versions ; cette comparaison ne constitue donc pas un classement à temps égal.

**À retenir :** la campagne complète bat 2 références du professeur (1 et 4), en égale 4 (2, 6, 7 et 9) et reste au-dessus de 3 (3, 5 et 8). Les nouveaux records du projet sont 27 pour l’instance 4 et 36 pour l’instance 9.

## 3. Graphiques de convergence

Les graphiques représentent le meilleur score observé en fonction du temps. Une baisse correspond à une amélioration ; un plateau à une période sans nouveau record.

[Télécharger le bilan CSV](../resultats_v8_prime/executions/20261129_201610_492628/bilan.csv)

### Instance 1 — score 21

Meilleur score atteint à **8,2 s**.

![Convergence de l’instance 1](../resultats_v8_prime/executions/20261129_201610_492628/GroupeXX_Instance_1.png)

### Instance 2 — score 59

Meilleur score atteint à **1,7 s**.

![Convergence de l’instance 2](../resultats_v8_prime/executions/20261129_201610_492628/GroupeXX_Instance_2.png)

### Instance 3 — score 109

Meilleur score atteint à **178,1 s**.

![Convergence de l’instance 3](../resultats_v8_prime/executions/20261129_201610_492628/GroupeXX_Instance_3.png)

### Instance 4 — score 27

Meilleur score atteint à **28,0 s**.

![Convergence de l’instance 4](../resultats_v8_prime/executions/20261129_201610_492628/GroupeXX_Instance_4.png)

### Instance 5 — score 311

Meilleur score atteint à **126,5 s**.

![Convergence de l’instance 5](../resultats_v8_prime/executions/20261129_201610_492628/GroupeXX_Instance_5.png)

### Instance 6 — score 25

Meilleur score atteint à **1,4 s**.

![Convergence de l’instance 6](../resultats_v8_prime/executions/20261129_201610_492628/GroupeXX_Instance_6.png)

### Instance 7 — score 22

Meilleur score atteint à **1,6 s**.

![Convergence de l’instance 7](../resultats_v8_prime/executions/20261129_201610_492628/GroupeXX_Instance_7.png)

### Instance 8 — score 18

Meilleur score atteint à **120,9 s**.

![Convergence de l’instance 8](../resultats_v8_prime/executions/20261129_201610_492628/GroupeXX_Instance_8.png)

### Instance 9 — score 36

Meilleur score atteint à **65,0 s**.

![Convergence de l’instance 9](../resultats_v8_prime/executions/20261129_201610_492628/GroupeXX_Instance_9.png)

**Constat :** dans cette campagne, les neuf meilleurs scores ont été atteints avant 180 s par instance. Cela motive des essais sous la contrainte de 10 minutes pour 3 instances, sans garantir que les mêmes scores seront retrouvés.

> Les graphiques sont ceux générés par le programme. Pour les afficher sur GitHub, conserver le dossier de campagne à son emplacement et publier ses fichiers PNG avec ce document placé dans `docs/`.
