FROM python:3.11-slim

WORKDIR /app

COPY pyproject.toml ./
RUN pip install --no-cache-dir .

COPY main.py ./
COPY app/ ./app/

EXPOSE 8001

CMD ["python", "main.py"]
