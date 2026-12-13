import os
import requests
from datetime import datetime
from database import add_usdt_balance

NOWPAYMENTS_API_KEY = os.getenv("NOWPAYMENTS_API_KEY", "HNHFTRV-ZJH40KK-GYMXM8Q-1KTKC8T")
IPN_SECRET_KEY = os.getenv("IPN_SECRET_KEY", "1TFOWgh3+agLL19KK91j+ZxxNb9BZ2VHx")
IPN_CALLBACK_URL = os.getenv("IPN_CALLBACK_URL", "https://" + "nexcast-enterprise" + ".onrender.com" + "/api/webhook/nowpayments")
PRICING_PLANS = {
    "starter": {"name": "Creator Starter (50 Credits)", "price_usdt": 29.0, "credits": 50.0},
    "pro": {"name": "Pro AI Studio (200 Credits)", "price_usdt": 79.0, "credits": 200.0},
    "enterprise": {"name": "Global Agency (1000 Credits)", "price_usdt": 299.0, "credits": 1000.0}
}

def create_crypto_invoice(user_email: str, plan_id: str):
    plan = PRICING_PLANS.get(plan_id)
    if not plan:
        return {"error": "Invalid plan selected"}

    if NOWPAYMENTS_API_KEY == "YOUR_NOWPAYMENTS_API_KEY":
        add_usdt_balance(user_email, plan["credits"], f"Sandbox Credit: {plan['name']}")
        return {
            "status": "sandbox_paid",
            "message": f"{plan['credits']} USDT added! Put NOWPayments API key for live crypto checkout.",
            "credited": plan["credits"]
        }

    url = "https://" + "api.nowpayments.io" + "/v1/invoice"
    headers = {"x-api-key": NOWPAYMENTS_API_KEY, "Content-Type": "application/json"}
    order_id = f"{user_email}|{plan_id}|{int(datetime.utcnow().timestamp())}"
    payload = {
        "price_amount": plan["price_usdt"],
        "price_currency": "usd",
        "pay_currency": "usdttrc20",
        "ipn_callback_url": IPN_CALLBACK_URL,
        "order_id": order_id,
        "order_description": f"NexCast Enterprise - {plan['name']}"
    }

    response = requests.post(url, json=payload, headers=headers, timeout=15)
    data = response.json()

    if "invoice_url" in data:
        return {
            "status": "invoice_created",
            "invoice_id": data.get("id"),
            "payment_url": data["invoice_url"],
            "amount_usdt": plan["price_usdt"]
        }
    return {"error": "Gateway connection failed", "details": data}

def process_payment_webhook(payload: dict):
    payment_status = payload.get("payment_status")
    order_id = payload.get("order_id", "")

    if payment_status in ["finished", "confirmed"] and "|" in order_id:
        user_email, plan_id, _ = order_id.split("|", 2)
        plan = PRICING_PLANS.get(plan_id)
        if plan:
            add_usdt_balance(user_email, plan["credits"], f"Live USDT Payment ({plan['name']})")
            return True
    return False
