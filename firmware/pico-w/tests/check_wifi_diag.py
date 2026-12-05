#!/usr/bin/env python3
"""Exercise real Wi-Fi diagnostic code against driver stubs (not an RF test)."""
import subprocess
import sys

for mode, error in ((0, 0), (1, -3), (2, -4), (3, -2), (4, -1)):
    output = subprocess.check_output([sys.argv[1], str(mode)], text=True)
    assert '\x1b' not in output and '\xff' not in output
    assert 'last=not-run' in output
    if mode == 0:
        assert 'AP 1 channel=6 rssi=-41 ssid="A\\x1B[31m"' in output
        assert output.count('\nAP ') == 64
        assert 'ssid="' + '\\xFF'*32 + '"' in output
        assert 'aps=64 omitted=1 error=0' in output
    else:
        assert '\nAP ' not in output
        assert f'aps=0 omitted=0 error={error}' in output
    assert output.rstrip().endswith('radio=off')
print('Wi-Fi diagnostic: PASS (dedup/capacity, hostile SSID bytes, init/start/interface failure, timeout, cleanup, timer wrap)')
for mode in range(5, 12):
    output = subprocess.check_output([sys.argv[1], str(mode)], text=True)
    assert 'secret' not in output and '\x1b' not in output
    assert output.rstrip().endswith('join test PASS')
    if mode in (5, 9, 10):
        assert 'WIFI state=connected link=3 join_error=0 radio=on' in output
        assert 'WIFI ip=192.0.2.42 mask=255.255.255.0 gateway=192.0.2.1 dns=192.0.2.1' in output
    if mode in (6, 10): assert 'WIFI timeout:' in output
    if mode in (7, 9): assert 'WIFI connection failed/lost' in output
print('Wi-Fi join: PASS (strict credentials, no secret output, WPA2/open, DHCP, cancellation/rejoin, driver failures, loss and timeout/wrap)')
assert subprocess.check_output([sys.argv[1], '12'], text=True) == 'quiet poll PASS\n'
print('Wi-Fi setup: PASS (quiet asynchronous connect, loss and timeout preserve UI)')
