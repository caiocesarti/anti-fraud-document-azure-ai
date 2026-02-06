# Credit Card Anti-Fraud System 🛡️💳

> 🇧🇷 [Leia em Português](README.md)

Educational app that demonstrates a **document analysis** flow on **Microsoft Azure**:
1) Upload an image to **Azure Blob Storage**
2) Extract fields using **Azure Document Intelligence** (*prebuilt-creditCard*)
3) Apply simple validation rules to classify the card as **valid** or **invalid**

### 🚀 **Project Status: Technical Portfolio & MVP**
This is an **educational/technical portfolio project** that demonstrates advanced integration with **Azure AI** and the application of engineering best practices (**Clean Architecture**, automated testing, and **PII Security**).

While the system follows senior-level technical maturity standards (**Security-by-Design**) and is validated for basic execution (MVP / Pilot), it serves primarily as a showcase of architectural and technical competencies.

## 🚀 Features

- **Upload**: sends images to **Azure Blob Storage**.
- **AI Extraction**: detects card fields (e.g., name, number, bank, expiration) using **Azure Document Intelligence**.
- **Validation**: automatically rejects illegible/incomplete cards and expired cards (when the expiration date is detected).
- **Interface**: **Streamlit** UI for upload and result visualization.
- **Modular Design**: Decoupled services design, allowing easy integration into existing APIs (FastAPI/Django) or Serverless Functions.
- **Engineering Approach**: Focus on **maintainability** and **testability**, utilizing static typing and modern code analysis tools.


## 📸 Demonstration


### 1. Approved Card (Success) ✅
Example of a successful extraction where all required fields were detected and the Luhn checksum was validated.
![Approved Card](docs/validation-approved.png)

### 2. Rejected Card (Missing Fields) ❌
In this scenario, the system identifies that mandatory fields (like name or expiration) were not detected by the OCR.
![Missing Fields](docs/validation-failed-1.png)

### 3. Invalid Document (Not a Card) ❌
The system uses AI to detect if the uploaded document is actually a credit card. If an unrelated image is sent (e.g., a house or landscape), the system rejects the analysis as it fails to identify the required patterns and fields.
![Invalid Document](docs/validation-failed-2.png)

## 🏗️ Architecture & Tech Stack

![Architecture Diagram](docs/architecture-diagram.drawio.svg)

- **UI**: [Streamlit](https://streamlit.io/) (upload and result)
- **Core**: Python 3.12 (orchestration and validation)
- **Storage**: Azure Blob Storage (image persistence)
- **AI / OCR**: Azure Document Intelligence (*prebuilt-creditCard* model)
- **Quality & Static Analysis**: [Ruff](https://beta.ruff.rs/) (linter/formatter), [Mypy](http://mypy-lang.org/) (typing), and [Bandit](https://bandit.readthedocs.io/) (security scanning).
- **Testing**: `pytest` with mocks for cloud infrastructure simulation.

## 📂 Project Structure

```bash
anti-fraud-document-azure-ai/
├── src/
│   ├── app.py                 # Main Application (Streamlit)
│   ├── services/
│   │   ├── blob_service.py    # Upload Service (Blob Storage)
│   │   └── credit_card_service.py # AI Service (Document Intelligence)
│   ├── models/
│   │   └── credit_card.py     # Data Models (Pydantic)
│   └── utils/
│       └── config.py          # Configuration Management
├── tests/                     # Automated Tests (Pytest)
├── requirements.txt           # Project Dependencies
├── .env.example               # Environment Variables Example
└── README.md                  # Documentation (PT-BR)

⚙️ Setup & Run
1) Prerequisites

An Azure account with:

Storage Account + container

Azure AI Document Intelligence

Python 3.12+

2) Install dependencies
pip install -r requirements.txt

3) Configure environment variables (.env)

Create a .env file based on .env.example:

ENDPOINT="your-azure-document-intelligence-endpoint"
SUBSCRIPTION_KEY="your-azure-key"
AZURE_STORAGE_CONNECTION_STRING="your-blob-connection-string"
CONTAINER_NAME="your-container-cards"

4) Run the app
streamlit run src/app.py

5) Testing & Quality
Run the test suite (using `unittest.mock` to simulate Azure services):

```bash
python -m pytest tests/ -v
```
*Scope: Business rules validation and mocked cloud integration.*

🛡️ Validation Rules

For a card to be considered VALID, the system must detect:

✅ Cardholder name

✅ Card number

✅ Expiration date

If any of these fields are not detected, the document is rejected.

Note: the Bank field is treated as optional (it does not fail validation by itself).

🔐 Security Notes

Never commit your .env file (secrets).

Avoid logging sensitive data extracted from the card.

In real environments, consider adding authentication/authorization, auditing, and abuse controls (rate limiting).

### ⚠️ Gaps for Real Production
This project is **NOT** ready for enterprise-grade production without the following categorized additions:

**Security & Compliance:**
- [ ] **Authentication**: OAuth 2.0 / Azure AD (Microsoft Entra ID).
- [ ] **Authorization**: Role-based Access Control (RBAC).
- [ ] **Audit Trail**: Comprehensive logging of who accessed/edited data.
- [ ] **GDPR/LGPD**: Consent management and PII lifecycle governance.
- [ ] **Network Protection**: Rate limiting per user/IP and WAF (Web Application Firewall).

**Observability:**
- [ ] **Monitoring**: Integration with Azure Application Insights or Sentry.
- [ ] **Business Metrics**: Dashboard for approval rates, OCR failures, and costs.
- [ ] **Alerting**: Automated notifications for failure spikes or latency.
- [ ] **Distributed Tracing**: Full end-to-end flow traceability.

**Infrastructure:**
- [ ] **IaC**: Resource provisioning via Terraform or Bicep.
- [ ] **CI/CD**: Automated pipelines for multi-environment deployment (dev/staging/prod).
- [ ] **Secrets Management**: Using Azure Key Vault instead of local `.env`.
- [ ] **Scalability**: Load balancing and auto-scaling configurations.
- [ ] **Resilience**: Automated backups and Disaster Recovery plans.

**Resilience & Stability:**
- [ ] **Retry Logic**: Implementation of exponential backoff.
- [ ] **Circuit Breaker**: Protection against cascading failures in Azure APIs.
- [ ] **Graceful Degradation**: Automatic fallback for critical AI service failures.
- [ ] **Health Checks**: Readiness and Liveness probes.

👤 Author

Caio Cesar
📧 caiocesardeveloper@gmail.com

⚠️ **Disclaimer**: This project is strictly for educational purposes. The main focus was practical learning of Microsoft Azure AI technologies, exploring data extraction and flow automation. It is intended for demonstrating concepts and technical skills acquired, rather than for use in real-world production environments.