# Simulateur PEA

Application web installable sur iPhone pour s'entraîner à passer des ordres fictifs sur le CAC 40, les grandes valeurs européennes et les principaux ETF éligibles au PEA, avec les frais d'un PEA chez Saxo Banque et des signaux techniques (moyennes mobiles et droite des moindres carrés).

**Adresse de l'app : https://cedricbrtrd1.github.io/VirtualTrading/**

## Installer l'app sur l'iPhone

1. Ouvrir l'adresse ci-dessus dans **Safari**.
2. Toucher **Partager**, puis **« Sur l'écran d'accueil »**.
3. Ouvrir l'app depuis sa nouvelle icône et y créer les portefeuilles : l'app installée et Safari gardent leurs données séparément.

## Fonctions

- **Portefeuille** : valeur, plus-values latentes et réalisées, frais payés, positions avec prix de revient unitaire (frais inclus), répartition, plafond de versements de 150 000 €. Plusieurs portefeuilles, chacun avec son statut tarifaire.
- **Marché** : 91 valeurs (CAC 40, 44 grandes valeurs européennes, 7 ETF), filtre **Tout / CAC 40 / Europe / ETF**, écart à la droite de tendance en écarts-types, indices CAC 40 et Euro Stoxx 50, fiche détaillée avec graphique (tendance ±1σ/±2σ, MM50, MM200).
- **Signaux** : score de −100 à +100 et carte des écarts à la tendance, avec le même filtre.
- **Ordres** : au marché, à cours limité ou stop, validité jour / à révocation / date, avis d'opéré détaillé, export CSV des mouvements.
- **Sauvegarde** : copies automatiques sur l'appareil, export et import d'un fichier JSON (Fichiers, iCloud Drive). La version Claude de l'app peut copier ses portefeuilles pour les importer ici.

## Robot de trading

Un portefeuille peut être confié à un robot : **Signaux → Robot de trading**, ou **Mes portefeuilles → Lancer un robot de trading**.

- Grandes valeurs uniquement (CAC 40, ou CAC 40 + Europe), sans levier, 4, 6 ou 8 lignes à parts égales (8 par défaut).
- Décision à la clôture du dernier jour de bourse de la semaine (du mois pour la stratégie défensive) ; ordres au marché exécutés à l'ouverture suivante, avec le courtage et les taxes de Saxo. Le robot travaille même app fermée : ses décisions sont rejouées à l'ouverture suivante de l'app, avec les cours de chaque séance.
- Avant de le lancer, une simulation sur les cinq dernières années (`data/long.json`, six ans de clôtures régénérés chaque semaine) compare les cinq stratégies au CAC 40 ou à l'Euro Stoxx 50 et à l'univers équipondéré.
- Pause à tout moment (les ordres en attente du robot sont annulés et le portefeuille redevient manuel), reprise ou arrêt dans les réglages du portefeuille.

| Stratégie | Achat | Vente | Rythme |
|---|---|---|---|
| Momentum (la plus étudiée) | parmi les N premières selon la hausse sur 12 mois hors dernier mois, divisée par la volatilité ; cours au-dessus de la MM200 ; aucun achat si l'indice est sous sa MM200 | sortie des 2N premières, ou cours sous 98 % de la MM200 | hebdomadaire |
| Décote moindres carrés | au moins un écart-type sous sa droite des moindres carrés (période de l'onglet Signaux, 1 an par défaut), pente positive et R² d'au moins 0,3 ; les plus décotées d'abord | retour sur la droite (décote résorbée), plus de 3 écarts-types sous la droite, ou pente devenue négative | hebdomadaire |
| Tendance | MM50 au-dessus de la MM200, cours au-dessus de la MM200, hausse sur 6 mois ; les plus fortes d'abord | cours sous 98 % de la MM200, ou MM50 repassée sous la MM200 | hebdomadaire |
| Défensive | parmi les N moins volatiles sur un an, cours au-dessus de la MM200 | hors des 2N moins volatiles, ou cours sous 97 % de la MM200 | mensuel |
| Score du simulateur | score de l'onglet Signaux ≥ +25, pente positive, cours au-dessus de la MM200 | score ≤ −25, ou cours sous 98 % de la MM200 | hebdomadaire |

Pour la stratégie Décote, la fiche du robot liste les candidates du jour avec leur PER et leur rendement (Yahoo Finance, relevés chaque soir), repris aussi dans les raisons d'achat : ces chiffres de valorisation sont indicatifs, car Yahoo ne fournit pas leur historique ; ils n'entrent donc ni dans les décisions ni dans les simulations.

Achat seulement en tête de classement mais conservation tant que la valeur reste dans le double du classement : c'est la technique la plus efficace pour limiter les frais de rotation (Novy-Marx et Velikov, 2016). Limites de la simulation : les valeurs testées sont les grandes capitalisations d'aujourd'hui (biais du survivant), les dividendes ne sont pas comptés et l'exécution est simulée au cours de clôture du lendemain de la décision. Ce n'est pas un conseil en investissement.

### Robot n° 2 : levier et intraday

Dans la fiche du robot, l'onglet **Levier et intraday** propose un second robot, à comparer au premier. Il reste dans le cadre du PEA : pas de vente à découvert ni de produit à effet de levier hors PEA, mais des ETF éligibles à levier ×2 (Amundi CAC 40 ×2 `LVC`, Euro Stoxx 50 ×2 `LVE`, MSCI USA ×2 `CL2`, Nasdaq-100 ×2 `LQQ`) et l'ETF inverse ×2 du CAC 40 (`BX4`), sans TTF.

| Stratégie | Règle | Rythme |
|---|---|---|
| Tendance ×2 (la plus étudiée) | ETF CAC 40 ×2 tant que le CAC 40 clôture au-dessus de sa MM200 (marge de 1 %), liquidités sinon — d'après Gayed et Bilello (2016) | chaque séance, à la clôture |
| Rotation ×2 | le plus fort sur 6 mois des quatre ETF ×2, s'il est au-dessus de sa MM200 ; changement seulement au-delà de 5 points d'écart | fin de semaine |
| Hausse ou baisse ×2 | ×2 au-dessus de la MM200 ; inverse ×2 en dessous si le CAC 40 baisse sur 3 mois ; liquidités entre les deux | chaque séance |
| Fin de séance (intraday) | CAC 40 à plus ou moins 0,2 % à 9 h 30 par rapport à la veille : achat du ×2 (ou de l'inverse ×2) à 17 h 00, revente au cours de clôture — d'après Gao, Han, Li et Zhou (2018) | chaque séance |
| Cassure d'ouverture (intraday) | sortie du range 9 h 00 – 9 h 30 du CAC 40 : achat du ×2 ou de l'inverse ×2, stop si l'indice revient dans le range, sinon vente à la clôture | chaque séance |

Les stratégies quotidiennes sont simulées sur cinq ans ; les stratégies intraday sur les barres de 15 minutes disponibles (`data/intraday.json`, une soixantaine de séances au départ, puis complété à chaque relevé). Les ventes « à la clôture » se font au cours de clôture officiel (fixing de 17 h 35). Un glissement de 0,05 % par ordre est compté en plus des frais (réglable). Jamais de position la nuit en intraday. La fiche rappelle ce que disent les études : l'effet de levier s'érode quand le marché oscille, et la très grande majorité des particuliers qui font de l'intraday perdent de l'argent après frais.

### Notifications des robots

Chaque robot a son interrupteur **Notifications sur l'iPhone**, sur sa carte. Les notifications passent par l'app gratuite [ntfy](https://apps.apple.com/app/ntfy/id1625396347) (sans compte) :

1. installer ntfy et s'abonner au sujet affiché par l'app (le même pour tous les robots) ;
2. toucher **Ouvrir GitHub** : la page de création du fichier `robots/<identifiant>.json` s'ouvre, déjà remplie ; valider avec **Commit changes** ;
3. revenir dans l'app et toucher **C'est validé**.

Ce fichier contient l'état du robot au moment de l'activation (espèces, lignes, ordres en attente, réglages). Après chaque relevé de cours, l'action GitHub exécute le code même de l'app avec Node (`scripts/robots.mjs`), rejoue le robot et envoie sur ntfy les nouveaux ordres et les exécutions (et, pour les robots intraday, le plan de la séance et son résultat). Une notification de bienvenue arrive quelques minutes après la validation.

- Pour arrêter : décocher l'interrupteur, GitHub s'ouvre pour supprimer le fichier. Mettre le robot en pause, l'arrêter, réinitialiser ou supprimer le portefeuille propose aussi cette suppression.
- Un ordre manuel ou un versement sur le portefeuille du robot n'est pas vu par la copie GitHub : la carte indique alors « à revalider » (décocher puis recocher).
- Le dépôt étant public, le fichier et le nom du sujet sont visibles : ils ne contiennent que des positions et des ordres fictifs. Ce qui a déjà été notifié est gardé dans le cache des actions GitHub.

## Reprendre son PEA réel

Pour partir du même point que le vrai portefeuille, même marché fermé : à la création d'un portefeuille, choisir **« Mon PEA réel »** (ou, pour un portefeuille existant, Réglages → **Saisir mes positions réelles**), puis renseigner :

- chaque ligne (valeur, quantité, prix de revient unitaire affiché par Saxo), reprise **sans courtage ni TTF** ;
- les espèces disponibles ;
- le **montant total réellement versé** sur le PEA : l'écart avec la valeur actuelle devient la performance de départ (gains et pertes déjà réalisés), et le plafond de 150 000 € en tient compte.

La case **« PEA ouvert depuis plus de 5 ans »** des réglages indique si les retraits sont possibles sans clôture.

## Frais simulés (Saxo Banque, PEA)

| Élément | Règle appliquée |
|---|---|
| Courtage Euronext (Paris, Amsterdam, Bruxelles) | Classic 0,08 % · Platinum 0,05 % · VIP 0,03 %, minimum 2 € par ordre |
| Courtage Xetra, Milan, Helsinki | mêmes taux, minimum 3 € par ordre |
| Courtage Madrid (BME) | Classic 0,12 % · Platinum 0,08 % · VIP 0,05 %, minimum 5 € par ordre |
| Plafond légal PEA | courtage limité à 0,5 % du montant de l'ordre |
| TTF (France) | 0,4 % à l'achat des sociétés françaises de plus d'1 Md€ de capitalisation ; exonérées : Airbus, ArcelorMittal, Eurofins Scientific, Euronext, Stellantis, STMicroelectronics |
| Taxe italienne | 0,2 % à l'achat des sociétés italiennes de plus de 500 M€ (taux 2026) ; Ferrari, au siège néerlandais, n'y est pas soumise |
| Taxe espagnole | 0,2 % à l'achat des sociétés espagnoles de plus d'1 Md€ |
| Achat revendu le jour même | taxe régularisée automatiquement |
| Offre de bienvenue | 0 € de courtage sur 65 des 70 actions de l'offre Saxo (activable par portefeuille, avec date de fin) |
| Droits de garde | 0 € |

Grille Saxo relevée le 28/11/2026 sur home.saxo (tarifs actions, statut Classic). Chaque place applique ses propres jours fériés (Xetra, Borsa Italiana, BME, Nasdaq Helsinki).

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
- `scripts/update_prices.py` : le relevé (et, chaque semaine, `data/long.json` pour la simulation du robot). Chaque soir, il ajoute aussi à l'historique la valorisation de chaque action (PER sur 12 mois et attendu, cours / actif net, rendement, capitalisation), affichée dans la fiche de chaque valeur. En séance, une seule requête groupée pour toutes les valeurs ; une valeur momentanément indisponible garde ses anciennes données au lieu de bloquer la mise à jour.
- `scripts/universe.json` : la liste des valeurs suivies et leurs caractéristiques.
- L'app relit le dernier relevé publié toutes les 3 minutes quand elle est ouverte, à chaque retour dans l'app et avec le bouton ↻ de l'onglet Marché.

### Relevés fiables avec cron-job.org

GitHub ne garantit pas l'heure des tâches programmées : elles peuvent être retardées de plusieurs heures, voire sautées, surtout pour un dépôt récent. Pour des relevés réguliers, un service gratuit comme [cron-job.org](https://cron-job.org) peut lancer l'action toutes les 15 minutes :

1. Sur GitHub : photo de profil → **Settings** → **Developer settings** → **Personal access tokens** → **Fine-grained tokens** → **Generate new token**. Accès limité au seul dépôt `VirtualTrading`, permission **Actions : Read and write**, rien d'autre. Copier la clé (elle commence par `github_pat_` et ne s'affiche qu'une fois).
2. Sur cron-job.org : **Create cronjob**, adresse `https://api.github.com/repos/cedricbrtrd1/VirtualTrading/actions/workflows/cours.yml/dispatches`, toutes les 15 minutes de 9 h à 18 h 59, du lundi au vendredi, fuseau Europe/Paris. Dans les options avancées : méthode **POST**, en-têtes `Authorization: Bearer <la clé>` et `Accept: application/vnd.github+json`, corps `{"ref":"main"}`.
3. Le premier test doit répondre **204** ; l'action apparaît alors dans l'onglet Actions du dépôt.

En séance, ces déclenchements ne relèvent que les cours (une minute environ) ; le premier après 17 h 45 ajoute l'historique de clôture du jour. La clé ne permet que de lancer et de lire les actions de ce dépôt : en cas de doute, la supprimer sur GitHub suffit à tout couper.

### Ajouter une valeur

Depuis l'iPhone : ouvrir `scripts/universe.json` sur github.com (ou dans l'app GitHub), toucher le crayon, copier une ligne existante de la même place et l'adapter, puis valider (« Commit changes »). Le relevé s'exécute aussitôt et la valeur apparaît dans l'app au lancement suivant.

| Champ | Contenu |
|---|---|
| `s` | symbole Yahoo Finance (`ASML.AS`, `RACE.MI`, `SAP.DE`, `IBE.MC`, `CW8.PA`…) |
| `t`, `n`, `sec` | ticker affiché, nom, secteur |
| `g` | groupe : `cac`, `eu` ou `etf` |
| `x` | place : `PA`, `AS`, `BR` (Euronext), `DE` (Xetra), `MI` (Milan), `MC` (Madrid), `HE` (Helsinki) |
| `hq` | pays du siège social |
| `tax` | taxe sur les transactions : `FR`, `IT`, `ES` ou vide |
| `pea`, `promo` | éligibilité au PEA, valeur de l'offre 0 € de Saxo (1 ou 0) |
| `ttf` | 1 si `tax` vaut `FR` (compatibilité) |

### Exécution des ordres

- En séance, un ordre au marché s'exécute au dernier cours relevé, ou au cours saisi dans le ticket (pour coller au cours affiché par le courtier).
- Marché fermé, il est exécuté au cours d'ouverture de la séance suivante (ou tout de suite au dernier cours en « mode entraînement »).
- Les ordres limite et stop sont exécutés dès que l'ouverture, le plus haut ou le plus bas d'une séance atteint leur prix ; le jour où ils sont passés, seuls les cours relevés après eux comptent.
- Dividendes et fourchette achat/vente ne sont pas simulés.

## Ne rien perdre d'une version à l'autre

Les portefeuilles sont enregistrés dans l'app, sur l'iPhone. Une nouvelle version publiée ici ne remplace que le code de l'app : les données restent sur l'appareil, à la même adresse.

- **Copies automatiques** : l'app garde les 12 dernières copies de vos portefeuilles, faites à chaque nouvelle version, une fois par jour et avant chaque réinitialisation, suppression, reprise, importation ou restauration. Mes portefeuilles → Sauvegarde → **Copies automatiques** pour en restaurer une.
- **Sauvegarde exportée** : Exporter crée un fichier à ranger dans Fichiers ou iCloud Drive. C'est la seule protection si l'icône de l'app est supprimée (iOS efface alors ses données) ou pour passer à un autre iPhone. L'app le rappelle si la dernière sauvegarde date de plus de 30 jours.
- Garder la même adresse : ne pas renommer le dépôt ni désactiver GitHub Pages.

## Données personnelles

Les portefeuilles sont enregistrés uniquement sur l'appareil. Le site est public mais ne contient aucune donnée personnelle.
