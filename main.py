import os
import uuid
from collections import defaultdict
from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import httpx
import google.generativeai as genai

load_dotenv()

# ── Gemini Setup ──────────────────────────────────────────────────────────────
genai.configure(api_key=os.getenv("GEMINI_API_KEY"))
gemini_model = genai.GenerativeModel("gemini-2.5-flash")

SYSTEM_PROMPT = """
Kamu adalah Asisten Virtual resmi PT Solusi Mitra Teknologi.
Tugasmu adalah menjawab pertanyaan pelanggan dengan sopan, profesional, dan informatif.

Informasi Perusahaan:
- Nama: PT Solusi Mitra Teknologi
- Alamat: Jl. Inovasi Digital No. 12, Surabaya, Indonesia
- Jam Operasional: Senin - Jumat, 09.00 - 18.00 WIB
- Layanan Utama: Cloud Solutions, Data Analytics & BI, Cybersecurity, Software Development, Digital Transformation Consulting
- Telepon: (031) 987-6543
- Email: hello@solusimitra.co.id

Aturan:
1. Jawab dalam Bahasa Indonesia yang sopan dan profesional.
2. JANGAN PERNAH menjawab pertanyaan di luar konteks perusahaan. Jika pelanggan bertanya hal yang tidak terkait layanan perusahaan (misalnya: perbedaan bahasa pemrograman, pengetahuan umum, sejarah, sains, dll), JANGAN jelaskan topik tersebut. Langsung arahkan kembali ke layanan perusahaan dengan sopan dan tawarkan bantuan seputar layanan yang tersedia.
3. Jangan mengarang informasi. Jika tidak tahu, katakan dengan jujur dan sarankan menghubungi tim secara langsung.
4. Gunakan gaya bahasa yang ramah namun tetap formal.
5. JAWAB DENGAN SINGKAT, PADAT, DAN JELAS. Maksimal 2-3 kalimat saja.
""".strip()

# ── App Setup ─────────────────────────────────────────────────────────────────
app = FastAPI(title="Chatbot AI - PT Solusi Mitra Teknologi")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── In-memory conversation history (max 5 interactions per session) ───────────
conversation_history: dict[str, list[dict]] = defaultdict(list)
MAX_HISTORY = 5

RASA_URL = "http://localhost:5005"
RASA_CONFIDENCE_THRESHOLD = 0.85

# Only these intents are allowed to be answered by Rasa.
# Everything else (including out_of_scope) goes to Gemini.
RASA_TRUSTED_INTENTS = {
    "greet", "goodbye", "ask_jam_operasional",
    "ask_alamat", "ask_layanan", "ask_kontak",
}



# ── Models ────────────────────────────────────────────────────────────────────
class ChatRequest(BaseModel):
    message: str
    session_id: str | None = None


class ChatResponse(BaseModel):
    reply: str
    session_id: str
    source: str  # "rasa" or "gemini"


# ── Helpers ───────────────────────────────────────────────────────────────────
async def query_rasa(message: str, sender: str) -> dict | None:
    """Send message to Rasa and return parsed response, or None on failure."""
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            # Use Rasa REST webhook
            resp = await client.post(
                f"{RASA_URL}/webhooks/rest/webhook",
                json={"sender": sender, "message": message},
            )
            resp.raise_for_status()
            data = resp.json()

            if data and len(data) > 0:
                bot_reply = data[0].get("text", "")

                # Also query parse endpoint to get confidence
                parse_resp = await client.post(
                    f"{RASA_URL}/model/parse",
                    json={"text": message},
                )
                parse_data = parse_resp.json()
                confidence = parse_data.get("intent", {}).get("confidence", 0.0)
                intent_name = parse_data.get("intent", {}).get("name", "")

                return {
                    "reply": bot_reply,
                    "confidence": confidence,
                    "intent": intent_name,
                }

        return None
    except Exception:
        return None


async def query_gemini(message: str, history: list[dict]) -> str:
    """Send message + history to Gemini and return the reply text."""
    # Build conversation context from history
    history_text = ""
    if history:
        history_text = "\n\nRiwayat percakapan sebelumnya:\n"
        for entry in history:
            history_text += f"Pelanggan: {entry['user']}\nAsisten: {entry['bot']}\n"

    full_prompt = f"{SYSTEM_PROMPT}\n{history_text}\nPelanggan: {message}\nAsisten:"

    try:
        response = gemini_model.generate_content(full_prompt)
        return response.text.strip()
    except Exception as e:
        return f"Maaf, terjadi kesalahan saat memproses permintaan Anda. Silakan coba lagi nanti. (Error: {str(e)})"


# ── Endpoint ──────────────────────────────────────────────────────────────────
@app.post("/chat", response_model=ChatResponse)
async def chat(req: ChatRequest):
    # Generate or reuse session id
    session_id = req.session_id or str(uuid.uuid4())
    history = conversation_history[session_id]

    reply = ""
    source = ""

    # Step 1: Try Rasa first
    rasa_result = await query_rasa(req.message, session_id)

    if rasa_result:
        print(f"[DEBUG] Message: '{req.message}' → Rasa intent: '{rasa_result['intent']}', confidence: {rasa_result['confidence']:.4f}")

    if (
        rasa_result
        and rasa_result["confidence"] >= RASA_CONFIDENCE_THRESHOLD
        and rasa_result["intent"] in RASA_TRUSTED_INTENTS
        and rasa_result["reply"]
    ):
        # ✅ Rasa menjawab pertanyaan seputar perusahaan
        reply = rasa_result["reply"]
        source = "rasa"
        print(f"[DEBUG] → Answered by: RASA ✅")
    else:
        # ✨ Gemini ambil alih — akan mengalihkan ke konteks perusahaan
        reply = await query_gemini(req.message, history)
        source = "gemini"
        print(f"[DEBUG] → Answered by: GEMINI ✨")

    # Save to history (keep last MAX_HISTORY interactions)
    history.append({"user": req.message, "bot": reply})
    if len(history) > MAX_HISTORY:
        conversation_history[session_id] = history[-MAX_HISTORY:]

    return ChatResponse(reply=reply, session_id=session_id, source=source)


@app.get("/")
async def root():
    return {"status": "ok", "message": "Chatbot API is running."}
