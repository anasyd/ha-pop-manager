"""Browser smoke test against a mock authenticated HA connection."""

from pathlib import Path
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport=dict(width=320, height=760))
    page.add_script_tag(
        path=str(Path(__file__).parent / "custom_components/cactus_needle/manager.js")
    )
    page.evaluate("""()=>{
        const panel=document.createElement('cactus-pop-manager')
        const saved={vocabulary:'chai',fallback:false,revision:0,history:[],timing:{needle:1000}}
        panel.hass={callWS:async m=>{
            if(m.type!=='cactus_needle/manager')throw Error('type')
            if(m.action==='status')return {connection:'Connected',models:{needle:{actions:['restart','shell']}}}
            if(m.action==='targets')return {targets:[
                {entity:'button.start',identity:'btn',online:true,name:'Start dishwasher',choices:{press:'Press'}},
                {entity:'light.desk',identity:'desk',online:true,name:'Desk',choices:{turn_on:'On',brightness:'Brightness'}}]}
            if(m.action==='bind'){
                if(m.revision!==saved.revision)throw Error('revision')
                saved.bindings={[m.heard]:{...m,label:m.operation+' '+m.entity}}
                saved.revision++
            }
            if(m.action==='unbind'){saved.bindings={};saved.revision++}
            if(m.action==='save'){
                if(m.revision!==saved.revision)throw Error('revision')
                Object.assign(saved,{revision:m.revision+1,vocabulary:m.vocabulary,fallback:m.fallback})
            }
            if(m.action==='track')Object.assign(saved,{tracking:m.enabled,history:m.enabled?[{id:'abc',editable:true,reply:'Unable to match',text:'<img src="">',at:new Date()}]:[]})
            if(m.action==='teach')Object.assign(saved,{rules:{test:m.replacement},revision:saved.revision+1,history:[]})
            if(m.action==='forget')Object.assign(saved,{rules:{},revision:saved.revision+1})
            if(m.action==='restart')return {message:'Restarted'}
            return structuredClone(saved)
        }}
        document.body.style.margin='0'
        document.body.append(panel)
    }""")
    assert page.locator("#needle").inner_text() == "1.00 s"
    assert page.locator(".actions button").count() == 1
    page.on("dialog", lambda d: d.accept())
    page.locator(".actions button").click()
    assert page.locator("#notice").inner_text() == "Restarted"
    page.locator("#vocab").fill("ß" * 4100)
    assert page.locator("#save").is_disabled()
    page.locator("#vocab").fill("abc\nxyz")
    page.locator("#fallback").check()
    page.locator("#save").click()
    assert page.locator("#notice").inner_text() == "Saved for the next request."
    page.locator("#vocab").fill("discard me")
    page.locator("#undo").click()
    assert page.locator("#vocab").input_value() == "abc\nxyz"
    page.locator("#tracking").check()
    assert (
        page.locator("img").count() == 0
        and "<img" in page.locator("#history").inner_text()
    )
    page.get_by_text("Link action",exact=True).click()
    assert page.locator("#phrase").input_value() == '<img src="">'
    page.locator("#cancelFlow").click()
    page.get_by_text("Correct",exact=True).click()
    page.get_by_label("Intended command").fill("Turn on the lamp")
    page.get_by_text("Save correction",exact=True).click()
    assert "Turn on the lamp" in page.locator("#rules").inner_text()
    page.get_by_text("Remove",exact=True).click()
    assert "Turn on the lamp" not in page.locator("#rules").inner_text()
    page.locator("#tracking").uncheck()
    assert not page.locator("#history").inner_text()
    page.locator("#newFlow").click()
    page.locator("#phrase").fill("Start dishwasher")
    page.locator("#filter").fill("dish")
    page.locator("#entity").select_option("button.start")
    assert "Press" in page.locator("#preview").inner_text()
    for width in (320, 768, 1200):
        page.set_viewport_size({"width": width, "height": 740})
        assert page.locator("main").evaluate("e=>e.scrollWidth===e.clientWidth")
    page.locator("#bind").click()
    assert "Start dishwasher" in page.locator("#bindings").inner_text()
    page.locator("#bindings").get_by_text("Edit").click()
    page.locator("#entity").select_option("light.desk")
    page.locator("#operation").select_option("brightness")
    page.locator("#level").fill("101")
    assert page.locator("#bind").is_disabled()
    page.locator("#level").fill("25")
    assert "25%" in page.locator("#preview").inner_text()
    page.locator("#cancelFlow").click()
    page.get_by_text("Remove action").click()
    assert not page.locator("#bindings").inner_text()
    browser.close()
    print("Pop Manager UI passed")
