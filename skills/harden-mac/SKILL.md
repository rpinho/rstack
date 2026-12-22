---
name: harden-mac
description: Re-runnable security and privacy pass on a macOS machine that runs agents. Read-only checks first, a findings table, then fixes only after the owner's OK. Use when asked to harden, audit or re-check a Mac's security, or after a big setup change.
---

# Harden a Mac

A Mac that runs agents holds personal data, credentials and often services other devices depend
on. This pass finds what is exposed without breaking those services.

## Rules
1. Check first, then report the findings. Change nothing until the owner OKs it. One OK can cover a
   batch of reversible fixes.
2. Move files to the Trash, never `rm`. The owner empties the Trash.
3. Ask before deleting an account, a profile, or anything that can't come back.
4. Never export passwords. Report names and counts, never content.
5. Never run `sfltool resetbtm`. `sfltool dumpbtm` (read-only) is fine.
6. **Don't break what depends on this machine.** Before starting, list the services other devices
   use (inbound SSH keys and port forwards, a tailnet, local web servers, Universal Control, device
   tooling) and check that each still works after any SSH, firewall or network change.
7. Anything sent off the machine (a report to another computer, a ticket) carries no personal
   details: say "a family member's Mac", not a name.

## Checks (no sudo needed)
| Area | Command |
|---|---|
| FileVault | `fdesetup status` |
| Firewall | `/usr/libexec/ApplicationFirewall/socketfilterfw --getglobalstate --getstealthmode --getallowsigned` |
| Screen lock | `sysadminctl -screenLock status` (want 0 s) |
| Updates | `defaults read /Library/Preferences/com.apple.SoftwareUpdate` (AutomaticallyInstallMacOSUpdates, CriticalUpdateInstall, ConfigDataInstall) |
| AirDrop | `defaults read com.apple.sharingd DiscoverableMode` (want "Contacts Only") |
| Time Machine | `tmutil destinationinfo` |
| Sharing | `launchctl print system/com.openssh.sshd`, `system/com.apple.screensharing`, `system/com.apple.smbd`; `pgrep ARDAgent` |
| Listeners | `lsof -nP -iTCP -sTCP:LISTEN`, anything not on 127.0.0.1/::1 |
| sshd | drop-ins in `/etc/ssh/sshd_config.d/`. A test key that is offered `password,keyboard-interactive` means password logins are still allowed. `sudo sshd -T` is the owner's to run |
| Keys | `awk '{print $NF}' ~/.ssh/authorized_keys` (each one nameable, remote keys restricted with `from=`); `~/.ssh` 700, private keys 600 |
| Tailscale | `tailscale debug prefs` (ShieldsUp, RunSSH, AdvertiseRoutes) |
| Other VPNs | `/Library/LaunchDaemons` |
| Credentials | `find Desktop Documents Downloads ~ -maxdepth 2` for recovery-code, password-export, `.pem`, `.env` and `token` names; check whether a CA key is trusted (`security dump-trust-settings`) |
| History | `grep -c -i -E 'token\|secret\|password\|api[_-]?key' ~/.zsh_history`, plus a value-shaped count |
| World-readable secrets | `find ~/.config -perm +044 -iname '*token*' ...` |
| Persistence | `ls ~/Library/LaunchAgents`, compared with `launchctl list`; `/Library/Launch*`; `sfltool dumpbtm` names |
| Wi-Fi (Mac side) | `networksetup -listpreferredwirelessnetworks <wifi-device>` (count; prune stale or open ones, since auto-join is how a spoofed SSID gets in); `system_profiler SPAirPortDataType` Security of the current network (want WPA3 or WPA2/WPA3; flag Open/WEP/WPA); `tailscale netcheck` PortMapping (empty = the router does no UPnP/NAT-PMP/PCP; any value means apps can open inbound ports) |
| Wi-Fi (router side, owner reports) | Wi-Fi password random and 16+ characters, rotated after guests/installers saw it; guest network for visitors and IoT (TVs, cameras, printer); WPA3/transition mode; router admin account with 2FA; firmware auto-update; UPnP, WPS and remote admin off |
| Separation | work files kept apart from personal ones, if the owner has both |

## Output
- One table: finding | risk | fix applied or recommended | who acts.
- A separate list of owner-only steps (sudo commands, Settings toggles).
- Log the run (date, findings, fixes) where the owner keeps machine notes.

## Fixes an agent can apply after an OK (all reversible)
- AirDrop to Contacts Only.
- Trash: retired SSH keys and an unused CA key. Stale LaunchAgent plists go to a dated backup folder (see Lessons).
- Bind local servers to the tailnet or loopback, then check every client still reaches them.
- Remove history lines once the secret is rotated.

**Owner-only (sudo or Settings):**
- firewall stealth mode, and turn off auto-allow for downloaded signed apps;
- an sshd drop-in such as `200-hardening.conf`: `PasswordAuthentication no`, `KbdInteractiveAuthentication no`, `PermitRootLogin no`;
- the screen-lock delay;
- AirPlay Receiver;
- Screen Sharing;
- removing VPN clients and apps;
- the Wi-Fi password, guest network and router settings. Agents never type Wi-Fi passwords. A
  machine on Ethernet is not stranded by a Wi-Fi password change; one on Wi-Fi may be.

## Lessons
- The LAN is part of the attack surface: servers on 0.0.0.0 are only "home-network only" if the
  Wi-Fi password was never widely shared. Check the Wi-Fi rows whenever listeners are reported as
  "LAN only".
- Lock servers to 127.0.0.1 behind `tailscale serve` (https ports plus `--tcp PORT` to keep old
  http links working). First check that the app does not trust loopback clients, and that every
  client is on the tailnet.
- Deploy tooling can regenerate plists with a 0.0.0.0 host. Fix the source config, not only the plist.
- A grep for data-moving jobs that only reads plists misses what they run. Resolve ProgramArguments
  and grep the scripts.
- `from=` with `fe80::/10` locks out link-local clients: sshd sees `fe80::…%en0`. Use patterns such
  as `fe80:*,fd*:*`, and test a throwaway key with the same options before touching a real one.
- Restrict every authorized key the same way rather than asking the owner to identify each one. The
  unified log doesn't record which key logged in.
- Most "stale" LaunchAgents are `.plist.bak-*` copies. Separate those from real unloaded jobs and
  move them to a dated backup folder, not the Trash. Report other sessions' loaded jobs to their
  owners instead of removing them.
- Never print secret-matching history lines, even through a masking script; a parse error can leak a
  full key. Count in the shell and print the line number plus command name only. Any secret the
  agent has seen counts as exposed: revoke it at the provider (owner's yes), then remove the line.
- Ask before removing VPN, remote-access or calling apps; some exist for a reason the checks can't see.
- "Install Security Responses" is now called **Background Security Improvements** (Privacy & Security).
- Before trashing research outputs to free disk, check that no lane's evidence points at them.
