"""Output worker safety, filesystem scan/read isolation, and mobile gallery tests."""
import asyncio
from dataclasses import replace
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from unittest.mock import patch

import pytest
from aiohttp.test_utils import TestClient, TestServer
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest

from comfyui_control.background_process import BackgroundProcess, run_background
from comfyui_control.config import Config
from comfyui_control.controller import Controller
from comfyui_control.launch_script import create_launch_script
from comfyui_control.mobile.server import MobileHTTP
from comfyui_control.mobile.service import MobileService
from comfyui_control.mobile.settings import MobileSettings
from comfyui_control.network_output import specification, units, install_mount, _system_command, probe

WORKER = str(Path(__file__).resolve().parents[1] / 'comfyui_control' / 'network_output.py')


def worker_command(operation, *args):
    return [sys.executable, '-I', WORKER, operation, *map(str, args)]


def wait(predicate, timeout=5):
    until = time.monotonic() + timeout
    while not predicate() and time.monotonic() < until:
        QTest.qWait(10)
    assert predicate()


@pytest.mark.parametrize('server,export', [('nas.example', '/images'), ('192.0.2.10', '/images/'), ('2001:db8::1', '/images')])
def test_mount_names_and_unit_definitions_are_data_only(tmp_path, server, export):
    spec = specification(server, export)
    assert spec['where'].startswith('/mnt/comfyui-nfs-')
    assert len(units(spec)) == 1
    assert not any("[Install]" in value or "[Automount]" in value for value in units(spec).values())
    escaped = subprocess.check_output(['systemd-escape', '--path', spec['where']], text=True).strip() if shutil.which('systemd-escape') else spec['unit']
    assert spec['unit'] == escaped
    for name, contents in units(spec).items():
        (tmp_path / name).write_text(contents)
        assert 'ExecStart=' not in contents


@pytest.mark.parametrize('server,export', [('nas.example', '/images'), ('192.0.2.10', '/images/'), ('2001:db8::1', '/images')])
def test_generated_mounts_pass_native_systemd_validation(tmp_path, server, export):
    if not shutil.which('systemd-analyze'):
        pytest.skip('systemd-analyze is not installed')
    if not Path('/run/systemd').is_dir() and os.geteuid() != 0:
        pytest.skip('Native systemd validation requires /run/systemd, absent in this unprivileged build root')
    for name, contents in units(specification(server, export)).items():
        (tmp_path / name).write_text(contents)
    result = subprocess.run(['systemd-analyze', 'verify', *map(str, tmp_path.iterdir())], capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.parametrize('server,export', [
    ('https://nas', '/images'), ('nas;reboot', '/images'), ('-bad', '/images'),
    ('nas', '/images\nOptions=exec'), ('nas', '/images/../etc'), ('nas', '/images%h'),
    ('nas', '/images with spaces'), ('fe80::1%eth0', '/images'), ('fe80::1%x\nWhere=/etc', '/images'),
])
def test_invalid_mount_inputs_are_rejected(server, export):
    with pytest.raises(ValueError):
        specification(server, export)


def test_setup_is_never_run_without_administrator_authorization(monkeypatch):
    monkeypatch.setattr('comfyui_control.network_output.os.geteuid', lambda: 1000)
    with pytest.raises(ValueError, match='administrator'):
        install_mount(specification('nas', '/images'))


def test_setup_reports_system_command_error_instead_of_hiding_stderr():
    with pytest.raises(ValueError, match='Enabling the NFS automount failed.*permission denied by systemd'):
        _system_command([sys.executable, '-c', 'import sys; print("permission denied by systemd",file=sys.stderr);sys.exit(2)'],
                        'Enabling the NFS automount', 2)


def test_connection_error_identifies_server_and_nfs_port():
    with patch.object(Path, 'is_file', autospec=True, side_effect=lambda path: path.suffix == '.mount'), patch('comfyui_control.network_output.socket.create_connection', side_effect=OSError('Connection refused')):
        with pytest.raises(ValueError, match='nas.*TCP port 2049.*Connection refused'):
            probe(specification('nas', '/images'))


def test_mounted_but_unwritable_export_is_distinguished_from_connection_failure():
    from contextlib import nullcontext
    with patch.object(Path, 'is_file', autospec=True, side_effect=lambda path: path.suffix == '.mount'), \
         patch('comfyui_control.network_output.os.scandir'), \
         patch('comfyui_control.network_output.socket.create_connection', return_value=nullcontext()), \
         patch('comfyui_control.network_output.mounted', return_value=True), \
         patch('comfyui_control.network_output.tempfile.mkstemp', side_effect=PermissionError('Permission denied')):
        with pytest.raises(ValueError, match='nas:/images is mounted.*UID.*GID.*Permission denied'):
            probe(specification('nas', '/images'))


def test_runtime_output_never_persists_and_ordinary_output_folder_works(tmp_path):
    (tmp_path / 'main.py').touch()
    config = Config(comfy_dir=str(tmp_path), python=sys.executable, arguments='--output-directory "/old path" --port 8188', output_dir='/old-browser-folder')
    assert config.folder('output') == Path('/old-browser-folder')
    assert config.command()[-4:] == ['--port', '8188', '--output-directory', '/old-browser-folder']
    active = replace(config, session_output_dir='/mnt/example', session_network_output=True)
    path = tmp_path / 'config.json'
    active.save(path)
    assert 'session_output' not in path.read_text() and 'session_network' not in path.read_text()
    assert Config.load(path).folder('output') == Path('/old-browser-folder')


def test_script_output_routing_requires_forwarding_and_preserves_source(tmp_path):
    (tmp_path / 'main.py').touch()
    script = tmp_path / 'start.sh'
    mounted = tmp_path / 'mounted-output'
    config = Config(comfy_dir=str(tmp_path), mode='script', script=str(script), output_dir=str(mounted))
    script.write_text('exec python main.py\n')
    with pytest.raises(ValueError, match='does not accept'):
        config.validate()
    script.write_text('exec python main.py --output-directory /wrong "$@"\n')
    with pytest.raises(ValueError, match='hardcodes'):
        config.validate()
    script.write_text('exec python main.py "$@"\n')
    config.validate()
    original = script.read_bytes()
    assert config.command()[-2:] == ['--output-directory', str(mounted)]
    assert script.read_bytes() == original


@pytest.mark.parametrize('script_mode', [False, True])
def test_real_owned_process_writes_to_selected_output_path(app, tmp_path, script_mode):
    (tmp_path / 'main.py').write_text('import argparse, pathlib\np=argparse.ArgumentParser()\np.add_argument("--output-directory")\na=p.parse_args()\nd=pathlib.Path(a.output_directory)\nd.mkdir(parents=True,exist_ok=True)\n(d/"result.txt").write_text("saved")\n')
    custom = tmp_path / 'mounted'
    config = Config(comfy_dir=str(tmp_path), python=sys.executable, output_dir=str(custom))
    if script_mode:
        script = tmp_path / 'start.sh'
        create_launch_script(tmp_path, script, [], sys.executable)
        config = replace(config, mode='script', script=str(script), managed_script=True)
    controller = Controller(config)
    controller.start()
    wait(lambda: controller.process is None)
    assert (custom / 'result.txt').read_text() == 'saved'
    controller.shutdown()


def test_worker_concurrency_is_bounded_and_cancel_does_not_wait_for_io():
    jobs = [BackgroundProcess([sys.executable, '-c', 'import time; time.sleep(60)']) for _ in range(4)]
    try:
        with pytest.raises(OSError, match='busy'):
            BackgroundProcess([sys.executable, '-c', 'pass'])
    finally:
        started = time.monotonic()
        for job in jobs:
            job.cancel()
        assert time.monotonic() - started < 1
    wait(lambda: all(job.process.poll() is not None for job in jobs))
    job = BackgroundProcess([sys.executable, '-c', 'print("ready")'])
    wait(lambda: job.process.poll() is not None)
    assert job.poll().strip() == b'ready'


def test_isolated_file_worker_keeps_metadata_and_rejects_symlinks(tmp_path):
    async def scenario():
        image = QImage(16, 24, QImage.Format.Format_RGB32)
        image.fill(0)
        image.setText('prompt', json.dumps({'text': {'class_type': 'Text', 'inputs': {'text': 'saved prompt'}}}))
        assert image.save(str(tmp_path / 'one.png'))
        descriptor = {'filename': 'one.png', 'subfolder': '', 'type': 'output', 'id': 'one'}
        found = json.loads(await run_background(worker_command('scan', tmp_path), [descriptor]))
        assert found['found'][0][2] == 'one.png' and 'one' in found['valid']
        contents = await run_background(worker_command('read', tmp_path), descriptor)
        from comfyui_control.mobile.image_metadata import png_details
        details = png_details(contents, {})
        assert details['image'] == {'width': 16, 'height': 24}
        assert details['positive'][0]['value'] == 'saved prompt'
        (tmp_path / 'link.png').symlink_to(tmp_path / 'one.png')
        for name in ('link.png', '../one.png'):
            with pytest.raises(FileNotFoundError):
                await run_background(worker_command('read', tmp_path), {**descriptor, 'filename': name})
    asyncio.run(scenario())


def test_network_gallery_http_privacy_deletion_and_unavailable_share(tmp_path):
    async def scenario():
        output = tmp_path / 'network'
        output.mkdir()
        image = QImage(12, 20, QImage.Format.Format_RGB32)
        image.fill(0)
        image.setText('prompt', 'private image metadata')
        assert image.save(str(output / 'one.png'))
        service = MobileService(tmp_path / 'data', MobileSettings(), output, network_output=True)
        service.jobs['job'] = {'id': 'job', 'owner': 'someone-else', 'created': 1}
        ref = service.image_ref({'filename': 'one.png'}, 'job')
        service.jobs['job']['images'] = [dict(ref)]
        client = TestClient(TestServer(MobileHTTP(service).app()))
        await client.start_server()
        try:
            await client.get('/api/session')
            gallery = await (await client.get('/api/gallery')).json()
            assert len(gallery) == 1 and gallery[0]['job'] is None
            response = await client.get(gallery[0]['url'])
            assert response.status == 200
            assert b'private image metadata' not in await response.read()
            assert (await client.get(gallery[0]['thumbnail'])).status == 200
            assert (await (await client.get('/api/images/' + ref['id'] + '/details')).json())['restricted']
            (output / 'one.png').unlink()
            assert (await client.get(gallery[0]['url'])).status == 404
            assert await (await client.get('/api/gallery?refresh=1')).json() == []
            service.change_output(specification('nas', '/images')['where'], network_output=True)
            response = await client.get('/api/gallery?refresh=1')
            assert response.status == 503
        finally:
            await client.close()
    asyncio.run(scenario())
