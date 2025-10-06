
import streamlit as st
import sqlite3, os, uuid, datetime
from werkzeug.utils import secure_filename

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")
DB_PATH = os.path.join(BASE_DIR, "files.db")
os.makedirs(UPLOAD_DIR, exist_ok=True)

def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('''
    CREATE TABLE IF NOT EXISTS files (
        id TEXT PRIMARY KEY,
        filename TEXT,
        stored_path TEXT,
        token TEXT,
        expires_at TEXT,
        max_downloads INTEGER,
        downloaded INTEGER,
        created_at TEXT
    )
    ''')
    conn.commit()
    conn.close()

def save_file(uploaded_file, hours_valid=24, max_downloads=1):
    init_db()
    file_id = str(uuid.uuid4())
    token = uuid.uuid4().hex
    filename = secure_filename(uploaded_file.name)
    stored_path = os.path.join(UPLOAD_DIR, f"{file_id}__{filename}")
    with open(stored_path, "wb") as f:
        f.write(uploaded_file.getbuffer())
    expires_at = (datetime.datetime.utcnow() + datetime.timedelta(hours=hours_valid)).isoformat()
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('INSERT INTO files (id, filename, stored_path, token, expires_at, max_downloads, downloaded, created_at) VALUES (?,?,?,?,?,?,?,?)',
              (file_id, filename, stored_path, token, expires_at, max_downloads, 0, datetime.datetime.utcnow().isoformat()))
    conn.commit()
    conn.close()
    return file_id, token, expires_at

def validate_and_get_file(file_id, token):
    init_db()
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('SELECT filename, stored_path, token, expires_at, max_downloads, downloaded FROM files WHERE id=?', (file_id,))
    row = c.fetchone()
    conn.close()
    if not row:
        return None, "not_found"
    filename, stored_path, real_token, expires_at, max_downloads, downloaded = row
    now = datetime.datetime.utcnow()
    exp = datetime.datetime.fromisoformat(expires_at)
    if now > exp:
        return None, "expired"
    if token != real_token:
        return None, "invalid_token"
    if downloaded >= max_downloads:
        return None, "download_limit"
    return {"filename": filename, "stored_path": stored_path}, None

def mark_downloaded(file_id):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('UPDATE files SET downloaded = downloaded + 1 WHERE id=?', (file_id,))
    conn.commit()
    conn.close()

st.set_page_config(page_title="Encrypted File Sharing — Streamlit", layout="centered")
st.title("Encrypted File Sharing — Streamlit version")

menu = st.sidebar.selectbox("Go to", ["Upload file", "Download (by token)", "Admin — files list", "About"])

if menu == "Upload file":
    st.header("Upload file and generate secure token")
    uploaded = st.file_uploader("Choose a file to upload", accept_multiple_files=False)
    hours = st.number_input("Valid for how many hours (UTC)", min_value=1, max_value=24*365, value=24)
    max_dl = st.number_input("Max downloads", min_value=1, max_value=1000, value=1)
    if uploaded is not None:
        if st.button("Save and generate token"):
            file_id, token, expires_at = save_file(uploaded, hours_valid=hours, max_downloads=max_dl)
            st.success("File saved.")
            st.write("File ID:", file_id)
            st.write("Token:", token)
            st.write("Expires at (UTC):", expires_at)
            st.info("Keep the File ID and Token safe. Use them in the Download page to retrieve the file.")

elif menu == "Download (by token)":
    st.header("Download a file using File ID and Token")
    file_id = st.text_input("File ID")
    token = st.text_input("Token", type="password")
    if st.button("Validate and get download"):
        info, err = validate_and_get_file(file_id.strip(), token.strip())
        if err:
            if err == "not_found":
                st.error("File not found.")
            elif err == "expired":
                st.error("Link expired.")
            elif err == "invalid_token":
                st.error("Invalid token.")
            elif err == "download_limit":
                st.error("Download limit reached.")
            else:
                st.error("Unknown error.")
        else:
            with open(info["stored_path"], "rb") as f:
                data = f.read()
            st.download_button("Download file", data=data, file_name=info["filename"])
            # mark downloaded after user clicks; best-effort: mark now
            mark_downloaded(file_id)

elif menu == "Admin — files list":
    st.header("Files in database")
    init_db()
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('SELECT id, filename, token, expires_at, max_downloads, downloaded, created_at FROM files ORDER BY created_at DESC')
    rows = c.fetchall()
    conn.close()
    if not rows:
        st.info("No files yet.")
    else:
        import pandas as pd
        df = pd.DataFrame(rows, columns=["id","filename","token","expires_at","max_downloads","downloaded","created_at"])
        st.dataframe(df)

else:
    st.header("About")
    st.write("This Streamlit app is a conversion from a Flask-based encrypted file sharing prototype.")
    st.write("It stores files in an 'uploads' folder and metadata in a SQLite database (files.db).")
    st.write("All times are handled in UTC. This app is a best-effort conversion for local or single-server usage.")
