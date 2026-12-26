FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN adduser --disabled-password --gecos "" --no-create-home appuser

WORKDIR /app

COPY pdp/requirements.txt /app/pdp/requirements.txt
RUN pip install --no-cache-dir -r /app/pdp/requirements.txt

COPY pdp/__init__.py /app/pdp/__init__.py
COPY pdp/app /app/pdp/app

RUN mkdir -p /app/data && chown appuser:appuser /app/data

USER appuser

EXPOSE 8000

CMD ["uvicorn", "pdp.app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
