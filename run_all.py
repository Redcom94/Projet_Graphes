
# -*- coding: utf-8 -*-

"""
Tests experimentaux de Tabu Search.

Permet de choisir :
- Les instances a tester
- Le nombre de repetitions
- L'algorithme classique ou ameliore
- Les parametres de recherche

Les anciens resultats ne sont jamais ecrases.
"""

import argparse
import csv
import time
import statistics
from datetime import datetime
from pathlib import Path

from source import instance_selector, fitness_inner


# ============================================================
# PARAMETRES ET ARGUMENTS
# ============================================================

parser = argparse.ArgumentParser(
    description="Comparaison des algorithmes Tabu Search"
)

parser.add_argument(
    "--instances",
    nargs="+",
    default=["1", "2", "3"],
    help="Numeros des instances ou 'all'"
)

parser.add_argument(
    "--runs",
    type=int,
    default=1,
    help="Nombre de repetitions par instance"
)

parser.add_argument(
    "--algo",
    choices=["classic", "improved"],
    default="classic"
)

parser.add_argument(
    "--iterations",
    type=int,
    default=80
)

parser.add_argument(
    "--candidates",
    type=int,
    default=24
)

parser.add_argument(
    "--tenure",
    type=int,
    default=7
)

parser.add_argument(
    "--seed",
    type=int,
    default=42
)

args = parser.parse_args()

if args.runs < 1:
    parser.error("--runs doit etre >= 1")

if args.iterations < 0:
    parser.error("--iterations doit etre >= 0")

if args.candidates < 1:
    parser.error("--candidates doit etre >= 1")

if args.tenure < 0:
    parser.error("--tenure doit etre >= 0")

# Choix des instances
if args.instances == ["all"]:
    instances = list(range(1, 10))
else:
    try:
        instances = list(dict.fromkeys(
            int(x) for x in args.instances
        ))
    except ValueError:
        parser.error("Utiliser des numeros ou 'all'")

    if any(x < 1 or x > 9 for x in instances):
        parser.error("Les instances doivent etre entre 1 et 9")


# ============================================================
# CHOIX DE L'ALGORITHME
# ============================================================

if args.algo == "classic":
    from StudentCode import tabu_search

else:
    from StudentCode_improved import tabu_search


# ============================================================
# DOSSIER DES RESULTATS
# ============================================================

BASE_DIR = Path(__file__).resolve().parent

# Chaque lancement a son propre dossier
timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")

DOSSIER = (
    BASE_DIR
    / "resultats_experiences"
    / args.algo
    / timestamp
)

MEILLEURS = DOSSIER / "meilleures_solutions"
HISTORIQUE = DOSSIER / "historique"

MEILLEURS.mkdir(parents=True, exist_ok=True)
HISTORIQUE.mkdir(parents=True, exist_ok=True)


# ============================================================
# FONCTION DE SAUVEGARDE
# ============================================================

def save_csv(path, rows):
    if not rows:
        return

    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=list(rows[0].keys())
        )
        writer.writeheader()
        writer.writerows(rows)


# ============================================================
# FONCTION PRINCIPALE
# ============================================================

def main():

    all_results = []
    summaries = []

    print("\n" + "=" * 65)
    print("EXPERIENCES TABU SEARCH")
    print("=" * 65)

    print("Algorithme :", args.algo)
    print("Instances :", instances)
    print("Repetitions :", args.runs)
    print("Iterations :", args.iterations)
    print("Candidats :", args.candidates)
    print("Duree tabou :", args.tenure)

    for instance_num in instances:

        print("\n" + "=" * 65)
        print(f"INSTANCE {instance_num}")
        print("=" * 65)

        try:
            backend, circuit, n, m = instance_selector(
                instance_num
            )
        except Exception as e:
            print("Erreur chargement :", e)
            continue

        print(f"n = {n}, m = {m}")

        # Fonction objectif pour cette instance
        def objective(mapping):
            return fitness_inner(
                mapping,
                circuit,
                backend
            )

        best_score = float("inf")
        best_mapping = None
        best_seed = None
        best_run = None

        history = []

        # ====================================================
        # REPETITIONS
        # ====================================================

        for repetition in range(1, args.runs + 1):

            seed = args.seed + repetition - 1

            print(
                f"\nRepetition {repetition}/{args.runs}"
                f" | seed = {seed}"
            )

            start = time.perf_counter()

            try:
                
                # Parametres communs aux deux algorithmes
                params = {
                    "objective": objective,
                    "n": n,
                    "m": m,
                    "max_iterations": args.iterations,
                    "candidate_count": args.candidates,
                    "tabu_tenure": args.tenure,
                    "seed": seed,
                }

                # La version amelioree utilise la topologie
                if args.algo == "improved":
                    params["circuit"] = circuit
                    params["backend"] = backend

                mapping, score = tabu_search(**params)


            except Exception as e:
                print("Erreur execution :", e)
                continue

            elapsed = time.perf_counter() - start

            result = {
                "instance": instance_num,
                "repetition": repetition,
                "seed": seed,
                "fitness": score,
                "temps_s": round(elapsed, 4),
                "mapping": str(mapping)
            }

            history.append(result)
            all_results.append(result)

            print(f"Fitness = {score}")
            print(f"Temps = {elapsed:.2f} s")
            print(f"Mapping = {mapping}")

            # Garder le meilleur score
            if score < best_score:

                best_score = score
                best_mapping = mapping.copy()
                best_seed = seed
                best_run = repetition

                print(">>> Nouveau meilleur score !")

        # ====================================================
        # STATISTIQUES
        # ====================================================

        if not history:
            print("Aucune repetition reussie")
            continue

        scores = [r["fitness"] for r in history]
        times = [r["temps_s"] for r in history]

        mean_score = statistics.mean(scores)

        std_score = (
            statistics.stdev(scores)
            if len(scores) > 1 else 0
        )

        mean_time = statistics.mean(times)

        summary = {
            "instance": instance_num,
            "n": n,
            "m": m,
            "repetitions": len(history),
            "best_fitness": best_score,
            "best_seed": best_seed,
            "best_repetition": best_run,
            "mean_fitness": round(mean_score, 4),
            "std_fitness": round(std_score, 4),
            "mean_time_s": round(mean_time, 4),
            "best_mapping": str(best_mapping)
        }

        summaries.append(summary)

        # Enregistrer le meilleur mapping
        mapping_file = (
            MEILLEURS
            / f"Groupeabdou_Instance_{instance_num}.txt"
        )

        mapping_file.write_text(
            str(best_mapping) + "\n",
            encoding="utf-8"
        )

        # Historique de l'instance
        save_csv(
            HISTORIQUE
            / f"Instance_{instance_num}_repetitions.csv",
            history
        )

        # Sauvegardes progressives
        save_csv(
            DOSSIER / "mesures_detaillees.csv",
            all_results
        )

        save_csv(
            DOSSIER / "resume_instances.csv",
            summaries
        )

        print("\n--- MEILLEUR RESULTAT ---")
        print("Fitness :", best_score)
        print("Seed :", best_seed)
        print("Repetition :", best_run)
        print("Mapping :", best_mapping)
        print("Fitness moyenne :", round(mean_score, 4))
        print("Temps moyen :", round(mean_time, 2), "s")

    # ========================================================
    # RAPPORT FINAL
    # ========================================================

    rapport = [
        "RAPPORT EXPERIMENTAL TABU SEARCH",
        "=" * 60,
        f"Algorithme : {args.algo}",
        f"Instances : {instances}",
        f"Repetitions : {args.runs}",
        f"Iterations : {args.iterations}",
        f"Candidats : {args.candidates}",
        f"Duree tabou : {args.tenure}",
        f"Seed initiale : {args.seed}",
        ""
    ]

    for r in summaries:

        rapport.extend([
            "-" * 60,
            f"Instance {r['instance']}",
            f"n = {r['n']}, m = {r['m']}",
            f"Fitness minimale : {r['best_fitness']}",
            f"Fitness moyenne : {r['mean_fitness']}",
            f"Ecart-type : {r['std_fitness']}",
            f"Temps moyen : {r['mean_time_s']} s",
            f"Seed gagnante : {r['best_seed']}",
            f"Repetition gagnante : {r['best_repetition']}",
            f"Mapping : {r['best_mapping']}",
            ""
        ])

    (DOSSIER / "rapport.txt").write_text(
        "\n".join(rapport),
        encoding="utf-8"
    )

    print("\n" + "=" * 65)
    print("EXPERIENCES TERMINEES")
    print("=" * 65)

    print("Dossier :", DOSSIER)
    print("Instances reussies :", len(summaries))
    print("Resultats sauvegardes.")


if __name__ == "__main__":
    main()
