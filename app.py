import sqlite3, csv, io
from pathlib import Path
from datetime import datetime
import streamlit as st

DB = Path(__file__).with_name("qhse_chemicals.db")
st.set_page_config(page_title="QHSE Chemical Checker", page_icon="🧪", layout="wide")

def conn():
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    return c

def init():
    c = conn()
    c.executescript("""
    CREATE TABLE IF NOT EXISTS chemicals(
      un_number TEXT PRIMARY KEY, name TEXT NOT NULL, cas_number TEXT,
      adr_class TEXT, subsidiary_risk TEXT, packing_group TEXT,
      clp_pictograms TEXT, h_statements TEXT, storage_group TEXT,
      acid INTEGER DEFAULT 0, base INTEGER DEFAULT 0, oxidizer INTEGER DEFAULT 0,
      flammable INTEGER DEFAULT 0, toxic INTEGER DEFAULT 0, water_reactive INTEGER DEFAULT 0,
      notes TEXT, source TEXT, verified_date TEXT
    );
    CREATE TABLE IF NOT EXISTS rules(
      id TEXT PRIMARY KEY, group_a TEXT, group_b TEXT, severity TEXT,
      title TEXT, advice TEXT
    );
    CREATE TABLE IF NOT EXISTS inspections(
      id INTEGER PRIMARY KEY AUTOINCREMENT, created TEXT, location TEXT,
      un_number TEXT, finding TEXT, action TEXT, status TEXT
    );
    """)
    c.commit()
    c.close()

def seed():
    c = conn()
    data = [
      ("1789","HYDROCHLORIC ACID","","8","","II","GHS05;GHS07","H290;H314","ACID",1,0,0,0,0,0,"Demo – verify SDS","DEMO"),
      ("1824","SODIUM HYDROXIDE SOLUTION","","8","","II","GHS05","H290;H314","BASE",0,1,0,0,0,0,"Demo – concentration matters","DEMO"),
      ("1170","ETHANOL","","3","","II","GHS02;GHS07","H225;H319","FLAMMABLE",0,0,0,1,0,0,"Demo – concentration matters","DEMO"),
      ("2014","HYDROGEN PEROXIDE, AQUEOUS SOLUTION","","5.1;8","","II","GHS03;GHS05","H271;H302;H314","OXIDIZER",0,0,1,0,0,0,"Demo – concentration matters","DEMO")
    ]
    for r in data:
        c.execute("""INSERT OR IGNORE INTO chemicals
        (un_number,name,cas_number,adr_class,subsidiary_risk,packing_group,
         clp_pictograms,h_statements,storage_group,acid,base,oxidizer,
         flammable,toxic,water_reactive,notes,source,verified_date)
         VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
         r + (datetime.now().date().isoformat(),))
    rules = [
      ("ACID_BASE","ACID","BASE","RED","Zuur + base","Gescheiden opslag; controleer SDS sectie 7 en 10."),
      ("OX_FLAM","OXIDIZER","FLAMMABLE","RED","Oxiderend + ontvlambaar","Niet samen opslaan zonder specifieke beoordeling."),
      ("OX_TOX","OXIDIZER","TOXIC","ORANGE","Oxiderend + toxisch","Handmatige beoordeling en SDS-controle vereist."),
      ("WATER","WATER_REACTIVE","WATER_REACTIVE","ORANGE","Waterreactieve stoffen","Specifieke compatibiliteitsbeoordeling vereist.")
    ]
    for r in rules:
        c.execute("INSERT OR IGNORE INTO rules VALUES(?,?,?,?,?,?)", r)
    c.commit()
    c.close()

def get(un):
    c = conn()
    r = c.execute("SELECT * FROM chemicals WHERE un_number=?",
                  (un.upper().replace("UN","").strip(),)).fetchone()
    c.close()
    return r

def groups(p):
    mapping = {"acid":"ACID","base":"BASE","oxidizer":"OXIDIZER",
               "flammable":"FLAMMABLE","toxic":"TOXIC","water_reactive":"WATER_REACTIVE"}
    return [mapping[k] for k in mapping if p[k]]

def check(a,b):
    pairs = [(x,y) for x in groups(a) for y in groups(b)]
    pairs += [(y,x) for x in groups(a) for y in groups(b)]
    c = conn()
    found = []
    for x,y in pairs:
        found += c.execute("SELECT * FROM rules WHERE group_a=? AND group_b=?",(x,y)).fetchall()
    c.close()
    seen=set(); unique=[]
    for r in found:
        if r["id"] not in seen:
            unique.append(r); seen.add(r["id"])
    if any(r["severity"]=="RED" for r in unique):
        return "RED", unique
    if unique:
        return "ORANGE", unique
    return "ORANGE", [{
        "title":"Geen specifieke regel gevonden",
        "advice":"Geen automatische vrijgave. Controleer SDS sectie 7 en 10, opslagmatrix en bedrijfsvoorschriften.",
        "severity":"ORANGE"
    }]

init()
seed()

st.title("🧪 QHSE Chemical Checker")
st.caption("QHSE / preventie / milieu – UN • ADR • CLP • opslagcompatibiliteit • inspecties")

menu = st.sidebar.radio("Menu", ["Compatibiliteit","Database","Inspecties","Import / export","Regels & bron"])

if menu == "Compatibiliteit":
    st.header("🔎 Twee producten vergelijken")
    c1,c2=st.columns(2)
    with c1: a_un=st.text_input("Product A – UN-nummer",placeholder="1789")
    with c2: b_un=st.text_input("Product B – UN-nummer",placeholder="1824")
    a=get(a_un) if a_un else None
    b=get(b_un) if b_un else None
    for col,p,label in [(c1,a,"A"),(c2,b,"B")]:
        with col:
            if p:
                st.success(p["name"])
                st.write("ADR:",p["adr_class"],"| PG:",p["packing_group"])
                st.write("CLP:",p["clp_pictograms"] or "-")
                st.write("H-zinnen:",p["h_statements"] or "-")
                st.write("Opslaggroep:",p["storage_group"] or "-")
                st.write("CAS:",p["cas_number"] or "-")
            elif (a_un if label=="A" else b_un):
                st.warning("Niet gevonden in lokale database.")
    if st.button("CHECK COMPATIBILITY",type="primary",use_container_width=True):
        if not a or not b:
            st.error("Gebruik twee bekende UN-nummers of importeer eerst de database.")
        else:
            status, rules = check(a,b)
            if status=="RED": st.error("🔴 NIET SAMEN OPSLAAN")
            else: st.warning("🟠 MANUELE BEOORDELING VEREIST")
            for r in rules:
                st.markdown(f"**{r['title']}** — {r['advice']}")
            st.info("Screeningstool: SDS, opslagmatrix, wettelijke voorschriften en risicoanalyse blijven leidend.")

elif menu == "Database":
    st.header("📦 Chemische database")
    c=conn()
    rows=c.execute("""SELECT un_number,name,cas_number,adr_class,packing_group,
      clp_pictograms,h_statements,storage_group,verified_date,source
      FROM chemicals ORDER BY CAST(un_number AS INTEGER)""").fetchall()
    c.close()
    st.dataframe([dict(r) for r in rows],use_container_width=True,hide_index=True)
    csvdata=io.StringIO()
    if rows:
        w=csv.DictWriter(csvdata,fieldnames=list(dict(rows[0]).keys())); w.writeheader()
        w.writerows([dict(r) for r in rows])
    st.download_button("Download database CSV",csvdata.getvalue(),"chemicals.csv","text/csv")
    st.subheader("Nieuwe stof")
    with st.form("new"):
        u=st.text_input("UN-nummer"); n=st.text_input("Naam"); cas=st.text_input("CAS")
        adr=st.text_input("ADR klasse"); pg=st.text_input("Verpakkingsgroep")
        clp=st.text_input("CLP pictogrammen"); hs=st.text_input("H-zinnen")
        sg=st.text_input("Opslaggroep")
        flags=[st.checkbox(x) for x in ["Zuur","Base","Oxiderend","Ontvlambaar","Toxisch","Waterreactief"]]
        if st.form_submit_button("Opslaan"):
            if not u or not n: st.error("UN-nummer en naam zijn verplicht.")
            else:
                c=conn()
                c.execute("""INSERT OR REPLACE INTO chemicals VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (u.replace("UN","").strip(),n,cas,adr,"",pg,clp,hs,sg,*map(int,flags),
                     "User-added","USER",datetime.now().date().isoformat()))
                c.commit(); c.close(); st.success("Opgeslagen. Herlaad de pagina.")

elif menu == "Inspecties":
    st.header("📋 Warehouse inspectie")
    loc=st.text_input("Locatie / magazijn / rek")
    un=st.text_input("UN-nummer")
    finding=st.text_area("Vaststelling")
    action=st.text_area("Actie / maatregel")
    status=st.selectbox("Status",["Open","Direct gestopt","In behandeling","Gesloten"])
    if st.button("Inspectie opslaan"):
        c=conn()
        c.execute("INSERT INTO inspections(created,location,un_number,finding,action,status) VALUES(?,?,?,?,?,?)",
                  (datetime.now().isoformat(timespec="seconds"),loc,un,finding,action,status))
        c.commit(); c.close(); st.success("Inspectie opgeslagen.")
    c=conn(); rows=c.execute("SELECT * FROM inspections ORDER BY id DESC").fetchall(); c.close()
    st.dataframe([dict(r) for r in rows],use_container_width=True,hide_index=True)

elif menu == "Import / export":
    st.header("📥 Import")
    st.write("CSV: un_number,name,cas_number,adr_class,subsidiary_risk,packing_group,clp_pictograms,h_statements,storage_group,acid,base,oxidizer,flammable,toxic,water_reactive,notes,source")
    up=st.file_uploader("Upload CSV",type=["csv"])
    if up and st.button("Importeer CSV"):
        reader=csv.DictReader(io.StringIO(up.getvalue().decode("utf-8-sig")))
        c=conn(); n=0
        for r in reader:
            vals=[r.get(k,"") for k in ["un_number","name","cas_number","adr_class","subsidiary_risk","packing_group","clp_pictograms","h_statements","storage_group"]]
            vals += [int(r.get(k,"0") or 0) for k in ["acid","base","oxidizer","flammable","toxic","water_reactive"]]
            vals += [r.get("notes",""),r.get("source","IMPORT"),datetime.now().date().isoformat()]
            c.execute("INSERT OR REPLACE INTO chemicals VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",vals); n+=1
        c.commit(); c.close(); st.success(f"{n} records geïmporteerd.")

elif menu == "Regels & bron":
    st.header("⚙️ Compatibility rules")
    c=conn(); rows=c.execute("SELECT * FROM rules ORDER BY id").fetchall(); c.close()
    st.dataframe([dict(r) for r in rows],use_container_width=True,hide_index=True)
    st.markdown("""
**Ontwerp**
1. ADR/UN = transportgegevens.
2. CLP = gevarenclassificatie en etikettering.
3. Opslagcompatibiliteit = aparte chemische/bedrijfsregels.

CLP-pictogrammen alleen bepalen niet of twee producten samen mogen worden opgeslagen.
""")
    st.warning("Voor productie: gebruik actuele officiële gegevens en de SDS van het concrete product, vooral bij mengsels en concentraties.")
