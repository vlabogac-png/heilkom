FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PYTHONPATH=/app/src

WORKDIR /app

COPY pyproject.toml README.md /app/
COPY docs /app/docs
COPY src /app/src

RUN pip install --no-cache-dir ".[postgres]"
RUN groupadd --system --gid 10001 heilkom \
    && useradd --system --uid 10001 --gid 10001 --home-dir /app --create-home heilkom \
    && mkdir -p /data \
    && chown -R 10001:10001 /app /data

USER 10001:10001

CMD ["python", "-m", "heilkom.server"]
