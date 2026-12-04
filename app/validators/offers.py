
import json
from pathlib import Path
from numbers import Real


# ============================================================
# CONFIGURATION
# ============================================================

BASE_DIR = Path(__file__).resolve().parents[2]
PROCESSED_DIR = BASE_DIR / "data" / "processed"

OPERATORS = {
    "AIRTEL": PROCESSED_DIR / "airtel" / "airtel_offers.json",
    "YAS": PROCESSED_DIR / "yas" / "yas_offers.json",
    "ORANGE": PROCESSED_DIR / "orange" / "orange_offers.json",
}

ALLOWED_CATEGORIES = {
    "internet",
    "appels",
    "sms",
    "mixte",
}

REQUIRED_TOP_LEVEL_FIELDS = {
    "operator",
    "country",
    "collected_at",
    "total_offers",
    "categories",
    "offers",
}

REQUIRED_OFFER_FIELDS = {
    "operator",
    "category",
    "subcategory",
    "name",
    "price_ariary",
    "price_raw",
    "internet_mb",
    "calls_minutes",
    "call_credit_ariary",
    "sms",
    "validity",
    "activation_code",
    "activation_code_airtel_money",
    "balance_code",
    "benefits",
    "source_url",
    "detail_url",
}


# ============================================================
# OUTILS DE VALIDATION
# ============================================================

def is_valid_number(value):
    """Vérifie qu'une valeur est numérique ou nulle."""

    return (
        value is None
        or (
            isinstance(value, Real)
            and not isinstance(value, bool)
            and value >= 0
        )
    )


def validate_offer(offer, operator, index):
    """Valide la structure et les valeurs d'une offre."""

    errors = []
    warnings = []

    prefix = f"{operator} - Offre {index}"

    if not isinstance(offer, dict):
        return [f"{prefix} : l'offre n'est pas un objet JSON."], warnings

    # Champs obligatoires.
    missing_fields = REQUIRED_OFFER_FIELDS - offer.keys()

    for field in sorted(missing_fields):
        errors.append(f"{prefix} : champ manquant '{field}'.")

    # On arrête les vérifications détaillées si la structure
    # principale est incomplète.
    if missing_fields:
        return errors, warnings

    # Opérateur.
    if offer["operator"] != operator:
        errors.append(
            f"{prefix} : opérateur incohérent "
            f"({offer['operator']})."
        )

    # Catégorie.
    if offer["category"] not in ALLOWED_CATEGORIES:
        errors.append(
            f"{prefix} : catégorie invalide "
            f"({offer['category']})."
        )

    # Nom.
    if not isinstance(offer["name"], str) or not offer["name"].strip():
        errors.append(f"{prefix} : nom d'offre vide ou invalide.")

    # Prix.
    if not is_valid_number(offer["price_ariary"]):
        errors.append(f"{prefix} : prix invalide.")

    elif offer["price_ariary"] is None:
        warnings.append(f"{prefix} : prix non renseigné.")

    # Caractéristiques numériques.
    numeric_fields = [
        "internet_mb",
        "calls_minutes",
        "call_credit_ariary",
    ]

    for field in numeric_fields:
        if not is_valid_number(offer[field]):
            errors.append(
                f"{prefix} : valeur numérique invalide pour '{field}'."
            )

    # SMS.
    sms = offer["sms"]

    if not isinstance(sms, dict):
        errors.append(f"{prefix} : la structure 'sms' est invalide.")

    else:
        sms_fields = [
            "same_network",
            "other_networks",
            "all_networks",
        ]

        for field in sms_fields:
            if field not in sms:
                errors.append(
                    f"{prefix} : champ SMS manquant '{field}'."
                )

            elif not is_valid_number(sms[field]):
                errors.append(
                    f"{prefix} : valeur SMS invalide pour '{field}'."
                )

    # Validité.
    validity = offer["validity"]

    if not isinstance(validity, dict):
        errors.append(f"{prefix} : la structure 'validity' est invalide.")

    else:
        if "value" not in validity or "unit" not in validity:
            errors.append(
                f"{prefix} : champs 'value' ou 'unit' manquants "
                "dans validity."
            )

        elif not is_valid_number(validity["value"]):
            errors.append(f"{prefix} : durée de validité invalide.")

    # Avantages.
    if not isinstance(offer["benefits"], list):
        errors.append(f"{prefix} : 'benefits' doit être une liste.")

    # Informations descriptives.
    for field in ["subcategory"]:
        if not isinstance(offer[field], str):
            errors.append(
                f"{prefix} : le champ '{field}' doit être une chaîne."
            )

    return errors, warnings


# ============================================================
# VALIDATION D'UN FICHIER
# ============================================================

def validate_file(operator, file_path):

    print(f"\n{'=' * 55}")
    print(f"VALIDATION {operator}")
    print(f"{'=' * 55}")

    errors = []
    warnings = []

    if not file_path.exists():
        return [f"Fichier introuvable : {file_path}"], warnings

    try:
        with open(file_path, "r", encoding="utf-8") as file:
            data = json.load(file)

    except json.JSONDecodeError as error:
        return [
            f"JSON invalide : ligne {error.lineno}, "
            f"colonne {error.colno}."
        ], warnings

    if not isinstance(data, dict):
        return ["La racine du fichier doit être un objet JSON."], warnings

    # Champs principaux.
    missing_fields = REQUIRED_TOP_LEVEL_FIELDS - data.keys()

    for field in sorted(missing_fields):
        errors.append(f"Champ principal manquant : '{field}'.")

    if missing_fields:
        return errors, warnings

    # Vérification de la liste des offres.
    offers = data["offers"]

    if not isinstance(offers, list):
        return ["Le champ 'offers' doit être une liste."], warnings

    # Nombre d'offres.
    if data["total_offers"] != len(offers):
        errors.append(
            f"Nombre d'offres incohérent : "
            f"total_offers={data['total_offers']}, "
            f"mais {len(offers)} offre(s) trouvée(s)."
        )

    # Vérification des offres.
    for index, offer in enumerate(offers, start=1):
        offer_errors, offer_warnings = validate_offer(
            offer,
            operator,
            index
        )

        errors.extend(offer_errors)
        warnings.extend(offer_warnings)

    # Vérification des catégories déclarées.
    actual_categories = sorted({
        offer["category"]
        for offer in offers
        if isinstance(offer, dict)
        and isinstance(offer.get("category"), str)
    })

    declared_categories = data["categories"]

    if not isinstance(declared_categories, list):
        errors.append("'categories' doit être une liste.")

    elif sorted(set(declared_categories)) != actual_categories:
        errors.append(
            f"Catégories incohérentes : déclarées "
            f"{declared_categories}, trouvées {actual_categories}."
        )

    # Recherche de doublons exacts.
    seen = set()

    for offer in offers:
        if not isinstance(offer, dict):
            continue

        key = (
            offer.get("operator"),
            offer.get("category"),
            offer.get("name"),
            offer.get("price_ariary"),
        )

        if key in seen:
            warnings.append(
                f"Doublon potentiel : {offer.get('name')} "
                f"({offer.get('price_ariary')} Ar)."
            )
        else:
            seen.add(key)

    print(f"Nombre d'offres : {len(offers)}")
    print(f"Catégories : {actual_categories}")
    print(f"Erreurs : {len(errors)}")
    print(f"Avertissements : {len(warnings)}")

    return errors, warnings


# ============================================================
# TRAITEMENT GLOBAL
# ============================================================

def main():

    print("\n========== VALIDATION GLOBALE DES OFFRES ==========")

    total_errors = 0
    total_warnings = 0
    total_offers = 0

    for operator, file_path in OPERATORS.items():

        errors, warnings = validate_file(operator, file_path)

        total_errors += len(errors)
        total_warnings += len(warnings)

        if file_path.exists():
            try:
                with open(file_path, "r", encoding="utf-8") as file:
                    data = json.load(file)

                if isinstance(data, dict) and isinstance(
                    data.get("offers"), list
                ):
                    total_offers += len(data["offers"])

            except (json.JSONDecodeError, OSError):
                pass

        if errors:
            print("\nERREURS :")
            for error in errors:
                print(f"- {error}")

        if warnings:
            print("\nAVERTISSEMENTS :")
            for warning in warnings:
                print(f"- {warning}")

        if not errors and not warnings:
            print("\nAucune anomalie détectée.")

    # Bilan général.
    print("\n========== BILAN GLOBAL ==========")
    print(f"Nombre total d'offres examinées : {total_offers}")
    print(f"Nombre total d'erreurs : {total_errors}")
    print(f"Nombre total d'avertissements : {total_warnings}")

    if total_errors == 0:
        print("\nVALIDATION RÉUSSIE : les fichiers sont structurellement valides.")
    else:
        print("\nVALIDATION ÉCHOUÉE : des corrections sont nécessaires.")


if __name__ == "__main__":
    main()
