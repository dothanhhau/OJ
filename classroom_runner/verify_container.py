"""Smoke test the real Docker interface with fixed maintainers' examples only."""
import argparse
import uuid
from types import SimpleNamespace

from classroom_runner.container import run_container


def verify(runtime):
    samples = [
        ('#include <iostream>\nint main(){int a,b;std::cin>>a>>b;std::cout<<a+b;}', '42 -12', 'OK', '30'),
        ('int main(){}', '', 'OK', ''),
        ('int main(', '', 'CE', ''),
        ('int main(){return 1;}', '', 'RTE', ''),
        ('int main(){while(true){}}', '', 'TLE', ''),
    ]
    for source, stdin, status, output in samples:
        job = SimpleNamespace(id=uuid.uuid4(), source=source, stdin=stdin)
        result = run_container(job, runtime)
        if result['status'] != status or result['stdout'] != output:
            raise AssertionError(result)
        print(runtime, status, 'passed')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--runtime', choices=['runsc', 'runc'], default='runsc')
    verify(parser.parse_args().runtime)
