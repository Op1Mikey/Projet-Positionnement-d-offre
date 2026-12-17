import requests
import json

from pathlib import Path
from bs4 import BeautifulSoup
from datetime import datetime, timezone

from app.scrapers.base import CollectionResult

def save_collection_status(collection):
    collection.validate()

    status_file = Path("data/processed/airtel/collection_status.json")
    status_file.parent.mkdir(parents=True, exist_ok=True)

    status_file.write_text(
        json.dumps(collection.to_dict(), ensure_ascii=False, indent=4),
        encoding="utf-8"
    )

    print("\nStatut de collecte enregistré :")
    print(collection.to_dict())

    return collection

def scrape_airtel_call_offers():
    url = "https://airtel.mg/cms/webpage/activePackage"

    params = {
        "opco": "MG",
        "pageUrl": "/forfaits-appels"
    }

    headers = {
        "User-Agent": "Mozilla/5.0",
        "Accept": "application/json"
    }

    print("\n========== SCRAPING AIRTEL ==========")

    try:
        response = requests.get(
            url,
            params=params,
            headers=headers,
            timeout=30
        )

        print("Statut HTTP :", response.status_code)
        response.raise_for_status()

        result = response.json()

    except (requests.RequestException, ValueError) as error:
        collection = CollectionResult(
            operator="AIRTEL",
            source_name="Site officiel Airtel - Forfaits appels",
            status="failed",
            offers_found=0,
            error_message=str(error)
        )

        print("Collecte échouée :", collection.to_dict())
        return save_collection_status(collection)

    if not result.get("packageHtml"):
        collection = CollectionResult(
            operator="AIRTEL",
            source_name="Site officiel Airtel - Forfaits appels",
            status="failed",
            offers_found=0,
            error_message="Aucun contenu HTML retourné par l'API Airtel."
        )

        print("Collecte échouée :", collection.to_dict())
        return save_collection_status(collection)
    
    html = result["packageHtml"]

    # Sauvegarder les données brutes
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    output_dir = Path("data/raw/airtel")
    output_dir.mkdir(parents=True, exist_ok=True)

    json_path = output_dir / f"airtel_offers_{timestamp}.json"
    html_path = output_dir / f"airtel_offers_{timestamp}.html"

    json_path.write_text(
        json.dumps(result, ensure_ascii=False, indent=4),
        encoding="utf-8"
    )

    html_path.write_text(html, encoding="utf-8")

    # Extraire les tableaux
    soup = BeautifulSoup(html, "lxml")
    tables = soup.find_all("table")

    offers_found = 0
    invalid_tables = 0

    for table in tables:
        rows = table.find_all("tr")

        # Vérifier que le tableau contient des en-têtes
        if len(rows) < 2:
            invalid_tables += 1
            continue

        # Vérifier les lignes contenant les offres
        offer_rows = rows[1:]

        valid_rows = 0

        for row in offer_rows:
            cells = row.find_all(["th", "td"])

            values = [
                cell.get_text(" ", strip=True)
                for cell in cells
            ]

            # Une offre doit au minimum avoir un nom
            if len(values) >= 2 and values[0]:
                valid_rows += 1

        if valid_rows == 0:
            invalid_tables += 1

        offers_found += valid_rows

    print("Nombre de tableaux :", len(tables))
    print("Nombre de tableaux invalides :", invalid_tables)
    print("Nombre d'offres détectées :", offers_found)

    for index, table in enumerate(tables, start=1):
        print(f"\n========== TABLEAU {index} ==========")

        for row in table.find_all("tr"):
            cells = row.find_all(["th", "td"])
            values = [
                cell.get_text(" ", strip=True)
                for cell in cells
            ]

            if values:
                print(" | ".join(values))

    print("\nFichiers sauvegardés :")
    print(json_path)
    print(html_path)

    # Vérifier que le HTML contient des offres exploitables
    if not tables or offers_found == 0:
        collection = CollectionResult(
            operator="AIRTEL",
            source_name="Site officiel Airtel - Forfaits appels",
            status="failed",
            offers_found=0,
            error_message="Aucun tableau ou aucune offre exploitable dans le HTML Airtel."
        )

        print("Collecte échouée :", collection.to_dict())
        return save_collection_status(collection)
    
    collection = CollectionResult(
        operator="AIRTEL",
        source_name="Site officiel Airtel - Forfaits appels",
        status="success",
        offers_found=offers_found
    )

    return save_collection_status(collection)


if __name__ == "__main__":  # pragma: no cover
    scrape_airtel_call_offers()
