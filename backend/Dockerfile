FROM ros:humble

RUN apt-get update && apt-get install -y \
    curl \
    ros-humble-ur \
    ros-humble-realsense2-camera \
    ros-humble-realsense2-description \
    && rm -rf /var/lib/apt/lists/*

RUN curl -LsSf https://astral.sh/uv/install.sh | sh
ENV PATH="/root/.local/bin:$PATH"

WORKDIR /app

COPY pyproject.toml uv.lock ./
# Needed by [tool.uv.sources] local dependency: rws-py
COPY BETR-XP-LLM/rws_py ./BETR-XP-LLM/rws_py
RUN uv sync --frozen

COPY src/ ./src/
COPY scripts/ ./scripts/
RUN sed -i 's/\r$//' scripts/*.sh && chmod +x scripts/*.sh

# Create flows directory for flow persistence
RUN mkdir -p /app/flows

# Pre-create Ultralytics settings to avoid runtime delay
RUN mkdir -p /root/.config/Ultralytics /app/weights && \
    printf "settings_version: 0.0.6\ndatasets_dir: /root/datasets\nweights_dir: /app/weights\nruns_dir: /root/runs\nuuid: none\nsync: false\napi_key: ''\n" > /root/.config/Ultralytics/settings.yaml

# Expose FastAPI port
EXPOSE 8000

CMD ["bash", "scripts/start_backend.sh"]