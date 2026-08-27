# Quick Start - Batch Anomaly Report Generator

## 📦 Complete Package Contents

```
BatchAnomalyReporter/
├── batch_anomaly_report.py      ← Your main Python script
├── requirements.txt             ← Python packages to install
├── build_executable.py          ← RUN THIS to create .exe
├── .env.example                 ← Copy to .env and edit
├── installer.nsi                ← (Optional) Create Windows installer
├── deploy_windows.yml           ← Ansible playbook for Windows
├── inventory.ini                ← Ansible inventory
├── README.md                    ← Full documentation
├── WINDOWS_SETUP.md             ← Windows Server setup guide
└── QUICK_START.md               ← This file
```

---

## 🚀 Three Ways to Deploy

### 🎯 FASTEST: Using Ansible (Recommended)

```bash
# Step 1: On your Ansible control machine (Linux)
ansible-playbook deploy_windows.yml -i inventory.ini

# That's it! The playbook will:
# ✓ Install ODBC Driver 17
# ✓ Copy executable
# ✓ Create .env file  
# ✓ Setup scheduled task
```

### 📦 MANUAL: Copy & Run

```powershell
# Step 1: On Windows Server (as Administrator)
New-Item -ItemType Directory -Path "C:\BatchAnomalyReporter"

# Step 2: Copy dist\ folder contents to C:\BatchAnomalyReporter

# Step 3: Edit configuration
notepad "C:\BatchAnomalyReporter\.env"

# Step 4: Install ODBC Driver (one-time)
msiexec.exe /i "msodbcsql.msi" /qn ADDLOCAL=all IACCEPTMSODBCSQLLICENSETERMS=YES

# Step 5: Run
C:\BatchAnomalyReporter\batch-anomaly-report.exe --period yesterday
```

### 🔨 INSTALLER: Professional Installation

```bash
# Step 1: Install NSIS (https://nsis.sourceforge.io/)

# Step 2: Build installer
makensis installer.nsi

# Step 3: Distribute BatchAnomalyReport_1.0_Installer.exe
# Double-click on target servers to install
```

---

## 📋 Pre-Build Checklist

Before running `build_executable.py`, make sure:

- [ ] Windows 10/11 or Windows Server 2019+
- [ ] Python 3.9+ installed: `python --version`
- [ ] pip working: `pip --version`
- [ ] ~500 MB free disk space
- [ ] All files in same directory
- [ ] Your script is named `batch_anomaly_report.py`

---

## 🛠️ Build Process (5 minutes)

```bash
# On your development machine
cd C:\BatchAnomalyReporter

# Step 1: Install dependencies (2 min)
pip install -r requirements.txt

# Step 2: Build executable (3 min)
python build_executable.py

# Result: dist\batch-anomaly-report.exe + ~300 MB of DLLs
```

---

## ⚙️ Configuration (.env file)

**Minimal required:**
```ini
DB_HOST=your-sql-server
DB_USER=sa
DB_PASSWORD=YourPassword123
REPORT_BUCKET=my-s3-bucket
SES_SENDER=reports@company.com
EMAIL_TO=team@company.com
SMTP_USER=your-ses-user
SMTP_PASSWORD=your-ses-password
```

**Copy from template:**
```bash
cp .env.example .env
# Edit with notepad or nano
notepad .env
```

---

## 💻 Running the App

```powershell
# Navigate to installation directory
cd C:\BatchAnomalyReporter

# Show options
.\batch-anomaly-report.exe --help

# Run
.\batch-anomaly-report.exe --period yesterday

# Run and save locally (no S3 upload)
.\batch-anomaly-report.exe --period today --save-pdf report.pdf

# Skip email (just generate PDF)
.\batch-anomaly-report.exe --period today --skip-email --save-pdf report.pdf
```

---

## ⏰ Schedule as Windows Task

### Option A: Ansible does it automatically
```bash
ansible-playbook deploy_windows.yml -i inventory.ini
# Task created: "Batch Anomaly Report Daily" at 6 AM
```

### Option B: Manual Task Scheduler
```powershell
# Open Task Scheduler
taskschd.msc

# Create New Task:
# Name: Batch Anomaly Report Daily
# Program: C:\BatchAnomalyReporter\batch-anomaly-report.exe
# Arguments: --period yesterday
# Schedule: Daily at 6:00 AM
```

---

## 🐛 Quick Troubleshooting

| Problem | Solution |
|---------|----------|
| **"ODBC Driver not found"** | Run: `msiexec.exe /i msodbcsql.msi /qn ADDLOCAL=all IACCEPTMSODBCSQLLICENSETERMS=YES` |
| **"Cannot connect to DB"** | Test: `sqlcmd -S your-server -U sa -P password` |
| **"Email not sending"** | Check: SES console for verified sender, sandbox mode |
| **"Python not found"** | Not needed! That's the whole point - .exe is standalone |
| **"DLL missing"** | Rebuild: `python build_executable.py` |

---

## 📊 Performance Expectations

| Task | Time |
|------|------|
| First startup | 30-60 seconds |
| Subsequent runs | 10-20 seconds |
| Report generation | 5-10 seconds |
| Email send | 2-5 seconds |
| **Total** | **~15-30 seconds** |

---

## 🔄 Deployment Flow

### Ansible (Recommended)
```
Edit inventory.ini
        ↓
ansible-playbook deploy_windows.yml
        ↓
ODBC Driver installed
        ↓
.exe copied to C:\BatchAnomalyReporter
        ↓
.env created
        ↓
Scheduled task created
        ↓
✅ DONE (edit .env for credentials)
```

### Manual
```
Copy dist\ to Windows Server
        ↓
Copy .env.example → .env
        ↓
Edit .env with credentials
        ↓
Install ODBC Driver
        ↓
Run .exe
        ↓
✅ Works!
```

---

## 📚 Full Documentation

- **README.md** - Complete overview and options
- **WINDOWS_SETUP.md** - Detailed Windows Server guide
- **deploy_windows.yml** - Ansible automation
- **batch_anomaly_report.py --help** - Command-line options

---

## 🎯 Next Steps

1. ✅ **Prepare files** - Get all files in one directory
2. ✅ **Edit requirements.txt** - Check Python versions if needed
3. ✅ **Run build** - `python build_executable.py`
4. ✅ **Test locally** - `.\dist\batch-anomaly-report.exe --help`
5. ✅ **Deploy** - Use Ansible or copy manually
6. ✅ **Configure** - Edit .env file with real credentials
7. ✅ **Schedule** - Let Ansible do it or use Task Scheduler
8. ✅ **Done!** - Application runs on schedule

---

## 🆘 Need Help?

1. Read **WINDOWS_SETUP.md** (most detailed)
2. Check **README.md** for options
3. Run with `--help` flag
4. Check error output for clues
5. Windows Event Viewer for system errors

---

## ✅ Deployment Checklist

- [ ] Python 3.9+ installed for build
- [ ] All dependencies installed: `pip install -r requirements.txt`
- [ ] Executable built: `python build_executable.py`
- [ ] dist\ folder copied to Windows Server
- [ ] .env file created and configured
- [ ] ODBC Driver 17 installed on Windows Server
- [ ] Database credentials tested
- [ ] Email/SES credentials valid
- [ ] Scheduled task created
- [ ] Test run successful

Done! 🎉
