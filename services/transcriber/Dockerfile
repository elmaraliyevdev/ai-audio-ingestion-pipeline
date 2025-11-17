FROM python:3.11-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y \
    ffmpeg \
    git \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements
COPY requirements.txt .

# Install Python dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Copy service code
COPY . .

# Note: shared modules are mounted as volume at runtime (see docker-compose.yml)

# Expose port
EXPOSE 8001

# Run the service
CMD ["python", "main.py"]
