FROM python:3.11-slim

WORKDIR /app

RUN pip install uv --no-cache-dir

# Copy everything needed for install
COPY pyproject.toml .
COPY src/ ./src/

# Install dependencies
RUN uv pip install --system -e "." --no-cache

# Copy default config, templates, static assets; ensure logs dir exists
COPY config/ ./config/
RUN mkdir -p /app/logs

# Run as non-root user — important since bash tool can execute shell commands
ARG APP_UID=1000
ARG APP_GID=1000
RUN groupadd -g ${APP_GID} nuntius && useradd -m -u ${APP_UID} -g ${APP_GID} nuntius && chown -R nuntius:nuntius /app
USER nuntius

ENV NUNTIUS_MODE=mcp

CMD ["python", "-m", "src"]
