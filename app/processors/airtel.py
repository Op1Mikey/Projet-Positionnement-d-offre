
import json
import re
import unicodedata

from pathlib import Path
from datetime import datetime, timezone
from bs4 import BeautifulSoup

from app.scrapers.base import CollectionResult

# ==========================================================
# CONFIGURATION
# ==========================================================

RAW_DIR = Path("data/raw/airtel")
PROCESSED_DIR = Path("data/processed/airtel")

OUTPUT_FILE = PROCESSED_DIR / "airtel_offers.json"

def save_processing_status(processing):
    """Enregistre le statut du traitement des offres Airtel."""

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

OPERATOR = "AIRTEL"
COUNTRY = "Madagascar"

SOURCE_URL = "https://airtel.mg/forfaits-appels"


# ==========================================================
# OUTILS DE TRAITEMENT
# ==========================================================

def normalize_text(value):
    """Normalise un texte pour faciliter la comparaison."""

    value = unicodedata.normalize("NFKD", value)
    value = "".join(
        char for char in value
        if not unicodedata.combining(char)
    )

    return re.sub(r"\s+", " ", value.lower()).strip()


def parse_number(value):
    """Convertit une valeur numérique en entier."""

    if not value:
        return None

    value = value.strip().replace(" ", "")

    if value.lower() in ("na", "n/a", "-", ""):
        return None

    match = re.search(r"\d+", value)

    return int(match.group()) if match else None


def parse_validity(value):
    """Convertit une durée en valeur et unité normalisées."""

    if not value:
        return {
            "value": None,
            "unit": None
        }

    value = normalize_text(value)

    match = re.search(r"(\d+)\s*(h|heure|heures|jour|jours)", value)

    if not match:
        return {
            "value": None,
            "unit": None
        }

    number = int(match.group(1))
    unit = match.group(2)

    if unit.startswith("h"):
        return {
            "value": number,
            "unit": "hours"
        }

    return {
        "value": number,
        "unit": "days"
    }


def find_column(headers, keywords):
    """Recherche une colonne à partir de mots-clés."""

    for index, header in enumerate(headers):
        if all(keyword in header for keyword in keywords):
            return index

    return None


def get_cell(row, index):
    """Récupère une cellule sans provoquer d'erreur."""

    if index is None or index >= len(row):
        return None

    value = row[index].get_text(" ", strip=True)

    return value if value else None


def extract_price(name):
    """Récupère le montant indiqué à la fin du nom du forfait."""

    match = re.search(r"(\d+)\s*$", name)

    return int(match.group(1)) if match else None


def extract_benefits(table, international_index):
    """Conserve les informations internationales supplémentaires."""

    benefits = []

    for row in table.find_all("tr"):
        cells = row.find_all(["td", "th"])

        if international_index is not None:
            value = get_cell(cells, international_index)

            if value and parse_number(value):
                benefits.append(
                    f"Appels internationaux : {value} minutes"
                )

    return benefits


# ==========================================================
# EXTRACTION DES OFFRES
# ==========================================================

def process_table(table):
    """Transforme un tableau HTML en offres normalisées."""

    rows = table.find_all("tr")

    if not rows:
        return []

    header_cells = rows[0].find_all(["th", "td"])

    headers = [
        normalize_text(cell.get_text(" ", strip=True))
        for cell in header_cells
    ]

    # Identification des colonnes
    name_col = find_column(headers, ["forfait"])

    price_col = find_column(headers, ["tarif"])

    activation_col = find_column(headers, ["code"])

    airtel_money_col = find_column(
        headers,
        ["code", "airtel money"]
    )

    balance_col = find_column(headers, ["solde"])

    validity_col = find_column(headers, ["validite"])

    internet_col = find_column(
        headers,
        ["internet"]
    )

    if internet_col is None:
        internet_col = find_column(headers, ["mo inclus"])

    call_minutes_col = find_column(
        headers,
        ["appel tout operateur", "mn"]
    )

    call_credit_col = find_column(
        headers,
        ["appel tout operateur", "ar"]
    )

    sms_same_col = find_column(
        headers,
        ["sms airtel"]
    )

    if sms_same_col is None:
        sms_same_col = find_column(
            headers,
            ["sms offerts"]
        )

    sms_other_col = find_column(
        headers,
        ["sms vers autres"]
    )

    sms_all_col = find_column(
        headers,
        ["sms tout operateur"]
    )

    if sms_all_col is None:
        sms_all_col = find_column(
            headers,
            ["sms vers tous"]
        )

    international_col = find_column(
        headers,
        ["international"]
    )

    offers = []

    # Les autres lignes contiennent les offres
    for row in rows[1:]:

        cells = row.find_all(["td", "th"])

        name = get_cell(cells, name_col)

        if not name:
            continue

        # Prix
        price_raw = get_cell(cells, price_col)

        price = (
            parse_number(price_raw)
            if price_raw
            else extract_price(name)
        )

        # Appels
        calls_minutes = parse_number(
            get_cell(cells, call_minutes_col)
        )

        call_credit = parse_number(
            get_cell(cells, call_credit_col)
        )

        # Internet
        internet_mb = parse_number(
            get_cell(cells, internet_col)
        )

        # SMS
        sms_same = parse_number(
            get_cell(cells, sms_same_col)
        )

        sms_other = parse_number(
            get_cell(cells, sms_other_col)
        )

        sms_all = parse_number(
            get_cell(cells, sms_all_col)
        )

        # Validité
        validity = parse_validity(
            get_cell(cells, validity_col)
        )

        # Catégorie
        if (
            sms_same_col is not None
            or sms_other_col is not None
            or sms_all_col is not None
        ) and calls_minutes is None and call_credit is None and internet_mb is None:

            category = "sms"
            subcategory = "Forfait SMS"

        else:
            category = "mixte"
            subcategory = "Forfait appels, SMS et Internet"

        # Informations supplémentaires
        benefits = []

        if call_credit is not None:
            benefits.append(
                f"Crédit d'appel : {call_credit} Ar"
            )

        international_minutes = parse_number(
            get_cell(cells, international_col)
        )

        if international_minutes is not None:
            benefits.append(
                f"Appels internationaux : {international_minutes} minutes"
            )

        # Codes
        activation_code = get_cell(
            cells,
            activation_col
        )

        activation_code_airtel_money = get_cell(
            cells,
            airtel_money_col
        )

        balance_code = get_cell(
            cells,
            balance_col
        )

        offer = {
            "operator": OPERATOR,
            "category": category,
            "subcategory": subcategory,
            "name": name,

            "price_ariary": price,
            "price_raw": f"{price} Ar" if price is not None else None,

            "internet_mb": internet_mb,
            "calls_minutes": calls_minutes,
            "call_credit_ariary": call_credit,

            "sms": {
                "same_network": sms_same,
                "other_networks": sms_other,
                "all_networks": sms_all,
                "unspecified": None
            },

            "validity": validity,

            "activation_code": activation_code,
            "activation_code_airtel_money": activation_code_airtel_money,
            "balance_code": balance_code,

            "benefits": benefits,

            "source_url": SOURCE_URL,
            "detail_url": None
        }

        offers.append(offer)

    return offers


# ==========================================================
# FONCTION PRINCIPALE
# ==========================================================

def process_airtel_offers():

    print("\n========== TRAITEMENT DES OFFRES AIRTEL ==========")

    try:

        # Vérifier le dossier brut
        if not RAW_DIR.exists():
            raise FileNotFoundError(
                f"Dossier introuvable : {RAW_DIR}"
            )

                # Chercher les fichiers JSON disponibles
        json_files = list(RAW_DIR.glob("*.json"))

        if not json_files:
            raise FileNotFoundError(
                "Aucun fichier JSON trouvé dans data/raw/airtel/"
            )

        # Trier les fichiers du plus récent au plus ancien
        json_files.sort(
            key=lambda file: file.stat().st_mtime,
            reverse=True
        )

        input_file = None
        raw_data = None
        soup = None

        # Rechercher le fichier le plus récent contenant des tableaux HTML
        for file_path in json_files:

            try:
                with file_path.open("r", encoding="utf-8") as file:
                    candidate_data = json.load(file)

                html = candidate_data.get("packageHtml")

                if not html:
                    continue

                candidate_soup = BeautifulSoup(html, "lxml")

                if candidate_soup.find_all("table"):
                    input_file = file_path
                    raw_data = candidate_data
                    soup = candidate_soup
                    break

            except (json.JSONDecodeError, OSError, AttributeError):
                continue

        if input_file is None:
            raise ValueError(
                "Aucun fichier JSON valide contenant des tableaux HTML n'a été trouvé."
            )

        print("Fichier source sélectionné :", input_file)

        # Récupérer les tableaux HTML du fichier sélectionné
        tables = soup.find_all("table")

        print("Nombre de tableaux détectés :", len(tables))

        if not tables:
            raise ValueError(
                "Aucun tableau HTML détecté dans le fichier source."
            )

        # Traiter tous les tableaux
        all_offers = []

        for index, table in enumerate(tables, start=1):

            offers = process_table(table)

            print(
                f"Tableau {index} : {len(offers)} offre(s)"
            )

            all_offers.extend(offers)

        if not all_offers:
            raise ValueError(
                "Aucune offre n'a été extraite."
            )

        # Préparer le résultat final
        categories = sorted({
            offer["category"]
            for offer in all_offers
        })

        processed_data = {
            "operator": OPERATOR,
            "country": COUNTRY,
            "collected_at": datetime.now(
                timezone.utc
            ).isoformat(),
            "total_offers": len(all_offers),
            "categories": categories,
            "offers": all_offers
        }

        # Créer le dossier de destination
        PROCESSED_DIR.mkdir(
            parents=True,
            exist_ok=True
        )

        # Enregistrer le JSON traité
        with OUTPUT_FILE.open("w", encoding="utf-8") as file:

            json.dump(
                processed_data,
                file,
                ensure_ascii=False,
                indent=4
            )

        # Bilan
        print("\n========== BILAN DU TRAITEMENT ==========")

        print("Opérateur :", OPERATOR)
        print("Nombre total d'offres :", len(all_offers))
        print("Catégories :", categories)

        print("\nRépartition des offres :")

        for category in categories:
            count = sum(
                1 for offer in all_offers
                if offer["category"] == category
            )

            print(f"- {category} : {count}")

        print("\nFichier enregistré :")
        print(OUTPUT_FILE)

        if len(all_offers) != 17:
            print(
                "\nATTENTION : 17 offres étaient attendues. "
                "Vérifie le résultat avant de poursuivre."
            )
        else:
            print("\nLes 17 offres attendues ont été extraites.")

        processing = CollectionResult(
            operator=OPERATOR,
            source_name="Traitement des offres Airtel",
            status="success",
            offers_found=len(all_offers)
        )

        save_processing_status(processing)

        return processed_data

    except Exception as error:

        print(f"\nErreur lors du traitement Airtel : {error}")

        processing = CollectionResult(
            operator=OPERATOR,
            source_name="Traitement des offres Airtel",
            status="failed",
            offers_found=0,
            error_message=str(error)
        )

        save_processing_status(processing)

        return processing


# ==========================================================
# EXECUTION
# ==========================================================

if __name__ == "__main__": # pragma: no cover
    process_airtel_offers()
