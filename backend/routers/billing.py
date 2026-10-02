"""人民币一次性会员支付、每日功能次数与 Stripe Webhook。"""

from __future__ import annotations

import asyncio
import logging
import uuid
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import JSONResponse

from .. import auth, billing_store, stripe_service
from ..config import settings
from ..models import BillingMeResponse, BillingStatusResponse, CheckoutRequest, CheckoutResponse, EntitlementResponse, PlanInfo, UsageItem

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/billing", tags=["billing"])

_PLAN_INFO = {
    "plus": ("Plus", settings.plus_price_amount),
    "pro": ("Pro", settings.pro_price_amount),
}

_reconciling_purchase_ids: set[str] = set()
_reconcile_guard = asyncio.Lock()


def _public_entitlement(user_id: str) -> EntitlementResponse:
    item = billing_store.entitlement_summary(user_id)
    usage = {
        action: UsageItem(
            used=int(value.get("used", 0)),
            reserved=int(value.get("reserved", 0)),
            limit=int(value.get("limit", 0)),
            remaining=int(value.get("remaining", 0)),
        )
        for action, value in dict(item.get("usage", {})).items()
    }
    return EntitlementResponse(
        plan=str(item.get("plan", "free")),
        starts_at=str(item.get("starts_at", "")),
        expires_at=item.get("expires_at"),
        usage_date=str(item.get("usage_date", billing_store.usage_date())),
        usage=usage,
    )


def _user(request: Request) -> dict[str, Any]:
    return auth.get_current_user_from_request(request)


def _plan_available(plan: str) -> bool:
    try:
        stripe_service.price_id_for(plan)
    except stripe_service.StripeConfigError:
        return False
    return bool((settings.stripe_secret_key or "").strip())


@router.get("/plans", response_model=list[PlanInfo], summary="读取会员方案")
async def plans() -> list[PlanInfo]:
    return [
        PlanInfo(
            id=plan,
            name=name,
            amount=amount,
            currency=settings.stripe_currency.upper(),
            membership_days=settings.membership_days,
            daily_limits=billing_store.plan_limits(plan),
            available=_plan_available(plan),
        )
        for plan, (name, amount) in _PLAN_INFO.items()
    ]


@router.get("/me", response_model=BillingMeResponse, summary="读取当前会员权益")
async def billing_me(request: Request) -> BillingMeResponse:
    user = _user(request)
    user_id = str(user["id"])
    return BillingMeResponse(entitlement=_public_entitlement(user_id), purchases=billing_store.list_public_purchases(user_id))


@router.post("/checkout", response_model=CheckoutResponse, summary="创建一次性会员 Checkout")
async def create_checkout(payload: CheckoutRequest, request: Request) -> CheckoutResponse:
    user = _user(request)
    if not bool(user["email_verified"]):
        raise HTTPException(status_code=403, detail="请先完成邮箱验证，再购买会员")
    if not stripe_service.is_configured():
        raise HTTPException(status_code=503, detail="Stripe 尚未配置，请在 .env 中设置测试密钥和 Price ID")
    name, amount = _PLAN_INFO[payload.plan]
    purchase_id = uuid.uuid4().hex
    idempotency_key = f"savefast-checkout-{payload.checkout_attempt_id}"
    purchase = billing_store.create_purchase(
        purchase_id=purchase_id,
        user_id=str(user["id"]),
        plan=payload.plan,
        amount=amount,
        currency=settings.stripe_currency,
        checkout_attempt_id=payload.checkout_attempt_id,
        idempotency_key=idempotency_key,
    )
    if purchase is None:
        raise HTTPException(status_code=409, detail="你当前已有有效会员，会员到期后才能再次购买")
    try:
        session = stripe_service.create_checkout_session(purchase=purchase, email=str(user["email"]))
        session_id = stripe_service.object_value(session, "id")
        session_url = stripe_service.object_value(session, "url")
        if not session_id or not session_url:
            raise RuntimeError("Stripe 未返回有效的 Checkout 地址")
        billing_store.set_purchase_session(str(purchase["id"]), str(session_id))
    except stripe_service.StripeConfigError as exc:
        billing_store.mark_purchase_failed(str(purchase["id"]), str(exc))
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        logger.exception("创建 Stripe Checkout 失败 purchase=%s", purchase["id"])
        billing_store.mark_purchase_failed(str(purchase["id"]), "Stripe Checkout 创建失败")
        raise HTTPException(status_code=502, detail="支付页面创建失败，请稍后重试") from exc
    logger.info("创建一次性 Checkout purchase=%s plan=%s name=%s", purchase["id"], payload.plan, name)
    return CheckoutResponse(checkout_url=str(session_url), purchase_id=str(purchase["id"]))


def _fulfill_paid_session(purchase: dict[str, Any], session: Any) -> str:
    """共用 Stripe 返回值校验，浏览器跳转参数不能作为付款凭据。"""
    value = stripe_service.object_value
    session_id = str(value(session, "id", ""))
    if not session_id or (purchase["stripe_session_id"] and session_id != purchase["stripe_session_id"]):
        raise ValueError("支付会话与订单不匹配")
    metadata = value(session, "metadata", {}) or {}
    if str(value(metadata, "purchase_id", "")) != str(purchase["id"]):
        raise ValueError("支付订单标识不匹配")
    if str(value(session, "client_reference_id", "")) != str(purchase["id"]):
        raise ValueError("支付订单引用不匹配")
    if str(value(metadata, "user_id", "")) != str(purchase["user_id"]):
        raise ValueError("支付用户归属不匹配")
    if str(value(metadata, "plan", "")) != str(purchase["plan"]):
        raise ValueError("支付方案不匹配")
    if value(session, "mode") != "payment" or value(session, "payment_status") != "paid":
        raise ValueError("Stripe 尚未确认一次性付款成功")
    currency = str(value(session, "currency", "")).lower()
    amount_total = value(session, "amount_total")
    if currency != str(purchase["currency"]).lower() or amount_total is None or int(amount_total) != int(purchase["amount"]):
        raise ValueError("支付金额或币种不匹配")
    result = billing_store.fulfill_purchase(
        str(purchase["id"]), session_id=session_id,
        payment_intent_id=stripe_service.session_payment_intent(session),
    )
    if result == "invalid":
        raise ValueError("支付订单无效或已退款，无法重复开通")
    return result


async def _reconcile_purchase(purchase: dict[str, Any]) -> dict[str, Any]:
    """后台主动查询 Stripe，仅处理已绑定当前用户的未完成订单。"""
    session_id = purchase.get("stripe_session_id")
    if not session_id or purchase["status"] in {"paid", "cancelled"} or purchase.get("refund_status") == "full":
        return purchase
    try:
        session = await asyncio.wait_for(
            asyncio.to_thread(stripe_service.retrieve_checkout_session, str(session_id)), timeout=20,
        )
    except stripe_service.StripeConfigError:
        raise
    except asyncio.TimeoutError as exc:
        raise HTTPException(status_code=504, detail="核对支付超时；无需再次付款") from exc
    except Exception as exc:  # noqa: BLE001 - 网络失败由下一次轮询或 Webhook 重试
        logger.warning("Stripe 支付核对请求失败 purchase=%s error=%s", purchase["id"], type(exc).__name__)
        raise HTTPException(status_code=502, detail="暂时无法向 Stripe 核对支付；无需再次付款") from exc
    try:
        if stripe_service.object_value(session, "payment_status") == "paid":
            _fulfill_paid_session(purchase, session)
        elif stripe_service.object_value(session, "status") == "expired":
            billing_store.mark_purchase_failed(str(purchase["id"]), "支付页面已过期，未完成付款")
    except ValueError as exc:
        logger.warning("Stripe 支付核对不匹配 purchase=%s reason=%s", purchase["id"], str(exc))
        raise HTTPException(status_code=409, detail=f"支付核对失败：{exc}；请保留订单信息，不要重复付款") from exc
    return billing_store.get_purchase(str(purchase["id"])) or purchase


async def _reconcile_purchase_in_background(purchase: dict[str, Any]) -> None:
    """在后台核对 Stripe，避免成功页等待外部网络。"""
    purchase_id = str(purchase["id"])
    try:
        await _reconcile_purchase(purchase)
    except HTTPException as exc:
        logger.warning("后台核对支付失败 purchase=%s status=%s detail=%s", purchase_id, exc.status_code, exc.detail)
    except Exception:  # noqa: BLE001 - 后台核对失败由下一次轮询或 Webhook 重试
        logger.exception("后台核对支付异常 purchase=%s", purchase_id)
    finally:
        _reconciling_purchase_ids.discard(purchase_id)


async def _schedule_reconciliation(purchase: dict[str, Any]) -> None:
    """为未完成订单启动单个后台核对任务，接口本身立即返回本地状态。"""
    if not purchase.get("stripe_session_id") or purchase["status"] in {"paid", "cancelled"} or purchase.get("refund_status") == "full":
        return
    purchase_id = str(purchase["id"])
    async with _reconcile_guard:
        if purchase_id in _reconciling_purchase_ids:
            return
        _reconciling_purchase_ids.add(purchase_id)
        asyncio.create_task(_reconcile_purchase_in_background(purchase))


@router.get("/status", response_model=BillingStatusResponse, summary="按 Checkout Session 查询支付状态")
async def purchase_status_by_session(session_id: str = Query(...), request: Request = None) -> BillingStatusResponse:
    user = _user(request)
    purchase = billing_store.get_purchase_by_session(session_id)
    if not purchase or str(purchase["user_id"]) != str(user["id"]):
        raise HTTPException(status_code=404, detail="支付记录不存在")
    await _schedule_reconciliation(purchase)
    return BillingStatusResponse(purchase_id=str(purchase["id"]), status=str(purchase["status"]), entitlement=_public_entitlement(str(user["id"])))


@router.get("/status/{purchase_id}", response_model=BillingStatusResponse, summary="按订单号查询支付状态")
async def purchase_status(purchase_id: str, request: Request) -> BillingStatusResponse:
    user = _user(request)
    purchase = billing_store.get_purchase(purchase_id)
    if not purchase or str(purchase["user_id"]) != str(user["id"]):
        raise HTTPException(status_code=404, detail="支付记录不存在")
    await _schedule_reconciliation(purchase)
    return BillingStatusResponse(purchase_id=purchase_id, status=str(purchase["status"]), entitlement=_public_entitlement(str(user["id"])))


@router.post("/webhook", summary="Stripe Webhook")
async def stripe_webhook(request: Request) -> JSONResponse:
    payload = await request.body()
    signature = request.headers.get("stripe-signature")
    try:
        event = stripe_service.construct_event(payload, signature)
    except stripe_service.StripeConfigError as exc:
        return JSONResponse({"detail": str(exc)}, status_code=503)
    except Exception:
        logger.warning("Stripe Webhook 签名验证失败")
        return JSONResponse({"detail": "Webhook 签名验证失败"}, status_code=400)

    event_id = str(stripe_service.object_value(event, "id", ""))
    event_type = str(stripe_service.object_value(event, "type", ""))
    object_id = stripe_service.webhook_object_id(event)
    if not event_id or not billing_store.claim_stripe_event(event_id, event_type, object_id):
        return JSONResponse({"received": True, "duplicate": True})

    try:
        data = stripe_service.object_value(event, "data", {})
        obj = stripe_service.object_value(data, "object", {})
        if event_type in {"checkout.session.completed", "checkout.session.async_payment_succeeded"}:
            if str(stripe_service.object_value(obj, "payment_status", "")) != "paid":
                billing_store.finish_stripe_event(event_id, "ignored", "支付状态不是 paid")
                return JSONResponse({"received": True})
            metadata = stripe_service.object_value(obj, "metadata", {}) or {}
            purchase_id = stripe_service.object_value(metadata, "purchase_id") or stripe_service.object_value(obj, "client_reference_id")
            if not purchase_id:
                raise ValueError("Checkout 缺少 purchase_id")
            purchase = billing_store.get_purchase(str(purchase_id))
            if not purchase:
                raise ValueError("支付记录不存在")
            if str(stripe_service.object_value(metadata, "user_id", purchase["user_id"])) != str(purchase["user_id"]):
                raise ValueError("支付用户归属不匹配")
            if str(stripe_service.object_value(metadata, "plan", purchase["plan"])) != str(purchase["plan"]):
                raise ValueError("支付方案不匹配")
            currency = str(stripe_service.object_value(obj, "currency", purchase["currency"])).lower()
            amount_total = stripe_service.object_value(obj, "amount_total")
            if currency != str(purchase["currency"]).lower() or amount_total is not None and int(amount_total) != int(purchase["amount"]):
                raise ValueError("支付金额或币种不匹配")
            result = billing_store.fulfill_purchase(
                str(purchase_id),
                session_id=str(stripe_service.object_value(obj, "id", "")),
                payment_intent_id=stripe_service.session_payment_intent(obj),
            )
            if result == "invalid":
                raise ValueError("支付记录无效")
        elif event_type in {"checkout.session.async_payment_failed", "checkout.session.expired"}:
            metadata = stripe_service.object_value(obj, "metadata", {}) or {}
            purchase_id = stripe_service.object_value(metadata, "purchase_id") or stripe_service.object_value(obj, "client_reference_id")
            if purchase_id:
                billing_store.mark_purchase_failed(str(purchase_id), "Stripe 支付未完成")
        elif event_type in {"charge.refunded", "charge.refund.updated"}:
            payment_intent = stripe_service.payment_intent_from_charge(obj)
            purchase = billing_store.get_purchase_by_payment_intent(payment_intent) if payment_intent else None
            if not purchase:
                raise ValueError("退款对应的支付订单不存在")
            currency = str(stripe_service.object_value(obj, "currency", purchase["currency"])).lower()
            if currency != str(purchase["currency"]).lower():
                raise ValueError("退款币种不匹配")
            refunded = int(stripe_service.object_value(obj, "amount_refunded", 0) or 0)
            full = refunded >= int(purchase["amount"])
            billing_store.apply_refund(purchase_id=str(purchase["id"]), amount=refunded, full=full)
        billing_store.finish_stripe_event(event_id, "processed")
        return JSONResponse({"received": True})
    except Exception as exc:  # noqa: BLE001
        logger.exception("处理 Stripe Webhook 失败 event=%s", event_id)
        billing_store.finish_stripe_event(event_id, "failed", str(exc))
        return JSONResponse({"detail": "Webhook 处理失败"}, status_code=500)
