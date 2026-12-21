"use strict";
const assert = require("node:assert/strict");
const { before, after, test } = require("node:test");
const { spawn } = require("node:child_process");
const fs = require("node:fs");
const path = require("node:path");
const { chromium } = require("playwright");

let browser, server, origin;
const screenshots = process.env.OPENV821_SCREENSHOTS;
const chrome = process.env.OPENV821_CHROME;

before(async () => {
  server = spawn(process.env.OPENV821_PYTHON || "python", ["-u", "scripts/preview_console.py", "--port", "0"], {stdio:["ignore","pipe","ignore"]});
  origin = await new Promise((resolve, reject) => {
    let text = "";
    const timer = setTimeout(() => reject(new Error("Preview server start timeout")), 5000);
    server.stdout.on("data", part => {
      text += part;
      const url = text.match(/http:\/\/127\.0\.0\.1:\d+/);
      if (url) { clearTimeout(timer); resolve(url[0]); }
    });
    server.once("error", error => { clearTimeout(timer); reject(error); });
    server.once("exit", code => { clearTimeout(timer); reject(new Error("Preview process exited " + code)); });
  });
  browser = await chromium.launch(chrome ? {executablePath:chrome} : {channel:"chrome"});
});
after(async () => { if (browser) await browser.close(); if (server) server.kill(); });

async function text(page, selector, expected) {
  await page.waitForFunction(({selector, expected}) => document.querySelector(selector)?.textContent.includes(expected), {selector,expected});
}
async function desktop() {
  const page = await browser.newPage({viewport:{width:1366,height:768}});
  await page.goto(origin);
  await text(page, "#stream-status", "Fixture");
  return page;
}
async function clickNav(page,name) { await page.locator("#navigation").getByRole("link",{name,exact:true}).click(); }
async function mode(page,name) { await page.locator("#fixture-scenario").selectOption(name); }

test("navigation reuses the single stream and stops it outside camera viewing", async () => {
  const page = await browser.newPage({viewport:{width:1366,height:768}});
  let connections = 0;
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  page.on("request", request => { if (new URL(request.url()).pathname === "/cgi-bin/mjpeg") connections++; });
  await page.goto(origin);
  await text(page,"#stream-status","Fixture");
  await clickNav(page,"Live view");
  await text(page,"#page-title","Live view");
  await clickNav(page,"Overview");
  await text(page,"#page-title","Camera overview");
  assert.equal(connections,1);
  await clickNav(page,"Imaging");
  await text(page,"#page-title","Imaging");
  assert.equal(await page.locator("#preview").getAttribute("src"),null);
  await page.locator("#red").fill("12");
  await page.getByRole("button",{name:"Apply preview settings"}).click();
  await text(page,"#stream-status","Fixture");
  assert.equal(connections,2);
  assert.match(await page.locator("#preview").getAttribute("src"),/cr=12/);
  assert.deepEqual(errors,[]);
  await page.close();
});

test("theme persists, keyboard navigation works, and dialogs restore focus", async () => {
  const page = await desktop();
  await page.keyboard.press("Tab");
  assert.equal(await page.evaluate(() => document.activeElement.textContent),"Skip to content");
  await clickNav(page,"System");
  await page.locator("#theme").selectOption("light");
  await page.reload();
  await page.waitForFunction(() => document.documentElement.dataset.theme === "light");
  assert.equal(await page.locator("#theme").inputValue(),"light");
  await clickNav(page,"Overview");
  await page.getByRole("button",{name:"Manage presets"}).click();
  await page.waitForFunction(() => document.activeElement.id === "preset-name");
  await page.keyboard.press("Escape");
  assert.equal(await page.locator("#presets-dialog").isVisible(),false);
  assert.match(await page.evaluate(() => document.activeElement.textContent),/Manage presets/);
  await page.close();
});

test("STOP remains usable during movement and preset names are validated", async () => {
  const page = await desktop();
  await page.getByRole("button",{name:"Pan right"}).click();
  await page.waitForFunction(() => document.querySelector("[data-command=right]").disabled);
  assert.equal(await page.locator("#emergency-stop").isEnabled(),true);
  await page.locator("#emergency-stop").click();
  await page.waitForFunction(() => {
    const x = Number(document.querySelector("#pan").textContent);
    return 0 < x && x < 50;
  });
  await page.getByRole("button",{name:"Manage presets"}).click();
  await page.locator("#preset-name").fill("<wrong>");
  assert.equal(await page.locator("#preset-name").evaluate(el => el.checkValidity()),false);
  await page.locator("#preset-name").fill("Test_position");
  await page.getByRole("button",{name:"Save preset"}).click();
  await page.waitForFunction(() => document.querySelector("#presets").value === "Test_position");
  await page.close();
});

test("fixture exposes unsupported, offline, busy, authentication, and write error states", async () => {
  const page = await desktop();
  await mode(page,"busy");
  await text(page,"#stream-message","Capture slot busy");
  await mode(page,"offline");
  await text(page,"#connection","Disconnected");
  assert.equal(await page.locator("#emergency-stop").isDisabled(),true);
  await mode(page,"auth");
  await text(page,"#connection","Session unavailable");
  await mode(page,"unsupported");
  await text(page,"#connection","Unsupported firmware");
  assert.equal(await page.locator("#ptz-card").isVisible(),false);
  await mode(page,"write");
  await text(page,"#connection","Connected");
  await clickNav(page,"Imaging");
  await page.locator("[name=horizontal]").check();
  await page.getByRole("button",{name:"Save orientation"}).click();
  await text(page,"#notice","Cannot save orientation");
  const fixtureChange = page.waitForResponse(response => response.url() === origin + "/fixture");
  await mode(page,"online");
  await fixtureChange;
  await text(page,"#connection","Connected");
  await page.waitForFunction(() => !document.querySelector("#refresh").disabled);
  await page.locator("[name=horizontal]").check();
  await page.getByRole("button",{name:"Save orientation"}).click();
  await text(page,"#notice","Orientation saved");
  await page.reload();
  await page.waitForFunction(() => document.querySelector("input[name=horizontal]").checked);
  await page.close();
});

test("untrusted names render as text and cross-origin or unauthenticated requests are rejected", async () => {
  const page = await browser.newPage();
  await page.route("**/ui/capabilities.json",async route => {
    const original = await route.fetch();
    const profile = await original.json();
    profile.name = "<img src=x onerror=alert(1)>";
    await route.fulfill({response:original,json:profile});
  });
  await page.goto(origin);
  await text(page,"#device-name","<img");
  assert.equal(await page.locator("#device-name img").count(),0);
  const badOrigin = await page.request.post(origin + "/cgi-bin/ptz",{headers:{Origin:"http://invalid.test"},data:"invalid\nstatus\n"});
  assert.equal(badOrigin.status(),403);
  const badToken = await page.request.post(origin + "/cgi-bin/ptz",{headers:{Origin:origin},data:"invalid\nstatus\n"});
  assert.equal(badToken.status(),403);
  await page.close();
});

test("component previews handle setup and consent transitions", async () => {
  const page = await browser.newPage();
  await page.goto(origin + "/showcase");
  await page.getByRole("button",{name:"Setup states"}).click();
  await page.locator("#setup-state").selectOption("failed");
  await text(page,"#setup-message","Verification failed");
  await page.getByRole("button",{name:"Diagnostics",exact:true}).click();
  await page.locator("#export-level").selectOption("3");
  assert.equal(await page.locator("#export-button").isDisabled(),true);
  await page.locator("#export-consent").check();
  await page.locator("#export-button").click();
  await text(page,"#export-output","No files or firmware");
  await page.close();
});

test("responsive viewports fit without horizontal overflow and save review screenshots", async () => {
  if (screenshots) fs.mkdirSync(screenshots,{recursive:true});
  for (const [width,height] of [[3840,2160],[1920,1080],[1366,768],[768,1024],[412,915],[390,844],[360,800],[320,568]]) {
    const page = await browser.newPage({viewport:{width,height}, hasTouch:width < 832, isMobile:width < 832});
    await page.goto(origin);
    await text(page,"#stream-status","Fixture");
    assert.equal(await page.locator("#video-spec").textContent(),"640 \u00d7 360 \u00b7 MJPEG");
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth),true,
      width + "px viewport must fit");
    const preview = await page.evaluate(() => {
      const rect = selector => document.querySelector(selector).getBoundingClientRect();
      const frame = rect("#video-surface"), panel = rect("#video-card"), toolbar = rect(".video-controls");
      return {ratio:frame.width/frame.height, centerDelta:(frame.left+frame.right-panel.left-panel.right)/2,
        imageFit:getComputedStyle(document.querySelector("#preview")).objectFit, toolbarDelta:toolbar.left-frame.left};
    });
    assert.ok(Math.abs(preview.ratio - 16 / 9) < .02, "viewport aspect ratio");
    assert.ok(Math.abs(preview.centerDelta) <= 1, "centered viewport");
    assert.ok(Math.abs(preview.toolbarDelta) <= 1, "toolbar aligned with viewport");
    assert.equal(preview.imageFit,"contain");
    if (width < 832) {
      await page.getByRole("button",{name:"Open navigation"}).tap();
      assert.equal(await page.locator("#menu").getAttribute("aria-expanded"),"true");
      await page.keyboard.press("Escape");
      assert.equal(await page.locator("#menu").getAttribute("aria-expanded"),"false");
      await page.locator("#menu").blur();
      if (screenshots && width === 390) {
        await page.getByRole("button",{name:"Open navigation"}).press("Enter");
        await page.screenshot({path:path.join(screenshots,"drawer-mobile.png")});
        await page.getByRole("button",{name:"Close navigation"}).tap();
      }
    }
    if (screenshots) await page.screenshot({path:path.join(screenshots,"console-" + width + "x" + height + ".png"),fullPage:true});
    if (screenshots && width === 1366) {
      await page.goto(origin+"/showcase");
      await page.locator("[data-theme-select]").selectOption("light");
      await page.screenshot({path:path.join(screenshots,"showcase-light.png"),fullPage:true});
      await page.getByRole("button",{name:"Setup states"}).click();
      await page.locator("#setup-state").selectOption("failed");
      await page.screenshot({path:path.join(screenshots,"showcase-install-failed.png"),fullPage:true});
    }
    await page.close();
  }
});

const scrollY = page => page.evaluate(() => window.scrollY);
async function positionPage(page, where) {
  return page.evaluate(where => {
    const max = document.documentElement.scrollHeight - innerHeight;
    scrollTo(0, where === "top" ? 0 : where === "middle" ? Math.round(max / 2) : max - 8);
    return window.scrollY;
  }, where);
}
async function mobilePage(width,height) {
  const page = await browser.newPage({viewport:{width,height},hasTouch:true,isMobile:true});
  await page.goto(origin);
  await text(page,"#stream-status","Fixture");
  return page;
}
test("mobile drawer preserves top, middle, and near-bottom positions for every dismissal", async () => {
  for (const [width,height] of [[320,568],[360,800],[390,844],[412,915],[768,1024]]) {
    const page = await mobilePage(width,height);
    await page.locator("main").evaluate(el => {el.style.minHeight="150vh";});
    const menu = page.locator("#menu");
    for (const where of ["top","middle","bottom"]) {
      const originalY = await positionPage(page,where);
      for (const method of ["close","backdrop","escape","logo"]) {
        await menu.tap();
        assert.equal(await scrollY(page),originalY);
        assert.equal(await menu.getAttribute("aria-expanded"),"true");
        assert.equal(await page.evaluate(() => document.activeElement.id),"menu-close");
        const close = page.getByRole("button",{name:"Close navigation"});
        const target = await close.boundingBox();
        assert.ok(target.width >= 44 && target.height >= 44);
        if (method === "close") await close.tap();
        if (method === "backdrop") await page.touchscreen.tap(width-32,Math.floor(height / 2));
        if (method === "escape") await page.keyboard.press("Escape");
        if (method === "logo") await page.locator(".sidebar .brand").tap();
        assert.equal(await menu.getAttribute("aria-expanded"),"false",width+"px "+where+" "+method);
        assert.equal(await scrollY(page),originalY,width+"px "+where+" "+method);
        assert.equal(await page.evaluate(() => document.activeElement.id),"menu");
      }
    }
    await page.close();
  }
});

test("drawer traps focus and touch scroll, scrolls inside, and unlocks on desktop resize", async () => {
  const page = await mobilePage(390,380);
  await page.locator("main").evaluate(el => {el.style.minHeight="155vh";});
  const before = await positionPage(page,"middle");
  await page.getByRole("button",{name:"Open navigation"}).tap();
  assert.equal(await page.locator(".workspace").evaluate(el => el.inert),true);
  assert.equal(await page.locator("html").evaluate(el => getComputedStyle(el).overflowY),"hidden");
  for (const key of ["Tab","Shift+Tab"]) {
    for (let i=0;i<12;i++) {
      await page.keyboard.press(key);
      assert.equal(await page.evaluate(() => document.querySelector("#sidebar").contains(document.activeElement)),true);
    }
  }
  const cdp = await page.context().newCDPSession(page);
  const swipe = async (x) => {
    const touch = (type, y) => cdp.send("Input.dispatchTouchEvent",{type,touchPoints:y === undefined ? [] : [{x,y}]});
    await touch("touchStart",310);
    for(let y=290;y>=120;y-=20) await touch("touchMove",y);
    await touch("touchEnd");
  };
  await swipe(356);
  assert.equal(await scrollY(page),before);
  await page.locator("#sidebar").evaluate(el => {el.scrollTop=0;});
  assert.ok(await page.locator("#sidebar").evaluate(el => el.scrollHeight>el.clientHeight));
  await swipe(170);
  await page.waitForFunction(() => document.querySelector("#sidebar").scrollTop > 0);
  assert.equal(await scrollY(page),before);
  await page.setViewportSize({width:1366,height:768});
  await page.waitForFunction(() => !document.documentElement.classList.contains("navigation-open"));
  assert.equal(await page.locator(".workspace").evaluate(el => el.inert),false);
  assert.equal(await page.locator("#menu").getAttribute("aria-expanded"),"false");
  assert.notEqual(await page.locator("html").evaluate(el => getComputedStyle(el).overflowY),"hidden");
  assert.equal(await page.evaluate(() => document.activeElement.dataset.route),"overview");
  await page.getByRole("button",{name:"Collapse sidebar"}).click();
  assert.equal(await page.getByRole("button",{name:"Expand sidebar"}).getAttribute("aria-expanded"),"false");
  await page.close();
});

test("selecting a different drawer destination closes it and moves focus to content", async () => {
  const page = await mobilePage(390,844);
  await positionPage(page,"near bottom");
  await page.getByRole("button",{name:"Open navigation"}).tap();
  await page.locator("#navigation").getByRole("link",{name:"Live view"}).tap();
  await text(page,"#page-title","Live view");
  assert.equal(await page.locator("#menu").getAttribute("aria-expanded"),"false");
  assert.equal(await page.evaluate(() => document.activeElement.id),"content");
  assert.equal(await scrollY(page),0);
  await page.close();
});

test("showcase separates failed, pending, completed, warning and rollback states", async () => {
  const page = await browser.newPage({viewport:{width:1366,height:768}});
  await page.goto(origin+"/showcase");
  await page.getByRole("button",{name:"Setup states"}).click();
  const current = page.locator("#sample-steps [aria-current=step]");
  const progress = page.locator("#setup-progress");
  await page.locator("#setup-state").selectOption("writing");
  const activeColor = await progress.evaluate(el => getComputedStyle(el).accentColor);
  const previous = await progress.getAttribute("value");
  assert.equal(await current.getAttribute("data-install-state"),"active");
  await page.locator("#setup-state").selectOption("failed");
  assert.equal(await current.getAttribute("data-install-state"),"failed");
  assert.match(await current.textContent(),/Installation\s*Failed/);
  assert.equal(await progress.getAttribute("value"),previous);
  assert.equal(await progress.evaluate(el => getComputedStyle(el).accentColor),
    await current.locator(".install-step-status").evaluate(el => getComputedStyle(el).color));
  const failedColor = await progress.evaluate(el => getComputedStyle(el).accentColor);
  assert.notEqual(failedColor,activeColor);
  assert.equal(await progress.evaluate(el => el.getAnimations({subtree:true}).length),0);
  assert.equal(await page.locator("#sample-steps li").nth(5).getAttribute("data-install-state"),"completed");
  assert.equal(await page.locator("#sample-steps li").nth(7).getAttribute("data-install-state"),"pending");
  assert.match(await page.locator("#setup-message").textContent(),/checksum did not match.*kept the previous slot/);
  if(screenshots) await page.screenshot({path:path.join(screenshots,"installation-failure.png"),fullPage:true});
  for (const [scenario,state,status] of [["unsupported","warning","Warning"],["cancelled","cancelled","Cancelled"],
       ["rollback","rollback","Rolling back"],["restored","restored","Rollback verified"],
       ["rollback-failed","rollback-failed","Rollback failed"],["complete","completed","Completed"]]) {
    await page.locator("#setup-state").selectOption(scenario);
    assert.equal(await current.getAttribute("data-install-state"),state);
    assert.match(await current.textContent(),new RegExp(status));
    assert.equal(await progress.getAttribute("data-install-state"),state);
    if (scenario==="rollback") assert.equal(await progress.getAttribute("value"),null);
  }
  await page.close();
});
