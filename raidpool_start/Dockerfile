FROM alpine:3.22
RUN apk add --no-cache python3 py3-aiohttp py3-cryptography ca-certificates
COPY app /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
CMD ["python3", "/app/server.py"]
