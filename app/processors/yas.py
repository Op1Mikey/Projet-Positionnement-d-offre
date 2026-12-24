
import json
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path

from app.scrapers.base import CollectionResult


# ============================================================
# CONFIGURATION
# ============================================================

BASE_DIR = Path(__file__).resolve().parents[2]

RAW_DIR = BASE_DIR / "data" / "raw" / "yas"
PROCESSED_DIR = BASE_DIR / "data" / "processed" / "yas"

INPUT_FILES = [
    RAW_DIR / "internet.json",
    RAW_DIR / "mixte.json",
]

OUTPUT_FILE = PROCESSED_DIR / "yas_offers.json"

def save_processing_status(processing):
    """Enregistre le statut du traitement des offres YAS."""

    processing.validate()

    status_file = PROCESSED_DIR / "processing_status.json"
    status_file.parent.mkdir(parents=True, exist_ok=True)

    status_file.write_text(
        json.dumps(
            processing.to_dict(),
            ensure_ascii=False,
            indent=4
        ),
        encoding="utf-8"
    )

    print("\nStatut du traitement enregistré :")
    print(processing.to_dict())

    return processing


# ============================================================
# LECTURE DES FICHIERS
# ============================================================

def load_offers(file_path):
    """Charge les offres depuis un fichier JSON."""

    if not file_path.exists():
        raise FileNotFoundError(
            f"Fichier source introuvable : {file_path}"
        )

    with open(file_path, "r", encoding="utf-8") as file:
        data = json.load(file)

    if not isinstance(data, list):
        raise ValueError(
            f"Le fichier {file_path.name} ne contient pas une liste."
        )

    print(f"{file_path.name} : {len(data)} offre(s) chargée(s)")

    return data


# ============================================================
# EXTRACTION DES DONNÉES
# ============================================================

def extract_internet_mb(benefits):
    """Extrait le volume Internet en Mo, si celui-ci est certain."""

    total_mb = 0
    found = False

    for benefit in benefits:
        text = benefit.lower()

        # Ne pas interpréter les avantages ambigus.
        if "et/ou" in text:
            continue

        matches = re.findall(
            r"(\d+(?:[.,]\d+)?)\s*(mo|go)\b",
            text
        )

        if not matches:
            continue

        for value, unit in matches:
            amount = float(value.replace(",", "."))

            if unit == "go":
                amount *= 1000

            total_mb += amount
            found = True

    if not found:
        return None

    return total_mb



def extract_sms(benefits):
    """Extrait les SMS en distinguant les réseaux."""

    sms = {
        "same_network": None,
        "other_networks": None,
        "all_networks": None,
        "unspecified": None
    }

    for benefit in benefits:
        text = benefit.lower()

        # Les formulations ambiguës ne sont pas interprétées.
        if "et/ou" in text:
            continue

        match = re.search(r"(\d+)\s*sms\b", text)

        if not match:
            continue

        quantity = int(match.group(1))

        if "vers mon réseau" in text or "vers mon reseau" in text:
            sms["same_network"] = quantity

        elif "vers les autres réseaux" in text:
            sms["other_networks"] = quantity

        elif "vers tous les réseaux" in text:
            sms["all_networks"] = quantity

        else:
            # La destination n'est pas précisée.
            sms["unspecified"] = quantity

    return sms



def extract_call_credit(benefits):
    """Extrait le crédit d'appels en Ariary."""

    for benefit in benefits:
        text = benefit.lower()

        # Accepte les espaces classiques et les espaces insécables
        match = re.search(
            r"(\d[\d\s\u00a0\u202f]*)\s*ar\s+de\s+crédits?\s+d'appels?",
            text,
            re.IGNORECASE
        )

        if match:
            amount = re.sub(r"\s+", "", match.group(1))
            return int(amount)
        
    return None




def extract_calls_minutes(benefits):
    for benefit in benefits:
        text = benefit.lower()

        if "international" in text or "internationaux" in text:
            continue

        match = re.search(
            r"(\d+)\s*(?:minutes|min)\s*(?:d'appels|d'appel|d'appel)?",
            text
        )

        if match:
            return int(match.group(1))

    return None


def extract_validity(benefits):
    """Extrait la durée de validité."""

    for benefit in benefits:
        text = benefit.lower().strip()

        match = re.search(
            r"valide\s+(\d+)\s*(h|heures?|j|jours?)\b",
            text
        )

        if not match:
            continue

        value = int(match.group(1))
        unit = match.group(2)

        if unit.startswith("h"):
            return {
                "value": value,
                "unit": "hours"
            }

        return {
            "value": value,
            "unit": "days"
        }

    return {
        "value": None,
        "unit": None
    }


# ============================================================
# NORMALISATION DES OFFRES
# ============================================================

def normalize_category(offer):
    """Corrige la catégorie lorsque le contenu le permet."""

    name = offer.get("name", "").lower()
    benefits = offer.get("benefits", [])

    # Offre SMS uniquement.
    if "sms" in name and not any(
        re.search(r"\b(?:mo|go)\b", benefit.lower())
        or "crédit d'appels" in benefit.lower()
        for benefit in benefits
    ):
        return "sms"

    # Offre contenant uniquement des minutes internationales.
    if name == "international":
        return "appels"

    return offer.get("category", "mixte")


def normalize_offer(offer):
    """Transforme une offre YAS vers le schéma commun."""

    benefits = offer.get("benefits", [])

    if not isinstance(benefits, list):
        benefits = []

    category = normalize_category(offer)

    normalized = {
        "operator": "YAS",
        "category": category,
        "subcategory": offer.get("subcategory"),
        "name": offer.get("name"),
        "price_ariary": offer.get("price_ariary"),
        "price_raw": offer.get("price_raw"),

        "internet_mb": extract_internet_mb(benefits),
        "calls_minutes": extract_calls_minutes(benefits),
        "call_credit_ariary": extract_call_credit(benefits),

        "sms": extract_sms(benefits),
        "validity": extract_validity(benefits),

        "activation_code": offer.get("activation_code"),
        "activation_code_airtel_money": None,
        "balance_code": None,

        # Conservation des descriptions originales.
        "benefits": benefits,

        "source_url": offer.get("source_url"),
        "detail_url": offer.get("detail_url")
    }

    return normalized


# ============================================================
# SAUVEGARDE DU FICHIER PRÉCÉDENT
# ============================================================

def backup_existing_file():
    """Sauvegarde l'ancien fichier avant son remplacement."""

    if not OUTPUT_FILE.exists():
        return

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    backup_file = OUTPUT_FILE.with_name(
        f"yas_offers_backup_{timestamp}.json"
    )

    shutil.copy2(OUTPUT_FILE, backup_file)

    print(f"\nAncien fichier sauvegardé : {backup_file}")


# ============================================================
# TRAITEMENT PRINCIPAL
# ============================================================

def main():

    print("\n========== TRAITEMENT DES OFFRES YAS ==========\n")

    try:
        all_offers = []

        # Chargement des deux sources.
        for file_path in INPUT_FILES:
            offers = load_offers(file_path)
            all_offers.extend(offers)

        print(f"\nNombre total d'offres chargées : {len(all_offers)}")

        if not all_offers:
            raise ValueError(
                "Aucune offre trouvée dans les fichiers sources YAS."
            )

        # Normalisation.
        processed_offers = normalize_offers(all_offers)

        # Vérification des résultats.
        if not processed_offers:
            raise ValueError(
                "Aucune offre exploitable après normalisation."
            )

        # Répartition par catégorie.
        categories = sorted({
            offer["category"]
            for offer in processed_offers
        })

        category_counts = {}

        for offer in processed_offers:
            category = offer["category"]

            category_counts[category] = (
                category_counts.get(category, 0) + 1
            )

        # Structure finale.
        result = {
            "operator": "YAS",
            "country": "Madagascar",
            "collected_at": datetime.now(timezone.utc).isoformat(),
            "total_offers": len(processed_offers),
            "categories": categories,
            "offers": processed_offers
        }

        # Création du dossier de destination.
        PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

        # Sauvegarde de l'ancien fichier.
        backup_existing_file()

        # Enregistrement du résultat.
        with open(OUTPUT_FILE, "w", encoding="utf-8") as file:
            json.dump(
                result,
                file,
                ensure_ascii=False,
                indent=4
            )

        # Bilan.
        print("\n========== BILAN DU TRAITEMENT ==========")

        print("Opérateur : YAS")
        print(f"Nombre total d'offres : {len(processed_offers)}")
        print(f"Catégories : {categories}")

        print("\nRépartition des offres :")

        for category, count in category_counts.items():
            print(f"- {category} : {count}")

        print("\nFichier enregistré :")
        print(OUTPUT_FILE)

        if len(processed_offers) == 27:
            print("\nLes 27 offres attendues ont été traitées.")
        else:
            print(
                f"\nATTENTION : 27 offres attendues, "
                f"{len(processed_offers)} obtenues."
            )

        processing = CollectionResult(
            operator="YAS",
            source_name="Traitement des offres YAS",
            status="success",
            offers_found=len(processed_offers)
        )

        save_processing_status(processing)

    except Exception as error:

        print(f"\nErreur lors du traitement YAS : {error}")

        processing = CollectionResult(
            operator="YAS",
            source_name="Traitement des offres YAS",
            status="failed",
            offers_found=0,
            error_message=str(error)
        )

        save_processing_status(processing)

        return processing

    return processing

def normalize_offers(offers):
    """Normalise une liste d'offres YAS."""

    return [
        normalize_offer(offer)
        for offer in offers
    ]

if __name__ == "__main__": # pragma: no cover
    main()
