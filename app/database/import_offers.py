
import json
import hashlib
import re
import unicodedata
from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

from sqlalchemy import select, func, desc
from sqlalchemy.orm import Session, selectinload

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

def extract_external_id(offer_data, operator):
    """Extrait l'identifiant officiel d'une offre selon l'opérateur."""

    if operator == "YAS":
        detail_url = offer_data.get("detail_url") or ""

        match = re.search(r"[?&]offer_id=([^&]+)", detail_url)

        return match.group(1) if match else None

    if operator == "ORANGE":
        orange_details = offer_data.get("orange_details") or {}

        if isinstance(orange_details, dict):
            external_id = orange_details.get("id")
            return str(external_id) if external_id is not None else None

    return None

def find_existing_offer(session, offer_data, operator):
    """Recherche une offre existante dans la base."""

    external_id = extract_external_id(offer_data, operator)

    # Priorité à l'identifiant officiel
    if external_id:
        statement = (
            select(Offer)
            .where(
                Offer.operator == operator,
                Offer.external_id == external_id
            )
            .options(
                selectinload(Offer.versions)
                .selectinload(OfferVersion.rights),
                selectinload(Offer.versions)
                .selectinload(OfferVersion.observation)
            )
        )

        existing_offer = session.scalar(statement)

        if existing_offer:
            return existing_offer

    # Pour Airtel et les offres sans identifiant officiel :
    # recherche à partir de la clé construite depuis le nom.
    name = offer_data.get("name")

    if not name:
        return None

    temporary_keys = defaultdict(set)
    offer_key = generate_offer_key(
        name,
        operator,
        temporary_keys
    )

    statement = (
        select(Offer)
        .where(
            Offer.operator == operator,
            Offer.offer_key == offer_key
        )
        .options(
            selectinload(Offer.versions)
            .selectinload(OfferVersion.rights),
            selectinload(Offer.versions)
            .selectinload(OfferVersion.observation)
        )
    )

    return session.scalar(statement)

def create_offer_version(session, offer, observation, offer_data):
    """Crée une nouvelle version commerciale d'une offre."""

    # Récupération du numéro de la dernière version
    latest_version_number = max(
        (version.version_number for version in offer.versions),
        default=0
    )

    next_version_number = latest_version_number + 1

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

    # Création de la version
    version = OfferVersion(
        offer_id=offer.id,
        observation_id=observation.id,
        version_number=next_version_number,
        offer_name=offer_data["name"],
        channel=offer_data.get("channel"),
        description=description,
        price=offer_data.get("price_ariary"),
        currency="Ar",
        validity_value=validity_value,
        validity_unit=validity_unit,
        activation_code=offer_data.get("activation_code")
    )

    session.add(version)
    session.flush()

    # Création des droits associés
    create_rights(version, offer_data)

    return version

def update_offer_metadata(offer, offer_data):
    """Met à jour les informations descriptives d'une offre."""

    operator = offer_data.get("operator")

    offer.category = offer_data.get("category")

    offer.family = {
        "internet": "data",
        "appels": "voix_sms",
        "sms": "voix_sms",
        "mixte": "mixte"
    }.get(offer.category, "data")

    offer.subcategory = offer_data.get("subcategory")

    if operator == "ORANGE":
        orange_details = offer_data.get("orange_details") or {}

        if isinstance(orange_details, dict):
            offer.is_active = orange_details.get("is_active", True)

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

def normalize_numeric(value):
    """Normalise les nombres pour faciliter leur comparaison."""

    if value is None:
        return None

    try:
        return Decimal(str(value)).normalize()
    except (InvalidOperation, ValueError, TypeError):
        return None


def sort_rights_signature(rights):
    """Trie les droits pour obtenir une signature déterministe."""

    return tuple(sorted(
        rights,
        key=lambda item: tuple(
            "" if value is None else str(value)
            for value in item
        )
    ))


def build_rights_signature_from_data(offer_data):
    """Construit la signature des droits depuis une offre JSON."""

    rights = []

    internet = offer_data.get("internet_mb")
    if is_numeric(internet):
        rights.append(("internet", normalize_numeric(internet),
                       "MB", "Volume Internet", None))

    calls = offer_data.get("calls_minutes")
    if is_numeric(calls):
        rights.append(("calls", normalize_numeric(calls),
                       "minutes", "Durée des appels", None))

    call_credit = offer_data.get("call_credit_ariary")
    if is_numeric(call_credit):
        rights.append(("calls", normalize_numeric(call_credit),
                       "Ar", "Crédit d'appel", None))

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
            rights.append(("sms", normalize_numeric(quantity),
                           "SMS", description, None))

    benefits = offer_data.get("benefits") or []

    if isinstance(benefits, str):
        benefits = [benefits]

    for benefit in benefits:
        if isinstance(benefit, str) and benefit.strip():
            rights.append(("other", None, None,
                           benefit.strip(), None))

    return sort_rights_signature(rights)


def commercial_signature_from_data(offer_data):
    """Construit la signature commerciale depuis une collecte."""

    validity = offer_data.get("validity") or {}
    validity_value = validity.get("value")

    if not is_numeric(validity_value):
        validity_value = None

    channel = offer_data.get("channel")

    return (
        normalize_numeric(offer_data.get("price_ariary")),
        "Ar",
        normalize_numeric(validity_value),
        validity.get("unit"),
        channel.strip() if isinstance(channel, str) and channel.strip() else None,
        offer_data.get("activation_code"),
        build_rights_signature_from_data(offer_data)
    )


def commercial_signature_from_version(version):
    """Construit la signature commerciale depuis une version en base."""

    rights = [
        (
            right.right_type,
            normalize_numeric(right.quantity),
            right.unit,
            right.description,
            right.conditions
        )
        for right in version.rights
    ]

    activation_code = version.activation_code

    if activation_code is None and version.observation is not None:
        raw_payload = version.observation.raw_payload or {}
        activation_code = raw_payload.get("activation_code")

    return (
        normalize_numeric(version.price),
        version.currency,
        normalize_numeric(version.validity_value),
        version.validity_unit,
        version.channel,
        activation_code,
        sort_rights_signature(rights)
    )
# ============================================================
# IMPORTATION PRINCIPALE
# ============================================================


def import_offers():

    print("\n========== SYNCHRONISATION DES OFFRES ==========\n")

    offers = load_offers()
    print(f"Offres trouvées dans le JSON : {len(offers)}")

    for offer_data in offers:
        if offer_data.get("operator") not in OPERATORS:
            raise ValueError(
                f"Opérateur inconnu : {offer_data.get('operator')}"
            )
        if not offer_data.get("name"):
            raise ValueError("Une offre ne possède pas de nom.")

    grouped_offers = defaultdict(list)

    for offer_data in offers:
        source_info = get_source_info(offer_data)
        grouped_offers[source_info].append(offer_data)

    total_observations = 0
    total_created = 0
    total_updated = 0
    total_unchanged = 0
    total_rights = 0

    with Session(engine) as session:
        with session.begin():

            # Registre des clés déjà utilisées en base
            used_keys = defaultdict(set)

            existing_keys = session.execute(
                select(Offer.operator, Offer.offer_key)
            ).all()

            for existing_operator, existing_key in existing_keys:
                used_keys[existing_operator].add(existing_key)

            for source_info, source_offers in grouped_offers.items():

                operator, source_name, source_type, source_url = source_info

                print(f"\nSource : {source_name}")

                # Réutilisation de la source existante
                source_statement = select(Source).where(
                    Source.operator == operator,
                    Source.source_name == source_name,
                    Source.source_type == source_type
                )

                if source_url is None:
                    source_statement = source_statement.where(
                        Source.source_url.is_(None)
                    )
                else:
                    source_statement = source_statement.where(
                        Source.source_url == source_url
                    )

                source = session.scalar(source_statement)

                if source is None:
                    source = Source(
                        operator=operator,
                        source_name=source_name,
                        source_type=source_type,
                        source_url=source_url,
                        is_active=True
                    )
                    session.add(source)
                    session.flush()

                # Nouvelle exécution de collecte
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

                    name = offer_data["name"]

                    # Enregistrement de l'observation brute
                    observation = Observation(
                        source_id=source.id,
                        collection_run_id=collection_run.id,
                        raw_payload=offer_data,
                        content_hash=generate_hash(offer_data),
                        processing_status="processed"
                    )

                    session.add(observation)
                    session.flush()

                    total_observations += 1

                    # Recherche de l'offre existante
                    offer = find_existing_offer(
                        session,
                        offer_data,
                        operator
                    )

                    if offer is None:

                        # Création d'une nouvelle offre
                        offer = Offer(
                            operator=operator,
                            external_id=extract_external_id(
                                offer_data, operator
                            ),
                            offer_key=generate_offer_key(
                                name,
                                operator,
                                used_keys
                            ),
                            category=offer_data.get("category"),
                            family={
                                "internet": "data",
                                "appels": "voix_sms",
                                "sms": "voix_sms",
                                "mixte": "mixte"
                            }.get(offer_data.get("category"), "data"),
                            subcategory=offer_data.get("subcategory"),
                            is_active=True
                        )

                        session.add(offer)
                        session.flush()

                        version = create_offer_version(
                            session,
                            offer,
                            observation,
                            offer_data
                        )

                        total_created += 1
                        total_rights += len(version.rights)

                        print(f"  + Nouvelle offre : {name}")

                    else:

                        # Comparaison avec la dernière version
                        latest_version = max(
                            offer.versions,
                            key=lambda version: version.version_number,
                            default=None
                        )

                        new_signature = commercial_signature_from_data(
                            offer_data
                        )

                        old_signature = (
                            commercial_signature_from_version(latest_version)
                            if latest_version else None
                        )

                        update_offer_metadata(offer, offer_data)

                        if old_signature != new_signature:

                            version = create_offer_version(
                                session,
                                offer,
                                observation,
                                offer_data
                            )

                            total_updated += 1
                            total_rights += len(version.rights)

                            print(
                                f"  * Nouvelle version : {name} "
                                f"(v{version.version_number})"
                            )

                        else:
                            total_unchanged += 1
                            print(f"  = Inchangée : {name}")

    print("\n========== RÉCAPITULATIF ==========")
    print(f"Observations enregistrées : {total_observations}")
    print(f"Nouvelles offres         : {total_created}")
    print(f"Nouvelles versions       : {total_updated}")
    print(f"Offres inchangées        : {total_unchanged}")
    print(f"Droits créés             : {total_rights}")

    print("\nSynchronisation terminée avec succès.")



if __name__ == "__main__":
    try:
        import_offers()

    except Exception as error:
        print("\nERREUR LORS DE L'IMPORTATION :")
        print(error)
        raise
