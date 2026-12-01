#!/usr/bin/env node

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const schedule = require("../js/schedule_logic.js");
const source = fs.readFileSync(path.join(__dirname, "../js/app.js"), "utf8");
const csv = "2026-12-07,bio,Chořelice,0\n2027-01-25,bio,Chořelice,0\n2027-01-21,bio,Strouhalova,0\n";

class Element {
    constructor() {
        this.children = [];
        this.listeners = new Map();
        this.style = { setProperty() {} };
        this.classList = { add() {}, remove() {}, toggle() {} };
    }
    set innerHTML(value) { this.children = []; }
    appendChild(child) {
        this.children.push(child);
        if (child.selected) this.value = String(child.value);
    }
    append(...children) { children.forEach(child => this.appendChild(child)); }
    addEventListener(name, callback) { this.listeners.set(name, callback); }
    trigger(name, value = this.value) { this.listeners.get(name)({ target: { value } }); }
    setAttribute() {}
    querySelector() { return null; }
    querySelectorAll() { return []; }
    remove() {}
}

class December2026 extends Date {
    constructor(...args) { super(...(args.length ? args : ["2026-12-01T12:00:00Z"])); }
}

async function openPage(href, state = null) {
    const url = new URL(href, "http://localhost:8000");
    const ids = ["calendarContainer", "controls", "monthSelect", "prevMonth", "nextMonth", "yearSelect",
        "locationSearch", "locationOptions", "resetFilter", "footerControls", "pdfYear", "pdfMonth"];
    const elements = new Map(ids.map(id => [id, new Element()]));
    const errors = [];
    const pdfRequests = [];
    const context = {
        Date: December2026,
        URL,
        URLSearchParams,
        setTimeout: callback => callback(),
        console: { error: (...args) => errors.push(args) },
        fetch: async () => ({ ok: true, text: async () => csv }),
        generateWasteCalendarPDF: (...args) => pdfRequests.push(args),
        window: {
            location: { href: url.href, pathname: url.pathname, search: url.search },
            STREET_NAME: url.pathname.includes("chorelice") ? "Chořelice" : undefined,
            SVOZ_SCHEDULE_LOGIC: schedule,
        },
        document: {
            getElementById: id => elements.get(id) || null,
            createElement: () => new Element(),
            addEventListener() {},
            documentElement: new Element(),
        },
    };
    context.window.history = {
        state,
        replaceState(nextState, title, href) {
            this.state = nextState;
            const next = new URL(href, context.window.location.href);
            Object.assign(context.window.location, { href: next.href, pathname: next.pathname, search: next.search });
        },
    };
    vm.createContext(context);
    vm.runInContext(source, context, { filename: "js/app.js" });
    await new Promise(setImmediate);
    assert.deepEqual(errors, [], "The actual app must initialize successfully");
    return { context, elements, pdfRequests };
}

function assertPeriod(page, year, month) {
    assert.equal(String(page.elements.get("yearSelect").value), String(year));
    assert.equal(String(page.elements.get("monthSelect").value), String(month - 1),
        "Choosing a location must preserve the displayed month");
}

async function main() {
    const home = await openPage("/");
    assertPeriod(home, 2026, 12);
    home.elements.get("nextMonth").trigger("click");
    assertPeriod(home, 2027, 1);
    const option = home.elements.get("locationOptions").children.find(item => item.textContent === "Chořelice");
    option.trigger("click");
    const street = await openPage(home.context.window.location.href);
    assertPeriod(street, 2027, 1);
    assert.equal(new URL(street.context.window.location.href).search, "", "The period must be removed from the visible URL");
    assertPeriod(await openPage(street.context.window.location.href, street.context.window.history.state), 2027, 1);
    assertPeriod(await openPage("/", home.context.window.history.state), 2027, 1);
    street.elements.get("pdfMonth").trigger("click");
    assert.equal(street.pdfRequests[0][1], 2027);
    assert.equal(street.pdfRequests[0][2], 0);
    street.elements.get("resetFilter").trigger("click");
    const reset = await openPage(street.context.window.location.href);
    assertPeriod(reset, 2027, 1);
    assertPeriod(await openPage("/ulice/chorelice/?year=2099&month=1"), 2026, 12);
    assertPeriod(await openPage("/ulice/chorelice/?year=2027&month=13"), 2026, 12);
    const otherParameters = await openPage("/?year=2027&month=1&location=Cho%C5%99elice#calendar", { otherState: "keep" });
    assertPeriod(otherParameters, 2027, 1);
    assert.equal(otherParameters.context.window.location.href, "http://localhost:8000/?location=Cho%C5%99elice#calendar");
    assert.equal(otherParameters.context.window.history.state.otherState, "keep");
    console.log("validated location navigation, clean URLs, reload/back restoration and PDF month selection");
}

main().catch(error => { console.error(error); process.exitCode = 1; });
