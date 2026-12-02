import streamlit as st
import pandas as pd
from groq import Groq

# --- CONFIGURATION DE LA PAGE ---
st.set_page_config(page_title="Atlasia - Contrôleur A1", page_icon="🤖", layout="wide")
st.title("🤖 Agent IA - Détection d'anomalies Atlasia")
st.markdown("Déposez le grand livre, l'agent applique les règles de contrôle et répond à vos questions.")

# --- CONNEXION A L'IA (Groq) ---
# L'utilisateur devra entrer sa clé API dans la barre latérale
with st.sidebar:
    st.header("Paramètres de l'Agent")
    #api_key = st.text_input("Entrez votre clé API Groq (gsk_...)", type="password")
    api_key = st.secrets["GROQ_API_KEY"]
    st.markdown("[Obtenir une clé gratuite ici](https://console.groq.com/)")

# --- INITIALISATION DE LA MEMOIRE DU CHAT ---
if "messages" not in st.session_state:
    st.session_state.messages = []
if "anomalies_df" not in st.session_state:
    st.session_state.anomalies_df = None

# --- FONCTION DE DETECTION DES ANOMALIES ---
def detect_anomalies(df):
    anomalies = []
    # R1: Doublons exacts (même Invoice_No, Amount, Cost_Centre, Posting_Date)
    doublons = df[df.duplicated(subset=['Invoice_No', 'Amount', 'Cost_Centre', 'Posting_Date'], keep=False)]
    for idx, row in doublons.iterrows():
        anomalies.append({"Index": idx, "Facture": row['Invoice_No'], "Montant": row['Amount'], "Règle": "R1 - Doublon", "Motif": "Facture en double"})
    
    # R2: Montant >= 50000 et Approved_By vide
    sans_appro = df[(df['Amount'] >= 50000) & (df['Approved_By'].isna() | (df['Approved_By'] == ''))]
    for idx, row in sans_appro.iterrows():
        anomalies.append({"Index": idx, "Facture": row['Invoice_No'], "Montant": row['Amount'], "Règle": "R2 - Approbation", "Motif": "> 50 000 sans approbateur"})

    # R7: Montant négatif
    negatifs = df[df['Amount'] < 0]
    for idx, row in negatifs.iterrows():
        anomalies.append({"Index": idx, "Facture": row['Invoice_No'], "Montant": row['Amount'], "Règle": "R7 - Montant négatif", "Motif": "Montant inférieur à zéro"})

    return pd.DataFrame(anomalies)

# --- INTERFACE PRINCIPALE ---
uploaded_file = st.file_uploader("Chargez le fichier Excel (Atlasia_Dataset.xlsx)", type=["xlsx"])

if uploaded_file is not None:
    try:
        df = pd.read_excel(uploaded_file, sheet_name='General_Ledger')
        st.success(f"Fichier chargé avec succès ! ({len(df)} lignes analysées).")
        
        # Lancer la détection
        with st.spinner("L'agent analyse les données..."):
            df_anomalies = detect_anomalies(df)
            st.session_state.anomalies_df = df_anomalies
        
        st.subheader("📊 Résultats de l'audit")
        st.dataframe(df_anomalies, use_container_width=True)
        
        # Bouton de téléchargement
        csv = df_anomalies.to_csv(index=False).encode('utf-8')
        st.download_button("📥 Télécharger les résultats (CSV)", data=csv, file_name="anomalies.csv", mime="text/csv")
        
    except Exception as e:
        st.error(f"Erreur lors de la lecture du fichier : {e}")

# --- ZONE DE CHAT AVEC L'IA ---
st.divider()
st.subheader("💬 Discuter avec l'Agent")

# Afficher l'historique des messages
for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

# Zone de saisie du chat
if prompt := st.chat_input("Posez une question sur les anomalies (ex: 'Résume-moi les problèmes')"):
    if not api_key:
        st.warning("Veuillez entrer votre clé API Groq dans la barre latérale pour discuter avec l'IA.")
    elif st.session_state.anomalies_df is None:
        st.warning("Veuillez d'abord charger un fichier Excel pour que l'agent puisse l'analyser.")
    else:
        # Ajouter la question de l'utilisateur
        st.session_state.messages.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)
            
        # Préparer le contexte pour l'IA
        contexte = st.session_state.anomalies_df.head(20).to_string() # On envoie les 20 premières anomalies pour ne pas dépasser la limite
        
        # Appeler l'IA
        with st.chat_message("assistant"):
            with st.spinner("L'agent réfléchit..."):
                try:
                    client = Groq(api_key=api_key)
                    chat_completion = client.chat.completions.create(
                        messages=[
                            {"role": "system", "content": f"Tu es un contrôleur de gestion. Voici les anomalies trouvées dans le fichier Excel :\n{contexte}\nRéponds aux questions de l'utilisateur en te basant sur ces données."},
                            {"role": "user", "content": prompt}
                        ],
                        model="openai/gpt-oss-20b",
                    )
                    reponse = chat_completion.choices[0].message.content
                    st.markdown(reponse)
                    st.session_state.messages.append({"role": "assistant", "content": reponse})
                except Exception as e:
                    st.error(f"Erreur avec l'IA : {e}")
