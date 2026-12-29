"""Construction du tableau comparatif des offres sélectionnées."""

import pandas as pd

SMS_LABELS = {
    "same_network": "SMS même réseau",
    "other_networks": "SMS autres réseaux",
    "all_networks": "SMS tous réseaux",
    "unspecified": "SMS (réseau non précisé)",
}

# Lignes toujours affichées, même sans aucune valeur
ALWAYS_SHOWN = {"Prix (Ar)", "Internet (Mo)", "Appels (min)", "Validité"}


def _text(value):
    if value is None or value == "":
        return "–"
    if isinstance(value, (int, float)):
        if float(value).is_integer():
            return f"{int(value):,}".replace(",", " ")
        return f"{value:,.1f}".replace(",", " ").replace(".", ",")
    return str(value)

def _unit_price_text(value):
    if value is None or value == "":
        return "–"

    if isinstance(value, (int, float)):
        formatted = f"{value:,.4f}".rstrip("0").rstrip(".")
        return formatted.replace(",", " ").replace(".", ",")

    return str(value)


def _details(offer):
    validity = offer.get("validity") or {}
    sms = offer.get("sms") or {}
    metrics = offer.get("calculated_metrics") or {}
    duration = None

    if validity.get("value") is not None:
        duration = f"{validity['value']} {validity.get('unit') or ''}".strip()

    return {
        "Opérateur": offer.get("operator"),
        "Offre": offer.get("name"),
        "Catégorie": offer.get("category"),
        "Famille": offer.get("family"),
        "Sous-catégorie": offer.get("subcategory"),
        "Prix (Ar)": offer.get("price_ariary"),
        "Internet (Mo)": offer.get("internet_mb"),
        "Appels (min)": offer.get("calls_minutes"),
        "Prix par minute (Ar/min)": metrics.get(
            "price_per_minute_ariary"
        ),
        "Prix par SMS connu (Ar/SMS)": metrics.get(
            "price_per_sms_known_ariary"
        ),
        "Crédit d'appel (Ar)": offer.get("call_credit_ariary"),
        **{label: sms.get(field) for field, label in SMS_LABELS.items()},
        "Validité": duration,
        "Code d'activation": offer.get("activation_code"),
        "Avantages": " | ".join(offer.get("benefits") or []),
    }


def build_comparison_table(offers):
    """Une ligne par caractéristique, une colonne par offre."""

    columns = {}

    for number, offer in enumerate(offers, start=1):
        details = _details(offer)
        header = f"{number}. {offer.get('operator')} · {offer.get('name')}"
        columns[header] = {
            key: (
                _unit_price_text(value)
                if key in {
                    "Prix par minute (Ar/min)",
                    "Prix par SMS connu (Ar/SMS)"
                }
                else _text(value)
            )
            for key, value in details.items()
        }

    table = pd.DataFrame(columns)

    keep = [
        label in ALWAYS_SHOWN or any(table.loc[label] != "–")
        for label in table.index
    ]

    return table[keep].rename_axis("Caractéristique").reset_index()