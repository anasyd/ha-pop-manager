# Pop Manager for Home Assistant

Use a TECHO5 Echo Pop as a local Whistle speech recogniser and Needle conversation agent. Manage one provisioned Pop per Home Assistant instance. This is an experimental custom integration.

[Screenshot walkthrough](docs/SETUP.md) · [Speaker identification plan](docs/SPEAKER_IDENTIFICATION.md)

**Cactus Needle Conversation** is the name of this same integration under Add integration.

[Optional named reminders and calendar ranges](docs/REMINDERS.md)

## Before installing

The Pop must already run compatible TECHO5 firmware, voice workers and the restricted management command. The repository includes a restricted shell dispatcher and a [setup and staging guide](tools/README.md). Worker binaries, model weights, firmware and credentials are supplied separately by the owner. A stock Amazon speaker cannot run it. Keep your existing Assist pipeline until the new one passes the checks below.

1. Pair the Pop in **Settings → Devices & services → ESPHome** using its encryption key. Give it the right area. Make sure SSH is enabled on the Pop.
2. Follow the [owner setup](tools/README.md#owner-setup) to authorise a dedicated worker key restricted to the supplied voice commands. Test that shell access and forwarding are denied for this key. Keep the private admin key on your own computer.
3. In Home Assistant’s configuration directory, create a private `.pop_voice` directory readable only by Core's user. Provision `worker` with the dedicated worker private key and `known_hosts` with one line in the format `pop-needle ssh-ed25519 BASE64_PUBLIC_HOST_KEY`. Verify the speaker’s public host key from a trusted source before saving it. Protect both files and any backups. Never put these files in www, the repository or a support ticket.

## Install

- For a published repository, open **HACS → ⋮ → Custom repositories**, paste its GitHub URL, choose **Integration** and download it. For manual installation, copy the entire `custom_components/cactus_needle` directory into your Home Assistant `custom_components` directory.
- Restart Core. Go to **Settings → Devices & services → Add integration → Cactus Needle Conversation** and select the encrypted pairing. The wizard checks the management command. No admin password or service token is needed.
- In **Settings → Voice assistants**, create an English assistant with Whistle for speech recognition, Cactus Needle for conversation and your existing text-to-speech provider such as Piper. To send commands to this agent first, disable **Prefer handling commands locally**. Select that assistant on the Pop’s ESPHome device page. Check the entities exposed to Assist.
- In the admin-only **Pop Manager** sidebar, check model status. Use the vocabulary field for terms and names. Only actions supported by the installed worker are offered. Installing the integration alone does not add a model installer to the Pop.

## Check one layer at a time

Ask the assistant for the time, then try a light in the speaker’s area. Compare the transcript to the intended phrase. Wrong words suggest a recognition issue. Try one vocabulary term per line, save and repeat. A correct transcript with an incorrect result points to routing, permissions or an unavailable entity. Check Assist debug traces and exposed names. Optional recent activity uses ESPHome’s Last heard and Last reply sensors and may contain private speech. Turning it off clears the panel history. HA Recorder is independent.

Audio travels from the satellite to HA. HA uses the host from the encrypted ESPHome pairing and sends audio to the pinned Whistle worker. The transcript goes to the conversation handler. Python handles common commands, asks for missing information and checks supported actions. Needle handles requests routed to model inference. Vocabulary changes recognition hints. Adding an action generally requires code, a supported HA service and tests. Review `conversation.py`, `tools.py` and the relevant handler module. Some household features expect specific entities such as `calendar.family`, TECHO5 alarm services or optional Music Assistant and Quran Library integrations.

## Moving or removing

On a new network, retain a trusted way to reconfigure Wi-Fi, pair again with ESPHome on the new HA server, and securely provision its worker key and host pin. The pairing supplies the current address. The public package does not grant remote administrative access. Verify the new connection and test a spoken command before removing the old installation.

To roll back, select the previous assistant on the Pop, remove this integration from Devices & services and restart Core. Remove the dedicated worker authorisation and private configuration files only when no setup still uses them.

## Development checks

Run `python3 -m unittest test_manager_config test_pop_manager` for the configuration and dispatcher contracts. In a Home Assistant Python environment with the manifest dependencies, run `python3 test_manager.py` and `python3 test_pop_whistle.py`. The panel test uses Playwright with Chromium via `python3 test_manager_ui.py`. These tests use fixtures. Verify actual pairing, speech and model compatibility on a test speaker before relying on the installation.

[Open the custom repository in HACS](https://my.home-assistant.io/redirect/hacs_repository/?owner=anasyd&repository=ha-pop-manager&category=integration)

See [Teach a new action](docs/SETUP.md#9-teach-a-new-action) for the command review branch’s visual phrase editor.

[Weekly events and editing individual sessions](docs/WEEKLY.md)
