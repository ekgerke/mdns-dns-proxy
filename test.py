# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Kristo Gerke
"""Run with python3 test.py. No root privileges or network required."""
import os
from pathlib import Path
import subprocess
import unittest

SOURCE = Path(__file__).with_name('mdns-dns-proxy').read_text()
MOCKS = r'''
iptables() {
    echo "firewall $*"
    if [[ $3 == -C ]]; then [[ $ACTION == stop || $CLEANING == yes ]]; else return 0; fi
}
systemctl() { echo "system $*"; }
resolvectl() { echo "resolver $*"; }
mkdir() { :; }
rm() { CLEANING=yes; echo cleanup; }
ip() { echo '7: wg0 inet 192.0.2.1/24'; }
ss() {
    if [[ $FAIL_TCP == yes && $2 == -lnt4 ]]; then return 0; fi
    echo 'LISTEN 0 128 192.0.2.1:53 0.0.0.0:*'
}
CLEANING=no
'''


def run(action='start', address='192.0.2.1', fail='no'):
    # Capture the generated configuration on stdout, never write to /run.
    source = SOURCE.replace('> "$conf"', '>&1').replace(
        'conf=/run/systemd/resolved.conf.d/95-mdns-dns-proxy.conf',
        'conf=/dev/null/nonexistent')
    assert '/run/' not in source and '> "$conf"' not in source
    return subprocess.run(['bash', '-c', MOCKS + source, 'proxy', action],
                          env=dict(PATH=os.defpath, VPN_IF='wg0', LAN_IF='eth0',
                                   VPN_IP=address, ACTION=action, FAIL_TCP=fail),
                          text=True, capture_output=True)


class ProxyTests(unittest.TestCase):
    def test_listener(self):
        p = run()
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn('DNSStubListenerExtra=192.0.2.1', p.stdout)
        self.assertIn('resolver mdns eth0 resolve', p.stdout)
        self.assertIn('resolver mdns wg0 no', p.stdout)
        self.assertNotIn('cleanup', p.stdout)
        rules = [line for line in p.stdout.splitlines() if '-I INPUT' in line]
        self.assertEqual(len(rules), 6)
        for proto in ('tcp', 'udp'):
            group = [r for r in rules if f'-p {proto} --dport 53' in r]
            self.assertEqual(len(group), 3)
            self.assertTrue(group[0].endswith('-j DROP'))
            for dev in ('lo', 'wg0'):
                self.assertTrue(any(f'-i {dev} ' in r and r.endswith('-j ACCEPT') for r in group))

    def test_wrong_address(self):
        for addr in ('192.0.2.9', '0.0.0.0', '192.0.2.1/24', 'not-an-ip'):
            p = run(address=addr)
            self.assertNotEqual(p.returncode, 0)
            self.assertNotIn('firewall', p.stdout)

    def test_listener_failure(self):
        p = run(fail='yes')
        self.assertNotEqual(p.returncode, 0)
        self.assertIn('cleanup', p.stdout)
        self.assertEqual(p.stdout.count('-D INPUT'), 6)

    def test_stop(self):
        p = run('stop')
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(p.stdout.count('-D INPUT'), 6)
        self.assertLess(p.stdout.index('system restart'), p.stdout.index('-D INPUT'))


if __name__ == '__main__':
    unittest.main()
