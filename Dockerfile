FROM python:3.11-slim

# Without this, logs stay in a buffer and `docker logs` looks empty.
ENV PYTHONUNBUFFERED=1

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY src/scraper.py src/recap.py src/status.py ./
COPY src/sbai/__init__.py src/sbai/nbt.py sbai/

CMD ["python", "scraper.py"]
