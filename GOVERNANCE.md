# Privacy & Data Governance Policy

## 1. Synthetic-Only Data Policy
This platform exclusively processes synthetic, non-diagnostic healthcare research records. Real patient data, PHI, PII, names, phone numbers, addresses, and clinical records are strictly prohibited.

## 2. Privacy Risks & Safeguards
- **Small-Group Suppression:** Groups smaller than `k=5` (configurable) are suppressed in aggregate reports.
- **Role-Based Access Control:** Researchers are restricted to aggregate analytics and cannot access individual-level records or unrestricted CSV exports.
- **Risk Disclaimer:** Aggregation and suppression reduce, but do not eliminate, re-identification or disclosure risks.

## 3. Non-Diagnostic Scope
Categorization rules classify synthetic visit volume into operational tiers (Low, Moderate, High Engagement). The system never predicts disease, recommends treatment, or supports clinical decision-making.

## 4. Compliance Disclaimer
This project is an educational B.Tech Cyber Security demonstration and **does not claim HIPAA or any other regulatory compliance**.
