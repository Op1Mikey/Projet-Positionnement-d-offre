
import pandas as pd
import plotly.express as px


# ==================================================
# PALETTE YAS
# ==================================================

NAVY = "#14234B"
YELLOW = "#FFD429"
LIGHT_BLUE = "#DCE6F5"

OPERATOR_COLORS = {
    "YAS": YELLOW,
    "AIRTEL": NAVY,
    "ORANGE": LIGHT_BLUE
}

CATEGORY_COLORS = [
    NAVY,
    YELLOW,
    "#526A9B",
    "#AFC1DE",
    "#E8BD35"
]


# ==================================================
# GRAPHIQUE PAR OPÉRATEUR
# ==================================================

def create_operator_chart(offers):
    """Crée un graphique comparant les offres par opérateur."""

    df = pd.DataFrame(offers)

    if df.empty or "operator" not in df.columns:
        return None

    operator_counts = (
        df.groupby("operator")
        .size()
        .reset_index(name="Nombre d'offres")
    )

    operator_order = ["YAS", "AIRTEL", "ORANGE"]

    operator_counts["operator"] = pd.Categorical(
        operator_counts["operator"],
        categories=operator_order,
        ordered=True
    )

    operator_counts = operator_counts.sort_values("operator")

    fig = px.bar(
        operator_counts,
        x="operator",
        y="Nombre d'offres",
        title="Nombre d'offres par opérateur",
        text="Nombre d'offres",
        color="operator",
        color_discrete_map=OPERATOR_COLORS,
        category_orders={"operator": operator_order},
        labels={
            "operator": "Opérateur",
            "Nombre d'offres": "Nombre d'offres"
        }
    )

    fig.update_traces(
        textposition="outside",
        marker_line_width=0
    )

    fig.update_layout(
        template="plotly_white",
        paper_bgcolor="white",
        plot_bgcolor="white",
        font=dict(
            family="Arial",
            color=NAVY
        ),
        title_font=dict(
            size=18,
            color=NAVY
        ),
        xaxis_title=None,
        yaxis_title="Nombre d'offres",
        showlegend=False,
        margin=dict(l=20, r=20, t=60, b=20),
        yaxis=dict(
            gridcolor="#E8ECF3",
            zeroline=False
        )
    )

    return fig


# ==================================================
# GRAPHIQUE PAR CATÉGORIE
# ==================================================

def create_category_chart(offers):
    """Crée un graphique circulaire des catégories."""

    df = pd.DataFrame(offers)

    if df.empty or "category" not in df.columns:
        return None

    category_counts = (
        df.groupby("category")
        .size()
        .reset_index(name="Nombre d'offres")
    )

    fig = px.pie(
        category_counts,
        names="category",
        values="Nombre d'offres",
        title="Répartition des offres par catégorie",
        hole=0.48,
        color_discrete_sequence=CATEGORY_COLORS
    )

    fig.update_traces(
        textposition="inside",
        textinfo="percent+label",
        marker=dict(
            line=dict(
                color="white",
                width=3
            )
        )
    )

    fig.update_layout(
        template="plotly_white",
        paper_bgcolor="white",
        plot_bgcolor="white",
        font=dict(
            family="Arial",
            color=NAVY
        ),
        title_font=dict(
            size=18,
            color=NAVY
        ),
        showlegend=True,
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=-0.2,
            xanchor="center",
            x=0.5
        ),
        margin=dict(l=20, r=20, t=60, b=40)
    )

    return fig
