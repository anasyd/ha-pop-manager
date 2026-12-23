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

## 9. Teach a new action

Use **Correct** for a misheard command that already works. For a different name for an existing control, try an [Assist alias](https://www.home-assistant.io/voice_control/aliases/). Use **Voice actions** to give an entire phrase a specific meaning on the paired Pop.

1. In Home Assistant, check which control actually performs the task. A dishwasher power switch may only turn on its display. Look for a cycle start button or create a script with the required program and checks. Expose the intended control to Assist.
2. Open **Pop Manager → Voice actions → + New action**. You can leave activity tracking off. Alternatively choose **Link action** beside a recent request.
3. Enter the complete phrase, search for the control and select the action. Review the preview. **Save action** stores the mapping without operating the device.

![Simulated dishwasher start button in the voice action editor](images/09-action.png)

4. Say the saved phrase on the paired speaker. When Cactus Needle receives it, it asks for confirmation. Say “yes” within 30 seconds in the same conversation. Say “no” to cancel. A sent request does not establish that a cycle started.
5. Use **Edit** or **Remove action** to maintain mappings. They persist when tracking is off. Anyone speaking to this Pop can confirm a saved action. Only expose scripts and controls suitable for household voice use.

The editor supports switches, input booleans, lights, fans, buttons, input buttons, scenes, scripts and option selectors, subject to exposure and capabilities. Brightness and selector values are fixed per mapping. Use a script for multiple steps. The editor checks the entity again before calling it. If the device was replaced, reselect its control.

Match the complete wording, including “the” if used. Capitalisation, extra spaces and trailing periods, question marks and exclamation marks are ignored. A built-in Assist command handled before Cactus Needle will not reach these mappings. Prefer a distinctive phrase such as “run the evening wash”.

## 10. Run routines by name

In Home Assistant go to **Settings → Automations & scenes → Scripts**. Use the built-in editor to create a script named **Bedtime** with the actions you want. Expose the script to Assist and add **Sleep Mode** as an entity alias. No extra editor is required.

On the paired speaker, say “turn on sleep mode”, “activate bedtime” or “run bedtime”. When Cactus Needle handles the request it asks for confirmation. Answer “yes” within 30 seconds. The routine name or alias must match exactly. If two controls share a name, use a unique alias. Pop Manager also searches these aliases when you link a phrase. A saved mapping or correction takes priority over automatic routine matching in Cactus Needle.

Scenes work the same way. For a different phrase like “good night”, use **Voice actions → New action** or **Recent commands → Link action**. Choose the script and **Run**. If a script needs parameters, wrap it in a script that supplies those values.

For an automation that listens to an input boolean, expose the helper and say “turn on sleep mode”. It must change state to trigger a state transition. Enabling an automation only arms it. For a routine you can run repeatedly, put the shared actions in a script and call it from both the automation and the Pop. Create a separate morning routine to reverse changes.
