FROM python:3.13-slim

WORKDIR /srv/backend
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
# /data must be a mounted volume. It is not created here on purpose: without
# the volume the app fails to start instead of quietly losing every chat.
ENV DATABASE_URL=sqlite:////data/ndr.db

COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/app app

# One process only: the write ledger locks inside a single worker.
# No access log: chat links are private and would appear in it.
CMD ["sh", "-c", "exec python -m uvicorn --factory app.main:create_app --host 0.0.0.0 --port ${PORT:-8000} --no-access-log"]
