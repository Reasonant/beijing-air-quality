FROM python:3.11-slim
WORKDIR /app
COPY stations.zip ./
COPY *.py ./
ENV PYTHONUNBUFFERED=1
CMD ["python", "load.py"]
