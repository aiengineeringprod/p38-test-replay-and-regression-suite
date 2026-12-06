# Build context is the project root so the checked-in fixtures (scenarios and cassettes) ship with the image.
FROM python:3.11-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 P38_FIXTURES_DIR=/app/fixtures
WORKDIR /app/backend
COPY backend/pyproject.toml ./pyproject.toml
COPY backend/app ./app
COPY fixtures /app/fixtures
COPY eval /app/eval
RUN pip install --no-cache-dir .

FROM base AS test
COPY backend/tests ./tests
RUN pip install --no-cache-dir '.[test]'
CMD ["python", "-m", "pytest", "-q"]

FROM base AS runtime
RUN useradd --create-home service
USER service
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--no-access-log"]
