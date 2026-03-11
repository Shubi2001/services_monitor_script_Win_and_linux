#!/usr/bin/env python3
"""Cross-Platform Service Monitor - Windows & Ubuntu"""

import os, sys, platform, subprocess, json, logging, smtplib, ssl, time, socket
from email.mime.text import MIMEText
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional
from dataclasses import dataclass, field, asdict

def get_server_info() -> Dict[str, str]:
    hostname = platform.node()
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
    except:
        try: ip = socket.gethostbyname(hostname)
        except: ip = "unknown"
    return {"hostname": hostname, "ip": ip}

# Load .env file
ENV_FILE = Path(__file__).parent / ".env"
try:
    from dotenv import load_dotenv
    if ENV_FILE.exists():
        load_dotenv(ENV_FILE)
        print(f"Loaded config from: {ENV_FILE}")
    else:
        print(f"WARNING: .env file not found at {ENV_FILE}")
except ImportError:
    print("WARNING: python-dotenv not installed. Run: pip install python-dotenv")

# Setup directories and logging
BASE_DIR = Path(__file__).parent
LOG_DIR, SNAPSHOT_DIR = BASE_DIR / "logs", BASE_DIR / "snapshots"
LOG_DIR.mkdir(exist_ok=True)
SNAPSHOT_DIR.mkdir(exist_ok=True)

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s', handlers=[logging.StreamHandler(sys.stdout)])
try: logging.getLogger().addHandler(logging.FileHandler(LOG_DIR / f"monitor_{datetime.now():%Y%m%d}.log", encoding='utf-8'))
except: pass
logger = logging.getLogger(__name__)

@dataclass
class ServiceStatus:
    name: str
    display_name: str
    status: str
    checked_at: str = field(default_factory=lambda: datetime.now().isoformat())

class EmailService:
    def __init__(self):
        self.enabled = os.getenv('SMTP_ENABLED', 'false').lower() == 'true'
        self.host = os.getenv('SMTP_HOST', 'smtp.gmail.com')
        self.port = int(os.getenv('SMTP_PORT', '587'))
        self.username = os.getenv('SMTP_USERNAME', '')
        self.password = os.getenv('SMTP_PASSWORD', '')
        self.use_tls = os.getenv('SMTP_USE_TLS', 'true').lower() == 'true'
        self.use_ssl = os.getenv('SMTP_USE_SSL', 'false').lower() == 'true'
        self.from_email = os.getenv('ALERT_FROM_EMAIL', self.username)
        self.from_name = os.getenv('ALERT_FROM_NAME', 'Service Monitor')
        self.to_emails = [e.strip() for e in os.getenv('ALERT_TO_EMAILS', '').split(',') if e.strip()]
        
        if not self.enabled: logger.warning("Email DISABLED - Set SMTP_ENABLED=true in .env")
        elif not self.to_emails: logger.warning("Email DISABLED - ALERT_TO_EMAILS empty"); self.enabled = False
        elif not self.username or not self.password: logger.warning("Email DISABLED - credentials missing"); self.enabled = False
        else: logger.info(f"Email ENABLED - Will send to: {', '.join(self.to_emails)}")
    
    def _send(self, subject: str, body: str) -> bool:
        if not self.enabled: return False
        try:
            msg = MIMEText(body, 'plain')
            msg['Subject'], msg['From'], msg['To'] = subject, f"{self.from_name} <{self.from_email}>", ', '.join(self.to_emails)
            if self.use_ssl:
                with smtplib.SMTP_SSL(self.host, self.port, context=ssl.create_default_context()) as server:
                    if self.username: server.login(self.username, self.password)
                    server.sendmail(self.from_email, self.to_emails, msg.as_bytes())
            else:
                with smtplib.SMTP(self.host, self.port) as server:
                    if self.use_tls: server.starttls(context=ssl.create_default_context())
                    if self.username: server.login(self.username, self.password)
                    server.sendmail(self.from_email, self.to_emails, msg.as_bytes())
            logger.info(f"Email sent: {subject}")
            return True
        except Exception as e:
            logger.error(f"Email failed: {e}")
            return False
    
    def send_alert(self, services: List[ServiceStatus], mssql_info: Dict, mongo_info: Dict, docker_info: Dict = None, service_changes: Dict = None) -> bool:
        if not self.enabled:
            logger.warning("Email not sent - SMTP not configured")
            return False
        
        docker_info, service_changes = docker_info or {}, service_changes or {}
        svc_running = [s for s in services if s.status == 'running']
        svc_stopped = [s for s in services if s.status in ('stopped', 'failed', 'error')]
        containers_running, containers_stopped = docker_info.get('running', []), docker_info.get('stopped', [])
        docker_changes = docker_info.get('changes', {})
        
        db_changes = []
        for db in mssql_info.get('databases', []):
            for c in db.get('changes', {}).get('schema', []) + db.get('changes', {}).get('data', []):
                db_changes.append({'source': 'MSSQL', 'db': db['name'], **c})
        for db in mongo_info.get('databases', []):
            for c in db.get('changes', {}).get('schema', []) + db.get('changes', {}).get('data', []):
                db_changes.append({'source': 'MongoDB', 'db': db['name'], **c})
        
        has_changes = service_changes.get('up') or service_changes.get('down') or docker_changes.get('stopped') or docker_changes.get('started') or db_changes
        if not has_changes:
            logger.info("All services running - no alert needed")
            return False
        
        logger.info("Changes detected - sending alert")
        ip = get_server_info()['ip']
        
        alerts = []
        if service_changes.get('down'): alerts.append(f"{len(service_changes['down'])} Service DOWN")
        if service_changes.get('up'): alerts.append(f"{len(service_changes['up'])} Service UP")
        if docker_changes.get('stopped'): alerts.append(f"{len(docker_changes['stopped'])} Container DOWN")
        if docker_changes.get('started'): alerts.append(f"{len(docker_changes['started'])} Container UP")
        if db_changes: alerts.append(f"{len(db_changes)} DB Change")
        
        subject = f"Services Alert {ip} {', '.join(alerts)}"
        body = f"Server {ip}\n{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n"
        
        if service_changes.get('down'):
            body += "SERVICE DOWN\n" + '\n'.join(s['display'] for s in service_changes['down']) + "\n\n"
        if service_changes.get('up'):
            body += "SERVICE UP\n" + '\n'.join(s['display'] for s in service_changes['up']) + "\n\n"
        if docker_changes.get('stopped'):
            body += "CONTAINER DOWN\n" + '\n'.join(c['name'] for c in docker_changes['stopped']) + "\n\n"
        if docker_changes.get('started'):
            body += "CONTAINER UP\n" + '\n'.join(c['name'] for c in docker_changes['started']) + "\n\n"
        if db_changes:
            body += "DB CHANGES\n" + '\n'.join(f"{c['source']} {c['db']}.{c.get('table', '?')} {c.get('type', 'change')}" for c in db_changes[:10]) + "\n\n"
        
        body += f"Services {len(svc_running)} up {len(svc_stopped)} down\nContainers {len(containers_running)} up {len(containers_stopped)} down"
        mssql_dbs, mongo_dbs = len(mssql_info.get('databases', [])), len(mongo_info.get('databases', []))
        if mssql_dbs or mongo_dbs:
            body += f"\nMSSQL {mssql_dbs} DBs {mssql_info.get('total_tables', 0)} tables\nMongoDB {mongo_dbs} DBs {mongo_info.get('total_collections', 0)} collections"
        return self._send(subject, body)

class WindowsServiceMonitor:
    IMPORTANT = ['MSSQL', 'SQL SERVER', 'MONGO', 'MYSQL', 'POSTGRES', 'REDIS', 'ELASTIC', 'W3SVC', 'IIS', 'APACHE', 'NGINX', 'DOCKER', 'JENKINS', 'RABBITMQ', 'KAFKA']
    
    def __init__(self):
        self.monitor_all = os.getenv('MONITOR_ALL_SERVICES', 'false').lower() == 'true'
        self.custom = [s.strip().upper() for s in os.getenv('CUSTOM_SERVICES', '').split(',') if s.strip()]
    
    def _is_important(self, name: str, display: str) -> bool:
        combined = (name + ' ' + display).upper()
        return self.monitor_all or any(kw in combined for kw in self.IMPORTANT + self.custom)
    
    def _categorize(self, name: str, display: str) -> str:
        upper = (name + display).upper()
        if any(db in upper for db in ['MSSQL', 'SQL SERVER', 'MONGO', 'MYSQL', 'POSTGRES', 'REDIS', 'ELASTIC']): return 'Database'
        if any(web in upper for web in ['W3SVC', 'IIS', 'APACHE', 'NGINX']): return 'Web Server'
        if 'DOCKER' in upper or 'KUBERNETES' in upper: return 'Container'
        return 'System'
    
    def _get_services(self, state: str) -> List[Dict]:
        services = []
        try:
            result = subprocess.run(f'wmic service where "state=\'{state}\'" get name,displayname,state /format:csv', capture_output=True, text=True, shell=True, timeout=60)
            for line in result.stdout.splitlines()[1:]:
                parts = line.strip().split(',')
                if len(parts) >= 4 and parts[2]:
                    name, display = parts[2].strip(), parts[1].strip()
                    if self._is_important(name, display):
                        services.append({'name': name, 'display_name': display or name, 'status': state})
        except Exception as e: logger.error(f"Error getting {state} services: {e}")
        return services
    
    def check_all(self) -> List[ServiceStatus]:
        results, seen = [], set()
        for svc in self._get_services('running') + self._get_services('stopped'):
            if svc['name'] not in seen:
                seen.add(svc['name'])
                cat = self._categorize(svc['name'], svc['display_name'])
                results.append(ServiceStatus(name=svc['name'], display_name=f"[{cat}] {svc['display_name']}", status=svc['status']))
        results.sort(key=lambda x: (x.display_name.split(']')[0], x.display_name))
        running, stopped = sum(1 for r in results if r.status == 'running'), sum(1 for r in results if r.status != 'running')
        logger.info(f"Found {running} running, {stopped} stopped important services")
        return results

class UbuntuServiceMonitor:
    IMPORTANT_SERVICES = {
        'mongod': 'MongoDB', 'mongodb': 'MongoDB', 'mysql': 'MySQL', 'mysqld': 'MySQL', 'mariadb': 'MariaDB',
        'postgresql': 'PostgreSQL', 'postgresql@14-main': 'PostgreSQL', 'redis': 'Redis', 'redis-server': 'Redis',
        'elasticsearch': 'Elasticsearch', 'cassandra': 'Cassandra', 'nginx': 'Nginx', 'apache2': 'Apache',
        'httpd': 'Apache', 'docker': 'Docker', 'containerd': 'Containerd', 'kubelet': 'Kubernetes',
        'rabbitmq-server': 'RabbitMQ', 'jenkins': 'Jenkins', 'grafana-server': 'Grafana', 'prometheus': 'Prometheus',
        'ssh': 'SSH Server', 'sshd': 'SSH Server',
    }
    
    def __init__(self):
        self.services = dict(self.IMPORTANT_SERVICES)
        self.monitor_all = os.getenv('MONITOR_ALL_SERVICES', 'false').lower() == 'true'
        for svc in os.getenv('UBUNTU_SERVICES', '').split(','):
            if svc.strip(): self.services[svc.strip()] = svc.strip()
    
    def _get_service_status(self, name: str) -> Optional[str]:
        try:
            check = subprocess.run(['systemctl', 'list-unit-files', f'{name}.service'], capture_output=True, text=True, timeout=10)
            if name not in check.stdout: return None
            result = subprocess.run(['systemctl', 'is-active', name], capture_output=True, text=True, timeout=10)
            status = result.stdout.strip().lower()
            return 'running' if status == 'active' else 'stopped' if status in ('inactive', 'failed', 'dead') else None
        except: return None
    
    def _get_all_running_services(self) -> List[Dict]:
        services = []
        try:
            result = subprocess.run(['systemctl', 'list-units', '--type=service', '--state=running', '--no-pager', '--no-legend'], capture_output=True, text=True, timeout=30)
            for line in result.stdout.splitlines():
                parts = line.split()
                if parts: services.append({'name': parts[0].replace('.service', ''), 'status': 'running'})
        except Exception as e: logger.error(f"Error getting services: {e}")
        return services
    
    def _categorize(self, name: str) -> str:
        lower = name.lower()
        if any(db in lower for db in ['mongo', 'mysql', 'maria', 'postgres', 'redis', 'elastic', 'cassandra']): return 'Database'
        if any(web in lower for web in ['nginx', 'apache', 'httpd']): return 'Web Server'
        if any(c in lower for c in ['docker', 'container', 'kube']): return 'Container'
        return 'System'
    
    def _is_important(self, name: str) -> bool:
        lower = name.lower()
        return any(kw in lower for kw in ['mongo', 'mysql', 'maria', 'postgres', 'redis', 'elastic', 'cassandra', 'nginx', 'apache', 'httpd', 'docker', 'container', 'kube', 'rabbit', 'kafka', 'jenkins', 'grafana', 'prometheus'])
    
    def check_all(self) -> List[ServiceStatus]:
        results, seen = [], set()
        logger.info("Scanning Ubuntu services...")
        running_services = self._get_all_running_services()
        logger.info(f"Found {len(running_services)} total running services")
        
        for svc in running_services:
            name = svc['name']
            if name not in seen and (self.monitor_all or self._is_important(name)):
                seen.add(name)
                cat, display = self._categorize(name), self.services.get(name, name)
                results.append(ServiceStatus(name=name, display_name=f"[{cat}] {display}", status='running'))
                logger.info(f"  [OK] {display}: running")
        
        logger.info("Checking for stopped important services...")
        for name, display in self.services.items():
            if name not in seen:
                status = self._get_service_status(name)
                if status == 'stopped':
                    seen.add(name)
                    results.append(ServiceStatus(name=name, display_name=f"[{self._categorize(name)}] {display}", status='stopped'))
                    logger.warning(f"  [!!] {display}: STOPPED")
        
        results.sort(key=lambda x: (x.display_name.split(']')[0], x.display_name))
        running, stopped = sum(1 for r in results if r.status == 'running'), sum(1 for r in results if r.status != 'running')
        logger.info(f"Found {running} running, {stopped} stopped services")
        return results

class MongoDBMonitor:
    def __init__(self, config: Dict):
        self.config, self.client = config, None
    
    def connect(self) -> bool:
        try:
            from pymongo import MongoClient
            host, port = self.config.get('host', 'localhost'), self.config.get('port', 27017)
            user, pwd = self.config.get('username', ''), self.config.get('password', '')
            uri = f"mongodb://{user}:{pwd}@{host}:{port}/" if user and pwd else f"mongodb://{host}:{port}/"
            self.client = MongoClient(uri, serverSelectionTimeoutMS=5000)
            self.client.server_info()
            logger.info(f"Connected to MongoDB at {host}:{port}")
            return True
        except Exception as e:
            logger.error(f"MongoDB connection failed: {e}")
            return False
    
    def get_full_info(self) -> Dict:
        info = {'databases': [], 'total_collections': 0, 'total_documents': 0}
        if not self.client: return info
        try:
            exclude_dbs = [d.strip() for d in os.getenv('MONGO_EXCLUDE_DBS', 'admin,local').split(',')]
            for db_name in [d for d in self.client.list_database_names() if d not in exclude_dbs]:
                db = self.client[db_name]
                collections = db.list_collection_names()
                counts = {c: db[c].count_documents({}) for c in collections}
                total = sum(counts.values())
                info['databases'].append({'name': db_name, 'collections': collections, 'collection_count': len(collections), 'doc_counts': counts, 'total_documents': total})
                info['total_collections'] += len(collections)
                info['total_documents'] += total
        except Exception as e: logger.error(f"MongoDB error: {e}")
        return info
    
    def close(self):
        if self.client: self.client.close()

class MSSQLMonitor:
    def __init__(self, config: Dict):
        self.config, self.conn = config, None
    
    def connect(self) -> bool:
        try:
            import pyodbc
            server, instance = self.config.get('server', 'localhost'), self.config.get('instance', '')
            server_str = f"{server}\\{instance}" if instance else server
            user, pwd = self.config.get('username', ''), self.config.get('password', '')
            conn_str = f"DRIVER={{ODBC Driver 17 for SQL Server}};SERVER={server_str};{'Trusted_Connection=yes;' if not user else f'UID={user};PWD={pwd};'}"
            self.conn = pyodbc.connect(conn_str, timeout=10)
            logger.info(f"Connected to MSSQL: {server_str}")
            return True
        except Exception as e:
            logger.error(f"MSSQL connection failed: {e}")
            return False
    
    def get_full_info(self) -> Dict:
        info = {'databases': [], 'total_tables': 0, 'total_rows': 0}
        if not self.conn: return info
        try:
            cursor = self.conn.cursor()
            cursor.execute("SELECT name FROM sys.databases WHERE name NOT IN ('master','tempdb','model','msdb') AND state_desc='ONLINE'")
            for db in [row[0] for row in cursor.fetchall()]:
                cursor.execute(f"SELECT TABLE_SCHEMA+'.'+TABLE_NAME FROM [{db}].INFORMATION_SCHEMA.TABLES WHERE TABLE_TYPE='BASE TABLE'")
                tables = [row[0] for row in cursor.fetchall()]
                cursor.execute(f"SELECT s.name+'.'+t.name, p.rows FROM [{db}].sys.tables t INNER JOIN [{db}].sys.schemas s ON t.schema_id=s.schema_id INNER JOIN [{db}].sys.partitions p ON t.object_id=p.object_id WHERE p.index_id IN (0,1)")
                counts = {row[0]: row[1] for row in cursor.fetchall()}
                info['databases'].append({'name': db, 'tables': tables, 'table_count': len(tables), 'row_counts': counts, 'total_rows': sum(counts.values())})
                info['total_tables'] += len(tables)
                info['total_rows'] += sum(counts.values())
            cursor.close()
        except Exception as e: logger.error(f"MSSQL error: {e}")
        return info
    
    def close(self):
        if self.conn: self.conn.close()

class DockerMonitor:
    def __init__(self):
        self.use_sudo = False
        self.available = self._check_docker()
    
    def _run_docker_cmd(self, args: List[str], timeout: int = 30) -> subprocess.CompletedProcess:
        cmd = (['sudo'] if self.use_sudo else []) + ['docker'] + args
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    
    def _check_docker(self) -> bool:
        try:
            result = subprocess.run(['docker', 'info'], capture_output=True, text=True, timeout=10)
            if result.returncode == 0:
                logger.info("Docker: Available")
                return True
            if platform.system().lower() != 'windows':
                result = subprocess.run(['sudo', 'docker', 'info'], capture_output=True, text=True, timeout=10)
                if result.returncode == 0:
                    self.use_sudo = True
                    logger.info("Docker: Available (using sudo)")
                    return True
            return False
        except FileNotFoundError:
            logger.info("Docker: Not installed")
            return False
        except: return False
    
    def get_containers(self) -> List[Dict]:
        containers = []
        if not self.available: return containers
        try:
            result = self._run_docker_cmd(['ps', '-a', '--format', '{"id":"{{.ID}}","name":"{{.Names}}","image":"{{.Image}}","status":"{{.Status}}","state":"{{.State}}"}'])
            if result.returncode != 0: return containers
            for line in result.stdout.strip().splitlines():
                if line:
                    try:
                        c = json.loads(line)
                        c['state'] = c['state'].lower()
                        containers.append(c)
                    except: pass
            logger.info(f"Docker: Found {len(containers)} containers")
            for c in containers:
                if c['state'] == 'running': logger.info(f"  [Container] {c['name']} ({c['image']}): RUNNING")
                else: logger.warning(f"  [Container] {c['name']} ({c['image']}): {c['state'].upper()}")
        except Exception as e: logger.error(f"Docker error: {e}")
        return containers
    
    def get_full_info(self) -> Dict:
        containers = self.get_containers()
        running, stopped = [c for c in containers if c['state'] == 'running'], [c for c in containers if c['state'] != 'running']
        return {'available': self.available, 'containers': containers, 'running_count': len(running), 'stopped_count': len(stopped), 'running': running, 'stopped': stopped}

class ChangeDetector:
    def __init__(self):
        self.dir = SNAPSHOT_DIR
    
    def detect_changes(self, db_key: str, tables: List[str], counts: Dict[str, int]) -> Dict:
        changes = {'schema': [], 'data': []}
        path = self.dir / f"{db_key}_snapshot.json"
        previous = json.load(open(path)) if path.exists() else None
        current = {'tables': tables, 'counts': counts, 'time': datetime.now().isoformat()}
        if previous:
            prev_tables, curr_tables = set(previous.get('tables', [])), set(tables)
            prev_counts = previous.get('counts', {})
            for t in curr_tables - prev_tables:
                changes['schema'].append({'type': 'table_added', 'table': t})
                logger.warning(f"[{db_key}] Table added: {t}")
            for t in prev_tables - curr_tables:
                changes['schema'].append({'type': 'table_removed', 'table': t})
                logger.warning(f"[{db_key}] Table removed: {t}")
            for table in tables:
                curr, prev = counts.get(table, 0), prev_counts.get(table, 0)
                if curr > prev: changes['data'].append({'type': 'insert', 'table': table, 'rows': curr - prev})
                elif curr < prev: changes['data'].append({'type': 'delete', 'table': table, 'rows': prev - curr})
        json.dump(current, open(path, 'w'), indent=2)
        return changes
    
    def detect_service_changes(self, services: List) -> Dict:
        changes = {'up': [], 'down': []}
        path = self.dir / "services_snapshot.json"
        current_state = {s.name: s.status for s in services}
        current = {'services': current_state, 'time': datetime.now().isoformat()}
        previous = json.load(open(path)) if path.exists() else None
        prev_state = previous.get('services', {}) if previous else {}
        for s in services:
            name, curr_status, prev_status = s.name, s.status, prev_state.get(s.name, 'unknown')
            display = s.display_name.replace('[Database] ', '').replace('[Web Server] ', '').replace('[System] ', '').replace('[Container] ', '')
            if curr_status in ('stopped', 'failed', 'error'):
                changes['down'].append({'name': name, 'display': display})
                logger.warning(f"[Service] DOWN: {display}")
            elif prev_status in ('stopped', 'failed', 'error') and curr_status == 'running':
                changes['up'].append({'name': name, 'display': display})
                logger.info(f"[Service] UP: {display}")
        json.dump(current, open(path, 'w'), indent=2)
        return changes
    
    def detect_docker_changes(self, containers: List[Dict]) -> Dict:
        changes = {'started': [], 'stopped': []}
        path = self.dir / "docker_snapshot.json"
        current_state = {c['name']: c['state'] for c in containers}
        current = {'containers': current_state, 'time': datetime.now().isoformat()}
        previous = json.load(open(path)) if path.exists() else None
        prev_state = previous.get('containers', {}) if previous else {}
        for c in containers:
            name, curr_state, prev_s = c['name'], c['state'], prev_state.get(c['name'], 'unknown')
            if curr_state != 'running':
                changes['stopped'].append({'name': name, 'state': curr_state})
                logger.warning(f"[Container] DOWN: {name}")
            elif prev_s != 'running' and curr_state == 'running':
                changes['started'].append({'name': name})
                logger.info(f"[Container] UP: {name}")
        json.dump(current, open(path, 'w'), indent=2)
        return changes

class ServiceMonitorApp:
    def __init__(self):
        self.os_type = platform.system().lower()
        self.email = EmailService()
        self.change_detector = ChangeDetector()
        self.service_monitor = WindowsServiceMonitor() if self.os_type == 'windows' else UbuntuServiceMonitor()
        self.docker_monitor = DockerMonitor()
        self.mssql_monitor = MSSQLMonitor({'server': os.getenv('MSSQL_SERVER', 'localhost'), 'instance': os.getenv('MSSQL_INSTANCE', ''), 'username': os.getenv('MSSQL_USER', ''), 'password': os.getenv('MSSQL_PASS', '')}) if self.os_type == 'windows' else None
        self.mongodb_monitor = MongoDBMonitor({'host': os.getenv('MONGO_HOST', 'localhost'), 'port': int(os.getenv('MONGO_PORT', '27017')), 'username': os.getenv('MONGO_USER', ''), 'password': os.getenv('MONGO_PASS', '')})
        logger.info(f"Email: {'ENABLED' if self.email.enabled else 'DISABLED'}")
    
    def run_once(self) -> Dict:
        logger.info("=" * 50)
        logger.info(f"Checking services on {self.os_type.upper()}")
        logger.info("=" * 50)
        
        services = self.service_monitor.check_all()
        mssql_info, mongo_info, docker_info = {}, {}, {}
        service_changes = self.change_detector.detect_service_changes(services)
        
        if self.docker_monitor.available:
            logger.info("Monitoring Docker containers...")
            docker_info = self.docker_monitor.get_full_info()
            logger.info(f"Docker: {docker_info['running_count']} running, {docker_info['stopped_count']} stopped")
            docker_info['changes'] = self.change_detector.detect_docker_changes(docker_info['containers'])
        
        if self.mssql_monitor and self.mssql_monitor.connect():
            logger.info("Monitoring MSSQL...")
            mssql_info = self.mssql_monitor.get_full_info()
            logger.info(f"MSSQL: {len(mssql_info.get('databases', []))} DBs, {mssql_info.get('total_tables', 0)} tables")
            for db in mssql_info.get('databases', []):
                db['changes'] = self.change_detector.detect_changes(f"mssql_{db['name']}", db['tables'], db['row_counts'])
            self.mssql_monitor.close()
        
        if self.mongodb_monitor and self.mongodb_monitor.connect():
            logger.info("Monitoring MongoDB...")
            mongo_info = self.mongodb_monitor.get_full_info()
            logger.info(f"MongoDB: {len(mongo_info.get('databases', []))} DBs, {mongo_info.get('total_collections', 0)} collections")
            for db in mongo_info.get('databases', []):
                db['changes'] = self.change_detector.detect_changes(f"mongodb_{db['name']}", db['collections'], db['doc_counts'])
                if db['changes']['schema'] or db['changes']['data']:
                    logger.warning(f"  MongoDB changes in {db['name']}: {db['changes']}")
            self.mongodb_monitor.close()
        
        logger.info("Checking if alert should be sent...")
        self.email.send_alert(services, mssql_info, mongo_info, docker_info, service_changes)
        return {'timestamp': datetime.now().isoformat(), 'host': get_server_info()['ip'], 'services': [asdict(s) for s in services], 'service_changes': service_changes, 'docker': docker_info, 'mssql': mssql_info, 'mongodb': mongo_info}
    
    def run_continuous(self, interval: int = 60):
        logger.info(f"Starting continuous monitoring (interval: {interval}s)")
        try:
            while True:
                self.run_once()
                logger.info(f"Waiting {interval}s...")
                time.sleep(interval)
        except KeyboardInterrupt:
            logger.info("Stopped")

def main():
    import argparse
    parser = argparse.ArgumentParser(description='Service Monitor')
    parser.add_argument('--interval', type=int, default=60, help='Interval (seconds)')
    parser.add_argument('--once', action='store_true', help='Run once')
    parser.add_argument('--test-email', action='store_true', help='Test email')
    args = parser.parse_args()
    
    if args.test_email:
        email = EmailService()
        if email._send("[TEST] Service Monitor", f"Test from {platform.node()} at {datetime.now()}"):
            print(f"Email sent to: {', '.join(email.to_emails)}")
        else:
            print("Email failed or not enabled")
        return
    
    app = ServiceMonitorApp()
    if args.once:
        print(json.dumps(app.run_once(), indent=2))
    else:
        app.run_continuous(args.interval)

if __name__ == '__main__':
    main()
