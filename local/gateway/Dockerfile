FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt app.py /app/
RUN pip install --no-cache-dir -r /app/requirements.txt

# El código de las Lambdas se monta al arrancar (LAMBDAS_DIR).
ENV PYTHONUNBUFFERED=1
EXPOSE 8080

CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8080"]
