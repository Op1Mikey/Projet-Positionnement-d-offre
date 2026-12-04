
import json
from pathlib import Path

import requests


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
    """Récupère et affiche les variantes d'un produit."""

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
        return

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


# ==========================================
# EXÉCUTION
# ==========================================


if __name__ == "__main__":
    print("\n========== SCRAPER ORANGE MADAGASCAR ==========")

    for product_key, product_config in ORANGE_PRODUCTS.items():
        try:
            display_product(product_key, product_config)

        except requests.exceptions.RequestException as error:
            print(f"\nErreur réseau pour {product_config['name']} : {error}")

        except (ValueError, KeyError) as error:
            print(f"\nErreur de données pour {product_config['name']} : {error}")

        except Exception as error:
            print(f"\nErreur inattendue pour {product_config['name']} : {error}")

    print("\n========== FIN DU SCRAPING ORANGE ==========")
