import json
from pathlib import Path
from datetime import datetime, timezone

import requests

from app.scrapers.base import CollectionResult

def save_collection_status(collection):
    """Enregistre le statut d'une collecte Orange."""

    collection.validate()

    status_dir = Path("data/processed/orange")
    status_dir.mkdir(parents=True, exist_ok=True)

    status_file = status_dir / "collection_status.json"

    status_file.write_text(
        json.dumps(
            collection.to_dict(),
            ensure_ascii=False,
            indent=4
        ),
        encoding="utf-8"
    )

    print("\nStatut de collecte enregistré :")
    print(collection.to_dict())

    return collection

# ==========================================
# CONFIGURATION ORANGE MADAGASCAR
# ==========================================

BASE_URL = (
    "https://www.orange.mg/"
    "madagascar_prodportal/clientapis/catalogs/fetchproduct.jsp"
)

SUID = "eafe1580-1eda-11f1-be54-42010a9e0102"
LANGUAGE = "fr"

ORANGE_PRODUCTS = {
    "akama_be_connect": {
        "name": "Akama et Be Connect",
        "id": "d4173a90-5226-11f1-ae63-42010a9e0102",
    },
    "sms": {
        "name": "SMS",
        "id": "c030c8cf-c7c9-11f1-b1ff-42010a9e0102",
    },
    "mix_kompoze": {
        "name": "Mix Kompoze",
        "id": "507fdf62-bd3e-11f1-818c-42010a9e0102",
    },
    "allo": {
        "name": "Allo",
        "id": "6bfecd3a-bd28-11f1-818c-42010a9e0102",
    },
}


# ==========================================
# CHEMINS DU PROJET
# ==========================================

PROJECT_ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = PROJECT_ROOT / "data" / "raw" / "orange"
RAW_DIR.mkdir(parents=True, exist_ok=True)


# ==========================================
# RÉCUPÉRATION DES DONNÉES
# ==========================================

def fetch_product(product_id):
    """Récupère les informations d'un produit Orange."""

    payload = {
        "id": product_id,
        "suid": SUID,
        "lang": LANGUAGE,
    }

    response = requests.post(
        BASE_URL,
        data=payload,
        timeout=30,
    )

    response.raise_for_status()

    result = response.json()

    if result.get("status") != 0:
        raise ValueError(
            f"Erreur API Orange : {result.get('status')}"
        )

    return result


# ==========================================
# ENREGISTREMENT JSON
# ==========================================

def save_raw_data(product_key, data):
    """Enregistre la réponse brute de l'API."""

    file_path = RAW_DIR / f"{product_key}.json"

    with open(file_path, "w", encoding="utf-8") as file:
        json.dump(
            data,
            file,
            ensure_ascii=False,
            indent=4,
        )

    return file_path


# ==========================================
# EXTRACTION DES VARIANTES
# ==========================================

def display_product(product_key, product_config):
    """Récupère et affiche les variantes d'un produit Orange."""

    print(
        f"\n========== RÉCUPÉRATION : "
        f"{product_config['name']} =========="
    )

    data = fetch_product(product_config["id"])

    product = data.get("data", {}).get("product", {})
    info = product.get("info", {})
    variants = product.get("variants", [])

    if not variants:
        print("Aucune variante trouvée.")

        return CollectionResult(
            operator="ORANGE",
            source_name=product_config["name"],
            status="failed",
            offers_found=0,
            error_message="Aucune variante trouvée dans la réponse de l'API Orange."
        )

    file_path = save_raw_data(product_key, data)

    print(f"Produit : {info.get('name', product_config['name'])}")
    print(f"Nombre de variantes : {len(variants)}")
    print(f"Fichier enregistré : {file_path}")

    print("\n--- PREMIÈRES VARIANTES ---")

    for variant in variants[:5]:
        name = variant.get("name", "Sans nom")

        price_data = (
            variant.get("price", {})
            .get("applicable", {})
        )

        price = price_data.get(
            "price_formatted",
            price_data.get("price", "Prix indisponible"),
        )

        print(f"- {name} : {price}")

    return CollectionResult(
        operator="ORANGE",
        source_name=product_config["name"],
        status="success",
        offers_found=len(variants)
    )

# ==========================================
# EXÉCUTION
# ==========================================


if __name__ == "__main__": # pragma: no cover
    print("\n========== SCRAPER ORANGE MADAGASCAR ==========")

    collection_results = []

    for product_key, product_config in ORANGE_PRODUCTS.items():
        try:
            result = display_product(product_key, product_config)
            collection_results.append(result)

        except requests.exceptions.RequestException as error:
            print(
                f"\nErreur réseau pour "
                f"{product_config['name']} : {error}"
            )

            collection_results.append(
                CollectionResult(
                    operator="ORANGE",
                    source_name=product_config["name"],
                    status="failed",
                    offers_found=0,
                    error_message=str(error)
                )
            )

        except (ValueError, KeyError) as error:
            print(
                f"\nErreur de données pour "
                f"{product_config['name']} : {error}"
            )

            collection_results.append(
                CollectionResult(
                    operator="ORANGE",
                    source_name=product_config["name"],
                    status="failed",
                    offers_found=0,
                    error_message=str(error)
                )
            )

        except Exception as error:
            print(
                f"\nErreur inattendue pour "
                f"{product_config['name']} : {error}"
            )

            collection_results.append(
                CollectionResult(
                    operator="ORANGE",
                    source_name=product_config["name"],
                    status="failed",
                    offers_found=0,
                    error_message=str(error)
                )
            )

    successful = sum(
        result.status == "success"
        for result in collection_results
    )

    failed = sum(
        result.status == "failed"
        for result in collection_results
    )

    total_offers = sum(
        result.offers_found
        for result in collection_results
    )

    if successful == len(ORANGE_PRODUCTS):
        global_status = "success"
        error_message = None

    elif successful > 0:
        global_status = "partial"
        error_message = (
            f"{failed} collecte(s) sur "
            f"{len(ORANGE_PRODUCTS)} ont échoué."
        )

    else:
        global_status = "failed"
        error_message = "Toutes les collectes Orange ont échoué."

    collection = CollectionResult(
        operator="ORANGE",
        source_name="Catalogue Orange Madagascar",
        status=global_status,
        offers_found=total_offers,
        error_message=error_message
    )

    save_collection_status(collection)

    print("\n========== FIN DU SCRAPING ORANGE ==========")
