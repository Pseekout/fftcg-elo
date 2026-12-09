# Classement ELO FFTCG (Lille)

Page publique : `index.html` (GitHub Pages), données dans `data/`.

- Mise à jour automatique chaque jeudi soir (`.github/workflows/mise-a-jour.yml`) : nouveaux tournois Challonge, recalcul, publication.
- Lancer à la main : onglet Actions, « Mise à jour ELO », « Run workflow ».
- Tournoi hors Challonge : ajouter `manuel/AAAA-MM-JJ.csv` avec une ligne par match, `ronde;joueur1;joueur2;vainqueur`.
- Fusions de pseudos et règles : en tête de `scripts/elo.py`.

Calcul : départ 1500, K=40 sur les 30 premiers matchs puis 20 (barème FIDE), ronde par ronde, au résultat du match.
