FROM nvidia/cuda:12.6.1-runtime-ubuntu22.04

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update && apt-get install -y --no-install-recommends \
    python3.11 python3.11-distutils python3-pip \
    python3.11-dev build-essential pkg-config \
 && ln -sf /usr/bin/python3.11 /usr/bin/python3 \
 && python3 -m pip install --upgrade pip setuptools wheel \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
EXPOSE 8000
ENV PYTHONUNBUFFERED=1
CMD ["python3", "api_server.py"]
