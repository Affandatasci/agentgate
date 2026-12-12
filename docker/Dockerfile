# AgentGate image: runs the tests, the case runs, the migrations and the dashboard the same way on any computer.
# Not included on purpose: garak and PyRIT (very large, each has its own environment, see agentgate/README.md).
FROM python:3.13-slim
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
COPY agentgate/requirements.txt agentgate/requirements.txt
RUN pip install -r agentgate/requirements.txt
COPY . .
WORKDIR /app/agentgate
CMD ["python", "-m", "pytest", "-q"]
