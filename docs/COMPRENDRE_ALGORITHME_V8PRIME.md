# Comprendre la V8Prime

Cette doc explique l'algorithme de `StudentCodeV8Prime.py`, dans sa version avec exécution automatique des instances et graphiques de convergence. 

## 1. Quel problème cherche-t-on à résoudre ?

Un circuit quantique contient `n` qubits logiques. La machine dispose de `m` qubits physiques, reliés suivant un graphe de connexions. Il faut associer chaque qubit logique à un qubit physique distinct.

Par exemple, pour `n = 3` et `m = 5`, le mapping `[2, 0, 4]` signifie :

```mermaid
flowchart LR
    subgraph L[Qubits logiques]
        q0((q0))
        q1((q1))
        q2((q2))
    end
    subgraph P[Qubits physiques]
        p0((0)) --- p1((1)) --- p2((2)) --- p3((3)) --- p4((4))
    end
    q0 -.-> p2
    q1 -.-> p0
    q2 -.-> p4
```

Les positions 1 et 3 sont libres. Un mapping est admissible s'il comporte exactement `n` valeurs distinctes comprises entre 0 et `m-1`. Il existe `m! / (m-n)!` allocations possibles : une recherche exhaustive devient rapidement impraticable.

Si deux qubits logiques interagissent mais se trouvent sur des qubits physiques éloignés, Qiskit peut devoir insérer des opérations supplémentaires pour les rapprocher. Une bonne allocation initiale peut donc diminuer la profondeur du circuit transpilé.

### La véritable fonction objectif

Le fichier imposé `source.py` utilise Qiskit pour transpiler le circuit avec le mapping proposé et retourne `QC.depth()`. L'objectif est de minimiser cette profondeur.

La transpilation peut être stochastique : deux évaluations du même mapping (ex. `[2, 0, 4]` ) peuvent retourner des profondeurs différentes. La V8Prime retient le **minimum effectivement observé** pour chaque mapping, puis le minimum historique parmi tous les mappings évalués.

Exemple fictif :

| Mapping | Évaluations | Score retenu |
|---|---|---:|
| A | 41, 39, 42 | 39 |
| B | 38, 44, 45 | 38 |

B est préféré, même si ses autres évaluations sont moins bonnes. Le min n'est pas une garantie de reproductibilité : une nouvelle transpilation peut donner une profondeur supérieure.

## 2. Vue d'ensemble : trois phases

La V8Prime est une **métaheuristique hybride adaptative** : plusieurs méthodes de construction et d'amélioration travaillent ensemble. L'idée est de ne pas dépendre d'une seule trajectoire ni d'un seul type de mouvement.

```mermaid
flowchart TD
    A[Charger le circuit et le graphe physique] --> B[Construire le guide de graphe]
    subgraph INIT[Phase 1 - Initialisation]
        B --> C[Identité, GRASP, aléatoire]
        C --> D[Évaluer avec fitness]
        D --> E[Ajouter les propositions SABRE et VF2]
        E --> F[Évaluer et réévaluer les meilleurs]
    end
    subgraph LOOP[Phase 2 - Recherche hybride]
        F --> G[Sélectionner une solution courante et des élites]
        G --> H[Générer un lot de candidats]
        H --> I[Évaluer en parallèle]
        I --> J[Racing des candidats prometteurs]
        J --> K[Actualiser archive, record, poids et trajectoire]
        K --> L{Condition d'arrêt ?}
        L -->|Non| G
    end
    subgraph FIN[Phase 3 - Derniers essais]
        L -->|Oui| M[Réévaluer une liste de bons mappings]
        M --> N[Conserver le meilleur coût historique]
        N --> O[Exporter résultat, CSV, graphique et bilan]
    end
```

Dès qu'un meilleur coût est trouvé, la solution est sauvegardée, sans attendre la phase 3. Les trois phases sont détaillées ci-dessous.

## 3. Le guide de graphe : proposer intelligemment sans remplacer fitness
"Guide de graph est un outil d'estimation rapide qui oriente la recherche en favorisant les allocations où les qubits logiques qui interagissent le plus sont placés sur des qubits physiques proches, sans devoir appeler la fonction fitnes"

Le programme exploite deux graphes :

- Le **graphe physique**, donné par `backend.coupling_map`, représente les connexions de la machine. Le guide le considère comme non orienté.
- Le **graphe d'interactions logiques**, construit à partir des portes à deux qubits du circuit (hors barrières), décrit quels qubits interagissent et à quel moment.

```mermaid
flowchart LR
    subgraph Circuit[Interactions logiques - exemple]
        a((q0)) ---|forte| b((q1))
        b ---|faible| c((q2))
    end
    subgraph Machine[Connexions physiques - exemple]
        x((0)) --- y((1)) --- z((2)) --- t((3))
    end
    Circuit --> G[Guide : favoriser les interactions proches]
    Machine --> G
    G --> P[Proposer des mappings]
    P --> F[fitness Qiskit : seul véritable score]
```

Le guide calcule toutes les distances minimales physiques, puis utilise la pénalité `D = max(0, distance - 1)`. Deux qubits voisins ont ainsi une pénalité nulle ; une distance de 3 donne une pénalité de 2.

Les interactions logiques sont pondérées suivant leur ordre d'apparition. Le code construit trois modèles, avec des paramètres de décroissance 0,12 ; 0,45 ; 10. Certains privilégient donc fortement le début du circuit (0,12), d'autres tiennent compte de presque tout le circuit (10). Ces valeurs permettent de calculer la valeur du poids dans la formule suivante.
![](image.png) 

Avec :
- t : indice de l'interaction dans le circuit (en commençant à 0).
- L : nombre total d'interactions.
- lambda : paramètre de décroissance (0,12 ; 0,45 ou 10).
- w_t : poids obtenu pour cette interaction.

Un coût indicatif s'écrit, pour le modèle `k` :

$$
G_k(p)=\sum_{i<j} W^{(k)}_{ij}\,D_{p_i,p_j}.
$$

Il sert à classer des mouvements, à construire des mappings et à choisir des positions lors des reconstructions. Les variations de ce coût pour les échanges sont calculées avec NumPy, sans appeler Qiskit.

**Attention :** un meilleur score du guide ne garantit pas une meilleure profondeur. C'est pourquoi des propositions aléatoires et des voisins non prioritaires sont aussi testés. Seules les évaluations de `fitness` déterminent le classement réel.

## 4. Phase 1 — Construire plusieurs points de départ
| Constructeur | Principe | Rôle |
|---|---|---|
| Identité | Affecter `i` logique à `i` physique | Point de départ simple |
| GRASP | Construction gloutonne randomisée avec le guide | Exploiter la structure |
| SABRE | Heuristique Qiskit de placement liée au routage des portes | Proposer des placements informés |
| VF2 | Chercher une correspondance entre graphe logique et graphe physique | Tenter un placement compatible avec les interactions |
| Aléatoire | Tirer `n` positions physiques distinctes | Diversifier les points de départ |

Avec quatre workers, le lot initial comporte huit propositions avant dédoublonnage : l'identité et sept constructions (GRASP ou aléatoires). Le code tente ensuite une amorce VF2 et trois amorces SABRE. Un constructeur Qiskit peut échouer ou ne pas retourner de mapping valide : la recherche continue avec les autres solutions.

Les constructeurs proposent uniquement des mappings, tous notés par la même fonction `fitness` officielle. Les meilleurs reçoivent quelques réévaluations avant le début de la boucle principale.
### 4.1. GRASP : construction gloutonne randomisée

GRASP (*Greedy Randomized Adaptive Search Procedure*) combine une construction informée et de l'aléatoire. Fonctionnement en deux étapes : construction et amélioration.

Le principe est de construire progressivement un mapping en choisissant **au hasard parmi les meilleurs candidats proposés par le guide de graphe**.

## 1. Situation de départ

On souhaite placer quatre qubits logiques sur cinq qubits physiques.

### Graphe logique

Les nombres sur les arêtes représentent les poids des interactions (valeurs fictives pour simplifier l'exemple).

```mermaid
flowchart LR
    q0((q0)) ---|10| q1((q1))
    q0 ---|6| q2((q2))
    q1 ---|3| q3((q3))
    q2 ---|2| q3
```

### Graphe physique

```mermaid
flowchart LR
    p0((0)) --- p1((1)) --- p2((2)) --- p3((3)) --- p4((4))
```

Le mapping est initialement vide : `[?, ?, ?, ?]`.

## 2. Placer le premier qubit

On calcule la somme des poids des interactions de chaque qubit logique.

| Qubit | Somme des poids |
|---|---:|
| q0 | 10 + 6 = 16 |
| q1 | 10 + 3 = 13 |
| q2 | 6 + 2 = 8 |
| q3 | 3 + 2 = 5 |

GRASP choisit au hasard parmi les trois qubits les mieux classés : q0, q1 et q2. Supposons que q0 soit choisi.

Comme aucun qubit n'est encore placé, le guide favorise les positions physiques centrales. Supposons que la position 2 soit choisie parmi les meilleures positions.

**Mapping : `[2, ?, ?, ?]`**

## 3. Placer le deuxième qubit

On privilégie maintenant les qubits qui interagissent avec ceux déjà placés. Supposons que q1 soit choisi.

q1 interagit fortement avec q0 (poids 10). Comme q0 occupe la position 2, les positions 1 et 3 sont particulièrement intéressantes : elles sont directement voisines de 2.

Supposons que GRASP choisisse la position 3.

**Mapping : `[2, 3, ?, ?]`**

## 4. Placer les qubits restants

Supposons que q2 soit choisi ensuite. Il interagit avec q0 (poids 6). La position 1 est libre et directement voisine de la position 2, occupée par q0. On choisit cette position.

**Mapping : `[2, 3, 1, ?]`**

Il reste q3 à placer et deux positions libres : 0 et 4. Le guide tient compte des interactions de q3 avec q1 et q2. Dans cet exemple, la position 4 est la plus intéressante selon le guide.

**Mapping final : `[2, 3, 1, 4]`**

```mermaid
flowchart LR
    p0((0 libre)) --- p1((1 : q2)) --- p2((2 : q0)) --- p3((3 : q1)) --- p4((4 : q3))
```

Dans la V8Prime, à chaque étape :
- le qubit logique est tiré au hasard parmi les trois meilleurs qubits restants (ou moins s'il en reste moins de trois) ;
- la position physique est tirée au hasard parmi les meilleures positions libres, dans une liste restreinte de taille 1, 2 ou 3 (RCL).

Cette part d'aléatoire permet de construire des mappings différents à chaque appel de GRASP, tout en exploitant les graphes.

La construction est maintenant terminée. La V8Prime effectue ensuite jusqu'à 24 échanges améliorants selon le guide, puis évalue l'allocation avec la véritable fonction `fitness` de Qiskit.


## 5. Amélioration locale (interne à GRASP)
Une fois le mapping construit, GRASP essaie de l'améliorer **avant toute évaluation avec `fitness`**.
Le guide de graphe permet de tester rapidement des échanges sans effectuer de transpilation.

### 1. Exemple de départ

Supposons que GRASP ait construit le mapping **`[2, 3, 0, 4]`** (une variante de l'exemple précédent, pour illustrer une amélioration).

```mermaid
flowchart LR
    p0((0 : q2)) --- p1((1 libre)) --- p2((2 : q0)) --- p3((3 : q1)) --- p4((4 : q3))
```

Le guide pénalise les interactions entre qubits éloignés. Pour chaque interaction, on multiplie son poids par la pénalité `max(0, distance - 1)`.

| Interaction | Poids | Distance physique | Pénalité | Contribution |
|---|---:|---:|---:|---:|
| q0 — q1 | 10 | 1 | 0 | 0 |
| q0 — q2 | 6 | 2 | 1 | 6 |
| q1 — q3 | 3 | 1 | 0 | 0 |
| q2 — q3 | 2 | 4 | 3 | 6 |
| **Total (coût du guide)** | | | | **12** |

### 2. Tester les échanges possibles

Le programme considère deux types de mouvements :

- échanger les positions physiques de deux qubits logiques ;
- déplacer un qubit logique vers une position physique libre.

Pour chaque mouvement, il calcule la variation du coût du guide : `delta = nouveau coût - ancien coût`. Un delta négatif signifie une amélioration.

Voici quelques mouvements possibles depuis notre mapping de coût 12 :

| Mouvement | Mapping obtenu | Coût du guide | Delta |
|---|---|---:|---:|
| Échanger q0 et q1 | `[3, 2, 0, 4]` | 21 | +9 |
| Déplacer q3 vers la position libre 1 | `[2, 3, 0, 1]` | 9 | -3 |
| **Déplacer q2 vers la position libre 1** | **`[2, 3, 1, 4]`** | **4** | **-8** |

Dans cet exemple, il existe dix mouvements admissibles (six échanges entre qubits et quatre déplacements vers la position libre). Le code examine les variations de tous ces mouvements et choisit celui qui diminue le plus le coût.

### 3. Appliquer le meilleur échange

Le meilleur mouvement consiste à déplacer q2 de la position 0 vers la position 1.


| Interaction | Poids | Nouvelle distance | Pénalité | Contribution |
|---|---:|---:|---:|---:|
| q0 — q1 | 10 | 1 | 0 | 0 |
| q0 — q2 | 6 | 1 | 0 | 0 |
| q1 — q3 | 3 | 1 | 0 | 0 |
| q2 — q3 | 2 | 3 | 2 | 4 |
| **Total (coût du guide)** | | | | **4** |

Le coût indicatif passe donc de **12 à 4**, sans appeler Qiskit.

### 4. Répéter jusqu'à l'arrêt

Après chaque échange accepté, le programme recalcule les variations de tous les mouvements possibles depuis le nouveau mapping.

Deux conditions permettent de terminer cette recherche locale :

- aucun mouvement n'améliore suffisamment le coût du guide (dans le code, la meilleure variation est supérieure ou égale à `-1e-9`) ;
- 24 échanges améliorants ont déjà été effectués.


*Implémentation : `Guide.grasp()`, `Guide.full()` et `Guide.deltas()` dans `StudentCodeV8Prime.py`.*




```mermaid
flowchart TD
    A[Mapping vide] --> B[Choisir un qubit logique parmi les prioritaires]
    B --> C[Classer les positions physiques libres]
    C --> D[Tirer une position dans la RCL]
    D --> E[Affecter le qubit et retirer cette position]
    E --> F{Tous les qubits placés ?}
    F -->|Non| B
    F -->|Oui| G[Jusqu'à 24 échanges améliorant le guide]
    G --> H[Évaluer avec fitness]
```

### 4.2. SABRE, VF2
SABRE et VF2 sont **deux algorithmes distincts**, déjà disponibles dans Qiskit. Dans la V8Prime, ils complètent GRASP et les constructions aléatoires : chacun peut proposer un mapping qui sera ensuite évalué avec la fonction `fitness` officielle.

## 1. SABRE

### Principe

SABRE (*SWAP-Based BidiREctional heuristic search*) cherche un placement initial qui limite les opérations SWAP nécessaires pour réaliser le circuit sur la machine.

Un SWAP échange l'état de deux qubits physiques voisins : cela modifie les positions des qubits logiques au cours du routage.

Contrairement à GRASP, qui utilise notre guide de graphe, `SabreLayout` s'appuie sur le routage du circuit : il tient compte de la succession des portes et exploite des parcours dans les deux sens.

### Exemple simple

Prenons trois qubits logiques et trois positions physiques disposées en ligne.

```mermaid
flowchart LR
    p0((0)) --- p1((1)) --- p2((2))
```

Le circuit contient successivement deux interactions :

1. q0 avec q1 ;
2. q1 avec q2.

**Étape 1 — Partir d'un mapping initial**

Supposons que SABRE commence avec `[0, 2, 1]`.

```mermaid
flowchart LR
    a(("0 : q0")) --- b(("1 : q2")) --- c(("2 : q1"))
```

q0 et q1 ne sont pas voisins : la première interaction nécessite un déplacement.

**Étape 2 — Simuler le routage vers l'avant**

Un choix possible consiste à effectuer un SWAP entre les positions 1 et 2.

```mermaid
flowchart LR
    a(("0 : q0")) --- b(("1 : q1")) --- c(("2 : q2"))
```

On obtient `[0, 1, 2]`. Les deux interactions peuvent maintenant être réalisées entre voisins. Le placement à la fin de ce parcours est donc `[0, 1, 2]`.

**Étape 3 — Parcourir le circuit en sens inverse**

SABRE réutilise le placement final comme point de départ pour un routage en sens inverse. Ici, il considère d'abord q1–q2, puis q0–q1.

Avec `[0, 1, 2]`, les deux interactions sont déjà possibles sans SWAP. Ce parcours suggère donc un meilleur placement initial pour le circuit original.

**Étape 4 — Répéter et retenir un placement prometteur**

SABRE peut répéter ces parcours aller-retour et essayer plusieurs placements de départ. Le placement `[0, 1, 2]` serait ici un bon candidat, puisqu'il permet un routage sans SWAP.

Cet exemple est fictif : il illustre le principe, pas une trace réelle de Qiskit ni l'ensemble de ses règles de sélection de SWAP.

```mermaid
flowchart TD
    A[Placement initial] --> B[Routage vers l'avant]
    B --> C[Placement final]
    C --> D[Routage en sens inverse]
    D --> E[Placement initial ajusté]
    E --> F{Encore des itérations ?}
    F -->|Oui| B
    F -->|Non| G[Proposer un mapping]
```

### SABRE dans notre V8Prime

Nous utilisons la classe `SabreLayout` de Qiskit, sans réimplémenter son algorithme :

```python
algo = SabreLayout(cmap, seed=arg, max_iterations=3,
                   layout_trials=4, swap_trials=4, skip_routing=True)
```

| Paramètre | Signification |
|---|---|
| `max_iterations=3` | Nombre d'itérations aller-retour par essai |
| `layout_trials=4` | Quatre essais de placement initial aléatoire |
| `swap_trials=4` | Quatre essais de routage par itération |
| `seed=arg` | Graine utilisée pour varier les essais |
| `skip_routing=True` | Récupérer le placement sans appliquer le routage au circuit de sortie ; les simulations internes restent effectuées |

Qiskit choisit un placement selon son critère interne lié au nombre de SWAP. Notre V8Prime récupère uniquement le mapping initial proposé, puis calcule sa profondeur avec `fitness`. Minimiser les SWAP et minimiser la profondeur ne sont pas exactement le même objectif.


## 2. VF2

### Principe

VF2 cherche à retrouver le graphe des interactions logiques à l'intérieur du graphe physique. C'est un problème de correspondance de sous-graphes. Qiskit utilise une variante appelée VF2++.

L'objectif est de placer tous les qubits logiques de manière que chaque paire qui interagit soit directement connectée sur la machine. Si cela réussit, aucun SWAP de routage n'est nécessaire pour ces interactions.

### Exemple simple

Reprenons les interactions q0–q1 et q1–q2.

```mermaid
flowchart LR
    q0((q0)) --- q1((q1)) --- q2((q2))
```

Cette fois, la machine possède cinq positions physiques.

```mermaid
flowchart LR
    p0((0)) --- p1((1)) --- p2((2)) --- p3((3)) --- p4((4))
```

**Étape 1 — Choisir une correspondance possible**

Pour illustrer la recherche, supposons que VF2 commence par placer q1 sur la position 2. Le qubit q1 doit être voisin des deux autres qubits.

Mapping partiel : `[?, 2, ?]`.

**Étape 2 — Respecter les connexions**

Les voisins physiques de 2 sont 1 et 3. On peut donc placer q0 sur 1 et q2 sur 3.

```mermaid
flowchart LR
    p0((0)) --- p1(("1 : q0")) --- p2(("2 : q1")) --- p3(("3 : q2")) --- p4((4))
```

Mapping obtenu : `[1, 2, 3]`.

| Interaction logique | Connexion physique | Respectée ? |
|---|---|---|
| q0–q1 | 1–2 | Oui |
| q1–q2 | 2–3 | Oui |

Ce mapping est une correspondance valide. D'autres sont possibles, par exemple `[0, 1, 2]`.

Si un choix partiel empêche de poursuivre, VF2 peut revenir en arrière et essayer une autre correspondance. Les vérifications de compatibilité permettent d'écarter des branches impossibles sans énumérer toutes les allocations complètes.

Le choix de q1 en premier est illustratif ; ce n'est pas une règle imposée à VF2++.

### Et si aucune correspondance n'existe ?

Reprenons le graphe logique à quatre qubits utilisé dans notre exemple de GRASP (on ignore les poids pour VF2) :

```mermaid
flowchart LR
    q0((q0)) --- q1((q1))
    q1 --- q3((q3))
    q3 --- q2((q2))
    q2 --- q0
```

Il forme un cycle. Le graphe physique en ligne de cinq positions ne contient aucun cycle. On ne peut donc pas conserver simultanément les quatre connexions logiques par un placement fixe de qubits distincts.

VF2 ne peut pas trouver de mapping parfait dans ce cas. Cela ne signifie pas que le circuit est inexécutable : un routage avec des SWAP reste possible, par exemple avec SABRE.

```mermaid
flowchart TD
    A[Graphes logique et physique] --> B[Construire une correspondance partielle]
    B --> C{Connexions respectées ?}
    C -->|Non| D[Revenir en arrière et essayer autrement]
    D --> B
    C -->|Oui| E{Tous les qubits placés ?}
    E -->|Non| B
    E -->|Oui| F[Mapping compatible]
    D -->|Recherche épuisée ou limite atteinte| G[Aucun mapping retourné]
```

### VF2 dans notre V8Prime

```python
algo = VF2Layout(coupling_map=cmap, seed=arg, call_limit=15000)
```

`call_limit=15000` limite l'effort de la recherche de correspondance. Ce n'est pas un nombre d'appels à notre fonction `fitness`, ni une durée en secondes.

Si Qiskit ne renvoie pas de placement (absence de correspondance, limite atteinte ou autre échec), la V8Prime continue avec les autres constructeurs. Une absence de résultat sous une limite de recherche n'est pas une preuve d'impossibilité.

Un placement parfait au sens des connexions ne garantit pas la profondeur minimale. Notre fonction `fitness` reste seule responsable du score réel.

## 3. Leur place dans la phase 1 de la V8Prime

Avec quatre workers et les paramètres habituels, voici l'ordre suivi :

1. Proposer l'identité et sept mappings construits par GRASP ou aléatoirement, puis les évaluer.
2. Soumettre une tentative VF2 et trois tentatives SABRE (avec des graines distinctes tirées par notre générateur aléatoire), dans un lot parallèle.
3. Récupérer les mappings valides disponibles et les évaluer avec `fitness`, sans réévaluer les doublons à ce stade.
4. Effectuer quelques réévaluations des meilleurs candidats (racing).
5. Choisir la meilleure solution observée comme point de départ de la phase 2.

```mermaid
flowchart TD
    A[Identité, GRASP et aléatoire] --> B[Évaluation fitness]
    B --> C[Une tentative VF2 et trois tentatives SABRE]
    C --> D[Évaluer les nouveaux mappings valides]
    D --> E[Quelques réévaluations des meilleurs]
    E --> F[Choisir la solution courante]
    F --> G[Phase 2 : recherche hybride]
```

NOTE : SABRE peut également être rappelé pendant la phase 2, lorsque la recherche stagne, pour proposer de nouveaux points de départ. VF2 n'est tenté qu'à l'initialisation dans cette implémentation.


## 5. Phase 2 — Améliorer les solutions sans rester bloqué

### 5.1. Mémoire, archive, élites et solution courante

À la fin de la phase 1, nous disposons de plusieurs allocations évaluées avec `fitness`. Pendant la phase 2, nous allons en créer beaucoup d'autres. Pour organiser cette recherche, la V8Prime utilise une mémoire, une archive, des élites, une solution courante et un record historique.

#### 1. La mémoire : conserver toutes les solutions testées

La mémoire (`data`) conserve chaque mapping évalué ainsi que tous les coûts obtenus pour ce mapping. Comme Qiskit peut retourner des coûts différents pour un même mapping, on conserve également son meilleur coût dans `keys`.

Exemple fictif avec quatre qubits logiques et cinq qubits physiques :

| Mapping | Allocation | Coûts observés (`data`) | Coût retenu (`keys`) |
|---|---|---|---:|
| A | `[0, 1, 2, 3]` | 24, 20, 23 | 20 |
| B | `[0, 1, 2, 4]` | 21, 25 | 21 |

La mémoire permet de savoir si un mapping a déjà été testé. On évite normalement de le réévaluer, sauf lorsque le racing décide de lui donner de nouveaux essais.

#### 2. L'archive : limiter le nombre de solutions à trier

Au cours de la recherche, la mémoire peut contenir des milliers de mappings. Les trier tous à chaque itération serait inutilement coûteux.

L'archive est donc un ensemble de travail plus petit :

- Chaque mapping évalué est ajouté à l'archive.
- Au début d'une itération, si l'archive contient plus de 320 mappings, elle est triée par coût croissant et seuls les 240 meilleurs sont conservés.
- Les mappings retirés de l'archive restent dans la mémoire (`data` et `keys`).

```mermaid
flowchart TD
    A[Nouveau mapping évalué] --> B[Mise à jour de la mémoire]
    A --> C[Ajout à l'archive]
    C --> D{Plus de 320 mappings au nettoyage ?}
    D -->|Oui| E[Conserver les 240 meilleurs]
    D -->|Non| F[Conserver l'archive actuelle]
    E --> G[Archive de travail]
    F --> G
```

Les valeurs 320 et 240 sont des paramètres choisis pour limiter le travail de classement, et non des valeurs optimales démontrées.

#### 3. Les élites : sélectionner de bonnes solutions différentes

Au début de chaque itération de la phase 2, après le nettoyage éventuel de l'archive, le programme examine ses 100 meilleurs mappings (ou tous s'il y en a moins). Il en sélectionne jusqu'à 12 : les élites.

On ne prend pas simplement les 12 meilleurs, car ils pourraient être presque identiques. On veut des solutions de bonne qualité **et suffisamment différentes** pour explorer plusieurs régions de l'espace des solutions.

Pour mesurer cette différence, on utilise la distance de Hamming : le nombre de positions où deux mappings diffèrent.

```text
A = [0, 1, 2, 3]
B = [0, 1, 2, 4]
              ^       1 différence

A = [0, 1, 2, 3]
C = [3, 2, 0, 1]
     ^  ^  ^  ^       4 différences
```

Le seuil de distance est `max(2, n//5)`, où `n` est le nombre de qubits logiques et `//` la division entière. Par exemple, pour 20 qubits logiques, deux élites doivent différer sur au moins 4 affectations.

Chaque nouveau candidat doit être suffisamment différent de **toutes** les élites déjà retenues.

Les élites servent notamment à choisir des points de départ, à générer des candidats et à effectuer des croisements. Leur liste est recalculée au cours de la recherche.

#### 4. La solution courante : le mapping sur lequel on travaille

La solution courante (`current`) est le mapping utilisé comme point de départ de la trajectoire de recherche actuelle.

À la fin de la phase 1, après les premières réévaluations, le meilleur mapping de l'archive devient la solution courante. Pendant la phase 2, on essaie de l'améliorer en générant de nouveaux mappings (notamment par recherche locale). D'autres candidats peuvent également être générés à partir des élites.

La solution courante peut changer de trois manières :

- Un meilleur candidat est trouvé : il devient la solution courante.
- Un candidat de même coût, ou parfois de coût supérieur, est accepté selon la règle inspirée du recuit simulé.
- Lors d'un redémarrage, on repart d'une élite pour explorer une autre région.

#### 5. Le record historique : ne jamais perdre la meilleure solution

`best` contient le mapping ayant donné le meilleur coût depuis le début de l'exécution ; `best_cost` contient ce coût.

Le record est actualisé dès qu'une évaluation (même une réévaluation) donne un coût strictement inférieur. Il est indépendant de la solution courante : accepter une moins bonne solution ne fait pas perdre le record.

#### 6. Comment ces éléments travaillent ensemble

```mermaid
flowchart TD
    I[Phase 1 : mappings initiaux évalués] --> C[Choisir la meilleure solution comme current]
    I --> M[Mémoire et archive]
    M --> T[Nettoyer et classer l'archive]
    T --> E[Sélectionner jusqu'à 12 élites diversifiées]
    E --> P[Générer des candidats à partir de current ou des élites]
    C --> P
    P --> V[Évaluer les candidats avec fitness et racing]
    V --> R[Actualiser le record si le coût diminue]
    V --> M
    V --> U[Mettre à jour current selon les règles de recherche]
    U --> C2[Solution courante pour le prochain tour]
    C2 --> P
```

La mémoire, l'archive et le record sont mis à jour à chaque évaluation. Les élites sont sélectionnées au début de chaque tour de la boucle principale. Le schéma résume leurs relations ; les redémarrages et le choix adaptatif des opérateurs sont détaillés dans les sections suivantes.


### 5.2. Les sept opérateurs

| Opérateur | Modification | Utilité |
|---|---|---|
| `local` | Échange de deux affectations ou réaffectation vers une position libre | Intensification |
| `repair` | Détruire un ensemble aléatoire d'affectations puis reconstruire | Changer de voisinage |
| `related` | Détruire des affectations de qubits liés puis reconstruire | Modifier un groupe d'interactions |
| `cross` | Recombiner avec un autre mapping élite (path relinking) | Combiner des caractéristiques utiles |
| `shake` | Effectuer plusieurs échanges | Sortir d'un minimum local |
| `grasp` | Construire une nouvelle solution guidée | Explorer une autre région |
| `random` | Tirer une nouvelle allocation aléatoire | Maintenir une exploration non biaisée |

#### Recherche locale : petits mouvements

Pour un mapping `[2, 0, 4]`, la représentation complète `[2, 0, 4 | 1, 3]` ajoute les positions physiques inutilisées. Le programme peut ainsi échanger deux positions affectées ou une position affectée et une position libre.

```text
Mapping de départ   [2, 0, 4 | 1, 3]
Échange q0/q1       [0, 2, 4 | 1, 3]  → [0, 2, 4]
Réaffectation q2    [2, 0, 1 | 4, 3]  → [2, 0, 1]
```

Les propositions mêlent mouvements favorisés par le guide, échanges de positions physiques voisines et mouvements aléatoires. Les mappings restent admissibles et les candidats déjà évalués sont ignorés lors de cette exploration ordinaire.

#### ALNS : destruction et reconstruction

ALNS (*Adaptive Large Neighborhood Search*) explore un voisinage plus large qu'un simple échange. Le code utilise deux variantes : `repair` retire des qubits au hasard ; `related` privilégie des qubits qui interagissent avec un qubit choisi.

```mermaid
flowchart LR
    A["[2, 0, 4, 5]"] --> B["Détruire q1 et q3"]
    B --> C["[2, ?, 4, ?]"]
    C --> D["Reconstruire parmi les positions libres"]
    D --> E["[2, 1, 4, 0]"]
```

Exemple fictif avec six positions physiques : après destruction, les positions 0, 1, 3 et 5 sont libres. La reconstruction traite en priorité les qubits fortement liés aux qubits déjà placés, puis tire une position parmi les meilleures selon le guide. Les positions choisies sont retirées de l'ensemble libre, ce qui garantit l'absence de doublons.

En temps normal, la taille de destruction est tirée entre 2 et environ 30 % des qubits logiques ; en cas de stagnation, la borne monte à environ 55 % (arrondie vers le bas, avec un minimum de 2). Le choix adaptatif des opérateurs rend cette approche inspirée d'ALNS.

#### Croisement : path relinking

Partant de A = `[2, 0, 4]` et d'un élite B = `[0, 4, 2]`, on peut vouloir reprendre la position 0 de B pour le qubit q0. Au lieu de créer un doublon, on échange la position de q0 avec celle qui contient 0 dans A. On obtient `[0, 2, 4]`. D'autres échanges peuvent rapprocher ce mapping de B.

Le code choisit aléatoirement une partie des affectations différentes à rapprocher. Si la recombinaison ne dispose pas de suffisamment d'élites, l'opérateur utilise une perturbation à la place.

### 5.3. Comment les opérateurs sont-ils choisis ?

Chaque opérateur débute avec un poids de 1. Lorsqu'il génère de bons candidats, son poids est ajusté en fonction de leurs performances par rapport à la solution courante. La récompense dépend du gain relatif, avec un bonus si le candidat est au moins aussi bon que la solution courante.

$$
 w_{nouveau}=\max(0.20,\;0.88w_{ancien}+0.12\overline{r}).
$$

`r` est la récompense calculée à partir des scores minimaux des candidats. La moyenne concerne **les récompenses des opérateurs**, jamais la sélection du mapping final. Le lissage évite de changer les préférences trop brutalement.

Le choix garde 15 % de probabilité de tirer un opérateur uniformément. En cas de stagnation, les poids utilisés pour le tirage de `repair`, `related`, `shake` et `grasp` sont multipliés par 1,5.

Avec quatre workers, chaque tour cherche normalement à produire huit candidats distincts : quatre voisins locaux sont demandés (deux en stagnation), puis les autres places sont attribuées aux opérateurs adaptatifs. Si le lot est incomplet, des candidats aléatoires sont proposés en complément.

### 5.4. Accepter une dégradation : inspiration du recuit simulé

Une recherche strictement descendante peut s'arrêter dans un minimum local. Ici, le meilleur nouveau candidat du lot est comparé à `current`.

- Si son coût est inférieur, il devient la solution courante.
- S'il est égal, il est accepté.
- S'il est supérieur de `delta`, il peut être accepté avec une probabilité `exp(-delta / T)`.

```mermaid
flowchart TD
    A[Meilleur nouveau candidat] --> B{Comparer à current}
    B -->|Meilleur| C[Accepter]
    B -->|Égal| C
    B -->|Moins bon| D{Tirage selon exp de moins delta sur T}
    D -->|Oui| C
    D -->|Non| E[Conserver current]
    C --> F[Poursuivre la recherche]
    E --> F
```

La température diminue selon le temps écoulé par rapport au plafond de recherche. Exemple illustratif : pour un écart de 2 et une température de 4, la probabilité d'acceptation vaut environ 61 % ; pour une température de 1, environ 14 %. Il devient donc plus difficile d'accepter une dégradation tard dans la recherche.

**Important :** changer `current` n'efface jamais `best`. Un détour par une moins bonne solution peut mener à un nouveau record.

### 5.5. Redémarrages et diversification

La stagnation locale est détectée à partir du nombre de tours sans amélioration de la trajectoire (8 tours) ou du temps depuis le dernier record global (environ 30 secondes avec les paramètres par défaut). L'algorithme favorise alors les perturbations et la reconstruction.

Après 8 tours sans amélioration de `current`, ou tous les 17 tours, il peut repartir d'une élite différente. Le code essaie d'éviter les six derniers points de départ mémorisés. Il peut également demander de nouvelles propositions SABRE à intervalles espacés lorsqu'il stagne.

On retrouve le compromis **intensification / diversification** étudié dans les métaheuristiques : exploiter les bonnes régions et explorer de nouvelles régions. La variation de la taille des mouvements rappelle également le principe de VNS, sans être une implémentation canonique de VNS.

## 6. Racing — Réévaluer les solutions prometteuses

Comme la profondeur Qiskit peut varier pour un même mapping, il peut être intéressant de retenter certains candidats plutôt que d'évaluer uniquement des solutions inédites.

```mermaid
flowchart TD
    A[Évaluer les nouveaux mappings] --> B[Classer par minimum observé]
    B --> C{Candidat prometteur ?}
    C -->|Oui| D[Quelques nouvelles évaluations]
    C -->|Non| E[Une observation suffit pour le moment]
    D --> F[Mettre à jour le minimum]
    E --> G[Continuer la recherche]
    F --> G
```

Le racing privilégie jusqu'à deux nouveaux candidats proches du meilleur coût courant ou historique, avec une marge de `max(1, 3,5 % du seuil)`. Il peut aussi retenter les meilleures solutions de l'archive à certaines fréquences. La cible initiale est souvent trois observations, puis cinq ou sept pour certains bons candidats. Le nombre de réévaluations est limité par des caps et par le temps restant.

Pendant la recherche principale, le code surveille une proportion de 28 % d'évaluations de racing (avec exceptions au démarrage et pour les essais finaux). Ce n'est pas une garantie que la proportion finale restera exactement sous 28 %.

Exemple : un mapping noté 41, puis 39, puis 44 conserve le score 39. Le racing n'est donc plus destiné à valider une médiane comme dans la V8 : il cherche à obtenir un meilleur minimum.

Cette stratégie crée un compromis : davantage de réévaluations augmente les occasions d'observer un faible coût, mais réduit le nombre de mappings différents explorés. Elle peut aussi favoriser un mapping qui a bénéficié d'une réalisation particulièrement favorable du routage.

## 7. Parallélisation — quatre workers, une recherche

Le processus principal construit les lots et traite les résultats ; les workers calculent principalement `fitness` et, ponctuellement, des propositions SABRE/VF2. Les lots sont soumis avec `multiprocessing.Pool.apply_async` ; le parent relève les résultats disponibles sans attendre indéfiniment une tâche lente.

Le mode `spawn` est utilisé pour Windows. Chaque worker charge l'instance courante grâce à l'initialiseur du pool. Un nouveau pool est créé pour chaque instance. Les quatre workers par défaut (ou moins si le CPU disponible est inférieur) n'impliquent pas un gain garanti de facteur quatre : le chargement, les transferts, la génération des candidats et le coût de Qiskit interviennent également.

## 8. Phase 3 — Arrêt et derniers essais

La V8Prime n'est pas limitée aux cinq minutes des anciennes versions. Par défaut :

| Paramètre | Valeur |
|---|---:|
| Durée minimale de recherche visée | 600 s (10 min) |
| Patience depuis le dernier record | 300 s (5 min) |
| Plafond d'optimisation | 1 200 s (20 min) |

L'exploration s'arrête lorsque la durée minimale est atteinte **et** que le dernier record date d'au moins 300 s, ou lorsque le plafond approche. D'autres causes sont possibles (interruption, erreur ou absence de candidats/résultats). Une réserve de temps permet de terminer les derniers essais.

Exemple : si le dernier record est trouvé à 480 s, l'arrêt sur stagnation peut intervenir vers 780 s. S'il est trouvé à 30 s et qu'aucune amélioration ne suit, l'exploration vise tout de même 600 s.

À la fin, le programme retente une liste d'au plus 14 bons mappings, avec une cible de trois observations, puis jusqu'à cinq finalistes avec une cible de neuf observations. Ce sont des cibles, pas des quotas garantis. Le meilleur coût historique est exporté, même si les dernières réévaluations sont moins favorables. Le délai de chargement initial dans le parent et le temps de génération du graphique ne font pas partie du budget mesuré ; une petite marge est prévue pour fermer les workers.

## 9. Utilisation du nouveau fichier

Placer `StudentCodeV8Prime.py` à la racine du projet à côté de `source.py` et du dossier `Instances/`. Installer Matplotlib une seule fois dans l'environnement Python 3.10 utilisé pour le projet (Qiskit 1.2.4 pour le projet).

```powershell
.\.venv310\Scripts\python.exe -m pip install matplotlib
```

Exécution habituelle (variable `instance_num`) :

```powershell
.\.venv310\Scripts\python.exe StudentCodeV8Prime.py
```

Une seule instance, sans modifier le code :

```powershell
.\.venv310\Scripts\python.exe StudentCodeV8Prime.py --instance 5
```

Toutes les instances 1 à 9 successivement, avec quatre workers au sein de chacune :

```powershell
.\.venv310\Scripts\python.exe StudentCodeV8Prime.py --all
```


Les durées peuvent être personnalisées avant le lancement :

```powershell
$env:QUBIT_LONG_MAX_SECONDS = "1200"
$env:QUBIT_LONG_MIN_SECONDS = "600"
$env:QUBIT_LONG_PATIENCE_SECONDS = "300"
```

Ces paramètres sont par instance. Neuf instances peuvent donc représenter jusqu'à environ trois heures d'optimisation au plafond, hors chargements et exports. La contrainte future de 10 minutes pour 3 instances nécessite une autre configuration et des tests spécifiques.

### 9.1. Fichiers générés

```text
resultats_v8_prime/
└── executions/
    └── AAAAMMJJ_HHMMSS_microsecondes/
        ├── GroupeXX_Instance_1.txt
        ├── GroupeXX_Instance_1.csv
        ├── GroupeXX_Instance_1.png
        ├── ...
        ├── GroupeXX_Instance_9.txt
        ├── GroupeXX_Instance_9.csv
        ├── GroupeXX_Instance_9.png
        └── bilan.csv
```

- `.txt` : mapping et coût minimal, sur une ligne, sauvegardés à chaque record.
- `.csv` : temps en secondes, meilleur coût et nombre d'évaluations, une ligne par nouveau record.
- `.png` : courbe en escalier du minimum historique, générée en fin d'instance ou lors d'une interruption gérée. Sans Matplotlib, le CSV reste disponible.
- `bilan.csv` : statut, motif d'arrêt, coût, évaluations, allocations distinctes, réévaluations, temps du dernier record et durées par instance.

Chaque campagne possède un dossier distinct afin de ne pas écraser les anciens résultats. Ctrl+C arrête la campagne ; les records déjà enregistrés sont conservés, et le programme essaie de produire le bilan et le graphique de l'instance interrompue. Un arrêt forcé du processus peut empêcher ces dernières opérations. Les instances non encore lancées n'ont pas de ligne de résultat. Les fichiers permettent de suivre les progrès mais ne constituent pas une reprise de l'état interne de la recherche.


### Exemple d'interprétation : instance 9

```mermaid
flowchart LR
    A["2 s : 58"] --> B["3 s : 46"]
    B -->|Stagnation| C["191,1 s : 45"]
    C --> D["201,6 s : 40"]
    D --> E["202,6 s : 37"]
    E -->|Stagnation| F["600,59 s : fin, 37"]
```

L'essentiel de l'amélioration finale est obtenu avant cinq minutes. Pour l'instance 3, en revanche, le passage de 109 à 108 a lieu après environ 9 min 36 s. Le temps supplémentaire peut donc être utile dans certains cas, mais pas systématiquement.

Le mapping final de l'instance 5 a notamment donné les observations `307, 319, 319, 312, 315, 313, 313, 315, 308`. Le score exporté 307 est correct pour le critère du minimum observé ; il ne garantit pas qu'une prochaine évaluation donnera 307.

Une comparaison rigoureuse des versions doit utiliser le même critère, le même budget et idéalement plusieurs exécutions indépendantes. Les essais interrompus ne sont pas directement comparables à des essais complets. Les résultats actuels ne démontrent donc pas que la V8Prime est toujours supérieure à la V7 ou à la V8.

## 11. Se repérer dans le code

| Fonction ou classe | Rôle |
|---|---|
| `fitness` et `tache` | Évaluer les mappings avec la fonction imposée ou obtenir des amorces |
| `Guide` | Construire les graphes et proposer des mappings admissibles |
| `Guide.grasp`, `voisins`, `repair`, `crossover`, `perturb` | Opérateurs de construction et de modification |
| `Search.record`, `score`, `rank`, `elite` | Mémoire des coûts, record, classement et diversité |
| `Search.batch`, `evaluate`, `race` | Évaluation parallèle et réévaluations |
| `Search.propose`, `choose_op`, `run` | Pilotage de la métaheuristique et boucle centrale |
| `plot_convergence` | Transformer le CSV en graphique |
| `load_instance`, `run_one`, `main` | Charger, lancer et enchaîner les instances ; gérer les exports |

## 12. À retenir pour expliquer l'algorithme à l'oral

La V8Prime construit plusieurs allocations initiales à l'aide de GRASP, SABRE, VF2 et de l'aléatoire. Elle conserve des solutions élites diversifiées, puis alterne recherche locale, reconstruction ALNS, recombinaison et perturbations. Les opérateurs sont sélectionnés en fonction de leur efficacité observée. Le recuit simulé et les redémarrages permettent de sortir de certains minima locaux. Les évaluations sont réalisées en parallèle avec la fonction Qiskit officielle, et quelques candidats sont réévalués par racing pour tenter d'améliorer leur minimum. Le meilleur coût historique est sauvegardé en continu. La recherche s'arrête sur stagnation ou à l'approche du plafond de temps.