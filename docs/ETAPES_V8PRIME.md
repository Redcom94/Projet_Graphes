# V8Prime — Les étapes de l'algorithme

## Objectif

Trouver la meilleure allocation des qubits logiques sur les qubits physiques (un **mapping**), en minimisant la profondeur du circuit obtenue avec la fonction `fitness`.

Plus le coût est petit, meilleure est la solution.

## Phase 1 — Trouver de bonnes solutions de départ

### 1. Comprendre les graphes

L'algorithme analyse les interactions entre les qubits logiques et les connexions entre les qubits physiques. Il utilise ces informations pour proposer des allocations intéressantes, sans remplacer la fonction `fitness`.

### 2. Construire plusieurs solutions initiales

Il génère des mappings de différentes manières :

- **Identité** : affecter le qubit logique `i` au qubit physique `i`.
- **GRASP** : construire une solution guidée par les graphes, avec une part d'aléatoire.
- **Aléatoire** : générer des allocations au hasard.
- **SABRE et VF2** : utiliser des méthodes de Qiskit pour proposer d'autres allocations.

### 3. Évaluer et choisir un point de départ

Les solutions sont évaluées avec `fitness`, en parallèle (4 workers par défaut). Certaines des meilleures sont réévaluées. La meilleure solution observée devient le point de départ de la recherche.

## Phase 2 — Améliorer les solutions (boucle principale)

### 4. Sélectionner les solutions de référence

L'algorithme conserve les meilleures solutions déjà rencontrées. Il en sélectionne plusieurs suffisamment différentes : les **élites**. Il dispose également d'une solution courante, à partir de laquelle il poursuit sa recherche.

### 5. Générer de nouvelles solutions

Il utilise plusieurs opérateurs à partir de la solution courante ou des élites :

| Opérateur | Principe |
|---|---|
| Recherche locale | Échanger deux affectations, ou utiliser un qubit physique libre. |
| ALNS | Retirer plusieurs affectations, puis les reconstruire. Le choix peut être aléatoire ou guidé par les interactions. |
| Croisement | Rapprocher un mapping d'un autre mapping élite. |
| Perturbation | Effectuer plusieurs échanges pour s'éloigner de la solution actuelle. |
| GRASP / aléatoire | Construire de nouvelles solutions de départ. |

### 6. Évaluer les nouvelles solutions

Les nouveaux mappings sont évalués en parallèle. Les solutions prometteuses peuvent être testées plusieurs fois (**racing**), car un même mapping peut donner des coûts différents. On retient toujours le minimum observé, jamais la médiane.

### 7. Adapter la recherche

- Les opérateurs efficaces ont davantage de chances d'être choisis par la suite.
- Une meilleure solution remplace la solution courante. Une solution moins bonne peut parfois être acceptée (**recuit simulé**) pour sortir d'un optimum local.
- En cas de stagnation, la recherche favorise les perturbations, peut repartir d'une élite et générer de nouvelles solutions avec SABRE.

Le meilleur mapping historique est conservé séparément, même si la solution courante devient moins bonne.

Les étapes 4 à 7 sont répétées tant que la recherche peut continuer.

## Phase 3 — Terminer la recherche

### 8. Vérifier les conditions d'arrêt

Par défaut, la boucle s'arrête après au moins 10 minutes de recherche si aucun nouveau record n'a été trouvé depuis 5 minutes. Un plafond de 20 minutes par instance est prévu, derniers essais compris.

### 9. Faire les derniers essais et retenir le meilleur mapping

Les meilleurs mappings sont réévalués une dernière fois pour tenter d'obtenir un coût encore plus faible. L'algorithme retourne le mapping associé au plus petit coût observé depuis le début de l'exécution.
