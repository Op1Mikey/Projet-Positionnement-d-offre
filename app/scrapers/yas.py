
import json
import re
from pathlib import Path
from datetime import datetime, timezone

import requests
from bs4 import BeautifulSoup
from app.scrapers.base import CollectionResult


# ==================================================
# CONFIGURATION
# ==================================================

BASE_DIR = Path(__file__).resolve().parents[2]

RAW_DIR = BASE_DIR / "data" / "raw" / "yas"
PROCESSED_DIR = BASE_DIR / "data" / "processed" / "yas"
STATUS_FILE = PROCESSED_DIR / "collection_status.json"

PAGES = {
    "internet": "https://www.yas.mg/particulier/forfaits-mobiles/internet/",
    "mixte": "https://www.yas.mg/particulier/forfaits-mobiles/forfait-mixte/",
}

CARD_SELECTOR = ".plan-card-top-wrapper .card"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "fr-FR,fr;q=0.9,en;q=0.8",
}


# ==================================================
# OUTILS
# ==================================================

def clean_text(element):
    if not element:
        return None

    text = element.get_text(" ", strip=True)
    return re.sub(r"\s+", " ", text).strip() or None


def extract_price(price_text):
    if not price_text:
        return None

    digits = re.sub(r"[^\d]", "", price_text)
    return int(digits) if digits else None


def extract_activation_code(benefits):
    pattern = r"(?:#|\*)\d+(?:\*\d+)*(?:#)"

    for benefit in benefits:
        match = re.search(pattern, benefit)

        if match:
            return match.group(0)

    return None


# ==================================================
# SCRAPING
# ==================================================

def scrape_page(category, url):
    print(f"\n========== YAS : {category.upper()} ==========")
    print(f"URL : {url}")

    response = requests.get(
        url,
        headers=HEADERS,
        timeout=30
    )
    response.raise_for_status()
    response.encoding = response.apparent_encoding

    html = response.text

    RAW_DIR.mkdir(parents=True, exist_ok=True)

    html_file = RAW_DIR / f"{category}.html"
    html_file.write_text(html, encoding="utf-8")

    soup = BeautifulSoup(html, "lxml")
    cards = soup.select(CARD_SELECTOR)

    print(f"Cartes trouvées : {len(cards)}")

    if not cards:
        raise RuntimeError(
            f"Aucune offre trouvée pour {category}. "
            "La structure HTML du site a peut-être changé."
        )

    offers = []

    for card in cards:
        name = clean_text(card.select_one(".card-header h3"))

        subcategory = clean_text(
            card.select_one(".card-header .sub-title")
        )

        price_raw = clean_text(card.select_one(".card-price"))
        price = extract_price(price_raw)

        benefits = [
            clean_text(item)
            for item in card.select(".card-footer li")
            if clean_text(item)
        ]

        detail_link = card.select_one("a.card-btn")
        detail_url = None

        if detail_link and detail_link.get("href"):
            detail_url = requests.compat.urljoin(
                url,
                detail_link["href"]
            )

        activation_code = extract_activation_code(benefits)

        offer = {
            "operator": "YAS",
            "category": category,
            "subcategory": subcategory,
            "name": name,
            "price_ariary": price,
            "price_raw": price_raw,
            "benefits": benefits,
            "activation_code": activation_code,
            "detail_url": detail_url,
            "source_url": url,
        }

        offers.append(offer)

    raw_json_file = RAW_DIR / f"{category}.json"

    raw_json_file.write_text(
        json.dumps(offers, ensure_ascii=False, indent=4),
        encoding="utf-8"
    )

    print(f"Offres extraites : {len(offers)}")

    return offers


# ==================================================
# AFFICHAGE DES OFFRES
# ==================================================

def display_offers(category, offers):
    print(f"\n========== DÉTAIL DES OFFRES {category.upper()} ==========")

    for index, offer in enumerate(offers, start=1):
        print(f"\n--- OFFRE {index} ---")
        print(f"Nom              : {offer['name'] or 'Non renseigné'}")
        print(f"Sous-catégorie   : {offer['subcategory'] or 'Non renseignée'}")
        print(f"Prix              : {offer['price_ariary']} Ar"
              if offer["price_ariary"] is not None
              else "Prix              : Non renseigné")

        print("Avantages :")

        if offer["benefits"]:
            for benefit in offer["benefits"]:
                print(f"  - {benefit}")
        else:
            print("  - Aucun avantage renseigné")

        print(
            f"Code activation  : "
            f"{offer['activation_code'] or 'Non renseigné'}"
        )

        print(
            f"Lien détail       : "
            f"{offer['detail_url'] or 'Non disponible'}"
        )


# ==================================================
# PROGRAMME PRINCIPAL
# ==================================================

def main():
    all_offers = []
    collection_results = []

    for category, url in PAGES.items():
        try:
            offers = scrape_page(category, url)

            display_offers(category, offers)

            all_offers.extend(offers)

            collection_result = CollectionResult(
                operator="YAS",
                source_name=f"Site officiel YAS - {category}",
                status="success",
                offers_found=len(offers),
            )

            collection_result.validate()

        except Exception as error:
            print(f"\nÉchec de la collecte {category} : {error}")

            collection_result = CollectionResult(
                operator="YAS",
                source_name=f"Site officiel YAS - {category}",
                status="failed",
                error_message=str(error),
            )

            collection_result.validate()

        collection_results.append(collection_result)

        print(
            f"Statut {category} : "
            f"{collection_result.status}"
        )

    successful_count = sum(
        1 for result in collection_results
        if result.status == "success"
    )

    if successful_count == len(collection_results):
        global_status = "success"
    elif successful_count == 0:
        global_status = "failed"
    else:
        global_status = "partial"

    print("\n========== BILAN FINAL YAS ==========")
    print(f"Statut global     : {global_status}")
    print(f"Collectes réussies : {successful_count}")
    print(
        f"Collectes échouées : "
        f"{len(collection_results) - successful_count}"
    )

    status_data = {
        "operator": "YAS",
        "collected_at": datetime.now(timezone.utc).isoformat(),
        "status": global_status,
        "collections": [
            collection.to_dict()
            for collection in collection_results
        ]
    }

    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

    with open(STATUS_FILE, "w", encoding="utf-8") as file:
        json.dump(status_data, file, ensure_ascii=False, indent=4)

    print(f"Statuts de collecte enregistrés dans : {STATUS_FILE}")

    if global_status == "success":
        result = {
            "operator": "YAS",
            "country": "Madagascar",
            "collected_at": datetime.now(timezone.utc).isoformat(),
            "total_offers": len(all_offers),
            "categories": ["internet", "mixte"],
            "offers": all_offers,
        }

        PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

        output_file = PROCESSED_DIR / "yas_offers.json"

        output_file.write_text(
            json.dumps(result, ensure_ascii=False, indent=4),
            encoding="utf-8"
        )

        internet_count = sum(
            1 for offer in all_offers
            if offer["category"] == "internet"
        )

        mixed_count = sum(
            1 for offer in all_offers
            if offer["category"] == "mixte"
        )

        print(f"Forfaits Internet : {internet_count}")
        print(f"Forfaits mixtes   : {mixed_count}")
        print(f"Total             : {len(all_offers)}")
        print(f"Fichier final     : {output_file}")

    else:
        print(
            "\nFichier traité non modifié : "
            "la collecte est incomplète."
        )

    print("=====================================")

    return {
        "status": global_status,
        "collections": [
            collection.to_dict()
            for collection in collection_results
        ],
    }


if __name__ == "__main__": # pragma: no cover
    main()
