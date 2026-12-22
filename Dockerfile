FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

WORKDIR /main

# Install the CPU build of torch first, otherwise pip pulls in gigabytes of CUDA
RUN pip install --no-cache-dir \
    --index-url https://download.pytorch.org/whl/cpu \
    torch==2.11.0 torchvision==0.26.0

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY main.py server.py env_secrets.py ./
COPY app/ ./app/

EXPOSE 8000

CMD ["python", "server.py"]
