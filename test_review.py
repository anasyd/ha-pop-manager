"""Run with HA installed. No speaker, secrets or device actions."""
import asyncio
from types import SimpleNamespace as N
from unittest.mock import AsyncMock, Mock, patch
from homeassistant.components.conversation import ConversationInput
from homeassistant.core import Context
from custom_components.cactus_needle import conversation as c, manager as m


async def run():
    hass=N(data={})
    with patch.object(m,'Store'):
        manager=m.Manager(hass,'test')
    manager.track(True)
    manager.rules={'dim the lamb':'dim the lamp'}
    manager.owns=lambda req:req.device_id=='test'
    hass.data[m.KEY]=manager
    agent=c.CactusConversation(hass,N(runtime_data=N(infer=AsyncMock(return_value={"function_calls":[]})),entry_id='a'))
    log=N(conversation_id='conversation')
    async def ask(text,device='test'):
        req=ConversationInput(text=text,context=Context(),conversation_id='conversation',device_id=device,
            satellite_id=None,language='en',agent_id='conversation.cactus_needle')
        return await agent._async_handle_message(req,log)
    with patch.object(c,'parse_brightness',return_value=None), patch.object(c,'parse_basic',return_value=None), patch.object(c,'parse_color',return_value=None), patch.object(c,'device_request',return_value=False), patch.object(c,'spoken_weather',create=True):
        first=await ask('Dim the lamb.')
        assert first.continue_conversation,first
        assert 'dim the lamp' in first.response.speech['plain']['speech']
        assert 'Cancelled' in (await ask('no')).response.speech['plain']['speech']
        await ask('dim the lamb')
        with patch('custom_components.cactus_needle.spoken_weather.parse',return_value=None,create=True), patch.object(c.agenda,'parse',return_value=None) as parse:
            await ask('yes')
            parse.assert_called()
            assert parse.call_args.args[0]=='dim the lamp',parse.call_args
        await ask('dim the lamb')
        manager.rules.clear()
        assert 'Cancelled' in (await ask('yes')).response.speech['plain']['speech']
    print("Approval, rejection and revoked rule checks passed")

asyncio.run(run())
