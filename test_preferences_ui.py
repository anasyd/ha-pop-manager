from playwright.sync_api import sync_playwright

with sync_playwright() as w:
    b = w.chromium.launch()
    p = b.new_page(viewport=dict(width=390, height=820))
    p.set_default_timeout(3500)
    p.add_script_tag(path="custom_components/cactus_needle/manager.js")
    p.evaluate(
        """()=>{window.c=document.createElement('cactus-pop-manager');document.body.append(c);window.settings={alex:{priority:'time-sensitive',volume:60}};c.drawPhones(settings);c.api=async(action,msg)=>{window.req={action,...msg};return {phones:{alex:msg}}}}"""
    )
    p.locator("#phones select").select_option("active")
    p.locator("#phones input").fill("35")
    p.evaluate("c.drawPhones(settings)")
    p.locator("#phones button").click()
    p.get_by_text("Saved", exact=True).wait_for()
    assert p.evaluate(
        "req.priority==='active'&&req.volume===35&&req.person==='alex'&&req.action==='phone_settings'"
    )
    print("Pop Manager preferences passed")
