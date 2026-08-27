# 🎯 Batch Anomaly Report Generator - Complete Deployment Package

## 📦 What You Have

A complete **production-ready** package to convert your Python batch anomaly detection script into a standalone Windows executable that can run on any Windows Server **without Python installed**.

---

## 📋 Files in This Package

| File | Purpose | Key Info |
|------|---------|----------|
| **batch_anomaly_report.py** | Your main application | Comes from your code |
| **requirements.txt** | Python package list | boto3, pyodbc, reportlab, etc. |
| **build_executable.py** | Build script (WIN ONLY) | Run on Windows to create .exe |
| **README.md** | Full documentation | ~1000 lines of detail |
| **QUICK_START.md** | Fast deployment guide | 5-minute overview |
| **WINDOWS_SETUP.md** | Windows Server guide | All Windows-specific steps |
| **.env.example** | Config template | Copy to .env and edit |
| **deploy_windows.yml** | Ansible playbook | Automated deployment |
| **inventory.ini** | Ansible inventory | Server credentials |
| **installer.nsi** | NSIS installer (optional) | Create professional .msi |

---

## 🚀 Three Deployment Options

### ⭐ Option 1: ANSIBLE (Recommended - 5 minutes)

**Fastest, most reliable, fully automated.**

```bash
# From your Ansible control machine (on Linux)

# Step 1: Update inventory with your Windows Server details
nano inventory.ini
# Edit:
#   - ansible_host (your Windows Server IP)
#   - ansible_user / ansible_password
#   - db_host, db_user, db_password
#   - email/SES config

# Step 2: Deploy
ansible-playbook deploy_windows.yml -i inventory.ini -vv

# ✅ Done! The playbook automatically:
#    - Installs ODBC Driver 17 (required for SQL Server)
#    - Copies executable to C:\BatchAnomalyReporter
#    - Creates .env configuration file
#    - Creates scheduled task (daily at 6 AM)
#    - Tests the executable
```

**Pros:**
- Fully automated, repeatable
- Works across multiple servers
- Handles ODBC driver installation
- Creates scheduled task automatically
- Idempotent (safe to run multiple times)

**Cons:**
- Requires Ansible on Linux control machine
- WinRM must be enabled on Windows Server

---

### 📦 Option 2: MANUAL (10 minutes)

**Simple, works anywhere, no automation tools needed.**

```powershell
# On Windows Server (run as Administrator)

# Step 1: Create directory
New-Item -ItemType Directory -Path "C:\BatchAnomalyReporter" -Force

# Step 2: Copy executable and dependencies
# (Use RDP copy-paste, SCP, network share, or USB drive)
Copy-Item "C:\downloaded\dist\*" -Destination "C:\BatchAnomalyReporter\" -Recurse

# Step 3: Create configuration file
Copy-Item "C:\BatchAnomalyReporter\.env.example" -Destination "C:\BatchAnomalyReporter\.env"
notepad "C:\BatchAnomalyReporter\.env"
# Edit with your database, AWS, and email credentials

# Step 4: Install ODBC Driver 17 (one-time, ~5 minutes)
# Download from: https://go.microsoft.com/fwlink/?linkid=2249006
msiexec.exe /i "C:\Downloads\msodbcsql.msi" /qn ADDLOCAL=all IACCEPTMSODBCSQLLICENSETERMS=YES
Restart-Computer

# Step 5: Test
cd C:\BatchAnomalyReporter
.\batch-anomaly-report.exe --help

# Step 6: Create scheduled task (optional)
$Trigger = New-ScheduledTaskTrigger -Daily -At "06:00 AM"
$Action = New-ScheduledTaskAction `
    -Execute "C:\BatchAnomalyReporter\batch-anomaly-report.exe" `
    -Argument "--period yesterday" `
    -WorkingDirectory "C:\BatchAnomalyReporter"
Register-ScheduledTask -TaskName "Batch Anomaly Report Daily" -Trigger $Trigger -Action $Action -User "NT AUTHORITY\SYSTEM" -RunLevel Highest

# ✅ Done!
```

**Pros:**
- No special tools needed
- Simple, straightforward
- Easy to troubleshoot
- Works on air-gapped networks

**Cons:**
- Manual installation on each server
- Have to install ODBC driver manually
- No automation

---

### 🔨 Option 3: INSTALLER (15 minutes)

**Professional installer for easy distribution.**

```bash
# On Windows (build machine)

# Step 1: Install NSIS
# Download from: https://nsis.sourceforge.io/

# Step 2: Build installer
makensis installer.nsi
# Output: BatchAnomalyReport_1.0_Installer.exe (~350 MB)

# Step 3: Distribute to Windows Servers
# - Copy BatchAnomalyReport_1.0_Installer.exe
# - Double-click to install
# - Creates "Batch Anomaly Report" in Start Menu
# - Installs to C:\Program Files\BatchAnomalyReport
```

**Pros:**
- Professional appearance
- Easy distribution
- One-click installation
- Creates shortcuts

**Cons:**
- Still requires manual .env configuration
- Larger file size
- More complex setup

---

## 🔧 Configuration

### .env File (Required)

Create `C:\BatchAnomalyReporter\.env` with these variables:

```ini
# ===== DATABASE =====
DB_HOST=your-sql-server.local
DB_PORT=1433
DB_USER=sa
DB_PASSWORD=YourStrongPassword123!
DB_NAME=archivedb

# ===== AWS S3 =====
REPORT_BUCKET=my-company-reports
REPORT_PREFIX=reports/batch-anomaly
AWS_REGION=us-west-2

# ===== EMAIL (SES) =====
SES_SENDER=anomaly-alerts@company.com
EMAIL_TO=team@company.com,manager@company.com

# ===== SMTP (for sending email) =====
SMTP_HOST=email-smtp.us-west-2.amazonaws.com
SMTP_PORT=587
SMTP_USER=your-ses-smtp-username
SMTP_PASSWORD=your-ses-smtp-password
```

**⚠️ Important:** These are **SES SMTP credentials**, NOT AWS access keys!
- Get them from AWS Console → SES → Account dashboard → SMTP settings

---

## 📊 What Each Tool Does

### build_executable.py

Converts your Python script into a standalone Windows executable using PyInstaller.

```bash
# On your development machine (Windows)
python build_executable.py
```

**Output:**
- `dist/batch-anomaly-report.exe` - The executable
- `dist/` folder - ~300 MB of dependencies and libraries

**What it does:**
1. Installs all Python packages from requirements.txt
2. Installs PyInstaller
3. Builds the .exe with all dependencies bundled
4. Creates `dist/` folder ready to deploy

### deploy_windows.yml

Ansible playbook for **fully automated** Windows Server setup.

```bash
ansible-playbook deploy_windows.yml -i inventory.ini
```

**What it does:**
1. Installs ODBC Driver 17 for SQL Server
2. Creates `C:\BatchAnomalyReporter` directory
3. Copies executable and dependencies
4. Creates .env configuration file
5. Creates Windows scheduled task (daily 6 AM)
6. Tests the executable

**Requires:**
- Ansible on Linux control machine
- WinRM enabled on Windows Server
- Administrator credentials

---

## 💻 Running the Application

### Manual Execution

```powershell
cd C:\BatchAnomalyReporter

# Show all options
.\batch-anomaly-report.exe --help

# Run for yesterday
.\batch-anomaly-report.exe --period yesterday

# Run for specific date
.\batch-anomaly-report.exe --date 2024-01-15

# Run for last 7 days
.\batch-anomaly-report.exe --period 7d

# Run and save PDF locally (no S3 upload)
.\batch-anomaly-report.exe --period today --save-pdf "C:\Reports\report.pdf"

# Run without sending email
.\batch-anomaly-report.exe --period today --skip-email
```

### Scheduled Execution (via Task Scheduler)

Automatic daily runs at 6:00 AM:
1. Opens Task Scheduler
2. Find task "Batch Anomaly Report Daily"
3. Right-click → Properties to adjust schedule

Output goes to console (viewable in Task Scheduler history).

---

## ✅ Pre-Flight Checklist

### Building (Development Machine)

- [ ] Windows 10/11 or Windows Server 2019+
- [ ] Python 3.9 or higher: `python --version`
- [ ] pip working: `pip --version`
- [ ] At least 500 MB free disk space
- [ ] All files (batch_anomaly_report.py, requirements.txt, etc.)

### Deploying to Windows Server

- [ ] Windows Server 2019 or 2022
- [ ] Network access to SQL Server
- [ ] Network access to AWS (S3, SES)
- [ ] At least 400 MB free disk space
- [ ] Administrator access for ODBC driver installation
- [ ] Firewall allows: 1433 (SQL), 587 (SMTP), 443 (HTTPS)

### Configuration

- [ ] SQL Server hostname and credentials
- [ ] AWS S3 bucket for reports
- [ ] AWS SES SMTP credentials (not access keys!)
- [ ] Email sender address (verified in SES)
- [ ] Email recipients list

---

## 🐛 Troubleshooting Quick Reference

| Issue | Solution |
|-------|----------|
| ODBC Driver not found | Install from: https://go.microsoft.com/fwlink/?linkid=2249006 |
| Cannot connect to database | Test with: `sqlcmd -S your-server -U sa -P password` |
| Email not sending | Check SES console for verified sender, check spam folder |
| Task Scheduler won't run | Check Windows Event Viewer for errors, verify .exe path |
| Missing DLL error | Rebuild executable: `python build_executable.py` |

See **WINDOWS_SETUP.md** for detailed troubleshooting.

---

## 📈 Performance Expectations

| Operation | Time |
|-----------|------|
| First startup | 30-60 seconds |
| Subsequent runs | 10-20 seconds |
| Report generation | 5-10 seconds |
| Email delivery | 2-5 seconds |
| **Total (typical)** | **~15-30 seconds** |

---

## 📚 Documentation Map

```
START HERE:
├─ QUICK_START.md ← 5-minute overview
├─ README.md ← Complete reference
├─ WINDOWS_SETUP.md ← Windows-specific details
└─ This file (DEPLOYMENT_GUIDE.md) ← You are here

FOR AUTOMATION:
├─ deploy_windows.yml ← Ansible playbook
├─ inventory.ini ← Edit with your servers
└─ build_executable.py ← Create .exe

FOR CONFIGURATION:
├─ .env.example ← Copy to .env
├─ requirements.txt ← Python packages
└─ batch_anomaly_report.py ← Your script
```

---

## 🎯 Recommended Workflow

### For Single Server (Manual Deployment)

1. **On development machine:**
   ```bash
   python build_executable.py
   ```
   
2. **Copy dist/ folder to Windows Server**

3. **On Windows Server:**
   ```powershell
   # Install ODBC driver
   msiexec.exe /i msodbcsql.msi /qn ADDLOCAL=all IACCEPTMSODBCSQLLICENSETERMS=YES
   Restart-Computer
   
   # Create .env file with your credentials
   # Test the executable
   # Create scheduled task
   ```

### For Multiple Servers (Ansible)

1. **On Linux Ansible control machine:**
   ```bash
   # Update inventory.ini
   ansible-playbook deploy_windows.yml -i inventory.ini
   ```

2. **Repeat for each server**

---

## 🔐 Security Best Practices

1. **Protect .env file:**
   ```powershell
   # Restrict permissions to SYSTEM and Administrators only
   icacls "C:\BatchAnomalyReporter\.env" /inheritance:r /grant:r "SYSTEM:F" "Administrators:F"
   ```

2. **Use strong database passwords**

3. **Verify SES sender email is legitimate**

4. **Store executable and credentials securely**

5. **Keep AWS credentials in Systems Manager or Secrets Manager**

---

## 📞 Support Resources

1. **QUICK_START.md** - Fast overview (5 min read)
2. **README.md** - Full documentation (comprehensive)
3. **WINDOWS_SETUP.md** - Windows-specific setup
4. **Command-line help:**
   ```powershell
   .\batch-anomaly-report.exe --help
   ```

---

## 🎉 Next Steps

### ✅ To Get Started:

1. Choose your deployment method:
   - **Ansible** (automated) → Use `deploy_windows.yml`
   - **Manual** (simple) → Follow PowerShell steps
   - **Installer** (professional) → Build with NSIS

2. Read the appropriate guide:
   - **Ansible** → Start with deploy_windows.yml
   - **Manual** → Read WINDOWS_SETUP.md
   - **Installer** → Build with NSIS

3. Configure:
   - Copy `.env.example` to `.env`
   - Edit with your credentials

4. Deploy and test!

---

## 📋 File Checklist

Before deploying, ensure you have:

- ✅ batch_anomaly_report.py
- ✅ requirements.txt
- ✅ build_executable.py
- ✅ .env.example
- ✅ deploy_windows.yml
- ✅ inventory.ini
- ✅ README.md
- ✅ WINDOWS_SETUP.md
- ✅ QUICK_START.md
- ✅ installer.nsi (optional)

---

## 🚀 You're Ready!

Everything you need to convert your Python script into a production-ready Windows executable is in this package. Choose your deployment method and follow the guide.

**Questions?** Check the appropriate documentation or look at the embedded comments in the scripts.

Good luck! 🎉
