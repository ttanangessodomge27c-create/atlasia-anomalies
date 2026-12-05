import streamlit as st
import pandas as pd
from groq import Groq

# --- CONFIGURATION DE LA PAGE ---
st.set_page_config(page_title="Atlasia - Détecteur d'anomalies", page_icon="🔍", layout="wide")

# --- STYLE CSS PERSONNALISÉ (Pour faire joli) ---
st.markdown("""
    <style>
    .main { background-color: #f8f9fa; }
    .stMetric { background-color: #ffffff; padding: 15px; border-radius: 10px; box-shadow: 0 2px 4px rgba(0,0,0,0.05); }
    .stTabs [data-baseweb="tab-list"] { gap: 24px; }
    .stTabs [data-baseweb="tab"] { height: 50px; white-space: pre-wrap; background-color: transparent; border-radius: 4px; padding: 10px 16px; }
    </style>
""", unsafe_allow_html=True)

st.title("🔍 Atlasia : Détecteur d'anomalies")
st.markdown("Solution d'audit interne assistée par IA pour le contrôle de gestion.")

# --- GESTION DE LA CLÉ API (Secrets Streamlit) ---
try:
    api_key = st.secrets["GROQ_API_KEY"]
except:
    # Fallback si la clé n'est pas dans les secrets (utile pour tester en local)
    api_key = st.sidebar.text_input("Clé API Groq (gsk_...)", type="password")

# --- INITIALISATION DE LA MEMOIRE ---
if "messages" not in st.session_state:
    st.session_state.messages = []
if "anomalies_df" not in st.session_state:
    st.session_state.anomalies_df = None

# --- FONCTION DE DETECTION ---
def detect_anomalies(df):
    anomalies = []
    # R1: Doublons -> Priorité P1 (Critique)
    doublons = df[df.duplicated(subset=['Invoice_No', 'Amount', 'Cost_Centre', 'Posting_Date'], keep=False)]
    for idx, row in doublons.iterrows():
        anomalies.append({"Priorité": "P1 (Critique)", "Index": idx, "Facture": row['Invoice_No'], "Montant": row['Amount'], "Règle": "R1 - Doublon", "Motif": "Facture en double"})
    
    # R2: Montant >= 50000 sans appro -> Priorité P2 (À vérifier)
    sans_appro = df[(df['Amount'] >= 50000) & (df['Approved_By'].isna() | (df['Approved_By'] == ''))]
    for idx, row in sans_appro.iterrows():
        anomalies.append({"Priorité": "P2 (À vérifier)", "Index": idx, "Facture": row['Invoice_No'], "Montant": row['Amount'], "Règle": "R2 - Approbation", "Motif": "> 50 000 sans approbateur"})
    
    # R7: Montant négatif -> Priorité P1 (Critique)
    negatifs = df[df['Amount'] < 0]
    for idx, row in negatifs.iterrows():
        anomalies.append({"Priorité": "P1 (Critique)", "Index": idx, "Facture": row['Invoice_No'], "Montant": row['Amount'], "Règle": "R7 - Montant négatif", "Motif": "Montant inférieur à zéro"})
    
    # Créer le tableau et le TRIER par Priorité (P1 en premier, puis P2)
    df_final = pd.DataFrame(anomalies)
    if not df_final.empty:
        # On trie pour que les P1 soient tout en haut
        df_final = df_final.sort_values(by="Priorité") 
    
    return df_final

# --- INTERFACE PRINCIPALE ---
uploaded_file = st.file_uploader("📂 Déposez le fichier Grand Livre (Excel)", type=["xlsx"])

if uploaded_file is not None:
    try:
        df = pd.read_excel(uploaded_file, sheet_name='General_Ledger')
        
        with st.spinner("L'agent analyse les données..."):
            df_anomalies = detect_anomalies(df)
            st.session_state.anomalies_df = df_anomalies
        
        st.success(f"✅ Analyse terminée : {len(df)} lignes traitées.")
        
        # --- CRÉATION DES ONGLETS ---
        tab1, tab2, tab3 = st.tabs(["📈 Vue d'ensemble", "📋 Détail des Anomalies", "💬 Assistant IA"])
        
                with tab1:
            st.subheader("Indicateurs Clés")
            col1, col2, col3 = st.columns(3)
            total_anomalies = len(df_anomalies)
            p1_count = len(df_anomalies[df_anomalies['Priorité'].str.contains("P1")]) if total_anomalies > 0 else 0
            p2_count = len(df_anomalies[df_anomalies['Priorité'].str.contains("P2")]) if total_anomalies > 0 else 0
            
            col1.metric("Total Anomalies", total_anomalies)
            col2.metric("🔴 Alertes Critiques (P1)", p1_count)
            col3.metric("🟠 À vérifier (P2)", p2_count)
            
            if total_anomalies > 0:
                st.subheader("Répartition par type de règle")
                chart_data = df_anomalies['Règle'].value_counts()
                st.bar_chart(chart_data)

        with tab2:
            st.subheader("Liste des écritures suspectes")
            st.dataframe(df_anomalies, use_container_width=True)
            
            csv = df_anomalies.to_csv(index=False).encode('utf-8')
            st.download_button("📥 Télécharger le rapport (CSV)", data=csv, file_name="anomalies.csv", mime="text/csv")

        with tab3:
            st.subheader("Posez vos questions à l'Agent")
            
            # Affichage de l'historique
            for message in st.session_state.messages:
                with st.chat_message(message["role"]):
                    st.markdown(message["content"])
            
            if prompt := st.chat_input("Ex: Résume-moi les anomalies trouvées"):
                if not api_key:
                    st.error("Clé API manquante. Veuillez configurer les secrets Streamlit.")
                else:
                    st.session_state.messages.append({"role": "user", "content": prompt})
                    with st.chat_message("user"):
                        st.markdown(prompt)
                        
                    contexte = df_anomalies.head(20).to_string() if not df_anomalies.empty else "Aucune anomalie trouvée."
                    
                    with st.chat_message("assistant"):
                        with st.spinner("L'agent réfléchit..."):
                            try:
                                client = Groq(api_key=api_key)
                                chat_completion = client.chat.completions.create(
                                    messages=[
                                        {"role": "system", "content": f"Tu es un contrôleur de gestion. Voici les anomalies trouvées :\n{contexte}\nRéponds aux questions de manière professionnelle et concise."},
                                        {"role": "user", "content": prompt}
                                    ],
                                    model="openai/gpt-oss-20b",
                                )
                                reponse = chat_completion.choices[0].message.content
                                st.markdown(reponse)
                                st.session_state.messages.append({"role": "assistant", "content": reponse})
                            except Exception as e:
                                st.error(f"Erreur : {e}")
                                
    except Exception as e:
        st.error(f"Erreur lors de la lecture du fichier : {e}")
else:
    st.info("👆 En attente du fichier Excel pour démarrer l'analyse.")
