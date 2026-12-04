
import json
from pathlib import Path
from collections import Counter
from numbers import Real


# ============================================================
# CONFIGURATION
# ============================================================

BASE_DIR = Path(__file__).resolve().parents[2]
PROCESSED_DIR = BASE_DIR / "data" / "processed"

OPERATOR_FILES = {
    "AIRTEL": PROCESSED_DIR / "airtel" / "airtel_offers.json",
    "YAS": PROCESSED_DIR / "yas" / "yas_offers.json",
    "ORANGE": PROCESSED_DIR / "orange" / "orange_offers.json",
}


# ============================================================
# OUTILS
# ============================================================

def is_available(value):
    """Une valeur numérique positive ou nulle est considérée renseignée."""

    return (
        isinstance(value, Real)
        and not isinstance(value, bool)
        and value >= 0
    )


def load_offers(operator, file_path):
    """Charge les offres normalisées d'un opérateur."""

    if not file_path.exists():
        print(f"\nERREUR : fichier introuvable pour {operator}")
        print(file_path)
        return None

    try:
        with open(file_path, "r", encoding="utf-8") as file:
            data = json.load(file)

    except (json.JSONDecodeError, OSError) as error:
        print(f"\nERREUR de lecture pour {operator} : {error}")
        return None

    if not isinstance(data, dict):
        print(f"\nERREUR : structure JSON invalide pour {operator}")
        return None

    offers = data.get("offers")

    if not isinstance(offers, list):
        print(f"\nERREUR : liste d'offres invalide pour {operator}")
        return None

    return offers


def percentage(part, total):
    """Calcule un pourcentage."""

    if total == 0:
        return 0

    return round(part / total * 100, 1)


def has_sms(sms):
    """Vérifie si une quantité de SMS est renseignée."""

    if not isinstance(sms, dict):
        return False

    fields = [
        "same_network",
        "other_networks",
        "all_networks",
        "unspecified",
    ]

    return any(is_available(sms.get(field)) for field in fields)


# ============================================================
# ANALYSE DE LA COUVERTURE
# ============================================================

def analyze_operator(operator, offers):

    total = len(offers)

    stats = {
        "total": total,
        "categories": Counter(),

        # Caractéristiques renseignées.
        "price": 0,
        "internet": 0,
        "calls": 0,
        "calls_minutes": 0,
        "call_credit": 0,
        "sms": 0,

        # Informations complémentaires.
        "validity": 0,
        "activation_code": 0,

        # Nombre d'offres auxquelles chaque contrôle s'applique.
        "expected": {
            "price": total,
            "internet": 0,
            "calls": 0,
            "sms": 0,
        },

        "duplicates": [],

        "missing": {
            "price": [],
            "internet": [],
            "calls": [],
            "sms": [],
        },
    }

    seen = {}

    for index, offer in enumerate(offers, start=1):

        if not isinstance(offer, dict):
            continue

        name = offer.get("name", f"Offre {index}")

        # Catégorie.
        category = str(
            offer.get("category", "inconnue")
        ).lower()

        stats["categories"][category] += 1

        # ----------------------------------------------------
        # PRIX : obligatoire pour toutes les catégories.
        # ----------------------------------------------------

        if is_available(offer.get("price_ariary")):
            stats["price"] += 1
        else:
            stats["missing"]["price"].append(name)

        # ----------------------------------------------------
        # INTERNET : internet et mixte.
        # ----------------------------------------------------

        if category in ("internet", "mixte"):

            stats["expected"]["internet"] += 1

            if is_available(offer.get("internet_mb")):
                stats["internet"] += 1
            else:
                stats["missing"]["internet"].append(name)

        # ----------------------------------------------------
        # APPELS : appels et mixte.
        # Minutes OU crédit d'appel.
        # ----------------------------------------------------

        if category in ("appels", "mixte"):

            stats["expected"]["calls"] += 1

            minutes_available = is_available(
                offer.get("calls_minutes")
            )

            credit_available = is_available(
                offer.get("call_credit_ariary")
            )

            if minutes_available or credit_available:
                stats["calls"] += 1
            else:
                stats["missing"]["calls"].append(name)

        # Statistiques détaillées sur les appels.
        if is_available(offer.get("calls_minutes")):
            stats["calls_minutes"] += 1

        if is_available(offer.get("call_credit_ariary")):
            stats["call_credit"] += 1

        # ----------------------------------------------------
        # SMS : sms et mixte.
        # Accepte également le champ unspecified.
        # ----------------------------------------------------

        if category in ("sms", "mixte"):

            stats["expected"]["sms"] += 1

            if has_sms(offer.get("sms")):
                stats["sms"] += 1
            else:
                stats["missing"]["sms"].append(name)

        # ----------------------------------------------------
        # VALIDITÉ : information complémentaire.
        # ----------------------------------------------------

        validity = offer.get("validity")

        if (
            isinstance(validity, dict)
            and is_available(validity.get("value"))
            and isinstance(validity.get("unit"), str)
            and bool(validity.get("unit").strip())
        ):
            stats["validity"] += 1

        # ----------------------------------------------------
        # CODE D'ACTIVATION : information complémentaire.
        # ----------------------------------------------------

        if offer.get("activation_code"):
            stats["activation_code"] += 1

        # ----------------------------------------------------
        # DOUBLONS POTENTIELS.
        # ----------------------------------------------------

        duplicate_key = (
            operator,
            category,
            name.strip().lower() if isinstance(name, str) else name,
            offer.get("price_ariary"),
        )

        if duplicate_key in seen:
            stats["duplicates"].append(
                f"{name} (offres {seen[duplicate_key]} et {index})"
            )
        else:
            seen[duplicate_key] = index

    return stats


# ============================================================
# AFFICHAGE DES RÉSULTATS
# ============================================================

def display_operator_report(operator, stats):

    total = stats["total"]

    print(f"\n{'=' * 60}")
    print(f"AUDIT : {operator}")
    print(f"{'=' * 60}")

    print(f"Nombre total d'offres : {total}")

    print("\nRépartition par catégorie :")

    for category, count in sorted(stats["categories"].items()):
        print(
            f"- {category} : {count} "
            f"({percentage(count, total)} %)"
        )

    # Couverture des caractéristiques attendues.
    print("\nCouverture des caractéristiques attendues :")

    metrics = [
        ("Prix", "price", total),
        (
            "Volume Internet",
            "internet",
            stats["expected"]["internet"],
        ),
        (
            "Appels (minutes ou crédit)",
            "calls",
            stats["expected"]["calls"],
        ),
        (
            "SMS",
            "sms",
            stats["expected"]["sms"],
        ),
    ]

    for label, key, denominator in metrics:

        count = stats[key]

        print(
            f"- {label} : {count}/{denominator} "
            f"({percentage(count, denominator)} %)"
        )

    # Informations complémentaires.
    print("\nInformations complémentaires :")

    print(
        f"- Minutes d'appel : {stats['calls_minutes']}/{total} "
        f"({percentage(stats['calls_minutes'], total)} %)"
    )

    print(
        f"- Crédit d'appel : {stats['call_credit']}/{total} "
        f"({percentage(stats['call_credit'], total)} %)"
    )

    print(
        f"- Validité : {stats['validity']}/{total} "
        f"({percentage(stats['validity'], total)} %)"
    )

    print(
        f"- Code d'activation : {stats['activation_code']}/{total} "
        f"({percentage(stats['activation_code'], total)} %)"
    )

    # Doublons.
    if stats["duplicates"]:
        print("\nDoublons potentiels :")

        for duplicate in stats["duplicates"]:
            print(f"- {duplicate}")
    else:
        print("\nAucun doublon potentiel détecté.")

    # Caractéristiques attendues mais absentes.
    print("\nCaractéristiques attendues manquantes :")

    for metric, names in stats["missing"].items():

        if names:
            print(f"- {metric} : {', '.join(names)}")
        else:
            print(f"- {metric} : aucune")


# ============================================================
# AUDIT GLOBAL
# ============================================================

def main():

    print("\n========== AUDIT GLOBAL DES DONNÉES ==========")

    all_stats = {}
    global_total = 0
    failed_operators = []

    for operator, file_path in OPERATOR_FILES.items():

        offers = load_offers(operator, file_path)

        if offers is None:
            failed_operators.append(operator)
            continue

        stats = analyze_operator(operator, offers)

        all_stats[operator] = stats
        global_total += stats["total"]

        display_operator_report(operator, stats)

    # --------------------------------------------------------
    # SYNTHÈSE GLOBALE
    # --------------------------------------------------------

    print("\n" + "=" * 60)
    print("SYNTHÈSE GLOBALE")
    print("=" * 60)

    print(f"Nombre total d'offres analysées : {global_total}")

    print("\nRépartition par opérateur :")

    for operator, stats in all_stats.items():

        print(
            f"- {operator} : {stats['total']} offres "
            f"({percentage(stats['total'], global_total)} %)"
        )

    # Couverture globale selon les caractéristiques attendues.
    print("\nCouverture globale des caractéristiques attendues :")

    global_metrics = [
        ("Prix", "price", "price"),
        ("Internet", "internet", "internet"),
        ("Appels", "calls", "calls"),
        ("SMS", "sms", "sms"),
    ]

    for label, key, expected_key in global_metrics:

        count = sum(
            stats[key] for stats in all_stats.values()
        )

        expected = sum(
            stats["expected"][expected_key]
            for stats in all_stats.values()
        )

        print(
            f"- {label} : {count}/{expected} "
            f"({percentage(count, expected)} %)"
        )

    print("\nOpérateurs non analysés :")

    if failed_operators:
        for operator in failed_operators:
            print(f"- {operator}")
    else:
        print("Aucun")

    print("\n========== FIN DE L'AUDIT ==========")


if __name__ == "__main__":
    main()
