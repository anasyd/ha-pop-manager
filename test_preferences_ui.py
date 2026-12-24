from playwright.sync_api import sync_playwright

with sync_playwright() as w:
    b = w.chromium.launch()
    p = b.new_page(viewport=dict(width=390, height=820))
    p.set_default_timeout(3000)
    p.add_script_tag(path="custom_components/cactus_needle/manager.js")
    p.evaluate("""()=>{window.c=document.createElement('cactus-pop-manager');document.body.append(c);
    window.data={revision:1,members:{},options:{area:{},calendar:{},todo:{},phone:{mobile_app_sample:'Sample'}}};
    c.drawFamily(data);c.api=async(action,msg)=>{window.req={action,...msg};return {family:{...data,revision:++data.revision,members:msg.member?{p:msg.member}:{}}}}}""")
    p.locator("#addMember").click()
    p.locator("[name=name]").fill("Alex Smith")
    alias = p.locator("[name=alias]")
    alias.fill("Al")
    alias.press("Enter")
    alias.fill("Coach")
    p.locator("[name=phone]").select_option("mobile_app_sample")
    p.locator("[name=volume]").fill("35")
    p.evaluate("c.drawFamily(data)")
    assert p.locator("#family").evaluate("e=>e.scrollWidth<=e.clientWidth")
    p.get_by_text("Save member", exact=True).click()
    p.get_by_text("Member saved", exact=True).wait_for()
    assert p.evaluate(
        "req.member.aliases.join(',')==='Al,Coach'&&req.member.volume===35&&req.member.phone==='mobile_app_sample'"
    )
    p.locator("#members button").click()
    p.get_by_label("Remove Al", exact=True).click()
    p.locator("[name=announce]").uncheck()
    p.get_by_text("Save member", exact=True).click()
    assert p.evaluate(
        "req.person==='p'&&!req.member.announce&&req.member.aliases.join()==='Coach'"
    )
    p.locator("#members button").click()
    p.on("dialog", lambda d: d.accept())
    p.locator("#removeMember").click()
    p.get_by_text("Member removed", exact=True).wait_for()
    print("Family editor passed")
