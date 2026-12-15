
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Literal


CollectionStatus = Literal["success", "partial", "failed"]


@dataclass
class CollectionResult:
    operator: str
    source_name: str
    status: CollectionStatus
    offers_found: int = 0
    collected_at: datetime = field(
        default_factory=lambda: datetime.now(timezone.utc)
    )
    error_message: str | None = None
    empty_result_confirmed: bool = False

    def to_dict(self):
        return {
            "operator": self.operator,
            "source_name": self.source_name,
            "status": self.status,
            "offers_found": self.offers_found,
            "collected_at": self.collected_at.isoformat(),
            "error_message": self.error_message,
            "empty_result_confirmed": self.empty_result_confirmed,
        }

    def validate(self):
        if self.status not in ("success", "partial", "failed"):
            raise ValueError(f"Statut invalide : {self.status}")

        if self.offers_found < 0:
            raise ValueError("Le nombre d'offres ne peut pas être négatif")

        if self.status == "failed" and not self.error_message:
            raise ValueError("Une collecte échouée doit préciser son erreur")

        if (self.status == "success" and self.offers_found == 0 and not self.empty_result_confirmed):
            raise ValueError("Une collecte vide doit être explicitement confirmée")