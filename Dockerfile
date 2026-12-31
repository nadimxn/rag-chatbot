FROM python:3.12-slim

# Spaces runs the container as user 1000.
RUN useradd -m -u 1000 user
WORKDIR /home/user/app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY --chown=user . .
RUN chown user .
USER user
ENV PUBLIC_DEMO=1 HF_HOME=/home/user/.cache/huggingface

# Download the embedding model while building, so the first visitor does not wait for it.
RUN python -c "from rag import store; store._model()"

EXPOSE 7860
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "7860"]
