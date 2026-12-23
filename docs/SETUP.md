# Set up Pop Manager in Home Assistant

**One installation, three names.** Pop Manager is the project and admin sidebar panel. Home Assistant lists the integration as **Cactus Needle Conversation**. In Assist, its two engines are **Cactus Needle** and **Pop Whistle**. You do not need another integration for either engine.

These screenshots come from an isolated Home Assistant instance with a fictional account, simulated ESPHome pairing, model responses and commands. Numbers are examples. The command review screenshots show the [command review branch](https://github.com/anasyd/ha-pop-manager/tree/feature/command-review).

## Before you open the integration

Start with a TECHO5 speaker, encrypted ESPHome pairing and the [restricted worker setup](../tools/README.md#owner-setup). The Home Assistant package does not flash a stock speaker or download model weights. For the key and host pin locations, see the [installation prerequisites](../README.md#before-installing).

[Open the repository in HACS](https://my.home-assistant.io/redirect/hacs_repository/?owner=anasyd&repository=ha-pop-manager&category=integration) or use **HACS → ⋮ → Custom repositories**. Paste `https://github.com/anasyd/ha-pop-manager`, select **Integration**, add the repository, then download it. Restart Home Assistant Core. For manual installation copy the integration directory as described in the README. The walkthrough starts after that restart.

## 1. Open Devices & services

In **Settings → Devices & services → Integrations**, press **Add integration** in the lower right.

![Integrations page with Add integration at bottom right](images/01-integrations.png)

## 2. Search for Cactus Needle

Select **Cactus Needle Conversation**. If the result is missing, check that Core restarted and that the integration files are in `custom_components/cactus_needle`.

![Search result for Cactus Needle Conversation](images/02-search.png)

## 3. Choose the speaker

Select your encrypted ESPHome pairing and press **Submit**. Only choose the speaker whose host key you verified. If setup fails, check the worker setup, the speaker’s SSH setting and its current network address.

![Connect your Echo Pop with a simulated speaker selected](images/03-pair.png)

## 4. Confirm the installation

Choose **Finish**. You should see the integration with its conversation and speech entities.

![Success dialog after setting up Cactus Needle](images/04-success.png)

## 5. Create an assistant

Open **Settings → Voice assistants** and select **Add assistant**. Keep your existing assistant until you have tested this one.

![Voice assistants page with Add assistant](images/05-assistants.png)

Give it a name and choose English. Select **Cactus Needle** for conversation and **Pop Whistle** for speech-to-text. Turn off **Prefer handling commands locally** if you want the Cactus handler to receive requests first. Commands handled by Home Assistant before reaching the integration do not appear in Pop Manager.

![Assistant editor with the two Cactus engines selected](images/05-options.png)

Choose an installed text-to-speech engine such as Piper and press **Create**. On the speaker’s ESPHome device page, set **Assistant** to the name you chose. Check that the entities you want to control are exposed to Assist.

## 6. Check the connection

Open **Pop Manager** from the sidebar as an administrator. Use **Refresh** and check both model cards. Try asking the speaker for the time. Enter vocabulary hints one per line and use **Save settings**.

![Model cards, vocabulary and activity in the demo panel](images/06-manager.png)

## 7. Review a request

On the command review branch, enable **Show recent activity** before trying a command. Up to 12 requests and replies are held in memory for administrators. The failure label is an estimate based on the reply. Use **Dismiss** for noise, or **Correct** to enter a complete request that Assist already understands. Saving a correction does not execute it.

![Editing the misheard phrase reading lamb to reading lamp](images/07-correct.png)

## 8. Test or remove the correction

Repeat the misheard phrase. The assistant asks for confirmation before routing the corrected wording through the usual checks. Say no to cancel. Matching ignores case, extra spaces and final sentence punctuation. The mapping applies to all users of that speaker. It does not train the model or introduce a new device action.

![Saved correction with a Remove button](images/08-saved.png)

Turning off activity clears the temporary rows. Stored corrections persist until removed. Home Assistant Recorder has separate retention settings.
