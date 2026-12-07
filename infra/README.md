# Local demonstration infrastructure

This Compose project creates its own Airflow 3.4.0 service and PostgreSQL 17 databases. It binds ports only on localhost and does not connect to any pre-existing Airflow system. Credentials in this directory are intentionally public development credentials for this isolated demonstration. Do not deploy these settings as a production service.

Airflow: http://127.0.0.1:18080 (admin / greenbutwrong-demo).
PostgreSQL warehouse: postgresql://airflow:airflow-local@127.0.0.1:55439/warehouse.

`docker compose up -d --build` starts the laboratory. `docker compose stop` stops its containers while keeping the data. Each experiment uses a separate `run_<id>` schema. The agent only triggers the fixed demonstration DAG and accepts no arbitrary DAG names or SQL.

The public Airflow API and authentication follow https://airflow.apache.org/docs/apache-airflow/3.4.0/security/api.html .
