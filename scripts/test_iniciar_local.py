"""Testes locais do supervisor, sem MongoDB, npm ou dependencias externas."""
import http.server
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

import iniciar_local as local


class ReadinessTests(unittest.TestCase):
    def test_http_401_is_ready_but_503_is_not(self):
        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(401 if self.path == '/protected' else 503)
                self.end_headers()

            def log_message(self, *args):
                pass

        class Running:
            def poll(self):
                return None

        with http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            url = f'http://127.0.0.1:{server.server_port}'
            try:
                local.wait_ready({'api': (Running(), url + '/protected', {200, 401})}, 2)
                with self.assertRaisesRegex(RuntimeError, 'Tempo esgotado'):
                    local.wait_ready({'api': (Running(), url + '/unavailable', {200, 401})}, 1)
            finally:
                server.shutdown()
                thread.join()

    def test_dead_service_is_not_ready(self):
        class Dead:
            returncode = 7

            def poll(self):
                return self.returncode

        with self.assertRaisesRegex(RuntimeError, 'api encerrou'):
            local.wait_ready({'api': (Dead(), 'http://127.0.0.1:1', {200, 401})}, 1)


@unittest.skipUnless(os.name == 'nt', 'Job Objects requerem Windows')
class WindowsProcessTests(unittest.TestCase):
    def test_keyboard_interrupt_in_main_cleans_up_without_opening_browser(self):
        children = []
        original_env = dict(os.environ)

        def interrupt_preparation(supervisor, *args):
            children.append(supervisor.start('interrompido',
                            [sys.executable, '-c', 'import time; time.sleep(60)'],
                            local.ROOT, os.environ.copy()))
            raise KeyboardInterrupt

        with mock.patch.object(sys, 'argv', ['iniciar_local.py']), \
                mock.patch.object(local, 'prepare_python', side_effect=interrupt_preparation), \
                mock.patch.object(local, 'check_ports'), \
                mock.patch.object(local.webbrowser, 'open') as browser:
            self.assertEqual(local.main(), 130)
            browser.assert_not_called()
        self.assertTrue(children)
        self.assertIsNotNone(children[0].poll())
        self.assertEqual(dict(os.environ), original_env)

    def test_occupied_port_is_preserved(self):
        with socket.socket() as listener:
            listener.bind(('127.0.0.1', 3005))
            listener.listen()
            with self.assertRaisesRegex(RuntimeError, 'Porta 3005'):
                local.check_ports()
            with socket.create_connection(('127.0.0.1', 3005), timeout=1):
                pass

    def test_cleanup_kills_descendants_and_preserves_foreign_process(self):
        base = local.ROOT / 'logs' / 'local'
        base.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='test-', dir=base) as folder:
            supervisor = local.Supervisor(Path(folder))
            # Processo de outra execucao nao pertence ao Job do supervisor.
            foreign = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'],
                                       creationflags=subprocess.CREATE_NO_WINDOW)
            pid_file = Path(folder) / 'descendant.pid'
            child_code = f'import os,time; open({str(pid_file)!r}, "w").write(str(os.getpid())); time.sleep(60)'
            parent_code = f'import subprocess,sys; subprocess.run([sys.executable, "-c", {child_code!r}])'
            handle = None
            try:
                parent = supervisor.start('tree', [sys.executable, '-c', parent_code], local.ROOT, os.environ.copy())
                deadline = time.monotonic() + 15
                while not pid_file.exists() and time.monotonic() < deadline:
                    self.assertIsNone(parent.poll())
                    time.sleep(0.1)
                self.assertTrue(pid_file.exists(), 'descendente nao iniciou')
                api = local.ctypes.WinDLL('kernel32', use_last_error=True)
                api.OpenProcess.argtypes = [local.wintypes.DWORD, local.wintypes.BOOL, local.wintypes.DWORD]
                api.OpenProcess.restype = local.wintypes.HANDLE
                api.WaitForSingleObject.argtypes = [local.wintypes.HANDLE, local.wintypes.DWORD]
                api.CloseHandle.argtypes = [local.wintypes.HANDLE]
                handle = api.OpenProcess(0x100000, False, int(pid_file.read_text()))
                self.assertTrue(handle)
                self.assertEqual(api.WaitForSingleObject(handle, 0), 258)  # ainda vivo
                supervisor.close()
                self.assertIsNotNone(parent.poll())
                self.assertEqual(api.WaitForSingleObject(handle, 5000), 0)  # descendente encerrado
                self.assertIsNone(foreign.poll(), 'processo externo foi atingido')
            finally:
                supervisor.close()
                foreign.terminate()
                foreign.wait(timeout=5)
                if handle:
                    api.CloseHandle(handle)


if __name__ == '__main__':
    unittest.main(verbosity=2)
