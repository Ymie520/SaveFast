"""Stripe 一次性付款服务。

所有 Stripe Secret Key 只在后端使用。金额、币种和 Price ID 由服务端配置决定，
浏览器只能提交固定的方案代码 plus/pro。
"""

from __future__ import annotations

from typing import Any, Optional

import stripe
from stripe import StripeClient

from .config import settings


class StripeConfigError(RuntimeError):
    """Stripe 尚未完成服务端配置。"""


def is_configured() -> bool:
    return bool((settings.stripe_secret_key or "").strip()) and bool(settings.stripe_price_plus or settings.stripe_price_pro)


def _client() -> StripeClient:
    key = (settings.stripe_secret_key or "").strip()
    if not key:
        raise StripeConfigError("尚未配置 Stripe Secret Key，请在 .env 中设置 STRIPE_SECRET_KEY")
    return StripeClient(key, max_network_retries=2)


def price_id_for(plan: str) -> str:
    values = {"plus": settings.stripe_price_plus, "pro": settings.stripe_price_pro}
    price_id = values.get(plan)
    if plan not in values or not price_id:
        raise StripeConfigError(f"尚未配置 {plan} 方案的 Stripe Price ID")
    return str(price_id)


def _validate_price(client: StripeClient, plan: str, price_id: str) -> None:
    expected_amount = {"plus": settings.plus_price_amount, "pro": settings.pro_price_amount}[plan]
    price = client.v1.prices.retrieve(price_id)
    if str(object_value(price, "currency", "")).lower() != settings.stripe_currency.lower():
        raise StripeConfigError(f"{plan} 方案的 Stripe Price 币种必须是 {settings.stripe_currency.upper()}")
    if int(object_value(price, "unit_amount", -1) or -1) != expected_amount:
        raise StripeConfigError(f"{plan} 方案的 Stripe Price 金额与服务端配置不一致")
    if object_value(price, "type", "recurring") != "one_time" and object_value(price, "recurring"):
        raise StripeConfigError(f"{plan} 方案必须是一次性 Price，不能自动续费")


def create_checkout_session(*, purchase: dict[str, Any], email: str) -> Any:
    """创建一次性 Checkout Session，并以 purchase_id 作为业务幂等绑定。"""
    client = _client()
    plan = str(purchase["plan"])
    price_id = price_id_for(plan)
    _validate_price(client, plan, price_id)
    base = settings.public_base_url.rstrip("/")
    params = {
        "mode": "payment",
        "line_items": [{"price": price_id, "quantity": 1}],
        "customer_email": email,
        "client_reference_id": str(purchase["id"]),
        "metadata": {
            "purchase_id": str(purchase["id"]),
            "user_id": str(purchase["user_id"]),
            "plan": plan,
        },
        "success_url": f"{base}{settings.stripe_success_path}?session_id={{CHECKOUT_SESSION_ID}}",
        "cancel_url": f"{base}{settings.stripe_cancel_path}?purchase_id={purchase['id']}",
    }
    options = {"idempotency_key": str(purchase["idempotency_key"])}
    return client.v1.checkout.sessions.create(params, options)


def retrieve_checkout_session(session_id: str) -> Any:
    """使用服务端密钥读取 Checkout Session，用于成功页主动核对。"""
    if not session_id or len(session_id) > 200:
        raise StripeConfigError("Checkout Session 标识不正确")
    return _client().v1.checkout.sessions.retrieve(session_id)


def construct_event(payload: bytes, signature: Optional[str]) -> Any:
    secret = (settings.stripe_webhook_secret or "").strip()
    if not secret:
        raise StripeConfigError("尚未配置 STRIPE_WEBHOOK_SECRET")
    # Stripe 官方要求使用未解析的原始请求体进行签名校验。
    return _client().construct_event(payload, signature, secret)


def object_value(obj: Any, key: str, default: Any = None) -> Any:
    if isinstance(obj, dict):
        return obj.get(key, default)
    try:
        return getattr(obj, key)
    except AttributeError:
        return default


def webhook_object_id(event: Any) -> Optional[str]:
    data = object_value(event, "data", {})
    obj = object_value(data, "object", {})
    value = object_value(obj, "id")
    return str(value) if value else None


def session_payment_intent(session: Any) -> Optional[str]:
    return payment_intent_from_charge(session)


def payment_intent_from_charge(charge: Any) -> Optional[str]:
    value = object_value(charge, "payment_intent")
    if isinstance(value, dict):
        value = value.get("id")
    return str(value) if value else None


