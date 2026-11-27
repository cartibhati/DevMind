FROM python:3.10-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DEVMIND_MODE=demo \
    PYTHONIOENCODING=utf-8

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY data/demo_corpus ./data/demo_corpus
COPY scripts ./scripts
COPY backend ./backend
COPY frontend ./frontend
COPY evals ./evals
COPY redteam ./redteam

RUN python scripts/build_demo_index.py --force

EXPOSE 7860

CMD ["uvicorn", "backend.app:app", "--host", "0.0.0.0", "--port", "7860"]

