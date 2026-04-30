# SMT Chatbot API (Backend)

Welcome to the backend repository of the **PT Solusi Mitra Teknologi (SMT) Chatbot** application. This project provides a robust, fast, and intelligent API for handling customer support interactions using a hybrid approach: **Rasa NLU** for intent recognition and **Google Gemini** as an AI fallback.

## 🌟 Key Features

- **Hybrid AI System**: Uses **Rasa NLU** to detect common FAQs quickly and cleanly, falling back to **Google's Gemini 2.5 Flash** LLM when questions fall outside pre-defined scopes.
- **FastAPI Framework**: Built on FastAPI for high-performance async processing and auto-generated Swagger documentation.
- **Context-Aware Sessions**: Maintains conversational context (up to 5 recent interactions) per session so the LLM remembers previous queries.
- **Secure Configuration**: Uses environment variables to securely store sensitive keys like `GEMINI_API_KEY`.

## 🛠️ Technology Stack

- **Python 3** (Tested on Python 3.10)
- **FastAPI** & **Uvicorn**
- **Rasa NLU**
- **Google Generative AI (Gemini)**
- **Pydantic** & **HTTPX**

## 🚀 Getting Started

Follow these steps to set up the backend on your local machine.

### 1. Prerequisites
- Python 3.9 أو 3.10 installed on your system.
- Basic understanding of Python virtual environments.

### 2. Installation Setup

Clone the repository and install dependencies:

```bash
# Clone the repository (if you haven't already)
# git clone <your-backend-repo-url>
cd backend-chat

# Create a virtual environment (recommended)
python -m venv venv

# Activate the virtual environment
# On Windows:
venv\Scripts\activate
# On MacOS/Linux:
# source venv/bin/activate

# Install the dependencies
pip install -r requirements.txt
```

### 3. Environment Variables Setting

You need an API key from Google for the Gemini integration:
1. Copy the provided `.env.example` file to create your own `.env` file:
   ```bash
   cp .env.example .env
   ```
2. Open `.env` and replace `your_gemini_api_key_here` with your actual Google Gemini API Key. (This file is `gitignored` and will not be pushed to GitHub).

### 4. Running the Servers

Since the architecture uses Rasa internally, you need to run **two** processes in two separate terminals.

#### Terminal 1: Start Rasa Server
```bash
# Make sure your virtual environment is activated
cd backend-chat
rasa run --enable-api
```

#### Terminal 2: Start FastAPI Server
```bash
# Make sure your virtual environment is activated
cd backend-chat
uvicorn main:app --reload --port 8000
```

The FastAPI backend will now be running on `http://localhost:8000`.
You can view the interactive API documentation at `http://localhost:8000/docs`.

## 📁 Project Structure

```text
backend-chat/
├── main.py              # Main FastAPI application and logic
├── requirements.txt     # Python package dependencies
├── .env.example         # Template for environment variables
├── .gitignore           # Ignored files and folders for Git
└── rasa/                # Rasa NLU configuration and training data
    ├── data/
    │   ├── nlu.yml      # Intent and entity training data
    │   └── rules.yml    # Rasa rules
    ├── domain.yml       # Rasa domain definition
    └── config.yml       # Rasa model configuration
```

## 📬 Contact / Contribution
Developed for PT Solusi Mitra Teknologi. For internal use or technical inquiries, please refer to the project maintainers.
