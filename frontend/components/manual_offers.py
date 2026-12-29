"""Gestion et suppression sélective des offres créées manuellement."""
import pandas as pd
import streamlit as st

from frontend.services.api import (
    APIError,
    delete_manual_offers,
    get_manual_offers,
)

def _cancel_confirmation():
    st.session_state.pop("manual_delete_pending", None)


def render_manual_offers(token, on_deleted=None):
    """Affiche le tableau de sélection et la confirmation de suppression."""
    message = st.session_state.pop("manual_delete_success", None)
    if message:
        st.success(message)

    try:
        offers = get_manual_offers(token).get("offers", [])
    except APIError as exc:
        st.error(f"Impossible de récupérer les offres manuelles : {exc}")
        return

    if not offers:
        st.info("Aucune offre créée manuellement.")
        return

    table = pd.DataFrame(
        {
            "Nom": [o["name"] for o in offers],
            "Opérateur": [o["operator"] for o in offers],
            "Catégorie": [o["category"] for o in offers],
            "Prix (Ar)": [o.get("price_ariary") for o in offers],
            "Créée le": [(o.get("created_at") or "")[:10] for o in offers],
        }
    )
    # La clé suit la liste affichée : si elle change, la sélection est
    # remise à zéro et ne peut pas pointer vers une autre ligne.
    ids = "-".join(str(o["id"]) for o in offers)
    event = st.dataframe(
        table,
        key=f"manual_table_{ids}",
        hide_index=True,
        height=min(38 + 35 * len(offers), 248),
        column_config={
            "Nom": st.column_config.TextColumn(width="large"),
            "Prix (Ar)": st.column_config.NumberColumn(format="localized"),
        },
        on_select="rerun",
        selection_mode="multi-row",
    )
    selected = [offers[row]["id"] for row in event.selection.rows]

    if st.session_state.get("manual_delete_pending") != selected:
        _cancel_confirmation()

    st.caption(
        f"{len(selected)} sur {len(offers)} offre(s) sélectionnée(s). "
        "La case d'en-tête sélectionne tout."
    )

    if st.button(
        "Supprimer la sélection",
        key="manual_delete_button",
        disabled=not selected,
    ):
        st.session_state["manual_delete_pending"] = selected

    pending = st.session_state.get("manual_delete_pending")
    if not pending:
        return

    st.warning(f"Supprimer définitivement {len(pending)} offre(s) ?")
    confirm, cancel = st.columns(2)
    cancel.button("Annuler", key="manual_delete_cancel",
                  on_click=_cancel_confirmation)

    if confirm.button("Confirmer la suppression", key="manual_delete_confirm"):
        try:
            result = delete_manual_offers(pending, token)
        except APIError as exc:
            st.error(f"Suppression impossible : {exc}")
            return

        _cancel_confirmation()
        st.session_state["manual_delete_success"] = (
            f"{result.get('deleted_count', 0)} offre(s) supprimée(s)."
        )
        if on_deleted:
            on_deleted()
        st.rerun()
