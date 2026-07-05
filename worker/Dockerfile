FROM python:3.11-slim

WORKDIR /app

# Install system dependencies needed for compiling psycopg2 and psutil
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# Copy and install dependencies
COPY worker/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

# Copy source code.
# The worker needs access to backend models and session for database sync operations.
# To keep this clean, we copy everything, enabling the worker to import backend.database.models and backend.config.
COPY . .

# Run worker
CMD ["python", "-u", "worker/main.py"]
