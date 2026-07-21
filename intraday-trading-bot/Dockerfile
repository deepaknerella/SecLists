FROM python:3.11-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .

ENV PYTHONUNBUFFERED=1
ENV SYMBOL=RELIANCE.NS
ENV INTERVAL=5m
ENV PERIOD=5d
ENV POLL_SECONDS=60

EXPOSE 5000

CMD python webapp/app.py --symbol "$SYMBOL" --interval "$INTERVAL" --period "$PERIOD" \
    --poll-seconds "$POLL_SECONDS" --host 0.0.0.0 --port 5000
