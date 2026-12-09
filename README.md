# LogiFlow – End-to-End Logistics Data Engineering & Intelligence Platform

> **Synthetic Data Disclaimer:** All shipment, hub, customer, and tracking datasets in this repository are **100% synthetic** and generated purely for Data Engineering portfolio demonstration. LogiFlow does not connect to or use internal data from XpressBees (BusyBees Logistics Solutions Pvt. Ltd.) or any real logistics company.

---

## 1. Business Problem

Modern e-commerce logistics networks process tens of thousands of daily shipments across first-mile pickups, sortation hubs, line-haul transit, last-mile delivery attempts, and Return-to-Origin (RTO) workflows. Operations and analytics teams face recurring data challenges:

- **Fragmented & Dirty Operational Feeds:** Duplicate scan events, missing hub metadata, inverted timestamps, and inconsistent status labels (`"delvrd"`, `"IN_TRANSIT"`, `"rto"`) corrupt downstream KPIs.
- **Lack of Unified Relational & Warehouse Modeling:** Raw CSVs/API feeds need normalized OLTP tables for AWB lookups alongside a Star Schema (`fact_shipment_performance`, `dim_date`, `dim_hub`) for fast analytical aggregations.
- **Slow Bottleneck Visibility:** Operations managers need near-real-time visibility into hub dwell times, SLA compliance, first-attempt delivery success, and RTO hotspots.

---

## 2. Solution & Architecture

LogiFlow implements an end-to-end, modular Data Engineering & Intelligence Platform:

```text
RAW DATA SOURCES (hubs.csv, shipments.csv, tracking_events.csv + Extensible API Adapter)
        │
        ▼
PYTHON DATA INGESTION (etl/extract.py)
        │
        ▼
DATA CLEANING & VALIDATION (etl/validate.py → Data Quality Report)
        │
        ▼
ETL TRANSFORMATION & FEATURE ENGINEERING (etl/transform.py)
        │
        ▼
MYSQL RELATIONAL & STAR SCHEMA WAREHOUSE (database/schema.sql + etl/load.py)
        │
        ▼
SQL ANALYTICS & OPTIONAL ML DELAY PREDICTION (database/queries.sql + ml/delay_prediction.py)
        │
        ▼
INTERACTIVE STREAMLIT DASHBOARD (app.py — Local MySQL Mode & Cloud Demo Mode)
```

- **Local Mode:** Connects to MySQL via environment variables (`MYSQL_HOST`, `MYSQL_PORT`, `MYSQL_DATABASE`, `MYSQL_USER`, `MYSQL_PASSWORD`), with **Apache Airflow** (`logiflow_shipment_etl`) and **Docker Compose** orchestrating scheduled ETL runs locally.
- **Demo Mode (Streamlit Community Cloud):** Automatically activates when MySQL credentials are absent, loading the cleaned synthetic warehouse datasets so the live cloud dashboard runs reliably with zero external database dependency.

---

## 3. Technology Stack

| Layer | Technology |
| :--- | :--- |
| **Language** | Python 3.11+ |
| **Data Processing** | Pandas, NumPy |
| **Relational Database & Warehouse** | MySQL 8.0, SQLAlchemy, PyMySQL |
| **Workflow Orchestration** | Apache Airflow (`logiflow_shipment_etl` DAG) |
| **Containerization (Local)** | Docker & Docker Compose |
| **Dashboard & Visualization** | Streamlit, Plotly |
| **Machine Learning (Extension)** | Scikit-learn (Random Forest Classifier) |
| **Testing** | Pytest |

---

## 4. Project Structure

```text
logiflow/
├── app.py                          # Streamlit entry point (7 interactive pages)
├── requirements.txt                # Lightweight Streamlit Cloud dependencies
├── requirements-local.txt          # Local dev, pytest, and Airflow dependencies
├── docker-compose.yml              # Optional local MySQL 8.0 + Airflow stack
├── .env.example                    # Environment variable template (no secrets)
├── .streamlit/
│   └── secrets.toml.example        # Streamlit secrets template (no secrets)
├── config/
│   └── settings.py                 # Mode resolution, MySQL config, SLA constants
├── data/
│   ├── generate_data.py            # Synthetic dataset generator (10,500+ shipments)
│   ├── raw/                        # Raw CSV sources (with controlled dirty records)
│   └── processed/                  # Cleaned tables, dim_date, DQ report, ETL history
├── database/
│   ├── connection.py               # SQLAlchemy engine, health check, schema init
│   ├── schema.sql                  # Normalized OLTP + Star Schema DDL
│   └── queries.sql                 # 10 core logistics analytical SQL queries
├── etl/
│   ├── extract.py                  # CSV validation & API ingestion adapter protocol
│   ├── validate.py                 # Deduplication, null/format checks, status normalization
│   ├── transform.py                # Duration, delay, SLA flags, hub dwell metrics
│   ├── load.py                     # Idempotent MySQL batch upserts & audit logging
│   └── run_pipeline.py             # Standalone CLI ETL runner
├── airflow/
│   └── dags/
│       └── logiflow_dag.py         # 5-task Airflow DAG (`logiflow_shipment_etl`)
├── dashboard/
│   ├── data_loader.py              # Unified MySQL / Demo Mode data access layer
│   ├── styles.py                   # Custom CSS KPI cards & Plotly theme
│   ├── overview.py                 # Page 1: Executive Overview
│   ├── shipment_analytics.py       # Page 2: Shipment Analytics & AWB Search
│   ├── hub_performance.py          # Page 3: Hub Performance & Dwell Times
│   ├── delivery_performance.py     # Page 4: Delivery SLA, First-Attempt & RTO
│   ├── data_quality.py             # Page 5: Data Quality Monitoring
│   ├── pipeline_monitoring.py      # Page 6: Pipeline Monitoring & Logs
│   └── ml_insights.py              # Page 7: Delivery Delay Prediction (ML)
├── ml/
│   └── delay_prediction.py         # Leak-free train/test split Random Forest model
├── docker/
│   └── Dockerfile                  # Custom Airflow + Python ETL container image
└── tests/
    ├── test_validation.py          # Cleaning, deduplication & status tests
    ├── test_etl.py                 # End-to-end ETL & ML pipeline tests
    └── test_database.py            # SQL schema, Demo fallback & dashboard loader tests
```

---

## 5. Quick Start (Local Demo Mode — No MySQL Required)

1. **Clone & create virtual environment**
   ```bash
   git clone https://github.com/<your-username>/logiflow.git
   cd logiflow
   python -m venv .venv
   # Windows PowerShell:
   .venv\Scripts\Activate.ps1
   # macOS/Linux:
   # source .venv/bin/activate
   pip install -r requirements.txt
   ```

2. **Generate synthetic datasets & run standalone ETL**
   ```bash
   python -m data.generate_data
   python -m etl.run_pipeline --skip-mysql
   ```

3. **Launch the Streamlit Dashboard**
   ```bash
   streamlit run app.py
   ```
   Open `http://localhost:8501` in your browser. The sidebar automatically displays **DEMO MODE • Synthetic Dataset**.

---

## 6. Local Mode Setup (MySQL + ETL)

1. **Configure `.env`**
   ```bash
   cp .env.example .env
   ```
   Edit `.env` with your MySQL credentials and set `LOGIFLOW_MODE=local` (or `auto`).

2. **Initialize MySQL Schema & Load Data**
   ```bash
   mysql -u root -p < database/schema.sql
   python -m etl.run_pipeline
   ```
   Run the analytical queries in [`database/queries.sql`](database/queries.sql) directly in MySQL Workbench or CLI to inspect all 10 logistics KPIs.

3. **Run Dashboard in Local Mode**
   ```bash
   streamlit run app.py
   ```
   The sidebar badge updates to **LOCAL MODE • MySQL Connected**.

---

## 7. Running Apache Airflow & MySQL with Docker Compose

Start the local MySQL 8.0 + Airflow (`logiflow_shipment_etl`) orchestration stack:

```bash
cp .env.example .env
docker compose up -d --build
```

- **Airflow Web UI:** `http://localhost:8080` (default credentials from `.env`: `admin` / `admin`)
- **Trigger DAG:** Enable and trigger **`logiflow_shipment_etl`** in the Airflow UI.
- **Stop Services:**
  ```bash
  docker compose down
  ```
  *(Add `-v` only if you want to wipe the persistent MySQL volume.)*

---

## 8. Running Tests

```bash
pip install -r requirements-local.txt
pytest -v
```

---

## 9. Deploying to Streamlit Community Cloud

1. Push the repository to GitHub (ensure `.env` and `.streamlit/secrets.toml` are **not** committed — `.gitignore` excludes them).
2. Go to [share.streamlit.io](https://share.streamlit.io) and click **New app**.
3. Select your repository, branch (`main`), and main file path: **`app.py`**.
4. Click **Deploy** — without external secrets, the app automatically runs in **Demo Mode** using the included synthetic datasets.

---

## 10. Dashboard Screenshots

> *Add screenshots after running locally (`streamlit run app.py`):*
> - `docs/screenshots/01_executive_overview.png` — Executive Overview KPIs & Daily Trends
> - `docs/screenshots/02_shipment_analytics.png` — Origin-Destination Matrix & AWB Search
> - `docs/screenshots/03_hub_performance.png` — Hub Volume, Dwell Time & Delay Scorecard
> - `docs/screenshots/04_data_quality.png` — Data Quality Rules & Pipeline Monitoring
