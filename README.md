# AR Payment Matching & Follow-up Agent

Local-only MVP for deterministic Accounts Receivable (AR) payment matching, variance detection, human-in-the-loop approval, and overdue follow-up drafting.

## Stack
- **Backend**: Python FastAPI + SQLite (`backend/`)
- **Frontend**: React + Vite + Tailwind + Recharts (`frontend/`)

## 3-Step Run Instructions

1. **Start the Backend (port 8000)**
   ```bash
   cd backend
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   uvicorn main:app --reload --port 8000
   ```

2. **Start the Frontend (port 5173)**
   ```bash
   cd frontend
   npm install
   npm run dev
   ```

3. **Open the App**
   Visit [http://localhost:5173](http://localhost:5173). Click **Match All** on the Payment Matching tab to run the deterministic matcher against the seeded demo data.

# AR-Payment-Matching-Follow-up-Agent
