import logging
from typing import Optional

import streamlit as st

from models.credit_card import CreditCardInfo
from services.blob_service import upload_blob
from services.credit_card_service import analyze_credit_card
from services.errors import (
    BlobStorageError,
    DocumentAnalysisError,
    FileSizeError,
    InvalidFileError,
)

# Configuração de logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Constantes da UI
ALLOWED_FILE_TYPES = ["png", "jpg", "jpeg"]
MAX_FILE_SIZE_MB = 10


def init_session_state() -> None:
    """
    Inicializa variáveis de estado da sessão Streamlit.
    
    Evita re-execuções desnecessárias e mantém estado entre interações.
    """
    if "current_file_id" not in st.session_state:
        st.session_state.current_file_id = None
    if "blob_url" not in st.session_state:
        st.session_state.blob_url = None
    if "analysis_result" not in st.session_state:
        st.session_state.analysis_result = None
    if "analysis_error" not in st.session_state:
        st.session_state.analysis_error = None
    if "error_details" not in st.session_state:
        st.session_state.error_details = None


def process_new_upload(uploaded_file) -> None:
    """
    Processa upload de novo arquivo com proteção contra re-execução.
    """
    file_id = f"{uploaded_file.name}-{uploaded_file.size}"
    
    if st.session_state.current_file_id == file_id:
        return

    st.session_state.current_file_id = file_id
    st.session_state.analysis_error = None
    st.session_state.error_details = None
    
    try:
        with st.spinner("� Fazendo upload para Azure Storage..."):
            blob_url = upload_blob(uploaded_file, uploaded_file.name)
            st.session_state.blob_url = blob_url
        
        with st.spinner("🤖 Analisando documento com Azure AI..."):
            result = analyze_credit_card(blob_url)
            st.session_state.analysis_result = result
            
    except (InvalidFileError, FileSizeError) as e:
        st.session_state.analysis_error = str(e)
    except (BlobStorageError, DocumentAnalysisError) as e:
        st.session_state.analysis_error = str(e)
        st.session_state.error_details = e.details if hasattr(e, 'details') else None
    except Exception as e:
        logger.exception("Erro inesperado no fluxo")
        st.session_state.analysis_error = f"Erro inesperado: {type(e).__name__}"


def show_card_validation_result(card: CreditCardInfo) -> None:
    """
    Exibe o resultado da validação com feedback visual rico.
    """
    if not card:
        st.warning("⚠️ Nenhum cartão detectado na imagem.")
        st.info("**Recomendação:** Certifique-se de que a imagem enviada é um cartão de crédito legível e que não há obstruções nos dados.")
        return

    # 1. Verifica Expiração (Prioridade de Segurança)
    if card.is_expired:
        st.error("❌ Cartão Reprovado: Data de Validade Expirada")
        st.markdown(f"<h2 style='color: #c0392b;'>Expirado ({card.expiry_date})</h2>", unsafe_allow_html=True)
        st.info("**Ação recomendada:** Solicite um novo cartão ao titular.")
        
    # 2. Validação de Checksum e Campos
    elif card.is_valid_for_business:
        st.success("✅ Cartão validado com sucesso!")
        st.markdown("<h2 style='color: #27ae60;'>Aprovado</h2>", unsafe_allow_html=True)
        
        col1, col2, col3 = st.columns(3)
        col1.metric("👤 Titular", card.card_name or "N/A")
        col2.metric("🏦 Banco", card.bank_name or "Não Identificado")
        col3.metric("🗓️ Validade", card.expiry_date or "N/A")
        st.info(f"💳 Cartão Final: **{card.masked_number}**")
    
    else:
        st.error("❌ Cartão rejeitado pelo sistema")
        st.markdown("<h2 style='color: #c0392b;'>Reprovado</h2>", unsafe_allow_html=True)
        
        if card.card_number and not card.is_luhn_valid:
            st.warning("⚠️ **Erro de Integridade de Dados (OCR)**")
            st.info("Inconsistência no número extraído. Pode ser erro de leitura técnica.")
        else:
            missing_fields = []
            if not card.card_name: missing_fields.append("Nome")
            if not card.card_number: missing_fields.append("Número")
            if not card.expiry_date: missing_fields.append("Validade")
            
            st.warning("**Motivo:** Campos obrigatórios ausentes")
            for field in missing_fields:
                st.markdown(f"- ❌ {field}")
            st.info("**Recomendação:** Tente reenviar uma foto mais nítida do cartão.")
    
    with st.expander("🔍 Ver dados brutos (JSON)"):
        st.json(card.model_dump())


def render_sidebar():
    with st.sidebar:
        st.title("⚙️ Configurações")
        st.info("Envie a imagem do cartão para análise.")
        
        file = st.file_uploader("Escolha a imagem", type=ALLOWED_FILE_TYPES)

        st.divider()
        with st.expander("ℹ️ Como funciona"):
            st.markdown("""
                Este sistema utiliza **Inteligência Artificial (Azure)** para extrair e validar dados de cartões de crédito.
                
                **🔎 Processo:**
                1. **Upload**: A imagem é enviada com segurança para o *Azure Blob Storage*.
                2. **Extração**: O *Azure Document Intelligence* identifica os campos.
                3. **Validação**: Aplicamos regras de negócio e o **Algoritmo de Luhn** para garantir a integridade.
                
                **🛡️ Segurança:**
                Os dados são mascarados em logs e na interface para garantir a proteção de PII.
            """)
        
        return file


def configure_interface():
    st.set_page_config(page_title="Anti-Fraude AI", page_icon="🛡️", layout="wide")
    init_session_state()
    
    st.title("🛡️ Sistema Anti-Fraude de Cartões de Crédito")
    st.markdown("*Powered by Azure Document Intelligence*")
    st.divider()

    uploaded_file = render_sidebar()
    
    if uploaded_file:
        process_new_upload(uploaded_file)
        col1, col2 = st.columns(2)
        with col1:
            st.subheader("📸 Visualização")
            if st.session_state.blob_url:
                st.image(st.session_state.blob_url, width="stretch")
        with col2:
            st.subheader("📊 Resultado")
            if st.session_state.analysis_error:
                st.error(st.session_state.analysis_error)
            elif st.session_state.current_file_id:
                show_card_validation_result(st.session_state.analysis_result)

    # Rodapé de atribuição
    st.divider()
    st.markdown(
        "Developed by **Caio Cesar** | "
        "[GitHub](https://github.com/caiocesarti/)"
    )




if __name__ == "__main__":
    configure_interface()