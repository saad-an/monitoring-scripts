import os
import sys
import csv
import time
import sqlite3
import psutil
from datetime import datetime, timedelta
from fpdf import FPDF
from fpdf.fonts import FontFace
from fpdf.enums import XPos, YPos


# * / ===== / ===== / ===== / ===== / CONSTANTS / ===== / ===== / ===== / ===== /

if getattr(sys, "frozen", False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))

LOG_FOLDER = os.path.join(BASE_DIR, "services_logs")

DB_PATH = os.path.join(LOG_FOLDER, "services_data.db")

LIVE_PDF_PATH = os.path.join(
    LOG_FOLDER, "services_monitor_live.pdf"
)

SERVICES_CSV = os.path.join(BASE_DIR, "services.csv")

CHECK_INTERVAL = 5
CONFIRM_DOWN_SECONDS = 15

REPORT_FORMAT = "%d-%m-%Y %H:%M:%S"

GREEN = "\033[92m"
RED = "\033[91m"
YELLOW = "\033[93m"
RESET = "\033[0m"

STATUS_COLORS = {
    "RUNNING": (0, 225, 0),
    "STOPPED": (220, 0, 0),
    "PAUSED": (180, 150, 0),
    "UNKNOWN": (100, 100, 100),
}


# * / ===== / ===== / ===== / ===== / DATABASE / ===== / ===== / ===== / ===== /

def init_database():
    os.makedirs(LOG_FOLDER, exist_ok=True) # & Creates a database

    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS service_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                service_name TEXT NOT NULL,
                display_name TEXT,
                status TEXT NOT NULL
            )
        """) # & Creates a table for storing services logs

        conn.execute(""" 
            CREATE TABLE IF NOT EXISTS service_downtime (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                service_name TEXT NOT NULL,
                display_name TEXT,
                down_since TEXT NOT NULL,
                up_since TEXT NOT NULL,
                downtime_seconds INTEGER NOT NULL
            )
        """) # & Creates a table for storing downtime logs

        conn.execute("""
            CREATE TABLE IF NOT EXISTS active_downtime (
                service_name TEXT PRIMARY KEY,
                display_name TEXT,
                down_since TEXT NOT NULL
            )
        """) # & Creates a table for storing active downtimes


def load_history(): # & Loads previous data from database
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row

        rows = conn.execute("""
            SELECT *
            FROM service_history
            ORDER BY id
        """).fetchall()

    return [dict(row) for row in rows]


def load_active_downtime(): # & Loads active downtimes from database
    with sqlite3.connect(DB_PATH) as conn:
        rows = conn.execute("""
            SELECT service_name, display_name, down_since
            FROM active_downtime
        """).fetchall()

    return {
        row[0]: {
            "display_name": row[1],
            "down_since": row[2]
        }
        for row in rows
    }


def get_reporting_window(): # & Gets current reporting time window
    now = datetime.now()

    today_midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)

    today_noon = today_midnight + timedelta(hours=12)

    if now < today_noon:
        period_start = today_midnight
        period_end = today_noon
    else:
        period_start = today_noon
        period_end = today_midnight + timedelta(hours=24)

    return period_start, period_end


def save_active_downtime(name, display_name, timestamp): # & Saves active downtime into database
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("""
            INSERT OR REPLACE INTO active_downtime
            VALUES (?, ?, ?)
        """, (name, display_name, timestamp))


def remove_active_downtime(name): # & Removes completed downtime from database
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("""
            DELETE FROM active_downtime
            WHERE service_name = ?
        """, (name,))


def append_history(name, display_name, status):  # & Adds new data into database
    timestamp = datetime.now().strftime(REPORT_FORMAT)

    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("""
            INSERT INTO service_history (
                timestamp,
                service_name,
                display_name,
                status
            )
            VALUES (?, ?, ?, ?)
        """, (timestamp, name, display_name, status))

    return timestamp


def record_downtime(name, display_name, down_since, up_since): # & Records a downtime
    down = datetime.strptime(down_since, REPORT_FORMAT)
    up = datetime.strptime(up_since, REPORT_FORMAT)

    seconds = int((up - down).total_seconds())

    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("""
            INSERT INTO service_downtime (
                service_name,
                display_name,
                down_since,
                up_since,
                downtime_seconds
            )
            VALUES (?, ?, ?, ?, ?)
        """, (
            name,
            display_name,
            down_since,
            up_since,
            seconds
        ))

    hours, remainder = divmod(seconds, 3600)
    minutes, seconds = divmod(remainder, 60)

    print(
        f"\n{RED}SERVICE RECOVERED{RESET}\n"
        f"Service: {display_name}\n"
        f"Down Since: {down_since}\n"
        f"Back Up: {up_since}\n"
        f"Downtime: {hours}h {minutes}m {seconds}s\n"
    )


# * / ===== / ===== / ===== / ===== / SERVICES / ===== / ===== / ===== / ===== /

def get_services(): # & Loads services from CSV
    services = {}

    with open(SERVICES_CSV, newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)

        for row in reader:
            name = (row.get("service_name") or "").strip()
            display_name = (row.get("display_name") or "").strip()

            if not name:
                continue

            services[name] = {
                "name": name,
                "display_name": display_name or name
            }

    return services


def get_service_status(name): # & Gets service's status
    try:
        service = psutil.win_service_get(name)
        info = service.as_dict()

        return info.get("status", "UNKNOWN").upper()

    except (psutil.Error, OSError):
        return "UNKNOWN"


# * / ===== / ===== / ===== / ===== / PDF / ===== / ===== / ===== / ===== /

def clean_text(value): # & Cleanes text
    return str(value).encode(
        "latin-1", "replace"
    ).decode("latin-1")


def save_live_pdf(services, confirmed): # & Saves live status pdf
    pdf = FPDF(orientation="L")

    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    pdf.set_font("Helvetica", "B", 16)

    pdf.cell(
        0, 10,
        "Live Windows Service Status Report",
        new_x=XPos.LMARGIN,
        new_y=YPos.NEXT
    )

    pdf.set_font("Helvetica", size=10)

    pdf.cell(
        0, 8,
        f"Last Updated: {datetime.now().strftime(REPORT_FORMAT)}",
        new_x=XPos.LMARGIN,
        new_y=YPos.NEXT
    )

    pdf.ln(5)

    headings_style = FontFace(
        emphasis="BOLD",
        color=255,
        fill_color=(40, 40, 40)
    )

    status_styles = {
        status: FontFace(
            emphasis="BOLD",
            color=color
        )
        for status, color in STATUS_COLORS.items()
    }

    with pdf.table(col_widths=(55, 110, 40), headings_style=headings_style, line_height=8, text_align=("LEFT", "LEFT", "CENTER")) as table:
        header = table.row()

        for col in ("Service Name", "Display Name", "Status"):
            header.cell(col)

        for name, info in services.items():
            status = confirmed.get(name, "UNKNOWN")

            row = table.row()

            row.cell(clean_text(name))
            row.cell(clean_text(info["display_name"]))

            row.cell(
                clean_text(status),
                style=status_styles.get(
                    status,
                    status_styles["UNKNOWN"]
                )
            )

    tmp_path = LIVE_PDF_PATH + ".tmp"

    pdf.output(tmp_path)
    os.replace(tmp_path, LIVE_PDF_PATH)


def save_history_pdf(filepath, history, downtime): # & Saves historical data pdf
    pdf = FPDF(orientation="L")

    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    headings_style = FontFace(
        emphasis="BOLD",
        color=255,
        fill_color=(40, 40, 40)
    )

    status_styles = {
        "RUNNING": FontFace(
            emphasis="BOLD",
            color=(0, 150, 0)
        ),
        "STOPPED": FontFace(
            emphasis="BOLD",
            color=(220, 0, 0)
        ),
        "PAUSED": FontFace(
            emphasis="BOLD",
            color=(180, 130, 0)
        ),
        "UNKNOWN": FontFace(
            emphasis="BOLD",
            color=(100, 100, 100)
        )
    }

    pdf.set_font("Helvetica", "B", 15)

    pdf.cell(
        0, 10,
        "Windows Service Monitor Report",
        new_x=XPos.LMARGIN,
        new_y=YPos.NEXT
    )

    pdf.set_font("Helvetica", size=10)

    pdf.cell(
        0, 8,
        f"Generated: {datetime.now().strftime(REPORT_FORMAT)}",
        new_x=XPos.LMARGIN,
        new_y=YPos.NEXT
    )

    pdf.ln(5)

    pdf.set_font("Helvetica", "B", 12)

    pdf.cell(
        0, 10,
        "Service Status History",
        new_x=XPos.LMARGIN,
        new_y=YPos.NEXT
    )

    if history:
        with pdf.table(col_widths=(38, 55, 100, 30), headings_style=headings_style, line_height=7) as table:

            header = table.row()

            for col in ("Timestamp", "Service Name", "Display Name", "Status"):
                header.cell(col)

            for event in history:
                row = table.row()

                row.cell(clean_text(event["timestamp"]))
                row.cell(clean_text(event["service_name"]))
                row.cell(clean_text(event["display_name"]))

                status = event["status"]

                row.cell(clean_text(status), style=status_styles.get(status))

    else:
        pdf.set_font("Helvetica", size=10)

        pdf.cell(0, 8, "No status changes recorded during this period.", new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    pdf.add_page()

    pdf.set_font("Helvetica", "B", 12)

    pdf.cell(0, 10, "Service Downtime Report", new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    if downtime:
        with pdf.table(col_widths=(48, 75, 35, 35, 35), headings_style=headings_style, line_height=7) as table:
            header = table.row()

            for col in ("Service", "Display Name", "Down Since", "Up Since", "Downtime"):
                header.cell(col)

            for event in downtime:
                seconds = event["downtime_seconds"]

                hours, remainder = divmod(seconds, 3600)
                minutes, seconds = divmod(remainder, 60)

                duration = (f"{hours}h {minutes}m {seconds}s")

                row = table.row()

                row.cell(clean_text(event["service_name"]))
                row.cell(clean_text(event["display_name"]))
                row.cell(clean_text(event["down_since"]))
                row.cell(clean_text(event["up_since"]))
                row.cell(clean_text(duration))

    else:
        pdf.set_font("Helvetica", size=10)

        pdf.cell(0, 8,"No completed downtime incidents during this period.", new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    tmp_path = filepath + ".tmp"

    pdf.output(tmp_path)

    os.replace(tmp_path, filepath)


# * / ===== / ===== / ===== / ===== / UPDATE REPORT / ===== / ===== / ===== / ===== /

def update_current_report(): # & Updates current status into pdf and database
    period_start, period_end = get_reporting_window()

    filename = (f"services_monitor_" f"{period_start.strftime('%Y-%m-%d_%H%M')}---" f"{period_end.strftime('%Y-%m-%d_%H%M')}.pdf")

    filepath = os.path.join(LOG_FOLDER, filename)

    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row

        history = conn.execute("""
            SELECT
                timestamp,
                service_name,
                display_name,
                status
            FROM service_history
            ORDER BY id
        """).fetchall()

        downtime = conn.execute("""
            SELECT
                service_name,
                display_name,
                down_since,
                up_since,
                downtime_seconds
            FROM service_downtime
            ORDER BY id
        """).fetchall()

    period_history = []

    for event in history:
        event_time = datetime.strptime(event["timestamp"], REPORT_FORMAT)

        if period_start <= event_time < period_end:
            period_history.append(dict(event))

    period_downtime = []

    for event in downtime:
        recovery_time = datetime.strptime(event["up_since"], REPORT_FORMAT)

        if period_start <= recovery_time < period_end:
            period_downtime.append(dict(event))

    save_history_pdf(filepath, period_history, period_downtime)

    print(
        f"{GREEN}[12-HOUR PDF UPDATED]{RESET}\n"
        f"File: {filepath}\n"
        f"Status Events: {len(period_history)}\n"
        f"Downtime Incidents: {len(period_downtime)}\n"
    )


# * / ===== / ===== / ===== / ===== / MONITOR / ===== / ===== / ===== / ===== /

def monitor_services(): # & Main monitor function
    init_database()
    services = get_services()

    confirmed = {}
    pending_since = {}
    pending_status = {}

    active_downtime = load_active_downtime()

    for name in services:
        status = get_service_status(name)
        confirmed[name] = status

        if status == "STOPPED":
            print(f"{YELLOW}[ALREADY STOPPED] {name}{RESET}")

    print(f"\n{GREEN}WINDOWS SERVICE MONITOR STARTED{RESET}")

    print(f"Services discovered: {len(services)}")
    print(f"Log folder: {LOG_FOLDER}\n")

    try:
        while True:
            changed = False

            for name, info in services.items():
                status = get_service_status(name)

                previous = confirmed.get(name, "UNKNOWN")

                if status == "UNKNOWN":
                    pending_since.pop(name, None)
                    pending_status.pop(name, None)
                    continue

                if status == previous:
                    pending_since.pop(name, None)
                    pending_status.pop(name, None)
                    continue

                if pending_status.get(name) != status:
                    pending_status[name] = status
                    pending_since[name] = time.monotonic()

                    continue

                elapsed = time.monotonic() - pending_since[name]

                if elapsed < CONFIRM_DOWN_SECONDS:
                    continue

                timestamp = datetime.now().strftime(REPORT_FORMAT)

                append_history(name, info["display_name"], status)

                if status == "STOPPED":

                    print(f"\n{RED}[SERVICE DOWN]{RESET}\n" f"Service: {name}\n" f"Time: {timestamp}\n")

                    if previous == "RUNNING":
                        save_active_downtime(name, info["display_name"], timestamp)

                        active_downtime[name] = {
                            "display_name": info["display_name"],
                            "down_since": timestamp
                        }

                elif status == "RUNNING":
                    print(
                        f"\n{GREEN}[SERVICE RECOVERED]{RESET}\n"
                        f"Service: {name}\n"
                        f"Time: {timestamp}\n"
                    )

                    if name in active_downtime:
                        incident = active_downtime[name]

                        record_downtime(name, info["display_name"], incident["down_since"], timestamp)

                        remove_active_downtime(name)
                        active_downtime.pop(name, None)

                        changed = True

                        print(f"{GREEN}[RECOVERED AFTER RESTART] " f"{name}{RESET}")

                else:
                    print(f"{YELLOW}[STATUS CHANGE] " f"{name} | {status} | {timestamp}{RESET}")

                confirmed[name] = status

                pending_since.pop(name, None)
                pending_status.pop(name, None)

                changed = True

            for name, incident in list(active_downtime.items()):
                if name not in services:
                    continue

                if confirmed.get(name) == "RUNNING":
                    up_time = datetime.now().strftime(REPORT_FORMAT)

                    record_downtime(name, incident["display_name"], incident["down_since"], up_time)

                    append_history(name, incident["display_name"], "RUNNING")

                    remove_active_downtime(name)

                    active_downtime.pop(name, None)

                    print( f"{GREEN}[RECOVERED AFTER RESTART] " f"{name}{RESET}")

            if changed or not os.path.exists(LIVE_PDF_PATH):
                save_live_pdf(services, confirmed)

            period_start, period_end = get_reporting_window()

            report_filename = (f"services_monitor_" f"{period_start.strftime('%Y-%m-%d_%H%M')}---" f"{period_end.strftime('%Y-%m-%d_%H%M')}.pdf")

            current_report_path = os.path.join(LOG_FOLDER, report_filename)

            if changed or not os.path.exists(current_report_path):
                update_current_report()

            time.sleep(CHECK_INTERVAL)

    except KeyboardInterrupt:
        print("\nMonitoring Stopped.")

        save_live_pdf(services, confirmed)


# * / ===== / ===== / ===== / ===== / RUN FILE / ===== / ===== / ===== / ===== /

if __name__ == "__main__":
    try:
        monitor_services()

    except Exception as error:
        print(f"\nERROR: {error}")

        input("\nPress ENTER to exit...")