# Synthetic Healthcare Data Governance & Privacy-Audited Analytics Vault

A full-stack, privacy-audited healthcare research data governance platform built with Python, Flask, Bootstrap 5, Chart.js, and AWS-ready architecture (DynamoDB, IAM, KMS, CloudTrail).

## Quick Start (Windows 11 / VS Code)

```bash
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
python run_pipeline.py
python app.py
```

Open `http://127.0.0.1:5000` in your browser.

## Default Local Demo Credentials

| Role | Username | Password |
|---|---|---|
| Administrator | `admin` | `Admin@Vault2026` |
| Data Analyst | `analyst` | `Analyst@Vault2026` |
| Researcher | `researcher` | `Research@Vault2026` |

## Running Automated Tests

```bash
pytest -v
```
