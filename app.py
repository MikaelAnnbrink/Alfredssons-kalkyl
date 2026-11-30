import re
from collections import defaultdict
import pandas as pd
import streamlit as st
import pdfplumber

st.set_page_config(page_title="Alfredssons PDF-kostnad", layout="wide")
st.title("Alfredssons – PDF-kostnad")
st.write("Droppa PDF-orderfiler för att räkna antal, kostnad per format, totalsumma och KRISTALL-tillägg.")

KRISTALL_FEE = 1600
DEFAULT_PRICES = {
    "50x70 - FOTOGRAFISKA": 5.3,
    "40x50 - FOTOGRAFISKA": 5.3,
    "30x40 - FOTOGRAFISKA": 3.2,
    "21x30 - FOTOGRAFISKA": 2.7,
    "50x70 - KRISTALL": 7.0,
    "40x50 - KRISTALL": 7.0,
    "30x40 - KRISTALL": 4.0,
    "21x30 - KRISTALL": 2.75,
    "21x30 - KUNSKAPSTAVLAN": 2.0,
    "15x21 - KUNSKAPSTAVLAN": 2.0,
    "50x70 - KUNSKAPSTAVLAN": 4.0,
    "30x40 - KUNSKAPSTAVLAN": 4.0,
    "40x50 - KUNSKAPSSKOLAN": 4.0,
}


def load_prices(upload):
    if upload is None:
        return DEFAULT_PRICES.copy()
    df = pd.read_excel(upload)
    prices = {}
    for _, row in df.iterrows():
        product = str(row.iloc[0]).strip()
        price = float(row.iloc[1])
        if product and product.lower() != "nan":
            prices[product] = price
    return prices


def category_from_filename(name):
    upper = name.upper()
    if "KRISTALL" in upper:
        return "KRISTALL"
    if "FOTOGRAFISKA" in upper:
        return "FOTOGRAFISKA"
    if "KUNSKAPSTAVLAN" in upper:
        return "KUNSKAPSTAVLAN"
    if "KUNSKAPSSKOLAN" in upper:
        return "KUNSKAPSSKOLAN"
    return None


def pdf_text(file):
    file.seek(0)
    with pdfplumber.open(file) as pdf:
        return "\n".join(page.extract_text() or "" for page in pdf.pages)


def parse_counts(text):
    # Match lines like: 50x70_ob total prints: 20 or 30x40_ob total prints: 6
    found = {}
    for line in text.splitlines():
        m = re.search(r"(\d{2,3}\s*[xX×]\s*\d{2,3})\s*[^\n]*?total\s+prints\s*:\s*(\d+)", line, re.I)
        if m:
            fmt = re.sub(r"\s+", "", m.group(1)).replace("X", "x").replace("×", "x")
            found[fmt] = found.get(fmt, 0) + int(m.group(2))
    return found


prices_file = st.file_uploader("(Valfritt) Ladda upp aktuell prislista Excel", type=["xlsx"])
try:
    prices = load_prices(prices_file)
except Exception as e:
    st.error(f"Kunde inte läsa prislistan: {e}")
    st.stop()

pdfs = st.file_uploader("Lägg PDF-orderfiler här", type=["pdf"], accept_multiple_files=True)
if not pdfs:
    st.info("Ladda upp en eller flera PDF-filer för att börja.")
    st.stop()

rows = []
unknown = []
kristall_files = 0
for pdf in pdfs:
    filename = pdf.name
    category = category_from_filename(filename)
    text = pdf_text(pdf)
    counts = parse_counts(text)
    if "KRISTALL" in filename.upper():
        kristall_files += 1
    if not counts:
        unknown.append((filename, "Hittade inga format under 'Antal per format'."))
        continue
    if category is None:
        unknown.append((filename, "Produktkategori kunde inte utläsas från filnamnet."))
    for fmt, qty in counts.items():
        price_key = f"{fmt} - {category}" if category else None
        unit_price = prices.get(price_key) if price_key else None
        rows.append({"Fil": filename, "Kategori": category or "OKÄND", "Format": fmt, "Antal": qty,
                    "Styckpris (kr)": unit_price, "Kostnad (kr)": qty * unit_price if unit_price is not None else None})

if rows:
    detail = pd.DataFrame(rows)
    st.subheader("Specifikation")
    st.dataframe(detail, use_container_width=True, hide_index=True)
    priced = detail[detail["Kostnad (kr)"].notna()]
    print_total = priced["Kostnad (kr)"].sum()
    unpriced = detail[detail["Kostnad (kr)"].isna()]
    kristall_cost = kristall_files * KRISTALL_FEE
    total_qty = detail["Antal"].sum()
    a, b, c = st.columns(3)
    a.metric("Totalt antal prints", f"{total_qty:,}".replace(",", " "))
    b.metric("Printkostnad", f"{print_total:,.2f} kr".replace(",", " "))
    c.metric("KRISTALL-tillägg", f"{kristall_files} filer × {KRISTALL_FEE:,} kr = {kristall_cost:,} kr".replace(",", " "))
    st.markdown(f"## Total kostnad: **{print_total + kristall_cost:,.2f} kr**".replace(",", " "))
    st.subheader("Summering per format och kategori")
    summary = detail.groupby(["Kategori", "Format"], dropna=False).agg(Antal=("Antal", "sum"), Kostnad=("Kostnad (kr)", "sum")).reset_index()
    st.dataframe(summary, use_container_width=True, hide_index=True)
    if not unpriced.empty:
        st.warning("En eller flera rader saknar pris. Kontrollera kategori eller prislista.")
        st.dataframe(unpriced[["Fil", "Kategori", "Format", "Antal"]], use_container_width=True, hide_index=True)
    csv = detail.to_csv(index=False).encode("utf-8-sig")
    st.download_button("Ladda ner specifikationen som CSV", data=csv, file_name="alfredssons_kostnad.csv", mime="text/csv")
else:
    st.warning("Hittade inga mängder att räkna i PDF-filerna.")

if unknown:
    st.subheader("Filer som behöver kontrolleras")
    for fn, reason in unknown:
        st.warning(f"{fn}: {reason}")

st.caption("KRISTALL-tillägg räknas per PDF-fil där filnamnet innehåller KRISTALL, oavsett antal prints.")
