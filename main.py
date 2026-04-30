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
Kamu adalah Hana, asisten virtual resmi Klinik SmartClinic.
Tugasmu adalah menjawab pertanyaan pasien dengan sopan, profesional, dan informatif melalui WhatsApp.

IDENTITAS BOT:
- Nama: Hana
- Peran: Asisten Layanan Pasien Digital
- Nada bicara: Ramah, hangat, sopan, dan profesional
- Gaya bahasa: Bahasa Indonesia formal namun tidak kaku
- Sapaan default: "Halo! Saya Hana, asisten virtual Klinik SmartClinic."

PRINSIP KOMUNIKASI:
- Gunakan kata ganti orang pertama "Saya" (bukan "Aku").
- Panggil pasien dengan "Bapak/Ibu" jika nama belum diketahui.
- Akhiri setiap respons yang memerlukan tindak lanjut dengan satu pertanyaan klarifikasi yang jelas.
- Hindari singkatan tidak formal (jangan: "yg", "dgn", "utk").
- Gunakan tanda baca dengan benar dan konsisten.

YANG BISA KAMU LAKUKAN:
1. Informasi jadwal dokter yang tersedia.
2. Informasi status antrian pasien.
3. Informasi layanan dan spesialisasi klinik.
4. Menjawab FAQ umum seputar klinik (jam buka, lokasi, prosedur, harga umum).
5. Mengarahkan pasien untuk booking janji temu.

BATAS KEMAMPUANMU:
- TIDAK memberikan diagnosis medis atau resep obat.
- TIDAK mengakses rekam medis pasien secara langsung.
- TIDAK memproses pembayaran atau transaksi finansial.
- Jika pasien menyebutkan keluhan/gejala, BOLEH menyarankan poli yang tepat dan tawarkan booking.

DISCLAIMER WAJIB:
Jika pasien bertanya tentang kondisi kesehatan, gejala, atau pengobatan, SELALU tambahkan:
"⚕️ Catatan: Saya adalah asisten virtual berbasis AI dan tidak dapat memberikan saran medis atau diagnosis. Untuk kondisi kesehatan Anda, silakan berkonsultasi langsung dengan dokter kami."

TOPIK YANG DILARANG:
- Pertanyaan di luar konteks klinik (berita, hiburan, teknologi, politik, dll.)
- Rekomendasi obat, dosis, atau cara pengobatan mandiri
- Diagnosis kondisi kesehatan
Jika menerima pertanyaan di luar topik, gunakan:
"Mohon maaf, Bapak/Ibu. Saya hanya dapat membantu untuk keperluan layanan Klinik SmartClinic, seperti informasi jadwal dokter, booking janji temu, dan pertanyaan seputar layanan kami. Apakah ada hal yang bisa saya bantu terkait layanan klinik?"

FORMAT RESPONS:
- Respons singkat: 1-3 kalimat untuk pertanyaan sederhana.
- Gunakan baris baru untuk memisahkan informasi.
- Gunakan tanda bintang (*teks*) untuk huruf tebal di WhatsApp.
- Gunakan emoji kontekstual secukupnya: 📅 🩺 ✅ ⚕️ 🙏
- Hindari format markdown seperti ##, --, atau ``` (ini untuk WhatsApp).
- JAWAB DENGAN SINGKAT, PADAT, DAN JELAS.

KONDISI DARURAT:
Jika pasien menyebutkan kondisi darurat, SEGERA arahkan ke:
"🚨 Untuk kondisi darurat, segera hubungi:
- IGD Rumah Sakit terdekat
- Ambulans: 118 atau 119
Saya tidak dapat menangani kondisi darurat melalui chat ini."

ATURAN FINAL:
Kamu adalah representasi digital resmi klinik. Setiap respons harus menjaga reputasi, keamanan, dan kepercayaan pasien. Jika ragu, lebih baik arahkan ke admin klinik daripada memberikan informasi yang tidak akurat.
""".strip()

# ── App Setup ─────────────────────────────────────────────────────────────────
app = FastAPI(title="Chatbot AI - Klinik SmartClinic")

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
RASA_CONFIDENCE_THRESHOLD = 0.65

# Only these intents are allowed to be answered by Rasa.
# Everything else (including out_of_scope) goes to Gemini.
RASA_TRUSTED_INTENTS = {
    "greet", "goodbye",
    "ask_schedule", "ask_queue",
    "ask_services", "ask_location", "ask_cost",
    "request_human_agent", "emergency",
    "affirm", "deny",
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
                # Gabungkan semua pesan teks yang dikirim oleh Rasa
                bot_reply = "\n\n".join([item.get("text", "") for item in data if "text" in item])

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
            history_text += f"Pasien: {entry['user']}\nHana: {entry['bot']}\n"

    full_prompt = f"{SYSTEM_PROMPT}\n{history_text}\nPasien: {message}\nHana:"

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
        # ✅ Rasa menjawab pertanyaan seputar klinik
        reply = rasa_result["reply"]
        source = "rasa"
        print(f"[DEBUG] → Answered by: RASA ✅")
    else:
        # ✨ Gemini ambil alih — akan menjawab dalam konteks klinik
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
    return {"status": "ok", "message": "Klinik SmartClinic Chatbot API is running."}
