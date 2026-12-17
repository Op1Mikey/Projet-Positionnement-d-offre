
import streamlit as st

from frontend.services.api import (
    APIError,
    check_api_health,
    get_offers,
    get_categories
)

from frontend.components.charts import (
    create_operator_chart,
    create_category_chart
)


# ==================================================
# CONFIGURATION DE LA PAGE
# ==================================================

st.set_page_config(
    page_title="Veille Télécom Madagascar",
    page_icon="📡",
    layout="wide",
    initial_sidebar_state="expanded"
)


# ==================================================
# SIDEBAR
# ==================================================

with st.sidebar:
    st.title("📡 Veille Télécom")

    st.caption("Comparaison des offres à Madagascar")

    st.divider()

    page = st.radio(
        "Navigation",
        ["Tableau de bord"],
        index=0
    )

    st.divider()

    st.caption("Version 1.0.0")


# ==================================================
# CHARGEMENT DES DONNÉES
# ==================================================

@st.cache_data(ttl=60)
def load_dashboard_data():
    offers_data = get_offers()
    categories_data = get_categories()

    return offers_data, categories_data


# ==================================================
# TABLEAU DE BORD
# ==================================================

st.title("Tableau de bord")
st.markdown(
    "Bienvenue sur votre plateforme de veille et de "
    "comparaison des offres télécoms à Madagascar."
)

try:

    # Vérification du backend
    health = check_api_health()

    if health.get("status") != "ok":
        st.error("Le backend n'est pas opérationnel.")
        st.stop()

    offers_data, categories_data = load_dashboard_data()

    offers = offers_data.get("offers", [])
    total_offers = offers_data.get("total", len(offers))

    st.success("Connexion au backend réussie.")

    # --------------------------------------------------
    # INDICATEURS PRINCIPAUX
    # --------------------------------------------------

    st.subheader("Vue générale")

    operator_order = ["YAS", "AIRTEL", "ORANGE"]

    operator_counts = {
        operator: sum(
            1 for offer in offers
            if offer.get("operator") == operator
        )
        for operator in operator_order
    }

    col1, col2, col3, col4 = st.columns(4)

    col1.metric(
        "Total des offres",
        total_offers
    )

    col2.metric(
        "YAS",
        operator_counts["YAS"]
    )

    col3.metric(
        "Airtel",
        operator_counts["AIRTEL"]
    )

    col4.metric(
        "Orange",
        operator_counts["ORANGE"]
    )

    st.divider()

    # --------------------------------------------------
    # GRAPHIQUES
    # --------------------------------------------------

    st.subheader("Analyse des offres")

    chart_col1, chart_col2 = st.columns(2)

    with chart_col1:

        operator_chart = create_operator_chart(offers)

        if operator_chart:
            st.plotly_chart(
                operator_chart,
                use_container_width=True
            )
        else:
            st.info("Aucune donnée disponible par opérateur.")

    with chart_col2:

        category_chart = create_category_chart(offers)

        if category_chart:
            st.plotly_chart(
                category_chart,
                use_container_width=True
            )
        else:
            st.info("Aucune donnée disponible par catégorie.")

    # --------------------------------------------------
    # INFORMATIONS COMPLÉMENTAIRES
    # --------------------------------------------------

    st.divider()

    st.subheader("Données disponibles")

    info_col1, info_col2 = st.columns(2)

    info_col1.metric(
        "Catégories disponibles",
        categories_data.get("total", 0)
    )

    info_col2.metric(
        "Familles disponibles",
        categories_data.get("total_families", 0)
    )

except APIError as error:
    st.error(str(error))

except Exception as error:
    st.error(
        "Une erreur inattendue est survenue "
        "lors du chargement du tableau de bord."
    )
    st.exception(error)
