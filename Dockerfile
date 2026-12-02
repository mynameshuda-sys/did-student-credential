# Public demo image: a private Hardhat chain + the Flask app (waitress) in one container.
# The chain listens on 127.0.0.1 inside the container only; the web app listens on $PORT.
# Built and run by Render (render.yaml); see docs/deploy.md.
FROM node:22-bookworm-slim

RUN apt-get update \
 && apt-get install -y --no-install-recommends python3 python3-venv \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Node dependencies (Hardhat, OpenZeppelin, ethers)
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund

# Python dependencies
COPY backend/requirements.txt backend/requirements.txt
RUN python3 -m venv /opt/venv && /opt/venv/bin/pip install --no-cache-dir -r backend/requirements.txt
ENV PATH="/opt/venv/bin:$PATH"

# App source, then compile the contract once at build time
COPY . .
RUN npx hardhat compile

ENV PUBLIC_DEMO=1 PORT=10000 HOST=0.0.0.0 PYTHONUNBUFFERED=1
EXPOSE 10000
CMD ["python", "scripts/serve_public.py"]
