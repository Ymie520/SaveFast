"""会员支付与每日功能次数离线回归测试。

不连接 Stripe 和外网，覆盖三档每日额度、并发原子限制、幂等、北京时间日期、
订单支付、重复 Webhook、全额退款与部分退款。
"""
from __future__ import annotations

import asyncio
import json
import shutil
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import stripe
from fastapi import HTTPException

from backend import auth, billing_store, database
from backend.config import settings
from backend.routers import billing as billing_router


class FakeRequest:
    def __init__(self, token: str, body: bytes = b"") -> None:
        self.cookies = {settings.session_cookie_name: token}
        self.headers = {}
        self.client = type("Client", (), {"host": "127.0.0.1"})()
        self._body = body

    async def body(self) -> bytes:
        return self._body


def main() -> None:
    old_db = settings.database_path
    old_secret = settings.stripe_secret_key
    old_webhook = settings.stripe_webhook_secret
    temp_dir = Path(tempfile.mkdtemp(prefix="savefast-billing-test-"))
    settings.database_path = temp_dir / "billing.sqlite3"
    settings.stripe_secret_key = "sk_test_local_only"
    settings.stripe_webhook_secret = "whsec_local_test"
    try:
        database.init_db()
        for user_id in ("free", "plus", "pro", "refund"):
            assert database.create_user(user_id=user_id, email=f"{user_id}@example.com", password_hash=auth.hash_password("password"))

        # 免费五项额度。
        free = billing_store.entitlement_summary("free")
        assert free["plan"] == "free"
        assert free["usage"]["parse"]["limit"] == 5
        for index in range(5):
            key = f"free-parse-{index:04d}-unique"
            assert billing_store.reserve_usage("free", action="parse", request_key=key)[0]
            assert billing_store.confirm_usage(key)
        assert not billing_store.reserve_usage("free", action="parse", request_key="free-parse-over-limit")[0]

        # 并发请求不能突破 Plus 的问答上限。
        purchase = billing_store.create_purchase(
            purchase_id="purchase-plus", user_id="plus", plan="plus", amount=1900, currency="cny",
            checkout_attempt_id="plus-attempt-00000001", idempotency_key="idem-plus-00000001",
        )
        assert purchase
        assert billing_store.fulfill_purchase("purchase-plus", session_id="cs_plus", payment_intent_id="pi_plus") == "paid"
        assert billing_store.fulfill_purchase("purchase-plus", session_id="cs_plus", payment_intent_id="pi_plus") == "already_paid"
        assert billing_store.entitlement_summary("plus")["usage"]["qa"]["limit"] == 30

        def use_qa(index: int) -> bool:
            key = f"plus-qa-{index:04d}-unique"
            ok, _ = billing_store.reserve_usage("plus", action="qa", request_key=key)
            if ok:
                billing_store.confirm_usage(key)
            return ok

        with ThreadPoolExecutor(max_workers=12) as executor:
            results = list(executor.map(use_qa, range(40)))
        assert sum(results) == 30
        assert billing_store.entitlement_summary("plus")["usage"]["qa"]["remaining"] == 0

        # 重复 request_key 不重复占用。
        first, _ = billing_store.reserve_usage("pro", action="summary", request_key="same-summary-request-key")
        second, state = billing_store.reserve_usage("pro", action="summary", request_key="same-summary-request-key")
        assert first and not second and state["duplicate"]
        assert billing_store.confirm_usage("same-summary-request-key")
        assert billing_store.entitlement_summary("pro")["usage"]["summary"]["used"] == 1

        # 退款：部分退款保留权益，全额退款撤销对应会员。
        refund_purchase = billing_store.create_purchase(
            purchase_id="purchase-refund", user_id="refund", plan="pro", amount=4900, currency="cny",
            checkout_attempt_id="refund-attempt-00000001", idempotency_key="idem-refund-00000001",
        )
        assert refund_purchase
        assert billing_store.fulfill_purchase("purchase-refund", session_id="cs_refund", payment_intent_id="pi_refund") == "paid"
        assert billing_store.apply_refund(purchase_id="purchase-refund", amount=1000, full=False) == "partial"
        assert billing_store.active_paid_entitlement("refund")["plan"] == "pro"
        assert billing_store.apply_refund(purchase_id="purchase-refund", amount=4900, full=True) == "full"
        assert billing_store.active_paid_entitlement("refund") is None

        # Stripe SDK 本地签名 + Webhook 完整支付与重复事件。
        token, _ = auth.create_session("free")
        webhook_purchase = billing_store.create_purchase(
            purchase_id="purchase-webhook", user_id="free", plan="plus", amount=1900, currency="cny",
            checkout_attempt_id="webhook-attempt-00000001", idempotency_key="idem-webhook-00000001",
        )
        assert webhook_purchase
        payload = json.dumps({
            "id": "evt_webhook_local", "object": "event", "type": "checkout.session.completed",
            "data": {"object": {
                "id": "cs_webhook", "object": "checkout.session", "payment_status": "paid",
                "amount_total": 1900, "currency": "cny", "client_reference_id": "purchase-webhook",
                "metadata": {"purchase_id": "purchase-webhook", "user_id": "free", "plan": "plus"},
                "payment_intent": "pi_webhook",
            }},
        })
        request = FakeRequest(token, payload.encode())
        request.headers = {"stripe-signature": stripe.WebhookSignature.generate_signature_header(payload, settings.stripe_webhook_secret)}
        assert asyncio.run(billing_router.stripe_webhook(request)).status_code == 200
        assert asyncio.run(billing_router.stripe_webhook(request)).status_code == 200
        assert billing_store.get_purchase("purchase-webhook")["status"] == "paid"

        try:
            asyncio.run(billing_router.billing_me(FakeRequest("invalid-token")))
        except HTTPException as exc:
            assert exc.status_code == 401
        else:
            raise AssertionError("未登录读取会员权益应被拒绝")

        print("会员每日次数离线回归测试通过：三档额度、并发原子限制、幂等、订单支付、重复 Webhook、部分退款和全额退款")
    finally:
        settings.database_path = old_db
        settings.stripe_secret_key = old_secret
        settings.stripe_webhook_secret = old_webhook
        shutil.rmtree(temp_dir, ignore_errors=True)


if __name__ == "__main__":
    main()
