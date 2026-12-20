# Python 3.8 on purpose: every pin in requirements*.txt is tuned for it.
FROM python:3.8-slim-bookworm AS build
RUN apt-get update && apt-get install -y --no-install-recommends gcc libc6-dev \
    && rm -rf /var/lib/apt/lists/* && pip install "pip<25.1"
COPY requirements.txt requirements-nfc.txt ./
# Headless OpenCV: the image has no libGL (requirements-cv.txt asks for opencv-python).
RUN pip wheel --wheel-dir /wheels -r requirements.txt -r requirements-nfc.txt \
    opencv-python-headless==4.10.0.84

FROM python:3.8-slim-bookworm AS base
RUN apt-get update && apt-get install -y --no-install-recommends tzdata \
    && rm -rf /var/lib/apt/lists/* && pip install "pip<25.1"
# Bind-mount the wheels: a COPY layer would keep them in the image.
RUN --mount=type=bind,from=build,source=/wheels,target=/wheels \
    pip install --no-cache-dir --no-index --find-links=/wheels /wheels/*.whl
WORKDIR /app
COPY . .

FROM base AS test
COPY requirements-dev.txt ./
RUN pip install -r requirements-dev.txt
RUN python -m pytest -q

FROM base AS final
ARG APP_VERSION=dev
ENV APP_VERSION=$APP_VERSION TZ=Asia/Jakarta PYTHONUNBUFFERED=1 HOME=/tmp
RUN useradd --uid 1000 --no-create-home tpt
USER tpt
HEALTHCHECK --interval=30s --timeout=5s --start-period=40s --retries=3 \
    CMD ["python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:5000/healthz', timeout=4)"]
# One worker: SQLite and the reader threads must live in one process.
CMD ["gunicorn", "--workers", "1", "--threads", "8", "--timeout", "60", "--bind", "127.0.0.1:5000", "app:app"]
