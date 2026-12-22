import os
import sys
import time
from datetime import datetime
import xml.etree.ElementTree as ET
from fpdf import FPDF
import win32api
import win32con
import win32evtlog
import win32security


# * / ===== / ===== / ===== / ===== / CONSTANTS / ===== / ===== / ===== / ===== /

if getattr(sys, "frozen", False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))

SERVER = "localhost"
ALL_LOGS = ["Application", "Security", "Setup", "System"]

LOG_FOLDER = os.path.join(BASE_DIR, "events-logs")

LEVELS = {
    "1": "CRITICAL",
    "2": "ERROR",
    "3": "WARNING"
}

LEVEL_COLORS = {
    "CRITICAL": (140, 0, 0),
    "ERROR": (220, 0, 0),
    "WARNING": (205, 155, 0)
}

captured_events = []
base_header_text = ""


# * / ===== / ===== / ===== / ===== / Event Viewer / ===== / ===== / ===== / ===== /

def enable_security_privilege(): # & Enables Security Privileges
    flags = win32security.TOKEN_ADJUST_PRIVILEGES | win32security.TOKEN_QUERY
    token = win32security.OpenProcessToken(win32api.GetCurrentProcess(), flags)
    privilege_id = win32security.LookupPrivilegeValue(None, win32security.SE_SECURITY_NAME)
    win32security.AdjustTokenPrivileges(token, False, [(privilege_id, win32con.SE_PRIVILEGE_ENABLED)])
    win32api.CloseHandle(token)


def create_session(server): # & Connects to the Event Viewer
    if server.lower() in ("localhost", "127.0.0.1", "."):
        return None
    return win32evtlog.EvtOpenSession((server, None, None, None), win32evtlog.EvtRpcLogin, 0, 0)


def parsing_event(event_handle): # & Parses Events and its details
    xml_str = win32evtlog.EvtRender(event_handle, win32evtlog.EvtRenderEventXml)
    root = ET.fromstring(xml_str)
    system = root.find(".//{*}System")

    record_id = int(system.find("{*}EventRecordID").text)
    level = system.find("{*}Level").text
    source = system.find("{*}Provider").attrib.get("Name", "Unknown")
    event_id = system.find("{*}EventID").text
    computer = system.find("{*}Computer").text
    time_created = system.find("{*}TimeCreated").attrib.get("SystemTime", "")

    dt_utc = datetime.fromisoformat(time_created.replace("Z", "+00:00"))
    dt_local = dt_utc.astimezone()
    time_created = dt_local.strftime("%I:%M %p    %B %d, %Y")

    data_items = [
        d.text for d in root.findall(".//{*}EventData/{*}Data") if d.text
    ]

    return {
        "record_id": record_id,
        "level": level,
        "source": source,
        "event_id": event_id,
        "computer": computer,
        "time": time_created
    }


# * / ===== / ===== / ===== / ===== / PDF / ===== / ===== / ===== / ===== /

def get_hourly_filename(): # & Generates PDF file name
    os.makedirs(LOG_FOLDER, exist_ok=True)
    filename = datetime.now().strftime("events_log_%Y-%m-%d_%H.pdf")
    return os.path.join(LOG_FOLDER, filename)


def get_full_header(): # & Generates a header for the PDF
    now = datetime.now()
    date_str = now.strftime("%B %d, %Y")
    hour_start = now.strftime("%I:00 %p")
    hour_end = now.strftime("%I:59 %p")
    return f"{base_header_text}\nDate: {date_str} | Time Window: {hour_start} - {hour_end}"


def clean_text(text): # & Cleans text
    return str(text).encode("latin-1", "replace").decode("latin-1")


def save_pdf(filepath): # & Saves PDF
    from fpdf.enums import XPos, YPos

    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=10)
    pdf.set_margins(10, 10, 10)
    pdf.add_page()

    pdf.set_text_color(0, 0, 0)
    pdf.set_font("Helvetica", style="B", size=11)
    pdf.multi_cell(
        0, 6,
        text=clean_text(get_full_header())
    )

    pdf.set_draw_color(100, 100, 100)
    pdf.set_line_width(0.3)

    y = pdf.get_y() + 2

    pdf.line(pdf.l_margin, y, pdf.w - pdf.r_margin, y)

    pdf.ln(5)

    for event in captured_events:
        for label, value in event:
            pdf.set_text_color(0, 0, 0)
            pdf.set_font("Helvetica", style="B", size=10)

            label = clean_text(label)
            value = clean_text(value)

            label_width = pdf.get_string_width(label + " ") + 2

            max_width = pdf.w - pdf.l_margin - pdf.r_margin

            label_width = min(label_width, max_width * 0.35)

            pdf.cell(label_width, 6, text=label, new_x=XPos.RIGHT, new_y=YPos.TOP)

            if label == "Level Name:" and value in LEVEL_COLORS:
                r, g, b = LEVEL_COLORS[value]
                pdf.set_text_color(r, g, b)
                pdf.set_font("Helvetica", style="B", size=10)
            else:
                pdf.set_text_color(0, 0, 0)
                pdf.set_font("Helvetica", size=10)

            remaining_width = (pdf.w - pdf.r_margin - pdf.get_x())

            if remaining_width < 10:
                pdf.set_xy(pdf.l_margin + label_width, pdf.get_y() + 6)
                remaining_width = (pdf.w - pdf.r_margin - pdf.get_x())

            pdf.multi_cell(remaining_width, 6, text=value, new_x=XPos.LMARGIN, new_y=YPos.NEXT)

        pdf.set_text_color(0, 0, 0)
        pdf.cell(0, 6, text="-" * 100, new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    try:
        pdf.output(filepath)
    except PermissionError:
        print(f"[Warning] Could not update {filepath} " "because it is open in a PDF viewer.")


# * / ===== / ===== / ===== / ===== / LAST RECORDS / ===== / ===== / ===== / ===== /

def fetching_latest_record_id(session, log_name): # & Fetches last log
    query = win32evtlog.EvtQuery(log_name, win32evtlog.EvtQueryChannelPath | win32evtlog.EvtQueryReverseDirection, "*", Session=session,)
    events = win32evtlog.EvtNext(query, 1)
    if not events:
        return 0
    return parsing_event(events[0])["record_id"]


# * / ===== / ===== / ===== / ===== / MONITOR / ===== / ===== / ===== / ===== /

def monitoring_all_logs(server): # & Main monitor function
    global base_header_text
    session = create_session(server)
    active_logs = []

    try:
        enable_security_privilege()
    except Exception:
        pass

    for log_name in ALL_LOGS:
        try:
            fetching_latest_record_id(session, log_name)
            active_logs.append(log_name)
        except Exception as err:
            print(f"Skipping '{log_name}' (access denied or unavailable): {err}")

    last_records = {
        log: fetching_latest_record_id(session, log) for log in active_logs
    }

    current_file = get_hourly_filename()
    base_header_text = (
        f"Watching {', '.join(active_logs)} on {server} for Warnings and Errors"
    )
    print(f"\n{base_header_text}... (Ctrl+C to stop)")
    print(f"Logging to: {current_file}\n")
    save_pdf(current_file)

    xpath_filter = "*[System[(Level=1 or Level=2 or Level=3)]]"

    try:
        while True:
            new_file = get_hourly_filename()
            if new_file != current_file:
                current_file = new_file
                captured_events.clear()
                print(f"\n[New Hour] Rotating log file to: {current_file}\n")
                save_pdf(current_file)

            events_added = False

            for log_name in active_logs:
                query = win32evtlog.EvtQuery(
                    log_name,
                    win32evtlog.EvtQueryChannelPath
                    | win32evtlog.EvtQueryReverseDirection,
                    xpath_filter,
                    Session=session,
                )
                events = win32evtlog.EvtNext(query, 20)

                new_events = []
                for ev in events:
                    parsed = parsing_event(ev)
                    if parsed["record_id"] > last_records[log_name]:
                        new_events.append(parsed)
                    else:
                        break

                if new_events:
                    last_records[log_name] = new_events[0]["record_id"]
                    events_added = True

                    for item in reversed(new_events):
                        level_name = LEVELS.get(item["level"], f"LEVEL_{item['level']}")

                        fields = [
                            ("Time:", item["time"]),
                            ("Log Name:", log_name),
                            ("Level Name:", level_name),
                            ("Source:", item["source"]),
                            ("ID:", item["event_id"]),
                            ("Computer: ", item["computer"])
                        ]

                        captured_events.append(fields)

                        for label, val in fields:
                            print(f"{label} {val}")
                        print("=" * 50)

            if events_added:
                save_pdf(current_file)
                print(f"[Saved updates to {current_file}]\n")

            time.sleep(2)

    except KeyboardInterrupt:
        print("\nMonitoring Stopped.")
        save_pdf(current_file)


# * / ===== / ===== / ===== / ===== / RUN FILE / ===== / ===== / ===== / ===== /

if __name__ == "__main__":
    try:
        print("Starting Windows Events Log Monitor...")
        print(f"Log directory: {LOG_FOLDER}")

        monitoring_all_logs(SERVER)

    except Exception as e:
        print(f"\nERROR: {e}")
        input("\nPress ENTER to exit...")