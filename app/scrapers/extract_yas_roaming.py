import json
from pathlib import Path

from bs4 import BeautifulSoup


# Chemins du projet
SOURCE_FILE = Path("data/raw/yas/roaming_source.html")
OUTPUT_FILE = Path("data/processed/yas/roaming_tariffs.json")

# Valeurs utilisées par YAS pour indiquer un tarif indisponible
UNAVAILABLE_VALUES = {
    "10,000,000.00",
    "10 000 000",
    "10000000",
}


def main():
    if not SOURCE_FILE.exists():
        print(f"ERREUR : fichier introuvable : {SOURCE_FILE}")
        return

    print("Lecture du fichier HTML...")

    html = SOURCE_FILE.read_text(encoding="utf-8")

    # Récupération du code source affiché par Chrome
    soup = BeautifulSoup(html, "html.parser")
    source_lines = soup.select("td.line-content")

    if source_lines:
        source = "\n".join(line.get_text() for line in source_lines)
    else:
        # Au cas où le fichier serait un HTML classique
        source = soup.get_text()

    # Recherche du tableau JavaScript contenant les tarifs
    marker = "const raw ="
    marker_position = source.find(marker)

    if marker_position == -1:
        print("ERREUR : tableau 'const raw' introuvable.")
        return

    json_start = source.find("[", marker_position)

    if json_start == -1:
        print("ERREUR : début du tableau JSON introuvable.")
        return

    try:
        records, _ = json.JSONDecoder().raw_decode(source[json_start:])
    except json.JSONDecodeError as error:
        print(f"ERREUR lors de la lecture du JSON : {error}")
        return

    if not records:
        print("Aucun tarif trouvé.")
        return

    # Nettoyage des valeurs sans modifier les tarifs disponibles
    cleaned_records = []

    for record in records:
        cleaned_record = {}

        for field, value in record.items():
            if value is None:
                cleaned_record[field] = None
                continue

            value = str(value).strip()

            if value in UNAVAILABLE_VALUES:
                cleaned_record[field] = None
            else:
                cleaned_record[field] = value

        cleaned_records.append(cleaned_record)

    # Création du dossier de sortie
    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)

    # Export JSON
    OUTPUT_FILE.write_text(
        json.dumps(cleaned_records, ensure_ascii=False, indent=4),
        encoding="utf-8"
    )

    countries = {
        record.get("PAYS", "").strip()
        for record in cleaned_records
        if record.get("PAYS")
    }

    print("\n========== EXTRACTION YAS ROAMING ==========")
    print(f"Tarifs extraits : {len(cleaned_records)}")
    print(f"Pays/destinations : {len(countries)}")
    print(f"Fichier généré : {OUTPUT_FILE}")
    print("============================================")


if __name__ == "__main__":
    main()