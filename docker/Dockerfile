FROM apache/airflow:2.9.3-python3.11

USER root
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

USER airflow
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir \
    pandas>=2.2.0 \
    numpy>=1.26.0 \
    sqlalchemy>=2.0.30 \
    pymysql>=1.1.1 \
    python-dotenv>=1.0.1 \
    cryptography>=42.0.0

ENV PYTHONPATH=/opt/logiflow
ENV LOGIFLOW_HOME=/opt/logiflow
