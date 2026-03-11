# Cross-Platform Service Monitor

A Python script that monitors services on both Windows and Ubuntu systems, with database change tracking capabilities and email alerting.

## Features

### Windows
- **MSSQL Server**: Monitors Microsoft SQL Server service status (running/stopped)
- **IIS**: Monitors Internet Information Services status (running/stopped)

### Ubuntu
- **Service Monitoring**: Monitors MongoDB, MySQL, and PostgreSQL service status
- **Schema Tracking**: Detects changes in database schema (tables/collections, columns/fields)
- **Data Change Detection**: Logs INSERT, UPDATE, and DELETE operations

### Email Alerting (Both Platforms)
- **SMTP Support**: Configurable via `.env` file
- **HTML & Plain Text**: Beautiful HTML emails with plain text fallback
- **Multiple Recipients**: Support for TO and CC recipients
- **Configurable Triggers**: Alert on service down, schema changes, or data changes
- **Multiple SMTP Providers**: Gmail, Outlook, SendGrid, Mailgun, Amazon SES, etc.

## Installation

### 1. Clone or download the script

### 2. Install dependencies

**On Ubuntu (for database monitoring):**
```bash
pip install -r requirements.txt
```

**On Windows:**
No additional dependencies needed for service monitoring.

### 3. Database Driver Installation (Ubuntu only)

```bash
# For MongoDB
pip install pymongo

# For MySQL
pip install mysql-connector-python

# For PostgreSQL
pip install psycopg2-binary
```

### 4. Configure Email Alerts (Optional)

```bash
# Copy the sample environment file
cp .env.sample .env

# Edit .env with your SMTP settings
# On Windows: notepad .env
# On Ubuntu: nano .env
```

## Usage

### Basic Usage

```bash
# Run once and exit
python services_monitor.py --once

# Run continuously (default: 60 second interval)
python services_monitor.py

# Run with custom interval (e.g., 30 seconds)
python services_monitor.py --interval 30
```

### Database Connection Options (Ubuntu)

```bash
# MongoDB connection
python services_monitor.py --mongo-host localhost --mongo-port 27017 --mongo-db mydb --mongo-user admin --mongo-pass secret

# MySQL connection
python services_monitor.py --mysql-host localhost --mysql-port 3306 --mysql-db mydb --mysql-user root --mysql-pass secret

# PostgreSQL connection
python services_monitor.py --pg-host localhost --pg-port 5432 --pg-db mydb --pg-user postgres --pg-pass secret
```

### Using Configuration File

Create a `config.json`:

```json
{
  "mongodb": {
    "host": "localhost",
    "port": 27017,
    "database": "mydb",
    "username": "admin",
    "password": "secret"
  },
  "mysql": {
    "host": "localhost",
    "port": 3306,
    "database": "mydb",
    "username": "root",
    "password": "secret"
  },
  "postgresql": {
    "host": "localhost",
    "port": 5432,
    "database": "mydb",
    "username": "postgres",
    "password": "secret"
  }
}
```

Then run:
```bash
python services_monitor.py --config config.json
```

### Email Alert Configuration

1. **Copy the sample environment file:**
```bash
cp .env.sample .env
```

2. **Edit `.env` with your SMTP settings:**

#### Gmail Example
```env
SMTP_ENABLED=true
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USERNAME=your-email@gmail.com
SMTP_PASSWORD=your-app-password
SMTP_USE_TLS=true
SMTP_USE_SSL=false

ALERT_FROM_EMAIL=your-email@gmail.com
ALERT_FROM_NAME=Service Monitor
ALERT_TO_EMAILS=admin@example.com,team@example.com

ALERT_ON_SERVICE_DOWN=true
ALERT_ON_SCHEMA_CHANGE=true
ALERT_ON_DATA_CHANGE=false
```

> **Important for Gmail:** You must use an [App Password](https://support.google.com/accounts/answer/185833) instead of your regular password.

#### Office 365 / Outlook Example
```env
SMTP_ENABLED=true
SMTP_HOST=smtp.office365.com
SMTP_PORT=587
SMTP_USERNAME=your-email@outlook.com
SMTP_PASSWORD=your-password
SMTP_USE_TLS=true
SMTP_USE_SSL=false
```

#### SendGrid Example
```env
SMTP_ENABLED=true
SMTP_HOST=smtp.sendgrid.net
SMTP_PORT=587
SMTP_USERNAME=apikey
SMTP_PASSWORD=your-sendgrid-api-key
SMTP_USE_TLS=true
SMTP_USE_SSL=false
```

3. **Test email configuration:**
```bash
python services_monitor.py --test-email
```

### Alert Types

| Environment Variable | Description | Default |
|---------------------|-------------|---------|
| `ALERT_ON_SERVICE_DOWN` | Send alert when service is stopped/failed | `true` |
| `ALERT_ON_SCHEMA_CHANGE` | Send alert when database schema changes | `true` |
| `ALERT_ON_DATA_CHANGE` | Send alert on INSERT/UPDATE/DELETE | `false` |

## Output

### Logs
- All logs are stored in the `logs/` directory
- Daily log files: `service_monitor_YYYYMMDD.log`
- JSON results: `monitor_result_YYYYMMDD_HHMMSS.json`

### Snapshots
- Schema and data snapshots are stored in `snapshots/` directory
- Used for detecting changes between monitoring cycles

## Example Output

### Windows
```
============================================================
Checking services on WINDOWS
============================================================
[Windows] Microsoft SQL Server: running
[Windows] Microsoft SQL Server Express: not_installed
[Windows] IIS (World Wide Web Publishing Service): running
[Windows] IIS Admin Service: running
```

### Ubuntu
```
============================================================
Checking services on LINUX
============================================================
[Ubuntu] MongoDB: running
[Ubuntu] MySQL: running
[Ubuntu] PostgreSQL: running
----------------------------------------
Monitoring database: mongodb
----------------------------------------
Tables/Collections: ['users', 'orders', 'products']
[mongodb] Data change: 5 rows INSERTED into orders
----------------------------------------
Monitoring database: mysql
----------------------------------------
Tables/Collections: ['customers', 'invoices']
[mysql] Schema change: Column added to customers: email_verified
----------------------------------------
Monitoring database: postgresql
----------------------------------------
Tables/Collections: ['accounts', 'transactions']
[postgresql] Data change: Data UPDATED in transactions
```

## Services Monitored

### Windows Services
| Service Name | Description |
|--------------|-------------|
| MSSQLSERVER | Microsoft SQL Server |
| MSSQL$SQLEXPRESS | Microsoft SQL Server Express |
| W3SVC | IIS World Wide Web Publishing Service |
| IISADMIN | IIS Admin Service |

### Ubuntu Services
| Service Name | Description |
|--------------|-------------|
| mongod | MongoDB |
| mysql | MySQL |
| postgresql | PostgreSQL |

## Change Detection

### Schema Changes Detected
- New tables/collections added
- Tables/collections removed
- New columns/fields added
- Columns/fields removed
- Column/field type modifications

### Data Changes Detected
- **INSERT**: Row count increased
- **DELETE**: Row count decreased
- **UPDATE**: Same row count but different content checksum

## Requirements

- Python 3.7+
- Windows: No additional packages (uses `sc query`)
- Ubuntu: `systemctl` for service checking, database drivers for DB monitoring

## Troubleshooting

### "pymongo not installed"
```bash
pip install pymongo
```

### "mysql-connector-python not installed"
```bash
pip install mysql-connector-python
```

### "psycopg2 not installed"
```bash
pip install psycopg2-binary
```

### "python-dotenv not installed"
```bash
pip install python-dotenv
```

### Permission denied on Ubuntu
```bash
# May need sudo for systemctl on some systems
sudo python services_monitor.py
```

### Cannot connect to database
- Ensure the database service is running
- Check firewall settings
- Verify credentials
- Check if the database allows remote connections (if not localhost)

### Email alerts not working

1. **Test your configuration:**
```bash
python services_monitor.py --test-email
```

2. **Check .env file exists** in the same directory as the script

3. **Verify SMTP settings:**
   - `SMTP_ENABLED=true`
   - `ALERT_TO_EMAILS` is not empty
   - Correct `SMTP_HOST` and `SMTP_PORT`

4. **Gmail specific:**
   - Enable 2-Factor Authentication
   - Generate an [App Password](https://support.google.com/accounts/answer/185833)
   - Use the App Password in `SMTP_PASSWORD`

5. **Firewall:** Ensure port 587 (TLS) or 465 (SSL) is not blocked

6. **Check logs:** Look in `logs/` folder for error messages

### Common SMTP Errors

| Error | Solution |
|-------|----------|
| `SMTPAuthenticationError` | Check username/password. For Gmail, use App Password |
| `Connection refused` | Check SMTP_HOST and SMTP_PORT, verify firewall |
| `SSL/TLS error` | Try switching between SMTP_USE_TLS and SMTP_USE_SSL |
| `Recipient rejected` | Verify ALERT_TO_EMAILS format |

## Environment Variables Reference

| Variable | Description | Default |
|----------|-------------|---------|
| `SMTP_ENABLED` | Enable email alerts | `false` |
| `SMTP_HOST` | SMTP server hostname | `smtp.gmail.com` |
| `SMTP_PORT` | SMTP server port | `587` |
| `SMTP_USERNAME` | SMTP login username | - |
| `SMTP_PASSWORD` | SMTP login password | - |
| `SMTP_USE_TLS` | Use STARTTLS | `true` |
| `SMTP_USE_SSL` | Use SSL connection | `false` |
| `ALERT_FROM_EMAIL` | Sender email address | (SMTP_USERNAME) |
| `ALERT_FROM_NAME` | Sender display name | `Service Monitor` |
| `ALERT_TO_EMAILS` | Recipient emails (comma-separated) | - |
| `ALERT_CC_EMAILS` | CC emails (comma-separated) | - |
| `ALERT_ON_SERVICE_DOWN` | Alert on service down | `true` |
| `ALERT_ON_SCHEMA_CHANGE` | Alert on schema change | `true` |
| `ALERT_ON_DATA_CHANGE` | Alert on data change | `false` |

## License

MIT License
