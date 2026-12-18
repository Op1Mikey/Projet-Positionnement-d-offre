"""Routes protégées de correction et d'audit des offres."""

import math
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.admin_auth import require_admin
from app.database.connection import get_db
from app.database.models import (
    Offer,
    OfferManualOverride,
    OfferManualOverrideHistory,
)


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

    if "sms" in values:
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
