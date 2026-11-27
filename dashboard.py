import streamlit as st
import sqlite3
import pandas as pd
from pathlib import Path

# Page configuration
st.set_page_config(
    page_title="IBVAP Dashboard",
    page_icon="🛡️",
    layout="wide"
)

# Database connection
DB_PATH = Path(__file__).with_name("ibvap.db")



def load_alerts():
    conn = sqlite3.connect(DB_PATH)

    cursor = conn.cursor()

    # Create alerts table if it does not exist
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS alerts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            object_name TEXT,
            tracking_id INTEGER,
            event TEXT,
            timestamp TEXT,
            severity TEXT
        )
    """)

    # Check whether severity column exists
    columns = [
        row[1] for row in cursor.execute(
            "PRAGMA table_info(alerts)"
        ).fetchall()
    ]

    if "severity" not in columns:
        cursor.execute(
            "ALTER TABLE alerts ADD COLUMN severity TEXT"
        )

    conn.commit()

    df = pd.read_sql_query(
        "SELECT * FROM alerts ORDER BY id DESC",
        conn
    )

    conn.close()

    return df



# Dashboard heading
st.title("🛡️ IBVAP")
st.subheader("Intelligent Border Video Analytics Platform")

st.caption(
    "AI-powered Border Surveillance and Restricted Zone Monitoring"
)

st.markdown("---")

# Load database records
df = load_alerts()

# Refresh button
if st.button("🔄 Refresh Dashboard"):
    st.rerun()

# Calculate statistics
total_alerts = len(df)

if total_alerts > 0:
    persons = (df["object_name"] == "person").sum()

    vehicles = df["object_name"].isin(
        ["car", "motorcycle", "bus", "truck"]
    ).sum()
else:
    persons = 0
    vehicles = 0

# Display metrics
col1, col2, col3 = st.columns(3)

col1.metric("Total Intrusion Alerts", total_alerts)
col2.metric("Person Alerts", int(persons))
col3.metric("Vehicle Alerts", int(vehicles))

st.markdown("---")

# Alert statistics
st.subheader("📊 Object-wise Alert Statistics")

if not df.empty:
    object_counts = df["object_name"].value_counts()
    st.bar_chart(object_counts)

    st.markdown("---")

    # Recent alerts
    st.subheader("🚨 Recent Intrusion Events")

    st.dataframe(
        df[[
            "id",
            "object_name",
            "tracking_id",
            "event",
            "timestamp"
        ]],
        use_container_width=True,
        hide_index=True
    )

else:
    st.info("No intrusion alerts found. Run the surveillance system first.")

st.markdown("---")
st.markdown("---")
st.subheader("📸 Alert Evidence Gallery")

OUTPUT_DIR = Path(__file__).parent / "outputs"

screenshots = sorted(
    OUTPUT_DIR.glob("alert_*.jpg"),
    key=lambda x: x.stat().st_mtime,
    reverse=True
)

if screenshots:
    st.write(f"Total Evidence Images: {len(screenshots)}")

    cols = st.columns(3)

    for index, screenshot in enumerate(screenshots[:12]):
        with cols[index % 3]:
            st.image(
                str(screenshot),
                caption=screenshot.name,
                use_container_width=True
            )
else:
    st.info("No alert screenshots available yet.")
st.caption("IBVAP | AI-Powered Intelligent Surveillance Prototype")

st.markdown("---")
st.subheader("📥 Download Alert Report")

conn = sqlite3.connect(DB_PATH)

report_df = pd.read_sql_query(
    "SELECT * FROM alerts ORDER BY id DESC",
    conn
)

conn.close()

csv_data = report_df.to_csv(index=False).encode("utf-8")

st.download_button(
    label="Download Alerts CSV",
    data=csv_data,
    file_name="IBVAP_Alert_Report.csv",
    mime="text/csv"
)
st.markdown("---")
st.subheader("📊 Intrusion Analytics")

if not report_df.empty:

    chart_data = report_df["object_name"].value_counts()

    st.bar_chart(chart_data)

    st.subheader("Object-wise Alert Distribution")

    st.dataframe(
        chart_data.reset_index().rename(
            columns={
                "index": "Object",
                "object_name": "Alert Count"
            }
        ),
        use_container_width=True
    )

else:
    st.info("No alert data available for analytics.")

    st.markdown("---")
st.subheader("🔍 Filter Intrusion Alerts")

if not report_df.empty:

    object_options = ["All"] + sorted(
        report_df["object_name"].dropna().unique().tolist()
    )

    selected_object = st.selectbox(
        "Select Object Type",
        object_options
    )

    if selected_object == "All":
        filtered_df = report_df
    else:
        filtered_df = report_df[
            report_df["object_name"] == selected_object
        ]

    st.write(f"Showing {len(filtered_df)} alerts")

    st.dataframe(
        filtered_df,
        use_container_width=True
    )

else:
    st.info("No alerts available to filter.")

    st.markdown("---")
st.subheader("🚨 Alert Severity Overview")

if not report_df.empty:

    high_alerts = len(
        report_df[report_df["severity"] == "HIGH"]
    )

    medium_alerts = len(
        report_df[report_df["severity"] == "MEDIUM"]
    )

    col1, col2 = st.columns(2)

    with col1:
        st.metric("🔴 High Priority Alerts", high_alerts)

    with col2:
        st.metric("🟠 Medium Priority Alerts", medium_alerts)

else:
    st.info("No severity data available.")

st.markdown("""
<style>
.main {
    background-color: #0e1117;
}
h1, h2, h3 {
    color: #ffffff;
}
div[data-testid="stMetric"] {
    background-color: #1c2333;
    padding: 20px;
    border-radius: 12px;
    border: 1px solid #39445c;
}
</style>
""", unsafe_allow_html=True)   