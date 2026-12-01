# Méthode hybride adaptative

## État actuel du projet

La **V8Prime** repose sur une métaheuristique hybride adaptative qui cherche à minimiser la profondeur du circuit en conservant le meilleur coût observé.

## Documentation

- [Résumé des étapes de l'algorithme](docs/ETAPES_V8PRIME.md)
- [Explication détaillée de l'algorithme](docs/COMPRENDRE_ALGORITHME_V8PRIME.md)
- [Résultats expérimentaux et graphiques](docs/RESULTATS_V8PRIME.md)

Le résumé des étapes sert d'overview de l'algo tandis que le second détaille tous l'algo ( et les sous algo utilisés comme GRASP,...)
## Ce qui est fait

- Développement de la V8Prime.
- Exécution automatique des neuf instances (`--all`).
- Génération automatique des graphiques de convergence.
- Documentation du fonctionnement de l'algorithme.

## Améliorations futures

- Améliorer les performances sous la contrainte de **10 minutes par instance**.
- Étudier et optimiser les paramètres fixés dans l'algorithme.
- Améliorer les stratégies de recherche et de diversification.
