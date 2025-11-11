# gunicorn_conf.py
# Configuration for Gunicorn, our production kitchen manager 🧑‍💼

import os
import multiprocessing
import logging

# Where the service window should be open (IP and Port)
bind = os.environ.get("GUNICORN_BIND", "0.0.0.0:8000")

# What kind of workers run the FastAPI app (using Uvicorn's efficient workers)
worker_class = "uvicorn.workers.UvicornWorker"

# How many kitchen helpers (workers) to run?
# Usually based on CPU cores for optimal performance.
workers = os.environ.get("GUNICORN_WORKERS", multiprocessing.cpu_count() * 2 + 1)

# Logging settings - send everything to standard output/error
# so the container orchestrator (like Docker or Kubernetes) can handle them.
accesslog = "-"
errorlog = "-"

# How detailed should the logs be? ('info' is usually good for production)
loglevel = os.environ.get("GUNICORN_LOGLEVEL", "info")

# Timeouts for requests and graceful shutdowns
timeout = int(os.environ.get("GUNICORN_TIMEOUT", "120"))
graceful_timeout = int(os.environ.get("GUNICORN_GRACEFUL_TIMEOUT", "120"))

# Tell Gunicorn to use our structlog setup from main.py
# This ensures Gunicorn's own logs match our application log format.
logconfig_dict = {
    "version": 1,
    "disable_existing_loggers": False, # Don't silence other loggers
    "root": {"level": loglevel.upper(), "handlers": ["console"]},
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "stream": "ext://sys.stdout", # Send to standard output
            "formatter": "generic", # Use a simple formatter
        }
    },
    "formatters": {
        "generic": {
            # Let structlog processors (added in main.py) handle the actual JSON formatting
            "format": "%(message)s",
        },
    },
}