# XPERT CAPITAL

Plateforme bilingue (FR/EN) d'analyse statistique du football et du basketball : calendrier des matchs, 3 analyses complètes par jour, inscription Gmail avec code de vérification, accès par tokens, espace administrateur, notifications.

**Architecture** : un seul service. Flask (API + planificateur) sert aussi le frontend React compilé. Base PostgreSQL en production (SQLite en local).
GitHub Pages ne peut **pas** héberger ce projet (il y a un backend, une base et des tâches automatiques) : utilisez Render, Railway, Fly.io ou un VPS.

```
backend/   API Flask, moteur Poisson, pipeline, tests (unittest)
frontend/  React + Vite + Tailwind
Dockerfile, render.yaml, docker-compose.yml, .github/workflows/
```

## Mise en ligne en 6 étapes (Render, gratuit)

1. Créez un dépôt GitHub et envoyez-y tout le contenu de ce dossier (`git init && git add . && git commit -m init && git push`).
2. Sur [render.com](https://render.com) : **New > Blueprint**, choisissez le dépôt. Render lit `render.yaml` (service Docker + PostgreSQL).
3. Renseignez les variables marquées « à saisir » (voir ci-dessous).
4. Attendez la fin du build (le Dockerfile compile le frontend puis lance gunicorn).
5. Ouvrez l'URL fournie, puis `/api/health` doit répondre `{"status":"ok"}`.
6. Allez sur `/admin`, entrez votre code initial, puis **changez-le immédiatement** (onglet Sécurité).

### Variables d'environnement (jamais dans Git)

| Variable | Rôle |
|---|---|
| `SECRET_KEY` | Signature des sessions (généré automatiquement par Render) |
| `DATABASE_URL` | PostgreSQL (automatique avec `render.yaml`) |
| `ADMIN_INITIAL_CODE` | Votre code administrateur initial. Après changement depuis l'admin, il n'est plus accepté |
| `SMTP_HOST` `SMTP_PORT` `SMTP_USER` `SMTP_PASSWORD` `SMTP_FROM` | **Obligatoires** pour l'inscription et le mot de passe oublié. Gmail : activer la validation en 2 étapes, créer un « mot de passe d'application » |
| `API_FOOTBALL_KEY` | Clé gratuite https://dashboard.api-football.com (100 req/jour). Sans elle : pas de prédictions football ni de sélection football |

Sans SMTP, l'inscription répond « service d'email non configuré » : aucun code n'est simulé ni affiché.

## Développement local

```bash
cp .env.example .env          # puis éditer (FLASK_ENV=development)
cd backend && pip install -r requirements.txt
python -m unittest discover -s tests -t . -v      # tests
python -m flask --app wsgi run --port 8000        # API
cd ../frontend && npm install && npm run dev      # http://localhost:5173 (proxy vers :8000)
```
Test complet avec PostgreSQL : `docker compose up --build`.

## Fonctionnement

- **Matchs** : récupérés auprès de SportScore et API-Football (football), SportScore et Basketlog (basket), fusionnés par équipes + horaire. Un fournisseur en panne n'arrête pas les autres ; la dernière réponse en cache sert de secours.
- **Cache et quotas** : toutes les requêtes passent par un cache en base et un compteur journalier par fournisseur (aucun contournement des limites).
- **Sélection quotidienne** : calculée à `SELECTION_HOUR` (fuseau `APP_TIMEZONE`). Maximum 3 matchs, choisis sur la qualité des données, la confiance du modèle et l'accord avec la prédiction du fournisseur. **Si les données sont insuffisantes, moins de 3 (ou 0) sont publiés** et le site l'indique.
- **Football** : modèle de Poisson alimenté par les moyennes de buts réelles → 1X2, 2 scores exacts, Over/Under 2,5, BTTS, xG. Blessures : uniquement celles renvoyées par API-Football.
- **Basket** : prédictions Basketlog (probabilité, scores projetés).
- **Verrouillage** : le contenu des analyses n'est renvoyé par le serveur qu'à un compte vérifié, non bloqué, avec un token valide, et seulement pour les matchs sélectionnés. Le HTML/CSS ne cache rien.
- **Tokens** : stockés hachés (SHA-256), affichés une seule fois à la création. Personnel (lié à un Gmail) ou général. Désactiver, prolonger ou supprimer un token coupe/modifie l'accès immédiatement.
- **Tâches automatiques** : thread planificateur (toutes les 15 min : calendrier, sélection, résultats réels, historique de réussite, alertes d'expiration à J-3). Manuellement : `python -m app.cli tick`.
- **Offre gratuite Render** : l'instance s'endort sans trafic et le planificateur s'arrête. Pingez `/api/health` toutes les 10 min (UptimeRobot, cron-job.org) ou passez à une offre payante.

## Sécurité

Mots de passe hachés (scrypt), requêtes SQL paramétrées, CSRF (en-tête `X-CSRF-Token`), cookies HttpOnly/SameSite/Secure, CSP stricte, limitation de tentatives (connexion, inscription, codes, tokens, admin) persistée en base, codes de vérification hachés avec expiration (15 min) et 5 essais, journal des actions admin, Gmail normalisé (points et alias `+` ignorés contre les doublons). Sauvegarde : `sh scripts/backup.sh` (ou sauvegardes automatiques de votre hébergeur Postgres).

## Sources de données, licences et limites (à lire)

- **Implémentés** : SportScore (attribution dans le pied de page), API-Football, Basketlog (CC BY 4.0, crédité avec lien).
- **Non intégrés volontairement** : SportAPI, Football Charts, Kickscore AI. Leurs conditions réservent l'offre gratuite au développement ou exigent une autorisation commerciale écrite ; l'architecture (`backend/app/providers/`) permet d'ajouter un fournisseur une fois l'autorisation obtenue.
- **À vérifier avec vos clés** : les formats de réponse de SportScore et Basketlog n'ont pas pu être testés en direct pendant la création (pas d'accès internet). Les analyseurs sont tolérants et n'inventent jamais une valeur manquante (la donnée reste « indisponible »), mais si un fournisseur change de format, l'onglet Admin > Tableau de bord affiche l'état de chaque API.
- **Usage commercial** : vérifiez les conditions d'utilisation de chaque fournisseur avant de vendre des abonnements.
- **1xBet** : la recherche par équipe/championnat/date/sport existe, mais le site n'affirme jamais qu'un match est disponible chez un bookmaker et n'affiche aucune cote.
- Statistiques individuelles de joueurs et compositions : affichées « indisponibles » (non récupérées, pour respecter les quotas gratuits). XGBoost/Ollama ne sont pas utilisés : le moteur est statistique (Poisson / loi normale).
- Ce sont des probabilités, jamais une garantie de gain.
