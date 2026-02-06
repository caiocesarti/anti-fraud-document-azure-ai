# Sistema Anti-Fraude de Cartões de Crédito 🛡️💳

> 🇺🇸 [Read this in English](README_EN.md)

Aplicação educacional que demonstra um fluxo de **análise de documentos** no **Microsoft Azure**:
1) Upload de imagem para **Azure Blob Storage**
2) Extração de campos via **Azure Document Intelligence** (*prebuilt-creditCard*)
39) Regras simples de validação para classificar o cartão como **válido** ou **inválido**

---

### 🚀 **Status do Projeto: Portfólio Técnico & MVP**
Este é um **projeto educacional/portfólio técnico** que demonstra a integração com **Azure AI** e a aplicação de engenharia de software (**Clean Architecture**, testes automatizados e **Segurança PII**). 

## 🚀 Funcionalidades

- **Upload**: envio de imagens para **Azure Blob Storage**.
- **Extração via IA**: detecção de campos do cartão (ex.: nome, número, banco, validade) usando **Azure Document Intelligence**.
- **Validação**: reprova automaticamente cartões ilegíveis/incompletos e cartões expirados (quando a validade é identificada).
- **Interface com Otimização de Custos (FinOps)**: UI em Streamlit com cache inteligente (*Session State*) para eliminar chamadas redundantes à API (redução de custos e latência).
- **Segurança por Design (PCI-DSS)**: Implementação de mascaramento automático de PII em logs e serialização, garantindo que dados sensíveis nunca vazem.
- **Arquitetura Resiliente**: Camada de serviços desacoplada com tratamento granular de erros, distinguindo falhas de infraestrutura de regras de negócio.
- **Abordagem de Engenharia**: Foco em **manutenibilidade** e **testabilidade**, utilizando tipagem estática e ferramentas modernas de análise de código.


## 📸 Demonstração


### 1. Cartão Aprovado (Sucesso) ✅
Abaixo, um exemplo de extração bem-sucedida onde todos os campos foram identificados e o checksum de Luhn foi validado.
![Cartão Aprovado](docs/validation-approved.png)

### 2. Cartão Reprovado (Campos Faltando) ❌
Neste cenário, o sistema identifica que campos obrigatórios (como nome ou validade) não foram detectados pelo OCR.
![Campos Faltando](docs/validation-failed-1.png)

### 3. Documento Inválido (Não é um Cartão) ❌
O sistema utiliza IA para detectar se o documento enviado é de fato um cartão de crédito. Caso uma imagem não relacionada seja enviada (ex: uma casa ou paisagem), o sistema reprova a análise por não identificar os padrões e campos obrigatórios.
![Documento Inválido](docs/validation-failed-2.png)

## 🏗️ Arquitetura e Tecnologias

![Diagrama de Arquitetura](docs/architecture-diagram.drawio.svg)

- **UI**: [Streamlit](https://streamlit.io/) (upload e resultado)
- **Core**: Python 3.12 (orquestração e validação)
- **Storage**: Azure Blob Storage (persistência das imagens)
- **IA / OCR**: Azure Document Intelligence (modelo *prebuilt-creditCard*)
- **Qualidade e Estática**: [Ruff](https://beta.ruff.rs/) (linter/formatter), [Mypy](http://mypy-lang.org/) (tipagem) e [Bandit](https://bandit.readthedocs.io/) (análise de segurança).
- **Testes**: `pytest` com mocks para simulação de infraestrutura cloud.

## 📂 Estrutura do Projeto

```bash
anti-fraud-document-azure-ai/
├── src/
│   ├── app.py                 # Aplicação Principal (Streamlit)
│   ├── services/
│   │   ├── blob_service.py    # Serviço de Upload (Blob Storage)
│   │   └── credit_card_service.py # Serviço de IA (Document Intelligence)
│   ├── models/
│   │   └── credit_card.py     # Modelos de Dados (Pydantic)
│   └── utils/
│       └── config.py          # Gerenciamento de Configuração
├── tests/                     # Testes Automatizados (Pytest)
├── requirements.txt           # Dependências do Projeto
├── .env.example               # Exemplo de variáveis de ambiente
└── README.md                  # Documentação

⚙️ Configuração e Execução
1) Pré-requisitos

Conta no Azure com:

Storage Account + Container

Azure AI Document Intelligence

Python 3.12+

2) Instalação
pip install -r requirements.txt

3) Configuração (.env)

Crie um arquivo .env a partir do .env.example:

ENDPOINT="seu-endpoint-azure-document-intelligence"
SUBSCRIPTION_KEY="sua-chave-azure"
AZURE_STORAGE_CONNECTION_STRING="sua-connection-string-blob"
CONTAINER_NAME="seu-container-cards"

4) Executando a aplicação
streamlit run src/app.py

### 5. Testes e Qualidade
O projeto utiliza `pytest` com **mocks** para garantir segurança e zero custo durante os testes.

```bash
python -m pytest tests/ -v
```
*Cobertura: Regras de validação (Unitários) e integração simulada com Azure (Mocks).*
🛡️ Regras de Validação

Para um cartão ser considerado VÁLIDO, o sistema deve identificar:

✅ Nome do titular

✅ Número do cartão

✅ Data de validade

Se algum desses campos não for detectado, o documento é reprovado.

Observação: o campo Banco é tratado como opcional (não reprova sozinho).

### 🛡️ Práticas Avançadas de Segurança

Este projeto implementa **Security by Design**:

1.  **Proteção de PII (PCI-DSS)**: O modelo `CreditCardInfo` impede vazamento de dados sensíveis.
    *   `repr=False`: Números de cartão são ocultados em logs de debug.
    *   `@field_serializer`: Serialização JSON (API/UI) mascara automaticamente o cartão (`**** **** **** 1234`).
2.  **Gestão de Segredos**: Classe `SecretStr` customizada previne vazamento acidental de credenciais em outputs de console ou logs de erro.
3.  **Validação de Input**: Sanitização rigorosa contra *Path Traversal* e validação de tipos de arquivo (MIME type/Magic Numbers).

### ⚠️ Gaps para Produção
Este projeto **NÃO** está pronto para produção empresarial sem as seguintes adições:

**Segurança & Compliance:**
- [ ] **Autenticação**: OAuth 2.0 / Azure AD (Microsoft Entra ID).
- [ ] **Autorização**: Role-based Access Control (RBAC).
- [ ] **Auditoria**: Logs completos de trilha de auditoria (compliance).
- [ ] **LGPD/GDPR**: Gestão de consentimento e ciclo de vida de dados PII.
- [ ] **Rate Limiting**: Proteção por usuário/IP e WAF (Web Application Firewall).

**Observabilidade:**
- [ ] **Monitoramento**: Integração com Azure Application Insights ou Sentry.
- [ ] **Métricas de Negócio**: Taxa de aprovação, tempo de análise e custos.
- [ ] **Alertas**: Notificações automáticas de falhas ou latência.
- [ ] **Distributed Tracing**: Rastreabilidade completa do fluxo.

**Infraestrutura:**
- [ ] **IaC**: Provisionamento via Terraform ou Bicep.
- [ ] **CI/CD**: Deploy automatizado multi-ambiente (dev/staging/prod).
- [ ] **Secrets management**: Uso de Azure Key Vault.
- [ ] **Escalabilidade**: Load balancing e auto-scaling.
- [ ] **Resiliência**: Backup automático e Disaster Recovery.

**Resiliência & Estabilidade:**
- [ ] **Retry Logic**: Implementação de exponential backoff.
- [ ] **Circuit Breaker**: Proteção contra falhas nas APIs da Azure.
- [ ] **Graceful Degradation**: Fallback para falhas críticas de IA.
- [ ] **Health Checks**: Readiness e Liveness probes.

👤 Autor

Caio Cesar
📧 caiocesardeveloper@gmail.com

⚠️ **Disclaimer**: Este projeto possui caráter estritamente educativo. O objetivo principal foi o aprendizado prático das tecnologias de IA da Microsoft Azure, explorando a extração de dados e automação de fluxos.