FROM python:3.11-slim

WORKDIR /app

COPY pyproject.toml ./
COPY app ./app
COPY alembic.ini ./
COPY migrations ./migrations
COPY start.sh ./

RUN pip install --no-cache-dir . \
    && chmod +x start.sh \
    && useradd --create-home --shell /bin/bash remit \
    && chown -R remit:remit /app

USER remit

EXPOSE 8000
CMD ["bash", "start.sh"]
