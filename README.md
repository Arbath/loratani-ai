# Loratani AI Service

## Menjalankan
    python3.13 -m venv .venv
    source .venv/bin/activate
    which python        # harus .../loratani-ai/.venv/bin/python
    python --version    # harus 3.13.x
    python -m pip install -r requirements.txt
    cp .env.example .env   # lalu isi nilainya
    python -m uvicorn app.main:app --port 8001

Di Loratani:
    APP__AI__SERVICE_URL=http://localhost:8001/recommendations
    APP__AI__SERVICE_API_KEY=<sama dengan AI_SERVICE_API_KEY>

## Alur
Loratani POST /recommendations -> 202 -> generate di background ->
POST {LORATANI_BASE_URL}/conditions/{id}/recommendations (satu per rekomendasi).

## Pengembangan
- Prompt dasar: app/services/prompt.py
- RAG/konteks lain: buat class sesuai app/domain/context_provider.py,
  daftarkan di context_providers pada app/lib.py
