
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
       build-essential \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt requirements-lock.txt ./

RUN python -m pip install --no-cache-dir --upgrade pip \
    && python -m pip install \
       --no-cache-dir \
       --timeout=120 \
       --retries=20 \
       -c requirements-lock.txt \
       -r requirements.txt

COPY . .

RUN mkdir -p storage/uploads

EXPOSE 8000

CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
