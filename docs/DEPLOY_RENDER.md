# Déployer le backend Nengoo sur Render

Le backend (FastAPI, dossier `backend/`) passe de l'hébergement cPanel d'A2
Hosting à Render, en gardant l'adresse `https://backend.nengoo.com`. Le site et
les applis n'ont rien à changer.

La configuration du service est dans [`render.yaml`](../render.yaml), à la
racine du dépôt.

> `docs/RENDER_ENV_CONFIG.md` est ancien : le code lit `MONGO_URL` (pas
> `MONGODB_URI`) et envoie les courriels par SMTP (pas SendGrid).

## 1. Créer le service

1. Render → **New** → **Blueprint** → choisir le dépôt `kouamojp/Nengoo-app-web`.
2. Render lit `render.yaml` et demande les valeurs secrètes. Les reprendre de
   `backend/.env`. Garder le **même** `JWT_SECRET_KEY` qu'aujourd'hui, sinon
   tous les utilisateurs sont déconnectés.
3. Valider. Render crée le service `nengoo-backend` (Francfort, 512 Mo, 7 $/mois).
   Pour passer à 1 cœur et 2 Go (25 $/mois) : **Settings** → **Instance Type**
   → `1c-2g`, puis ajouter `--workers 2` à la commande de démarrage.

Variables facultatives à ajouter dans **Environment** si elles servent :
`DOCUMENTS_S3_REGION`, `SMS_PROVIDER`, `SMS_SENDER_ID`, `AT_API_KEY`,
`AT_USERNAME`, `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_FROM`,
`SUPPORT_ALERT_EMAILS`.

## 2. Fichier Firebase

**Environment** → **Secret Files** → ajouter `firebase-service-account.json`
avec son contenu. La variable `FIREBASE_SERVICE_ACCOUNT_PATH` pointe déjà vers
`/etc/secrets/firebase-service-account.json`. Si les notifications push ne
partent pas, vérifier ce chemin sur la page Secret Files.

## 3. MongoDB Atlas

Atlas → **Network Access** → ajouter les IP sortantes du service (Render →
**Connect** → **Outbound**). Sans ça, l'API ne se connecte pas à la base.

## 4. Tester sur l'adresse Render

Sur `https://nengoo-backend.onrender.com` (adresse exacte dans le tableau de bord) :

- `/api/products?status=approved&limit=2` renvoie des produits ;
- `/api/products/category-counts?status=approved` renvoie les compteurs ;
- les **Logs** ne montrent pas d'erreur MongoDB ni Firebase.

## 5. Basculer `backend.nengoo.com`

1. Quelques heures avant : baisser le TTL de l'enregistrement `backend` à 300 s.
2. Chez le fournisseur DNS de nengoo.com (cPanel → **Éditeur de zone** si le
   DNS est chez A2) : supprimer l'enregistrement **A** `backend`, créer un
   **CNAME** `backend` → `nengoo-backend.onrender.com`.
3. Render → service → **Settings** → **Custom Domains** → **Verify**. Le
   certificat SSL est créé automatiquement.

Pendant la propagation, les deux backends tournent sur la même base Atlas : pas
de coupure.

## 6. Après la bascule

- cPanel → **Setup Python App** → `backend.nengoo.com` → **Arrêter**. La garder
  un ou deux jours avant de la supprimer.
- Retirer la variable `LSAPI_CHILDREN` de cette application.
- Désactiver tout déploiement automatique vers `~/nengoo-repo` sur cPanel :
  Render redéploie à chaque push sur `main`.
