# Simulateur PEA

Application web installable sur iPhone pour s'entraîner à passer des ordres fictifs sur les 40 valeurs du CAC 40, avec les frais d'un PEA chez Saxo Banque et des signaux techniques (moyennes mobiles et droite des moindres carrés).

**Adresse de l'app : https://cedricbrtrd1.github.io/VirtualTrading/**

## Installer l'app sur l'iPhone

1. Ouvrir l'adresse ci-dessus dans **Safari**.
2. Toucher **Partager**, puis **« Sur l'écran d'accueil »**.
3. Ouvrir l'app depuis sa nouvelle icône et y créer les portefeuilles : l'app installée et Safari gardent leurs données séparément.

## Fonctions

- **Portefeuille** : valeur, plus-values latentes et réalisées, frais payés, positions avec prix de revient unitaire (frais inclus), répartition, plafond de versements de 150 000 €. Plusieurs portefeuilles, chacun avec son statut tarifaire.
- **Marché** : les 40 valeurs du CAC 40, leur écart à la droite de tendance en écarts-types, fiche détaillée avec graphique (tendance ±1σ/±2σ, MM50, MM200).
- **Signaux** : score de −100 à +100 et carte des écarts à la tendance.
- **Ordres** : au marché, à cours limité ou stop, validité jour / à révocation / date, avis d'opéré détaillé, export CSV des mouvements.
- **Sauvegarde** : export et import d'un fichier JSON (Fichiers, iCloud Drive). La version Claude de l'app peut copier ses portefeuilles pour les importer ici.

## Reprendre son PEA réel

Pour partir du même point que le vrai portefeuille, même marché fermé : à la création d'un portefeuille, choisir **« Mon PEA réel »** (ou, pour un portefeuille existant, Réglages → **Saisir mes positions réelles**), puis renseigner :

- chaque ligne (valeur, quantité, prix de revient unitaire affiché par Saxo), reprise **sans courtage ni TTF** ;
- les espèces disponibles ;
- le **montant total réellement versé** sur le PEA : l'écart avec la valeur actuelle devient la performance de départ (gains et pertes déjà réalisés), et le plafond de 150 000 € en tient compte.

La case **« PEA ouvert depuis plus de 5 ans »** des réglages indique si les retraits sont possibles sans clôture.

## Frais simulés (Saxo Banque, PEA)

| Élément | Règle appliquée |
|---|---|
| Courtage Euronext | Classic 0,08 % · Platinum 0,05 % · VIP 0,03 %, minimum 2 € par ordre |
| Plafond légal PEA | courtage limité à 0,5 % du montant de l'ordre |
| TTF | 0,4 % à l'achat des sociétés françaises de plus d'1 Md€ de capitalisation ; exonérées : Airbus, ArcelorMittal, Eurofins Scientific, Euronext, Stellantis, STMicroelectronics ; achat revendu le même jour non taxé |
| Offre de bienvenue | 0 € de courtage sur les 39 valeurs du CAC 40 éligibles (activable par portefeuille, avec date de fin) |
| Droits de garde | 0 € |

Unibail-Rodamco-Westfield (SIIC) n'est pas éligible au PEA et ne peut pas être achetée.

## Méthode des signaux

```
ln(cours) = a + b·t + ε        (moindres carrés sur 6 mois, 1 an ou 2 ans)
écart z   = ε(aujourd'hui) / σ(ε)
pente     = exp(252·b) − 1     par an

V = borne(−z / 2, −1, +1)                       valorisation par rapport à la tendance
T = borne(pente / 25 %, −1, +1) × R²            force de la tendance
M = ±0,50 (MM courte vs longue) ± 0,25 (cours vs MM longue) ± 0,25 (pente de la MM longue sur 20 séances)
Score = 100 × (0,4·V + 0,3·T + 0,3·M)
```

Achat fort ≥ +60, achat ≥ +25, alléger ≤ −25, vente ≤ −60. Ce sont des indicateurs techniques calculés automatiquement, pas un conseil en investissement.

## Cours et mises à jour

- Source : Yahoo Finance, cours différés d'environ 15 minutes.
- `.github/workflows/cours.yml` : un relevé toutes les 15 minutes pendant la séance (du lundi au vendredi), l'historique de clôture chaque soir, puis la publication du site sur GitHub Pages.
- `scripts/update_prices.py` : le relevé (bibliothèque standard Python).
- `scripts/universe.json` : la liste des 40 valeurs et leurs caractéristiques (TTF, éligibilité PEA) ; à modifier si la composition du CAC 40 change.

### Exécution des ordres

- En séance, un ordre au marché s'exécute au dernier cours relevé, ou au cours saisi dans le ticket (pour coller au cours affiché par le courtier).
- Marché fermé, il est exécuté au cours d'ouverture de la séance suivante (ou tout de suite au dernier cours en « mode entraînement »).
- Les ordres limite et stop sont exécutés dès que l'ouverture, le plus haut ou le plus bas d'une séance atteint leur prix ; le jour où ils sont passés, seuls les cours relevés après eux comptent.
- Dividendes et fourchette achat/vente ne sont pas simulés.

## Données personnelles

Les portefeuilles sont enregistrés uniquement sur l'appareil. Le site est public mais ne contient aucune donnée personnelle.
