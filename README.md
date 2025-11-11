# Kitchen‑Aura API

Kitchen‑Aura is a **secure‑by‑default, observable, and production‑ready API** for inventory and kitchen management.  
It is built with **FastAPI**, **SQLAlchemy (asyncio)**, and **OpenTelemetry**, and is designed as a blueprint for building verifiable, maintainable, and scalable asynchronous Python services.

---

## ✨ Features

- **Concurrency‑Safe**
  - Uses pessimistic locking (`SELECT ... FOR UPDATE`) to prevent TOCTOU race conditions.
- **Fully Observable**
  - End‑to‑end tracing, metrics, and structured JSON logging, all correlated via OpenTelemetry.
- **Secure‑by‑Default**
  - Passwords hashed with `Argon2id` (memory‑hard, GPU‑resistant).
  - Rotating refresh tokens (RRT) with automatic reuse detection.
  - Secure client SDK (`kitchen_aura_client`) with automatic token refreshing.
- **Modern Tooling**
  - Dependency management with **Poetry**.
  - Database migrations via **Alembic**.
  - Automated CI with **Black**, **Ruff**, **mypy**, and **testcontainers**.
  - Full local dev environment via **docker‑compose**.

---

## 🚀 Getting Started

### Prerequisites
- [Docker](https://docs.docker.com/get-docker/) and Docker Compose
- [Poetry](https://python-poetry.org/docs/#installation) (for local testing)

### 1. Clone the repository
```bash
git clone https://github.com/your-repo/kitchen-aura-backend.git
cd kitchen-aura-backend

2. Start the local environment
docker-compose up --build

This will spin up:
• 	API service (FastAPI + Uvicorn)
• 	PostgreSQL database
• 	Jaeger/Tempo for tracing
• 	Prometheus + Grafana for metrics
• 	Local development dashboard
3. Run tests
poetry install
pytest

📚 API Documentation
Once running locally, interactive API docs are available at:
• 	Swagger UI: http://localhost:8000/docs
• 	ReDoc: http://localhost:8000/redoc

🛡️ Security Model
• 	Authentication: JWT access tokens (short‑lived) + rotating refresh tokens with reuse detection.
• 	Password Storage: Argon2id with per‑user salt and KMS‑managed pepper.
• 	Replay Protection:  claims tracked in Redis.
• 	Transport: HTTPS enforced in production.
• 	Client SDK:  handles token refresh and secure defaults automatically.

📈 Observability
• 	Tracing: OpenTelemetry spans across API, DB, and cache layers.
• 	Metrics: RED/USE metrics exported to Prometheus.
• 	Logging: Structured JSON logs with correlation IDs.
• 	Dashboards: Pre‑configured Grafana dashboards for latency, error rates, and throughput.

🧩 Project Structure
kitchen_aura/
├── api/            # FastAPI routes
├── services/       # Business logic
├── repositories/   # Database access (SQLAlchemy)
├── models/         # Pydantic + ORM models
├── security/       # Auth, hashing, token utilities
├── validators/     # Request/response validation
├── middleware/     # Logging, tracing, error handling
├── config/         # Typed configuration
└── tests/          # Unit + integration tests

🧪 Development Workflow
• 	Linting & Formatting: , 
• 	Static Typing: 
• 	Testing:  with  for DB integration
• 	Migrations: 
• 	CI/CD: GitHub Actions (lint → test → build → deploy)

🤝 Contributing
Contributions are welcome! Please:
1. 	Fork the repo and create a feature branch.
2. 	Ensure code passes linting, typing, and tests.
3. 	Submit a pull request with a clear description.

📜 License
This project is licensed under the MIT License. See LICENSE for details.

🌐 Links
• 	Docs: http://localhost:8000/docs (local)
• 	Client SDK: 
• 	Issues: GitHub Issues