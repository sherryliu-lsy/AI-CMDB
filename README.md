# AI-First CMDB: Configuration Management Database

An intelligent, AI-powered Configuration Management Database (CMDB) backend that automatically ingests, normalizes, and queries IT infrastructure data using LLM-assisted processing and natural language interfaces.

## 0. Quick Start

### Prerequisites

- Python 3.10+
- OpenRouter API key (for AI features)

### Getting Started

```bash
# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Set up environment variable: OpenRouter API key
export "OPENROUTER_API_KEY=<your_key>"

# Run the application
uvicorn app.api.main:app --reload

# Access the API
# API: http://localhost:8000
# Docs: http://localhost:8000/docs
```

## 1. Overview

This CMDB implements a **5-layer architecture** that combines deterministic rule-based processing with AI-powered intelligence for maximum reliability and flexibility. The system ingests semi-structured data from various sources (JSON, CSV, YAML, plain text), normalizes it into standardized Configuration Items (CIs) (device, app, user), and provides both traditional queries and natural language access.

### Key Highlights

* **Security-First Design:** Multi-layer SQL injection and prompt injection prevention
* **Config-Driven Architecture:** Scalable via YAML configs
* **Strict Schema Validation:** Pydantic schemas enforce data integrity
* **Comprehensive Testing:** 95+ tests covering security, edge cases, and core functionality
* **Dynamic Relationships:** OOP-based relationship injection from configuration
* **Multi-Format Support:** JSON, CSV, YAML, unstructured text ingestion
* **MVC Principles:** Decoupled layers for model, view, controller

### API Documentation

* `POST /ingest/{ci_type}`: Upload raw data files.
* `GET /devices | /users | /apps`: List all CIs.
* `GET /ci/{ci_type}/{ci_id}`: Fetch specific CI details.
* `POST /ask?question=...`: Natural language interface.

### Security Features

* **Input Validation:** File whitelist and size limits.
* **SQL Injection Prevention:** Parameterized queries + table whitelist.
* **Prompt Injection Prevention:** Input sanitization, keyword, AI output validation
* **Audit Trail:** Centralized logging of all queries and security violations.

### Configuration

The system is highly extensible via YAML configuration:

* `field_maps.yaml`: Maps field aliases (e.g., `computer_name` → `hostname`).
* `os_mappings.yaml`: Canonicalizes OS names (e.g., `darwin` → `macOS`).
* `relationships.yaml`: Defines DB relationships (1:N, M:N) dynamically.
* `security_rules.yaml`: Defines SQL blocklists and allowed tables.

## 2. Project Structure

```text

cmdb/
├── app/
│   ├── api/
│   │   └── main.py                 # Layer 1: FastAPI endpoints
│   ├── layer2/
│   │   ├── extractor.py            # File format parsing (Strategy pattern)
│   │   └── normalizer.py           # Field mapping & AI enrichment
│   ├── layer3/
│   │   └── schemas.py              # Pydantic models (strict validation)
│   ├── layer4/
│   │   ├── cmdb.db                 # SQLite database
│   │   ├── models.py               # SQLAlchemy ORM models
│   │   ├── database.py             # DB initialization
│   │   ├── services.py             # Repository pattern & master service
│   │   └── relationship_builder.py # Dynamic relationship injection
│   ├── layer5/
│   │   ├── query_translate.py      # NL → SQL translation
│   │   └── security_validator.py   # SQL injection prevention
│   └── utils/
│       ├── ai_client.py            # OpenRouter/LLM integration
│       └── logger.py               # Centralized logging
├── config/
│   ├── field_maps.yaml             # Deterministic field aliases
│   ├── os_mappings.yaml            # OS normalization rules
│   ├── status_mappings.yaml        # Status normalization rules
│   ├── prompts.yaml                # AI system prompts
│   ├── relationships.yaml          # Dynamic relationship definitions
│   └── security_rules.yaml         # Security validation rules
├── tests/
│   ├── test_api.py                 # Layer 1 tests
│   ├── test_layer2.py              # Layer 2 tests
│   ├── test_layer3.py              # Layer 3 tests
│   ├── test_layer4.py              # Layer 4 tests
│   └── test_layer5.py              # Layer 5 tests
├── input_data/                     # Sample data files
├── requirements.txt
└── README.md
```

## 3. System Architecture

### Layer-by-Layer Breakdown

| Layer | Component | Purpose | Key Functions | Interactions |
| :--- | :--- | :--- | :--- | :--- |
| **Layer 1** | **API (FastAPI)** | HTTP Gateway & Interface | `ingest_data`, `list_collections`, `ask_cmdb` | Routes requests to Layers 2, 4, and 5; manages DB sessions. |
| **Layer 2** | **Extractor & Normalizer** | Data Transformation | `_parse_unstructured_text`, `normalize`, `_ai_fallback` | Uses Strategy Pattern for formats; calls AI for messy data. |
| **Layer 3** | **Schemas (Pydantic)** | Data Guard & Contract | Strict Type Validation, Enum enforcement, Regex checks | Validates Layer 2 output before allowing it into Layer 4. |
| **Layer 4** | **Database & Services** | Persistence & Logic | `create_ci`, Repository Pattern, Master Service | Executes SQL via SQLAlchemy; manages dynamic relationships. |
| **Layer 5** | **Intelligence Layer** | NL to SQL Interface | `ask_cmdb`, `validate_sql_safety`, Summarization | Translates human questions to secure, read-only SQL queries. |

### Architecture Diagram

```text
┌─────────────────────────────────────────────────────────────────┐
│                    LAYER 1: API (FastAPI)                       │
│  Endpoints: /ingest, /devices, /users, /apps, /ask              │
│  Role: HTTP interface, error translation, request validation    │
└────────────────────┬───────────────────────────┬────────────────┘
                     │                           │
                     ▼                           ▼
┌─────────────────────────────────┐   ┌───────────────────────────┐
│   LAYER 2: EXTRACTOR            │   │  LAYER 5: QUERY TRANSLATE │
│  • Strategy pattern for formats │   │  • NL → SQL translation   │
│  • Recursive data flattening    │   │  • Security validation    │
│  • AI fallback for unstructured │   │  • Result summarization   │
└────────────┬────────────────────┘   └──────────┬────────────────┘
             │                                   │
             ▼                                   │
┌─────────────────────────────────┐              │
│   LAYER 2: NORMALIZER           │              │
│  • Field mapping from config    │              │
│  • OS/Status normalization      │              │
│  • AI-powered field enrichment  │              │
└────────────┬────────────────────┘              │
             │                                   │
             ▼                                   │
┌─────────────────────────────────┐              │
│   LAYER 3: SCHEMAS              │              │
│  • Strict type validation       │              │
│  • Enum enforcement             │              │
│  • Custom field validators      │              │
└────────────┬────────────────────┘              │
             │                                   │
             ▼                                   ▼
┌─────────────────────────────────────────────────────────────────┐
│              LAYER 4: DATABASE & SERVICES (SQLAlchemy)          │
│  • ORM models with dynamic relationships                        │
│  • Repository pattern for CRUD operations                       │
│  • Master service orchestrating cross-model operations          │
│  • Config-driven relationship injection                         │
└─────────────────────────────────────────────────────────────────┘
             │
             ▼
┌─────────────────────────────────────────────────────────────────┐
│                         SQLite Database                         │
│  Tables: devices, users, apps, user_apps, app_dependencies      │
└─────────────────────────────────────────────────────────────────┘
```

## 4. Tech stack

Core Framework

- **FastAPI**: Modern, high-performance async web framework with automatic OpenAPI documentation and built-in dependency injection for clean architecture
- **OpenAI SDK + OpenRouter**: Single API for accessing multiple LLM providers (Gemini, Claude); cost-effective model selection per use case; no vendor lock-in
- **Pydantic**: Runtime type validation with strict mode for data integrity; integrates seamlessly with FastAPI
- **SQLAlchemy**: Mature ORM with excellent relationship handling and migration support; enables our dynamic relationship injection pattern
- **SQLite**: Lightweight, serverless database perfect for prototyping and take-home projects; zero configuration required; easily upgradeable to PostgreSQL for production
- **PyYAML**: Config-driven architecture requires robust YAML parsing; enables non-developers to modify field mappings and security rules
- **Python Multipart**: Handles file uploads for CSV/JSON/YAML ingestion

Utils

- **Pytest**: Industry-standard testing framework with excellent fixture support, parametrization, and plugin ecosystem
- **Python-dotenv**: Environment variable management; keeps secrets out of codebase

## 5. Use of AI

| Layer | Feature | LLM | Strategy |
| :--- | :--- | :--- | :--- |
| **2** | **Unstructured Ingestion** | Gemini 2.0 Flash | Strategy pattern for `.txt` / `.log` files |
| **2** | **Schema Mapping** | Gemini 2.0 Flash | Fallback if YAML mapping fails |
| **5** | **NL-to-SQL Bridge** | Claude 3.5 Sonnet | Maps human questions to schema-safe SQL |
| **5** | **Insight Summary** | Claude 3.5 Sonnet | Translates raw rows into plain English |

Layer 2: Uses Gemini 2.0 Flash for high-volume extraction: speed and cost-efficiency.

Layer 5: Uses Claude 3.5 Sonnet for better reasoning to ensure SQL joins are accurate and secure.

Optimization: We priotize deterministic rules in config/, minimizing API latency and costs.

Throughout this project, I also used AI chat tools (Claude 3.5 Sonnet and Gemini 3) to suggest design, tests, and documentation, while maintaining strict human oversight to ensure correctness, architectural trade-offs, and business logic.

## 6. Testing

See `tests.md`

## 7. Future Improvement

* **Expanded Edge-Case Testing**
* **More scalable:** e.g. config file for which AI model to use
* **File Types:** support more input formats, e.g. pdf
* **Build Frontend Interface**
* **Ingestion Monitor:** track data sync status.
* **Graph Database Integration:** Move to a graph-based DB to support complex relations between more CI types
* **More Security:** Implement API key-based auth and role-based access control
