# Comprendre la V8Prime (V8′)

**Mini-projet de graphes et optimisation combinatoire - Qubit allocation problem**

Cette documentation explique l'algorithme de `StudentCodeV8Prime.py`, dans sa version avec exécution automatique des instances et graphiques de convergence. Elle est autonome : il n'est pas nécessaire d'avoir lu les documentations V7 et V8 pour comprendre le fonctionnement.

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

Le fichier imposé `source.py` utilise Qiskit pour transpiler le circuit avec le mapping proposé et retourne `QC.depth()`. L'objectif est de minimiser cette profondeur, **pas simplement de minimiser le nombre de SWAP ou les distances dans le graphe**.

La transpilation peut être stochastique : deux évaluations du même mapping peuvent retourner des profondeurs différentes. La V8Prime retient le **minimum effectivement observé** pour chaque mapping, puis le minimum historique parmi tous les mappings évalués.

Exemple fictif :

| Mapping | Évaluations | Score retenu |
|---|---|---:|
| A | 41, 39, 42 | 39 |
| B | 38, 44, 45 | 38 |

B est préféré, même si ses autres évaluations sont moins bonnes. Le minimum n'est pas une garantie de reproductibilité : une nouvelle transpilation peut donner une profondeur supérieure.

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

Les interactions logiques sont pondérées suivant leur ordre d'apparition. Le code construit trois modèles, avec des paramètres de décroissance 0,12 ; 0,45 ; 10. Certains privilégient donc fortement le début du circuit, d'autres tiennent compte de presque tout le circuit.

Un coût indicatif s'écrit, pour le modèle `k` :

$$
G_k(p)=\sum_{i<j} W^{(k)}_{ij}\,D_{p_i,p_j}.
$$

Il sert à classer des mouvements, à construire des mappings et à choisir des positions lors des reconstructions. Les variations de ce coût pour les échanges sont calculées avec NumPy, sans appeler Qiskit.

**Attention :** un meilleur score du guide ne garantit pas une meilleure profondeur. C'est pourquoi des propositions aléatoires et des voisins non prioritaires sont aussi testés. Seules les évaluations de `fitness` déterminent le classement réel.

## 4. Phase 1 — Construire plusieurs points de départ

### 4.1. GRASP : construction gloutonne randomisée

GRASP (*Greedy Randomized Adaptive Search Procedure*) combine une construction informée et de l'aléatoire.

À chaque étape, le code privilégie les qubits logiques ayant beaucoup d'interactions, notamment avec ceux déjà placés. Il choisit au hasard parmi les trois qubits logiques les mieux classés (ou moins s'il en reste moins). Il classe ensuite les positions physiques libres selon leur proximité pondérée avec les qubits déjà affectés, avec un petit terme de centralité. Une position est tirée parmi les 1, 2 ou 3 meilleures selon la taille choisie de la liste restreinte de candidats (RCL).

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

La dernière descente améliore le coût indicatif du graphe, non directement la profondeur Qiskit. Il s'agit d'une construction inspirée de GRASP, intégrée dans la métaheuristique globale.

### 4.2. SABRE, VF2 et diversité initiale

| Constructeur | Principe | Rôle |
|---|---|---|
| Identité | Affecter `i` à `i` | Point de départ simple |
| GRASP | Construction gloutonne randomisée avec le guide | Exploiter la structure |
| SABRE | Heuristique Qiskit de placement liée au routage des portes | Proposer des placements informés |
| VF2 | Chercher une correspondance entre graphe logique et graphe physique | Tenter un placement compatible avec les interactions |
| Aléatoire | Tirer `n` positions physiques distinctes | Diversifier les points de départ |

Avec quatre workers, le lot initial comporte huit propositions avant dédoublonnage : l'identité et sept constructions (GRASP ou aléatoires). Le code tente ensuite une amorce VF2 et trois amorces SABRE. Un constructeur Qiskit peut échouer ou ne pas retourner de mapping valide : la recherche continue avec les autres solutions.

Les constructeurs proposent uniquement des mappings, tous notés par la même fonction `fitness` officielle. Les meilleurs reçoivent quelques réévaluations avant le début de la boucle principale.

## 5. Phase 2 — Améliorer les solutions sans rester bloqué

### 5.1. Mémoire, archive et solution courante

Il faut distinguer trois notions :

| Notion | Fonction |
|---|---|
| `current` | Mapping de départ de la trajectoire actuelle ; il peut se dégrader temporairement |
| Archive et élites | Ensemble de candidats compétitifs, puis sélection de mappings de qualité suffisamment différents |
| `best`, `best_cost` | Record historique, qui ne peut jamais se dégrader |

`data` conserve toutes les observations de chaque mapping ; `keys` mémorise son minimum et sert au classement. Les évaluations ordinaires évitent les mappings déjà visités. Le racing autorise explicitement leur réévaluation.

L'archive de travail est ramenée aux 240 meilleurs candidats lorsqu'elle dépasse 320 entrées (au moment du nettoyage). Parmi les 100 premiers de cette archive, le programme sélectionne jusqu'à 12 élites suffisamment différentes : leur distance de Hamming (nombre d'affectations différentes) doit être d'au moins `max(2, n//5)`.

Cela permet de repartir de plusieurs régions de l'espace des solutions plutôt que toujours du champion. Ce fonctionnement présente une inspiration mémétique (recombinaison et amélioration locale), mais n'est pas un algorithme génétique classique à générations fixes.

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

```mermaid
flowchart TD
    M[Processus principal : choix des mappings, archive, record]
    M --> L[Lot de candidats]
    L --> W1[Worker 1 - fitness]
    L --> W2[Worker 2 - fitness]
    L --> W3[Worker 3 - fitness]
    L --> W4[Worker 4 - fitness]
    W1 --> R[Retour des coûts]
    W2 --> R
    W3 --> R
    W4 --> R
    R --> M
```

La recherche est de type maître-travailleurs, **pas quatre algorithmes indépendants**. Le processus principal construit les lots et traite les résultats ; les workers calculent principalement `fitness` et, ponctuellement, des propositions SABRE/VF2. Les lots sont soumis avec `multiprocessing.Pool.apply_async` ; le parent relève les résultats disponibles sans attendre indéfiniment une tâche lente.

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

Pour une campagne en arrière-plan sous PowerShell, depuis la racine du projet :

```powershell
Start-Process -FilePath ".\.venv310\Scripts\python.exe" `
    -ArgumentList "-u StudentCodeV8Prime.py --all" `
    -WorkingDirectory (Get-Location).Path `
    -RedirectStandardOutput "execution_v8prime.log" `
    -RedirectStandardError "erreurs_v8prime.log" `
    -WindowStyle Hidden
```

Consulter l'avancement avec `Get-Content execution_v8prime.log -Tail 20 -Wait` (Ctrl+C arrête cette consultation, pas le calcul détaché). Éviter de mettre le PC en veille. Pour un arrêt interactif propre, préférer le lancement normal dans un terminal et Ctrl+C dans ce terminal.

Les durées peuvent être personnalisées avant le lancement :

```powershell
$env:QUBIT_LONG_MAX_SECONDS = "1200"
$env:QUBIT_LONG_MIN_SECONDS = "600"
$env:QUBIT_LONG_PATIENCE_SECONDS = "300"
```

Ces paramètres sont par instance, pas pour la campagne entière. Neuf instances peuvent donc représenter jusqu'à environ trois heures d'optimisation au plafond, hors chargements et exports. La contrainte future de 10 minutes pour 3 instances nécessite une autre configuration et des tests spécifiques.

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

## 10. Premiers résultats expérimentaux

Résultats issus des logs transmis pour la V8Prime **avant l'ajout du mode automatique**. Ils ne constituent pas une nouvelle campagne de tests. Les données manquantes restent non renseignées.

| Instance | Minimum observé | Temps du record (s) | Temps total (s) | Évaluations | Statut dans les logs |
|---:|---:|---:|---:|---:|---|
| 1 | 20 | 25,5 | ≥ 420,6 | ≥ 23 367 | Fin non documentée |
| 2 | — | — | — | — | Non documentée |
| 3 | 108 | 576,3 | 877,18 | 23 241 | Terminée |
| 4 | — | — | — | — | Non documentée |
| 5 | 307 | 307,0 | 609,85 | 8 748 | Terminée |
| 6 | — | — | — | — | Non documentée |
| 7 | 22 | 2,1 | — | ≥ 9 | Interrompue |
| 8 | 18 | 54,2 | ≥ 120,2 | ≥ 4 390 | Interrompue |
| 9 | 37 | 202,6 | 600,59 | 18 946 | Terminée |

Les bornes inférieures sont les dernières valeurs visibles dans les logs, et non la durée ou le nombre d'évaluations exacts lors de l'interruption.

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

**Les mécanismes d'optimisation restent ceux de la V8Prime précédente.** Les ajouts du nouveau fichier concernent le chargement multi-instance, la journalisation, les graphiques et la gestion des campagnes. Ils ne constituent pas une nouvelle stratégie de recherche, même si les opérations d'écriture peuvent légèrement modifier le nombre d'évaluations effectuées dans un budget donné.

---

Sources de cette documentation : code de la nouvelle `StudentCodeV8Prime.py`, fonction `fitness_inner` de `source.py`, logs de la campagne V8Prime partielle transmis précédemment. Pour l'historique des versions et les liens détaillés avec les méthodes du cours : [Documentation V7](DOCUMENTATION_V7.md) et [Documentation V8](DOCUMENTATION_V8.md). Les exemples de mappings et de mouvements pédagogiques sont fictifs. Les nouveaux graphiques et le mode automatique restent à valider sur les instances Qiskit réelles ; aucun nouveau résultat expérimental n'est inventé ici.
