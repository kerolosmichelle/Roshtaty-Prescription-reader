/**
 * Regenerates the screenshots in /screenshots.
 *
 * Usage:
 *   cd tools
 *   npm install
 *   npm run shots
 *
 * The app must be running on http://127.0.0.1:5000 (start.bat).
 * Set CHROME_PATH to override the Chrome/Edge executable if needed.
 */

const puppeteer = require("puppeteer-core");
const path = require("path");
const fs = require("fs");

const BASE = process.env.APP_URL || "http://127.0.0.1:5000";
const OUT = path.resolve(__dirname, "..", "screenshots");
const SAMPLE = path.resolve(__dirname, "..", "frontend", "assets", "sample-prescription.png");

const CHROME_CANDIDATES = [
    process.env.CHROME_PATH,
    "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
    "C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe",
    "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe",
    "C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe",
].filter(Boolean);

const CHROME = CHROME_CANDIDATES.find((candidate) => fs.existsSync(candidate));

if (!CHROME) {
    console.error("Chrome or Edge was not found. Set CHROME_PATH to the executable.");
    process.exit(1);
}

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

async function settle(page) {
    await page.evaluate(() => document.fonts.ready);
    await sleep(500);
}

async function shot(page, name, fullPage = false) {
    await page.screenshot({ path: path.join(OUT, name), fullPage });
    console.log("saved", name);
}

async function open(browser, width, height, query) {
    const page = await browser.newPage();
    await page.emulateMediaFeatures([{ name: "prefers-reduced-motion", value: "reduce" }]);
    await page.setViewport({ width, height, deviceScaleFactor: 2 });
    await page.goto(`${BASE}/${query}`, { waitUntil: "networkidle0" });
    return page;
}

(async () => {
    fs.mkdirSync(OUT, { recursive: true });

    const browser = await puppeteer.launch({
        executablePath: CHROME,
        headless: "new",
        userDataDir: path.join(process.env.TEMP || "/tmp", `Roshtaty-shots-${Date.now()}`),
        args: ["--hide-scrollbars", "--font-render-hinting=none"],
    });

    /* Upload states */
    const uploadPage = await open(browser, 1440, 1100, "?shot=empty");
    await settle(uploadPage);
    await shot(uploadPage, "01-upload-empty.png");

    const input = await uploadPage.$("#imageInput");
    await input.uploadFile(SAMPLE);
    await uploadPage.waitForSelector("#preview:not([hidden])");
    await settle(uploadPage);
    await shot(uploadPage, "02-upload-selected.png");

    /* Result */
    const resultPage = await open(browser, 1440, 1380, "?demo=1");
    await resultPage.waitForSelector("#resultsContent:not([hidden])", { timeout: 120000 });
    await settle(resultPage);
    await shot(resultPage, "03-results.png");

    const workspace = await resultPage.$(".workspace");
    await workspace.screenshot({ path: path.join(OUT, "03b-results-workspace.png") });
    console.log("saved 03b-results-workspace.png");

    await shot(resultPage, "04-results-full.png", true);

    /* History â€” add a second saved scan so the grid is not half empty */
    await resultPage.evaluate(() => window.loadSample(1));
    await resultPage.waitForFunction(
        () => document.querySelectorAll(".history-card").length >= 2,
        { timeout: 120000 }
    );
    await settle(resultPage);

    await resultPage.setViewport({ width: 1440, height: 900, deviceScaleFactor: 2 });
    await resultPage.evaluate(() => {
        const top = document.getElementById("history").getBoundingClientRect().top + scrollY;
        window.scrollTo(0, top - 96);
    });
    await settle(resultPage);
    await shot(resultPage, "05-history.png");

    const historySection = await resultPage.$("#history");
    await historySection.screenshot({ path: path.join(OUT, "05b-history-section.png") });
    console.log("saved 05b-history-section.png");

    /* Second sample */
    const secondPage = await open(browser, 1440, 1380, "?sample=2");
    await secondPage.waitForSelector("#resultsContent:not([hidden])", { timeout: 120000 });
    await settle(secondPage);
    await shot(secondPage, "06-results-sample-2.png");
    await shot(secondPage, "07-results-sample-2-full.png", true);

    /* Mobile */
    const mobile = await browser.newPage();
    await mobile.emulateMediaFeatures([{ name: "prefers-reduced-motion", value: "reduce" }]);
    await mobile.setViewport({ width: 390, height: 844, deviceScaleFactor: 2, isMobile: true });
    await mobile.goto(`${BASE}/?demo=1`, { waitUntil: "networkidle0" });
    await mobile.waitForSelector("#resultsContent:not([hidden])", { timeout: 120000 });
    await mobile.evaluate(() => {
        const top = document.querySelector(".workspace").getBoundingClientRect().top + scrollY;
        window.scrollTo(0, top - 88);
    });
    await settle(mobile);
    await shot(mobile, "08-mobile-results.png");
    await shot(mobile, "09-mobile-full.png", true);

    await browser.close();
    console.log("done");
})().catch((error) => {
    console.error("SCREENSHOT FAILED:", error);
    process.exit(1);
});
