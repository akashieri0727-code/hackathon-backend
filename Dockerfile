FROM --platform=linux/amd64 python:3.13-slim

WORKDIR /src

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY api ./api

# Cloud Run は PORT 環境変数（既定8080）で待ち受ける
CMD ["sh", "-c", "fastapi run api/main.py --host 0.0.0.0 --port ${PORT:-8080}"]
