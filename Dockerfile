FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8420

WORKDIR /app

COPY factory ./factory
COPY web ./web
COPY generated_tasks ./generated_tasks
COPY validation_artifacts ./validation_artifacts
COPY docs ./docs
COPY main.py pyproject.toml README.md ./

EXPOSE 8420

CMD ["python", "main.py"]
