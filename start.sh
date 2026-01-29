#!/bin/bash

echo "🚀 Starting Sentiment Project (Conda)..."

PROJECT_ROOT=$(cd "$(dirname "$0")" && pwd)
CONDA_ENV="Sentiment"

# ---------- 启动后端 ----------
echo "🔧 Starting backend (FastAPI)..."

source ~/miniconda3/etc/profile.d/conda.sh
conda activate $CONDA_ENV

cd "$PROJECT_ROOT"

nohup python -m uvicorn main:app \
  --host 0.0.0.0 \
  --port 8000 \
  > backend.log 2>&1 &

# ---------- 启动前端 ----------
echo "🎨 Starting frontend (Vite)..."

cd "$PROJECT_ROOT/frontend"

nohup npm run dev \
  > frontend.log 2>&1 &

echo "✅ All services started!"
echo "🌐 Frontend: http://<server-ip>:5173"
echo "🔗 Backend:  http://<server-ip>:8000"
