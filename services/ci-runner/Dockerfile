FROM gcr.io/google.com/cloudsdktool/cloud-sdk:slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends python3 python3-pip git curl jq ca-certificates \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

RUN pip3 install --no-cache-dir --break-system-packages pytest pyyaml "google-adk>=1.0.0"

# Bake Antigravity CLI (`agy`) for live trusted-base headless PR review (`agy -p`)
RUN curl -fsSL https://antigravity.google/cli/install.sh | bash \
    && ln -sf /root/.local/bin/agy /usr/local/bin/agy || true

ENV PATH="/root/.local/bin:${PATH}"
