
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

from app.scrapers.base import CollectionResult

# ============================================================
# CONFIGURATION
# ============================================================

BASE_DIR = Path(__file__).resolve().parents[2]

RAW_DIR = BASE_DIR / "data" / "raw" / "orange"
PROCESSED_DIR = BASE_DIR / "data" / "processed" / "orange"

INPUT_FILES = {
    "akama_be_connect": RAW_DIR / "akama_be_connect.json",
    "sms": RAW_DIR / "sms.json",
    "mix_kompoze": RAW_DIR / "mix_kompoze.json",
    "allo": RAW_DIR / "allo.json",
}

OUTPUT_FILE = PROCESSED_DIR / "orange_offers.json"

def save_processing_status(processing):
    """Enregistre le statut du traitement des offres Orange."""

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

def load_source(file_path):
    """Charge un fichier JSON Orange."""

    if not file_path.exists():
        raise FileNotFoundError(
            f"Fichier source introuvable : {file_path}"
        )

    with open(file_path, "r", encoding="utf-8") as file:
        data = json.load(file)

    print(
        f"{file_path.name} : "
        f"{len(data) if isinstance(data, list) else 1} élément(s)"
    )

    return data


# ============================================================
# EXTRACTION DES DONNÉES
# ============================================================

def extract_price(variant):
    """Récupère le prix de la variante."""

    price_data = variant.get("price", {})

    if not isinstance(price_data, dict):
        return None

    applicable = price_data.get("applicable", {})

    if not isinstance(applicable, dict):
        return None

    price = applicable.get("price")

    if price is None:
        return None

    try:
        return float(price) if "." in str(price) else int(price)
    except (ValueError, TypeError):
        return None


def extract_price_raw(variant):
    """Récupère le prix formaté."""

    price_data = variant.get("price", {})

    if not isinstance(price_data, dict):
        return None

    applicable = price_data.get("applicable", {})

    if not isinstance(applicable, dict):
        return None

    return applicable.get("price_formatted")

def extract_internet_mb(variant_name):
    """Extrait un volume Internet présent dans le nom."""

    import re

    match = re.search(
        r"(\d+(?:[.,]\d+)?)\s*(Go|Mo)\b",
        variant_name,
        re.IGNORECASE
    )

    if not match:
        return None

    value = float(match.group(1).replace(",", "."))
    unit = match.group(2).lower()

    if unit == "go":
        value *= 1000

    return value


def extract_calls_minutes(text):
    import re

    if not text:
        return None

    if re.search(
        r"\b(?:international(?:e|es)?|internationaux)\b",
        text,
        re.IGNORECASE
    ):
        return None

    match = re.search(
        r"(\d+(?:[.,]\d+)?)\s*min(?:ute)?s?\b",
        text,
        re.IGNORECASE
    )

    if match:
        return float(match.group(1).replace(",", "."))

    return None


def extract_sms_count(text):
    import re

    match = re.search(
        r"(\d+)\s*SMS\b",
        text,
        re.IGNORECASE
    )

    if match:
        return int(match.group(1))

    return None


def extract_sms_from_text(text):
    """Extrait le nombre de SMS vers tous les réseaux."""

    import re

    match = re.search(
        r"(\d+)\s*SMS\s+vers\s+tous\s+les\s+op[ée]rateurs",
        text,
        re.IGNORECASE
    )

    if match:
        return int(match.group(1))

    return None

def get_category(source_name, variant_name):
    """Détermine la catégorie de l'offre."""

    name = variant_name.lower()

    if source_name == "sms":
        return "sms"

    if source_name == "akama_be_connect":
        return "internet"

    if source_name == "mix_kompoze":
        return "mixte"

    if source_name == "allo":
        return "appels"

    return "mixte"


# ============================================================
# NORMALISATION
# ============================================================

def normalize_variant(variant, source_name, product_info):
    """Convertit une variante Orange vers le schéma commun."""

    variant_name = variant.get("name")

    if not variant_name:
        variant_name = "Offre Orange sans nom"

    price = extract_price(variant)

    category = get_category(source_name, variant_name)

    # Informations originales conservées.
    original_features = variant.get("main_features", [])

    if not isinstance(original_features, list):
        original_features = []

    benefits = [
        str(feature)
        for feature in original_features
        if feature is not None
    ]

    product_name = product_info.get("name", "")

    # Conservation de la description du produit parent.
    if product_name and product_name not in benefits:
        benefits.append(product_name)

    internet_mb = extract_internet_mb(variant_name)
    calls_minutes = extract_calls_minutes(variant_name)

    #SMS dont la destination réseau est explicitement connue
    sms_all_networks = extract_sms_from_text(product_name)

    #SMS dont la destination réseau n'est pas précisée
    sms_unspecified = extract_sms_count(variant_name)

    if sms_unspecified is not None:
        sms_all_networks = None

    normalized = {
        "operator": "ORANGE",
        "category": category,
        "subcategory": source_name,
        "name": variant_name,

        "price_ariary": price,
        "price_raw": extract_price_raw(variant),

        # Caractéristiques non déduites si absentes.
        "internet_mb": internet_mb,
        "calls_minutes": calls_minutes,
        "call_credit_ariary": None,

        "sms": {
            "same_network": None,
            "other_networks": None,
            "all_networks": sms_all_networks,
            "unspecified": sms_unspecified
        },

        "validity": {
            "value": None,
            "unit": None
        },

        "activation_code": None,
        "activation_code_airtel_money": None,
        "balance_code": None,

        "benefits": benefits,

        "source_url": None,
        "detail_url": None,

        # Informations spécifiques à Orange.
        "orange_details": {
            "id": variant.get("id"),
            "sku": variant.get("sku"),
            "is_active": variant.get("is_active"),
            "in_stock": variant.get("in_stock"),
            "product_name": product_name
        }
    }

    return normalized




# ============================================================
# SAUVEGARDE
# ============================================================

def backup_existing_file():
    """Sauvegarde le fichier précédent avant remplacement."""

    if not OUTPUT_FILE.exists():
        return

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    backup_file = OUTPUT_FILE.with_name(
        f"orange_offers_backup_{timestamp}.json"
    )

    shutil.copy2(OUTPUT_FILE, backup_file)

    print(f"\nAncien fichier sauvegardé : {backup_file}")


# ============================================================
# TRAITEMENT PRINCIPAL
# ============================================================

def main():

    print("\n========== TRAITEMENT DES OFFRES ORANGE ==========\n")

    all_offers = []

    try:
        # Lecture des quatre fichiers.
        for source_name, file_path in INPUT_FILES.items():

            data = load_source(file_path)

            # Certains fichiers peuvent contenir une liste directe,
            # d'autres une structure avec une clé de variantes.
            if isinstance(data, list):
                variants = data
                product_info = {}

            elif isinstance(data, dict):
                product = data.get("data", {}).get("product", {})
                variants = product.get("variants", [])
                product_info = product.get("info", {})

            else:
                raise ValueError(
                    f"Format JSON non reconnu : {file_path.name}"
                )

            if not isinstance(variants, list):
                raise ValueError(
                    f"Les variantes de {file_path.name} "
                    "ne sont pas une liste."
                )

            print(f"Variantes détectées : {len(variants)}")

            for variant in variants:
                if not isinstance(variant, dict):
                    continue

                normalized = normalize_variant(
                    variant,
                    source_name,
                    product_info
                )

                all_offers.append(normalized)

        if not all_offers:
            raise ValueError(
                "Aucune offre Orange n'a été traitée."
            )

        # Répartition par catégorie.
        categories = sorted({
            offer["category"]
            for offer in all_offers
        })

        category_counts = {}

        for offer in all_offers:
            category = offer["category"]

            category_counts[category] = (
                category_counts.get(category, 0) + 1
            )

        # Structure finale.
        result = {
            "operator": "ORANGE",
            "country": "Madagascar",
            "collected_at": datetime.now(timezone.utc).isoformat(),
            "total_offers": len(all_offers),
            "categories": categories,
            "offers": all_offers
        }

        # Création du dossier de destination.
        PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

        # Sauvegarde de l'ancien résultat.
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

        print("Opérateur : ORANGE")
        print(f"Nombre total de variantes : {len(all_offers)}")
        print(f"Catégories : {categories}")

        print("\nRépartition des variantes :")

        for category, count in category_counts.items():
            print(f"- {category} : {count}")

        print("\nFichier enregistré :")
        print(OUTPUT_FILE)

        if len(all_offers) == 27:
            print("\nLes 27 variantes attendues ont été traitées.")
            status = "success"
        else:
            print(
                f"\nATTENTION : 27 variantes attendues, "
                f"{len(all_offers)} obtenues."
            )
            status = "partial"

        processing = CollectionResult(
            operator="ORANGE",
            source_name="Traitement des offres Orange",
            status=status,
            offers_found=len(all_offers)
        )

        return save_processing_status(processing)

    except Exception as error:

        print(f"\nErreur lors du traitement Orange : {error}")

        processing = CollectionResult(
            operator="ORANGE",
            source_name="Traitement des offres Orange",
            status="failed",
            offers_found=0,
            error_message=str(error)
        )

        return save_processing_status(processing)


if __name__ == "__main__": # pragma: no cover
    main()
