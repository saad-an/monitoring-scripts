# Windows Services Monitor

[<< Back to main repository](../README.md)

**This Python script monitors the status of Windows services listed in a CSV file and generates a PDF report containing their statuses.**

**Services that are found to be down are recorded in a database, along with their downtime, uptime, and total outage duration.**

Python Script: [`services-monitor.py`](./services-monitor.py)\
CSV File: [`services.csv`](./services.csv)

## Features
- Monitors the statuses of specified Windows services.
- Reads service names from an updatable CSV file.
- Generates a new PDF report every 12 hours, retaining historical reports covering the previous 12 hours.
- Records service downtime and uptime in a database.
- Tracks the total outage duration for each service.
- Provides a continuously updating live PDF to monitor the statuses of services in real-time.

## Prerequisites
- Python 3.14.x
- Required Python packages ([`requirements.txt`](./requirements.txt))

> ## Converting the script into an executable file
> You can also convert the script into a standalone executable (.exe) file with `pyinstaller`.
> - Install `pyinstaller` module.
> ```bash
> pip install pyinstaller
> ```
> - Navigate to your script's folder
> - Generate the executable file:
> ```bash
> pyinstaller --onefile services-monitor.py
> ```
>>  Note: Keep the CSV and the generated EXE file into the same directory before running.

## Installation
1. Clone this repository:
```bash
git clone https://github.com/saad-an/monitoring-scripts.git
```
2. Navigate to the directory:
```bash
cd "Services Monitor"
```
3. Install the required dependencies:
```bash
pip install -r requirements.txt
```

## Configuration
Add the names of the Windows services you want to monitor
to `services.csv` along with a display name.

| Service Name | Display Name |
|--------------|-------------- |
| Spooler      | Print Spooler |

## Usage
Run the following command from the directory:
```bash
python services-monitor.py
```

The script will make a separate directory named `services_logs`, containing:\
**Database**: `services_data.db` - Stores monitoring data.\
**Live Status PDF**: `services_monitor_live.pdf` - Displays live service statuses.\
**Historical PDF Reports**: 12 hour monitoring reports in the format `services_monitor_start_time---end_time.pdf`

---

[<< **Back to main repository**](../README.md)