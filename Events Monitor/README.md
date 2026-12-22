# Windows Event Log Monitor

[<< Back to main repository](../README.md)

**Windows Events Log Monitor is a monitoring tool to collect events from the Windows Event Log and automatically generate PDF reports containing Warnings, Errors, and Critical events.**

Python Script: [`events-monitor.py`](./events-monitor.py)

## Features
- Monitors Windows Event Logs.
- Identifies Warning, Error, and Critical events.
- Automatically generates a new PDF every hour.

## Prerequisites
- Python 3.14.x
- Required Python packages ([`requirements.txt`](./requirements.txt))
- Windows security privileges, including SeSecurityPrivilege.

> ## Converting the script into an executable file
> You can also convert the script into a standalone executable (.exe) file with `pyinstaller`.
> - Install `pyinstaller` module:
> ```bash
> pip install pyinstaller
> ```
> - Navigate to your script's folder
> - Generate the executable file:
> ```bash
> pyinstaller --onefile events-monitor.py
> ```
>>  Note: Make sure the account running this script or exe file has SeSecurityPrivilege or admin perms enabled.

## Installation
1. Clone this repository:
```bash
git clone https://github.com/saad-an/monitoring-scripts.git
```
2. Navigate to the directory:
```bash
cd "Events Monitor"
```
3. Install the required dependencies:
```bash
pip install -r requirements.txt
```

## Usage
Run the following command from the project directory:
```bash
python events-monitor.py
```

## Testing
To test the monitor, create an event via the terminal, open your terminal in administrator mode and run the following:
```bash
eventcreate /ID 1 /L APPLICATION /T ERROR /SO TestEvent /D "Application Error"
```


The script will make a separate directory named `events_logs`, containing:\
**PDF Reports**: Warning, error, or critical reports from the hour in the following PDF format: `events_log_YEAR-MONTH-DATE_HOUR.pdf`

---

[<< **Back to main repository**](../README.md)