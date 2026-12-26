"""Generate deterministic test data for a private staging judge. Only compile the fixed examples below."""
import argparse
import random
import subprocess
import tempfile
import zipfile
from pathlib import Path

PROGRAM = """#include <iostream>
using namespace std;

long long xuLy(int a, int b) {
    return 1LL * a * b;
}

int main() {
    int a, b;
    cin >> a >> b;
    cout << xuLy(a, b);
    return 0;
}
"""
ENTRY = """#include <iostream>
#include "grader.h"
using namespace std;

int main() {
    int a, b;
    cin >> a >> b;
    cout << xuLy(a, b);
    return 0;
}
"""
HEADER = 'long long xuLy(int a, int b);\n'


def generate(directory):
    rand = random.Random(618)
    pairs = [(0, 0), (1, -1), (10**9, 10**9), (-10**9, 10**9), (100000, 100000)]
    pairs.extend((rand.randint(-10**9, 10**9), rand.randint(-10**9, 10**9)) for _ in range(45))
    for signature in (False, True):
        name = 'schoolfunc' if signature else 'schooladd'
        path = directory / name
        path.mkdir(parents=True, exist_ok=False)
        config = 'archive: cases.zip\n'
        if signature:
            config += 'signature_grader:\n  entry: grader.cpp\n  header: grader.h\n  allow_main: false\n'
            (path / 'grader.h').write_text(HEADER)
            (path / 'grader.cpp').write_text(ENTRY)
        config += 'test_cases:\n'
        with zipfile.ZipFile(path / 'cases.zip', 'w') as archive:
            for i, (a, b) in enumerate(pairs, 1):
                archive.writestr(f'{i}.inp', f'{a} {b}\n')
                archive.writestr(f'{i}.out', f'{a * b if signature else a + b}\n')
                config += f'- {{in: {i}.inp, out: {i}.out, points: 2}}\n'
        (path / 'init.yml').write_text(config)
        test = path / 'tests' / 'cpp17'
        test.mkdir(parents=True)
        (test / 'main.cpp').write_text(PROGRAM if signature else PROGRAM.replace('1LL * a * b', '1LL * a + b'))
        (test / 'test.yml').write_text('language: CPP17\ntime: 2\nmemory: 65536\nsource: main.cpp\nexpect: AC\n')


def check_samples(directory):
    from dmoj.checkers.standard import check

    for name in ('schooladd', 'schoolfunc'):
        path = directory / name
        with tempfile.TemporaryDirectory() as tmp:
            exe = str(Path(tmp) / 'test')
            # Always use trusted in-memory examples, never compile submissions on the host.
            if name == 'schoolfunc':
                src = Path(tmp) / 'main.cpp'
                src.write_text('#include "grader.h"\n#define main student_main\n' + PROGRAM)
                (Path(tmp) / 'grader.h').write_text(HEADER)
                (Path(tmp) / 'grader.cpp').write_text(ENTRY)
                args = [str(src), str(Path(tmp) / 'grader.cpp')]
            else:
                src = Path(tmp) / 'sum.cpp'
                src.write_text(PROGRAM.replace('1LL * a * b', '1LL * a + b'))
                args = [str(src)]
            subprocess.run(['g++', '-std=c++17', '-O2', *args, '-o', exe], check=True)
            with zipfile.ZipFile(path / 'cases.zip') as archive:
                for i in range(1, 51):
                    output = subprocess.check_output([exe], input=archive.read(f'{i}.inp'), timeout=2)
                    expected = archive.read(f'{i}.out')
                    good = check(output, expected, 2)
                    bad = check(b'wrong', expected, 2)
                    if not getattr(good, 'passed', good) or getattr(bad, 'passed', bad):
                        raise AssertionError((name, i, output, expected))
            print(name, '50/50 positive and 50/50 negative checks')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('directory', type=Path)
    parser.add_argument('--check-samples', action='store_true')
    args = parser.parse_args()
    generate(args.directory)
    if args.check_samples:
        check_samples(args.directory)
