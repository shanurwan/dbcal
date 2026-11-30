FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends nodejs && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir databento==0.91.0 pandas exchange_calendars pandas_market_calendars pytest
WORKDIR /w
