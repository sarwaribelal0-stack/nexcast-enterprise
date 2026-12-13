from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
import shutil
import os

from database import (
    register_or_get_user,
    deduct_usdt_balance,
    save_user_channel,
    get_user_channels
)
from payments import create_crypto_invoice, process_payment_webhook
from connectors import execute_multi_platform_broadcast

app = FastAPI(title="NexCast Enterprise Global SaaS")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

UPLOAD_DIR = "../uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)
BROADCAST_COST_USDT = 2.0

@app.get("/")
def serve_frontend():
    return FileResponse("../frontend/index.html")

@app.post("/api/auth")
def auth_endpoint(email: str = Form(...), ref: str = Form(None)):
    user = register_or_get_user(email.strip().lower(), ref)
    channels = get_user_channels(user["email"])
    return {"user": user, "connected_channels": channels}

@app.post("/api/connect-channel")
def connect_channel_endpoint(
    email: str = Form(...),
    platform: str = Form(...),
    target: str = Form(...),
    token: str = Form("")
):
    save_user_channel(email.strip().lower(), platform, target.strip(), token.strip())
    return {"status": "connected", "platform": platform, "target": target}

@app.post("/api/checkout")
def checkout_endpoint(email: str = Form(...), plan_id: str = Form(...)):
    return create_crypto_invoice(email.strip().lower(), plan_id)

@app.post("/api/webhook/nowpayments")
async def payment_webhook(request: Request):
    payload = await request.json()
    success = process_payment_webhook(payload)
    return {"received": success}

@app.post("/api/broadcast")
async def broadcast_endpoint(
    email: str = Form(...),
    media: UploadFile = File(...),
    caption: str = Form(""),
    platforms: str = Form(...),
    ai_clip: bool = Form(False)
):
    clean_email = email.strip().lower()
    platform_list = [p.strip() for p in platforms.split(",") if p.strip()]
    if not platform_list:
        raise HTTPException(status_code=400, detail="Select at least one target network")

    cost = BROADCAST_COST_USDT + (3.0 if ai_clip else 0.0)
    charged = deduct_usdt_balance(clean_email, cost, f"Global Broadcast ({len(platform_list)} networks)")
    if not charged:
        raise HTTPException(status_code=402, detail="Insufficient USDT balance. Please upgrade your plan.")

    file_path = os.path.join(UPLOAD_DIR, media.filename)
    with open(file_path, "wb") as buf:
        shutil.copyfileobj(media.file, buf)

    user_channels = get_user_channels(clean_email)
    report = execute_multi_platform_broadcast(platform_list, user_channels, file_path, caption, ai_clip)

    user = register_or_get_user(clean_email)
    return {
        "status": "success",
        "charged_usdt": cost,
        "new_balance": user["balance_usdt"],
        "dispatch_report": report
    }
