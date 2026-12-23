# Pop Manager forced command

Place the executable `pop-manager.sh`, `needle-worker`, `whistle-worker` and their trusted libraries in the operator-controlled directory `/data/cactus-test`. Restrict the dedicated Home Assistant SSH key to the absolute command `/data/cactus-test/pop-manager.sh` with PTY, agent, X11 and port forwarding disabled. The server must supply `SSH_ORIGINAL_COMMAND`. Keep separate operator access for staging. The script expects a BusyBox shell and applets including `awk`, `sha256sum` and `df -Pk`, Linux procfs and a filesystem supporting hard links.

The exact commands `needle` and `whistle` stream the worker protocols unchanged. `status` returns JSON with model versions and available actions, memory and disk space in MiB and connection state. A version is a local inode and byte count, or `missing`. This is a change indicator, not a release number or digest. Home Assistant handles restart by cycling its worker session. The dispatcher rejects a remote restart command.

## Owner setup

Use an existing trusted operator session with a separate recovery login. Keep it open while testing. This guide assumes you already have compatible TECHO5 voice workers, libraries and permission to run them. Check your device’s actual SSH server and persistent authorised key location before making changes. HACS installs only the Home Assistant component.

1. As the device owner, install the dispatcher from this directory as a root-owned executable with mode 0700. Ensure only the operator can write its directory, workers and libraries. Keep a backup of the existing SSH configuration.
2. Create a new Ed25519 key pair dedicated to this Home Assistant instance. For example, in a new private directory outside any checkout, use `ssh-keygen -t ed25519 -f worker -C pop-manager`. The integration must read the private key unattended, so leave this dedicated key’s passphrase empty and limit file access to the Core user.
3. Append one restricted line to the Pop’s persistent root authorised keys. Preserve existing owner access. On OpenSSH, replace the example public key below with the entire contents of `worker.pub`. Check [OpenSSH key restrictions](https://man.openbsd.org/sshd.8#AUTHORIZED_KEYS_FILE_FORMAT) and [key generation](https://man.openbsd.org/ssh-keygen.1). For another server, verify equivalent forced command and forwarding restrictions are supported before proceeding. Never enrol the worker as an unrestricted root key.

```text
restrict,command="/data/cactus-test/pop-manager.sh" ssh-ed25519 BASE64_WORKER_PUBLIC_KEY pop-manager
```

4. Obtain the server’s Ed25519 **host public key** through the existing trusted owner session. Verify its fingerprint independently. Create `known_hosts` with exactly one line using that host key, distinct from the worker public key.

```text
pop-needle ssh-ed25519 BASE64_SERVER_HOST_PUBLIC_KEY
```

5. With the new worker identity only, verify the status command returns JSON and a harmless unlisted command is rejected. Replace `POP_HOST` with the speaker’s address. Stop and remove the worker authorisation if an arbitrary command runs. Confirm restrictions survive a reboot.

```sh
ssh -F /dev/null -T -o IdentitiesOnly=yes -o HostKeyAlias=pop-needle -o StrictHostKeyChecking=yes -o UserKnownHostsFile=./known_hosts -i ./worker root@POP_HOST status
ssh -F /dev/null -T -o IdentitiesOnly=yes -o HostKeyAlias=pop-needle -o StrictHostKeyChecking=yes -o UserKnownHostsFile=./known_hosts -i ./worker root@POP_HOST 'echo restriction-test'
```

6. Transfer only `worker` and `known_hosts` over a trusted channel to the Home Assistant configuration directory under `.pop_voice/`. Use directory mode 0700 and file mode 0600 with ownership appropriate for Core. Keep the operator key off HA. Never bundle private keys, host pins or backups with the integration. Revoke a lost worker key on the Pop and provision a new one.

## Stage a reviewed model

Use the operator account. Confirm the package and digest through a trusted release channel and check compatibility with the installed worker. A checksum alone cannot authenticate a release. Choose the files for one model.

| Model | Active file | Staged file | Digest file | Maximum bytes |
| --- | --- | --- | --- | ---: |
| needle | needle3.cact | needle3.cact.next | needle3.cact.next.sha256 | 67108864 |
| whistle | whistle.cact | whistle.cact.next | whistle.cact.next.sha256 | 32000000 |

1. Wait for any pending change to finish. Keep staging separate from management operations. Use fresh temporary files on the same filesystem and never write through an existing model or hard link.
2. Rename the completed model into the staged path. Publish the matching digest file last, with the lowercase SHA-256 hex digest as the first field. The script ignores any filename in the digest file.
3. Refresh status. Choose Install for an absent model or Update for an existing model. The corresponding commands are `install needle`, `update needle`, `install whistle` and `update whistle`. Staging enables the action. Execution verifies size and digest before activation.
4. Check inference after the worker reloads. An update keeps one hard link to the old file as `.previous` before atomically renaming the staged file over the active path. Use `rollback needle` or `rollback whistle` to restore that file once. No initial rollback exists for a new install.

Changes return status JSON on success. Failures return a nonzero exit code and diagnostics on stderr. Check status after an interrupted operation. If a power loss leaves `.pop-manager.lock`, verify that no mutation is active and inspect the active, backup and staged files before clearing the stale lock.

## Runtime sources

The two C workers require a matching Cactus SDK with cactus.h and libcactus.so, compiled for the speaker's Linux ABI. The source expects little-endian ARM and the Cactus API used by the functions in these files. Use the appropriate target compiler and SDK include and library paths. The runtime library, models and toolchain are not included.

```sh
"$CC" -O2 -I"$SDK/include" needle-worker.c -L"$SDK/lib" -lcactus -o needle-worker
"$CC" -O2 -I"$SDK/include" whistle-worker.c -L"$SDK/lib" -lcactus -o whistle-worker
```

Deploy the workers beside the dispatcher with executable permissions and keep the compatible shared library there. Verify model provenance, licensing and device compatibility independently.
