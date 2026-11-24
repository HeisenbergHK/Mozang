FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN useradd -m hamzang && mkdir /data && chown hamzang /data
USER hamzang
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8080"]
