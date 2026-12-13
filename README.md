# Warren's Receiving Record

Upload a supplier order confirmation PDF (an order email saved or printed as a PDF, or a
vendor PDF). The app reads it with OpenRouter, lets you check and correct every line, and
downloads Warren's printable landscape **internal receiving record**.

## What's in this folder

| File | Purpose |
|---|---|
| `app.py` | The web app (Streamlit). |
| `cli.py` | Command-line version for batches: `python cli.py order1.pdf order2.pdf` |
| `receiving/models.py` | Order data model and the review checks (units, subtotal, qty × price). |
| `receiving/extract.py` | Sends the PDF to OpenRouter and validates the JSON it returns. |
| `receiving/pdf_layout.py` | The printable receiving-record layout (same as the Colab version). |
| `tests/` | Offline tests. These need no API key. |
| `.streamlit/secrets.toml.example` | Template for your key and staff password. |

## Keep the API key out of GitHub

The key is **never** in the code. The app reads it from a setting called `OPENROUTER_API_KEY`:

- **Deployed:** paste it into the hosting service's *Secrets* box.
- **On your computer:** copy `.streamlit/secrets.toml.example` to `.streamlit/secrets.toml`
  (or `.env.example` to `.env` for `cli.py`) and fill it in.

`.gitignore` already blocks `secrets.toml` and `.env` from being committed. Set
`APP_PASSWORD` too. Without it, anyone who finds the link can use your OpenRouter credit.

## Put it on GitHub

1. Create a **private** repository on github.com (e.g. `warrens-receiving`).
2. Upload this folder's contents: either drag the files into *Add file → Upload files*,
   or from a terminal:
   ```bash
   git init && git add . && git commit -m "Receiving record web app"
   git branch -M main
   git remote add origin https://github.com/YOUR-ACCOUNT/warrens-receiving.git
   git push -u origin main
   ```
3. Before you push, check that no `secrets.toml` or `.env` appears in the list of files.

## Make it a web app (Streamlit Community Cloud, free)

GitHub stores the code, but it doesn't run Python apps. A host like Streamlit Community Cloud
runs the app straight from your repo:

1. Sign in at share.streamlit.io with your GitHub account.
2. **Create app** → pick the repo, branch `main`, main file `app.py`.
3. Open **Advanced settings → Secrets** and paste:
   ```toml
   OPENROUTER_API_KEY = "sk-or-v1-..."
   APP_PASSWORD = "your-staff-password"
   ```
4. Deploy. Staff open the link, enter the password and upload PDFs. When you push changes
   to GitHub, the app updates automatically.

Other hosts that run Streamlit from GitHub (Render, Railway, Hugging Face Spaces) work the
same way. Start command: `streamlit run app.py --server.port $PORT --server.address 0.0.0.0`.

## Run it on your own computer

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .streamlit/secrets.toml.example .streamlit/secrets.toml   # then edit it
streamlit run app.py
python -m pytest            # optional: offline tests
```

## Using the app

1. Upload the PDF and click **Read order**. If the PDF is a scan or phone photo, turn on
   **Scanned or photo PDF** in the sidebar first.
2. Compare the vendor, order number, delivery date and line items with the PDF. You can edit
   any cell, or add and delete rows. Warnings update as you edit.
3. Download the receiving record PDF (and the JSON if you want an audit copy).

## Troubleshooting

- **401:** the key in Secrets is wrong or was rotated. Paste it without quotes inside the value.
- **402:** add credit to the OpenRouter account.
- **404 / no endpoints:** check the model name, or set `OPENROUTER_MODEL = "openai/gpt-4o-mini"` in Secrets.
- **Blank or missing items:** turn on *Scanned or photo PDF* and click Start over → Read order.
