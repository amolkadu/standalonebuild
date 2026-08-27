# Batch Anomaly Report Generator - Standalone Windows Executable

Package a Python batch anomaly detection script as a standalone Windows executable that can run on any Windows Server without Python installed.

## 📦 What's Included

```
├── batch_anomaly_report.py      # Main Python script
├── requirements.txt             # Python dependencies
├── build_executable.py          # Build script (creates .exe)
├── .env.example                 # Configuration template
├── installer.nsi                # NSIS installer script
├── deploy_windows.yml           # Ansible playbook
├── inventory.ini                # Ansible inventory
├── WINDOWS_SETUP.md             # Windows Server setup guide
└── README.md                    # This file
```

---

## 🏗️ Building the Executable

### Prerequisites (Development Machine)

- Windows 10/11 or Windows Server 2019+
- Python 3.9+ (from python.org)
- pip (included with Python)
- ~500 MB disk space for dependencies

### Build Steps

```bash
# 1. Clone/download all files to a directory
cd C:\BatchAnomalyReportBuilder

# 2. Install all Python packages
pip install -r requirements.txt

# 3. Build the executable
python build_executable.py
```

**Output:** `dist\batch-anomaly-report.exe` (along with ~300 MB of dependencies)

---

## 🚀 Deploying to Windows Server

### Option A: Using Ansible (Recommended)

```bash
# On your Ansible control machine (Linux)

# 1. Copy files to your project
cp -r . /path/to/ansible/batch-anomaly/

# 2. Edit inventory with your server details
nano inventory.ini

# 3. Run the deployment playbook
ansible-playbook deploy_windows.yml -i inventory.ini -vv

# 4. The playbook will:
#    - Install ODBC Driver 17 (required for SQL Server)
#    - Copy executable to Windows Server
#    - Create .env configuration file
#    - Setup scheduled task (daily at 6 AM)
#    - Test the executable
```

### Option B: Manual Deployment

```powershell
# On the Windows Server (run as Administrator)

# 1. Create directory
New-Item -ItemType Directory -Path "C:\BatchAnomalyReporter" -Force

# 2. Copy files from your build machine
# (use RDP file sharing, SCP, or USB drive)
Copy-Item "C:\LocalPath\dist\*" -Destination "C:\BatchAnomalyReporter\" -Recurse

# 3. Create .env file
Copy-Item "C:\BatchAnomalyReporter\.env.example" -Destination "C:\BatchAnomalyReporter\.env"
notepad "C:\BatchAnomalyReporter\.env"

# 4. Install ODBC Driver 17
# See WINDOWS_SETUP.md "Prerequisites" section

# 5. Test
cd C:\BatchAnomalyReporter
.\batch-anomaly-report.exe --help
```

---

## ⚙️ Configuration

### Required Environment Variables (.env file)

```ini
# Database
DB_HOST=your-sql-server.local
DB_PORT=1433
DB_USER=sa
DB_PASSWORD=YourPassword123!
DB_NAME=archivedb

# AWS
REPORT_BUCKET=my-company-reports
REPORT_PREFIX=reports/batch-anomaly
AWS_REGION=us-west-2

# Email
SES_SENDER=anomaly-reports@company.com
EMAIL_TO=team@company.com,manager@company.com
SMTP_HOST=email-smtp.us-west-2.amazonaws.com
SMTP_PORT=587
SMTP_USER=your-ses-smtp-username
SMTP_PASSWORD=your-ses-smtp-password
```

**Note:** These are **SES SMTP credentials**, NOT AWS access keys. Get them from AWS Console → SES → Account Dashboard.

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

# Save PDF locally (skip S3 upload)
.\batch-anomaly-report.exe --period today --save-pdf "C:\Reports\report.pdf"

# Skip email (just generate PDF)
.\batch-anomaly-report.exe --period today --skip-email --save-pdf report.pdf
```

### Automated with Scheduled Task

The Ansible playbook automatically creates a scheduled task to run daily at 6 AM.

To view/modify:
1. Open **Task Scheduler** (taskschd.msc)
2. Find "Batch Anomaly Report Daily"
3. Right-click → Properties to adjust schedule/arguments

---

## 🔧 System Requirements

### On Windows Server:

- **OS:** Windows Server 2019, 2022, or Windows 10/11
- **Disk:** 400 MB free (for executable + dependencies)
- **Memory:** 512 MB minimum (2 GB recommended)
- **Network:** Access to SQL Server + AWS (S3, SES)
- **SQL Server Driver:** ODBC Driver 17 for SQL Server
- **Firewall:** Port 1433 (SQL), 587 (SMTP), 443 (HTTPS/AWS)

---

## 📊 Performance

- **First execution:** 30-60 seconds (Python startup)
- **Subsequent runs:** 10-20 seconds (cached imports)
- **Report generation:** 5-10 seconds (depends on data volume)
- **Email send:** 2-5 seconds
- **Total:** ~15-30 seconds typical

---

## 🐛 Troubleshooting

### "ODBC Driver 17 not found"
```powershell
# Install it:
msiexec.exe /i "C:\msodbcsql.msi" /qn ADDLOCAL=all IACCEPTMSODBCSQLLICENSETERMS=YES
Restart-Computer
```

### "Cannot connect to database"
```powershell
# Test connection
sqlcmd -S your-server -U sa -P password -d archivedb

# Check credentials in .env file
notepad "C:\BatchAnomalyReporter\.env"
```

### "Email not sending"
```powershell
# Check SES credentials (are they SMTP creds, not AWS keys?)
# Verify sender email in SES Console
# Check SES is not in sandbox mode
# Look at SES Sending Statistics for bounces
```

### "Executable won't run"
```powershell
# Check Windows Defender didn't block it
# Try running from PowerShell for error details:
& "C:\BatchAnomalyReporter\batch-anomaly-report.exe" --help

# If missing DLL error, reinstall dependencies:
python build_executable.py
```

See **WINDOWS_SETUP.md** for more detailed troubleshooting.

---

## 🔐 Security Best Practices

1. **Credentials:** Store .env file with restricted permissions
```powershell
# Only SYSTEM and Administrators can read
$acl = Get-Acl "C:\BatchAnomalyReporter\.env"
$acl.SetAccessRuleProtection($true, $false)
$rule = New-Object System.Security.AccessControl.FileSystemAccessRule("SYSTEM", "FullControl", "Allow")
$acl.AddAccessRule($rule)
$rule = New-Object System.Security.AccessControl.FileSystemAccessRule("Administrators", "FullControl", "Allow")
$acl.AddAccessRule($rule)
Set-Acl -Path "C:\BatchAnomalyReporter\.env" -AclObject $acl
```

2. **AWS Credentials:** Use IAM roles instead of hardcoded keys when possible

3. **Database Password:** Use strong, unique passwords; consider Secrets Manager

4. **Network:** Restrict SQL Server and email access with firewall rules

---

## 📝 Building Your Own Installer

To create a professional installer (.exe):

```bash
# Install NSIS
# https://nsis.sourceforge.io/

# Build installer
makensis installer.nsi

# Output: BatchAnomalyReport_1.0_Installer.exe
```

Double-click to deploy on other Windows Servers.

---

## 📚 File Reference

| File | Purpose |
|------|---------|
| `batch_anomaly_report.py` | Main application code |
| `requirements.txt` | Python package list |
| `build_executable.py` | PyInstaller build script |
| `.env.example` | Configuration template |
| `installer.nsi` | NSIS installer definition |
| `deploy_windows.yml` | Ansible playbook for Windows |
| `inventory.ini` | Ansible inventory |
| `WINDOWS_SETUP.md` | Detailed Windows setup guide |

---

## 🤝 Deployment via Ansible

### Quick Start

```bash
# From your Ansible control machine:

# 1. Prepare files
mkdir -p /etc/ansible/roles/batch-anomaly
cp -r . /etc/ansible/roles/batch-anomaly/

# 2. Update inventory
ansible-inventory -i inventory.ini --list

# 3. Run deployment
ansible-playbook deploy_windows.yml \
  -i inventory.ini \
  --extra-vars "db_password=YourSQLPassword smtp_password=YourSESPassword"

# 4. Verify
ansible windows_servers -m win_shell -a "dir C:\BatchAnomalyReporter"
```

---

## 📋 Checklist for Production Deployment

- [ ] Build executable on development machine
- [ ] Test on a Windows Server 2019/2022 test machine
- [ ] Configure .env with actual database/AWS credentials
- [ ] Test database connectivity
- [ ] Test email delivery (SES must be verified)
- [ ] Verify ODBC Driver 17 installed
- [ ] Create scheduled task (or let Ansible do it)
- [ ] Test scheduled task execution
- [ ] Archive executable and .env in secure backup
- [ ] Document custom modifications (if any)

---

## 🆘 Getting Help

Check these in order:

1. **WINDOWS_SETUP.md** - Detailed Windows-specific setup
2. **Executable help:** `batch-anomaly-report.exe --help`
3. **Database issues:** `sqlcmd -S <server> -U <user>`
4. **Email issues:** AWS SES Console → Sending Statistics
5. **System issues:** Windows Event Viewer → Application logs

---

## 📄 License & Support

- Built with Python, PyInstaller, ReportLab
- Requires: SQL Server, AWS (S3/SES)
- Support: See troubleshooting section above

---

## 🚀 Next Steps

1. **Build the executable**
   ```bash
   python build_executable.py
   ```

2. **Test locally**
   ```powershell
   .\dist\batch-anomaly-report.exe --help
   .\dist\batch-anomaly-report.exe --period yesterday --skip-email
   ```

3. **Deploy to Windows Server** (via Ansible or manually)

4. **Configure .env** with your database, AWS, and email settings

5. **Run or schedule** the application

Good luck! 🎉
# standalonebuild
