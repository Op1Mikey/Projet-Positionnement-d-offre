"""Tableau des offres avec cases à cocher, au style du dashboard."""

import streamlit as st

_JS = """
export default function ({ data, parentElement, setTriggerValue }) {
    const wrap = parentElement.querySelector(".offers-select");
    const scroll = wrap.scrollTop;
    const selected = new Set(data.selected);

    const table = document.createElement("table");
    table.className = "dash";

    const head = table.createTHead().insertRow();
    ["✓", ...data.columns].forEach((label) => {
        const th = document.createElement("th");
        th.textContent = label;
        head.appendChild(th);
    });

    const body = table.createTBody();
    data.rows.forEach((values, index) => {
        const id = data.ids[index];
        const row = body.insertRow();
        const box = document.createElement("input");
        box.type = "checkbox";
        box.checked = selected.has(id);
        box.setAttribute("aria-label", "Sélectionner " + values[1]);
        box.onchange = () => {
            box.checked ? selected.add(id) : selected.delete(id);
            setTriggerValue("selected", [...selected]);
        };
        row.insertCell().appendChild(box);
        values.forEach((value) => (row.insertCell().textContent = value));
    });

    wrap.replaceChildren(table);
    wrap.scrollTop = scroll;
}
"""

_CSS = """
.offers-select { max-height: 520px; }
.offers-select table.dash td:first-child { text-align: center; width: 36px; }
.offers-select table.dash td:nth-child(2) { text-align: left; font-weight: 650; }
.offers-select input { width: 16px; height: 16px; accent-color: #244A83; cursor: pointer; }
"""

_TABLE = st.components.v2.component(
    "offers_table",
    html='<div class="tbl-wrap offers-select"></div>',
    css=_CSS,
    js=_JS,
    isolate_styles=False,
)


def _store_selection():
    st.session_state.selected_ids = set(
        st.session_state["offers_table"]["selected"]
    )


def offers_table(ids, columns, rows):
    """Affiche le tableau et retourne les identifiants cochés et visibles."""

    selected = st.session_state.get("selected_ids", set()) & set(ids)
    st.session_state.selected_ids = selected

    _TABLE(
        key="offers_table",
        data={
            "ids": ids,
            "columns": columns,
            "rows": rows,
            "selected": sorted(selected),
        },
        on_selected_change=_store_selection,
    )

    return selected