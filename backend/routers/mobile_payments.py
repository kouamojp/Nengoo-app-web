"""
Paiement Mobile Money en ligne avec SasPay (client : saspay.py).

Le client choisit MTN ou Orange et donne son numéro ; SasPay lui envoie la
demande de paiement sur son téléphone, qu'il valide avec son code secret.
Le résultat arrive par le webhook SasPay, et l'écran interroge
GET /payments/mobile/{id} en attendant (qui redemande l'état à SasPay si le
webhook tarde). Dans les deux cas, l'état est vérifié auprès de SasPay avant
de débloquer quoi que ce soit.

Public          GET  /payments/mobile/config
Acheteur        POST /documents/{id}/mobile-payment   {operator, phone}
Tout client     POST /orders/mobile-payment           {orderIds, operator, phone}
                GET  /payments/mobile/{id}
SasPay          POST /payments/saspay/webhook

Collection mobile_payments : une tentative de paiement. Un paiement réussi
approuve la demande de document_payments (et débloque le document), ou passe
les commandes en « paid » (le livreur n'encaisse plus rien). Une commande dont
le paiement échoue reste payable à la livraison.
"""
import json
import logging
import uuid
from datetime import datetime, timedelta
from typing import List, Literal

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from pymongo import ReturnDocument

import login_limiter
import saspay
from push import notify
from routers.documents import _buyer, _expire_stale, _find_document, _grant
from server import Notification, db

router = APIRouter(tags=["mobile-payments"])

# Une demande sans réponse depuis ce délai peut être remplacée par une nouvelle
RETRY_AFTER = timedelta(minutes=3)
# Intervalle minimal entre deux vérifications auprès de SasPay pour un paiement
RECHECK_EVERY = timedelta(seconds=5)

FAILED_MESSAGE = "Paiement refusé ou annulé sur le téléphone."


class MobilePayIn(BaseModel):
    operator: Literal["mtn", "orange"]
    phone: str = Field(..., max_length=30)


class OrdersPayIn(MobilePayIn):
    orderIds: List[str] = Field(..., min_length=1, max_length=20)


def _not_available():
    return HTTPException(status_code=503, detail="Le paiement Mobile Money en ligne n'est pas encore disponible.")


def _phone(raw: str) -> str:
    phone = saspay.cameroon_phone(raw)
    if not phone:
        raise HTTPException(status_code=400, detail="Numéro Mobile Money invalide : indiquez un numéro camerounais, par exemple 6XX XX XX XX.")
    return phone


def _view(p: dict) -> dict:
    return {
        "id": p["id"],
        "purpose": p["purpose"],
        "status": p["status"],              # pending | paid | failed | review
        "amount": p["amount"],
        "currency": saspay.CURRENCY,
        "operator": p["operator"],
        "operatorLabel": saspay.OPERATOR_LABELS.get(p["operator"], p["operator"]),
        "phone": p["phone"],
        "documentId": p.get("documentId"),
        "orderIds": p.get("orderIds") or [],
        "checkoutUrl": p.get("checkoutUrl") or "",
        "instructions": p.get("instructions") or "",
        "failureReason": p.get("failureReason"),
        "createdAt": p["createdAt"],
        "paidAt": p.get("paidAt"),
    }


async def _start(payment: dict, *, name: str, email: str, description: str) -> dict:
    """Enregistre la tentative puis envoie la demande sur le téléphone."""
    await db.mobile_payments.insert_one(payment)
    try:
        pushed = await saspay.push_payment(
            amount=payment["amount"], operator=payment["operator"], phone=payment["phone"],
            name=name, email=email, description=description,
            metadata={"nengooPaymentId": payment["id"], "purpose": payment["purpose"]},
            idempotency_key=payment["id"],
        )
    except saspay.SasPayError as error:
        await _mark_failed(payment, str(error))
        raise HTTPException(status_code=502, detail=str(error))
    changes = {"saspayId": pushed["id"], "checkoutUrl": pushed["checkout_url"],
               "instructions": pushed["instructions"], "updatedAt": datetime.utcnow()}
    await db.mobile_payments.update_one({"id": payment["id"]}, {"$set": changes})
    payment.update(changes)
    if payment["purpose"] == "document":
        await db.document_payments.update_one({"id": payment["documentPaymentId"]},
                                               {"$set": {"reference": pushed["id"]}})
    if pushed["status"] in saspay.FINAL_FAILURES:
        await _mark_failed(payment, FAILED_MESSAGE)
        payment = await db.mobile_payments.find_one({"id": payment["id"]})
    return payment


# --- Effets d'un paiement terminé --------------------------------------------

async def _mark_failed(payment: dict, reason: str) -> None:
    updated = await db.mobile_payments.find_one_and_update(
        {"id": payment["id"], "status": "pending"},
        {"$set": {"status": "failed", "failureReason": reason, "updatedAt": datetime.utcnow()}},
    )
    if updated and payment["purpose"] == "document":
        # La demande du document est libérée : le client peut réessayer
        await db.document_payments.update_one(
            {"id": payment["documentPaymentId"], "status": {"$in": ["pending", "expired"]}},
            {"$set": {"status": "cancelled", "cancelledAt": datetime.utcnow(), "rejectReason": reason}})


async def _mark_paid(payment: dict, background_tasks: BackgroundTasks) -> None:
    now = datetime.utcnow()
    # Un seul passage à « paid », même si le webhook et l'écran arrivent ensemble
    updated = await db.mobile_payments.find_one_and_update(
        {"id": payment["id"], "status": {"$in": ["pending", "failed"]}},
        {"$set": {"status": "paid", "paidAt": now, "updatedAt": now}, "$unset": {"failureReason": ""}},
    )
    if not updated:
        return
    if payment["purpose"] == "document":
        doc_payment = await db.document_payments.find_one_and_update(
            {"id": payment["documentPaymentId"]},
            {"$set": {"status": "approved", "reviewedBy": "saspay", "reviewedAt": now},
             "$unset": {"rejectReason": "", "cancelledAt": ""}},
            return_document=ReturnDocument.AFTER,
        )
        doc = await db.documents.find_one({"id": payment["documentId"]}) or {"id": payment["documentId"]}
        await _grant(payment["buyerId"], doc, "payment", payment["documentPaymentId"])
        title = (doc_payment or {}).get("documentTitle") or doc.get("title", "Votre document")
        await notify(db, Notification(
            recipient_id=payment["buyerId"], recipient_type="buyer", type="document_payment",
            title="Paiement confirmé",
            message=f"« {title} » est disponible dans Mes documents.",
            link="/profile?tab=documents",
        ).dict(), background_tasks)
    else:
        await db.orders.update_many(
            {"id": {"$in": payment["orderIds"]}},
            {"$set": {"paymentStatus": "paid", "paymentMethod": "mobileMoney",
                      "mobilePaymentId": payment["id"], "paidAt": now, "updatedAt": now}})
        await notify(db, Notification(
            recipient_id=payment["buyerId"], recipient_type="buyer", type="order_paid",
            title="Paiement reçu",
            message=f"Votre paiement de {payment['amount']} FCFA est confirmé : rien à payer à la livraison.",
            link="/profile/orders",
        ).dict(), background_tasks)
        orders = await db.orders.find({"id": {"$in": payment["orderIds"]}}).to_list(len(payment["orderIds"]))
        for order in orders:
            await notify(db, Notification(
                recipient_id=order["sellerId"], recipient_type="seller", type="order_paid",
                title="Commande payée",
                message=f"La commande #{order['id']} est payée par Mobile Money.",
                link="/seller/dashboard/orders",
            ).dict(), background_tasks)


async def _settle(payment: dict, background_tasks: BackgroundTasks) -> dict:
    """Demande l'état réel à SasPay et applique le résultat. Renvoie le
    paiement à jour."""
    if payment["status"] != "pending" or not payment.get("saspayId"):
        return payment
    await db.mobile_payments.update_one({"id": payment["id"]}, {"$set": {"checkedAt": datetime.utcnow()}})
    try:
        state = await saspay.verify(payment["saspayId"])
    except saspay.SasPayError:
        return payment
    if state["status"] == saspay.SUCCESS:
        if state["amount"] is not None and state["amount"] + 0.5 < payment["amount"]:
            # Montant payé inférieur au montant dû : rien n'est débloqué
            logging.warning(f"[SASPAY] {payment['id']} paid {state['amount']} < {payment['amount']}")
            await db.mobile_payments.update_one(
                {"id": payment["id"], "status": "pending"},
                {"$set": {"status": "review", "failureReason": "Montant reçu différent du montant dû : l'équipe Nengoo vérifie.",
                          "updatedAt": datetime.utcnow()}})
        else:
            await _mark_paid(payment, background_tasks)
    elif state["status"] in saspay.FINAL_FAILURES:
        await _mark_failed(payment, FAILED_MESSAGE)
    return await db.mobile_payments.find_one({"id": payment["id"]})


async def _guard(request: Request, phone: str) -> None:
    """Chaque demande compte : limite les demandes envoyées à un numéro."""
    login_limiter.check("mobile-payment", request, phone)
    login_limiter.record_failure("mobile-payment", request, phone)


# --- Routes ---------------------------------------------------------------------

@router.get("/payments/mobile/config")
async def mobile_payment_config():
    """Le paiement en ligne est-il proposé ? (écrans du site et de l'app)"""
    return {
        "enabled": saspay.enabled(),
        "operators": [{"id": op, "label": label} for op, label in saspay.OPERATOR_LABELS.items()],
    }


@router.post("/documents/{document_id}/mobile-payment", status_code=201)
async def pay_document(document_id: str, data: MobilePayIn, request: Request):
    if not saspay.enabled():
        raise _not_available()
    buyer = await _buyer(request)
    doc = await _find_document(document_id)
    if not (doc.get("price") or 0) > 0:
        raise HTTPException(status_code=400, detail="Ce document est gratuit.")
    if await db.document_access.find_one({"buyerId": buyer["id"], "documentId": doc["id"]}):
        raise HTTPException(status_code=409, detail="Vous avez déjà ce document : retrouvez-le dans « Mes documents ».")
    phone = _phone(data.phone)

    await _expire_stale()
    pending = await db.document_payments.find_one(
        {"buyerId": buyer["id"], "documentId": doc["id"], "status": "pending"})
    if pending:
        if pending.get("method") != "saspay":
            raise HTTPException(status_code=409, detail="Un paiement pour ce document est déjà en cours de vérification.")
        attempt = await db.mobile_payments.find_one({"documentPaymentId": pending["id"]})
        if attempt:
            attempt = await _settle(attempt, BackgroundTasks())
            if attempt["status"] == "paid":
                raise HTTPException(status_code=409, detail="Paiement confirmé : retrouvez le document dans « Mes documents ».")
            if attempt["status"] == "pending" and datetime.utcnow() - attempt["createdAt"] < RETRY_AFTER:
                raise HTTPException(status_code=409, detail="Une demande de paiement est déjà envoyée : validez-la sur votre téléphone.")
            await _mark_failed(attempt, "Remplacée par une nouvelle demande.")
        await db.document_payments.update_one(
            {"id": pending["id"], "status": "pending"},
            {"$set": {"status": "cancelled", "cancelledAt": datetime.utcnow()}})
    await _guard(request, phone)

    now = datetime.utcnow()
    doc_payment_id = f"dpay_{uuid.uuid4().hex[:10]}"
    await db.document_payments.insert_one({
        "id": doc_payment_id,
        "method": "saspay",
        "buyerId": buyer["id"],
        "buyerName": buyer.get("name", ""),
        "buyerPhone": buyer.get("whatsapp", ""),
        "documentId": doc["id"],
        "documentTitle": doc["title"],
        "amount": int(doc["price"]),
        "operator": data.operator,
        "payeeNumber": "",
        "payerPhone": phone.lstrip("+"),
        "reference": "",
        "status": "pending",
        "createdAt": now,
        "expiresAt": now + timedelta(hours=48),
    })
    payment = {
        "id": f"mpay_{uuid.uuid4().hex}",
        "purpose": "document",
        "status": "pending",
        "amount": int(doc["price"]),
        "operator": data.operator,
        "phone": phone,
        "buyerId": buyer["id"],
        "documentId": doc["id"],
        "documentPaymentId": doc_payment_id,
        "createdAt": now,
        "updatedAt": now,
    }
    payment = await _start(payment, name=buyer.get("name", ""), email=buyer.get("email"),
                           description=f"Nengoo - {doc['title']}")
    return _view(payment)


@router.post("/orders/mobile-payment", status_code=201)
async def pay_orders(data: OrdersPayIn, request: Request):
    """Paiement des commandes d'un même passage en caisse (une par vendeur)."""
    if not saspay.enabled():
        raise _not_available()
    phone = _phone(data.phone)
    order_ids = list(dict.fromkeys(data.orderIds))
    orders = await db.orders.find({"id": {"$in": order_ids}}).to_list(len(order_ids))
    if len(orders) != len(order_ids):
        raise HTTPException(status_code=404, detail="Commande introuvable.")
    if len({o["buyerId"] for o in orders}) != 1:
        raise HTTPException(status_code=400, detail="Ces commandes ne peuvent pas être payées ensemble.")
    if any(o.get("paymentStatus") == "paid" for o in orders):
        raise HTTPException(status_code=409, detail="Cette commande est déjà payée.")
    if any(o.get("status") in ("cancelled", "delivered") for o in orders):
        raise HTTPException(status_code=400, detail="Cette commande ne peut plus être payée en ligne.")

    current = await db.mobile_payments.find_one(
        {"purpose": "orders", "orderIds": {"$in": order_ids}, "status": "pending"}, sort=[("createdAt", -1)])
    if current:
        current = await _settle(current, BackgroundTasks())
        if current["status"] == "paid":
            raise HTTPException(status_code=409, detail="Cette commande est déjà payée.")
        if current["status"] == "pending" and datetime.utcnow() - current["createdAt"] < RETRY_AFTER:
            raise HTTPException(status_code=409, detail="Une demande de paiement est déjà envoyée : validez-la sur votre téléphone.")
        await _mark_failed(current, "Remplacée par une nouvelle demande.")
    await _guard(request, phone)

    buyer = await db.users.find_one({"id": orders[0]["buyerId"]}) or {}
    now = datetime.utcnow()
    payment = {
        "id": f"mpay_{uuid.uuid4().hex}",
        "purpose": "orders",
        "status": "pending",
        "amount": int(round(sum(float(o.get("totalAmount") or 0) for o in orders))),
        "operator": data.operator,
        "phone": phone,
        "buyerId": orders[0]["buyerId"],
        "orderIds": order_ids,
        "createdAt": now,
        "updatedAt": now,
    }
    if payment["amount"] <= 0:
        raise HTTPException(status_code=400, detail="Montant à payer invalide.")
    numbers = ", ".join(f"#{i}" for i in order_ids)
    payment = await _start(payment, name=buyer.get("name") or orders[0].get("buyerName", ""),
                           email=buyer.get("email"), description=f"Nengoo - commande {numbers}")
    return _view(payment)


@router.get("/payments/mobile/{payment_id}")
async def mobile_payment_status(payment_id: str, background_tasks: BackgroundTasks):
    """État d'un paiement, pour l'écran qui attend la validation sur le téléphone."""
    payment = await db.mobile_payments.find_one({"id": payment_id})
    if not payment:
        raise HTTPException(status_code=404, detail="Paiement introuvable.")
    checked = payment.get("checkedAt")
    if payment["status"] == "pending" and (not checked or datetime.utcnow() - checked >= RECHECK_EVERY):
        payment = await _settle(payment, background_tasks)
    return _view(payment)


@router.post("/payments/saspay/webhook")
async def saspay_webhook(request: Request, background_tasks: BackgroundTasks):
    raw = await request.body()
    if not saspay.valid_signature(raw, request.headers.get("X-Webhook-Timestamp", ""),
                                  request.headers.get("X-Webhook-Signature", "")):
        return JSONResponse(status_code=403, content={"detail": "Invalid signature"})
    try:
        body = json.loads(raw.decode("utf-8") or "{}")
    except ValueError:
        return {"received": True}
    if not isinstance(body, dict):
        return {"received": True}
    event = str(body.get("event") or request.headers.get("X-Webhook-Event") or "")
    data = body.get("data") if isinstance(body.get("data"), dict) else {}
    if not event.startswith("transaction.") or not data.get("id"):
        return {"received": True}
    payment = await db.mobile_payments.find_one({"saspayId": str(data["id"])})
    if payment:
        # Le contenu du webhook n'est qu'un signal : l'état est redemandé à SasPay
        await _settle(payment, background_tasks)
    else:
        logging.info(f"[SASPAY] webhook {event} for unknown transaction {data.get('id')}")
    return {"received": True}


async def ensure_indexes() -> None:
    await db.mobile_payments.create_index("id", unique=True)
    await db.mobile_payments.create_index("saspayId", sparse=True)
    await db.mobile_payments.create_index("documentPaymentId", sparse=True)
    await db.mobile_payments.create_index([("orderIds", 1), ("status", 1)])
