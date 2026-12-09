# QueryMind – Multi-Agent AI Data Analyst

QueryMind is a production-style **multi-agent AI data analyst** built with **Django 5.2 LTS**, **Django REST Framework**, **LangGraph**, **Model Context Protocol (MCP)** servers, **Google Gemini**, **SQLGlot**, **Neon PostgreSQL**, and a **Vanilla JS + Chart.js** dashboard.

Users can ask natural-language analytical questions against an e-commerce PostgreSQL database. QueryMind plans the analysis, inspects the live schema via MCP, generates and reviews PostgreSQL SQL, deterministically validates the SQL AST with SQLGlot, executes it safely through a dedicated read-only PostgreSQL role, analyzes the returned data with Pandas/NumPy MCP tools, and renders Chart.js visualizations with real-time Server-Sent Events (SSE) progress streaming.

---

## Architecture

```text
User (HTML5 / CSS3 / Vanilla JS / Chart.js)
  ↓
Django REST Framework API + SSE StreamingHttpResponse
  ↓
LangGraph Multi-Agent StateGraph (with PostgreSQL Checkpointer)
  ├── 1. Query Planner Agent
  ├── 2. Schema Analyst Agent ──────► PostgreSQL Analytics MCP Server (stdio)
  ├── 3. SQL Generation Agent              └── Neon PostgreSQL (read-only role)
  ├── 4. SQL Review Agent
  ├── 5. SQL Validator & Executor ──► SQLGlot AST Validation + MCP Execution
  ├── 6. Data Analyst Agent ────────► Python Data Analysis MCP Server (stdio)
  └── 7. Visualization Agent ───────► Validated Chart.js Configuration
```

---

## Tech Stack

- **Backend**: Python 3.12, Django 5.2 LTS, Django REST Framework, Django ORM & Session Auth, `StreamingHttpResponse` (SSE), Pydantic
- **Agent Orchestration**: LangGraph (`StateGraph`, conditional edges, `PostgresSaver` checkpointing), LangChain, `langchain-google-genai` (`gemini-3.5-flash-lite`), `langchain-mcp-adapters`
- **MCP Servers**: Official Python MCP SDK (`FastMCP`, stdio transport)
  - `mcp_servers/postgres_server.py` (Psycopg 3)
  - `mcp_servers/data_analysis_server.py` (Pandas, NumPy)
- **Database & Safety**: Neon PostgreSQL, Psycopg 3, SQLGlot AST validation, dedicated read-only `querymind_analytics` role
- **Frontend**: HTML5, CSS3, Vanilla JavaScript, Chart.js
- **Testing & Linting**: `pytest`, `pytest-django`, `pytest-asyncio`, `ruff`

---

## Project Structure

```text
QueryMind/
├── manage.py
├── requirements.txt
├── pytest.ini
├── pyproject.toml
├── .env.example
├── config/                  # Django settings, URLs, WSGI/ASGI
├── apps/
│   ├── accounts/            # Session auth APIs (register, login, logout, me)
│   ├── conversations/       # Conversation & Message models + CRUD APIs
│   ├── analytics/           # AnalysisExecution, SQLExecutionLog, analyze & SSE APIs
│   └── dashboard/           # Executive KPIs & user stats API
├── agents/
│   ├── graph.py             # LangGraph StateGraph + PostgreSQL checkpointer
│   ├── state.py             # Typed QueryMindState
│   ├── prompts/             # Specialized agent system prompts
│   ├── schemas/             # Pydantic structured output & Chart.js schemas
│   └── nodes/               # 7 specialized agent nodes + final response
├── mcp_servers/
│   ├── postgres_server.py   # PostgreSQL Analytics MCP Server
│   ├── data_analysis_server.py # Python Data Analysis MCP Server
│   └── client.py            # Stdio MCP client & MultiServerMCPClient helper
├── services/
│   ├── llm_service.py       # Configurable Gemini Flash LLM provider
│   ├── sql_safety.py        # Deterministic SQLGlot AST validator
│   ├── database_service.py  # Read-only schema & KPI queries
│   ├── analysis_service.py  # Persistence & workflow execution
│   └── streaming_service.py # SSE event generator
├── scripts/
│   ├── seed_database.py     # Deterministic 2024-2026 e-commerce data seeder
│   └── setup_analytics_role.py # Read-only PostgreSQL role provisioner
├── templates/               # index.html
├── static/                  # css/styles.css, js/app.js
├── evaluation/
│   ├── benchmark_questions.json # 60 analytical benchmark questions + ground-truth SQL
│   ├── evaluate.py          # Multi-agent vs. single-agent baseline evaluator
│   └── results.json         # Recorded benchmark metrics
└── tests/                   # Phase 1-7 unit & integration tests
```

---

## Setup Instructions

1. **Create and activate a virtual environment**:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```

2. **Configure environment variables**:
   Copy `.env.example` to `.env` and fill in your values:
   ```env
   DJANGO_SECRET_KEY=your-secret-key
   DEBUG=True
   ALLOWED_HOSTS=127.0.0.1,localhost

   GEMINI_API_KEY=your-google-ai-studio-api-key
   GEMINI_MODEL=gemini-3.5-flash-lite

   DATABASE_URL=postgresql://owner:password@host/dbname?sslmode=require
   ANALYTICS_DATABASE_URL=postgresql://querymind_analytics:password@host/dbname?sslmode=require
   ```

3. **Run Django migrations**:
   ```powershell
   python manage.py migrate
   ```

4. **Seed the analytical e-commerce database & configure the read-only role**:
   ```powershell
   python scripts/seed_database.py --reset
   python scripts/setup_analytics_role.py
   ```
   This creates the `analytics` schema (`categories`, `products`, `customers`, `orders`, `order_items`) with 3,000 orders and 6,759 order items across 2024–2026, and provisions `querymind_analytics` with `SELECT`-only access to `analytics.*`, `default_transaction_read_only = on`, `statement_timeout = '10s'`, and zero access to Django's `public` tables.

5. **Run the development server**:
   ```powershell
   python manage.py runserver
   ```
   Open `http://127.0.0.1:8000/` in your browser.

---

## MCP Servers & Tools

### 1. PostgreSQL Analytics MCP Server (`mcp_servers/postgres_server.py`)
- `list_tables`: Lists approved tables in `analytics` and row counts.
- `get_table_schema`: Returns columns, data types, nullability, and primary keys.
- `get_table_relationships`: Returns foreign-key relationships across approved tables.
- `get_sample_rows`: Fetches up to 20 sample rows from an approved table.
- `execute_readonly_query`: Validates SQL via SQLGlot AST (`services/sql_safety.py`) and executes with the read-only role and `10s` timeout (default limit 200 rows, max 500).
- `get_database_overview`: Returns full metadata for all approved analytical tables.

### 2. Python Data Analysis MCP Server (`mcp_servers/data_analysis_server.py`)
- `calculate_summary_statistics`
- `calculate_percentage_change`
- `calculate_growth_rate`
- `calculate_top_n`
- `calculate_moving_average`
- `detect_outliers`
- `compare_groups`
- `analyze_time_series`

---

## API Endpoints

### Authentication
- `POST /api/auth/register/` – Register a new user and start a session
- `POST /api/auth/login/` – Sign in with session authentication
- `POST /api/auth/logout/` – Sign out
- `GET /api/auth/me/` – Current user profile

### Conversations (User-Isolated)
- `GET /api/conversations/` – List user's conversations
- `POST /api/conversations/` – Create a conversation
- `GET /api/conversations/<id>/` – Retrieve conversation and messages
- `DELETE /api/conversations/<id>/` – Delete conversation

### Analysis & Streaming
- `POST /api/analyze/` – Run multi-agent analysis synchronously and persist results
- `POST /api/analyze/stream/` – Stream real-time LangGraph node progress via SSE (`text/event-stream`)
- `GET /api/analysis/<id>/` – Retrieve full analysis result, table rows, insights, and Chart.js config
- `GET /api/analysis/<id>/trace/` – Retrieve LangGraph execution trace and MCP tools used
- `GET /api/analysis/<id>/sql/` – Retrieve generated SQL, review/validation status, and `SQLExecutionLog` entries

### Dashboard & Schema
- `GET /api/dashboard/stats/` – User analysis metrics and e-commerce KPIs
- `GET /api/schema/` – Approved `analytics` schema metadata
- `GET /api/database/status/` – PostgreSQL connectivity check

---

## Testing & Evaluation

### Test Suite
```powershell
ruff check .
pytest --reuse-db -v
```
All **27 tests** pass across database security, SQLGlot AST validation, both stdio MCP servers, LangChain MCP adapters, end-to-end LangGraph execution, Django persistence/user isolation, DRF APIs, SSE streaming, and frontend rendering.

### Benchmark Evaluation (`evaluation/evaluate.py`)
[evaluation/benchmark_questions.json](evaluation/benchmark_questions.json) contains 60 analytical questions with ground-truth SQL queries across 9 categories. Running `python evaluation/evaluate.py --offset 18 --limit 8` (joins & date-analysis subset) against live Neon PostgreSQL and `gemini-3.5-flash-lite` produced the following measured results (saved in [evaluation/results.json](evaluation/results.json)):

| System | Evaluated | SQL Exec Success | Result Correctness | Retry Rate | MCP Tool Usage | Avg Latency |
| --- | --- | --- | --- | --- | --- | --- |
| **QueryMind Multi-Agent** | 8 | **100.0%** | **87.5%** | 0.0% | **100.0%** | 54.33s |
| **Single-Agent Baseline** | 8 | 62.5% | 0.0% | N/A | N/A | 6.24s |

Schema inspection via MCP and structured SQL review/validation eliminated invalid table/column assumptions that caused the single-agent baseline to fail result correctness.
