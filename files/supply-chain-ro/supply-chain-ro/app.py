"""Application Streamlit d'aide à la décision pour la supply chain."""
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

import supply_chain_ro as ro

st.set_page_config(page_title="Pilotage supply chain", page_icon="📦", layout="wide")

COULEURS_ABC = {"A": "#1f4e79", "B": "#2e8b8b", "C": "#b0b7c3"}


@st.cache_data
def charger():
    return ro.charger_donnees()


try:
    donnees = ro.classification_abc(charger())
except (FileNotFoundError, ValueError) as erreur:
    st.error(f"Impossible de charger data/supply_chain_data.csv : {erreur}")
    st.stop()

with st.sidebar:
    st.header("Paramètres")
    service = st.slider("Niveau de service (%)", 90, 99, 95) / 100
    cout_commande = st.number_input("Coût fixe par commande", 1.0, 10000.0, 50.0, 5.0)
    taux = st.slider("Taux annuel de possession (%)", 5, 50, 20) / 100
    choix_cout = st.radio("Coût unitaire", ["Coût de fabrication", "Prix de vente"])
    with st.expander("Hypothèses de demande"):
        jours = st.number_input("Jours couverts par les ventes", 1, 1095, 365)
        cv = st.slider("Variabilité de la demande (%)", 0, 100, 20) / 100
        marge = st.slider("Marge de surveillance au-dessus du ROP (%)", 0, 100, 20) / 100
    st.header("Filtres")
    types = st.multiselect("Type de produit", sorted(donnees["Product type"].unique()),
                           placeholder="Tous")
    classes = st.multiselect("Classe ABC", ["A", "B", "C"], placeholder="Toutes")

# La classe ABC est calculée sur tout le catalogue, puis les filtres sont appliqués
stocks = ro.calculer_stocks(
    donnees, service, cout_commande, taux,
    "Manufacturing costs" if choix_cout == "Coût de fabrication" else "Price",
    cv, jours, marge,
)
if types:
    stocks = stocks[stocks["Product type"].isin(types)]
if classes:
    stocks = stocks[stocks["Classe ABC"].isin(classes)]

st.title("Pilotage et optimisation de la supply chain")
if stocks.empty:
    st.warning("Aucun SKU ne correspond aux filtres. Élargissez la sélection.")
    st.stop()

k1, k2, k3, k4 = st.columns(4)
k1.metric("SKU à commander", int((stocks["Statut"] == ro.ORDRE_STATUTS[0]).sum()))
k2.metric("Chiffre d'affaires total", f"{stocks['Revenue generated'].sum():,.0f}".replace(",", " "))
k3.metric("Stock total (unités)", f"{stocks['Stock levels'].sum():,.0f}".replace(",", " "))
k4.metric("Taux de défaut moyen", f"{stocks['Defect rates'].mean():.2f} %")

onglet_stock, onglet_abc, onglet_log = st.tabs(
    ["Stocks et alertes", "Analyse ABC", "Fournisseurs et logistique"])

with onglet_stock:
    tri = ro.trier_par_urgence(stocks)
    tableau = tri[[
        "SKU", "Product type", "Classe ABC", "Statut", "Stock levels",
        "Point de commande (ROP)", "Stock de sécurité", "EOQ", "Lead times", "Supplier name",
    ]].rename(columns={
        "Product type": "Type", "Stock levels": "Stock actuel",
        "Lead times": "Délai (j)", "Supplier name": "Fournisseur",
    })
    st.dataframe(tableau, hide_index=True, width="stretch")
    st.download_button("Télécharger le tableau (CSV)",
                       tableau.to_csv(index=False, sep=";").encode("utf-8-sig"),
                       "alertes_stock.csv", "text/csv")

    maximum = len(tri)
    nombre = st.slider("SKU affichés (les plus urgents)", 1, maximum, min(20, maximum)) if maximum > 1 else 1
    vue = tri.head(nombre)
    fig = go.Figure([
        go.Bar(x=vue["SKU"], y=vue["Stock levels"], name="Stock actuel"),
        go.Bar(x=vue["SKU"], y=vue["Point de commande (ROP)"], name="ROP"),
    ])
    fig.update_layout(barmode="group", title="Stock actuel et point de commande",
                      yaxis_title="Unités")
    st.plotly_chart(fig, width="stretch")

with onglet_abc:
    # Le Pareto est recalculé sur la sélection ; les classes restent celles du catalogue
    pareto = stocks.sort_values("Revenue generated", ascending=False)
    cumul = pareto["Revenue generated"].cumsum() / max(pareto["Revenue generated"].sum(), 1e-9) * 100
    fig = go.Figure([
        go.Bar(x=pareto["SKU"], y=pareto["Revenue generated"], name="Chiffre d'affaires",
               marker_color=pareto["Classe ABC"].map(COULEURS_ABC).tolist()),
        go.Scatter(x=pareto["SKU"], y=cumul, name="Cumul (%)", yaxis="y2",
                   line={"color": "#d1495b"}),
    ])
    fig.update_layout(
        title="Diagramme de Pareto (A : bleu foncé, B : sarcelle, C : gris)",
        yaxis={"title": {"text": "Chiffre d'affaires"}},
        yaxis2={"title": {"text": "Cumul (%)"}, "overlaying": "y", "side": "right",
                "range": [0, 105]},
        legend={"orientation": "h"},
    )
    st.plotly_chart(fig, width="stretch")

    resume = stocks.groupby("Classe ABC", as_index=False).agg(
        SKU=("SKU", "count"), CA=("Revenue generated", "sum"))
    c1, c2 = st.columns(2)
    for colonne, valeur, titre in [(c1, "SKU", "Répartition des SKU"),
                                   (c2, "CA", "Répartition du chiffre d'affaires")]:
        colonne.plotly_chart(
            px.pie(resume, names="Classe ABC", values=valeur, title=titre, hole=0.45,
                   color="Classe ABC", color_discrete_map=COULEURS_ABC),
            width="stretch")

with onglet_log:
    for cle, libelle in [("Supplier name", "Fournisseur"), ("Transportation modes", "Mode de transport")]:
        st.subheader(f"Comparaison par {libelle.lower()}")
        agg = ro.agreger(stocks, cle).rename(columns={cle: libelle})
        st.dataframe(agg.round(2), hide_index=True, width="stretch")
        indicateurs = ["Coût moyen", "Délai moyen (j)", "Taux de défaut moyen (%)"]
        for colonne, indicateur in zip(st.columns(3), indicateurs):
            colonne.plotly_chart(
                px.bar(agg.sort_values(indicateur), x=libelle, y=indicateur, title=indicateur),
                width="stretch")
