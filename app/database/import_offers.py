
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
    OfferSourceTracking,
)


# ============================================================
# CONFIGURATION
# ============================================================

PROJECT_ROOT = Path(__file__).resolve().parents[2]
JSON_FILE = PROJECT_ROOT / "data" / "processed" / "all_offers.json"

OPERATORS = {"AIRTEL", "YAS", "ORANGE"}

# ============================================================
# FICHIERS DE STATUTS
# ============================================================

COLLECTION_STATUS_FILES = {
    operator: (
        PROJECT_ROOT
        / "data"
        / "processed"
        / operator.lower()
        / "collection_status.json"
    )
    for operator in OPERATORS
}

PROCESSING_STATUS_FILES = {
    operator: (
        PROJECT_ROOT
        / "data"
        / "processed"
        / operator.lower()
        / "processing_status.json"
    )
    for operator in OPERATORS
}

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

def validate_pipeline_statuses(offers):
    """Vérifie les collectes et traitements avant tout import."""

    print("\n========== VÉRIFICATION DES STATUTS ==========\n")

    offer_counts = defaultdict(int)

    for offer in offers:
        offer_counts[offer["operator"]] += 1

    for operator in OPERATORS:

        collection_file = COLLECTION_STATUS_FILES[operator]
        processing_file = PROCESSING_STATUS_FILES[operator]

        # Vérification de l'existence des fichiers
        for file_path in (collection_file, processing_file):
            if not file_path.exists():
                raise FileNotFoundError(
                    f"Fichier de statut introuvable : {file_path}"
                )

        # Lecture des statuts
        with collection_file.open("r", encoding="utf-8") as file:
            collection_data = json.load(file)

        with processing_file.open("r", encoding="utf-8") as file:
            processing_data = json.load(file)

        # Vérification de la structure
        if not isinstance(collection_data, dict):
            raise ValueError(
                f"Statut de collecte invalide pour {operator}."
            )

        if not isinstance(processing_data, dict):
            raise ValueError(
                f"Statut de traitement invalide pour {operator}."
            )

        # Vérification des opérateurs
        if collection_data.get("operator") != operator:
            raise ValueError(
                f"Opérateur incorrect dans la collecte {operator}."
            )

        if processing_data.get("operator") != operator:
            raise ValueError(
                f"Opérateur incorrect dans le traitement {operator}."
            )

        # Vérification du statut global de collecte
        if collection_data.get("status") != "success":
            raise ValueError(
                f"Collecte {operator} non réussie : "
                f"{collection_data.get('status')}"
            )

        # Calcul du nombre d'offres collectées
        if operator == "YAS":

            collections = collection_data.get("collections")

            if not isinstance(collections, list) or not collections:
                raise ValueError(
                    "Les détails des collectes YAS sont absents."
                )

            collection_count = 0

            for collection in collections:

                if not isinstance(collection, dict):
                    raise ValueError(
                        "Une entrée de collecte YAS est invalide."
                    )

                if collection.get("status") != "success":
                    raise ValueError(
                        "Une collecte YAS n'est pas réussie : "
                        f"{collection.get('source_name')}"
                    )

                # Vérification du nombre d'offres de la sous-collecte
                subcollection_count = collection.get("offers_found")

                if (
                    not isinstance(subcollection_count, int)
                    or isinstance(subcollection_count, bool)
                    or subcollection_count < 0
                ):
                    raise ValueError(
                        f"Nombre d'offres invalide dans une "
                        f"sous-collecte YAS : "
                        f"{collection.get('source_name')}."
                    )

                collection_count += subcollection_count

        else:
            collection_count = collection_data.get("offers_found")

        # Vérification du statut de traitement
        if processing_data.get("status") != "success":
            raise ValueError(
                f"Traitement {operator} non réussi : "
                f"{processing_data.get('status')}"
            )

        processing_count = processing_data.get("offers_found")

        # Vérification des nombres d'offres
        if not isinstance(collection_count, int) or collection_count < 0:
            raise ValueError(
                f"Nombre d'offres collectées invalide pour {operator}."
            )

        if not isinstance(processing_count, int) or processing_count < 0:
            raise ValueError(
                f"Nombre d'offres traitées invalide pour {operator}."
            )

        if collection_count != processing_count:
            raise ValueError(
                f"Écart entre collecte et traitement pour {operator} : "
                f"{collection_count} collectées, "
                f"{processing_count} traitées."
            )

        # Vérification de la présence des dates
        if not collection_data.get("collected_at"):
            raise ValueError(
                f"Date de collecte absente pour {operator}."
            )

        if not processing_data.get("collected_at"):
            raise ValueError(
                f"Date de traitement absente pour {operator}."
            )

        # Vérification de la fraîcheur des données
        try:
            collection_date = datetime.fromisoformat(
                collection_data["collected_at"]
            )

            processing_date = datetime.fromisoformat(
                processing_data["collected_at"]
            )

        except (TypeError, ValueError) as error:
            raise ValueError(
                f"Date de statut invalide pour {operator}."
            ) from error

        # Vérification de l'ordre chronologique
        if processing_date < collection_date:
            raise ValueError(
                f"Le traitement {operator} est antérieur à sa collecte."
            )

        # Vérification avec le fichier consolidé
        consolidated_count = offer_counts[operator]

        if consolidated_count != processing_count:
            raise ValueError(
                f"Écart dans le fichier consolidé pour {operator} : "
                f"{consolidated_count} offres au lieu de "
                f"{processing_count}."
            )

        print(
            f"{operator} : collecte et traitement validés "
            f"({processing_count} offres)"
        )

    print("\nTous les statuts sont valides.")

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
    """Recherche une offre existante par identifiant officiel ou nom exact."""

    external_id = extract_external_id(offer_data, operator)
    name = offer_data.get("name")

    if not name:
        return None

    # 1. Recherche prioritaire par identifiant officiel
    if external_id:
        statement = (
            select(Offer)
            .options(
                selectinload(Offer.versions)
                .selectinload(OfferVersion.rights),
                selectinload(Offer.versions)
                .selectinload(OfferVersion.observation)
            )
            .where(
                Offer.operator == operator,
                Offer.external_id == external_id
            )
        )

        existing_offer = session.scalar(statement)

        if existing_offer is not None:
            return existing_offer

    # 2. Normalisation des noms pour comparaison
    def normalize_name(value):
        normalized = unicodedata.normalize("NFKD", value)
        normalized = normalized.encode("ascii", "ignore").decode("ascii")
        normalized = normalized.lower()
        normalized = normalized.replace("+", " plus ")
        normalized = re.sub(r"[^a-z0-9]+", " ", normalized)

        return normalized.strip()

    target_name = normalize_name(name)

    # 3. Chargement des offres du même opérateur
    statement = (
        select(Offer)
        .options(
            selectinload(Offer.versions)
            .selectinload(OfferVersion.rights),
            selectinload(Offer.versions)
            .selectinload(OfferVersion.observation)
        )
        .where(Offer.operator == operator)
    )

    existing_offers = session.scalars(statement).unique().all()

    matching_offers = []

    for offer in existing_offers:

        if not offer.versions:
            continue

        latest_version = max(
            offer.versions,
            key=lambda version: version.version_number
        )

        existing_name = latest_version.offer_name

        if not existing_name:
            continue

        if normalize_name(existing_name) == target_name:

            # Deux identifiants officiels différents désignent
            # deux offres distinctes, même si leurs noms sont identiques.
            if (
                external_id
                and offer.external_id
                and offer.external_id != external_id
            ):
                continue

            matching_offers.append(offer)

    # 4. Aucune correspondance
    if not matching_offers:
        return None

    # 5. Une seule correspondance exacte est nécessaire.
    # Plusieurs correspondances signifient une ambiguïté :
    # aucune fusion automatique ne doit être effectuée.
    if len(matching_offers) == 1:
        return matching_offers[0]

    return None


def create_offer_version(session, offer, observation, offer_data):
    """Crée une nouvelle version commerciale d'une offre."""

    # Récupération du numéro de la dernière version
    latest_version_number = max(
        (version.version_number for version in offer.versions),
        default=0
    )

    next_version_number = latest_version_number + 1

    # Validité commerciale
    validity = offer_data.get("validity") or {}
    validity_value = validity.get("value")
    validity_unit = validity.get("unit")

    # Dates commerciales
    valid_from = parse_commercial_date(
        offer_data.get("valid_from")
    )
    valid_until = parse_commercial_date(
        offer_data.get("valid_until")
    )

    if (
        valid_from is not None
        and valid_until is not None
        and valid_until < valid_from
    ):
        raise ValueError(
            "La date de fin de validité ne peut pas précéder "
            "la date de début."
        )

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
        valid_from=valid_from,
        valid_until=valid_until,
        activation_code=offer_data.get("activation_code")
    )

    # Synchroniser la relation ORM uniquement pour un véritable objet Offer
    if isinstance(offer, Offer):
        offer.versions.append(version)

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

def update_offer_source_tracking(session, offer, source, collection_run):
    """Met à jour la présence d'une offre dans une source."""

    tracking = session.scalar(
        select(OfferSourceTracking).where(
            OfferSourceTracking.offer_id == offer.id,
            OfferSourceTracking.source_id == source.id
        )
    )

    now = datetime.now(timezone.utc)

    if tracking is None:
        tracking = OfferSourceTracking(
            offer_id=offer.id,
            source_id=source.id,
            last_seen_at=now,
            consecutive_absences=0,
            last_checked_run_id=collection_run.id
        )
        session.add(tracking)
    else:
        tracking.last_seen_at = now
        tracking.consecutive_absences = 0
        tracking.withdrawal_candidate_at = None
        tracking.last_checked_run_id = collection_run.id


def detect_absent_offers(session, source, collection_run, now):
    """Met à jour les absences uniquement après une collecte réussie."""

    if collection_run.status != "success":
        return

    absent_trackings = session.scalars(
        select(OfferSourceTracking)
        .join(
            Offer,
            Offer.id == OfferSourceTracking.offer_id
        )
        .where(
            OfferSourceTracking.source_id == source.id,
            OfferSourceTracking.last_checked_run_id.is_distinct_from(
                collection_run.id
            ),
            Offer.is_active.is_(True)
        )
    ).all()

    for tracking in absent_trackings:
        tracking.consecutive_absences += 1
        tracking.last_checked_run_id = collection_run.id

        if (
            tracking.consecutive_absences >= 2
            and tracking.withdrawal_candidate_at is None
            and tracking.withdrawal_confirmed_at is None
        ):
            tracking.withdrawal_candidate_at = now

            print(
                "  ! Retrait potentiel détecté pour l'offre "
                f"ID {tracking.offer_id}"
            )



def generate_offer_key(name, operator, used_keys, external_id=None):
    """Génère une clé stable et unique pour chaque offre."""

    normalized = unicodedata.normalize("NFKD", name)
    normalized = normalized.encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", normalized.lower())
    slug = slug.strip("-") or "offre"

    operator_keys = used_keys[operator]

    # Première tentative : clé basée sur le nom
    key = slug[:130]

    if key in operator_keys:

        # Deuxième tentative : suffixe basé sur l'identifiant externe
        identity = str(external_id or name)

        suffix = hashlib.sha256(
            identity.encode("utf-8")
        ).hexdigest()[:8]

        key = f"{slug[:120]}-{suffix}"

    if key in operator_keys:

        # Troisième tentative : suffixe basé sur le nom et l'identifiant
        identity = f"{operator}:{name}:{external_id or ''}"

        suffix = hashlib.sha256(
            identity.encode("utf-8")
        ).hexdigest()[:12]

        key = f"{slug[:115]}-{suffix}"

    # Dernière sécurité : compteur en cas de collision persistante
    base_key = key
    counter = 2

    while key in operator_keys:
        key = f"{base_key[:125]}-{counter}"
        counter += 1

    operator_keys.add(key)

    return key



def is_numeric(value):
    """Vérifie qu'une valeur est un nombre exploitable."""

    if isinstance(value, bool) or value is None:
        return False

    try:
        number = Decimal(str(value))
        return number.is_finite()
    except (InvalidOperation, ValueError, TypeError):
        return False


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

def parse_commercial_date(value):
    """Convertit une date commerciale en datetime UTC."""

    if value is None or value == "":
        return None

    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            raise ValueError(
                f"Date commerciale invalide : {value}"
            )

    if not isinstance(value, datetime):
        raise ValueError(
            f"Type de date commerciale invalide : {type(value).__name__}"
        )

    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)

    return value.astimezone(timezone.utc)


def normalize_commercial_date(value):
    """Normalise une date commerciale pour les signatures."""

    parsed_date = parse_commercial_date(value)

    return parsed_date.isoformat() if parsed_date is not None else None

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
        normalize_commercial_date(offer_data.get("valid_from")),
        normalize_commercial_date(offer_data.get("valid_until")),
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
        normalize_commercial_date(getattr(version, "valid_from", None)),
        normalize_commercial_date(getattr(version, "valid_until", None)),
        sort_rights_signature(rights)
    )
# ============================================================
# IMPORTATION PRINCIPALE
# ============================================================


def import_offers():

    print("\n========== SYNCHRONISATION DES OFFRES ==========\n")

    offers = load_offers()
    print(f"Offres trouvées dans le JSON : {len(offers)}")

    # Vérifier les collectes et traitements avant l'import
    validate_pipeline_statuses(offers)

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
                        external_id = extract_external_id(offer_data, operator)

                        offer = Offer(
                            operator=operator,
                            external_id=external_id,
                            offer_key=generate_offer_key(
                                name,
                                operator,
                                used_keys,
                                external_id=external_id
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

                        # Rattachement de l'identifiant officiel à une offre manuelle.
                        external_id = extract_external_id(offer_data, operator)

                        if (
                            offer.created_manually
                            and not offer.external_id
                            and external_id
                        ):
                            conflicting_offer = session.scalar(
                                select(Offer).where(
                                    Offer.operator == operator,
                                    Offer.external_id == external_id
                                )
                            )

                            if conflicting_offer is None:
                                offer.external_id = external_id
                                print(
                                    f"  * Offre manuelle reconnue : {name} "
                                    f"(identifiant officiel associé)"
                                )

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

                    # Mise à jour du suivi de présence pour chaque offre
                    update_offer_source_tracking(
                        session,
                        offer,
                        source,
                        collection_run
                    )

                # Détection des offres absentes de cette source
                detect_absent_offers(
                    session,
                    source,
                    collection_run,
                    now
                )



    print("\n========== RÉCAPITULATIF ==========")
    print(f"Observations enregistrées : {total_observations}")
    print(f"Nouvelles offres         : {total_created}")
    print(f"Nouvelles versions       : {total_updated}")
    print(f"Offres inchangées        : {total_unchanged}")
    print(f"Droits créés             : {total_rights}")

    print("\nSynchronisation terminée avec succès.")



if __name__ == "__main__": # pragma: no cover
    try:
        import_offers()

    except Exception as error:
        print("\nERREUR LORS DE L'IMPORTATION :")
        print(error)
        raise
