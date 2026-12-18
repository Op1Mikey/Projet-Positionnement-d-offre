# Administration des offres

## Principe

L'espace Administration de Streamlit permet de corriger les informations commerciales d'une offre. Les corrections sont stockées séparément des versions et observations issues des collectes. Elles restent donc prioritaires lors des collectes suivantes jusqu'à leur restauration.

L'opérateur et l'identifiant externe ne sont pas modifiables depuis l'espace administrateur.

Chaque création, modification ou restauration est inscrite dans `offer_manual_override_history` avec les anciennes et nouvelles valeurs, la date, le compte administrateur et le motif éventuel.

## Configuration du compte administrateur

1. Conserver le `.env` actuel du projet et y ajouter les trois variables administrateur ci-dessous. Si aucun `.env` n’existe encore, partir de `.env.example`, puis renseigner les paramètres réels de la base de données.
2. Installer les dépendances avec `py -m pip install -r requirements.txt`.
3. Générer un hash Argon2 pour le mot de passe choisi :

```bash
py -c "from pwdlib import PasswordHash; print(PasswordHash.recommended().hash('REMPLACER_PAR_UN_MOT_DE_PASSE_LONG'))"
```

4. Générer un secret de signature aléatoire :

```bash
py -c "import secrets; print(secrets.token_urlsafe(48))"
```

5. Renseigner dans `.env` :
   - `ADMIN_USERNAME` : identifiant partagé avec le responsable ;
   - `ADMIN_PASSWORD_HASH` : hash généré, jamais le mot de passe en clair ;
   - `ADMIN_TOKEN_SECRET` : secret aléatoire généré.

Ne jamais committer `.env`, ni transmettre le hash ou le secret dans GitHub. Le jeton d'accès expire après 45 minutes.

## Migration de la base

Après validation locale du code et sauvegarde de la base :

```bash
py -m alembic upgrade head
```

Cette migration crée les tables `offer_manual_overrides` et `offer_manual_override_history`.

## Démarrage

Terminal 1 :

```bash
py -m uvicorn app.api.main:app --reload
```

Terminal 2 :

```bash
py -m streamlit run frontend/streamlit_app_v2.py
```

Dans Streamlit, ouvrir **Administration**, se connecter, sélectionner une offre puis enregistrer les corrections.

En production, exposer l'API uniquement derrière HTTPS. Le compte étant partagé, l'audit identifie le compte administrateur commun et non la personne physique qui l'a utilisé.
