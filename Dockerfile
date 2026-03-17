FROM python:3.11-slim

# Set working directory
WORKDIR /app

# Install dependencies first (cached layer)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy the rest of the project
COPY . .

# Railway injects PORT at runtime — default to 8080 for local testing
ENV PORT=8080

EXPOSE 8080

# Use gunicorn for production (more stable than Flask dev server)
CMD gunicorn --bind 0.0.0.0:$PORT --workers 2 --timeout 120 web.app:app
