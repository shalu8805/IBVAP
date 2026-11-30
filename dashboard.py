import streamlit as st
import json
import time
from pathlib import Path
STATUS_FILE = Path(__file__).with_name("monitoring_status.json")
from streamlit_autorefresh import st_autorefresh
import sqlite3
import pandas as pd
from pathlib import Path
import os
from supabase import create_client
from dotenv import load_dotenv


# Auto-refresh temporarily disabled for testing
st_autorefresh(
    interval=30000,
    key="ibvap_refresh"
)


# Page configuration
st.set_page_config(
    page_title="IBVAP Dashboard",
    page_icon="🛡️",
    layout="wide"
)

# Database connection
DB_PATH = Path(__file__).with_name("ibvap.db")

# Supabase Cloud Database Connection

load_dotenv()

# Load credentials from Streamlit Cloud or local .env
try:
    SUPABASE_URL = st.secrets["SUPABASE_URL"]
    SUPABASE_KEY = st.secrets["SUPABASE_KEY"]
except (FileNotFoundError, KeyError):
    SUPABASE_URL = os.getenv("SUPABASE_URL")
    SUPABASE_KEY = os.getenv("SUPABASE_KEY")

if not SUPABASE_URL or not SUPABASE_KEY:
    st.error("Supabase credentials are missing!")
    st.stop()

supabase = create_client(SUPABASE_URL, SUPABASE_KEY)

def load_alerts():
    try:
        response = (
            supabase.table("alerts")
            .select("*")
            .order("id", desc=True)
            .execute()
        )

        df = pd.DataFrame(response.data)

        return df

    except Exception as e:
        st.error(f"Supabase Data Error: {e}")
        return pd.DataFrame()


# Dashboard heading
st.title("🛡️ IBVAP")


# Live Monitoring Status - Supabase
st.subheader("Live Monitoring Status")

try:
    response = (
        supabase.table("monitoring_status")
        .select("*")
        .eq("id", 1)
        .limit(1)
        .execute()
    )

    if response.data:
        status_data = response.data[0]

        if status_data["status"] == "RUNNING":
            st.success("🟢 SYSTEM RUNNING")
        else:
            st.error("🔴 SYSTEM STOPPED")

    else:
        st.warning("Monitoring status not available yet.")

except Exception as e:
    st.error(f"Status Fetch Error: {e}")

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


# Supabase Cloud Evidence Gallery with Pagination

try:
    bucket = supabase.storage.from_("ibvap-screenshots")

    all_files = []
    limit = 500
    offset = 0

    while True:
        batch = bucket.list(
            path="",
            options={
                "limit": limit,
                "offset": offset
            }
        )

        if not batch:
            break

        all_files.extend(batch)

        if len(batch) < limit:
            break

        offset += limit

    screenshots = sorted(
        [
            file["name"]
            for file in all_files
            if file["name"].lower().endswith(
                (".jpg", ".jpeg", ".png")
            )
        ],
        reverse=True
    )

    if screenshots:

        # Video-wise Evidence Filter
        video_options = ["All Videos"] + sorted(set(
            filename.split("_alert_")[0]
            for filename in screenshots
            if "_alert_" in filename
        ))

        selected_video = st.selectbox(
            "🎥 Filter Evidence by Video",
            video_options
        )

        if selected_video != "All Videos":
            screenshots = [
                filename for filename in screenshots
                if filename.startswith(selected_video + "_alert_")
            ]

        if screenshots:

            st.write(f"Total Evidence Images: {len(screenshots)}")

            images_per_page = 500

            total_pages = (
                (len(screenshots) - 1) // images_per_page
            ) + 1

            page = st.number_input(
                "Gallery Page",
                min_value=1,
                max_value=total_pages,
                value=1,
                step=1
            )

            start = (page - 1) * images_per_page
            end = start + images_per_page

            page_images = screenshots[start:end]

            st.write(
                f"Showing {start + 1}–"
                f"{min(end, len(screenshots))} "
                f"of {len(screenshots)} images"
            )

            cols = st.columns(3)

            for index, filename in enumerate(page_images):

                image_url = bucket.get_public_url(filename)

                with cols[index % 3]:
                    st.image(
                        image_url,
                        caption=filename,
                        use_container_width=True
                    )

        else:
            st.info("No evidence images found for this video.")

    else:
        st.info("No alert screenshots available yet.")

except Exception as e:
    st.error(f"Evidence Gallery Error: {e}")

st.caption("IBVAP | AI-Powered Intelligent Surveillance Prototype")

st.markdown("---")
st.subheader("📥 Download Alert Report")

# Generate report from Supabase data
report_df = load_alerts()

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