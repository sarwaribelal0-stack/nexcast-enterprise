from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
import sqlite3
import uuid
import os
import requests

app = FastAPI(title="CloseAI Enterprise SaaS")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

DB_PATH = "closeai_live.db"
NOWPAYMENTS_API_KEY = os.getenv("NOWPAYMENTS_API_KEY", "")
IPN_URL = "https://onrender.com"

def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""CREATE TABLE IF NOT EXISTS merchants (
        email TEXT PRIMARY KEY,
        api_key TEXT,
        balance_usdt REAL DEFAULT 0.0,
        plan TEXT DEFAULT 'Free Trial (20 Msgs)',
        msgs_left INTEGER DEFAULT 20
    )""")
    c.execute("""CREATE TABLE IF NOT EXISTS agents (
        agent_id TEXT PRIMARY KEY,
        owner_email TEXT,
        business_name TEXT,
        knowledge_base TEXT,
        tone TEXT,
        total_chats INTEGER DEFAULT 0
    )""")
    conn.commit()
    conn.close()

init_db()

@app.get("/")
def home():
    return FileResponse("../frontend/index.html")

@app.post("/api/merchant/login")
def merchant_login(email: str = Form(...), openai_key: str = Form("")):
    clean = email.strip().lower()
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT email, api_key, balance_usdt, plan, msgs_left FROM merchants WHERE email=?", (clean,))
    row = c.fetchone()
    if not row:
        c.execute("INSERT INTO merchants (email, api_key) VALUES (?, ?)", (clean, openai_key.strip()))
        conn.commit()
        row = (clean, openai_key.strip(), 0.0, "Free Trial (20 Msgs)", 20)
    elif openai_key.strip():
        c.execute("UPDATE merchants SET api_key=? WHERE email=?", (openai_key.strip(), clean))
        conn.commit()
        row = (clean, openai_key.strip(), row[2], row[3], row[4])
    c.execute("SELECT agent_id, business_name, total_chats FROM agents WHERE owner_email=?", (clean,))
    bots = [{"id": r[0], "name": r[1], "chats": r[2]} for r in c.fetchall()]
    conn.close()
    return {"email": row[0], "has_key": bool(row[1]), "balance": row[2], "plan": row[3], "msgs_left": row[4], "agents": bots}

@app.post("/api/agent/create")
def create_agent(email: str = Form(...), business_name: str = Form(...), knowledge_base: str = Form(...), tone: str = Form("Persuasive Sales Closer")):
    clean = email.strip().lower()
    agent_id = uuid.uuid4().hex[:10]
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("INSERT INTO agents (agent_id, owner_email, business_name, knowledge_base, tone) VALUES (?, ?, ?, ?, ?)",
              (agent_id, clean, business_name.strip(), knowledge_base.strip(), tone.strip()))
    conn.commit()
    conn.close()
    return {"agent_id": agent_id, "share_url": f"/?bot={agent_id}"}

@app.get("/api/agent/{agent_id}")
def get_agent_public(agent_id: str):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT business_name, tone FROM agents WHERE agent_id=?", (agent_id,))
    row = c.fetchone()
    conn.close()
    if not row:
        raise HTTPException(status_code=404, detail="Sales Agent not found")
    return {"agent_id": agent_id, "business_name": row[0], "tone": row[1]}

@app.post("/api/chat/{agent_id}")
def live_customer_chat(agent_id: str, message: str = Form(...)):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT owner_email, business_name, knowledge_base, tone FROM agents WHERE agent_id=?", (agent_id,))
    bot = c.fetchone()
    if not bot:
        conn.close()
        raise HTTPException(status_code=404, detail="Agent not found")
    c.execute("SELECT api_key, msgs_left FROM merchants WHERE email=?", (bot[0],))
    merch = c.fetchone()
    if not merch or merch[1] <= 0:
        conn.close()
        raise HTTPException(status_code=402, detail="Message quota reached. Please upgrade USDT plan.")
    if not merch[0]:
        conn.close()
        raise HTTPException(status_code=400, detail="AI API Key is missing in your dashboard.")

    key = merch[0].strip()
    if key.startswith("gsk_"):
        api_url = "https://groq.com"
        model_name = "llama-3.3-70b-versatile"
    else:
        api_url = "https://openai.com"
        model_name = "gpt-4o-mini"

    sys_prompt = f"You are the official AI Sales Closer for '{bot[1]}'. Tone: {bot[3]}. Answer clearly and persuasively using only this store info:\n\n{bot[2]}"

    try:
        resp = requests.post(
            api_url,
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
            json={"model": model_name, "messages": [{"role": "system", "content": sys_prompt}, {"role": "user", "content": message}]},
            timeout=25
        )
        data = resp.json()
        if resp.status_code != 200:
            err_msg = data.get("error", {}).get("message", resp.text)
            conn.close()
            raise HTTPException(status_code=500, detail=f"AI Provider Error: {err_msg}")
        reply = data["choices"][0]["message"]["content"]
    except HTTPException:
        raise
    except Exception as e:
        conn.close()
        raise HTTPException(status_code=500, detail=f"Connection Error: {str(e)}")

    c.execute("UPDATE merchants SET msgs_left = msgs_left - 1 WHERE email=?", (bot[0],))
    c.execute("UPDATE agents SET total_chats = total_chats + 1 WHERE agent_id=?", (agent_id,))
    conn.commit()
    conn.close()
    return {"reply": reply}

@app.post("/api/billing/usdt")
def create_usdt_plan(email: str = Form(...), plan: str = Form(...)):
    plans = {"growth": (49.0, 2000), "scale": (99.0, 6000), "enterprise": (249.0, 25000)}
    if plan not in plans:
        raise HTTPException(status_code=400, detail="Invalid plan")
    price, msgs = plans[plan]
    payload = {
        "price_amount": price,
        "price_currency": "usd",
        "pay_currency": "usdttrc20",
        "ipn_callback_url": IPN_URL,
        "order_id": f"{email.strip().lower()}|{plan}|{msgs}",
        "order_description": f"CloseAI {plan.upper()} Plan ({msgs} AI Replies)"
    }
    r = requests.post("https://nowpayments.io", headers={"x-api-key": NOWPAYMENTS_API_KEY, "Content-Type": "application/json"}, json=payload, timeout=20).json()
    return r

@app.post("/api/webhook/usdt")
async def usdt_ipn_webhook(request: Request):
    data = await request.json()
    if data.get("payment_status") in ["finished", "confirmed"]:
        parts = str(data.get("order_id", "")).split("|")
        if len(parts) == 3:
            email, plan, msgs = parts[0], parts[1], int(parts[2])
            conn = sqlite3.connect(DB_PATH)
            c = conn.cursor()
            c.execute("UPDATE merchants SET plan=?, msgs_left = msgs_left + ? WHERE email=?", (plan.upper(), msgs, email))
            conn.commit()
            conn.close()
    return {"status": "ok"}
