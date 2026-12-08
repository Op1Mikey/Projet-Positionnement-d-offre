import sys
from collections import defaultdict
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.database.connection import engine
from app.database.models import Offer, OfferVersion, OfferRight

from app.database.import_offers import (
    load_offers,
    get_source_info,
    generate_offer_key,
    generate_hash,
)


APPLY_CHANGES = "--apply" in sys.argv

EXPECTED_COUNTS = {
    "AIRTEL": 17,
    "ORANGE": 27,
    "YAS": 27,
}


def is_numeric(value):
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and value >= 0
    )


def prepare_offer_payloads():
    """Associe chaque offre JSON à sa clé stable PostgreSQL."""

    offers = load_offers()

    if len(offers) != 71:
        raise ValueError(
            f"71 offres attendues, {len(offers)} trouvées."
        )

    grouped = defaultdict(list)

    for offer_data in offers:
        grouped[get_source_info(offer_data)].append(offer_data)

    used_keys = defaultdict(set)
    payloads = {}

    for source_info, source_offers in grouped.items():

        operator = source_info[0]

        for offer_data in source_offers:

            key = generate_offer_key(
                offer_data["name"],
                operator,
                used_keys
            )

            db_key = (operator, key)

            if db_key in payloads:
                raise ValueError(f"Doublon JSON : {db_key}")

            payloads[db_key] = offer_data

    counts = defaultdict(int)

    for operator, key in payloads:
        counts[operator] += 1

    if dict(counts) != EXPECTED_COUNTS:
        raise ValueError(
            f"Répartition JSON incorrecte : {dict(counts)}"
        )

    return payloads


def update_offer_metrics():

    print("\n========== SYNCHRONISATION DES INDICATEURS ==========\n")

    if APPLY_CHANGES:
        print("MODE : APPLICATION")
    else:
        print("MODE : SIMULATION (AUCUNE MODIFICATION)")

    payloads = prepare_offer_payloads()

    internet_updates = 0
    observation_updates = 0

    with Session(engine) as session:

        with session.begin():

            db_offers = session.scalars(
                select(Offer).options(
                    selectinload(Offer.versions).selectinload(
                        OfferVersion.observation
                    ),
                    selectinload(Offer.versions).selectinload(
                        OfferVersion.rights
                    )
                )
            ).all()

            db_by_key = {
                (offer.operator, offer.offer_key): offer
                for offer in db_offers
            }

            missing = set(payloads) - set(db_by_key)
            extra = set(db_by_key) - set(payloads)

            if missing or extra:
                raise ValueError(
                    f"Correspondances incorrectes. "
                    f"Manquantes : {missing}, supplémentaires : {extra}"
                )

            if len(db_offers) != 71:
                raise ValueError(
                    f"71 offres attendues en base, {len(db_offers)} trouvées."
                )

            plans = []

            for key, offer in db_by_key.items():

                if len(offer.versions) != 1:
                    raise ValueError(
                        f"Une seule version attendue pour {key}, "
                        f"{len(offer.versions)} trouvée(s)."
                    )

                version = offer.versions[0]

                observation = version.observation

                if observation is None:
                    raise ValueError(
                        f"Observation absente pour {key}"
                    )

                payload = payloads[key]
                internet_mb = payload.get("internet_mb")

                if internet_mb is not None and not is_numeric(internet_mb):
                    raise ValueError(
                        f"Volume Internet invalide pour {key}"
                    )

                # Vérification des droits Internet existants
                existing_rights = [
                    right
                    for right in version.rights
                    if right.right_type == "internet"
                ]

                actual = sorted(
                    (
                        Decimal(str(right.quantity)),
                        right.unit,
                        right.description
                    )
                    for right in existing_rights
                )

                expected = []

                if internet_mb is not None:
                    expected = [
                        (
                            Decimal(str(internet_mb)),
                            "MB",
                            "Volume Internet"
                        )
                    ]

                internet_changed = actual != expected

                # Actualisation du JSON brut et de son empreinte
                new_hash = generate_hash(payload)

                observation_changed = (
                    observation.raw_payload != payload
                    or observation.content_hash != new_hash
                )

                if internet_changed:
                    internet_updates += 1

                if observation_changed:
                    observation_updates += 1

                plans.append({
                    "key": key,
                    "version": version,
                    "observation": observation,
                    "payload": payload,
                    "new_hash": new_hash,
                    "internet_mb": internet_mb,
                    "internet_changed": internet_changed,
                    "observation_changed": observation_changed,
                })

            # Affichage du diagnostic
            print("Offres vérifiées :", len(plans))
            print("Droits Internet à actualiser :", internet_updates)
            print("Observations à actualiser :", observation_updates)

            print("\nDétails des droits Internet à modifier :")

            for plan in plans:
                if plan["internet_changed"]:
                    print(
                        f"{plan['key']} | "
                        f"Nouveau volume : "
                        f"{plan['internet_mb']} MB"
                    )

            if APPLY_CHANGES:

                for plan in plans:

                    version = plan["version"]
                    observation = plan["observation"]

                    # Actualisation de l'observation brute
                    if plan["observation_changed"]:
                        observation.raw_payload = plan["payload"]
                        observation.content_hash = plan["new_hash"]

                    # Actualisation des seuls droits Internet
                    if plan["internet_changed"]:

                        version.rights = [
                            right
                            for right in version.rights
                            if right.right_type != "internet"
                        ]

                        internet_mb = plan["internet_mb"]

                        if internet_mb is not None:
                            version.rights.append(
                                OfferRight(
                                    right_type="internet",
                                    quantity=internet_mb,
                                    unit="MB",
                                    description="Volume Internet"
                                )
                            )

                session.flush()

                print("\nSynchronisation appliquée.")

            else:
                print("\nSimulation terminée.")
                print("Aucune donnée PostgreSQL modifiée.")
                print(
                    "\nPour appliquer : "
                    "python -m app.database.update_offer_metrics --apply"
                )


if __name__ == "__main__":
    update_offer_metrics()