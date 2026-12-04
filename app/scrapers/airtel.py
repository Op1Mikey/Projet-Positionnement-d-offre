
import requests
import json
from pathlib import Path
from bs4 import BeautifulSoup
from datetime import datetime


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

    response = requests.get(
        url,
        params=params,
        headers=headers,
        timeout=30
    )

    print("Statut HTTP :", response.status_code)
    response.raise_for_status()

    result = response.json()

    if not result.get("packageHtml"):
        print("Aucun contenu trouvé.")
        return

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

    print("Nombre de tableaux :", len(tables))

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


if __name__ == "__main__":
    scrape_airtel_call_offers()
