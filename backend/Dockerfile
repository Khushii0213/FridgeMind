# syntax=docker/dockerfile:1
FROM python:3.12-slim-bookworm
ARG INSTALL_VISION=1
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng libgl1 libglib2.0-0 && rm -rf /var/lib/apt/lists/*
WORKDIR /project/backend
COPY backend/requirements*.txt ./
RUN --mount=type=bind,target=/build-context \
    if [ "$INSTALL_VISION" = '1' ]; then \
      for required in yolo11n.pt yolo11n-seg.pt fridgemind-containers.pt; do \
        test -s "/build-context/models/$required" || { \
          echo "Missing models/$required. Use the full FridgeMind bundle or restore the checkpoint before building." >&2; \
          exit 1; \
        }; \
      done; \
    fi
RUN pip install -r requirements.txt && if [ "$INSTALL_VISION" = '1' ]; then \
      pip install --index-url https://download.pytorch.org/whl/cpu torch==2.14.1 torchvision==0.29.1 && \
      pip install -r requirements-vision.txt && \
      python -c 'import torch, torchvision; from ultralytics import YOLO; assert torch.version.cuda is None'; \
    fi
RUN --mount=type=bind,target=/build-context \
    if [ "$INSTALL_VISION" = '1' ]; then \
      mkdir -p /project/models; \
      cp /build-context/models/*.pt /project/models/; \
    fi
COPY backend/ .
EXPOSE 8000
CMD ["sh", "-c", "alembic upgrade head && python -m app.seed && exec uvicorn app.main:app --host 0.0.0.0 --port 8000"]
