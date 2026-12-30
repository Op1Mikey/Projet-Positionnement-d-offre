
from fastapi.middleware.cors import CORSMiddleware
from fastapi import Depends, FastAPI, HTTPException, Query
from sqlalchemy.orm import Session, selectinload
from app.database.connection import get_db
from app.database.models import CollectionRun, Observation, Offer, OfferVersion
from app.api.admin_auth import router as auth_router
from app.api.admin_routes import router as admin_router
from app.processors.consolidation import calculate_metrics
from decimal import Decimal
from datetime import datetime, timedelta, timezone
from sqlalchemy import func, select

# Madagascar est en UTC+3 toute l'année
MADAGASCAR_TZ = timezone(timedelta(hours=3))

# Initialisation de l'API
app = FastAPI(
    title="API de comparaison des offres télécoms",
    description="API permettant de consulter et comparer les offres Airtel, YAS et Orange à Madagascar.",
    version="1.0.0"
)

app.include_router(auth_router)
app.include_router(admin_router)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/")
def home():
    """Accueil de l'API."""

    return {
        "message": "Bienvenue sur l'API de comparaison des offres télécoms.",
        "documentation": "/docs",
        "version": "1.0.0"
    }


@app.get("/health")
def health():
    """Vérifie que l'API fonctionne."""

    return {"status": "ok"}

def json_number(value):
    """Convertit Decimal en valeur numérique compatible JSON."""

    if value is None:
        return None

    if isinstance(value, Decimal):
        return (
            int(value)
            if value == value.to_integral_value()
            else float(value)
        )

    return value


def serialize_offer(offer):
    """Transforme une offre PostgreSQL en dictionnaire JSON."""

    # Récupération de la dernière version
    if not offer.versions:
        return None

    version = max(
        offer.versions,
        key=lambda item: (item.version_number, item.id)
    )

    # Récupération du JSON original
    payload = {}

    if version.observation and isinstance(
        version.observation.raw_payload, dict
    ):
        payload = dict(version.observation.raw_payload)

    # Copie des données originales pour conserver
    # les champs complémentaires
    result = payload.copy()

    # Informations principales depuis PostgreSQL
    result.update({
        "id": offer.id,
        "operator": offer.operator,
        "category": offer.category,
        "family": offer.family,
        "subcategory": offer.subcategory,
        "name": version.offer_name,
        "price_ariary": json_number(version.price),
        "currency": getattr(version, "currency", "Ar") or "Ar",
        "channel": getattr(version, "channel", None) or payload.get("channel"),
        "validity": {
            "value": json_number(version.validity_value),
            "unit": version.validity_unit
        },
        "valid_from": (
            getattr(version, "valid_from", None).isoformat()
            if getattr(version, "valid_from", None)
            else None
        ),
        "valid_until": (
            getattr(version, "valid_until", None).isoformat()
            if getattr(version, "valid_until", None)
            else None
        ),
        "activation_code": (
            version.activation_code
            or payload.get("activation_code")
        )
    })

    # Reconstruction des avantages depuis offer_rights
    rights = version.rights

    internet = next(
        (right for right in rights if right.right_type == "internet"),
        None
    )

    result["internet_mb"] = (
        json_number(internet.quantity) if internet else None
    )

    result["calls_minutes"] = None
    result["call_credit_ariary"] = None

    sms_fields = {
        "SMS même réseau": "same_network",
        "SMS autres réseaux": "other_networks",
        "SMS tous réseaux": "all_networks",
        "SMS réseau non précisé": "unspecified"
    }

    sms = {field: None for field in sms_fields.values()}

    benefits = []
    conditions = []

    for right in rights:

        if right.right_type == "calls":

            if right.description == "Durée des appels":
                result["calls_minutes"] = json_number(right.quantity)

            elif right.description == "Crédit d'appel":
                result["call_credit_ariary"] = json_number(right.quantity)

        elif right.right_type == "sms":

            field = sms_fields.get(right.description)

            if field:
                sms[field] = json_number(right.quantity)

        elif right.right_type in ("other", "social") and right.description:
            benefits.append(right.description)

        if getattr(right, "conditions", None):
            conditions.append(right.conditions)

    result["sms"] = sms
    result["benefits"] = benefits
    result["conditions"] = (
        " ; ".join(dict.fromkeys(conditions))
        or payload.get("conditions")
    )
    result["description"] = version.description

    # Les corrections administrateur restent prioritaires sur les collectes.
    manual_override = getattr(offer, "manual_override", None)
    if manual_override is not None:
        result.update(manual_override.override_values)

    # Les indicateurs doivent refléter les valeurs réellement affichées.
    result["calculated_metrics"] = calculate_metrics(result)

    return result

@app.get("/offers")
def get_offers(
    operator: str | None = None,
    category: str | None = None,
    family: str | None = None,
    db: Session = Depends(get_db)
):
    """Retourne les offres depuis PostgreSQL avec des filtres facultatifs."""

    query = db.query(Offer).options(
        selectinload(Offer.versions).selectinload(
            OfferVersion.observation
        ),
        selectinload(Offer.versions).selectinload(
            OfferVersion.rights
        ),
        selectinload(Offer.manual_override)
    ).filter(
        Offer.is_active.is_(True)
    )

    # Filtrage par opérateur
    if operator and operator.strip():
        query = query.filter(
            Offer.operator == operator.strip().upper()
        )

    # Récupération des offres
    db_offers = query.order_by(
        Offer.operator,
        Offer.category,
        Offer.offer_key
    ).all()

    # Conversion au format JSON
    offers = [
        serialize_offer(offer)
        for offer in db_offers
    ]

    # Suppression des éventuelles offres sans version
    offers = [offer for offer in offers if offer is not None]

    # Les filtres de catégorie/famille portent sur les valeurs effectives,
    # après application des corrections manuelles.
    if category and category.strip():
        offers = [o for o in offers if o.get("category") == category.strip().lower()]
    if family and family.strip():
        offers = [o for o in offers if o.get("family") == family.strip().lower()]

    return {
        "total": len(offers),
        "offers": offers
    }

@app.get("/stats/new-offers")
def get_new_offers(db: Session = Depends(get_db)):
    """Retourne les offres actives découvertes aujourd'hui."""

    start = datetime.now(MADAGASCAR_TZ).replace(
        hour=0, minute=0, second=0, microsecond=0
    )

    # Le premier import d'une source sert de référence
    first_runs = select(func.min(CollectionRun.id)).group_by(
        CollectionRun.source_id
    )

    initial_offer_ids = (
        select(OfferVersion.offer_id)
        .join(Observation, Observation.id == OfferVersion.observation_id)
        .where(
            OfferVersion.version_number == 1,
            Observation.collection_run_id.in_(first_runs)
        )
    )

    rows = (
        db.query(Offer.id, Offer.operator)
        .filter(
            Offer.is_active.is_(True),
            Offer.created_at >= start,
            Offer.created_at < start + timedelta(days=1),
            Offer.id.not_in(initial_offer_ids)
        )
        .order_by(Offer.id)
        .all()
    )

    return {
        "date": start.date().isoformat(),
        "total": len(rows),
        "offers": [
            {"id": row.id, "operator": row.operator}
            for row in rows
        ]
    }

@app.get("/offers/{offer_id}")
def get_offer(
    offer_id: int,
    db: Session = Depends(get_db)
):
    """Retourne le détail d'une offre depuis PostgreSQL."""

    offer = (
        db.query(Offer)
        .options(
            selectinload(Offer.versions).selectinload(
                OfferVersion.observation
            ),
            selectinload(Offer.versions).selectinload(
                OfferVersion.rights
            ),
            selectinload(Offer.manual_override)
        )
        .filter(
            Offer.id == offer_id,
            Offer.is_active.is_(True)
        )
        .first()
    )

    if not offer:
        raise HTTPException(
            status_code=404,
            detail=f"Aucune offre trouvée avec l'identifiant {offer_id}."
        )

    result = serialize_offer(offer)

    if result is None:
        raise HTTPException(
            status_code=404,
            detail="Aucune version disponible pour cette offre."
        )

    return result

@app.get("/operators/{operator}/offers")
def get_offers_by_operator(
    operator: str,
    db: Session = Depends(get_db)
):
    """Retourne les offres d'un opérateur depuis PostgreSQL."""

    operator = operator.strip().upper()

    query = db.query(Offer).options(
        selectinload(Offer.versions).selectinload(
            OfferVersion.observation
        ),
        selectinload(Offer.versions).selectinload(
            OfferVersion.rights
        ),
        selectinload(Offer.manual_override)
    )

    db_offers = query.filter(
        Offer.operator == operator,
        Offer.is_active.is_(True)
    ).order_by(
        Offer.category,
        Offer.offer_key
    ).all()

    if not db_offers:
        raise HTTPException(
            status_code=404,
            detail=f"Aucune offre trouvée pour l'opérateur {operator}."
        )

    offers = [
        serialize_offer(offer)
        for offer in db_offers
    ]

    offers = [offer for offer in offers if offer is not None]

    return {
        "operator": operator,
        "total": len(offers),
        "offers": offers
    }


@app.get("/categories")
def get_categories(db: Session = Depends(get_db)):
    """Retourne les catégories et familles effectives des offres actives."""

    offers = (
        db.query(Offer)
        .options(
            selectinload(Offer.versions).selectinload(OfferVersion.observation),
            selectinload(Offer.versions).selectinload(OfferVersion.rights),
            selectinload(Offer.manual_override),
        )
        .filter(Offer.is_active.is_(True))
        .all()
    )

    serialized = [serialize_offer(offer) for offer in offers]
    categories = sorted({
        item["category"] for item in serialized
        if item is not None and item.get("category")
    })
    families = sorted({
        item["family"] for item in serialized
        if item is not None and item.get("family")
    })

    return {
        "total": len(categories),
        "categories": categories,
        "total_families": len(families),
        "families": families
    }

@app.get("/compare")
def compare_offers(
    category: str | None = Query(None),
    family: str | None = Query(None),
    metric: str = Query("price_per_go_ariary"),
    db: Session = Depends(get_db)
):
    """Classe les offres d'une catégorie selon un indicateur."""

    allowed_metrics = {
        "price_per_mb_ariary",
        "price_per_go_ariary",
        "price_per_minute_ariary",
        "price_per_sms_known_ariary"
    }

    if metric not in allowed_metrics:
        raise HTTPException(
            status_code=400,
            detail="Indicateur de comparaison non autorisé."
        )
    if not (
        (category and category.strip())
        or (family and family.strip())
    ):
        raise HTTPException(
            status_code=400,
            detail="Veuillez préciser une catégorie ou une famille."
        )

    query = (
        db.query(Offer)
        .options(
            selectinload(Offer.versions).selectinload(
                OfferVersion.observation
            ),
            selectinload(Offer.versions).selectinload(
                OfferVersion.rights
            ),
            selectinload(Offer.manual_override)
        )
        .filter(Offer.is_active.is_(True))
    )

    db_offers = query.all()

    offers = [
        serialize_offer(offer)
        for offer in db_offers
    ]

    offers = [offer for offer in offers if offer is not None]

    if category and category.strip():
        offers = [o for o in offers if o.get("category") == category.strip().lower()]
    if family and family.strip():
        requested_family = family.strip().lower()

        if requested_family == "voix_sms":
            offers = [
                offer for offer in offers
                if offer.get("family") in {"voix_sms", "mixte"}
            ]
        else:
            offers = [
                offer for offer in offers
                if offer.get("family") == requested_family
            ]
    # Pour la comparaison du prix par SMS dans la famille Voix-SMS,
    # ne retenir que les offres SMS dédiées.
    if (
        family
        and family.strip().lower() == "voix_sms"
        and metric == "price_per_sms_known_ariary"
    ):
        offers = [
            offer for offer in offers
            if offer.get("category") == "sms"
        ]

    offers = [
        offer for offer in offers
        if offer.get("calculated_metrics", {}).get(metric) is not None
    ]

    offers.sort(
        key=lambda offer: offer["calculated_metrics"][metric]
    )

    return {
        "category": category,
        "metric": metric,
        "family": family,
        "total": len(offers),
        "offers": offers
    }
