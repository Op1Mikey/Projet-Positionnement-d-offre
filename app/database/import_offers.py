
import json
import hashlib
import re
import unicodedata
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select, func
from sqlalchemy.orm import Session

from app.database.connection import engine
from app.database.models import (
    Source,
    CollectionRun,
    Observation,
    Offer,
    OfferVersion,
    OfferRight,
)


# ============================================================
# CONFIGURATION
# ============================================================

PROJECT_ROOT = Path(__file__).resolve().parents[2]
JSON_FILE = PROJECT_ROOT / "data" / "processed" / "all_offers.json"

OPERATORS = {"AIRTEL", "YAS", "ORANGE"}


# ============================================================
# FONCTIONS UTILITAIRES
# ============================================================

def load_offers():
    """Charge les offres depuis le fichier JSON consolidé."""

    if not JSON_FILE.exists():
        raise FileNotFoundError(f"Fichier introuvable : {JSON_FILE}")

    with open(JSON_FILE, "r", encoding="utf-8") as file:
        data = json.load(file)

    offers = data.get("offers", [])

    if not isinstance(offers, list) or not offers:
        raise ValueError("Le fichier JSON ne contient aucune offre valide.")

    return offers


def generate_hash(data):
    """Génère une empreinte SHA-256 du JSON."""

    content = json.dumps(
        data,
        ensure_ascii=False,
        sort_keys=True
    )

    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def generate_offer_key(name, operator, used_keys):
    """Génère une clé stable et unique pour chaque offre."""

    normalized = unicodedata.normalize("NFKD", name)
    normalized = normalized.encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", normalized.lower())
    slug = slug.strip("-") or "offre"

    key = slug[:130]
    operator_keys = used_keys[operator]

    if key in operator_keys:
        suffix = hashlib.sha256(name.encode("utf-8")).hexdigest()[:8]
        key = f"{slug[:120]}-{suffix}"

    if key in operator_keys:
        raise ValueError(f"Impossible de générer une clé unique pour : {name}")

    operator_keys.add(key)
    return key


def is_numeric(value):
    """Vérifie qu'une valeur est un nombre exploitable."""

    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
    )


def get_source_info(offer):
    """Identifie la source correspondant à une offre."""

    operator = offer.get("operator")
    url = offer.get("source_url")

    if operator == "ORANGE" or not url:
        return (
            operator,
            "Import JSON consolidé",
            "json_import",
            None
        )

    if operator == "AIRTEL":
        name = "Site officiel Airtel - Forfaits appels"
    elif operator == "YAS" and "mixte" in url:
        name = "Site officiel YAS - Forfaits mixtes"
    elif operator == "YAS":
        name = "Site officiel YAS - Forfaits Internet"
    else:
        name = f"Source web - {operator}"

    return operator, name, "website", url


# ============================================================
# GESTION DES DROITS D'UNE OFFRE
# ============================================================

def create_rights(version, offer_data):
    """Enregistre les droits numériques et les avantages textuels."""

    # Internet
    internet = offer_data.get("internet_mb")

    if is_numeric(internet):
        version.rights.append(
            OfferRight(
                right_type="internet",
                quantity=internet,
                unit="MB",
                description="Volume Internet"
            )
        )

    # Appels en minutes
    calls = offer_data.get("calls_minutes")

    if is_numeric(calls):
        version.rights.append(
            OfferRight(
                right_type="calls",
                quantity=calls,
                unit="minutes",
                description="Durée des appels"
            )
        )

    # Crédit d'appel en Ariary
    call_credit = offer_data.get("call_credit_ariary")

    if is_numeric(call_credit):
        version.rights.append(
            OfferRight(
                right_type="calls",
                quantity=call_credit,
                unit="Ar",
                description="Crédit d'appel"
            )
        )

    # SMS
    sms_data = offer_data.get("sms") or {}

    sms_labels = {
        "same_network": "SMS même réseau",
        "other_networks": "SMS autres réseaux",
        "all_networks": "SMS tous réseaux",
        "unspecified": "SMS réseau non précisé"
    }

    for field, description in sms_labels.items():
        quantity = sms_data.get(field)

        if is_numeric(quantity):
            version.rights.append(
                OfferRight(
                    right_type="sms",
                    quantity=quantity,
                    unit="SMS",
                    description=description
                )
            )

    # Avantages textuels : conservation sans conversion numérique
    benefits = offer_data.get("benefits") or []

    if isinstance(benefits, str):
        benefits = [benefits]

    for benefit in benefits:
        if isinstance(benefit, str) and benefit.strip():
            version.rights.append(
                OfferRight(
                    right_type="other",
                    quantity=None,
                    unit=None,
                    description=benefit.strip()
                )
            )


# ============================================================
# IMPORTATION PRINCIPALE
# ============================================================

def import_offers():

    print("\n========== IMPORTATION DES OFFRES ==========\n")

    offers = load_offers()

    print(f"Offres trouvées dans le JSON : {len(offers)}")

    # Vérification des opérateurs
    for offer in offers:
        if offer.get("operator") not in OPERATORS:
            raise ValueError(
                f"Opérateur inconnu : {offer.get('operator')}"
            )

        if not offer.get("name"):
            raise ValueError("Une offre ne possède pas de nom.")

    # Regroupement des offres par source
    grouped_offers = defaultdict(list)

    for offer in offers:
        source_info = get_source_info(offer)
        grouped_offers[source_info].append(offer)

    used_keys = defaultdict(set)

    # Une transaction unique : tout est annulé en cas d'erreur
    with Session(engine) as session:

        with session.begin():

            models = [
                Source,
                CollectionRun,
                Observation,
                Offer,
                OfferVersion,
                OfferRight
            ]

            for model in models:
                count = session.scalar(
                    select(func.count()).select_from(model)
                )

                if count:
                    raise RuntimeError(
                        f"La table {model.__tablename__} contient déjà "
                        f"{count} ligne(s). Importation interrompue "
                        "pour éviter les doublons."
                    )

            total_imported = 0
            total_rights = 0

            for source_info, source_offers in grouped_offers.items():

                operator, source_name, source_type, source_url = source_info

                print(
                    f"\nSource : {source_name} "
                    f"({len(source_offers)} offre(s))"
                )

                # Création de la source
                source = Source(
                    operator=operator,
                    source_name=source_name,
                    source_type=source_type,
                    source_url=source_url,
                    is_active=True
                )

                session.add(source)
                session.flush()

                # Création de l'exécution de collecte
                now = datetime.now(timezone.utc)

                collection_run = CollectionRun(
                    source_id=source.id,
                    started_at=now,
                    finished_at=now,
                    status="success",
                    offers_found=len(source_offers)
                )

                session.add(collection_run)
                session.flush()

                for offer_data in source_offers:

                    # Observation brute
                    observation = Observation(
                        source_id=source.id,
                        collection_run_id=collection_run.id,
                        raw_payload=offer_data,
                        content_hash=generate_hash(offer_data),
                        processing_status="processed"
                    )

                    session.add(observation)
                    session.flush()

                    # Offre
                    name = offer_data["name"]

                    offer = Offer(
                        operator=operator,
                        offer_key=generate_offer_key(
                            name, operator, used_keys
                        ),
                        category=offer_data.get("category"),
                        family={
                            "internet": "data",
                            "appels": "voix_sms",
                            "sms": "voix_sms",
                            "mixte": "mixte"
                        }.get(offer_data.get("category"), "data"),
                        subcategory=offer_data.get("subcategory"),
                        is_active=(
                            offer_data.get("orange_details", {}).get(
                                "is_active", True
                            )
                            if isinstance(offer_data.get("orange_details"), dict)
                            else True
                        )
                    )

                    session.add(offer)
                    session.flush()

                    # Validité
                    validity = offer_data.get("validity") or {}

                    validity_value = validity.get("value")
                    validity_unit = validity.get("unit")

                    if not is_numeric(validity_value):
                        validity_value = None

                    # Description textuelle
                    benefits = offer_data.get("benefits") or []

                    if isinstance(benefits, str):
                        benefits = [benefits]

                    description = " | ".join(
                        str(item) for item in benefits if item
                    ) or None

                    # Première version de l'offre
                    version = OfferVersion(
                        offer_id=offer.id,
                        observation_id=observation.id,
                        version_number=1,
                        offer_name=name,
                        description=description,
                        price=offer_data.get("price_ariary"),
                        currency="Ar",
                        validity_value=validity_value,
                        validity_unit=validity_unit
                    )

                    session.add(version)
                    session.flush()

                    # Droits associés
                    create_rights(version, offer_data)

                    total_rights += len(version.rights)
                    total_imported += 1

            print("\n========== RÉCAPITULATIF ==========")
            print(f"Sources créées       : {len(grouped_offers)}")
            print(f"Offres importées     : {total_imported}")
            print(f"Droits enregistrés   : {total_rights}")

    print("\nImportation terminée avec succès.")


if __name__ == "__main__":
    try:
        import_offers()

    except Exception as error:
        print("\nERREUR LORS DE L'IMPORTATION :")
        print(error)
        raise
