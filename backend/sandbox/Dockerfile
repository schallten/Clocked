# Simulation sandbox image for Clocked.
# Build: docker build -t clocked-sim:local backend/sandbox
FROM debian:bookworm-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends iverilog python3 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /work

CMD ["sh"]
