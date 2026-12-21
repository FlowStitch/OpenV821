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
  for (const [width,height] of [[3840,2160],[1920,1080],[1366,768],[768,1024],[390,844]]) {
    const page = await browser.newPage({viewport:{width,height}});
    await page.goto(origin);
    await text(page,"#stream-status","Fixture");
    assert.equal(await page.locator("#video-spec").textContent(),"640 \u00d7 360 \u00b7 MJPEG");
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth),true,
      width + "px viewport must fit");
    if (width < 832) {
      await page.getByRole("button",{name:"Open menu"}).click();
      assert.equal(await page.locator("#menu").getAttribute("aria-expanded"),"true");
      await page.keyboard.press("Escape");
      assert.equal(await page.locator("#menu").getAttribute("aria-expanded"),"false");
      await page.locator("#menu").blur();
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
