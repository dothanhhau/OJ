"""Only fixed maintainer-written programs. Run as python -m unittest classroom_runner.test_samples."""
import unittest

from classroom_runner.execute import execute


class ExampleTests(unittest.TestCase):
    def test_io(self):
        program = '#include <iostream>\nint main(){int a,b;std::cin>>a>>b;std::cout<<a+b;}'
        self.assertEqual(execute(program, '10 20')['stdout'], '30')

    def test_empty(self):
        self.assertEqual(execute('int main(){}', '')['status'], 'OK')

    def test_ce(self):
        result = execute('int main( {', '')
        self.assertEqual(result['status'], 'CE')
        self.assertTrue(result['stderr'])

    def test_runtime_error(self):
        self.assertEqual(execute('int main(){return 1;}', '')['status'], 'RTE')

    def test_tle(self):
        self.assertEqual(execute('int main(){while(true){}}', '')['status'], 'TLE')

    def test_ole(self):
        program = '#include <cstdio>\nint main(){for(int i=0;i<80000;i++) putchar(65);}'
        result = execute(program, '')
        self.assertEqual(result['status'], 'OLE')
        self.assertLessEqual(len(result['stdout']), 65536)

    def test_address_space_cap(self):
        program = '#include <cstdlib>\nint main(){return malloc(512u<<20) ? 1 : 0;}'
        self.assertEqual(execute(program, '')['status'], 'OK')
