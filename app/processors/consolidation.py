
import json
from pathlib import Path
from datetime import datetime, timezone
from collections import Counter
import math


# Racine du projet
BASE_DIR = Path(__file__).resolve().parents[2]

# Fichiers sources
SOURCE_FILES = {
    "AIRTEL": BASE_DIR / "data/processed/airtel/airtel_offers.json",
    "YAS": BASE_DIR / "data/processed/yas/yas_offers.json",
    "ORANGE": BASE_DIR / "data/processed/orange/orange_offers.json",
}

# Fichier consolidé
OUTPUT_FILE = BASE_DIR / "data/processed/all_offers.json"

# Fichiers de statut des traitements
STATUS_FILES = {
    "AIRTEL": BASE_DIR / "data/processed/airtel/processing_status.json",
    "YAS": BASE_DIR / "data/processed/yas/processing_status.json",
    "ORANGE": BASE_DIR / "data/processed/orange/processing_status.json",
}

def validate_processing_statuses():
    """Vérifie que les trois traitements sont réussis."""

    for operator, file_path in STATUS_FILES.items():

        if not file_path.exists():
            raise FileNotFoundError(
                f"Fichier de statut introuvable pour {operator} : {file_path}"
            )

        with file_path.open("r", encoding="utf-8") as file:
            status_data = json.load(file)

        if not isinstance(status_data, dict):
            raise ValueError(
                f"Statut invalide pour {operator}."
            )

        if status_data.get("operator") != operator:
            raise ValueError(
                f"Opérateur incorrect dans le statut de {operator}."
            )

        if status_data.get("status") != "success":
            raise ValueError(
                f"Le traitement de {operator} n'est pas réussi : "
                f"{status_data.get('status')}"
            )

        print(
            f"{operator} : statut success "
            f"({status_data.get('offers_found')} offres)"
        )

def load_offers(operator, file_path):
    """Charge les offres normalisées d'un opérateur."""

    if not file_path.exists():
        raise FileNotFoundError(
            f"Fichier introuvable pour {operator} : {file_path}"
        )

    with file_path.open("r", encoding="utf-8") as file:
        data = json.load(file)

    if not isinstance(data, dict):
        raise ValueError(
            f"Structure JSON invalide pour {operator} : "
            "un objet JSON était attendu."
        )

    offers = data.get("offers")

    if not isinstance(offers, list):
        raise ValueError(
            f"Le fichier {operator} ne contient pas "
            "de liste 'offers' valide."
        )

    for index, offer in enumerate(offers, start=1):
        if not isinstance(offer, dict):
            raise ValueError(
                f"Offre invalide dans {operator}, position {index}."
            )

        if offer.get("operator", "").upper() != operator:
            raise ValueError(
                f"Opérateur incorrect dans {operator}, "
                f"offre {index} : {offer.get('operator')}"
            )

    print(f"{operator} : {len(offers)} offre(s) chargée(s)")

    return offers


def calculate_metrics(offer):
    """Calcule les indicateurs dérivés d'une offre."""

    price = offer.get("price_ariary")
    internet_mb = offer.get("internet_mb")
    calls_minutes = offer.get("calls_minutes")

    def is_valid_number(value):
        if not isinstance(value, (int, float)):
            return False

        if isinstance(value, bool):
            return False

        try:
            return math.isfinite(value) and value >= 0
        except OverflowError:
            return False

    metrics = {
        "price_per_mb_ariary": None,
        "price_per_go_ariary": None,
        "price_per_minute_ariary": None,
        "sms_count_known": None,
        "price_per_sms_known_ariary": None,
    }

    if not is_valid_number(price):
        return metrics

    # Prix par Mo et Go
    if is_valid_number(internet_mb) and internet_mb > 0:
        metrics["price_per_mb_ariary"] = round(
            price / internet_mb, 4
        )
        metrics["price_per_go_ariary"] = round(
            price / (internet_mb / 1000), 2
        )

    # Prix par minute
    if is_valid_number(calls_minutes) and calls_minutes > 0:
        metrics["price_per_minute_ariary"] = round(
            price / calls_minutes, 4
        )

    # Nombre de SMS explicitement renseignés
    sms = offer.get("sms") or {}

    if isinstance(sms, dict):
        all_networks = sms.get("all_networks")

        if is_valid_number(all_networks) and all_networks > 0:
            known_sms = [all_networks]
        else:
            known_sms = [
                sms[field]
                for field in ["same_network", "other_networks"]
                if is_valid_number(sms.get(field))
            ]
    else:
        known_sms = []

    if known_sms:
        sms_count = sum(known_sms)
        metrics["sms_count_known"] = sms_count

        if sms_count > 0:
            metrics["price_per_sms_known_ariary"] = round(
                price / sms_count, 4
            )

    return metrics


def consolidate_offers():
    """Regroupe les offres des trois opérateurs."""

    print("\n========== CONSOLIDATION DES OFFRES ==========\n")

    all_offers = []

    # Vérifier les statuts avant de consolider les offres
    validate_processing_statuses()

    # Chargement des fichiers individuels
    for operator, file_path in SOURCE_FILES.items():
        offers = load_offers(operator, file_path)
        all_offers.extend(offers)

    # Calcul des indicateurs pour chaque offre
    for offer in all_offers:
        offer["calculated_metrics"] = calculate_metrics(offer)

    # Statistiques
    operator_counts = Counter(
        offer["operator"] for offer in all_offers
    )

    category_counts = Counter(
        offer.get("category", "non définie")
        for offer in all_offers
    )

    # Structure du fichier consolidé
    consolidated_data = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "total_offers": len(all_offers),
        "operators": dict(operator_counts),
        "categories": dict(category_counts),
        "offers": all_offers,
    }

    # Création du dossier de destination
    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)

    # Enregistrement
    with OUTPUT_FILE.open("w", encoding="utf-8") as file:
        json.dump(
            consolidated_data,
            file,
            ensure_ascii=False,
            indent=4
        )

    # Bilan
    print("\n========== BILAN DE LA CONSOLIDATION ==========")

    print(f"Nombre total d'offres : {len(all_offers)}")

    print("\nRépartition par opérateur :")
    for operator, count in operator_counts.items():
        print(f"- {operator} : {count}")

    print("\nRépartition par catégorie :")
    for category, count in category_counts.items():
        print(f"- {category} : {count}")

    print(f"\nFichier enregistré :\n{OUTPUT_FILE}")

    print("\n========== CONSOLIDATION TERMINÉE ==========")


if __name__ == "__main__": # pragma: no cover
    consolidate_offers()
