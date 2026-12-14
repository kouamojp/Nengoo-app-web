"""
Client SasPay (https://docs.saspay.me) : paiement Mobile Money par « push »
sur le téléphone du client (MTN MoMo et Orange Money Cameroun).

Variables d'environnement :
  SASPAY_SECRET_KEY      clé secrète (sk_test_… ou sk_live_…), jamais côté client
  SASPAY_ENV             « sandbox » (par défaut) ou « live ». C'est l'adresse de
                         l'API qui choisit l'environnement, pas le préfixe de la
                         clé : une clé de test sur l'API live déplace du vrai argent.
  SASPAY_WEBHOOK_SECRET  secret de signature du webhook (affiché une seule fois
                         à sa création dans app.saspay.me)
  SASPAY_FALLBACK_EMAIL  e-mail envoyé à SasPay pour un client qui n'en a pas
                         (SasPay l'exige) ; par défaut paiements@nengoo.com

Sans clé secrète ou sans secret du webhook, le paiement en ligne est
désactivé : MTN MoMo et Orange Money ne sont pas proposés, les écrans gardent
le paiement à la livraison et la validation manuelle des documents.
"""
import asyncio
import hashlib
import hmac
import logging
import os
import re
import time
from typing import Optional

import requests

BASE_URLS = {
    "sandbox": "https://sandbox-api.saspay.me/api/v1",
    "live": "https://api.saspay.me/api/v1",
}
# Opérateurs proposés à l'écran → codes réseau SasPay (Cameroun)
NETWORKS = {"mtn": "mtn_cm", "orange": "orange_cm"}
OPERATOR_LABELS = {"mtn": "MTN Mobile Money", "orange": "Orange Money"}
COUNTRY = "CM"
CURRENCY = "XAF"
# Statuts SasPay d'une transaction
SUCCESS, FAILED, PENDING = "SUCCESS", "FAILED", "PENDING"
FINAL_FAILURES = {"FAILED", "CANCELLED"}
# Écart toléré entre l'horodatage du webhook et notre horloge
WEBHOOK_TOLERANCE_SECONDS = 300
TIMEOUT_SECONDS = 20


class SasPayError(Exception):
    """Refus ou panne de SasPay ; le message est montrable au client."""

    def __init__(self, message: str, code: str = "", status: int = 0):
        super().__init__(message)
        self.code = code
        self.status = status


REQUIRED_ENV = ("SASPAY_SECRET_KEY", "SASPAY_WEBHOOK_SECRET")


def enabled() -> bool:
    """Paiement en ligne proposé seulement si SasPay est entièrement configuré :
    sans secret du webhook, un paiement confirmé après que le client a quitté
    la page ne serait jamais enregistré."""
    return all(os.getenv(name, "").strip() for name in REQUIRED_ENV)


def environment() -> str:
    return "live" if os.getenv("SASPAY_ENV", "sandbox").strip().lower() == "live" else "sandbox"


def base_url() -> str:
    return BASE_URLS[environment()]


def cameroon_phone(raw: str) -> Optional[str]:
    """Numéro camerounais au format +2376XXXXXXXX, sinon None."""
    digits = re.sub(r"\D", "", raw or "")
    if digits.startswith("00"):
        digits = digits[2:]
    if len(digits) == 9:
        digits = "237" + digits
    if not re.fullmatch(r"2376\d{8}", digits):
        return None
    return "+" + digits


def split_name(full_name: str) -> tuple:
    parts = (full_name or "").split()
    if not parts:
        return "Client", "Nengoo"
    return parts[0], " ".join(parts[1:]) or parts[0]


def customer(name: str, email: Optional[str], phone: str) -> dict:
    first, last = split_name(name)
    return {
        "email": (email or "").strip() or os.getenv("SASPAY_FALLBACK_EMAIL", "paiements@nengoo.com"),
        "first_name": first[:60],
        "last_name": last[:60],
        "phone": phone,
    }


def _error_message(body: dict, status: int) -> tuple:
    error = body.get("error") if isinstance(body, dict) else None
    if isinstance(error, dict):
        return error.get("message") or "", error.get("code") or ""
    if isinstance(error, str):
        return error, ""
    if status == 422 and isinstance(body, dict):
        # Erreurs de validation : {"champ": ["message"]}
        for value in body.values():
            if isinstance(value, list) and value:
                return str(value[0]), "validation"
    return "", ""


def _request(method: str, path: str, json_body: Optional[dict] = None,
             idempotency_key: Optional[str] = None) -> dict:
    headers = {
        "Authorization": f"Bearer {os.getenv('SASPAY_SECRET_KEY', '').strip()}",
        "Accept": "application/json",
    }
    if idempotency_key:
        headers["Idempotency-Key"] = idempotency_key
    try:
        response = requests.request(method, f"{base_url()}{path}", json=json_body,
                                    headers=headers, timeout=TIMEOUT_SECONDS)
    except requests.RequestException as error:
        logging.warning(f"[SASPAY] {method} {path} unreachable: {error}")
        raise SasPayError("Le service de paiement ne répond pas. Réessayez dans un instant.", "unreachable")
    try:
        body = response.json()
    except ValueError:
        body = {}
    if response.status_code >= 400 or (isinstance(body, dict) and body.get("success") is False):
        message, code = _error_message(body, response.status_code)
        logging.warning(f"[SASPAY] {method} {path} -> {response.status_code} {code} {message}")
        raise SasPayError(_customer_message(code, message, response.status_code), code, response.status_code)
    return body.get("data") if isinstance(body, dict) and isinstance(body.get("data"), dict) else {}


def _customer_message(code: str, message: str, status: int) -> str:
    if code in ("invalid_customer", "validation"):
        return "Numéro ou informations de paiement refusés : vérifiez le numéro Mobile Money."
    if code in ("invalid_method", "no_route_available", "missing_method"):
        return "Ce moyen de paiement est momentanément indisponible. Essayez l'autre opérateur."
    if status == 429:
        return "Trop de demandes de paiement : réessayez dans une minute."
    if status in (401, 403):
        return "Le paiement en ligne est momentanément indisponible."
    return "Le paiement n'a pas pu être lancé. Réessayez dans un instant."


async def push_payment(*, amount: int, operator: str, phone: str, name: str, email: Optional[str],
                       description: str, metadata: dict, idempotency_key: str) -> dict:
    """Envoie la demande de paiement sur le téléphone du client.
    Renvoie {"id", "status", "checkout_url", "instructions"}."""
    if operator not in NETWORKS:
        raise SasPayError("Choisissez MTN Mobile Money ou Orange Money.", "invalid_operator")
    body = {
        "amount": f"{int(amount)}.00",
        "currency": CURRENCY,
        "country": COUNTRY,
        "network": NETWORKS[operator],
        "description": description[:200],
        "customer": customer(name, email, phone),
        "metadata": metadata,
    }
    data = await asyncio.to_thread(_request, "POST", "/payments/softpay/", body, idempotency_key)
    if not data.get("id"):
        raise SasPayError("Le paiement n'a pas pu être lancé. Réessayez dans un instant.", "no_id")
    return {
        "id": str(data["id"]),
        "status": (data.get("status") or PENDING).upper(),
        # Rempli quand l'opérateur demande de finir sur une page SasPay
        "checkout_url": data.get("checkout_url") or "",
        "instructions": data.get("instructions") or "",
    }


async def verify(saspay_id: str) -> dict:
    """État réel d'une transaction, demandé à SasPay (à préférer à tout statut
    reçu ou gardé). Renvoie {"status", "amount", "currency"}."""
    data = await asyncio.to_thread(_request, "GET", f"/payments/{saspay_id}/verify/")
    amount = data.get("requested_amount") or data.get("amount")
    try:
        amount = float(amount) if amount is not None else None
    except (TypeError, ValueError):
        amount = None
    return {
        "status": (data.get("status") or PENDING).upper(),
        "amount": amount,
        "currency": data.get("currency"),
    }


def valid_signature(raw_body: bytes, timestamp: str, signature: str,
                    secret: Optional[str] = None, now: Optional[float] = None) -> bool:
    """Webhook authentique : HMAC-SHA256(secret, "<timestamp>.<corps brut>"),
    horodatage à moins de 5 minutes de notre horloge."""
    secret = secret if secret is not None else os.getenv("SASPAY_WEBHOOK_SECRET", "")
    if not secret or not timestamp or not signature:
        return False
    try:
        sent_at = int(timestamp)
    except ValueError:
        return False
    if abs((now if now is not None else time.time()) - sent_at) > WEBHOOK_TOLERANCE_SECONDS:
        return False
    expected = hmac.new(secret.encode(), timestamp.encode() + b"." + raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature.strip().lower())
