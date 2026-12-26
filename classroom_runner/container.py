import json
import subprocess


def run_container(job, runtime='runsc'):
    name = 'vnoj-run-' + job.id.hex
    args = [
        'docker', 'run', '--rm', '-i', '--name', name, '--pull=never', '--network=none',
        '--runtime=' + runtime, '--cap-drop=ALL',
        '--security-opt=no-new-privileges', '--read-only', '--pids-limit=32',
        '--memory=768m', '--memory-swap=768m', '--cpus=1', '--user=65534:65534',
        '--tmpfs=/tmp:rw,exec,nosuid,nodev,size=96m,mode=1777', '--ulimit=nofile=64:64',
        '--log-driver=none', 'vnoj-classroom:cpp17',
    ]
    try:
        result = subprocess.run(args, input=json.dumps({'source': job.source, 'stdin': job.stdin}).encode(),
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=True, timeout=26)
    except subprocess.TimeoutExpired:
        subprocess.run(['docker', 'rm', '-f', name], timeout=5, capture_output=True)
        raise
    data = json.loads(result.stdout)
    if not isinstance(data, dict) or data.get('status') not in ('OK', 'CE', 'RTE', 'TLE', 'OLE'):
        raise ValueError('Unexpected worker response')
    return data
