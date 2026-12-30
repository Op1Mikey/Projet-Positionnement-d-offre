"""Routes protégées de correction et d'audit des offres."""
import re
import unicodedata
from difflib import SequenceMatcher
import math
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.api.admin_auth import require_admin
from app.database.connection import get_db
from app.database.models import (
    Offer,
    OfferVersion,
    OfferRight,
    OfferManualOverride,
    OfferManualOverrideHistory,
    OfferSourceTracking,
)
from app.database.import_offers import create_rights


router = APIRouter(prefix="/admin", tags=["Administration"])

ALLOWED_FIELDS = {
    "name",
    "description",
    "price_ariary",
    "currency",
    "validity",
    "activation_code",
    "channel",
    "category",
    "family",
    "subcategory",
    "internet_mb",
    "calls_minutes",
    "call_credit_ariary",
    "sms",
    "benefits",
    "conditions",
}
ALLOWED_CATEGORIES = {"internet", "appels", "sms", "mixte"}
ALLOWED_FAMILIES = {"data", "voix_sms", "mixte"}


class OverrideRequest(BaseModel):
    values: dict[str, Any] = Field(min_length=1)
    reason: str | None = Field(default=None, max_length=1000)


def is_valid_non_negative_number(value: Any) -> bool:
    """Vérifie qu'une valeur numérique est finie et positive ou nulle."""

    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False

    if isinstance(value, float) and not math.isfinite(value):
        return False

    return value >= 0


class RestoreRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=1000)

class ManualOfferCreateRequest(BaseModel):
    operator: str
    name: str = Field(min_length=1, max_length=200)
    confirm_similar_name: bool = False

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Le nom de l'offre ne peut pas être vide.")

        return value.strip()
    category: str
    price_ariary: float = Field(ge=0)

    description: str | None = None
    validity: dict[str, Any] | None = None
    internet_mb: float | None = Field(default=None, ge=0)
    calls_minutes: float | None = Field(default=None, ge=0)
    call_credit_ariary: float | None = Field(default=None, ge=0)
    sms: dict[str, Any] | None = None
    benefits: list[str] = Field(default_factory=list)
    activation_code: str | None = None
    channel: str | None = None
    conditions: str | None = None

class ManualOfferDeleteRequest(BaseModel):
    offer_ids: list[int] = Field(min_length=1)


def validate_override_values(values: dict[str, Any]) -> None:
    unknown = set(values) - ALLOWED_FIELDS
    if unknown:
        raise HTTPException(
            status_code=422,
            detail=f"Champs non modifiables : {', '.join(sorted(unknown))}",
        )

    for field in ("name", "category", "family", "currency"):
        if field in values and (
            not isinstance(values[field], str) or not values[field].strip()
        ):
            raise HTTPException(
                status_code=422,
                detail=f"Le champ {field} doit être un texte non vide.",
            )

    if "name" in values and len(values["name"]) > 200:
        raise HTTPException(status_code=422, detail="Nom trop long.")

    text_limits = {
        "currency": 10,
        "channel": 50,
        "activation_code": 100,
        "subcategory": 100,
    }
    for field, limit in text_limits.items():
        if field in values and values[field] is not None:
            if not isinstance(values[field], str):
                raise HTTPException(
                    status_code=422,
                    detail=f"Le champ {field} doit être un texte.",
                )
            if len(values[field]) > limit:
                raise HTTPException(
                    status_code=422,
                    detail=f"Le champ {field} dépasse {limit} caractères.",
                )

    if "category" in values and values["category"] not in ALLOWED_CATEGORIES:
        raise HTTPException(status_code=422, detail="Catégorie non autorisée.")

    if "family" in values and values["family"] not in ALLOWED_FAMILIES:
        raise HTTPException(status_code=422, detail="Famille non autorisée.")

    for field in (
        "price_ariary",
        "internet_mb",
        "calls_minutes",
        "call_credit_ariary",
    ):
        if field in values:
            value = values[field]
            if value is not None and not is_valid_non_negative_number(value):
                raise HTTPException(
                    status_code=422,
                    detail=f"Le champ {field} doit être un nombre positif ou nul.",
                )

    if "validity" in values:
        validity = values["validity"]

        if not isinstance(validity, dict) or set(validity) - {"value", "unit"}:
            raise HTTPException(
                status_code=422,
                detail="Le champ validity doit contenir uniquement value et unit.",
            )

        value = validity.get("value")
        unit = validity.get("unit")

        if value is not None and not is_valid_non_negative_number(value):
            raise HTTPException(
                status_code=422,
                detail="La valeur de validité doit être un nombre positif ou nul.",
            )

        if unit is not None and not isinstance(unit, str):
            raise HTTPException(
                status_code=422,
                detail="L'unité de validité doit être un texte.",
            )
        value = validity.get("value")
        if value is not None and (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or value < 0
        ):
            raise HTTPException(
                status_code=422,
                detail="La durée de validité doit être positive ou nulle.",
            )

    if "sms" in values and values["sms"] is not None:
        sms = values["sms"]
        allowed_sms = {
            "same_network", "other_networks", "all_networks", "unspecified"
        }
        if not isinstance(sms, dict) or set(sms) - allowed_sms:
            raise HTTPException(status_code=422, detail="Structure SMS invalide.")
        for quantity in sms.values():
            if quantity is not None and not is_valid_non_negative_number(quantity):
                raise HTTPException(
                    status_code=422,
                    detail="Les quantités SMS doivent être positives ou nulles.",
                )

    for field in ("benefits",):
        if field in values and (
            not isinstance(values[field], list)
            or not all(isinstance(item, str) for item in values[field])
        ):
            raise HTTPException(
                status_code=422,
                detail=f"Le champ {field} doit être une liste de textes.",
            )

    for field in (
        "description", "activation_code", "channel", "subcategory", "conditions"
    ):
        if field in values and values[field] is not None and not isinstance(
            values[field], str
        ):
            raise HTTPException(
                status_code=422,
                detail=f"Le champ {field} doit être un texte.",
            )


@router.put("/offers/{offer_id}/override")
def save_offer_override(
    offer_id: int,
    payload: OverrideRequest,
    db: Session = Depends(get_db),
    admin: str = Depends(require_admin),
):
    """Crée ou met à jour les valeurs prioritaires d'une offre."""

    validate_override_values(payload.values)

    offer = db.query(Offer).filter(
        Offer.id == offer_id,
        Offer.is_active.is_(True),
    ).first()
    if offer is None:
        raise HTTPException(status_code=404, detail="Offre active introuvable.")

    override = db.query(OfferManualOverride).filter_by(
        offer_id=offer_id
    ).with_for_update().first()

    old_values = dict(override.override_values) if override else {}
    new_values = {**old_values, **payload.values}

    if override is None:
        override = OfferManualOverride(
            offer_id=offer_id,
            override_values=new_values,
            updated_by=admin,
            reason=payload.reason,
        )
        db.add(override)
        action = "create"
    else:
        override.override_values = new_values
        override.updated_by = admin
        override.reason = payload.reason
        action = "update"

    db.add(
        OfferManualOverrideHistory(
            offer_id=offer_id,
            action=action,
            old_values=old_values,
            new_values=new_values,
            changed_by=admin,
            reason=payload.reason,
        )
    )
    db.commit()
    db.refresh(override)

    return {
        "message": "Correction enregistrée.",
        "offer_id": offer_id,
        "values": override.override_values,
        "updated_by": override.updated_by,
        "updated_at": override.updated_at,
    }


@router.get("/offers/{offer_id}/override/history")
def get_offer_override_history(
    offer_id: int,
    db: Session = Depends(get_db),
    admin: str = Depends(require_admin),
):
    """Consulte l'historique des corrections d'une offre."""

    if db.query(Offer.id).filter(Offer.id == offer_id).first() is None:
        raise HTTPException(status_code=404, detail="Offre introuvable.")

    entries = (
        db.query(OfferManualOverrideHistory)
        .filter(OfferManualOverrideHistory.offer_id == offer_id)
        .order_by(OfferManualOverrideHistory.changed_at.desc())
        .all()
    )

    return {
        "offer_id": offer_id,
        "total": len(entries),
        "history": [
            {
                "action": entry.action,
                "old_values": entry.old_values,
                "new_values": entry.new_values,
                "changed_by": entry.changed_by,
                "changed_at": entry.changed_at,
                "reason": entry.reason,
            }
            for entry in entries
        ],
    }


@router.get("/offers/{offer_id}/versions")
def get_offer_version_history(
    offer_id: int,
    db: Session = Depends(get_db),
    admin: str = Depends(require_admin),
):
    """Consulte l'historique des versions commerciales d'une offre."""

    if db.query(Offer.id).filter(Offer.id == offer_id).first() is None:
        raise HTTPException(status_code=404, detail="Offre introuvable.")

    versions = (
        db.query(OfferVersion)
        .filter(OfferVersion.offer_id == offer_id)
        .order_by(OfferVersion.version_number.asc())
        .all()
    )

    return {
        "offer_id": offer_id,
        "total": len(versions),
        "history": [
            {
                "version_number": version.version_number,
                "offer_name": version.offer_name,
                "price": version.price,
                "currency": version.currency,
                "validity_value": version.validity_value,
                "validity_unit": version.validity_unit,
                "channel": version.channel,
                "activation_code": version.activation_code,
                "valid_from": (
                    version.valid_from.isoformat()
                    if version.valid_from else None
                ),
                "valid_until": (
                    version.valid_until.isoformat()
                    if version.valid_until else None
                ),
                "recorded_at": (
                    version.recorded_at.isoformat()
                    if version.recorded_at else None
                ),
            }
            for version in versions
        ],
    }


@router.post("/offers/{offer_id}/override/restore")
def restore_scraped_offer(
    offer_id: int,
    payload: RestoreRequest,
    db: Session = Depends(get_db),
    admin: str = Depends(require_admin),
):
    """Retire la correction active et revient aux données collectées."""

    override = db.query(OfferManualOverride).filter_by(
        offer_id=offer_id
    ).with_for_update().first()

    if override is None:
        raise HTTPException(
            status_code=404,
            detail="Aucune correction manuelle active pour cette offre.",
        )

    old_values = dict(override.override_values)
    db.add(
        OfferManualOverrideHistory(
            offer_id=offer_id,
            action="restore",
            old_values=old_values,
            new_values={},
            changed_by=admin,
            reason=payload.reason,
        )
    )
    db.delete(override)
    db.commit()

    return {
        "message": "Correction retirée. Les données collectées sont de nouveau prioritaires.",
        "offer_id": offer_id,
    }
def normalize_offer_name(value: str) -> str:
    """Normalise un nom pour détecter les doublons."""

    normalized = unicodedata.normalize("NFKD", value)
    normalized = normalized.encode("ascii", "ignore").decode("ascii")
    normalized = normalized.lower()
    normalized = normalized.replace("+", " plus ")
    normalized = re.sub(r"[^a-z0-9]+", " ", normalized)

    return normalized.strip()


def find_similar_offer(db: Session, operator: str, name: str):
    """Recherche une offre identique ou très proche chez le même opérateur."""

    target = normalize_offer_name(name)

    offers = (
        db.query(Offer)
        .filter(
            Offer.operator == operator,
            Offer.is_active.is_(True),
        )
        .all()
    )

    best_match = None
    best_score = 0.0

    for offer in offers:
        if not offer.versions:
            continue

        latest_version = max(
            offer.versions,
            key=lambda version: version.version_number,
        )

        existing_name = normalize_offer_name(
            latest_version.offer_name
        )

        if not existing_name:
            continue

        score = SequenceMatcher(
            None,
            target,
            existing_name,
        ).ratio()

        if score > best_score:
            best_score = score
            best_match = (offer, latest_version)

    if best_match is None:
        return None

    if best_score >= 0.90:
        return {
            "offer": best_match[0],
            "version": best_match[1],
            "score": best_score,
            "exact": normalize_offer_name(
                best_match[1].offer_name
            ) == target,
        }

    return None

@router.post("/offers", status_code=201)
def create_manual_offer(
    payload: ManualOfferCreateRequest,
    db: Session = Depends(get_db),
    admin: str = Depends(require_admin),
):
    """Crée une nouvelle offre directement depuis l'administration."""

    operator = payload.operator.strip().upper()

    if operator not in {"YAS", "AIRTEL", "ORANGE"}:
        raise HTTPException(
            status_code=422,
            detail="Opérateur non autorisé.",
        )

    values = {
        "name": payload.name.strip(),
        "category": payload.category,
        "price_ariary": payload.price_ariary,
        "description": payload.description,
        "validity": payload.validity,
        "internet_mb": payload.internet_mb,
        "calls_minutes": payload.calls_minutes,
        "call_credit_ariary": payload.call_credit_ariary,
        "sms": payload.sms,
        "benefits": payload.benefits,
        "activation_code": payload.activation_code,
        "channel": payload.channel,
        "conditions": payload.conditions,
    }

    validate_override_values(values)

    # Vérification des offres identiques ou très proches.
    similar_offer = find_similar_offer(
        db,
        operator,
        payload.name,
    )

    if similar_offer:
        matched_name = similar_offer["version"].offer_name
        matched_id = similar_offer["offer"].id
        similarity = round(similar_offer["score"] * 100, 1)

        # Un nom identique ne peut jamais être créé une seconde fois.
        if similar_offer["exact"]:
            raise HTTPException(
                status_code=409,
                detail={
                    "code": "EXACT_DUPLICATE",
                    "message": (
                        f"Une offre portant le même nom existe déjà "
                        f"chez {operator} : {matched_name}."
                    ),
                    "offer_id": matched_id,
                },
            )

        # Un nom proche nécessite une confirmation explicite.
        if not payload.confirm_similar_name:
            raise HTTPException(
                status_code=409,
                detail={
                    "code": "SIMILAR_NAME_CONFIRMATION_REQUIRED",
                    "message": (
                        f"Une offre au nom proche existe déjà : "
                        f"{matched_name}."
                    ),
                    "offer_id": matched_id,
                    "similarity": similarity,
                },
            )

    family = {
        "internet": "data",
        "appels": "voix_sms",
        "sms": "voix_sms",
        "mixte": "mixte",
    }[payload.category]

    # Génération d'une clé interne unique.
    offer = Offer(
        operator=operator,
        offer_key=f"manual-{uuid4().hex}",
        external_id=None,
        created_manually=True,
        category=payload.category,
        family=family,
        is_active=True,
    )

    try:
        db.add(offer)
        db.flush()

        validity = payload.validity or {}
        benefits = payload.benefits or []

        version = OfferVersion(
            offer_id=offer.id,
            version_number=1,
            observation_id=None,
            offer_name=payload.name.strip(),
            description=(
                payload.description.strip()
                if payload.description
                else " | ".join(benefits) or None
            ),
            price=payload.price_ariary,
            currency="Ar",
            validity_value=validity.get("value"),
            validity_unit=validity.get("unit"),
            activation_code=payload.activation_code,
            channel=payload.channel,
        )

        db.add(version)
        db.flush()

        offer_data = values.copy()
        create_rights(version, offer_data)

        # Les conditions sont conservées même si aucun droit n'est renseigné.
        if payload.conditions:
            if version.rights:
                for right in version.rights:
                    right.conditions = payload.conditions
            else:
                version.rights.append(
                    OfferRight(
                        right_type="other",
                        quantity=None,
                        unit=None,
                        description=None,
                        conditions=payload.conditions,
                    )
                )

        db.commit()
        db.refresh(offer)

    except Exception:
        db.rollback()
        raise

    return {
        "message": "Offre créée avec succès.",
        "offer_id": offer.id,
        "operator": offer.operator,
        "name": payload.name.strip(),
        "created_manually": offer.created_manually,
        "version_number": 1,
    }

@router.get("/offers/manual")
def get_manual_offers(
    db: Session = Depends(get_db),
    admin: str = Depends(require_admin),
):
    """Liste les offres créées manuellement (corrections comprises)."""

    manual_offers = (
        db.query(Offer)
        .filter(Offer.created_manually.is_(True))
        .order_by(Offer.created_at.desc(), Offer.id.desc())
        .all()
    )

    offers = []
    for offer in manual_offers:
        latest = max(
            offer.versions,
            key=lambda version: version.version_number,
            default=None,
        )
        values = {
            "name": latest.offer_name if latest else offer.offer_key,
            "category": offer.category,
            "price_ariary": (
                float(latest.price)
                if latest and latest.price is not None
                else None
            ),
        }
        if offer.manual_override is not None:
            overrides = offer.manual_override.override_values
            values.update(
                {key: overrides[key] for key in values if key in overrides}
            )

        offers.append({
            "id": offer.id,
            "operator": offer.operator,
            "created_at": (
                offer.created_at.isoformat() if offer.created_at else None
            ),
            **values,
        })

    return {"total": len(offers), "offers": offers}


@router.post("/offers/manual/delete")
def delete_manual_offers(
    payload: ManualOfferDeleteRequest,
    db: Session = Depends(get_db),
    admin: str = Depends(require_admin),
):
    """Supprime les offres manuelles sélectionnées (tout ou rien)."""

    offer_ids = set(payload.offer_ids)

    try:
        offers = (
            db.query(Offer)
            .filter(Offer.id.in_(offer_ids))
            .order_by(Offer.id)
            .with_for_update()
            .all()
        )

        missing = sorted(offer_ids - {offer.id for offer in offers})
        if missing:
            raise HTTPException(
                status_code=404,
                detail=f"Offres introuvables : {missing}",
            )

        collected = [o.id for o in offers if not o.created_manually]
        if collected:
            raise HTTPException(
                status_code=409,
                detail=f"Offres non créées manuellement : {collected}",
            )

        for model in (
            OfferManualOverride,
            OfferManualOverrideHistory,
            OfferSourceTracking,
        ):
            db.query(model).filter(model.offer_id.in_(offer_ids)).delete(
                synchronize_session=False
            )

        # La suppression ORM des versions supprime aussi leurs droits.
        for version in db.query(OfferVersion).filter(
            OfferVersion.offer_id.in_(offer_ids)
        ):
            db.delete(version)
        db.flush()

        for offer in offers:
            db.delete(offer)

        db.commit()

    except Exception:
        db.rollback()
        raise

    return {
        "message": "Les offres sélectionnées ont été supprimées.",
        "deleted_count": len(offers),
    }
