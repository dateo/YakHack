FROM python:3.9-slim

WORKDIR /app

COPY requirements.txt* ./

RUN pip install --upgrade pip && \
    if [ -f requirements.txt ]; then \
        echo "Installing from requirements.txt:" && \
        cat requirements.txt && \
        pip install --no-cache-dir -r requirements.txt; \
    else \
        echo "No requirements.txt found"; \
    fi

COPY . .

EXPOSE 8000

ENV PYTHONUNBUFFERED=1

CMD ["python3", "api_server.py"]