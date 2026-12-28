# Aide à la décision et optimisation de la supply chain

Application Streamlit qui répond à trois questions : quels articles réapprovisionner, en quelle quantité, et avec quels fournisseurs et modes de transport.

## Fonctionnalités
- Alertes de réapprovisionnement triées par urgence, export CSV
- Classification ABC et diagramme de Pareto
- Comparaison des fournisseurs et des modes de transport (coût, délai, défauts)

## Données
`data/supply_chain_data.csv` : 100 SKU, 24 colonnes, sans colonne Date.

## Méthodologie
Notations : D demande annuelle, d demande journalière, L délai (`Lead times`, en jours), S coût de passation, i taux de possession, c coût unitaire, z = Φ⁻¹(niveau de service).

| Indicateur | Formule |
|---|---|
| Demande journalière | d = ventes / jours de la période |
| Stock de sécurité | SS = z · σ_d · √L, avec σ_d = CV · d |
| Point de commande | ROP = d · L + SS |
| Quantité économique (Wilson) | EOQ = √(2 · D · S / (i · c)) |

**Statuts** : « Commander maintenant » si stock ≤ ROP ; « Surveiller » si stock ≤ ROP × (1 + marge) ; sinon « Stock suffisant ».

**ABC** : SKU triés par chiffre d'affaires décroissant ; A jusqu'à 80 % du cumul, B jusqu'à 95 %, C ensuite. L'article qui fait franchir un seuil est rattaché à la classe qui précède ce seuil (A avant B, B avant C).

## Hypothèses et limites
- Les ventes sont supposées couvrir 365 jours (modifiable).
- Sans historique daté, σ_d ne peut pas être estimé : CV = 20 % par défaut (modifiable).
- Le délai est supposé constant ; la colonne `Lead time` (distincte de `Lead times`) n'est pas utilisée.
- `Revenue generated` ne correspond pas à `Price × Number of products sold` : le jeu de données est probablement synthétique ou d'agrégation non documentée.
- Les résultats illustrent une méthode et ne doivent pas piloter des commandes réelles sans validation.

## Structure
```
supply-chain-ro/
├── app.py
├── supply_chain_ro.py
├── requirements.txt
├── README.md
├── .gitignore
└── data/
    └── supply_chain_data.csv
```

## Installation et lancement
```bash
conda create -n supplychain python=3.11 -y
conda activate supplychain
pip install -r requirements.txt
streamlit run app.py
```

## Technologies
Python, pandas, NumPy, SciPy, Streamlit, Plotly
