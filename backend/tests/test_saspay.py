"""Paiement Mobile Money avec SasPay : client (saspay.py) et parcours
(routers/mobile_payments.py).

Aucun appel réseau : SasPay est remplacé par des fonctions de test. Les
parcours utilisent une base MongoDB LOCALE jetable (ignorés sans MongoDB).
Lancer depuis backend/ :  python -m pytest tests/test_saspay.py
"""
import asyncio
import hashlib
import hmac
import json
import os
import sys
import time
import uuid

import pytest
from fastapi import BackgroundTasks, HTTPException

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import saspay  # noqa: E402

SECRET = "whsec_test"
NOW = 1_800_000_000


def sign(body: bytes, timestamp: str, secret: str = SECRET) -> str:
    return hmac.new(secret.encode(), timestamp.encode() + b"." + body, hashlib.sha256).hexdigest()


# --- Client -----------------------------------------------------------------------

def test_good_signature_is_accepted():
    body = b'{"event":"transaction.success"}'
    assert saspay.valid_signature(body, str(NOW), sign(body, str(NOW)), SECRET, now=NOW)


def test_signature_of_another_body_or_secret_is_refused():
    body = b'{"event":"transaction.success"}'
    assert not saspay.valid_signature(b'{"event":"x"}', str(NOW), sign(body, str(NOW)), SECRET, now=NOW)
    assert not saspay.valid_signature(body, str(NOW), sign(body, str(NOW), "other"), SECRET, now=NOW)


def test_old_or_missing_timestamp_is_refused():
    body = b"{}"
    old = str(NOW - 301)
    assert not saspay.valid_signature(body, old, sign(body, old), SECRET, now=NOW)
    assert not saspay.valid_signature(body, "", sign(body, ""), SECRET, now=NOW)


def test_no_webhook_secret_refuses_everything():
    body = b"{}"
    assert not saspay.valid_signature(body, str(NOW), sign(body, str(NOW), ""), "", now=NOW)


@pytest.mark.parametrize("raw", ["690000000", "+237 690 00 00 00", "00237690000000", "237-690-000-000"])
def test_cameroon_numbers_are_normalized(raw):
    assert saspay.cameroon_phone(raw) == "+237690000000"


@pytest.mark.parametrize("raw", ["", "12345", "+22997505050", "237290000000"])
def test_other_numbers_are_refused(raw):
    assert saspay.cameroon_phone(raw) is None


def test_customer_without_email_gets_the_fallback_and_a_last_name(monkeypatch):
    monkeypatch.delenv("SASPAY_FALLBACK_EMAIL", raising=False)
    c = saspay.customer("Awa", None, "+237690000000")
    assert c == {"email": "paiements@nengoo.com", "first_name": "Awa", "last_name": "Awa", "phone": "+237690000000"}
    assert saspay.customer("Awa Ngono Bella", "a@b.cm", "+237690000000")["last_name"] == "Ngono Bella"


def test_environment_defaults_to_sandbox(monkeypatch):
    monkeypatch.delenv("SASPAY_ENV", raising=False)
    assert saspay.base_url() == saspay.BASE_URLS["sandbox"]
    monkeypatch.setenv("SASPAY_ENV", "live")
    assert saspay.base_url() == saspay.BASE_URLS["live"]


# --- Parcours ----------------------------------------------------------------------

def _local_mongo():
    from pymongo import MongoClient
    try:
        MongoClient("mongodb://127.0.0.1:27017", serverSelectionTimeoutMS=500).server_info()
        return True
    except Exception:
        return False


needs_db = pytest.mark.skipif(not _local_mongo(), reason="pas de MongoDB local")


class FakeSasPay:
    """Remplace les appels réseau : chaque push crée une transaction dont on
    choisit l'état (et le montant payé) à la main."""

    def __init__(self):
        self.transactions = {}
        self.pushes = []

    async def push_payment(self, **kwargs):
        tx = f"tx_{uuid.uuid4().hex[:8]}"
        self.transactions[tx] = {"status": "PENDING", "amount": float(kwargs["amount"])}
        self.pushes.append(kwargs)
        return {"id": tx, "status": "PENDING", "checkout_url": "", "instructions": ""}

    async def verify(self, tx):
        t = self.transactions[tx]
        return {"status": t["status"], "amount": t["amount"], "currency": "XAF"}


class FakeRequest:
    def __init__(self, buyer_id=None, body=b"", headers=None):
        self.scope = {"state": {"auth": {"typ": "buyer", "sub": buyer_id}} if buyer_id else {}}
        self.headers = headers or {}
        self.client = type("C", (), {"host": "127.0.0.1"})()
        self._body = body

    async def body(self):
        return self._body


@pytest.fixture
def env(monkeypatch):
    from motor.motor_asyncio import AsyncIOMotorClient
    import login_limiter
    import server  # noqa: F401 — charge les routeurs dans l'ordre de l'application
    import routers.documents as documents_router
    import routers.mobile_payments as mp

    fake = FakeSasPay()
    monkeypatch.setattr(mp.saspay, "push_payment", fake.push_payment)
    monkeypatch.setattr(mp.saspay, "verify", fake.verify)
    monkeypatch.setenv("SASPAY_SECRET_KEY", "sk_test_x")
    monkeypatch.setenv("SASPAY_WEBHOOK_SECRET", SECRET)

    async def no_notify(*_args, **_kwargs):
        return None

    monkeypatch.setattr(mp, "notify", no_notify)
    login_limiter.reset()

    def run(scenario):
        """Base jetable créée et supprimée dans la boucle du scénario."""
        async def wrapped():
            client = AsyncIOMotorClient("mongodb://127.0.0.1:27017")
            db = client[f"nengoo_pytest_{uuid.uuid4().hex[:6]}"]
            monkeypatch.setattr(mp, "db", db)
            monkeypatch.setattr(documents_router, "db", db)
            try:
                await scenario(mp, db, fake)
            finally:
                await client.drop_database(db.name)
                client.close()
        asyncio.run(wrapped())

    return run


async def _seed_document(db):
    await db.users.insert_one({"id": "buyer_1", "type": "buyer", "name": "Awa Ngono",
                               "whatsapp": "+237690000001", "status": "active"})
    await db.documents.insert_one({"id": "doc_1", "slug": "bac-c", "title": "Bac C 2025",
                                   "price": 500, "status": "published"})


async def _seed_orders(db, *totals):
    await db.users.insert_one({"id": "buyer_2", "type": "buyer", "name": "Paul", "whatsapp": "+237690000002"})
    ids = []
    for i, total in enumerate(totals):
        ids.append(f"ord_{i}")
        await db.orders.insert_one({"id": f"ord_{i}", "buyerId": "buyer_2", "sellerId": f"seller_{i}",
                                    "totalAmount": total, "status": "received", "paymentStatus": "pending"})
    return ids


@needs_db
def test_document_is_unlocked_once_saspay_confirms(env):
    async def scenario(mp, db, fake):
        await _seed_document(db)
        out = await mp.pay_document("doc_1", mp.MobilePayIn(operator="mtn", phone="690 00 00 01"),
                                    FakeRequest("buyer_1"))
        assert out["status"] == "pending" and out["amount"] == 500
        assert fake.pushes[0]["phone"] == "+237690000001" and fake.pushes[0]["operator"] == "mtn"
        assert not await db.document_access.find_one({"buyerId": "buyer_1"})

        # Toujours en attente : rien n'est débloqué
        stored = await db.mobile_payments.find_one({"id": out["id"]})
        assert (await mp._settle(stored, BackgroundTasks()))["status"] == "pending"

        fake.transactions[stored["saspayId"]]["status"] = "SUCCESS"
        await db.mobile_payments.update_one({"id": out["id"]}, {"$unset": {"checkedAt": ""}})
        polled = await mp.mobile_payment_status(out["id"], BackgroundTasks())
        assert polled["status"] == "paid"
        access = await db.document_access.find_one({"buyerId": "buyer_1", "documentId": "doc_1"})
        assert access and access["source"] == "payment"
        assert (await db.document_payments.find_one({"id": stored["documentPaymentId"]}))["status"] == "approved"

        # Deuxième confirmation (webhook après l'écran) : pas de second accès
        await mp._mark_paid(stored, BackgroundTasks())
        assert await db.document_access.count_documents({"buyerId": "buyer_1"}) == 1

        with pytest.raises(HTTPException) as owned:
            await mp.pay_document("doc_1", mp.MobilePayIn(operator="mtn", phone="690000001"), FakeRequest("buyer_1"))
        assert owned.value.status_code == 409

    env(scenario)


@needs_db
def test_refused_document_payment_can_be_retried(env):
    async def scenario(mp, db, fake):
        await _seed_document(db)
        first = await mp.pay_document("doc_1", mp.MobilePayIn(operator="orange", phone="690000001"),
                                      FakeRequest("buyer_1"))
        # Une deuxième demande tout de suite : refusée, la première attend le client
        with pytest.raises(HTTPException) as busy:
            await mp.pay_document("doc_1", mp.MobilePayIn(operator="orange", phone="690000001"),
                                  FakeRequest("buyer_1"))
        assert busy.value.status_code == 409

        stored = await db.mobile_payments.find_one({"id": first["id"]})
        fake.transactions[stored["saspayId"]]["status"] = "FAILED"
        await mp._settle(stored, BackgroundTasks())
        assert (await db.mobile_payments.find_one({"id": first["id"]}))["status"] == "failed"
        assert (await db.document_payments.find_one({"id": stored["documentPaymentId"]}))["status"] == "cancelled"

        again = await mp.pay_document("doc_1", mp.MobilePayIn(operator="mtn", phone="690000001"),
                                      FakeRequest("buyer_1"))
        assert again["status"] == "pending" and len(fake.pushes) == 2

    env(scenario)


@needs_db
def test_orders_are_paid_together_and_underpayment_unlocks_nothing(env):
    async def scenario(mp, db, fake):
        ids = await _seed_orders(db, 3000, 1500)
        out = await mp.pay_orders(mp.OrdersPayIn(orderIds=ids, operator="mtn", phone="690000002"), FakeRequest())
        assert out["amount"] == 4500

        stored = await db.mobile_payments.find_one({"id": out["id"]})
        fake.transactions[stored["saspayId"]].update(status="SUCCESS", amount=4000.0)
        assert (await mp._settle(stored, BackgroundTasks()))["status"] == "review"
        assert {o["paymentStatus"] async for o in db.orders.find()} == {"pending"}

        ids2 = ["ord_x"]
        await db.orders.insert_one({"id": "ord_x", "buyerId": "buyer_2", "sellerId": "s", "totalAmount": 2000,
                                    "status": "received", "paymentStatus": "pending"})
        out2 = await mp.pay_orders(mp.OrdersPayIn(orderIds=ids2, operator="orange", phone="690000002"), FakeRequest())
        stored2 = await db.mobile_payments.find_one({"id": out2["id"]})
        fake.transactions[stored2["saspayId"]]["status"] = "SUCCESS"
        await mp._settle(stored2, BackgroundTasks())
        order = await db.orders.find_one({"id": "ord_x"})
        assert (order["paymentStatus"], order["paymentMethod"]) == ("paid", "mobileMoney")

        with pytest.raises(HTTPException) as paid:
            await mp.pay_orders(mp.OrdersPayIn(orderIds=ids2, operator="mtn", phone="690000002"), FakeRequest())
        assert paid.value.status_code == 409

    env(scenario)


@needs_db
def test_orders_of_two_buyers_cannot_be_paid_together(env):
    async def scenario(mp, db, fake):
        await _seed_orders(db, 1000)
        await db.orders.insert_one({"id": "ord_other", "buyerId": "buyer_9", "sellerId": "s",
                                    "totalAmount": 1000, "status": "received", "paymentStatus": "pending"})
        with pytest.raises(HTTPException) as mixed:
            await mp.pay_orders(mp.OrdersPayIn(orderIds=["ord_0", "ord_other"], operator="mtn", phone="690000002"),
                                FakeRequest())
        assert mixed.value.status_code == 400

    env(scenario)


@needs_db
def test_webhook_needs_a_valid_signature_and_rechecks_with_saspay(env):
    async def scenario(mp, db, fake):
        ids = await _seed_orders(db, 2500)
        out = await mp.pay_orders(mp.OrdersPayIn(orderIds=ids, operator="mtn", phone="690000002"), FakeRequest())
        tx = (await db.mobile_payments.find_one({"id": out["id"]}))["saspayId"]
        body = json.dumps({"event": "transaction.success", "data": {"id": tx, "status": "SUCCESS"}}).encode()
        ts = str(int(time.time()))

        forged = await mp.saspay_webhook(
            FakeRequest(body=body, headers={"X-Webhook-Timestamp": ts, "X-Webhook-Signature": "0" * 64}),
            BackgroundTasks())
        assert forged.status_code == 403

        # Signature valide, mais SasPay dit encore « en attente » : rien ne change
        signed = {"X-Webhook-Timestamp": ts, "X-Webhook-Signature": sign(body, ts)}
        await mp.saspay_webhook(FakeRequest(body=body, headers=signed), BackgroundTasks())
        assert (await db.orders.find_one({"id": ids[0]}))["paymentStatus"] == "pending"

        fake.transactions[tx]["status"] = "SUCCESS"
        await mp.saspay_webhook(FakeRequest(body=body, headers=signed), BackgroundTasks())
        assert (await db.orders.find_one({"id": ids[0]}))["paymentStatus"] == "paid"

    env(scenario)


@needs_db
@pytest.mark.parametrize("missing", ["SASPAY_SECRET_KEY", "SASPAY_WEBHOOK_SECRET"])
def test_without_config_online_payment_is_off(env, monkeypatch, missing):
    # Variable absente ou vide : MTN et Orange Money ne sont pas proposés
    monkeypatch.setenv(missing, "  ")

    async def scenario(mp, db, fake):
        assert (await mp.mobile_payment_config())["enabled"] is False
        with pytest.raises(HTTPException) as off:
            await mp.pay_orders(mp.OrdersPayIn(orderIds=["ord_0"], operator="mtn", phone="690000002"), FakeRequest())
        assert off.value.status_code == 503

    env(scenario)
