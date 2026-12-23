"""Exercise the actual conversation path with simulated HA controls."""
import asyncio
from types import SimpleNamespace as N
from unittest.mock import AsyncMock, Mock, patch
from homeassistant.components.conversation import ConversationInput
from homeassistant.core import Context
from custom_components.cactus_needle import conversation as c, manager as m, voice_actions as v


async def run():
    eid = 'button.dishwasher_start'
    states = {
        eid: N(entity_id=eid, name="Dishwasher start", state="unknown", attributes={}),
        "light.desk": N(name="Desk", state="off", attributes={"supported_color_modes":["hs"]}),
        "select.program": N(name="Mode", state="Eco", attributes={"options":["Eco"]}),
    }
    registry = N(id='first', disabled_by=None, entity_category=None)
    services = N(has_service=lambda *args: True, async_call=AsyncMock())
    hass = N(data=dict(pop_manager_vocab='', pop_manager_fallback=False), services=services,
             states=N(get=states.get, async_all=lambda domain:[states[eid]] if domain=='button' else []))
    with patch.object(m,'Store'):
        manager = m.Manager(hass,'test')
    manager.store.async_save = AsyncMock()
    manager.owns = lambda req:req.device_id=='test'
    hass.data[m.KEY] = manager
    agent = c.CactusConversation(hass,N(runtime_data=N(),entry_id='a'))
    async def ask(text):
        req = ConversationInput(text=text,context=Context(),conversation_id='chat',device_id='test',
            satellite_id=None,language='en',agent_id='conversation.cactus_needle')
        result = await agent._async_handle_message(req,N(conversation_id='chat'))
        return result.response.speech['plain']['speech']

    with patch.object(v,'async_should_expose',return_value=True) as exposed, patch.object(
        v.er,'async_get',return_value=N(async_get=lambda _:registry)):
        assert (await manager.run(dict(action='targets')))['targets'][0]['choices']=={'press':'Press'}
        cmd = dict(action='bind',revision=0,entity=eid,identity='first',operation='press',heard='Start dishwasher')
        await manager.run(cmd)
        assert manager.store.async_save.await_args.args[0]['bindings']
        assert 'Dishwasher start' in await ask('Start dishwasher.')
        assert 'Cancelled' in await ask('no')
        for field, wrong, previous in [('id','second','first'), ('state','unavailable','unknown'), ('exposed',False,True)]:
            assert 'Should I' in await ask('start dishwasher')
            obj, attr = {'id':(registry,'id'),'state':(states[eid],'state'),'exposed':(exposed,'return_value')}[field]
            setattr(obj,attr,wrong)
            assert 'sent' not in await ask('yes')
            setattr(obj,attr,previous)
        services.async_call.assert_not_awaited()
        await ask('START dishwasher')
        assert 'sent' in await ask('yes')
        assert services.async_call.await_args.args==('button','press',dict(entity_id=eid))
        await ask('Start dishwasher')
        await manager.run(dict(action='unbind',previous='start dishwasher',revision=1))
        assert 'Cancelled' in await ask('yes')
        services.async_call.assert_awaited_once()
        for entity,op,value,valid in [('light.desk','brightness','20',True),('light.desk','brightness','120',False),
                ('select.program','select_option','Eco',True),('select.program','select_option','Hot',False),
                (eid,'turn_on','',False)]:
            try:
                v.resolve(hass,dict(entity=entity,operation=op,value=value,identity='first'))
                assert valid
            except ValueError:
                assert not valid
    print('Voice action checks passed')

asyncio.run(run())
