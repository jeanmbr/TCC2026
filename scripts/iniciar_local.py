"""Supervisor Windows local, independente do inicializador remoto (stdlib)."""
import argparse
import ctypes
from ctypes import wintypes
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import webbrowser

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / 'backend'
FRONTEND = ROOT / 'frontend'
LOCAL_ENV = {
    'PORTA': '3005',
    'VUE_APP_API_BASE_URL': 'http://localhost:3005/api/v1',
    'CORRECAO_URL': 'http://127.0.0.1:5000',
    'TRUSTED_PROXY_HOPS': '0',
    'PYTHONUTF8': '1',
    'PYTHONUNBUFFERED': '1',
    'FLASK_DEBUG': '0',
    'NODE_ENV': 'development',
}


class WindowsJob:
    """Job exclusivo: o Windows encerra seus descendentes ao fechar o handle."""
    def __init__(self):
        class Basic(ctypes.Structure):
            _fields_ = [('PerProcessUserTimeLimit', ctypes.c_int64),
                        ('PerJobUserTimeLimit', ctypes.c_int64),
                        ('LimitFlags', wintypes.DWORD),
                        ('MinimumWorkingSetSize', ctypes.c_size_t),
                        ('MaximumWorkingSetSize', ctypes.c_size_t),
                        ('ActiveProcessLimit', wintypes.DWORD),
                        ('Affinity', ctypes.c_size_t),
                        ('PriorityClass', wintypes.DWORD),
                        ('SchedulingClass', wintypes.DWORD)]

        class IO(ctypes.Structure):
            _fields_ = [(name, ctypes.c_uint64) for name in
                        ('ReadOperationCount', 'WriteOperationCount', 'OtherOperationCount',
                         'ReadTransferCount', 'WriteTransferCount', 'OtherTransferCount')]

        class Extended(ctypes.Structure):
            _fields_ = [('BasicLimitInformation', Basic), ('IoInfo', IO),
                        ('ProcessMemoryLimit', ctypes.c_size_t),
                        ('JobMemoryLimit', ctypes.c_size_t),
                        ('PeakProcessMemoryUsed', ctypes.c_size_t),
                        ('PeakJobMemoryUsed', ctypes.c_size_t)]

        self.api = ctypes.WinDLL('kernel32', use_last_error=True)
        self.api.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
        self.api.CreateJobObjectW.restype = wintypes.HANDLE
        self.api.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int,
                                                     ctypes.c_void_p, wintypes.DWORD]
        self.api.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        self.api.CloseHandle.argtypes = [wintypes.HANDLE]
        self.handle = self.api.CreateJobObjectW(None, None)
        if not self.handle:
            raise ctypes.WinError(ctypes.get_last_error())
        info = Extended()
        info.BasicLimitInformation.LimitFlags = 0x2000  # KILL_ON_JOB_CLOSE
        if not self.api.SetInformationJobObject(self.handle, 9, ctypes.byref(info), ctypes.sizeof(info)):
            error = ctypes.WinError(ctypes.get_last_error())
            self.close()
            raise error

    def assign(self, process):
        if not self.api.AssignProcessToJobObject(self.handle, wintypes.HANDLE(int(process._handle))):
            raise ctypes.WinError(ctypes.get_last_error())

    def close(self):
        if self.handle:
            self.api.CloseHandle(self.handle)
            self.handle = None


def worker():
    # O supervisor associa este processo ao Job ANTES de liberar a execucao.
    # Isso evita a corrida em que npm criaria filhos fora do Job.
    config = json.loads(sys.stdin.readline())
    with subprocess.Popen(config['command'], cwd=config['cwd'], stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, text=True, encoding='utf-8',
                          errors='replace') as process:
        for line in process.stdout:
            # Erros de bibliotecas nao devem registrar URIs com credenciais.
            line = re.sub(r'mongodb(?:\+srv)?://[^\s\'"<>]+', '[MongoDB URI omitida]', line)
            line = re.sub(r'(https?://)[^\s/@]+:[^\s/@]+@', r'\1[credenciais omitidas]@', line)
            print(line, end='', flush=True)
        return process.wait()


class Supervisor:
    def __init__(self, log_dir):
        self.log_dir = log_dir
        self.children = []

    def start(self, name, command, cwd, env):
        job = WindowsJob()
        log_path = self.log_dir / f'{name}.log'
        log = log_path.open('a', encoding='utf-8')
        process = None
        try:
            process = subprocess.Popen(
                [sys.executable, '-u', str(Path(__file__).resolve()), '--worker'],
                cwd=ROOT, env=env, stdin=subprocess.PIPE, stdout=log, stderr=log,
                creationflags=subprocess.CREATE_NO_WINDOW,
                text=True, encoding='utf-8')
            job.assign(process)
            self.children.append((process, job, log))
            process.stdin.write(json.dumps({'command': [str(x) for x in command], 'cwd': str(cwd)}) + '\n')
            process.stdin.close()
            return process
        except BaseException:
            if process is not None and process.poll() is None:
                process.kill()
                process.wait()
            job.close()
            log.close()
            raise

    def run(self, name, command, cwd, env):
        print(f'  {name}... (log: {self.log_dir / (name + ".log")})', flush=True)
        process = self.start(name, command, cwd, env)
        while process.poll() is None:
            time.sleep(0.2)
        if process.returncode:
            detail = ''
            output = (self.log_dir / f'{name}.log').read_text(encoding='utf-8', errors='replace')
            if 'getaddrinfo failed' in output or 'NameResolutionError' in output:
                detail = ' Falha de DNS ao acessar o repositorio de pacotes; compatibilidade ainda nao verificada.'
            elif 'No matching distribution' in output:
                detail = (' Confira as versoes fixadas e a compatibilidade do Python. '
                          'Python 3.12 e a versao de referencia do projeto.')
            raise RuntimeError(f'{name} falhou (codigo {process.returncode}). Consulte o log acima.' + detail)

    def close(self):
        # Um segundo Ctrl+C nao pode interromper a limpeza das arvores de processos.
        previous = signal.signal(signal.SIGINT, signal.SIG_IGN)
        try:
            self._close_all()
        finally:
            signal.signal(signal.SIGINT, previous)

    def _close_all(self):
        for process, job, log in reversed(self.children):
            job.close()
            process.wait(timeout=15)
            log.close()
        self.children.clear()


def check_ports():
    for port in (3004, 3005, 5000):
        for family, host in ((socket.AF_INET, '0.0.0.0'), (socket.AF_INET6, '::')):
            with socket.socket(family, socket.SOCK_STREAM) as sock:
                if family == socket.AF_INET6:
                    sock.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                try:
                    sock.bind((host, port))
                except OSError as error:
                    if family == socket.AF_INET6 and error.winerror in (10047, 10049):
                        continue
                    raise RuntimeError(f'Porta {port} ocupada ou indisponivel. '
                                       'Encerre o programa que a utiliza e tente novamente; '
                                       'nenhum processo existente sera encerrado.') from None


def fingerprint(paths, extra):
    digest = hashlib.sha256(extra.encode())
    for path in paths:
        digest.update(path.read_bytes())
    return digest.hexdigest()


def prepare_python(supervisor, name, requirements, imports, env):
    folder = BACKEND / f'.venv-{name}'
    python = folder / 'Scripts' / 'python.exe'
    stamp = folder / '.local-deps.sha256'
    if not python.is_file():
        supervisor.run(f'criar-venv-{name}', [sys.executable, '-m', 'venv', '--without-pip', folder], ROOT, env)
    if not (folder / 'Lib' / 'site-packages' / 'pip' / '__init__.py').is_file():
        supervisor.run(f'preparar-pip-{name}', [python, '-m', 'ensurepip', '--upgrade', '--default-pip'], ROOT, env)
    version = subprocess.check_output([str(python), '-c',
                                      'import sys; print(sys.version)'], text=True).strip()
    if not version.startswith(('3.12.', '3.13.')):
        raise RuntimeError(f'{folder} usa Python incompativel; recrie este ambiente com Python 3.12 ou 3.13.')
    key = fingerprint([requirements], version)
    if not stamp.exists() or stamp.read_text() != key:
        supervisor.run(f'instalar-{name}', [python, '-m', 'pip', 'install',
                       '--disable-pip-version-check', '--no-input', '-r', requirements], ROOT, env)
        supervisor.run(f'conferir-{name}', [python, '-m', 'pip', 'check'], ROOT, env)
        supervisor.run(f'importar-{name}', [python, '-c', imports], ROOT, env)
        stamp.write_text(key)
    else:
        supervisor.run(f'conferir-{name}', [python, '-m', 'pip', 'check'], ROOT, env)
        supervisor.run(f'importar-{name}', [python, '-c', imports], ROOT, env)
    return python


def wait_ready(services, timeout):
    # Ignora proxies HTTP do ambiente para verificacoes de loopback.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    pending = dict(services)
    deadline = time.monotonic() + timeout
    while pending:
        for name, (process, url, expected) in services.items():
            if process.poll() is not None:
                raise RuntimeError(f'{name} encerrou antes de concluir a inicializacao '
                                   f'(codigo {process.returncode}). Consulte {name}.log.')
        for name, (_, url, expected) in list(pending.items()):
            try:
                with opener.open(url, timeout=1) as response:
                    status = response.status
            except urllib.error.HTTPError as error:
                status = error.code
                error.close()
            except (OSError, urllib.error.URLError):
                continue
            if status in expected:
                print(f'  Pronto: {name} - HTTP {status} em {url}', flush=True)
                del pending[name]
        if time.monotonic() >= deadline and pending:
            raise RuntimeError('Tempo esgotado aguardando: ' + ', '.join(pending) +
                               '. Consulte os logs de cada servico. O navegador nao foi aberto.')
        if pending:
            time.sleep(0.5)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sem-navegador', action='store_true')
    parser.add_argument('--somente-preparar', action='store_true')
    parser.add_argument('--tempo-limite', type=int, default=180, help='segundos para prontidao (padrao: 180)')
    args = parser.parse_args()
    if os.name != 'nt' or sys.version_info[:2] not in ((3, 12), (3, 13)):
        parser.error('Use Windows com Python 3.12 (preferencial) ou 3.13.')
    if args.tempo_limite < 1:
        parser.error('--tempo-limite deve ser positivo')
    supervisor = None
    try:
        print(f'Projeto local: {ROOT}\nPython: {sys.version.split()[0]}', flush=True)
        node = shutil.which('node.exe')
        npm = shutil.which('npm.cmd')
        if not node or not npm:
            raise RuntimeError('Node.js/npm nao encontrados no PATH. Instale Node.js com npm.')
        node_version = subprocess.check_output([node, '--version'], text=True).strip()
        npm_version = subprocess.check_output([npm, '--version'], text=True).strip()
        print(f'Node.js: {node_version}; npm: {npm_version}', flush=True)
        if int(node_version.lstrip('v').split('.')[0]) < 18:
            raise RuntimeError('Use Node.js 18 ou superior (Node.js 24 detectado neste projeto).')
        if not (BACKEND / '.env').is_file():
            raise RuntimeError('backend/.env ausente. Configure seu MongoDB real antes de iniciar.')
        check_ports()
        log_dir = ROOT / 'logs' / 'local' / (time.strftime('%Y%m%d-%H%M%S') + f'-{os.getpid()}')
        log_dir.mkdir(parents=True)
        print(f'Logs desta execucao: {log_dir}\nCtrl+C encerra somente esta execucao.', flush=True)
        supervisor = Supervisor(log_dir)
        env = os.environ.copy()
        # Nao herdar uma URI de outro projeto: a API deve ler backend/.env.
        for name in ('URI_BD', 'NOME_BD', 'PYTHONHOME', 'PYTHONPATH', 'VIRTUAL_ENV'):
            env.pop(name, None)
        env.update(LOCAL_ENV)
        temp_dir = log_dir / 'tmp'
        temp_dir.mkdir()
        env.update({'TEMP': str(temp_dir), 'TMP': str(temp_dir),
                    'PIP_CACHE_DIR': str(ROOT / 'logs' / 'local' / 'pip-cache'),
                    'npm_config_cache': str(ROOT / 'logs' / 'local' / 'npm-cache')})
        api_python = prepare_python(supervisor, 'correcao', BACKEND / 'requirements.txt',
                                    'import flask, flask_cors, flask_limiter, pymongo, dotenv, bcrypt, '
                                    'requests, pandas, openpyxl, jwt, xlrd, odf', env)
        reader_python = prepare_python(supervisor, 'leitor', BACKEND / 'sistema-correcao' / 'requirements.txt',
                                       'import flask, numpy, cv2, requests', env)
        supervisor.run('validar-configuracao', [api_python, '-c',
                       'from dotenv import dotenv_values; '
                       'c=dotenv_values(".env"); '
                       'assert all(c.get(k) for k in ("URI_BD", "NOME_BD")), '
                       '"Configure URI_BD e NOME_BD em backend/.env (valores nao exibidos)"'], BACKEND, env)
        manifests = [FRONTEND / 'package.json', FRONTEND / 'package-lock.json']
        stamp = FRONTEND / 'node_modules' / '.tcc-local-deps.sha256'
        key = fingerprint(manifests, node_version + npm_version)
        if (not stamp.exists() or stamp.read_text() != key or
                not (FRONTEND / 'node_modules' / '@vue' / 'cli-service' / 'bin' / 'vue-cli-service.js').is_file()):
            supervisor.run('instalar-frontend', [npm, 'ci', '--include=dev', '--no-audit', '--no-fund'], FRONTEND, env)
            stamp.write_text(key)
        if args.somente_preparar:
            print('Dependencias instaladas e imports verificados. Servicos e MongoDB ainda nao testados.')
            return 0
        check_ports()  # A instalacao pode demorar; verifica novamente antes de iniciar.
        reader = supervisor.start('leitor', [reader_python, '-m', 'flask', '--app', 'app:app',
                                  'run', '--host', '127.0.0.1', '--port', '5000', '--no-reload'],
                                  BACKEND / 'sistema-correcao', env)
        api = supervisor.start('api', [api_python, '-u', BACKEND / 'app.py'], BACKEND, env)
        frontend = supervisor.start('frontend', [npm, 'run', 'serve', '--', '--host', 'localhost',
                                    '--port', '3004'], FRONTEND, env)
        services = {
            'leitor': (reader, 'http://127.0.0.1:5000/health', {200}),
            'api': (api, 'http://localhost:3005/api/v1/provas/', {200, 401}),
            'frontend': (frontend, 'http://localhost:3004/corretor/', {200}),
        }
        wait_ready(services, args.tempo_limite)
        print('\nOs tres servicos estao atendendo. Controle ativo; pressione Ctrl+C para encerrar.', flush=True)
        if not args.sem_navegador:
            webbrowser.open('http://localhost:3004/corretor/')
        while True:
            for name, (process, _, _) in services.items():
                if process.poll() is not None:
                    raise RuntimeError(f'{name} encerrou (codigo {process.returncode}). Consulte {name}.log.')
            time.sleep(0.5)
    except KeyboardInterrupt:
        print('\nEncerrando os processos desta execucao...', flush=True)
        return 130
    except Exception as error:
        print(f'\nERRO: {error}', file=sys.stderr, flush=True)
        if supervisor:
            print(f'Logs: {supervisor.log_dir}', file=sys.stderr)
        return 1
    finally:
        if supervisor:
            supervisor.close()


if __name__ == '__main__':
    if sys.argv[1:] == ['--worker']:
        sys.exit(worker())
    sys.exit(main())
