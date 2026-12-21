# mdns-dns-proxy

Resolve a name like **printer.local** from a WireGuard client without carrying multicast across the VPN. This small Bash helper uses the DNS stub built into systemd-resolved on a Linux gateway. It does not run another DNS server.

## How it works

1. A client sends an ordinary DNS question to the gateway's WireGuard IPv4 address.
2. For a name such as printer.local, systemd-resolved can query mDNS on the LAN. Other names follow the gateway's existing DNS routing policy.
3. The client gets a DNS reply and connects directly to the returned address. The VPN must already route traffic to that LAN.

This handles hostname lookup, not automatic AirPrint or AirPlay browsing. Apple clients may reserve .local for native multicast. A successful direct DNS query does not guarantee that an app will use that resolver. See [RFC 6762 §3](https://www.rfc-editor.org/rfc/rfc6762#section-3) and [Apple's .local note](https://support.apple.com/en-us/101903).

## Requirements

Use a dedicated Linux gateway running systemd, systemd-resolved with DNSStubListenerExtra support, wg-quick, Bash, iproute2, iptables, awk and grep. The resolver must already have working upstream DNS. The LAN interface needs multicast connectivity to the devices. Check that no other DNS server owns the VPN address on TCP or UDP port 53.

The examples use documentation addresses. Replace **192.0.2.1** with the IPv4 address assigned to your WireGuard interface and **eth0** with the LAN interface. If the VPN is not wg0, also change all `wg-quick@wg0.service` references in the unit. Do not copy WireGuard keys into this project.

## Install

Run from the repository root as root on the gateway, with the tunnel already up. Complete the preflight before enabling the unit.

~~~sh
ip -br address
resolvectl status
ss -lntu 'sport = :53'
install -m 0755 mdns-dns-proxy /usr/local/sbin/mdns-dns-proxy
install -m 0644 mdns-dns-proxy.service /etc/systemd/system/
cat > /etc/mdns-dns-proxy.env <<'EOF'
VPN_IF=wg0
LAN_IF=eth0
VPN_IP=192.0.2.1
EOF
systemctl daemon-reload
systemctl enable --now mdns-dns-proxy.service
~~~

Set the client's DNS server to the actual VPN_IP. Include that address and the destination LAN in the client's AllowedIPs. No other routing changes are required if both are already covered.

## Verify

On the gateway, check **resolvectl status** and **resolvectl query printer.local**. Substitute a real device that advertises its name. From a connected client with dig installed:

~~~sh
dig @192.0.2.1 printer.local A
dig @192.0.2.1 printer.local A +tcp
dig @192.0.2.1 example.org A
~~~

If only the first two fail, check multicast on the LAN and remove any competing unicast routing domain for .local. If direct queries succeed but your app fails, check the client's resolver policy. If the device address resolves but is inaccessible, check VPN routes and forwarding separately.

## Operational notes

- The helper restarts systemd-resolved on start and stop. This briefly interrupts DNS and can reset runtime link settings. It writes a temporary drop-in under /run, enables resolve-only multicast globally and on the chosen LAN, and disables multicast on the VPN. Inspect other interfaces on multi-LAN hosts.
- It inserts IPv4 INPUT rules for TCP and UDP port 53 to VPN_IP. Loopback and all peers arriving via VPN_IF are allowed; other interfaces are dropped. Use only with trusted peers. Firewall managers that flush rules can remove this protection. Do not expose port 53 publicly.
- Stop the service **before** editing the environment file so cleanup uses the original interface and address. After restarting systemd-resolved independently, restart this service to reapply link settings.

## Remove

~~~sh
systemctl disable --now mdns-dns-proxy.service
rm /etc/systemd/system/mdns-dns-proxy.service /usr/local/sbin/mdns-dns-proxy /etc/mdns-dns-proxy.env
systemctl daemon-reload
~~~

Restore the previous client DNS setting. Verify the extra listener is gone and inspect any remaining rules with **iptables -S INPUT**.

## Tests

Run `python3 test.py` as an ordinary user with Bash installed. Tests simulate the gateway commands, not real DNS packets. Use the checks above for live verification.


## License

**mdns-dns-proxy** — Resolve LAN hostnames over WireGuard using systemd-resolved.

Copyright (C) 2026 Kristo Gerke

SPDX-License-Identifier: GPL-3.0-or-later

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.

This program is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
GNU General Public License for more details.

You should have received a copy of the GNU General Public License
along with this program. If not, see <https://www.gnu.org/licenses/>.

See [LICENSE](LICENSE) for the full text. Contact: [@ekgerke](https://github.com/ekgerke).
