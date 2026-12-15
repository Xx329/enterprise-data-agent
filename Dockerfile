FROM node:24-bookworm-slim AS ui
WORKDIR /ui
COPY web/package*.json ./
RUN npm ci --ignore-scripts --no-audit --no-fund
COPY web/ .
RUN npm run build

FROM python:3.11-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
COPY pyproject.toml README.md LICENSE ./
COPY src/ src/
COPY data/zh/ data/zh/
COPY scripts/ scripts/
COPY evals/ evals/
COPY --from=ui /ui/dist/ web/dist/
RUN pip install --no-cache-dir -e . && python -m ops_agents.zh_data && python -m ops_agents.fixtures && useradd -m analyst && chown -R analyst data
USER analyst
CMD ["python","-m","uvicorn","ops_agents.api:app","--host","0.0.0.0","--port","8765","--no-access-log"]
