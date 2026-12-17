FROM python:3.11-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

# System deps for scientific wheels/builds where needed
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt ./
RUN pip install --upgrade pip && pip install -r requirements.txt

# Fail the build (not the first forecast) if Prophet cannot initialize in this
# image. prophet 1.1.5 ships a prebuilt Stan model with a trimmed cmdstan, so
# this requires the pinned cmdstanpy (see requirements.txt comments).
RUN python -c "from prophet import Prophet; Prophet(); print('prophet stan backend OK')"

COPY alembic.ini ./
COPY alembic ./alembic
COPY app ./app
COPY scripts ./scripts

EXPOSE 8000

# Migrations are run separately/explicitly (see docker-compose command/docs)
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
