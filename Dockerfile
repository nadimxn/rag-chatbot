FROM python:3.12-slim

# Run as an ordinary user (user id 1000, which Hugging Face Spaces also uses).
RUN useradd -m -u 1000 user
WORKDIR /home/user/app
ENV PIP_NO_CACHE_DIR=1

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .
RUN chown -R user .
USER user
ENV PUBLIC_DEMO=1 HOST=0.0.0.0 PORT=7860 HF_HOME=/home/user/.cache/huggingface

# Download the embedding model while building, so the first visitor does not wait for it.
RUN python -c "from rag import store; store._model()"

EXPOSE 7860
CMD ["python", "serve.py"]
