import html
import base64

import pandas as pd
import streamlit as st

from frontend.services.api import (
    APIError,
    check_api_health,
    get_offers,
    get_categories,
    admin_login,
    create_manual_offer,
    save_offer_override,
    get_offer_override_history,
    get_offer_version_history,
    get_new_offers,
    restore_offer,
    get_family_comparison
)

from frontend.components.comparison import build_comparison_table
from frontend.components.offers_table import offers_table
from frontend.components.manual_offers import render_manual_offers
from frontend.components.charts_v2 import (
    create_operator_chart,
    create_category_chart,
    create_price_trend_chart,
    create_treemap_chart,
    create_top_price_chart,
    create_top_internet_chart
)


# ==================================================
# CONFIGURATION DE LA PAGE
# ==================================================

st.set_page_config(
    page_title="Veille Télécom Madagascar",
    page_icon="frontend/assets/yas.logo.png",
    layout="wide",
    initial_sidebar_state="expanded"
)

OPERATORS = ["YAS", "AIRTEL", "ORANGE"]


# ==================================================
# DESIGN SYSTEM (inspiré du modèle Sales Dashboard)
# ==================================================

st.markdown(
    """
    <style>

    @import url("https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.5.1/css/all.min.css");

    :root {
        --navy: #102B5C;
        --blue: #244A83;
        --table-head: #3D5A9E;
        --yellow: #FFD52A;
        --page: #F1F4F9;
        --surface: #FFFFFF;
        --text: #172B4D;
        --muted: #718096;
        --border: #E3E8F0;
    }

    /* ---------- Fond + masquage de l'interface Streamlit ---------- */

    .stApp {
        background:  var(--page);
        color: var(--text);
    }

    header[data-testid="stHeader"] { background: transparent; }
    #MainMenu, footer { visibility: hidden; }

    .block-container {
        max-width: 1300px;
        padding-top: 1.2rem;
        padding-bottom: 3rem;
    }

    html, body, [class*="st-"] {
        font-family: "Segoe UI", Arial, sans-serif;
    }

    /* ---------- Bandeau supérieur bleu marine ---------- */

    .st-key-topbar {
        background: var(--navy);
        border-radius: 14px 14px 28px 28px;
        padding: 18px 30px 14px 30px;
        box-shadow: 0 5px 16px rgba(16,43,92,0.16);
        margin-bottom: 22px;
    }

    .topbar-row {
        display: flex;
        justify-content: space-between;
        align-items: center;
        margin-bottom: 14px;
    }

    .brand {
        color: white;
        font-size: 22px;
        font-weight: 750;
        letter-spacing: 0.3px;
        line-height: 1.15;
    }

    .brand small {
        display: block;
        color: var(--yellow);
        font-size: 11px;
        font-weight: 600;
        letter-spacing: 1.5px;
        margin-top: 3px;
    }

    .welcome {
        color: white;
        font-size: 12px;
        font-weight: 600;
        letter-spacing: 0.5px;
    }

    .welcome .avatar {
        margin-left: 10px;
        font-size: 24px;
        vertical-align: middle;
    }

    /* ---------- Sidebar ---------- */

    section[data-testid="stSidebar"] {
        background: var(--navy);
        border-right: 5px solid var(--yellow);
    }

    section[data-testid="stSidebar"] > div {
        padding-top: 0.8rem;
    }

    section[data-testid="stSidebar"] [data-testid="stSidebarCollapseButton"] button,
    section[data-testid="stSidebar"] [data-testid="stSidebarCollapseButton"] svg {
        color: white !important;
    }

    .side-label {
        color: #8FA5CC;
        font-size: 11px;
        font-weight: 700;
        letter-spacing: 1.5px;
        margin: 0 6px 8px 6px;
    }

    .side-foot {
        color: #8FA5CC;
        font-size: 11px;
        margin: 28px 6px 0 6px;
        padding-top: 14px;
        border-top: 1px solid rgba(255,255,255,0.18);
    }

    /* ---------- Correctif icônes Material (flèche de la sidebar) ---------- */

    [data-testid="stIconMaterial"],
    span[class*="material-symbols"] {
        font-family: "Material Symbols Rounded", "Material Symbols Outlined" !important;
        font-weight: 400 !important;
        font-style: normal !important;
        letter-spacing: normal !important;
        text-transform: none !important;
        font-feature-settings: "liga" !important;
        -webkit-font-feature-settings: "liga" !important;
    }

    [data-testid="stExpandSidebarButton"],
    [data-testid="stExpandSidebarButton"] *,
    [data-testid="collapsedControl"],
    [data-testid="collapsedControl"] * {
        color: var(--navy) !important;
    }

    section[data-testid="stSidebar"] [data-testid="stIconMaterial"] {
        color: white !important;
    }

    /* ---------- Icônes Font Awesome ---------- */

    .brand i {
        color: var(--yellow);
        margin-right: 8px;
    }

    /* ---------- Filtres (libellés jaunes, champs blancs) ---------- */

    .st-key-topbar [data-testid="stSelectbox"] label,
    .st-key-topbar [data-testid="stSelectbox"] label p,
    .st-key-topbar [data-testid="stTextInput"] label,
    .st-key-topbar [data-testid="stTextInput"] label p {
        color: var(--yellow) !important;
        font-weight: 600 !important;
        font-size: 13px;
    }

    .st-key-topbar [data-baseweb="select"] > div {
        background: white !important;
        border: 0 !important;
        border-radius: 4px !important;
        min-height: 38px;
    }

    .st-key-topbar [data-baseweb="select"] * {
        color: var(--navy) !important;
        font-weight: 600;
    }

    .st-key-topbar [data-testid="stTextInput"] input {
        background: white !important;
        color: var(--navy) !important;
        border: 0 !important;
        border-radius: 4px !important;
        min-height: 38px;
        font-weight: 600;
    }

    .st-key-topbar [data-testid="stTextInput"] input::placeholder {
        color: #8995A7 !important;
        font-weight: 400;
    }

    [role="listbox"], [role="option"],
    [data-baseweb="popover"], [data-baseweb="menu"] {
        background: white !important;
        color: var(--navy) !important;
    }

    [role="option"]:hover { background: #FFF4C2 !important; }

    .st-key-topbar .stButton > button {
        background: var(--yellow) !important;
        color: var(--navy) !important;
        border: 0 !important;
        border-radius: 8px !important;
        min-height: 38px;
        font-weight: 700 !important;
        margin-top: 28px;
    }

    .st-key-topbar [data-testid="stCaptionContainer"] p {
        color: #DCE6F5 !important;
        font-size: 12px;
    }

    /* ---------- Cartes KPI ---------- */

    .kpi {
        background: white;
        border-radius: 14px;
        overflow: hidden;
        box-shadow: 0 3px 12px rgba(16,43,92,0.07);
    }

    .kpi-top {
        padding: 14px 18px 12px 18px;
        color: white;
    }

    .kpi-top.blue   { background: linear-gradient(135deg, #3F5FD0, #7B93E6); }
    .kpi-top.orange { background: linear-gradient(135deg, #F2A93B, #F7C57A); }

    .kpi-label {
        font-size: 13px;
        font-weight: 500;
        opacity: 0.95;
    }

    .kpi-value {
        font-size: 36px;
        font-weight: 800;
        text-align: center;
        line-height: 1.25;
    }

    .kpi-bottom {
        display: flex;
        justify-content: space-between;
        gap: 6px;
        padding: 9px 16px 10px 16px;
        font-size: 11px;
        color: var(--navy);
    }

    .kpi-bottom div { text-align: center; flex: 1; }
    .kpi-bottom span { display: block; color: var(--muted); }
    .kpi-bottom b { font-size: 12.5px; }

    /* ---------- Panneaux blancs ---------- */

    [class*="st-key-panel_"] {
        background: white;
        border: 1px solid var(--border);
        border-radius: 14px;
        box-shadow: 0 6px 16px rgba(16,43,92,0.10);
        padding: 14px 16px;
    }

    .panel-title {
        color: var(--navy);
        font-size: 15px;
        font-weight: 700;
        margin-bottom: 2px;
    }

    .panel-sub {
        color: var(--muted);
        font-size: 12px;
        margin-bottom: 10px;
    }

    /* ---------- Tableaux ---------- */

    .tbl-wrap {
        overflow: auto;
        border-radius: 4px;
    }

    table.dash {
        width: 100%;
        border-collapse: collapse;
        font-size: 12.5px;
        color: var(--navy);
    }

    table.dash th {
        position: sticky;
        top: 0;
        z-index: 1;
        background: var(--table-head);
        color: white;
        font-weight: 600;
        padding: 9px 10px;
        text-align: center;
        border: 1px solid white;
        white-space: nowrap;
    }

    table.dash td {
        padding: 7px 10px;
        text-align: center;
        background: #EDF0F5;
        border: 1px solid white;
    }

    table.dash tr:nth-child(even) td { background: #E2E8F1; }

    table.dash td:first-child {
        text-align: left;
        font-weight: 650;
    }

    table.dash tr.total td {
        background: var(--yellow);
        font-weight: 800;
    }

    /* ---------- Divers ---------- */

    [data-testid="stPlotlyChart"] { background: transparent; }

    [data-testid="stAlert"] { border-radius: 8px; }

    .st-key-panel_download .stDownloadButton > button {
        background: var(--navy);
        color: white;
        border: 0;
        border-radius: 8px;
        font-weight: 650;
    }

    .st-key-panel_download .stDownloadButton > button:hover {
        background: var(--yellow);
        color: var(--navy);
    }

    .footer-note {
        text-align: center;
        color: var(--navy);
        font-size: 12px;
        font-weight: 600;
        margin-top: 24px;
    }


    /* ==================================================
       FINITIONS VISUELLES : BORDURES, OMBRES ET ANIMATIONS
       ================================================== */

    /* ---------- Transitions générales ---------- */

    .kpi,
    [class*="st-key-panel_"],
    .stButton > button,
    .stDownloadButton > button {
        transition: all 0.25s ease;
    }

    /* ---------- Bandeau supérieur ---------- */

    .st-key-topbar {
        border: 1px solid rgba(255, 255, 255, 0.12);
        box-shadow: 0 5px 16px rgba(16, 43, 92, 0.16);
    }

    /* ---------- Cartes KPI ---------- */

    .kpi {
        border: 1px solid #E2E8F0;
        border-radius: 14px;
        box-shadow: 0 3px 12px rgba(16, 43, 92, 0.07);
    }

    .kpi:hover {
        transform: translateY(-3px);
        box-shadow: 0 9px 22px rgba(16, 43, 92, 0.13);
        border-color: #C9D5E8;
    }

    .kpi-top {
        border-bottom: 1px solid rgba(255, 255, 255, 0.18);
    }

    /* ---------- Panneaux ---------- */

    [class*="st-key-panel_"] {
        border: 1px solid #E2E8F0;
        border-radius: 14px;
        box-shadow: 0 3px 12px rgba(16, 43, 92, 0.055);
        transition: box-shadow 0.25s ease, border-color 0.25s ease;
    }

    [class*="st-key-panel_"]:hover {
        border-color: #CBD7E8;
        box-shadow: 0 7px 20px rgba(16, 43, 92, 0.09);
    }

    /* ---------- Champs de recherche et filtres ---------- */

    .st-key-topbar [data-baseweb="select"] > div {
        border: 1px solid #DCE4EF !important;
        border-radius: 8px !important;
        transition: border-color 0.2s ease, box-shadow 0.2s ease;
    }

    .st-key-topbar [data-baseweb="select"] > div:focus-within {
        border-color: #8BA9D6 !important;
        box-shadow: 0 0 0 3px rgba(36, 74, 131, 0.13);
    }

    .st-key-topbar [data-testid="stTextInput"] input {
        border: 1px solid #DCE4EF !important;
        border-radius: 8px !important;
        transition: border-color 0.2s ease, box-shadow 0.2s ease;
    }

    .st-key-topbar [data-testid="stTextInput"] input:focus {
        border-color: #8BA9D6 !important;
        box-shadow: 0 0 0 3px rgba(36, 74, 131, 0.13);
    }

    /* ---------- Boutons ---------- */

    .stButton > button,
    .stDownloadButton > button {
        border-radius: 9px !important;
        transition: all 0.22s ease !important;
    }

    .st-key-topbar .stButton > button {
        box-shadow: 0 2px 6px rgba(0, 0, 0, 0.10);
    }

    .st-key-topbar .stButton > button:hover {
        background: #FFE477 !important;
        color: var(--navy) !important;
        border-color: transparent !important;
        transform: translateY(-2px);
        box-shadow: 0 5px 12px rgba(255, 213, 42, 0.24);
    }

    .st-key-panel_download .stDownloadButton > button {
        box-shadow: 0 3px 8px rgba(16, 43, 92, 0.12);
    }

    .st-key-panel_download .stDownloadButton > button:hover {
        background: var(--yellow) !important;
        color: var(--navy) !important;
        transform: translateY(-2px);
        box-shadow: 0 6px 14px rgba(16, 43, 92, 0.14);
    }

    .stButton > button:focus-visible,
    .stDownloadButton > button:focus-visible {
        outline: 3px solid rgba(36, 74, 131, 0.25);
        outline-offset: 2px;
    }

    /* ---------- Tableaux ---------- */

    .tbl-wrap {
        border: 1px solid #E1E7F0;
        border-radius: 10px;
        box-shadow: 0 2px 8px rgba(16, 43, 92, 0.045);
    }

    table.dash {
        border-collapse: separate;
        border-spacing: 0;
    }

    table.dash th {
        border: 0;
        border-right: 1px solid rgba(255, 255, 255, 0.15);
    }

    table.dash td {
        border: 0;
        border-bottom: 1px solid #FFFFFF;
        border-right: 1px solid #FFFFFF;
        transition: background 0.15s ease;
    }

    table.dash tbody tr:not(.total):hover td {
        background: #D8E4F5;
    }

    table.dash tr.total td {
        border-bottom: 1px solid rgba(16, 43, 92, 0.08);
    }

    /* ---------- Graphiques et alertes ---------- */

    [data-testid="stPlotlyChart"] {
        border-radius: 10px;
        overflow: hidden;
    }

    [data-testid="stAlert"] {
        border: 1px solid #E2E8F0;
        border-radius: 10px;
        box-shadow: 0 2px 8px rgba(16, 43, 92, 0.04);
    }

    /* ---------- Respect des préférences d'accessibilité ---------- */

    @media (prefers-reduced-motion: reduce) {
        .kpi,
        [class*="st-key-panel_"],
        .stButton > button,
        .stDownloadButton > button {
            transition: none !important;
            animation: none !important;
        }

        .kpi:hover {
            transform: none;
        }
    }

    /* =========================================
       SIDEBAR : IDENTITÉ VISUELLE
    ========================================= */

    .side-brand {
        text-align: center;
        padding: 12px 5px 18px 5px;
    }

    .side-brand-title {
        color: #FFD52A;
        font-size: 17px;
        font-weight: 800;
        letter-spacing: 1.5px;
        margin-top: 8px;
    }

    .side-brand-country {
        color: #FFFFFF;
        font-size: 11px;
        font-weight: 700;
        letter-spacing: 3px;
        margin-top: 5px;
    }

    .side-brand small {
        display: block;
        color: #AFC0D9;
        font-size: 9px;
        letter-spacing: 1.5px;
        margin-top: 9px;
    }

    .side-label {
        margin-top: 8px;
    }

    /* =========================================
       SIDEBAR : NAVIGATION PAR ICÔNES
       (remplace les ronds à cocher)
    ========================================= */

    section[data-testid="stSidebar"] [class*="st-key-nav_"] {
        margin-bottom: -6px;
    }

    section[data-testid="stSidebar"] [class*="st-key-nav_"] button {
        position: relative;
        width: 100%;
        min-height: 48px;
        padding: 12px 18px;
        justify-content: flex-start;
        gap: 14px;
        background: transparent !important;
        color: #DCE6F5 !important;
        border: 1px solid transparent !important;
        border-radius: 12px !important;
        box-shadow: none;
        font-weight: 650;
        transition: transform 0.22s ease, background 0.22s ease,
                    box-shadow 0.22s ease, border-color 0.22s ease !important;
    }

    section[data-testid="stSidebar"] [class*="st-key-nav_"] button p {
        color: inherit !important;
        font-size: 14px;
        font-weight: 650;
        margin: 0;
    }

    /* Icône Font Awesome devant chaque entrée */

    section[data-testid="stSidebar"] [class*="st-key-nav_"] button::before {
        font-family: "Font Awesome 6 Free";
        font-weight: 900;
        font-size: 16px;
        width: 24px;
        text-align: center;
        color: var(--yellow);
        transition: transform 0.28s cubic-bezier(0.34, 1.56, 0.64, 1),
                    color 0.2s ease;
    }

    section[data-testid="stSidebar"] .st-key-nav_0 button::before { content: "\\f200"; }
    section[data-testid="stSidebar"] .st-key-nav_1 button::before { content: "\\f00b"; }
    section[data-testid="stSidebar"] .st-key-nav_2 button::before { content: "\\f24e"; }
    section[data-testid="stSidebar"] .st-key-nav_3 button::before { content: "\\f505"; }

    /* Survol */

    section[data-testid="stSidebar"] [class*="st-key-nav_"] button:hover {
        background: rgba(255, 255, 255, 0.11) !important;
        border-color: rgba(255, 255, 255, 0.14) !important;
        transform: translateX(5px);
    }

    section[data-testid="stSidebar"] [class*="st-key-nav_"] button:hover::before {
        transform: scale(1.25) rotate(-8deg);
    }

    /* Clic */

    section[data-testid="stSidebar"] [class*="st-key-nav_"] button:active {
        transform: scale(0.96);
    }

    /* Page active */

    section[data-testid="stSidebar"] [class*="st-key-nav_"] button[kind="primary"],
    section[data-testid="stSidebar"] [class*="st-key-nav_"] button[data-testid="stBaseButton-primary"] {
        background: var(--yellow) !important;
        color: var(--navy) !important;
        border-color: transparent !important;
        box-shadow: 0 6px 16px rgba(255, 213, 42, 0.30);
        animation: navSelect 0.4s cubic-bezier(0.34, 1.56, 0.64, 1);
    }

    section[data-testid="stSidebar"] [class*="st-key-nav_"] button[kind="primary"]::before,
    section[data-testid="stSidebar"] [class*="st-key-nav_"] button[data-testid="stBaseButton-primary"]::before {
        color: var(--navy);
    }

    section[data-testid="stSidebar"] [class*="st-key-nav_"] button[kind="primary"]:hover,
    section[data-testid="stSidebar"] [class*="st-key-nav_"] button[data-testid="stBaseButton-primary"]:hover {
        background: #FFE477 !important;
    }

    @keyframes navSelect {
        0%   { transform: scale(0.94); box-shadow: 0 0 0 0 rgba(255, 213, 42, 0.55); }
        60%  { transform: scale(1.03); }
        100% { transform: scale(1);    box-shadow: 0 6px 16px rgba(255, 213, 42, 0.30); }
    }

    /* =========================================
       FILTRES : ANIMATIONS AU CLIC
    ========================================= */

    /* Halo jaune qui pulse quand on clique dans un filtre */

    @keyframes focusPulse {
        0%   { box-shadow: 0 0 0 0   rgba(255, 213, 42, 0.70); }
        100% { box-shadow: 0 0 0 10px rgba(255, 213, 42, 0); }
    }

    .st-key-topbar [data-baseweb="select"] > div:focus-within,
    .st-key-topbar [data-baseweb="input"]:focus-within {
        animation: focusPulse 0.65s ease-out;
    }

    /* Flèche du menu qui pivote à l'ouverture */

    .st-key-topbar [data-baseweb="select"] svg {
        transition: transform 0.25s ease;
    }

    .st-key-topbar [data-baseweb="select"]:has([aria-expanded="true"]) svg {
        transform: rotate(180deg);
    }

    /* Menu déroulant : apparition en glissement + fondu */

    @keyframes dropIn {
        from { opacity: 0; transform: translateY(-10px) scale(0.97); }
        to   { opacity: 1; transform: none; }
    }

    [data-baseweb="popover"] [role="listbox"],
    [data-baseweb="popover"] ul {
        animation: dropIn 0.22s cubic-bezier(0.2, 0.8, 0.2, 1);
        transform-origin: top center;
        border-radius: 10px;
    }

    /* Options : décalage au survol et repère jaune sur la valeur choisie */

    [role="option"] {
        transition: background 0.15s ease, padding-left 0.15s ease;
    }

    [role="option"]:hover {
        padding-left: 20px !important;
    }

    [role="option"][aria-selected="true"] {
        font-weight: 700;
        box-shadow: inset 4px 0 0 var(--yellow);
    }

    /* Bouton Actualiser : effet d'appui */

    .st-key-topbar .stButton > button:active {
        transform: scale(0.94);
    }

        /* =========================================
       FOOTER MODERNE
    ========================================= */

    @keyframes footerIn {
        from { opacity: 0; transform: translateY(24px); }
        to   { opacity: 1; transform: none; }
    }

    .app-footer {
        margin-top: 38px;
        padding: 30px 36px 16px 36px;
        background: var(--navy);
        border-top: 5px solid var(--yellow);
        border-radius: 22px 22px 14px 14px;
        box-shadow: 0 8px 24px rgba(16, 43, 92, 0.18);
        color: #DCE6F5;
        animation: footerIn 0.7s cubic-bezier(0.2, 0.8, 0.2, 1) backwards;
    }

    .footer-grid {
        display: grid;
        grid-template-columns: 1.3fr 1.2fr 1fr;
        gap: 30px;
    }

    @media (max-width: 900px) {
        .footer-grid { grid-template-columns: 1fr; gap: 22px; }
    }

    .footer-title {
        color: var(--yellow);
        font-size: 11px;
        font-weight: 700;
        letter-spacing: 2px;
        text-transform: uppercase;
        margin-bottom: 14px;
    }

    .footer-brand {
        color: white;
        font-size: 19px;
        font-weight: 800;
        letter-spacing: 0.5px;
        margin-bottom: 8px;
    }

    .footer-brand i {
        color: var(--yellow);
        margin-right: 10px;
    }

    .footer-text {
        color: #AFC0D9;
        font-size: 12.5px;
        line-height: 1.65;
    }

    .footer-item {
        display: flex;
        align-items: center;
        gap: 12px;
        margin-bottom: 11px;
        font-size: 13px;
        color: white;
    }

    .footer-item small {
        display: block;
        color: #8FA5CC;
        font-size: 10.5px;
        letter-spacing: 0.4px;
    }

    .footer-item .ico {
        width: 34px;
        height: 34px;
        flex-shrink: 0;
        display: flex;
        align-items: center;
        justify-content: center;
        border-radius: 10px;
        background: rgba(255, 213, 42, 0.14);
        color: var(--yellow);
        font-size: 14px;
        transition: all 0.25s ease;
    }

    .footer-item:hover .ico {
        background: var(--yellow);
        color: var(--navy);
        transform: translateY(-3px) rotate(-6deg);
    }

    .footer-item a {
        color: white !important;
        text-decoration: none !important;
        transition: color 0.2s ease;
    }

    .footer-item a:hover {
        color: var(--yellow) !important;
    }

    .footer-bottom {
        display: flex;
        justify-content: space-between;
        flex-wrap: wrap;
        gap: 8px;
        margin-top: 20px;
        padding-top: 14px;
        border-top: 1px solid rgba(255, 255, 255, 0.15);
        color: #8FA5CC;
        font-size: 11.5px;
    }

    @media (prefers-reduced-motion: reduce) {
        .app-footer { animation: none; }
        .footer-item .ico { transition: none; }
    }

    .footer-yas-logo {
    width: 42px;
    height: 32px;
    object-fit: contain;
    margin-right: 8px;
}


    /* =========================================================
       ESPACE ADMINISTRATEUR : DESIGN (présentation uniquement)
       Tout est limité au conteneur  .st-key-admin_space
       -> aucune autre page n'est touchée.
    ========================================================= */

    @keyframes admFade {
        from { opacity: 0; transform: translateY(14px); }
        to   { opacity: 1; transform: none; }
    }

    .st-key-admin_space {
        color: var(--text);
        animation: admFade 0.5s cubic-bezier(0.2, 0.8, 0.2, 1) backwards;
    }

    /* ---------- 1. En-tête de page ---------- */

    .adm-hero {
        display: flex;
        align-items: center;
        gap: 18px;
        padding: 22px 26px;
        margin-bottom: 22px;
        background: linear-gradient(135deg, #FFFFFF 0%, #F6F9FE 100%);
        border: 1px solid var(--border);
        border-left: 6px solid var(--yellow);
        border-radius: 16px;
        box-shadow: 0 3px 12px rgba(16, 43, 92, 0.07);
    }

    .adm-hero-icon {
        width: 54px;
        height: 54px;
        flex-shrink: 0;
        display: flex;
        align-items: center;
        justify-content: center;
        border-radius: 14px;
        background: var(--navy);
        color: var(--yellow);
        font-size: 22px;
        box-shadow: 0 6px 14px rgba(16, 43, 92, 0.22);
    }

    .adm-hero-title {
        color: var(--navy);
        font-size: 22px;
        font-weight: 800;
        line-height: 1.2;
    }

    .adm-hero-text {
        color: var(--muted);
        font-size: 13px;
        line-height: 1.6;
        margin-top: 4px;
    }

    /* ---------- 2. Titres de section ---------- */

    .adm-section {
        display: flex;
        align-items: center;
        gap: 12px;
        margin: 30px 0 14px 0;
        padding-bottom: 10px;
        border-bottom: 2px solid #E3E8F0;
    }

    .adm-section-icon {
        width: 34px;
        height: 34px;
        flex-shrink: 0;
        display: flex;
        align-items: center;
        justify-content: center;
        border-radius: 10px;
        background: rgba(36, 74, 131, 0.10);
        color: var(--blue);
        font-size: 14px;
    }

    .adm-section-title {
        color: var(--navy);
        font-size: 16px;
        font-weight: 750;
        line-height: 1.2;
    }

    .adm-section-sub {
        color: var(--muted);
        font-size: 12px;
        margin-top: 2px;
    }

    /* Variante discrète (sous-titre à l'intérieur d'un formulaire) */

    .adm-section-small {
        margin: 18px 0 6px 0;
        padding-bottom: 0;
        border-bottom: 0;
    }

    .adm-section-small .adm-section-icon {
        width: 26px;
        height: 26px;
        font-size: 11px;
        border-radius: 8px;
    }

    .adm-section-small .adm-section-title { font-size: 13.5px; }

    /* ---------- 3. Fiche récapitulative de l'offre ---------- */

    .adm-offer-card {
        display: flex;
        align-items: center;
        flex-wrap: wrap;
        gap: 16px;
        padding: 16px 20px;
        margin: 6px 0 4px 0;
        background: white;
        border: 1px solid var(--border);
        border-radius: 14px;
        box-shadow: 0 3px 12px rgba(16, 43, 92, 0.06);
    }

    .adm-badge {
        padding: 6px 14px;
        border-radius: 999px;
        font-size: 12px;
        font-weight: 800;
        letter-spacing: 1px;
    }

    .adm-offer-main { flex: 1; min-width: 200px; }

    .adm-offer-name {
        color: var(--navy);
        font-size: 16px;
        font-weight: 750;
    }

    .adm-offer-meta {
        color: var(--muted);
        font-size: 12px;
        margin-top: 2px;
    }

    .adm-lock {
        color: #8995A7;
        font-size: 11.5px;
    }

    .adm-lock i { margin-right: 6px; }

    /* ---------- 4. Carte de connexion ---------- */

    .adm-login-head {
        text-align: center;
        margin-bottom: 6px;
    }

    .adm-login-icon {
        width: 58px;
        height: 58px;
        margin: 0 auto 12px auto;
        display: flex;
        align-items: center;
        justify-content: center;
        border-radius: 16px;
        background: var(--navy);
        color: var(--yellow);
        font-size: 22px;
        box-shadow: 0 8px 18px rgba(16, 43, 92, 0.25);
    }

    .adm-login-title {
        color: var(--navy);
        font-size: 20px;
        font-weight: 800;
    }

    .adm-login-sub {
        color: var(--muted);
        font-size: 12.5px;
        margin-top: 3px;
    }

    /* ---------- 5. Formulaires : carte blanche ---------- */

    .st-key-admin_space [data-testid="stForm"] {
        background: white;
        border: 1px solid var(--border);
        border-top: 5px solid var(--yellow);
        border-radius: 16px;
        padding: 26px 30px 24px 30px;
        box-shadow: 0 6px 18px rgba(16, 43, 92, 0.08);
    }

    /* Le formulaire de connexion (celui qui contient le mot de passe) est centré et étroit */

    .st-key-admin_space [data-testid="stForm"]:has(input[type="password"]),
    .st-key-admin_space [data-testid="stForm"]:has(input[aria-label="Mot de passe"]) {
        max-width: 460px;
        margin: 26px auto 10px auto;
        box-shadow: 0 10px 28px rgba(16, 43, 92, 0.12);
    }

    /* ---------- 6. Champs de saisie ---------- */

    .st-key-admin_space [data-testid="stWidgetLabel"] p {
        color: var(--navy) !important;
        font-size: 13px;
        font-weight: 650;
    }

    .st-key-admin_space [data-baseweb="input"],
    .st-key-admin_space [data-baseweb="textarea"],
    .st-key-admin_space [data-baseweb="select"] > div {
        background: #FFFFFF !important;
        border: 1px solid #C9D5E8 !important;
        border-radius: 10px !important;
        transition: border-color 0.2s ease, box-shadow 0.2s ease;
    }

    .st-key-admin_space [data-baseweb="input"]:hover,
    .st-key-admin_space [data-baseweb="textarea"]:hover,
    .st-key-admin_space [data-baseweb="select"] > div:hover {
        border-color: #8BA9D6 !important;
    }

    .st-key-admin_space [data-baseweb="input"]:focus-within,
    .st-key-admin_space [data-baseweb="textarea"]:focus-within,
    .st-key-admin_space [data-baseweb="select"] > div:focus-within {
        border-color: var(--blue) !important;
        box-shadow: 0 0 0 3px rgba(36, 74, 131, 0.15);
    }

    .st-key-admin_space [data-baseweb="input"] input,
    .st-key-admin_space [data-baseweb="textarea"] textarea {
        background: transparent !important;
        color: var(--navy) !important;
        font-weight: 550;
    }

    .st-key-admin_space [data-baseweb="select"] * {
        color: var(--navy) !important;
        font-weight: 550;
    }

    .st-key-admin_space input::placeholder,
    .st-key-admin_space textarea::placeholder {
        color: #8995A7 !important;
        font-weight: 400;
    }

    .st-key-admin_space [data-testid="stNumberInputStepUp"],
    .st-key-admin_space [data-testid="stNumberInputStepDown"] {
        background: #EEF3FA;
        color: var(--navy);
    }

    .st-key-admin_space [data-testid="stNumberInputStepUp"]:hover,
    .st-key-admin_space [data-testid="stNumberInputStepDown"]:hover {
        background: var(--yellow);
    }

    /* ---------- 7. Boutons ---------- */

    /* Boutons secondaires (Déconnexion, Retirer les corrections...) */

    .st-key-admin_space .stButton > button {
        background: white;
        color: var(--navy);
        border: 1.5px solid var(--navy);
        border-radius: 10px;
        min-height: 42px;
        font-weight: 650;
    }

    .st-key-admin_space .stButton > button:hover {
        background: var(--navy);
        color: white;
        transform: translateY(-2px);
        box-shadow: 0 6px 14px rgba(16, 43, 92, 0.18);
    }

    /* Action de restauration : ton orange pour signaler une action sensible */

    .st-key-admin_space [class*="st-key-restore_"] .stButton > button {
        border-color: #D9822B;
        color: #B45F06;
    }

    .st-key-admin_space [class*="st-key-restore_"] .stButton > button:hover {
        background: #F28C28;
        border-color: #F28C28;
        color: white;
        box-shadow: 0 6px 14px rgba(242, 140, 40, 0.30);
    }

    /* Boutons d'envoi de formulaire (Se connecter / Enregistrer) : jaune YAS */

    .st-key-admin_space button[kind$="FormSubmit"],
    .st-key-admin_space button[data-testid$="FormSubmit"] {
        background: var(--yellow);
        color: var(--navy);
        border: 0;
        border-radius: 12px;
        min-height: 48px;
        font-size: 15px;
        font-weight: 800;
        letter-spacing: 0.3px;
        box-shadow: 0 6px 16px rgba(255, 213, 42, 0.35);
        transition: all 0.22s ease;
    }

    .st-key-admin_space button[kind$="FormSubmit"]:hover,
    .st-key-admin_space button[data-testid$="FormSubmit"]:hover {
        background: #FFE477;
        color: var(--navy);
        transform: translateY(-2px);
        box-shadow: 0 10px 22px rgba(255, 213, 42, 0.45);
    }

    .st-key-admin_space button[kind$="FormSubmit"]:active,
    .st-key-admin_space button[data-testid$="FormSubmit"]:active {
        transform: scale(0.97);
    }

    /* ---------- 8. Messages, historique, séparateurs ---------- */

    .st-key-admin_space [data-testid="stAlert"] {
        border-radius: 12px;
        box-shadow: 0 2px 8px rgba(16, 43, 92, 0.05);
        font-size: 13.5px;
    }

    .st-key-admin_space [data-testid="stCaptionContainer"] p {
        color: var(--muted) !important;
    }

    .st-key-admin_space [data-testid="stExpander"] {
        background: white;
        border: 1px solid var(--border) !important;
        border-radius: 12px !important;
        box-shadow: 0 2px 8px rgba(16, 43, 92, 0.05);
        overflow: hidden;
        margin-bottom: 8px;
        transition: border-color 0.2s ease, box-shadow 0.2s ease;
    }

    .st-key-admin_space [data-testid="stExpander"]:hover {
        border-color: #C9D5E8 !important;
        box-shadow: 0 6px 16px rgba(16, 43, 92, 0.09);
    }

    .st-key-admin_space [data-testid="stExpander"] summary {
        padding: 12px 16px;
        transition: background 0.2s ease;
    }

    .st-key-admin_space [data-testid="stExpander"] summary:hover {
        background: #F6F9FE;
    }

    .st-key-admin_space [data-testid="stExpander"] summary p {
        color: var(--navy) !important;
        font-size: 13.5px;
        font-weight: 650;
    }

    .st-key-admin_space [data-testid="stExpander"] [data-testid="stMarkdownContainer"] p {
        color: var(--text);
        font-weight: 650;
    }

    .st-key-admin_space [data-testid="stJson"] {
        background: #F6F9FE;
        border: 1px solid var(--border);
        border-radius: 10px;
        padding: 10px 12px;
    }

    .st-key-admin_space hr {
        border: 0;
        border-top: 2px dashed #DCE4EF;
        margin: 34px 0 6px 0;
    }

    @media (prefers-reduced-motion: reduce) {
        .st-key-admin_space { animation: none; }
    }

    </style>
    """,
    unsafe_allow_html=True
)


# ==================================================
# ÉTAT DE SESSION
# ==================================================

if "page" not in st.session_state:
    st.session_state.page = "Vue générale"

if "manual_offer_success" not in st.session_state:
    st.session_state.manual_offer_success = None

if "manual_offer_pending_confirmation" not in st.session_state:
    st.session_state.manual_offer_pending_confirmation = None

if "manual_offer_pending_detail" not in st.session_state:
    st.session_state.manual_offer_pending_detail = None

if "refresh_count" not in st.session_state:
    st.session_state.refresh_count = 0

if "admin_token" not in st.session_state:
    st.session_state.admin_token = None

if "admin_username" not in st.session_state:
    st.session_state.admin_username = None

if "dark_mode" not in st.session_state:
    st.session_state.dark_mode = False

# ==================================================
# THÈME SOMBRE : COUCHE CSS COMPLÉMENTAIRE
# ==================================================

st.markdown(
    """
    <style>

    /* Bouton lune / soleil dans le bandeau supérieur */

    .st-key-topbar {
        position: relative;
    }

    .st-key-topbar .st-key-theme_toggle {
        position: fixed;
        top: 20px;
        right: 25px;
        z-index: 999999;
    }

    .st-key-topbar .st-key-theme_toggle button {
        width: 42px;
        height: 42px;
        min-height: 42px;
        min-width: 42px;
        padding: 0;
        border-radius: 50%;
        border-color: #FFD52A !important;
        background-color: #1B2638 !important;
        color: #FFD52A !important;
        font-size: 21px;
        transition: all 0.25s ease;
    }

    .st-key-topbar .st-key-theme_toggle button:hover {
        background: #FFD52A !important;
        color: #102B5C !important;
        transform: rotate(18deg) scale(1.08);
    }

    .welcome {
        margin-right: 55px;
    }

    /* Activation du thème sombre */

    .stApp:has(.theme-dark-marker) {
        --page: #101827;
        --surface: #1B2638;
        --text: #F1F5F9;
        --muted: #A8B5C7;
        --border: #334155;
        --navy: #102B5C;
        --blue: #244A83;
        --table-head: #263449;

        background: var(--page) !important;
        color: var(--text) !important;
    }

    /* Fond général */

    .stApp:has(.theme-dark-marker) .main,
    .stApp:has(.theme-dark-marker) .block-container {
        background: var(--page) !important;
    }

    .stApp:has(.theme-dark-marker) [data-testid="stMarkdownContainer"],
    .stApp:has(.theme-dark-marker) [data-testid="stText"],
    .stApp:has(.theme-dark-marker) p,
    .stApp:has(.theme-dark-marker) label,
    .stApp:has(.theme-dark-marker) li {
        color: var(--text);
    }

    /* Panneaux et cartes */

    .stApp:has(.theme-dark-marker) [class*="st-key-panel_"],
    .stApp:has(.theme-dark-marker) .kpi,
    .stApp:has(.theme-dark-marker) .adm-offer-card,
    .stApp:has(.theme-dark-marker) .st-key-admin_space [data-testid="stForm"],
    .stApp:has(.theme-dark-marker) .st-key-admin_space [data-testid="stExpander"] {
        background: var(--surface) !important;
        border-color: var(--border) !important;
        color: var(--text) !important;
        box-shadow: 0 5px 16px rgba(0,0,0,0.20);
    }

    .stApp:has(.theme-dark-marker) .panel-title,
    .stApp:has(.theme-dark-marker) .adm-hero-title,
    .stApp:has(.theme-dark-marker) .adm-section-title,
    .stApp:has(.theme-dark-marker) .adm-offer-name,
    .stApp:has(.theme-dark-marker) .adm-login-title {
        color: #F1F5F9 !important;
    }

    .stApp:has(.theme-dark-marker) .panel-sub,
    .stApp:has(.theme-dark-marker) .adm-hero-text,
    .stApp:has(.theme-dark-marker) .adm-section-sub,
    .stApp:has(.theme-dark-marker) .adm-offer-meta,
    .stApp:has(.theme-dark-marker) .adm-login-sub {
        color: #A8B5C7 !important;
    }

    /* En-tête de l'espace administrateur */

    .stApp:has(.theme-dark-marker) .adm-hero {
        background: linear-gradient(135deg, #1B2638, #263449);
        border-color: var(--border);
    }

    .stApp:has(.theme-dark-marker) .adm-section {
        border-bottom-color: var(--border);
    }

    /* Tableaux HTML */

    .stApp:has(.theme-dark-marker) table.dash {
        color: #F1F5F9;
    }

    .stApp:has(.theme-dark-marker) table.dash td {
        background: #1B2638;
        color: #F1F5F9;
        border-color: #334155;
    }

    .stApp:has(.theme-dark-marker) table.dash tr:nth-child(even) td {
        background: #263449;
    }

    .stApp:has(.theme-dark-marker) table.dash tbody tr:not(.total):hover td {
        background: #34445D;
    }

    .stApp:has(.theme-dark-marker) table.dash tr.total td {
        background: #FFD52A;
        color: #102B5C;
    }

    .stApp:has(.theme-dark-marker) .tbl-wrap {
        border-color: var(--border);
    }

    /* Champs de saisie et menus */

    .stApp:has(.theme-dark-marker) [data-baseweb="input"],
    .stApp:has(.theme-dark-marker) [data-baseweb="textarea"],
    .stApp:has(.theme-dark-marker) [data-baseweb="select"] > div {
        background: #263449 !important;
        border-color: #475569 !important;
    }

    .stApp:has(.theme-dark-marker) input,
    .stApp:has(.theme-dark-marker) textarea {
        color: #F1F5F9 !important;
        background: transparent !important;
    }

    .stApp:has(.theme-dark-marker) [data-baseweb="select"] *,
    .stApp:has(.theme-dark-marker) [data-testid="stWidgetLabel"] p {
        color: #F1F5F9 !important;
    }

    .stApp:has(.theme-dark-marker) input::placeholder,
    .stApp:has(.theme-dark-marker) textarea::placeholder {
        color: #94A3B8 !important;
    }

    .stApp:has(.theme-dark-marker) [data-baseweb="popover"],
    .stApp:has(.theme-dark-marker) [role="listbox"],
    .stApp:has(.theme-dark-marker) [role="option"],
    .stApp:has(.theme-dark-marker) [data-baseweb="menu"] {
        background: #1B2638 !important;
        color: #F1F5F9 !important;
    }

    .stApp:has(.theme-dark-marker) [role="option"]:hover {
        background: #34445D !important;
    }

    /* Boutons secondaires de l'administration */

    .stApp:has(.theme-dark-marker) .st-key-admin_space .stButton > button {
        background: #263449 !important;
        color: #F1F5F9 !important;
        border-color: #64748B !important;
    }

    .stApp:has(.theme-dark-marker) .st-key-admin_space .stButton > button:hover {
        background: #3B506D !important;
        color: white !important;
    }

    /* Boutons principaux : jaune YAS conservé */

    .stApp:has(.theme-dark-marker) .st-key-admin_space button[kind$="FormSubmit"],
    .stApp:has(.theme-dark-marker) .st-key-admin_space button[data-testid$="FormSubmit"] {
        background: #FFD52A !important;
        color: #102B5C !important;
    }

    /* Historique et JSON */

    .stApp:has(.theme-dark-marker) .st-key-admin_space [data-testid="stExpander"] summary p {
        color: #F1F5F9 !important;
    }

    .stApp:has(.theme-dark-marker) .st-key-admin_space [data-testid="stExpander"] summary:hover {
        background: #263449;
    }

    .stApp:has(.theme-dark-marker) .st-key-admin_space [data-testid="stJson"] {
        background: #263449;
        border-color: var(--border);
    }

    .stApp:has(.theme-dark-marker) .st-key-admin_space hr {
        border-top-color: #475569;
    }

    /* Cartes KPI : texte inférieur */

    .stApp:has(.theme-dark-marker) .kpi-bottom {
        color: #F1F5F9;
    }

    .stApp:has(.theme-dark-marker) .kpi-bottom span {
        color: #A8B5C7;
    }

    /* Pied de page */

    .stApp:has(.theme-dark-marker) .footer-note {
        color: #F1F5F9;
    }

    /* Messages */

    .stApp:has(.theme-dark-marker) [data-testid="stAlert"] {
        background: #1B2638;
        border-color: #334155;
        color: #F1F5F9;
    }

    /* Animation douce du changement de thème */

    .stApp,
    .stApp .block-container,
    .stApp [class*="st-key-panel_"],
    .stApp .kpi {
        transition: background-color 0.3s ease,
                    color 0.3s ease,
                    border-color 0.3s ease;
    }

    /* Texte du champ Autres avantages - mode clair */
    .stApp:not(:has(.theme-dark-marker))
    textarea[aria-label="Autres avantages (un par ligne)"] {
        color: #FFFFFF !important;
        -webkit-text-fill-color: #FFFFFF !important;
        caret-color: #FFFFFF !important;
}

    </style>
    """,
    unsafe_allow_html=True
)

# Marqueur permettant d'activer les couleurs sombres
if st.session_state.dark_mode:
    st.markdown(
        '<div class="theme-dark-marker"></div>',
        unsafe_allow_html=True
    )


# ==================================================
# FONCTIONS UTILITAIRES
# ==================================================

@st.cache_data(ttl=60)
def load_dashboard_data():
    """Récupère les offres et les catégories depuis l'API."""

    offers_data = get_offers()
    categories_data = get_categories()
    new_offers_data = get_new_offers()

    return offers_data, categories_data, new_offers_data


def format_validity(validity):
    """Formate la durée de validité d'une offre."""

    if not isinstance(validity, dict):
        return "Non précisée"

    value = validity.get("value")
    unit = validity.get("unit")

    if value is None:
        return "Non précisée"

    return f"{value} {unit or ''}".strip()


def fmt(value):
    """Formate une valeur pour l'affichage (espaces, virgule)."""

    if value is None:
        return "–"

    if not isinstance(value, str) and pd.isna(value):
        return "–"

    if pd.api.types.is_number(value):
        if float(value).is_integer():
            return f"{int(value):,}".replace(",", " ")
        return f"{value:,.1f}".replace(",", " ").replace(".", ",")

    return str(value)


def to_df(offers):
    """Convertit les offres en DataFrame avec colonnes numériques."""

    df = pd.DataFrame(offers)

    for col in ("price_ariary", "internet_mb", "calls_minutes"):
        if col not in df.columns:
            df[col] = pd.NA
        df[col] = pd.to_numeric(df[col], errors="coerce")

    for col in ("operator", "category", "family", "name"):
        if col not in df.columns:
            df[col] = None

    df["category"] = df["category"].fillna("Non classée")

    return df


def prepare_offer_table(offers):
    """Prépare les offres pour le tableau détaillé."""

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
            "Validité": format_validity(offer.get("validity"))
        })

    return pd.DataFrame(rows)


def stats(group):
    """Indicateurs d'un groupe d'offres."""

    return {
        "Offres": len(group),
        "Prix moyen (Ar)": round(group["price_ariary"].mean(), 0),
        "Prix min (Ar)": group["price_ariary"].min(),
        "Prix max (Ar)": group["price_ariary"].max(),
        "Internet moyen (Mo)": round(group["internet_mb"].mean(), 0),
        "Appels moyens (min)": round(group["calls_minutes"].mean(), 0),
    }


def summary_by_operator(df):
    """Tableau 1 : synthèse par opérateur avec ligne Total."""

    rows = []

    for operator in OPERATORS:
        group = df[df["operator"] == operator]
        if not group.empty:
            rows.append({"Opérateur": operator, **stats(group)})

    rows.append({"Opérateur": "Total", **stats(df)})

    return pd.DataFrame(rows), [len(rows) - 1]


def summary_by_category(df):
    """Tableau 2 : opérateur × catégorie avec sous-totaux jaunes."""

    rows = []
    totals = []

    for operator in OPERATORS:
        group = df[df["operator"] == operator]

        if group.empty:
            continue

        for i, category in enumerate(sorted(group["category"].unique())):
            part = group[group["category"] == category]
            rows.append({
                "Opérateur": operator if i == 0 else "",
                "Catégorie": category,
                **stats(part)
            })

        totals.append(len(rows))
        rows.append({
            "Opérateur": f"Total {operator}",
            "Catégorie": "",
            **stats(group)
        })

    return pd.DataFrame(rows), totals


def html_table(df, total_rows=(), max_height=330):
    """Génère un tableau HTML au style du modèle."""

    head = "".join(
        f"<th>{html.escape(str(col))}</th>" for col in df.columns
    )

    body = []

    for i, row in enumerate(df.itertuples(index=False)):
        css = ' class="total"' if i in total_rows else ""
        cells = "".join(
            f"<td>{html.escape(fmt(value))}</td>" for value in row
        )
        body.append(f"<tr{css}>{cells}</tr>")

    return (
        f'<div class="tbl-wrap" style="max-height:{max_height}px">'
        f'<table class="dash"><thead><tr>{head}</tr></thead>'
        f'<tbody>{"".join(body)}</tbody></table></div>'
    )


def kpi_card(label, value, subs, color):
    """Carte KPI colorée avec mini-indicateurs en bas."""

    subs_html = "".join(
        f"<div><span>{html.escape(name)}</span>"
        f"<b>{html.escape(val)}</b></div>"
        for name, val in subs
    )

    return (
        f'<div class="kpi">'
        f'<div class="kpi-top {color}">'
        f'<div class="kpi-label">{html.escape(label)}</div>'
        f'<div class="kpi-value">{html.escape(value)}</div>'
        f'</div>'
        f'<div class="kpi-bottom">{subs_html}</div>'
        f'</div>'
    )


def panel(key):
    """Panneau blanc arrondi."""

    return st.container(border=True, key=f"panel_{key}")


def panel_title(title, subtitle=None):
    st.markdown(
        f'<div class="panel-title">{html.escape(title)}</div>',
        unsafe_allow_html=True
    )

    if subtitle:
        st.markdown(
            f'<div class="panel-sub">{html.escape(subtitle)}</div>',
            unsafe_allow_html=True
        )


# ==================================================
# ESPACE ADMINISTRATEUR : COMPOSANTS VISUELS
# (HTML uniquement, aucune logique métier)
# ==================================================

ADMIN_OPERATOR_COLORS = {
    "YAS": "#FFD52A",
    "AIRTEL": "#1E4FC2",
    "ORANGE": "#F28C28",
}


def admin_section(title, icon, subtitle=None, small=False):
    """Titre de section de l'espace administrateur (icône + titre)."""

    css_class = "adm-section adm-section-small" if small else "adm-section"

    subtitle_html = (
        f'<div class="adm-section-sub">{html.escape(subtitle)}</div>'
        if subtitle else ""
    )

    st.markdown(
        f'<div class="{css_class}">'
        f'<span class="adm-section-icon"><i class="fa-solid {icon}"></i></span>'
        f'<div><div class="adm-section-title">{html.escape(title)}</div>'
        f'{subtitle_html}</div>'
        f'</div>',
        unsafe_allow_html=True
    )


def admin_offer_summary(offer):
    """Fiche récapitulative (lecture seule) de l'offre sélectionnée."""

    operator = str(offer.get("operator") or "").upper()
    badge_bg = ADMIN_OPERATOR_COLORS.get(operator, "#718096")
    badge_fg = "#102B5C" if operator == "YAS" else "#FFFFFF"

    price = offer.get("price_ariary")
    price_text = f"{fmt(price)} Ar" if price is not None else "Prix non précisé"

    st.markdown(
        '<div class="adm-offer-card">'
        f'<span class="adm-badge" style="background:{badge_bg};color:{badge_fg}">'
        f'{html.escape(operator or "–")}</span>'
        '<div class="adm-offer-main">'
        f'<div class="adm-offer-name">{html.escape(str(offer.get("name") or "Offre sans nom"))}</div>'
        f'<div class="adm-offer-meta">ID {html.escape(str(offer.get("id")))} · '
        f'{html.escape(str(offer.get("category") or "–"))} · '
        f'{html.escape(price_text)}</div>'
        '</div>'
        '<span class="adm-lock"><i class="fa-solid fa-lock"></i>'
        'Opérateur et identifiant externe non modifiables</span>'
        '</div>',
        unsafe_allow_html=True
    )



def show_chart(fig, empty_message):
    if fig is not None:
        dark = st.session_state.dark_mode

        if dark:
            text_color = "#F1F5F9"
            grid_color = "#334155"
            background_color = "#1B2638"

            fig.update_layout(
                paper_bgcolor=background_color,
                plot_bgcolor=background_color,
                font=dict(color=text_color),
                title_font=dict(color=text_color),
                legend=dict(
                    font=dict(color=text_color),
                    title_font=dict(color=text_color)
                )
            )

            # Axes horizontaux
            fig.update_xaxes(
                color=text_color,
                tickfont=dict(color=text_color),
                title_font=dict(color=text_color),
                gridcolor=grid_color,
                zerolinecolor="#475569",
                linecolor="#475569"
            )

            # Axes verticaux
            fig.update_yaxes(
                color=text_color,
                tickfont=dict(color=text_color),
                title_font=dict(color=text_color),
                gridcolor=grid_color,
                zerolinecolor="#475569",
                linecolor="#475569"
            )

            # Annotations et textes complémentaires
            fig.update_annotations(
                font=dict(color=text_color)
            )

            # Textes affichés directement sur les graphiques
            fig.update_traces(
                textfont=dict(color=text_color)
            )

        st.plotly_chart(
            fig,
            use_container_width=True,
            theme=None,
            config={"displayModeBar": False}
        )
    else:
        st.info(empty_message)

@st.dialog("Comparaison des offres", width="large")
def show_comparison(offers):
    """Fenêtre de comparaison des offres sélectionnées."""

    st.markdown(
        html_table(build_comparison_table(offers), max_height=480),
        unsafe_allow_html=True
    )

    if st.button("← Retour à la liste"):
        st.rerun()


def offers_selection_table(offers, offers_df):
    """Tableau à sélection multiple, cohérent avec les filtres."""

    selected = offers_table(
        ids=[offer["id"] for offer in offers],
        columns=list(offers_df.columns),
        rows=[
            [fmt(value) for value in row]
            for row in offers_df.itertuples(index=False)
        ]
    )

    return [offer for offer in offers if offer["id"] in selected]

# ==================================================
# SIDEBAR DE NAVIGATION
# ==================================================

PAGES = {
    "Vue générale": "fa-chart-pie",
    "Offres": "fa-table-list",
    "Comparaison": "fa-scale-balanced",
    "Administration": "fa-user-shield",
}

with st.sidebar:

    # LOGO YAS
    logo_left, logo_center, logo_right = st.columns([1, 2, 1])

    with logo_center:
        st.image(
            "frontend/assets/yas.logo.png",
            width=135,
        )

    # IDENTITÉ DU PROJET
    st.markdown(
        '<div class="side-brand">'
        '<div class="side-brand-title">'
        'VEILLE TÉLÉCOM'
        '</div>'
        '<div class="side-brand-country">'
        'MADAGASCAR'
        '</div>'
        '<small>BUSINESS INTELLIGENCE</small>'
        '</div>'
        '<div class="side-label">NAVIGATION</div>',
        unsafe_allow_html=True
    )

    # NAVIGATION : un bouton par section (icône Font Awesome via CSS)
    for index, page_name in enumerate(PAGES):
        is_active = st.session_state.page == page_name

        if st.button(
            page_name,
            key=f"nav_{index}",
            type="primary" if is_active else "secondary",
            use_container_width=True
        ):
            if (
                page_name == "Administration"
                and st.session_state.page != "Administration"
            ):
                load_dashboard_data.clear()

            st.session_state.page = page_name
            st.rerun()

    # PIED DE SIDEBAR
    st.markdown(
        '<div class="side-foot">'
        'Offres YAS · Airtel · Orange<br>'
        'Données actualisées toutes les 60 s'
        '</div>',
        unsafe_allow_html=True
    )

page = st.session_state.page


# ==================================================
# BANDEAU SUPÉRIEUR
# ==================================================

top = st.container(key="topbar")

with top:
    st.markdown(
        '<div class="topbar-row">'
        f'<div class="brand"><i class="fa-solid {PAGES[page]}"></i> {html.escape(page.upper())}'
        '<small>VEILLE TÉLÉCOM · MADAGASCAR</small></div>'
        '<div class="welcome">BIENVENUE, UTILISATEUR '
        '<span class="avatar"><i class="fa-solid fa-circle-user"></i></span></div>'
        '</div>',
        unsafe_allow_html=True
    )

    # ---------- Bouton de changement de thème ----------

    if st.button(
        "☀️" if st.session_state.dark_mode else "🌙",
        key="theme_toggle",
        help="Changer de thème"
    ):
        st.session_state.dark_mode = not st.session_state.dark_mode
        st.rerun()

# ==================================================
# CHARGEMENT DES DONNÉES ET FILTRES
# ==================================================

try:

    health = check_api_health()

    if health.get("status") != "ok":
        st.error("Le backend n'est pas opérationnel.")
        st.stop()

    offers_data, categories_data, new_offers_data = load_dashboard_data()

    offers = offers_data.get("offers", [])
    total_offers = offers_data.get("total", len(offers))
    categories = categories_data.get("categories", [])

    with top:
        f1, f2, f3, f4 = st.columns([1, 1, 1.3, 0.9])

        with f1:
            selected_operator = st.selectbox(
                "Opérateur",
                ["Tous"] + OPERATORS
            )

        with f2:
            selected_category = st.selectbox(
                "Catégorie",
                ["Toutes"] + sorted(categories)
            )

        with f3:
            search_name = st.text_input(
                "Rechercher une offre",
                placeholder="Nom de l'offre..."
            )

        with f4:
            if st.button(
                "↻ Actualiser",
                use_container_width=True
            ):
                load_dashboard_data.clear()
                st.session_state.refresh_count += 1
                st.rerun()

    # ---------- Application des filtres ----------

    filtered_offers = offers.copy()

    if selected_operator != "Tous":
        filtered_offers = [
            o for o in filtered_offers
            if o.get("operator") == selected_operator
        ]

    if selected_category != "Toutes":
        filtered_offers = [
            o for o in filtered_offers
            if o.get("category") == selected_category
        ]

    if search_name.strip():
        search = search_name.strip().casefold()
        filtered_offers = [
            o for o in filtered_offers
            if search in str(o.get("name") or "").casefold()
        ]

    with top:
        st.caption(
            f"{len(filtered_offers)} offre(s) affichée(s) "
            f"sur {total_offers} offre(s) disponibles."
        )

    # ---------- Animation d'entrée du contenu ----------
    # Le nom de l'animation change à chaque nouveau filtre / page / actualisation :
    # le navigateur la rejoue alors sur les cartes et les panneaux.

    signature = abs(hash((
        page,
        selected_operator,
        selected_category,
        search_name.strip(),
        st.session_state.refresh_count
    )))

    st.markdown(
        f"""
        <style>
        @keyframes enter_{signature} {{
            from {{ opacity: 0; transform: translateY(18px) scale(0.985); }}
            to   {{ opacity: 1; transform: none; }}
        }}

        .kpi,
        [class*="st-key-panel_"] {{
            animation: enter_{signature} 0.6s cubic-bezier(0.2, 0.8, 0.2, 1) backwards;
        }}

        [data-testid="stColumn"]:nth-child(2) :is(.kpi, [class*="st-key-panel_"]) {{ animation-delay: 0.10s; }}
        [data-testid="stColumn"]:nth-child(3) :is(.kpi, [class*="st-key-panel_"]) {{ animation-delay: 0.20s; }}
        [data-testid="stColumn"]:nth-child(4) :is(.kpi, [class*="st-key-panel_"]) {{ animation-delay: 0.30s; }}
        </style>
        """,
        unsafe_allow_html=True
    )

    if not filtered_offers and page != "Administration":
        st.warning("Aucune offre ne correspond aux filtres.")
        st.stop()

    df = to_df(filtered_offers)

    # ==================================================
    # PAGE : VUE GÉNÉRALE  (≈ Profit Dashboard)
    # ==================================================

    if page == "Vue générale":

        internet = df["internet_mb"]
        calls = df["calls_minutes"]

        k1, k2, k3, k4 = st.columns(4)

        k1.markdown(
            kpi_card(
                "Total des offres",
                fmt(len(df)),
                [
                    ("YAS", fmt((df["operator"] == "YAS").sum())),
                    ("Airtel", fmt((df["operator"] == "AIRTEL").sum())),
                    ("Orange", fmt((df["operator"] == "ORANGE").sum())),
                ],
                "blue"
            ),
            unsafe_allow_html=True
        )

        new_ids = {o["id"] for o in new_offers_data.get("offers", [])}
        new_df = df[df["id"].isin(new_ids)]

        k2.markdown(
            kpi_card(
                "Nouvelles offres",
                fmt(len(new_df)),
                [
                    ("YAS", fmt((new_df["operator"] == "YAS").sum())),
                    ("Airtel", fmt((new_df["operator"] == "AIRTEL").sum())),
                    ("Orange", fmt((new_df["operator"] == "ORANGE").sum())),
                ],
                "blue"
            ),
            unsafe_allow_html=True
        )

        k3.markdown(
            kpi_card(
                "Internet moyen (Mo)",
                fmt(round(internet.mean(), 0)),
                [
                    ("Médiane", fmt(round(internet.median(), 0))),
                    ("Max", fmt(internet.max())),
                ],
                "orange"
            ),
            unsafe_allow_html=True
        )

        k4.markdown(
            kpi_card(
                "Appels moyens (min)",
                fmt(round(calls.mean(), 0)),
                [
                    ("Médiane", fmt(round(calls.median(), 0))),
                    ("Max", fmt(calls.max())),
                ],
                "orange"
            ),
            unsafe_allow_html=True
        )

        st.write("")

        with panel("synthese"):
            panel_title(
                "Synthèse par opérateur",
                "Indicateurs moyens du portefeuille d'offres"
            )
            table_df, totals = summary_by_operator(df)
            st.markdown(
                html_table(table_df, totals, max_height=260),
                unsafe_allow_html=True
            )

        st.write("")

        with panel("detail"):
            panel_title(
                "Détail par opérateur et par catégorie",
                "Sous-total en jaune pour chaque opérateur"
            )
            table_df, totals = summary_by_category(df)
            st.markdown(
                html_table(table_df, totals, max_height=340),
                unsafe_allow_html=True
            )

    # ==================================================
    # PAGE : OFFRES
    # ==================================================

    elif page == "Offres":

        offers_df = prepare_offer_table(filtered_offers)

        with panel("liste"):
            panel_title(
                "Liste détaillée des offres",
                f"{len(offers_df)} offre(s)"
            )
            selected = offers_selection_table(filtered_offers, offers_df)

            st.caption(
                f"{len(selected)} offre(s) sélectionnée(s). "
                "Cochez-en au moins deux pour comparer."
            )

            if st.button(
                "Comparer la sélection",
                type="primary",
                disabled=len(selected) < 2
            ):
                show_comparison(selected)

        st.write("")

        with panel("download"):
            st.download_button(
                "Télécharger les offres au format CSV",
                data=offers_df.to_csv(
                    index=False
                ).encode("utf-8-sig"),
                file_name="offres_telecom_madagascar.csv",
                mime="text/csv"
            )

    # ==================================================
    # PAGE : COMPARAISON  (≈ Prospect Dashboard)
    # ==================================================

    elif page == "Comparaison":

        with panel("trend"):
            limit = st.radio(
                "Nombre d'offres affichées",
                [15, 30, 50, None],
                format_func=lambda n: "Toutes les offres" if n is None else f"{n} offres",
                horizontal=True,
                key="comparison_chart_limit"
            )

            show_chart(
                create_price_trend_chart(filtered_offers, limit=limit),
                "Aucune donnée prix / Internet à afficher."
            )

        st.write("")

        c1, c2, c3 = st.columns(3)

        with c1:
            with panel("cat"):
                show_chart(
                    create_category_chart(filtered_offers),
                    "Aucune donnée par catégorie."
                )

        with c2:
            with panel("op"):
                show_chart(
                    create_operator_chart(filtered_offers),
                    "Aucune donnée par opérateur."
                )

        with c3:
            with panel("tree"):
                show_chart(
                    create_treemap_chart(filtered_offers),
                    "Aucune donnée à afficher."
                )

        st.write("")

        t1, t2 = st.columns(2)

        with t1:
            with panel("top_price"):
                show_chart(
                    create_top_price_chart(filtered_offers),
                    "Aucun prix disponible."
                )

        with t2:
            with panel("top_internet"):
                show_chart(
                    create_top_internet_chart(filtered_offers),
                    "Aucun volume Internet disponible."
                )
                
        # ==================================================
        # COMPARAISON PAR FAMILLE D'OFFRES
        # ==================================================

        st.divider()

        st.subheader("Classement des offres par famille")

        family_options = {
            "Data": "data",
            "Mixte": "mixte",
            "Voix-SMS": "voix_sms",
        }

        selected_family_label = st.selectbox(
            "Famille d'offres",
            options=list(family_options.keys()),
            key="comparison_family"
        )

        selected_family = family_options[selected_family_label]

        metric_options_by_family = {
            "data": {
                "Prix par Go": "price_per_go_ariary",
            },
            "mixte": {
                "Prix par Go": "price_per_go_ariary",
                "Prix par SMS connu": "price_per_sms_known_ariary",
            },
            "voix_sms": {
                "Prix par minute": "price_per_minute_ariary",
                "Prix par SMS connu": "price_per_sms_known_ariary",
            },
        }

        metric_options = metric_options_by_family[selected_family]

        selected_metric_label = st.selectbox(
            "Indicateur de comparaison",
            options=list(metric_options.keys()),
            key=f"comparison_metric_{selected_family}"
        )

        selected_metric = metric_options[selected_metric_label]

        try:
            family_comparison = get_family_comparison(
                selected_family,
                selected_metric
            )

            comparison_offers = family_comparison.get("offers", [])

            if comparison_offers:
                st.caption(
                    f"{family_comparison.get('total', len(comparison_offers))} "
                    "offre(s) disponible(s), classée(s) par prix croissant."
                )

                comparison_df = pd.DataFrame(comparison_offers)

                st.dataframe(
                    comparison_df,
                    use_container_width=True,
                    hide_index=True
                )
            else:
                st.info(
                    "Aucune offre ne possède de valeur disponible "
                    "pour cet indicateur."
                )

        except APIError as exc:
            st.error(
                f"Impossible de charger la comparaison par famille : {exc}"
            )
    # ==================================================
    # PAGE : ADMINISTRATION DES OFFRES
    # ==================================================

    elif page == "Administration":

        with st.container(key="admin_space"):

            st.markdown(
                '<div class="adm-hero">'
                '<div class="adm-hero-icon"><i class="fa-solid fa-user-shield"></i></div>'
                '<div>'
                '<div class="adm-hero-title">Espace administrateur</div>'
                '<div class="adm-hero-text">'
                'Les corrections enregistrées restent prioritaires sur les '
                'prochaines collectes automatiques. L\'opérateur et l\'identifiant '
                'externe ne sont pas modifiables.'
                '</div>'
                '</div>'
                '</div>',
                unsafe_allow_html=True
            )

            if not st.session_state.admin_token:

                with st.form("admin_login_form"):
                    st.markdown(
                        '<div class="adm-login-head">'
                        '<div class="adm-login-icon"><i class="fa-solid fa-lock"></i></div>'
                        '<div class="adm-login-title">Connexion administrateur</div>'
                        '<div class="adm-login-sub">Accès réservé à la gestion des offres</div>'
                        '</div>',
                        unsafe_allow_html=True
                    )
                    username = st.text_input("Identifiant")
                    password = st.text_input("Mot de passe", type="password")
                    login_submitted = st.form_submit_button(
                        "Se connecter",
                        use_container_width=True
                    )

                if login_submitted:
                    try:
                        session = admin_login(username, password)
                        st.session_state.admin_token = session["access_token"]
                        st.session_state.admin_username = session["username"]
                        st.success("Connexion administrateur réussie.")
                        st.rerun()
                    except APIError as error:
                        st.error(str(error))

            else:

                head_left, head_right = st.columns([4, 1])
                with head_left:
                    st.success(
                        f"Connecté en tant que "
                        f"{st.session_state.admin_username}"
                    )
                if st.session_state.pop(
                    "admin_restore_success",
                    False
                ):
                    st.success(
                        "Les données issues des collectes sont de nouveau "
                        "utilisées."
                    )
                with head_right:
                    if st.button("Déconnexion", use_container_width=True):
                        st.session_state.admin_token = None
                        st.session_state.admin_username = None
                        st.rerun()

                st.divider()
                admin_section(
                    "Ajouter une offre",
                    "fa-circle-plus",
                    "Enregistrez une nouvelle offre qui sera disponible "
                    "dans les comparaisons et les graphiques."
                )

                admin_section(
                    "Gestion des offres créées manuellement",
                    "fa-trash-can",
                    "Sélectionnez les offres manuelles à supprimer."
                )

                render_manual_offers(
                    st.session_state.admin_token,
                    on_deleted=load_dashboard_data.clear
                )

                st.divider()

                if st.session_state.manual_offer_success:
                    st.success(
                        st.session_state.pop("manual_offer_success")
                    )

                with st.form("admin_manual_offer_form"):

                    st.markdown("**Informations commerciales**")

                    col1, col2 = st.columns(2)

                    with col1:
                        manual_operator = st.selectbox(
                            "Opérateur",
                            ["YAS", "AIRTEL", "ORANGE"],
                            key="manual_offer_operator"
                        )

                        manual_name = st.text_input(
                            "Nom de l'offre *",
                            key="manual_offer_name"
                        )

                        manual_category = st.selectbox(
                            "Catégorie",
                            ["internet", "appels", "sms", "mixte"],
                            key="manual_offer_category"
                        )

                    with col2:
                        manual_price = st.number_input(
                            "Prix (Ar) *",
                            min_value=0.0,
                            step=100.0,
                            key="manual_offer_price"
                        )

                        manual_description = st.text_area(
                            "Description",
                            key="manual_offer_description"
                        )

                    st.markdown("**Validité**")

                    col1, col2 = st.columns(2)

                    with col1:
                        manual_validity_value = st.number_input(
                            "Durée de validité",
                            min_value=0.0,
                            value=None,
                            step=1.0,
                            key="manual_offer_validity"
                        )

                    with col2:
                        manual_validity_unit = st.selectbox(
                            "Unité de validité",
                            ["jour", "jours", "heure", "heures", "semaine", "mois"],
                            key="manual_offer_validity_unit"
                        )

                    st.markdown("**Droits inclus**")

                    col1, col2 = st.columns(2)

                    with col1:
                        manual_internet = st.number_input(
                            "Volume Internet (MB)",
                            min_value=0.0,
                            value=None,
                            step=100.0,
                            key="manual_offer_internet"
                        )

                        manual_calls = st.number_input(
                            "Durée des appels (minutes)",
                            min_value=0.0,
                            value=None,
                            step=1.0,
                            key="manual_offer_calls"
                        )

                        manual_call_credit = st.number_input(
                            "Crédit d'appel (Ar)",
                            min_value=0.0,
                            value=None,
                            step=100.0,
                            key="manual_offer_call_credit"
                        )

                    with col2:
                        manual_sms_same = st.number_input(
                            "SMS même réseau",
                            min_value=0.0,
                            value=None,
                            step=1.0,
                            key="manual_offer_sms_same"
                        )

                        manual_sms_other = st.number_input(
                            "SMS autres réseaux",
                            min_value=0.0,
                            value=None,
                            step=1.0,
                            key="manual_offer_sms_other"
                        )

                        manual_sms_all = st.number_input(
                            "SMS tous réseaux",
                            min_value=0.0,
                            value=None,
                            step=1.0,
                            key="manual_offer_sms_all"
                        )

                        manual_sms_unspecified = st.number_input(
                            "SMS réseau non précisé",
                            min_value=0.0,
                            value=None,
                            step=1.0,
                            key="manual_offer_sms_unspecified"
                        )

                    st.markdown("**Informations complémentaires**")

                    manual_benefits = st.text_area(
                        "Avantages supplémentaires "
                        "(un avantage par ligne)",
                        key="manual_offer_benefits"
                    )

                    col1, col2 = st.columns(2)

                    with col1:
                        manual_activation_code = st.text_input(
                            "Code d'activation",
                            key="manual_offer_activation"
                        )

                    with col2:
                        manual_channel = st.text_input(
                            "Canal de souscription",
                            key="manual_offer_channel"
                        )

                    manual_conditions = st.text_area(
                        "Conditions particulières",
                        key="manual_offer_conditions"
                    )

                    manual_offer_submitted = st.form_submit_button(
                        "Créer l'offre",
                        type="primary",
                        use_container_width=True
                    )

                if manual_offer_submitted:

                    if not manual_name.strip():
                        st.error("Le nom de l'offre est obligatoire.")

                    else:
                        sms_values = {
                            "same_network": manual_sms_same,
                            "other_networks": manual_sms_other,
                            "all_networks": manual_sms_all,
                            "unspecified": manual_sms_unspecified
                        }

                        sms_values = {
                            key: value
                            for key, value in sms_values.items()
                            if value is not None
                        }

                        validity_data = None

                        if manual_validity_value is not None:
                            validity_data = {
                                "value": manual_validity_value,
                                "unit": manual_validity_unit
                            }

                        benefits_data = [
                            line.strip()
                            for line in manual_benefits.splitlines()
                            if line.strip()
                        ]

                        manual_payload = {
                            "operator": manual_operator,
                            "name": manual_name.strip(),
                            "category": manual_category,
                            "price_ariary": manual_price,
                            "description": manual_description.strip() or None,
                            "validity": validity_data,
                            "internet_mb": manual_internet,
                            "calls_minutes": manual_calls,
                            "call_credit_ariary": manual_call_credit,
                            "sms": sms_values or None,
                            "benefits": benefits_data,
                            "activation_code": (
                                manual_activation_code.strip() or None
                            ),
                            "channel": manual_channel.strip() or None,
                            "conditions": manual_conditions.strip() or None
                        }

                        try:
                            result = create_manual_offer(
                                manual_payload,
                                st.session_state.admin_token
                            )

                            load_dashboard_data.clear()

                            st.session_state.manual_offer_success = (
                                f"Offre « {result['name']} » créée "
                                "avec succès."
                            )

                            st.rerun()

                        except APIError as error:
                            detail = error.detail

                            if (
                                error.status_code == 409
                                and isinstance(detail, dict)
                                and detail.get("code")
                                == "SIMILAR_NAME_CONFIRMATION_REQUIRED"
                            ):
                                st.session_state.manual_offer_pending_confirmation = (
                                    manual_payload
                                )
                                st.session_state.manual_offer_pending_detail = (
                                    detail
                                )
                                st.rerun()
                            else:
                                st.error(str(error))
                if st.session_state.manual_offer_pending_confirmation:
                    pending_detail = st.session_state.manual_offer_pending_detail or {}
                    matched_name = pending_detail.get(
                        "message",
                        "Une offre similaire existe déjà."
                    )

                    st.warning(
                        f"{matched_name} "
                        "Vérifiez qu'il s'agit bien d'une offre différente "
                        "avant de confirmer."
                    )

                    if st.button(
                        "Confirmer la création",
                        type="primary",
                        key="confirm_similar_manual_offer"
                    ):
                        pending_payload = (
                            st.session_state.manual_offer_pending_confirmation.copy()
                        )
                        pending_payload["confirm_similar_name"] = True

                        try:
                            result = create_manual_offer(
                                pending_payload,
                                st.session_state.admin_token
                            )

                            st.session_state.manual_offer_pending_confirmation = None
                            st.session_state.manual_offer_pending_detail = None

                            load_dashboard_data.clear()

                            st.session_state.manual_offer_success = (
                                f"Offre « {result['name']} » créée "
                                "avec succès."
                            )

                            st.rerun()

                        except APIError as error:
                            st.error(str(error))

                admin_section(
                    "Sélection de l'offre",
                    "fa-list-check",
                    "Choisissez l'offre dont vous souhaitez corriger les données."
                )

                offer_choices = sorted(
                    offers,
                    key=lambda item: (
                        item.get("operator", ""),
                        item.get("name", "")
                    )
                )

                offer_ids = [item["id"] for item in offer_choices]

                restore_selected_id = st.session_state.pop(
                    "admin_restore_selected_offer_id",
                    None
                )

                saved_selected_id = st.session_state.get(
                    "admin_selected_offer_id"
                )

                if restore_selected_id in offer_ids:
                    default_selected_id = restore_selected_id
                elif saved_selected_id in offer_ids:
                    default_selected_id = saved_selected_id
                else:
                    default_selected_id = offer_ids[0]

                selected_offer_id = st.selectbox(
                    "Choisir une offre à modifier",
                    offer_ids,
                    index=offer_ids.index(default_selected_id),
                    format_func=lambda offer_id: next(
                        (
                            f'{item.get("operator")} · {item.get("name")} '
                            f'(ID {offer_id})'
                            for item in offer_choices
                            if item["id"] == offer_id
                        ),
                        str(offer_id)
                    )
                )

                st.session_state["admin_selected_offer_id"] = (
                    selected_offer_id
                )

                selected_offer = next(
                    item for item in offer_choices
                    if item["id"] == selected_offer_id
                )

                admin_offer_summary(selected_offer)

                admin_section(
                    "Informations commerciales",
                    "fa-tags",
                    "Nom, prix, catégorie, validité et canal de souscription"
                )
                name_key = f"admin_offer_name_{selected_offer_id}"

                if name_key not in st.session_state:
                    st.session_state[name_key] = (
                        selected_offer.get("name") or ""
                    )

                with st.form(f"offer_edit_form_{selected_offer_id}"):

                    name = st.text_input(
                        "Nom de l'offre",
                        key=name_key
                    )
                    description = st.text_area(
                        "Description",
                        value=selected_offer.get("description") or ""
                    )

                    col_price, col_currency = st.columns(2)
                    with col_price:
                        price = st.number_input(
                            "Prix",
                            min_value=0.0,
                            value=(float(selected_offer["price_ariary"]) if selected_offer.get("price_ariary") is not None else None),
                            step=100.0
                        )
                    with col_currency:
                        currency = st.text_input(
                            "Devise",
                            value=selected_offer.get("currency") or "Ar"
                        )

                    col_category, col_family, col_subcategory = st.columns(3)
                    categories_allowed = ["internet", "appels", "sms", "mixte"]
                    families_allowed = ["data", "voix_sms", "mixte"]
                    current_category = selected_offer.get("category") or "internet"
                    current_family = selected_offer.get("family") or "data"

                    with col_category:
                        category = st.selectbox(
                            "Catégorie",
                            categories_allowed,
                            index=(
                                categories_allowed.index(current_category)
                                if current_category in categories_allowed else 0
                            )
                        )
                    with col_family:
                        family = st.selectbox(
                            "Famille",
                            families_allowed,
                            index=(
                                families_allowed.index(current_family)
                                if current_family in families_allowed else 0
                            )
                        )
                    with col_subcategory:
                        subcategory = st.text_input(
                            "Sous-catégorie",
                            value=selected_offer.get("subcategory") or ""
                        )

                    validity = selected_offer.get("validity") or {}
                    col_validity, col_unit = st.columns(2)
                    with col_validity:
                        validity_value = st.number_input(
                            "Durée de validité",
                            min_value=0.0,
                            value=(float(validity["value"]) if validity.get("value") is not None else None),
                            step=1.0
                        )
                    validity_units = [
                        "jour", "jours", "heure", "heures", "semaine", "mois"
                    ]
                    current_unit = validity.get("unit") or "jour"
                    with col_unit:
                        validity_unit = st.selectbox(
                            "Unité de validité",
                            validity_units,
                            index=(
                                validity_units.index(current_unit)
                                if current_unit in validity_units else 0
                            )
                        )

                    activation_code = st.text_input(
                        "Code d'activation",
                        value=selected_offer.get("activation_code") or ""
                    )
                    channel = st.text_input(
                        "Canal de souscription",
                        value=selected_offer.get("channel") or ""
                    )

                    admin_section(
                        "Avantages et consommations",
                        "fa-gift",
                        "Internet, appels, crédit, SMS et conditions"
                    )
                    col_internet, col_calls, col_credit = st.columns(3)
                    with col_internet:
                        internet_mb = st.number_input(
                            "Internet (Mo)",
                            min_value=0.0,
                            value=(float(selected_offer["internet_mb"]) if selected_offer.get("internet_mb") is not None else None),
                            step=100.0
                        )
                    with col_calls:
                        calls_minutes = st.number_input(
                            "Appels (minutes)",
                            min_value=0.0,
                            value=(float(selected_offer["calls_minutes"]) if selected_offer.get("calls_minutes") is not None else None),
                            step=1.0
                        )
                    with col_credit:
                        call_credit = st.number_input(
                            "Crédit d'appel (Ar)",
                            min_value=0.0,
                            value=(float(selected_offer["call_credit_ariary"]) if selected_offer.get("call_credit_ariary") is not None else None),
                            step=100.0
                        )

                    sms_data = selected_offer.get("sms") or {}
                    admin_section("SMS", "fa-message", small=True)
                    sms1, sms2, sms3, sms4 = st.columns(4)
                    with sms1:
                        sms_same = st.number_input(
                            "Même réseau",
                            min_value=0.0,
                            value=(float(sms_data["same_network"]) if sms_data.get("same_network") is not None else None),
                            step=1.0
                        )
                    with sms2:
                        sms_other = st.number_input(
                            "Autres réseaux",
                            min_value=0.0,
                            value=(float(sms_data["other_networks"]) if sms_data.get("other_networks") is not None else None),
                            step=1.0
                        )
                    with sms3:
                        sms_all = st.number_input(
                            "Tous réseaux",
                            min_value=0.0,
                            value=(float(sms_data["all_networks"]) if sms_data.get("all_networks") is not None else None),
                            step=1.0
                        )
                    with sms4:
                        sms_unspecified = st.number_input(
                            "Non précisés",
                            min_value=0.0,
                            value=(float(sms_data["unspecified"]) if sms_data.get("unspecified") is not None else None),
                            step=1.0
                        )

                    benefits = st.text_area(
                        "Autres avantages (un par ligne)",
                        value="\n".join(selected_offer.get("benefits") or [])
                    )
                    conditions = st.text_area(
                        "Conditions et précisions",
                        value=selected_offer.get("conditions") or ""
                    )
                    reason = st.text_input(
                        "Motif de la correction (facultatif)",
                        key=f"admin_offer_reason_{selected_offer_id}"
                    )

                    submitted = st.form_submit_button(
                        "Enregistrer les corrections",
                        type="primary",
                        use_container_width=True
                    )


                if submitted:
                    override_candidates = {
                        "name": name,
                        "description": description,
                        "price_ariary": price,
                        "currency": currency,
                        "category": category,
                        "family": family,
                        "subcategory": subcategory or None,
                        "validity": {
                            "value": validity_value,
                            "unit": validity_unit
                        },
                        "activation_code": activation_code or None,
                        "channel": channel or None,
                        "internet_mb": internet_mb,
                        "calls_minutes": calls_minutes,
                        "call_credit_ariary": call_credit,
                        "sms": {
                            "same_network": sms_same,
                            "other_networks": sms_other,
                            "all_networks": sms_all,
                            "unspecified": sms_unspecified
                        },
                        "benefits": [
                            line.strip()
                            for line in benefits.splitlines()
                            if line.strip()
                        ],
                        "conditions": conditions or None
                    }

                    original_values = {
                        "name": selected_offer.get("name") or "",
                        "description": selected_offer.get("description") or "",
                        "price_ariary": selected_offer.get("price_ariary"),
                        "currency": selected_offer.get("currency") or "Ar",
                        "category": current_category,
                        "family": current_family,
                        "subcategory": selected_offer.get("subcategory") or None,
                        "validity": {
                            "value": validity.get("value"),
                            "unit": current_unit
                        },
                        "activation_code": selected_offer.get("activation_code") or None,
                        "channel": selected_offer.get("channel") or None,
                        "internet_mb": selected_offer.get("internet_mb"),
                        "calls_minutes": selected_offer.get("calls_minutes"),
                        "call_credit_ariary": selected_offer.get("call_credit_ariary"),
                        "sms": {
                            "same_network": sms_data.get("same_network"),
                            "other_networks": sms_data.get("other_networks"),
                            "all_networks": sms_data.get("all_networks"),
                            "unspecified": sms_data.get("unspecified")
                        },
                        "benefits": selected_offer.get("benefits") or [],
                        "conditions": selected_offer.get("conditions") or None
                    }

                    override_values = {
                        field: value
                        for field, value in override_candidates.items()
                        if value != original_values[field]
                    }

                    if not override_values:
                        st.info("Aucune modification détectée. Rien à enregistrer.")
                    else:
                        try:
                            save_offer_override(
                                selected_offer_id,
                                override_values,
                                reason or None,
                                st.session_state.admin_token
                            )
                            load_dashboard_data.clear()
                            st.success(
                                "Les corrections ont été enregistrées et "
                                "sont désormais prioritaires."
                            )
                            st.rerun()
                        except APIError as error:
                            st.error(str(error))


                st.divider()
                admin_section(
                    "Historique des versions commerciales",
                    "fa-calendar-days",
                    "Consulte les évolutions du prix, de la validité et des dates commerciales"
                )

                try:
                    version_history = get_offer_version_history(
                        selected_offer_id,
                        st.session_state.admin_token
                    )

                    if version_history.get("history"):
                        for version in version_history["history"]:
                            version_number = version.get("version_number")
                            offer_name = version.get("offer_name") or "Sans nom"

                            with st.expander(
                                f"Version {version_number} · {offer_name}"
                            ):
                                col1, col2 = st.columns(2)

                                with col1:
                                    price = version.get("price")
                                    currency = version.get("currency") or "Ar"

                                    st.write(
                                        "**Prix :** "
                                        + (
                                            f"{price} {currency}"
                                            if price is not None
                                            else "Non renseigné"
                                        )
                                    )

                                    validity_value = version.get("validity_value")
                                    validity_unit = version.get("validity_unit") or ""

                                    st.write(
                                        "**Validité :** "
                                        + (
                                            f"{validity_value} {validity_unit}".strip()
                                            if validity_value is not None
                                            else "Non renseignée"
                                        )
                                    )

                                    st.write(
                                        "**Canal :** "
                                        + (version.get("channel") or "Non renseigné")
                                    )

                                with col2:
                                    st.write(
                                        "**Début commercial :** "
                                        + (version.get("valid_from") or "Non renseigné")
                                    )

                                    st.write(
                                        "**Fin commerciale :** "
                                        + (version.get("valid_until") or "Non renseigné")
                                    )

                                    st.write(
                                        "**Enregistrée le :** "
                                        + (version.get("recorded_at") or "Non renseigné")
                                    )

                                if version.get("activation_code"):
                                    st.caption(
                                        f'Code d’activation : {version["activation_code"]}'
                                    )
                    else:
                        st.info(
                            "Aucune version commerciale enregistrée pour cette offre."
                        )

                except APIError as error:
                    st.error(str(error))


                st.divider()
                admin_section(
                    "Historique des corrections",
                    "fa-clock-rotate-left",
                    "Chaque modification est tracée avec son auteur et sa date"
                )
                try:
                    history = get_offer_override_history(
                        selected_offer_id,
                        st.session_state.admin_token
                    )
                    if history.get("history"):
                        for entry in history["history"]:
                            with st.expander(
                                f'{entry["action"].capitalize()} · '
                                f'{entry["changed_by"]} · {entry["changed_at"]}'
                            ):
                                st.write("Anciennes valeurs")
                                st.json(entry["old_values"])
                                st.write("Nouvelles valeurs")
                                st.json(entry["new_values"])
                                if entry.get("reason"):
                                    st.caption(f'Motif : {entry["reason"]}')
                    else:
                        st.info("Aucune correction enregistrée pour cette offre.")
                except APIError as error:
                    st.error(str(error))

                st.divider()
                admin_section(
                    "Restaurer les données collectées",
                    "fa-rotate-left",
                    "Retire les corrections manuelles et réutilise les données des collectes"
                )
                restore_reason = st.text_input(
                    "Motif de restauration",
                    key=f"restore_reason_{selected_offer_id}"
                )

                if st.button(
                    "Retirer les corrections manuelles",
                    type="secondary",
                    key="admin_restore_offer_button"
                ):
                    try:
                        restore_offer(
                            selected_offer_id,
                            restore_reason or None,
                            st.session_state.admin_token
                        )

                        st.session_state.admin_restore_success = True
                        st.session_state.admin_restore_selected_offer_id = (
                            selected_offer_id
                        )

                        load_dashboard_data.clear()
                        st.rerun()

                    except APIError as error:
                        st.error(str(error))

                    except Exception:
                        st.error(
                            "Une erreur inattendue est survenue "
                            "lors de la restauration."
                        )

    # ---------- Chargement du logo YAS ----------

    logo_path = "frontend/assets/yas.logo.png"

    with open(logo_path, "rb") as logo_file:
        yas_logo_base64 = base64.b64encode(
            logo_file.read()
        ).decode("utf-8")
    # ---------- Pied de page ----------

    st.markdown(
        '<div class="app-footer">'

        '<div class="footer-grid">'

        # Colonne 1 : le projet
        '<div>'
        '<div class="footer-brand">'
        '<img src="data:image/png;base64,' + yas_logo_base64 + '" '
        'class="footer-yas-logo" alt="Logo YAS">'
        '<span>VEILLE TÉLÉCOM</span>'
        '</div>'
        '<div class="footer-text">'
        'Plateforme de suivi, d\'analyse et de comparaison '
        'des offres télécoms à Madagascar : Yas, Airtel et Orange.'
        '</div>'
        '</div>'

        # Colonne 2 : l'auteur
        '<div>'
        '<div class="footer-title">Réalisé par</div>'
        '<div class="footer-item">'
        '<span class="ico"><i class="fa-solid fa-user-graduate"></i></span>'
        '<span>TSIKINIAINA JEAN DUVAL Jordy<small>Stagiaire à Yas</small></span>'
        '</div>'
        '<div class="footer-item">'
        '<span class="ico"><i class="fa-solid fa-location-dot"></i></span>'
        '<span>Campus Yas Andraharo<small>Lieu du stage</small></span>'
        '</div>'
        '</div>'

        # Colonne 3 : contact
        '<div>'
        '<div class="footer-title">Contact</div>'
        '<div class="footer-item">'
        '<span class="ico"><i class="fa-solid fa-envelope"></i></span>'
        '<span><a href="mailto:jordytsikiniaina@gmail.com">'
        'jordytsikiniaina@gmail.com</a></span>'
        '</div>'
        '<div class="footer-item">'
        '<span class="ico"><i class="fa-solid fa-phone"></i></span>'
        '<span><a href="tel:+261385985079">038 59 850 79</a></span>'
        '</div>'
        '</div>'

        '</div>'

        '<div class="footer-bottom">'
        '<span>© 2026 Veille Télécom Madagascar · Tous droits réservés</span>'
        '<span>Business Intelligence · Projet de stage</span>'
        '</div>'

        '</div>',
        unsafe_allow_html=True
    )


# ==================================================
# GESTION DES ERREURS
# ==================================================

except APIError as error:
    st.error(f"Erreur API : {error}")

except Exception as error:
    st.error(
        "Une erreur inattendue est survenue "
        "lors du chargement du tableau de bord."
    )
    st.exception(error)