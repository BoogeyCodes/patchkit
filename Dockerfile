# The patchkit review console.
FROM python:3.12-slim

WORKDIR /app
ENV PYTHONUNBUFFERED=1

COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir ".[web]"

# The SQLite library lives on a volume so saved patches survive restarts.
VOLUME ["/data"]
EXPOSE 8000

CMD ["patchkit", "serve", "--host", "0.0.0.0", "--port", "8000", "--db", "/data/patchkit.db"]
