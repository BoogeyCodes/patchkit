# The patchkit web diff viewer.
FROM python:3.12-slim

WORKDIR /app
ENV PYTHONUNBUFFERED=1

COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir ".[web]"

EXPOSE 8000

CMD ["patchkit", "serve", "--host", "0.0.0.0", "--port", "8000"]
