"""Calculs métier et de Recherche Opérationnelle pour la supply chain."""
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import norm

CHEMIN_DONNEES = Path(__file__).parent / "data" / "supply_chain_data.csv"

COLONNES_NUMERIQUES = [
    "Price", "Number of products sold", "Revenue generated", "Stock levels",
    "Lead times", "Shipping times", "Shipping costs", "Manufacturing costs",
    "Defect rates", "Costs",
]
COLONNES_TEXTE = ["Product type", "SKU", "Supplier name", "Transportation modes"]

ORDRE_STATUTS = ["Commander maintenant", "Surveiller", "Stock suffisant"]


def charger_donnees(chemin=CHEMIN_DONNEES) -> pd.DataFrame:
    """Charge le CSV, vérifie les colonnes et nettoie les valeurs."""
    df = pd.read_csv(chemin)
    df.columns = df.columns.str.strip()

    manquantes = set(COLONNES_NUMERIQUES + COLONNES_TEXTE) - set(df.columns)
    if manquantes:
        raise ValueError(f"Colonnes manquantes : {', '.join(sorted(manquantes))}")

    for col in COLONNES_TEXTE:
        df[col] = df[col].astype(str).str.strip()
    for col in COLONNES_NUMERIQUES:
        valeurs = pd.to_numeric(df[col], errors="coerce").clip(lower=0)
        mediane = valeurs.median()
        df[col] = valeurs.fillna(0 if pd.isna(mediane) else mediane)

    return df.drop_duplicates(subset="SKU").reset_index(drop=True)


def classification_abc(df: pd.DataFrame) -> pd.DataFrame:
    """Classe les SKU selon le chiffre d'affaires cumulé (A 80 %, B 15 %, C 5 %)."""
    res = df.sort_values("Revenue generated", ascending=False).reset_index(drop=True)
    total = res["Revenue generated"].sum()
    part = res["Revenue generated"] / total if total > 0 else res["Revenue generated"] * 0
    res["Part CA (%)"] = part * 100
    res["CA cumulé (%)"] = part.cumsum() * 100
    # Le cumul AVANT l'article décide : l'article qui franchit un seuil reste dans la classe
    avant = res["CA cumulé (%)"] - res["Part CA (%)"]
    res["Classe ABC"] = np.select([avant < 80, avant < 95], ["A", "B"], default="C")
    if total <= 0:
        res["Classe ABC"] = "C"
    return res


def calculer_stocks(
    df: pd.DataFrame,
    niveau_service: float = 0.95,
    cout_commande: float = 50.0,
    taux_possession: float = 0.20,
    colonne_cout: str = "Manufacturing costs",
    cv_demande: float = 0.20,
    jours_periode: int = 365,
    marge_surveillance: float = 0.20,
) -> pd.DataFrame:
    """Calcule stock de sécurité, ROP, EOQ et statut d'alerte pour chaque SKU.

    Hypothèses (aucune colonne Date) : les ventes couvrent `jours_periode` jours et
    l'écart-type de la demande journalière vaut `cv_demande` x demande moyenne.
    """
    if not 0 < niveau_service < 1:
        raise ValueError("Le niveau de service doit être compris entre 0 et 1.")
    if jours_periode <= 0:
        raise ValueError("La durée de la période doit être positive.")

    res = df.copy()
    z = norm.ppf(niveau_service)
    demande_jour = res["Number of products sold"] / jours_periode
    delai = res["Lead times"]

    res["Demande annuelle"] = demande_jour * 365
    res["Stock de sécurité"] = np.ceil(z * cv_demande * demande_jour * np.sqrt(delai)).clip(lower=0)
    res["Point de commande (ROP)"] = np.ceil(demande_jour * delai + res["Stock de sécurité"])

    possession = taux_possession * res[colonne_cout]
    ratio = 2 * res["Demande annuelle"] * cout_commande / possession.where(possession > 0)
    res["EOQ"] = np.ceil(np.sqrt(ratio)).fillna(0)

    stock, rop = res["Stock levels"], res["Point de commande (ROP)"]
    res["Statut"] = np.select(
        [(rop > 0) & (stock <= rop), (rop > 0) & (stock <= rop * (1 + marge_surveillance))],
        ORDRE_STATUTS[:2],
        default=ORDRE_STATUTS[2],
    )
    # Taux de couverture : plus il est faible, plus la situation est urgente
    res["Couverture (stock/ROP)"] = stock / rop.where(rop > 0)
    return res


def trier_par_urgence(df: pd.DataFrame) -> pd.DataFrame:
    """Trie par statut, puis couverture croissante, puis chiffre d'affaires."""
    rang = df["Statut"].map({s: i for i, s in enumerate(ORDRE_STATUTS)})
    return (
        df.assign(_rang=rang)
        .sort_values(["_rang", "Couverture (stock/ROP)", "Revenue generated"],
                     ascending=[True, True, False])
        .drop(columns="_rang")
        .reset_index(drop=True)
    )


def agreger(df: pd.DataFrame, cle: str) -> pd.DataFrame:
    """Indicateurs moyens et volumes par fournisseur ou mode de transport."""
    return df.groupby(cle, as_index=False).agg(**{
        "Nombre de SKU": ("SKU", "count"),
        "Coût moyen": ("Costs", "mean"),
        "Coût d'expédition moyen": ("Shipping costs", "mean"),
        "Délai moyen (j)": ("Lead times", "mean"),
        "Délai d'expédition moyen (j)": ("Shipping times", "mean"),
        "Taux de défaut moyen (%)": ("Defect rates", "mean"),
        "Volume vendu": ("Number of products sold", "sum"),
    })
