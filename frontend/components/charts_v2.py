import pandas as pd
import plotly.express as px
import plotly.graph_objects as go


# ==================================================
# IDENTITÉ VISUELLE (palette du modèle)
# ==================================================

NAVY = "#102B5C"
BLUE = "#244A83"
YELLOW = "#FFD52A"
TEXT = "#172B4D"
PINK = "#D4609A"

# Dégradé de bleus utilisé dans le modèle (du plus foncé au plus clair)
BLUES = ["#0B2A8A", "#1E4FC2", "#3E8EF0", "#8CC4F7", "#C9E3FB"]
# Barres rouges / roses du "Top 5 Outlet"
REDS = ["#F4A3A3", "#E67E7E", "#F25C5C", "#E04545", "#C94040"]

OPERATOR_ORDER = ["YAS", "AIRTEL", "ORANGE"]

OPERATOR_COLORS = {
    "YAS": YELLOW,
    "AIRTEL": "#1E4FC2",
    "ORANGE": "#F28C28",
}

CATEGORY_COLORS = BLUES[:3] + [PINK, "#B8B8B8", "#7A88C9", "#8CC4F7"]


# ==================================================
# OUTILS COMMUNS
# ==================================================

def _to_df(offers):
    """Construit un DataFrame avec des colonnes numériques propres."""

    df = pd.DataFrame(offers)

    if df.empty:
        return df

    for col in ("price_ariary", "internet_mb", "calls_minutes"):
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    return df


def style_chart(fig, title, height=340):
    """Style commun : titre à gauche, fond transparent, police sobre."""

    fig.update_layout(
        title=dict(
            text=title,
            x=0.02,
            xanchor="left",
            font=dict(size=15, color=NAVY, family="Segoe UI, Arial"),
        ),
        template="plotly_white",
        height=height,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Segoe UI, Arial", color=TEXT, size=12),
        margin=dict(l=20, r=20, t=55, b=25),
        hoverlabel=dict(bgcolor=NAVY, font_color="white"),
        legend=dict(font=dict(color=TEXT)),
    )

    # Textes des axes toujours en bleu foncé (lisibles sur fond blanc)
    axis_text = dict(
        tickfont=dict(color=TEXT),
        title_font=dict(color=NAVY),
    )
    fig.update_xaxes(**axis_text)
    fig.update_yaxes(**axis_text)

    return fig


# ==================================================
# RÉPARTITION PAR OPÉRATEUR  (≈ "Prospect By Fleet")
# ==================================================

def create_operator_chart(offers):
    """Camembert : part de chaque opérateur dans les offres."""

    df = _to_df(offers)

    if df.empty or "operator" not in df.columns:
        return None

    counts = (
        df.groupby("operator")
        .size()
        .reset_index(name="Nombre d'offres")
    )

    fig = px.pie(
        counts,
        names="operator",
        values="Nombre d'offres",
        color="operator",
        color_discrete_map=OPERATOR_COLORS,
        category_orders={"operator": OPERATOR_ORDER},
    )

    fig.update_traces(
        sort=False,
        textposition="outside",
        textinfo="percent",
        textfont=dict(color=NAVY, size=13),
        marker=dict(line=dict(color="white", width=2)),
    )

    fig.update_layout(
        showlegend=True,
        legend=dict(
            orientation="v",
            yanchor="middle",
            y=0.5,
            xanchor="left",
            x=1.0,
            font=dict(size=11),
        ),
    )

    return style_chart(fig, "Offres par opérateur")


# ==================================================
# RÉPARTITION PAR CATÉGORIE  (≈ "Prospect By Source")
# ==================================================

def create_category_chart(offers):
    """Camembert : répartition des offres par catégorie."""

    df = _to_df(offers)

    if df.empty or "category" not in df.columns:
        return None

    counts = (
        df.assign(category=df["category"].fillna("Non classée"))
        .groupby("category")
        .size()
        .reset_index(name="Nombre d'offres")
    )

    fig = px.pie(
        counts,
        names="category",
        values="Nombre d'offres",
        color_discrete_sequence=CATEGORY_COLORS,
    )

    fig.update_traces(
        textposition="outside",
        textinfo="percent",
        textfont=dict(color=NAVY, size=13),
        marker=dict(line=dict(color="white", width=2)),
    )

    fig.update_layout(
        showlegend=True,
        legend=dict(
            orientation="v",
            yanchor="middle",
            y=0.5,
            xanchor="left",
            x=1.0,
            font=dict(size=11),
        ),
    )

    return style_chart(fig, "Répartition par catégorie")


# ==================================================
# COMPARAISON DES PRIX  (barres horizontales)
# ==================================================

def _unique_labels(df):
    """Libellés « offre · opérateur » uniques, pour éviter les barres superposées."""

    names = df["name"] if "name" in df.columns else pd.Series(None, index=df.index)
    names = names.fillna("").astype(str).str.strip().replace("", "Offre")
    short = names.where(names.str.len() <= 40, names.str[:39] + "…")
    labels = short + " · " + df["operator"]

    # Homonymes : on précise le volume, puis un numéro si nécessaire.
    duplicated = labels.duplicated(keep=False)
    volumes = df["internet_mb"].map(lambda v: f" ({v:,.0f} Mo)".replace(",", " "))
    labels = labels.where(~duplicated, labels + volumes)

    rank = labels.groupby(labels).cumcount()
    labels = labels.where(rank == 0, labels + " #" + (rank + 1).astype(str))

    return names, labels


def create_price_trend_chart(offers, limit=15):
    """Barres horizontales : prix des offres Internet, triées par prix croissant.

    Seules les ``limit`` offres les moins chères sont affichées
    (``None`` pour les afficher toutes).
    """

    raw_df = pd.DataFrame(offers)

    needed = {"operator", "price_ariary", "internet_mb"}

    if raw_df.empty or not needed.issubset(raw_df.columns):
        return None

    invalid_volume = (
        raw_df["internet_mb"].notna()
        & pd.to_numeric(
            raw_df["internet_mb"],
            errors="coerce",
        ).isna()
    )

    df = _to_df(offers)

    valid_price = (
        df["price_ariary"].gt(0)
        & df["price_ariary"].lt(float("inf"))
    )

    volume_missing = (
        df["internet_mb"].isna()
        & ~invalid_volume
    )

    numeric_volume = pd.to_numeric(
        df["internet_mb"],
        errors="coerce",
    )

    valid_volume = (
        volume_missing
        | (
            numeric_volume.notna()
            & numeric_volume.gt(0)
            & numeric_volume.lt(float("inf"))
        )
    )

    valid = (
        valid_price
        & valid_volume
        & df["operator"].isin(OPERATOR_ORDER)
    )

    df = df[valid].copy()

    if df.empty:
        return None

    df = df.sort_values("price_ariary", kind="stable").reset_index(drop=True)
    if limit is not None:
        df = df.head(limit)

    names, labels = _unique_labels(df)
    df = df.assign(full_name=names, label=labels)

    fig = go.Figure()

    for operator in OPERATOR_ORDER:
        part = df[df["operator"] == operator]

        if part.empty:
            continue

        customdata = part[
            ["full_name", "operator", "internet_mb"]
        ].astype(object)

        customdata["internet_mb"] = customdata["internet_mb"].where(
            customdata["internet_mb"].notna(),
            "Non renseigné",
        )

        fig.add_trace(
            go.Bar(
                x=part["price_ariary"],
                y=part["label"],
                orientation="h",
                name=operator,
                marker=dict(color=OPERATOR_COLORS[operator]),
                text=[f"{v:,.0f} Ar".replace(",", " ") for v in part["price_ariary"]],
                textposition="outside",
                textfont=dict(size=11),
                cliponaxis=False,
                customdata=customdata,
                hovertemplate=(
                    "<b>%{customdata[0]}</b><br>"
                    "Opérateur : %{customdata[1]}<br>"
                    "Prix : %{x:,.0f} Ar<br>"
                    "Internet : %{customdata[2]} Mo<extra></extra>"
                ),
            )
        )

    fig.update_layout(
        barmode="overlay",
        bargap=0.3,
        xaxis=dict(
            title="Prix (Ar)",
            gridcolor="#E8EDF4",
            zeroline=False,
        ),
        yaxis=dict(
            categoryorder="array",
            categoryarray=df["label"].tolist(),
            autorange=True,
            automargin=True,
            tickfont=dict(size=10),
        ),
    )

    height = max(360, 28 * len(df) + 130)

    fig = style_chart(
        fig,
        "Comparaison des prix des offres Internet",
        height=height,
    )

    # Légende repérée par rapport à toute la figure : elle reste sur une ligne,
    # sous le titre, même sur un écran étroit.
    fig.update_layout(
        margin=dict(l=20, r=80, t=80, b=40),
        legend=dict(
            orientation="h",
            xref="container",
            x=0.02,
            xanchor="left",
            yref="container",
            y=1 - 42 / height,
            yanchor="top",
            font=dict(size=11),
        ),
    )

    return fig


# ==================================================
# TREEMAP  (≈ "Prospect By Model")
# ==================================================

def create_treemap_chart(offers):
    """Treemap catégorie > opérateur, nuances de bleu."""

    df = _to_df(offers)

    if df.empty or not {"category", "operator"}.issubset(df.columns):
        return None

    counts = (
        df.assign(category=df["category"].fillna("Non classée"))
        .groupby(["category", "operator"])
        .size()
        .reset_index(name="Offres")
    )

    fig = px.treemap(
        counts,
        path=["category", "operator"],
        values="Offres",
        color="Offres",
        color_continuous_scale=["#5FA8F2", "#1E4FC2", "#0B2A8A"],
    )

    fig.update_traces(
        marker=dict(line=dict(color="white", width=2)),
        textfont=dict(color="white", size=12),
        pathbar=dict(visible=False),
        root_color="rgba(0,0,0,0)",
    )

    fig.update_layout(
        coloraxis_colorbar=dict(
            orientation="h",
            thickness=8,
            len=0.45,
            y=-0.08,
            title=None,
            tickfont=dict(size=9, color=TEXT),
        )
    )

    return style_chart(fig, "Catégories et opérateurs")


# ==================================================
# TOP 5  (≈ "TOP 5 Salesman" / "TOP 5 Outlet")
# ==================================================

def _top_chart(offers, column, ascending, title, palette, unit):
    df = _to_df(offers)

    if df.empty or column not in df.columns:
        return None

    df = df.dropna(subset=[column])
    df = df[df[column] > 0]

    if df.empty:
        return None

    top = df.sort_values(column, ascending=ascending).head(5)

    labels = [
        f"{str(row.get('name') or 'Offre')[:26]} · {row.get('operator')}"
        for _, row in top.iterrows()
    ]

    fig = go.Figure(
        go.Bar(
            x=top[column],
            y=labels,
            orientation="h",
            marker=dict(color=palette[: len(top)]),
            text=[f"{v:,.0f} {unit}".replace(",", " ") for v in top[column]],
            textposition="outside",
            textfont=dict(color=NAVY, size=11),
            cliponaxis=False,
            hovertemplate="%{y}<br>%{x:,.0f} " + unit + "<extra></extra>",
        )
    )

    fig.update_layout(
        showlegend=False,
        bargap=0.45,
        xaxis=dict(showgrid=False, tickfont=dict(size=10)),
        yaxis=dict(
            autorange="reversed",
            automargin=True,
            tickfont=dict(size=10),
        ),
        margin=dict(l=20, r=60, t=55, b=25),
    )

    return style_chart(fig, title, height=300)


def create_top_price_chart(offers):
    """Les 5 offres les moins chères."""

    return _top_chart(
        offers, "price_ariary", True,
        "Top 5 des offres les moins chères", BLUES, "Ar",
    )


def create_top_internet_chart(offers):
    """Les 5 offres avec le plus gros volume Internet."""

    return _top_chart(
        offers, "internet_mb", False,
        "Top 5 des plus gros volumes Internet", REDS[::-1], "Mo",
    )
