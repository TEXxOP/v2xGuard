FROM python:3.11-slim-bookworm

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt \
    && sumo --version \
    && python -c "import traci, sumolib"

COPY sumo ./sumo
RUN useradd --system --uid 10001 --no-create-home appuser
USER 10001

CMD ["python", "-u", "sumo/server.py"]
