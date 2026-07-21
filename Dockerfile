FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends bubblewrap ca-certificates curl docker-cli git kubectl procps \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 glassagent

COPY --chown=glassagent:glassagent pyproject.toml ./
COPY --chown=glassagent:glassagent app ./app
RUN pip install --no-cache-dir ".[voice]"

EXPOSE 8080

USER 10001

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080"]
