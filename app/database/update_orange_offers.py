
import sys
from collections import defaultdict

from sqlalchemy import select, delete, desc
from sqlalchemy.orm import Session

from app.database.connection import engine
from app.database.models import Offer, OfferVersion, OfferRight

from app.database.import_offers import (
    load_offers,
    get_source_info,
    generate_offer_key
)


# ============================================================
# CONFIGURATION
# ============================================================

APPLY_CHANGES = "--apply" in sys.argv


# ============================================================
# VALIDATION
# ============================================================

def is_numeric(value):
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and value >= 0
    )


# ============================================================
# RECONSTRUCTION DES CLÉS
# ============================================================

def prepare_orange_offers():

    offers = load_offers()

    grouped_offers = defaultdict(list)

    for offer in offers:
        source_info = get_source_info(offer)
        grouped_offers[source_info].append(offer)

    used_keys = defaultdict(set)
    orange_offers = {}

    # Reproduire exactement l'ordre de l'importation initiale
    for source_info, source_offers in grouped_offers.items():

        operator = source_info[0]

        for offer_data in source_offers:

            key = generate_offer_key(
                offer_data["name"],
                operator,
                used_keys
            )

            if operator == "ORANGE":
                orange_offers[key] = offer_data

    return orange_offers


# ============================================================
# SYNCHRONISATION
# ============================================================

def update_orange_offers():

    print("\n========== SYNCHRONISATION ORANGE ==========\n")

    if APPLY_CHANGES:
        print("MODE : APPLICATION DES MODIFICATIONS")
    else:
        print("MODE : SIMULATION (AUCUNE MODIFICATION)")

    json_offers = prepare_orange_offers()

    if len(json_offers) != 27:
        raise ValueError(
            f"27 offres attendues, {len(json_offers)} trouvées."
        )

    updated = 0
    internet_updated = 0
    internet_without_data = 0

    with Session(engine) as session:

        with session.begin():

            # Récupération des offres Orange
            db_offers = session.scalars(
                select(Offer).where(
                    Offer.operator == "ORANGE"
                )
            ).all()

            db_by_key = {
                offer.offer_key: offer
                for offer in db_offers
            }

            # Vérification des correspondances
            missing = set(json_offers) - set(db_by_key)
            extra = set(db_by_key) - set(json_offers)

            if missing or extra:
                raise ValueError(
                    f"Correspondance incorrecte. "
                    f"Manquantes : {missing}, "
                    f"Supplémentaires : {extra}"
                )

            if len(db_offers) != 27:
                raise ValueError(
                    f"27 offres Orange attendues en base, "
                    f"{len(db_offers)} trouvées."
                )

            # Préparation des modifications
            plans = []

            for key, offer_data in json_offers.items():

                offer = db_by_key[key]

                # Récupérer la version la plus récente
                version = session.scalar(
                    select(OfferVersion)
                    .where(
                        OfferVersion.offer_id == offer.id
                    )
                    .order_by(
                        desc(OfferVersion.version_number)
                    )
                    .limit(1)
                )

                if version is None:
                    raise ValueError(
                        f"Version absente pour {offer_data['name']}"
                    )

                validity = offer_data.get("validity") or {}

                validity_value = validity.get("value")
                validity_unit = validity.get("unit")

                # Vérifier la validité
                if not is_numeric(validity_value):
                    raise ValueError(
                        f"Validité incorrecte : {offer_data['name']}"
                    )

                if validity_unit not in ("days", "hours"):
                    raise ValueError(
                        f"Unité incorrecte : {offer_data['name']}"
                    )

                # Vérifier le code USSD
                activation_code = offer_data.get("activation_code")

                if activation_code is not None:
                    if not isinstance(activation_code, str):
                        raise ValueError(
                            f"Code USSD incorrect : {offer_data['name']}"
                        )

                    activation_code = activation_code.strip() or None

                # Vérifier le volume Internet
                internet_mb = offer_data.get("internet_mb")

                if internet_mb is not None and not is_numeric(internet_mb):
                    raise ValueError(
                        f"Volume Internet incorrect : {offer_data['name']}"
                    )

                plans.append({
                    "key": key,
                    "name": offer_data["name"],
                    "version": version,
                    "validity_value": validity_value,
                    "validity_unit": validity_unit,
                    "activation_code": activation_code,
                    "internet_mb": internet_mb
                })

            # Toutes les validations sont terminées.
            print(f"\nOffres vérifiées : {len(plans)}")

            for plan in plans:

                print(
                    f"{plan['name']} | "
                    f"Validité : {plan['validity_value']} "
                    f"{plan['validity_unit']} | "
                    f"USSD : {plan['activation_code'] or 'Non disponible'} | "
                    f"Internet : "
                    f"{plan['internet_mb'] if plan['internet_mb'] is not None else 'Non renseigné'} MB"
                )

            if APPLY_CHANGES:

                for plan in plans:

                    version = plan["version"]

                    # Mise à jour de la validité
                    version.validity_value = plan["validity_value"]
                    version.validity_unit = plan["validity_unit"]

                    # Mise à jour du code USSD
                    version.activation_code = plan["activation_code"]

                    updated += 1

                    # Mise à jour du droit Internet uniquement
                    # lorsque le JSON contient une valeur numérique.
                    internet_mb = plan["internet_mb"]

                    if internet_mb is not None:

                        # Supprimer les anciens droits Internet
                        # de cette version uniquement.
                        session.execute(
                            delete(OfferRight).where(
                                OfferRight.offer_version_id == version.id,
                                OfferRight.right_type == "internet"
                            )
                        )

                        # Enregistrer le volume actualisé
                        session.add(
                            OfferRight(
                                offer_version_id=version.id,
                                right_type="internet",
                                quantity=internet_mb,
                                unit="MB",
                                description="Volume Internet"
                            )
                        )

                        internet_updated += 1

                    else:
                        internet_without_data += 1

                session.flush()

    print("\n========== RÉCAPITULATIF ==========\n")

    if APPLY_CHANGES:
        print("Versions mises à jour :", updated)
        print("Volumes Internet actualisés :", internet_updated)
        print("Offres sans volume Internet renseigné :", internet_without_data)
        print("\nSynchronisation terminée avec succès.")

    else:
        print("Offres contrôlées :", len(json_offers))
        print("\nSimulation terminée.")
        print("Aucune donnée PostgreSQL n'a été modifiée.")
        print("\nPour appliquer les changements :")
        print("python -m app.database.update_orange_offers --apply")


# ============================================================
# POINT D'ENTRÉE
# ============================================================

if __name__ == "__main__":
    update_orange_offers()
