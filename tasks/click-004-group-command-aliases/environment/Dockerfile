FROM python:3.12.8-slim-bookworm

RUN apt-get update \
    && apt-get install -y --no-install-recommends git less \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir flit-core==3.12.0 pytest==8.4.1

WORKDIR /app

RUN git clone https://github.com/pallets/click.git /app \
    && git checkout --force cf19179e8e2fd54c601378cec9e0d21bb12b6fb1

RUN pip install --no-cache-dir --no-build-isolation -e .
