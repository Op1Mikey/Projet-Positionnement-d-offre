
import streamlit as st
import pandas as pd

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
# IDENTITÉ VISUELLE YAS
# ==================================================

st.markdown(
    """
    <style>
    /* Palette générale */
    :root {
        --yas-navy: #14234B;
        --yas-yellow: #FFD429;
        --yas-white: #FFFFFF;
        --yas-grey: #F3F5FA;
    }

    /* Fond principal */
    .stApp {
        background-color: var(--yas-white);
        color: var(--yas-navy);
    }

    [data-testid="stHeader"] {
        background-color: #FFFFFF;
    }

    /* Titres */
    h1, h2, h3 {
        color: var(--yas-navy) !important;
        font-weight: 700 !important;
    }

    /* Barre latérale */
    [data-testid="stSidebar"] {
        background-color: var(--yas-navy);
    }

    [data-testid="stSidebar"] * {
        color: #FFFFFF;
    }

    [data-testid="stSidebar"] [data-testid="stRadio"] label {
        color: #FFFFFF !important;
    }

    /* Cartes métriques */
    [data-testid="stMetric"] {
        background-color: var(--yas-grey);
        border-left: 5px solid var(--yas-yellow);
        padding: 18px;
        border-radius: 12px;
    }

    [data-testid="stMetricLabel"] {
        color: #526078;
    }

    [data-testid="stMetricValue"] {
        color: var(--yas-navy);
        font-weight: 700;
    }

    /* Boutons */
    .stButton > button {
        background-color: var(--yas-navy);
        color: #FFFFFF;
        border: 2px solid var(--yas-navy);
        border-radius: 8px;
        font-weight: 600;
        transition: 0.2s;
    }

    .stButton > button:hover {
        background-color: var(--yas-yellow);
        color: var(--yas-navy);
        border-color: var(--yas-yellow);
    }

    /* Champs de saisie */
    [data-baseweb="select"] > div,
    [data-baseweb="input"] > div {
        border-radius: 8px;
        border-color: #D9DEE8;
    }

    /* Tableaux */
    [data-testid="stDataFrame"] {
        border: 1px solid #E0E4ED;
        border-radius: 10px;
    }

    /* Séparateurs */
    hr {
        border-color: #E5E9F0;
    }

    </style>
    """,
    unsafe_allow_html=True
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
    """Charge les offres et les catégories depuis l'API."""

    offers_data = get_offers()
    categories_data = get_categories()

    return offers_data, categories_data


# ==================================================
# FONCTIONS UTILITAIRES
# ==================================================

def format_validity(validity):
    """Formate la durée de validité d'une offre."""

    if not isinstance(validity, dict):
        return "Non précisée"

    value = validity.get("value")
    unit = validity.get("unit")

    if value is None:
        return "Non précisée"

    return f"{value} {unit or ''}".strip()


def prepare_offer_table(offers):
    """Prépare les offres pour leur affichage dans un tableau."""

    rows = []

    for offer in offers:
        rows.append({
            "Opérateur": offer.get("operator"),
            "Offre": offer.get("name"),
            "Catégorie": offer.get("category"),
            "Famille": offer.get("family"),
            "Prix (Ar)": offer.get("price_ariary"),
            "Internet (Mo)": offer.get("internet_mb"),
            "Appels (min)": offer.get("calls_minutes"),
            "Validité": format_validity(
                offer.get("validity")
            )
        })

    return pd.DataFrame(rows)


# ==================================================
# TITRE DU TABLEAU DE BORD
# ==================================================

st.title("Tableau de bord")

st.markdown(
    "Bienvenue sur votre plateforme de veille et de "
    "comparaison des offres télécoms à Madagascar."
)


# ==================================================
# CHARGEMENT ET AFFICHAGE
# ==================================================

try:

    # --------------------------------------------------
    # VÉRIFICATION DU BACKEND
    # --------------------------------------------------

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
    # FILTRES ET RECHERCHE
    # --------------------------------------------------

    st.subheader("Explorer les offres")

    filter_col1, filter_col2, filter_col3 = st.columns(3)

    operators = ["Tous"] + operator_order

    categories = categories_data.get("categories", [])

    category_options = ["Toutes"] + sorted(categories)

    with filter_col1:
        selected_operator = st.selectbox(
            "Filtrer par opérateur",
            operators
        )

    with filter_col2:
        selected_category = st.selectbox(
            "Filtrer par catégorie",
            category_options
        )

    with filter_col3:
        search_name = st.text_input(
            "Rechercher une offre",
            placeholder="Exemple : First..."
        )

    # Bouton d'actualisation
    if st.button(
        "🔄 Actualiser les données",
        use_container_width=False
    ):
        load_dashboard_data.clear()
        st.rerun()

    # --------------------------------------------------
    # APPLICATION DES FILTRES
    # --------------------------------------------------

    filtered_offers = offers.copy()

    if selected_operator != "Tous":
        filtered_offers = [
            offer for offer in filtered_offers
            if offer.get("operator") == selected_operator
        ]

    if selected_category != "Toutes":
        filtered_offers = [
            offer for offer in filtered_offers
            if offer.get("category") == selected_category
        ]

    if search_name.strip():
        search = search_name.strip().casefold()

        filtered_offers = [
            offer for offer in filtered_offers
            if search in str(
                offer.get("name") or ""
            ).casefold()
        ]

    st.caption(
        f"{len(filtered_offers)} offre(s) trouvée(s) "
        f"sur {total_offers} offre(s) disponibles."
    )

    st.divider()

    # --------------------------------------------------
    # GRAPHIQUES
    # --------------------------------------------------

    st.subheader("Analyse des offres filtrées")

    chart_col1, chart_col2 = st.columns(2)

    with chart_col1:

        operator_chart = create_operator_chart(
            filtered_offers
        )

        if operator_chart is not None:
            st.plotly_chart(
                operator_chart,
                use_container_width=True
            )
        else:
            st.info(
                "Aucune donnée disponible par opérateur."
            )

    with chart_col2:

        category_chart = create_category_chart(
            filtered_offers
        )

        if category_chart is not None:
            st.plotly_chart(
                category_chart,
                use_container_width=True
            )
        else:
            st.info(
                "Aucune donnée disponible par catégorie."
            )

    st.divider()

    # --------------------------------------------------
    # TABLEAU DÉTAILLÉ DES OFFRES
    # --------------------------------------------------

    st.subheader("Liste détaillée des offres")

    if filtered_offers:

        offers_df = prepare_offer_table(
            filtered_offers
        )

        st.dataframe(
            offers_df,
            use_container_width=True,
            hide_index=True
        )

    else:
        st.warning(
            "Aucune offre ne correspond aux filtres sélectionnés."
        )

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


# ==================================================
# GESTION DES ERREURS
# ==================================================

except APIError as error:
    st.error(str(error))

except Exception as error:
    st.error(
        "Une erreur inattendue est survenue "
        "lors du chargement du tableau de bord."
    )

    st.exception(error)
