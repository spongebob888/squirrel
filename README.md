# Squirrel for Android

An Android VPN powered by the local ShadowQUIC Rust core. Android 8.0+; ARM64 phones and x86_64 emulators. No root required.

- Connection, Proxies, Configuration, and Sessions tabs with swipe navigation; Logs in More options.
- Live memory use, TCP/UDP session counts and traffic totals; outbound probe latency, QUIC RTT and packet loss; selector controls and an active session list.
- All four tabs and the log viewer share a light/dark atlas interface, with compact landscape layouts, clear actions, and readable configuration and diagnostic workspaces.
- Import local files or download remote YAML configs, then edit, validate, save, and export them.
- Keep multiple named configurations, switch profiles, or create, duplicate, rename, and delete them in the Configuration tab.
- TCP/UDP forwarding over IPv4 and IPv6, with ShadowQUIC's outbound protocols and Lua routing.
- Persistent service logs and core events collected from the REST log stream, a live log viewer, and export. Each log retains a current file and one rotated file at approximately 1 MiB each.
- The VPN **always excludes its own package** (`dev.squirrel.vpn`) with `VpnService.Builder.addDisallowedApplication()` before establishing the interface. This bypass whitelist covers Rust upstream sockets and the app's DNS/network requests, preventing a routing loop. Failure to add the exclusion fails startup.
- Foreground notification with a disconnect action; cleanup on disconnect, permission revocation, and core exit.

## Build

Use the pinned Nix development environment on **x86_64 Linux**, following the Android SDK composition used by Homesick. `nix/flake.nix` and `nix/flake.lock` supply JDK 21, Rust with both Android targets, Python, native build tools, Android SDK/build tools 36, NDK **28.2.13676358**, and the emulator with a Google APIs x86_64 system image. A separate Android Studio installation, mutable SDK, or `steam-run` is not required. The composition accepts the Android SDK licenses through Nixpkgs configuration.

The native crate imports [ShadowQUIC from GitHub](https://github.com/spongebob888/shadowquic) at the tag in [`native/Cargo.toml`](native/Cargo.toml)
as a Cargo Git dependency. `native/Cargo.toml` selects the release tag and
`native/Cargo.lock` pins its exact commit. Cargo downloads the source into its
Git cache on first use and reuses it for subsequent builds. Updating the core
requires an explicit manifest and lockfile change.

```sh
nix develop ./nix
./gradlew assembleDebug
```

For a single command without entering an interactive shell:

```sh
nix develop ./nix --command ./gradlew assembleDebug
```

The flake lives in `nix/` so Nix excludes changing build artifacts even in a source archive without Git metadata. Nix pins the development tools; Gradle and Cargo still fetch their locked project dependencies on first use. The shell sets the SDK/NDK/Java paths and overrides Gradle's AAPT2 with the Nix-packaged executable. Update tool inputs deliberately with `(cd nix && nix flake update)`; use `nixfmt nix/flake.nix`, `nix flake check ./nix`, and `shellcheck scripts/*.sh` to check the environment and shell scripts. The Android SDK setup follows the [Nixpkgs Android documentation](https://nixos.org/manual/nixpkgs/unstable/#android).

The installable APK is `app/build/outputs/apk/debug/app-debug.apk`. Gradle builds and packages the actual Rust library for both supported ABIs. To build only one architecture, use `ANDROID_ABIS=arm64-v8a ./gradlew assembleDebug` or `ANDROID_ABIS=x86_64 ./gradlew assembleDebug`. Native ELF segments are aligned for 16 KiB Android pages.

`scripts/prepare-core.py` resolves the locked dependency through Cargo metadata and prints its workspace root. Native builds load `.cargo/config.toml` from that exact checkout to preserve upstream target settings, including Android ARM64's `-C default-linker-libraries` and jemalloc's 16 KiB page support. The build appends its 16 KiB ELF page-alignment flag through Cargo configuration array merging. See [Cargo configuration](https://doc.rust-lang.org/cargo/reference/config.html).

ShadowQUIC includes Android TUN support and fake-IP restoration upstream, accepting an owned `VpnService` descriptor instead of creating a desktop adapter. Squirrel builds the Git dependency directly without copying or modifying upstream sources.

Since ShadowQUIC v0.4.13 selects its global allocator only in the CLI, the Android
embedding selects jemalloc explicitly. This preserves the REST API's memory
statistics and uses the unchanged upstream Android allocator build settings.

## Continuous integration and releases

Every push to `main` runs `.github/workflows/alpha.yml` on GitHub Actions using
`nix develop ./nix`. It resolves the pinned ShadowQUIC dependency, checks Rust formatting,
runs Rust unit tests, and builds/lints the universal ARM64/x86_64 release APK, then signs and verifies it.
Successful runs publish an `alpha-<run-number>-<attempt>` GitHub prerelease with
an APK, SHA-256 checksums, and both source commit IDs. Each push runs independently;
failed checks prevent publication. Device tests remain a local validation step.

The **Update ShadowQUIC** workflow checks hourly (or on manual dispatch) for
stable GitHub releases. It opens a pull request for the lowest version newer
than the current pin, updates `native/Cargo.lock`, and increments Squirrel's
patch version and local Android version code. To allow the bot to open PRs,
enable **Allow GitHub Actions to create and approve pull requests** under
**Settings → Actions → General → Workflow permissions**. If GitHub asks for
approval to run the PR workflow, approve it and check the Rust test result
before merging. Merging triggers the normal alpha build and checks for the
next pending upgrade.

Pushing any tag beginning with `v` runs the same checks and publishes a regular
GitHub release for that tag. For example, pushing `v1.2.3` builds app version
`1.2.3` and uploads `squirrel-v1.2.3.apk` plus `SHA256SUMS`. The workflow builds
the tagged commit and verifies that the tag exists before publishing. Alpha and
tagged builds share the workflow's increasing run number as their Android
version code and use the same signing key.

To release a version after committing the changes:

```sh
git tag v1.2.3
git push origin v1.2.3
```

The workflow uses the automatic `GITHUB_TOKEN` with `contents: write` for publishing.
Configure these repository Actions secrets before pushing:

- `ANDROID_KEYSTORE_BASE64`: base64-encoded release keystore.
- `ANDROID_KEYSTORE_PASSWORD`: keystore password.
- `ANDROID_KEY_ALIAS`: signing key alias.
- `ANDROID_KEY_PASSWORD`: private key password.

Use an existing app signing key if one has already been published. To generate a
new key, enter `nix develop ./nix` and run the following interactive command
(passwords are prompted, not embedded in the command):

```sh
keytool -genkeypair -keystore "$HOME/squirrel-release.jks" -storetype JKS \
  -alias squirrel -keyalg RSA -keysize 4096 -validity 10000
base64 -w0 "$HOME/squirrel-release.jks" | gh secret set ANDROID_KEYSTORE_BASE64
gh secret set ANDROID_KEYSTORE_PASSWORD
gh secret set ANDROID_KEY_ALIAS --body squirrel
gh secret set ANDROID_KEY_PASSWORD
```

Run the `gh` commands from this repository with GitHub authentication configured.
Back up the keystore and passwords privately; keep the same key for future updates.
Missing secrets stop CI before building. Signing uses a temporary keystore that is
removed on exit, and `apksigner verify` must pass before publication.
The workflow sets version code to its run number. Main-branch builds use version
name `<squirrel-version>-alpha.<run-number>.<attempt>`; tagged builds use the tag without its
leading `v`. Reruns retain the same version code.

For local signing, export the same four variables, build with
`nix develop ./nix --command ./gradlew assembleRelease lintRelease`, then run
`nix develop ./nix --command bash scripts/sign-release.sh`. The signed APK is
`app/build/outputs/apk/release/app-release.apk`.

Release-signed alphas can update previous alphas signed with the same key.
Switching from a debug build requires uninstalling it once; export configurations
first because uninstalling removes app data.

## Use

Start an emulator, install the existing debug APK, and open the app with:

```sh
./scripts/run-emulator.sh
# Rebuild after source changes, or run without a window:
./scripts/run-emulator.sh --build
./scripts/run-emulator.sh --headless
# Cold-restart the selected emulator without clearing its saved data:
./scripts/run-emulator.sh --restart
# Use a particular AVD:
./scripts/run-emulator.sh squirrel_api36
```

The launcher automatically enters `nix develop ./nix`, creates `squirrel_api36` with the packaged API 36 system image if missing, and builds the debug APK if missing. It reuses the selected AVD, reconnects or restarts an offline instance, waits for Android to boot, installs the app, and opens it. A normal invocation reopens a headless instance with a window. VPN consent remains in Android's normal connection dialog.

Software graphics (`-gpu swiftshader`) are the default; use `SQUIRREL_EMULATOR_GPU=host ./scripts/run-emulator.sh --restart` to try host graphics. GUI launches use Qt's X11 backend when `DISPLAY` is available, including XWayland sessions. Emulator data stays under `~/.android/avd` (or `ANDROID_AVD_HOME`). Separate startup and kernel logs are retained in `.build/emulator-logs/`; `.build/run-emulator.log` links to the latest launch. Use `--help` for further overrides.

If the launcher reports interrupted encryption, Android cannot mount the AVD's data partition. Restarting cannot repair that condition. Stop the emulator, move both its `.ini` file and `.avd` directory into a backup directory outside `~/.android/avd`, then rerun the launcher to create a fresh profile. Keep the backup for recovery; the new profile starts with empty app data. The launcher never automatically wipes an AVD.

1. Install the APK and open Squirrel. Tap a tab or swipe horizontally between **Connection**, **Proxies**, **Configuration**, and **Sessions**.
2. In **Configuration**, choose **Import file**, **Download URL**, or **More → Proxy template**. Successful loading opens the YAML editing panel. Use **Edit YAML** to reopen it, then replace the template's server, credentials, and TLS server name as needed.
3. For a remote config, paste its HTTP/HTTPS URL and tap **Download**. Each profile remembers its last submitted URL, including after a failed download, and fills it in next time—even after restarting the app. The app downloads and validates YAML before replacing the editor contents. A failed download preserves the editor. Tap **Save**, or go to **Connection** and tap **Connect**, to apply it.
4. **Connect** validates and saves the editor contents, then requests Android VPN consent. Allow notifications to see the disconnect control.
5. Open **More options → Logs** to view service output and core events collected through the REST API, or export retained logs.

**VPN active** means the local packet engine is running. ShadowQUIC opens remote connections when traffic arrives; authentication or remote availability failures appear in the collected REST logs.

The **Connection** tab has separate Download and Upload panels with measured speed, a speed curve, and the total for the current engine run. Curves retain up to 30 rate samples; unavailable data, counter resets and gaps over five seconds restart them. The first traffic sample establishes a baseline before a speed is shown. The tab also displays jemalloc memory statistics, current TCP/UDP session counts, Tokio runtime **Alive tasks**, and cumulative upload/download bytes. **Alive tasks** reads `num_alive_tasks` from `/api/v1/tokio_metric`; unavailable counts show a dash without hiding traffic or memory. **Proxies** lists configured outbounds with cached QUIC RTT and packet-loss samples, plus the latest probe latency. Add a `type: selector` outbound to switch among its configured members; the bundled Proxy template includes a selector for the proxy and direct outbounds. Probe buttons immediately use the default HTTP URL saved in **More options → Settings**. The initial default is `http://example.com/`; API tools prefills the saved URL and still allows a per-request override. **Sessions** lists currently alive TCP and UDP flows with their destination and byte totals. These screens update while connected.

Filter **Proxies** by outbound tag. In **Sessions**, filter by destination, address, port, or route, and combine that text filter with **All**, **TCP**, or **UDP**. Filters survive activity recreation, and live list updates preserve scroll position. Missing measurements use a dash; disconnected and unavailable states clear live values rather than retaining figures from an earlier connection.

**Configuration** keeps the profile picker, management, import, download, and Save controls on a scrollable page. **More** contains configuration export, node QR sharing, Proxy template, and Direct test. **Edit YAML** opens a secure editing panel with **Save** and **Close**. Save validates and keeps the panel open; Close or Back keeps the unsaved draft. Phones and short landscape displays use a full-window editor; taller tablets use a centered panel. Rotation restores the open panel, draft, selection, scroll and keyboard state. Drafts remain temporary until Save or Connect. **More options → Logs** opens the log viewer with a Back button and supports a text filter and a **Live updates** switch: turn it off to read a fixed snapshot. Filtering and pausing affect only the displayed tail; **Export logs** still exports all retained service and REST log files. New lines follow the tail only when the viewer was already at the bottom.

The VPN service collects core events from the authenticated WebSocket at `/api/v1/logs`, using the running configuration's REST address and bearer secret. It retains received events in private `logs/rest.log` files, reconnects after interruptions, and stops collecting on disconnect. The embedded core registers only ShadowQUIC's unchanged `LogLayer` and `trace_filter`; Squirrel has no custom tracing subscriber, file writer or native log formatter. The upstream API exposes ShadowQUIC TRACE and Quinn WARN/ERROR independently of the console `log-level`. The endpoint is live-only: events before subscription or during a disconnection are not replayed; reported slow-consumer drops are retained as warnings. An explicitly disabled REST API or an ephemeral port leaves service logs available, with a diagnostic explaining why REST logs cannot be collected.

### Share a ShadowQUIC node

In **Configuration → More**, choose **Scan node QR code** and point the camera at a single node, or choose **Scan QR from image** to open a saved picture or screenshot. Choose **Add to** the selected profile to review the merged YAML, then tap **Save**. Existing drafts are included. If the profile has one selector, the new node is appended to its choices. **Create from proxy template** saves a separate profile with the imported node in the template’s default proxy slot. Name collisions receive a numbered suffix.

Choose **Show node QR code** to share a ShadowQUIC outbound from the current editor. When several are present, select the node by tag. Tap **Save image** in the QR dialog to choose where to write a PNG. Both the displayed code and the saved image contain the node’s login credentials. The link carries the server, SNI, UDP mode, 0-RTT, MTU, ALPN, congestion algorithm and node name. The format has one MTU, so export uses the initial MTU and import sets both initial and minimum MTU. Brutal tuning and local routing settings stay in the profile. Copa imports use BBR because the pinned core lacks Copa. Squirrel reads both `sq://` and `shadowquic://` and emits `sq://`. [ShadowQUIC node link definition](https://github.com/RealBikiniBottom/QuicProxy/discussions/2)

### API tools

Open **More options** in the app header, then **API tools**. This standalone page keeps infrequent administration outside the four tabs. Back returns to the previous tab and its draft.

**Remote server** uses a snapshot of a saved profile; choose its ShadowQUIC or SunnyQUIC outbound. The configured login must begin with `admin`. Unsaved editor changes are not used. **Reload** reads saved changes. These are the real remote control-plane commands, independent of the VPN and the local REST API:

| Operation | Scope and effect |
| --- | --- |
| `list-users` | List configured remote usernames. |
| `add-user` | Add a username/password, or replace an existing user's password. |
| `remove-user` | Delete a user and close their active connections. |
| `kill-conn` | Close a user's QUIC connections; they can reconnect. |
| `get-stats` | Traffic bytes and active QUIC/TCP/UDP counts for one user or **All users**. |
| `clear-stats` | Reset traffic byte counters for one user or **All users**, keeping live connection counts. Requires a compatible server version. |

Mutations ask for confirmation with the saved profile, outbound and user scope. A timed-out request may already have changed the server; inspect its state before retrying. Passwords are masked, cleared after submission/backgrounding, and excluded from saved form state and result text. Running requests survive rotation without replay. The page retains Android's secure-window protection.

Usernames and outbound/member tags are exact keys; surrounding spaces are preserved. Fields preview whitespace as JSON escapes, such as `"\u0020alice\u0020"`, and confirmations/results use quoted identifiers. An empty username never implicitly selects all users in the form: use **All users** explicitly.

Server connections use the outbound's transport, authentication, TLS and socket settings. A configured `addr-resolver` uses its DNS backend directly through a temporary loopback listener; it does not start the profile's listeners, router or VPN. Fake-IP address resolvers are rejected. Referenced certificates must already be readable on the Android device, as with the VPN profile.

**Local runtime** requires the VPN engine to be running with `restful-api` enabled. It exposes bundled REST operations: outbounds, connections, traffic, memory, selector get/set and outbound HTTP probing. Results are JSON snapshots. Selector changes require confirmation and apply to new sessions; restarting restores the configured selection. Probe timeouts accept 1–60000 ms, and the client waits for that interval. The existing Proxies tab remains the everyday selection/probe interface.

The built-in **Direct test** profile exercises the packet engine without a remote server. It forwards directly and does not provide an encrypted remote tunnel. ICMP/ping is not supported by the core's TCP/UDP stack.

## Configuration

See [`examples/shadowquic.yaml`](examples/shadowquic.yaml) and [`examples/direct.yaml`](examples/direct.yaml). Standard ShadowQUIC configs are accepted. If a config has no TUN inbound, Squirrel adds one tagged `squirrel-tun` and preserves the other listeners. If you provide a TUN inbound, its addresses, MTU, session limits, and routing preference are used. Exactly one TUN is supported. The desktop TUN `name` is ignored on Android.

IPv6 is enabled by default. Set `ipv6: null` on the TUN inbound to disable it, or provide an IPv6 CIDR to use a custom address. When disabled, Android receives only the IPv4 interface address; IPv6 traffic remains captured and is dropped by the core to prevent it from bypassing the VPN.

The bundled **Proxy template**, used for the initial profile and new configurations, follows ShadowQUIC v0.4.13's [`tun_cn.yaml`](https://github.com/spongebob888/shadowquic/blob/v0.4.13/shadowquic/config_examples/tun_cn.yaml). It uses the Geosite `cn` list for domain routing and intercepted DNS, routes CN IP ranges directly, sends other traffic through the `select` selector (initially `proxy`), and intercepts TUN DNS for CN, `.lan`, and fake-IP resolution. Replace the `YOUR_*` server placeholders before connecting, and adjust the LAN DNS upstreams from `192.168.1.1:53` for your network. Country and Geosite databases download on first connection through the selected outbound and persist in private storage. The template retains upstream SOCKS/DNS listeners and trace logging. Loading a new template does not replace existing saved profiles.

Tap the profile item on **Connection**, or use the picker at the top of **Configuration**, to switch saved configs. **Manage** offers **New configuration** (proxy template), **Duplicate current** (including editor changes and the download URL), **Rename**, and **Delete**. Imports, downloads, Save, and Export apply to the selected profile. The selection and per-profile download URLs persist across app restarts; the selection supplies the next VPN connection, and switching while connected takes effect after reconnecting. Unsaved drafts stay separate for each profile while the activity is open and survive rotation. Save drafts before closing the app. At least one profile is kept.

On upgrade, the previous `config.yaml` is copied unchanged into the **Default** profile and retained as a migration backup. Profiles live in private `configs/<id>.yaml` files with an atomic `profiles.json` index; profile names never become file paths.

The optional app-specific section controls the DNS addresses advertised to Android:

```yaml
android:
  dns-servers: [1.1.1.1, 1.0.0.1]
```

Squirrel respects the YAML `restful-api` section, including `bind-addr`, `secret`, `tag`, `ui-path`, and `ui-download-url`. If the key is missing, Squirrel supplies a runtime default at `127.0.0.1:9090` without authentication so live screens and local API tools work. Saved and exported YAML is unchanged. An explicit `restful-api: null` disables the REST listener. Omitting `secret` or setting it to an empty string disables bearer authentication. The bundled profiles explicitly enable the same default listener.

Live screens and local API tools use the running session's configured address and secret; edits and profile switches take effect after reconnecting. Wildcard listeners (`0.0.0.0` and `[::]`) are accessed through loopback by the app and can also accept connections from other devices. Browser clients can use the API with CORS and the configured bearer token, if any; `ui-path` enables the upstream dashboard. Use a fixed, nonzero port for app diagnostics: upstream does not expose the assigned port when binding to port `0`. With REST disabled, the VPN still works, while live diagnostics and local API operations are unavailable.

Both default routes (`0.0.0.0/0`, `::/0`) enter the VPN. DNS packets to these addresses follow the configured outbound/router, just like other UDP/TCP traffic. Defaults are the two addresses above. For local fake-IP DNS, use the core's inline Lua routing to send port 53 traffic to the configured DNS service. Imported `protect-path` values are cleared because UID bypass handles socket protection here.

Local and remote imports must be UTF-8 YAML, at most 1 MiB. URL downloads support up to five redirects, with 10-second connection and 15-second read timeouts. HTTPS uses normal certificate verification; redirects from HTTPS to HTTP are rejected. Downloaded configs enter the editor for review and are saved only by Save or Connect. Unsaved editor text and the selected tab survive activity recreation. Configs are copied into private app storage; future edits to the original file require reimporting. Saving while connected applies on the next connection. Use inline `router.src` for portable imports: the file picker imports only the YAML, not referenced Lua scripts, certificates, or databases. Lua scripts and certificate references must point to readable absolute paths on the Android device. App data backup is disabled. Exported configs contain the credentials you entered; verbose logs can include destination addresses.

When loading the VPN configuration, Squirrel resolves relative `router.database[].path` values under its private files directory: `data/geosite.redb` becomes `<app files>/data/geosite.redb`. Downloaded databases persist there across reconnects. Explicit absolute paths are preserved; relative paths that escape the private directory are rejected. The editor, saved YAML, and exports keep the original portable paths and comments.

To remove downloaded data, disconnect the VPN and open **More options → Settings → Storage → Clear databases and UI HTML**. After confirmation, Squirrel clears private routing databases for all saved profiles, leftover database files, and dashboard HTML. Configurations, profile selection, logs, other files and app preferences are kept; files outside private app storage and symbolic links are skipped. Cleanup runs in the background and reports its result. Files may download again on the next connection.

Always-on/lockdown VPN is disabled for this version. Android's “Block connections without VPN” policy prevents bypassed apps from using the underlying network and is incompatible with this UID exclusion strategy. Wi-Fi/mobile handovers rely on the core's reconnection behavior; disconnect/reconnect if a session does not recover.

## Verification

```sh
nix develop ./nix
python3 scripts/prepare-core.py
cargo test --manifest-path native/Cargo.toml --locked
./gradlew assembleDebug assembleDebugAndroidTest lintDebug
# With an emulator or phone connected:
./gradlew connectedDebugAndroidTest
nix flake check ./nix
shellcheck scripts/*.sh
python3 scripts/test-run-emulator.py -v
```

Host tests cover config normalization, private database paths, legacy imports, routing validation, DNS validation, bundled examples, and storage cleanup. Instrumentation tests load the real JNI library, send a raw UDP packet through a simulated TUN to a local echo server, verify its reply, stop/restart the runtime, check Java descriptor ownership, and reject invalid imports. REST log tests verify authenticated event capture during packet forwarding, reconnect/cancellation, span fields, lag warnings, rotating retention and full export. Database tests load a saved config with relative paths, observe download completion through the REST log stream, reopen the database after restart with the source offline, and verify that saved YAML and DNS settings are preserved. UI and download tests cover swipe/tab navigation, draft retention across recreation, redirects, HTTP failures, UTF-8 and size validation, and replacing the editor only after config validation. Profile tests cover legacy migration, separate YAML files, durable selection, management dialogs, per-profile drafts, and rejected operations. The tests do not require VPN consent.

Diagnostic tests cover metric aggregation and clearing, unknown measurements, combined session filters, filter restoration, stable outbound rows and scroll position, and rejection of results from another tab or a previous connection. Review captures use explicitly labeled synthetic data in the real native views. Only the instrumentation harness temporarily permits screenshots of those fixture screens; the shipped activity retains `FLAG_SECURE`.

Workspace tests cover log filtering, paused snapshots, read-error recovery, filter focus during updates, editor space with the software keyboard open, and secondary configuration actions preserving the draft. Their configuration, log, menu, and dialog captures contain synthetic fixtures; no review operation saves that fixture over a stored profile.

API tools tests cover standalone navigation, exact command/scope dispatch, confirmation cancellation, password redaction, invalid-profile recovery, and a pending mutation surviving recreation without replay. Real JNI/loopback REST checks exercise every local endpoint, including a probe lasting longer than the ordinary three-second read timeout. Native host tests run all six remote commands against loopback ShadowQUIC and certificate-verified SunnyQUIC servers; these are local protocol checks, not verification of a deployed server.

Validated locally: both Android ABIs built; Android lint passed; all 11 host tests, 15 API 36 emulator instrumentation tests, and 8 core TUN tests passed (the desktop kernel-adapter test was skipped). A real Android VPN service session also forwarded a TCP HTTP request from the shell UID through the TUN; Android reported the app UID excluded from the VPN ranges. A remote ShadowQUIC server was not supplied, so remote authentication and transport were not tested.

For the proxy, memory, traffic, and session screens, the current revision builds both Android ABIs and passes Android lint. Live API behavior against a remote ShadowQUIC server has not been exercised in this environment.

The Nix environment was also used to rebuild both ABIs, run lint and all 15 API 36 instrumentation tests, and verify fresh AVD creation, visible app launch, emulator persistence after the launcher exits, reuse, and a cold restart retaining a file in app-private storage. Launcher regression tests use an isolated fake SDK to check AVD directory matching, offline reconnection/restart, reopening a headless instance, and interrupted-encryption diagnostics without touching real AVDs. Flake formatting and ShellCheck pass.

Android VPN integration follows the [Android VPN guide](https://developer.android.com/develop/connectivity/vpn).
