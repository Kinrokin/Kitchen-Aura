# Dockerfile
# Our Recipe for Building the Production Food Container 📦

# --- Stage 1: Prep Station (Build Dependencies) ---
# PIVOT: Use the full Python image to ensure C-extension compatibility
FROM python:3.11 AS builder
# Install a specific recent version of Poetry known to have 'export'
RUN pip install "poetry==2.2.1" "poetry-plugin-export==1.9.0"
WORKDIR /app
COPY poetry.lock pyproject.toml ./
# Export only production ingredients to a simple list
RUN poetry export -f requirements.txt --output requirements.txt --without dev

# --- Stage 2: Main Kitchen (Final Runtime) ---
# PIVOT: Use the full Python image for the final runtime environment
FROM python:3.11
WORKDIR /app

# Add the prepared ingredient list
COPY --from=builder /app/requirements.txt .
# Install the ingredients (no complex apt-get gymnastics needed)
RUN pip install --no-cache-dir -r requirements.txt

# Set up a dedicated kitchen helper (non-root user) for safety
RUN useradd -m --uid 1001 appuser

# Copy our cookbook and tools, giving ownership to the helper
COPY --chown=appuser:appuser backend/ backend/
COPY --chown=appuser:appuser alembic/ alembic/

# Shared recipes
COPY --chown=appuser:appuser kitchen_schemas/ kitchen_schemas/
COPY --chown=appuser:appuser alembic.ini .
COPY --chown=appuser:appuser gunicorn_conf.py .

# Switch to our kitchen helper user
USER appuser

# The service window is on port 8000
EXPOSE 8000 

# The command to start the service when the container runs
# Use Gunicorn (the kitchen manager) to run Uvicorn (the oven) workers
CMD ["gunicorn", "-k", "uvicorn.workers.UvicornWorker", "-c", "gunicorn_conf.py", "backend.main:app"]
