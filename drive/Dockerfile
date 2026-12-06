FROM python:3.11-slim-bookworm

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends libx11-6 libxext6 libxrender1 libgl1 libatomic1 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt \
    && ldd /usr/local/lib/python3.11/site-packages/sumo/bin/sumo \
    && sumo --version \
    && python -c "import traci, sumolib"

COPY sumo ./sumo
RUN useradd --system --uid 10001 --no-create-home appuser
USER 10001

CMD ["python", "-u", "sumo/server.py"]
