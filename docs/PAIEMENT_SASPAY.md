# Paiement Mobile Money en ligne (SasPay)

État au 10 décembre 2026. Prestataire : [SasPay](https://docs.saspay.me), MTN MoMo (`mtn_cm`) et Orange Money (`orange_cm`) au Cameroun, en XAF.

## Principe

Le client choisit son opérateur et saisit son numéro. SasPay envoie la demande de paiement sur son téléphone (« push », route `POST /payments/softpay/`), et le client la valide avec son code secret. Nengoo ne voit jamais ce code.

Le résultat arrive par le webhook SasPay. En attendant, l'écran interroge Nengoo toutes les 4 secondes, et Nengoo redemande l'état à SasPay (`GET /payments/{id}/verify/`) si le webhook tarde. Rien n'est débloqué sur la seule foi d'un webhook ou d'un écran : l'état est toujours vérifié auprès de SasPay, et le montant payé doit couvrir le montant dû.

- **Documents numériques** : le document est débloqué dès la confirmation (accès « payment », notification au client). Sans clé SasPay, l'ancien parcours reste en place : le client envoie l'argent au numéro de Nengoo, saisit la référence, et l'équipe valide.
- **Commandes** : « Mobile Money (MTN ou Orange) » apparaît à côté du paiement à la livraison. Après le passage en caisse, l'écran de confirmation propose de payer toutes les commandes créées en une fois. Une fois payées, elles passent en `paymentStatus: "paid"` et le livreur n'a plus rien à encaisser (`amountToCollect: 0`). Si le paiement échoue ou est abandonné, la commande reste payable à la livraison.

## Configuration (`backend/.env`)

| Variable | Rôle |
| --- | --- |
| `SASPAY_SECRET_KEY` | Clé secrète `sk_test_…` ou `sk_live_…` (app.saspay.me → Développeur). Absente : paiement en ligne désactivé partout (MTN et Orange Money masqués). |
| `SASPAY_ENV` | `sandbox` (par défaut) ou `live`. **C'est l'adresse de l'API qui décide de l'environnement, pas le préfixe de la clé** : une clé de test sur l'API live déplace du vrai argent. |
| `SASPAY_WEBHOOK_SECRET` | Secret de signature du webhook, affiché une seule fois à sa création. Obligatoire, comme la clé : absent, le paiement en ligne est désactivé partout (MTN et Orange Money masqués), car un paiement confirmé après que le client a quitté la page ne serait jamais enregistré. |
| `SASPAY_FALLBACK_EMAIL` | E-mail transmis à SasPay pour un client qui n'en a pas (SasPay l'exige). Par défaut `paiements@nengoo.com`. |

La clé API doit avoir le droit `PAYIN` (ou `BOTH`).

## Webhook

Dans app.saspay.me, créer un webhook vers :

```
https://backend.nengoo.com/api/payments/saspay/webhook
```

avec les événements `transaction.success`, `transaction.failed` et `transaction.cancelled`. Copier le secret de signature dans `SASPAY_WEBHOOK_SECRET`.

Vérification : HMAC-SHA256 du secret sur `"<X-Webhook-Timestamp>.<corps brut>"`, comparé à `X-Webhook-Signature`. Un horodatage à plus de 5 minutes de l'horloge du serveur est refusé.

## Tester en sandbox

1. Créer un compte sandbox sur app.saspay.me (bascule Sandbox/Live), puis une clé `sk_test_…`.
2. `SASPAY_ENV=sandbox` et la clé de test dans `backend/.env`, redémarrer le backend.
3. Payer avec un numéro dont le **dernier chiffre** fixe le résultat : `0` succès, `1` échec, `2` solde insuffisant, `9` reste en attente (pour tester l'attente). Par exemple `690 00 00 10` pour un succès.

Le sandbox ne contacte aucun opérateur : aucune demande n'arrive sur un vrai téléphone.

## Passage en production

1. Compte live validé par SasPay (KYC), clé `sk_live_…`.
2. `SASPAY_ENV=live`, la clé live, le secret du webhook live (le webhook sandbox ne sert pas en live).
3. Un premier paiement réel de petit montant, puis vérifier dans app.saspay.me que la transaction et le webhook sont bien passés.

## Routes

| Route | Qui | Rôle |
| --- | --- | --- |
| `GET /api/payments/mobile/config` | public | `{enabled, operators}` : les écrans n'affichent le paiement en ligne que si `enabled` |
| `POST /api/documents/{id}/mobile-payment` `{operator, phone}` | client connecté | Lance le paiement d'un document |
| `POST /api/orders/mobile-payment` `{orderIds, operator, phone}` | tout client | Paie ensemble les commandes d'un passage en caisse (même client) |
| `GET /api/payments/mobile/{id}` | celui qui a l'identifiant | État : `pending`, `paid`, `failed` ou `review` (montant reçu trop faible, à vérifier par l'équipe) |
| `POST /api/payments/saspay/webhook` | SasPay | Signal de fin de paiement, signé |

Une nouvelle demande pour le même document ou les mêmes commandes est refusée tant que la précédente attend depuis moins de 3 minutes. Les demandes sont limitées par numéro et par adresse IP, comme la connexion.

Code : `backend/saspay.py` (client SasPay), `backend/routers/mobile_payments.py` (routes et effets), `frontend/src/components/payments/MobileMoneyPay.js` (écran), tests `backend/tests/test_saspay.py`.

## Collection `mobile_payments`

Une tentative de paiement : `id` (`mpay_…`), `purpose` (`document` ou `orders`), `saspayId`, `status`, `amount`, `operator`, `phone`, `buyerId`, `documentId` et `documentPaymentId` ou `orderIds`, `createdAt`, `paidAt`, `failureReason`.

Pour un document, la tentative est aussi enregistrée dans `document_payments` (`method: "saspay"`, `reference` = identifiant SasPay) : elle apparaît dans « Mes paiements » et dans l'admin « Paiements à vérifier », où elle passe seule en « Validé ».

## App Flutter (`nengoo-front`)

Même parcours que le site, avec les mêmes routes : `lib/components/mobile_money_pay.dart` (opérateur, numéro, attente de la validation) et `lib/repositories/mobile_payment_repository.dart`.

- Commande : « Mobile Money (MTN ou Orange) » au passage de commande, puis paiement sur l'écran de confirmation. Si le paiement n'aboutit pas, la commande reste payable à la livraison.
- Documents (Android) : la fenêtre « Acheter » envoie la demande sur le téléphone ; le document se débloque à la confirmation. Sur iOS, pas d'achat de document, comme avant.
- Si SasPay n'est pas configuré sur le serveur, l'app garde le paiement à la livraison et le parcours manuel des documents.

## Pas encore fait

- Remboursements (annulation d'une commande payée) : à faire à la main depuis app.saspay.me.
- Reversement aux vendeurs : l'argent des commandes arrive sur le compte SasPay de Nengoo.
- Affichage « Payée » dans les listes de commandes du vendeur et de l'admin.
