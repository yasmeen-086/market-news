FROM python:3.13-slim
WORKDIR /app
COPY analysis.py ingest.py server.py chat.py ./
COPY feed/ ./feed/
USER 65534:65534
CMD ["python", "-B", "server.py"]
