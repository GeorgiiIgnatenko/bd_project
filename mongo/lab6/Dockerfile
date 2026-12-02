FROM python:3.13-slim
RUN pip install --no-cache-dir pymongo==4.13.2
WORKDIR /app
ENTRYPOINT ["python", "-u", "client.py"]
