FROM python:3.12-slim
RUN pip install --no-cache-dir databento==0.91.0 pandas exchange_calendars pandas_market_calendars pytest
WORKDIR /w
