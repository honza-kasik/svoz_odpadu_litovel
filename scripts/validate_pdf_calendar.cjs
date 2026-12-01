#!/usr/bin/env node

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const { jsPDF } = require("../resources/vendor/jspdf-4.2.1.umd.min.js");
const schedule = require("../js/schedule_logic.js");

const root = path.resolve(__dirname, "..");
const months = ["Leden", "Únor", "Březen", "Duben", "Květen", "Červen", "Červenec", "Srpen", "Září", "Říjen", "Listopad", "Prosinec"];
const types = { generic: "Směsný odpad", plastics: "Plasty", paper: "Papír", bio: "Bio odpad" };

async function render(events) {
    const cells = new Map();
    let output;
    const context = {
        MONTHS: months,
        DAYS: ["Po", "Út", "St", "Čt", "Pá", "So", "Ne"],
        WASTE_TYPES: types,
        window: { jspdf: { jsPDF: function (options) {
            const pdf = new jsPDF(options);
            const rect = pdf.rect.bind(pdf);
            const text = pdf.text.bind(pdf);
            let fills = [];
            let cell;
            let month;
            pdf.rect = (x, y, width, height, style) => {
                if (style === "F") {
                    fills.push({ x, y, width, height, color: pdf.getFillColor() });
                } else {
                    cell = { x, y, width, height, fills };
                    fills = [];
                }
                return rect(x, y, width, height, style);
            };
            pdf.text = (value, ...args) => {
                if (months.includes(value)) month = months.indexOf(value) + 1;
                if (/^\d{1,2}$/.test(value) && cell) {
                    cells.set(`2027-${String(month).padStart(2, "0")}-${value.padStart(2, "0")}`, cell);
                }
                return text(value, ...args);
            };
            pdf.save = () => { output = Buffer.from(pdf.output("arraybuffer")); };
            return pdf;
        } } },
    };
    vm.createContext(context);
    for (const file of ["resources/Caladea-Regular-normal.js", "js/pdf_generator.js"]) {
        vm.runInContext(fs.readFileSync(path.join(root, file), "utf8"), context, { filename: file });
    }
    context.loadScriptOnce = async () => {};
    await context.generateWasteCalendarPDF(events, 2027, null, "Chořelice");
    assert.equal(output.subarray(0, 5).toString("ascii"), "%PDF-");
    return { cell: cells.get("2027-01-25"), output, context };
}

function assertAllCollections({ cell, context }, events) {
    assert.ok(cell, "January 25 must be present in the annual PDF");
    const palette = new jsPDF();
    const expected = events.map(event => {
        palette.setFillColor(context.getBackgroundColorForType(event.type));
        return palette.getFillColor();
    }).sort();
    assert.deepEqual(cell.fills.map(fill => fill.color).sort(), expected,
        "The annual PDF must show a color for every collection on January 25");
    let bottom = cell.y;
    for (const fill of cell.fills) {
        assert.ok(Math.abs(fill.x - cell.x) < 1e-8);
        assert.ok(Math.abs(fill.width - cell.width) < 1e-8);
        assert.ok(Math.abs(fill.y - bottom) < 1e-8, "Color bands must not overlap or leave gaps");
        assert.ok(fill.height > 0);
        bottom += fill.height;
    }
    if (events.length) assert.ok(Math.abs(bottom - cell.y - cell.height) < 1e-8);
}

async function main() {
    for (let count = 0; count <= 4; count++) {
        const events = Object.keys(types).slice(0, count).map(type => ({ date: "2027-01-25", type }));
        assertAllCollections(await render(events), events);
    }
    const events = schedule.parseScheduleCsv(fs.readFileSync(path.join(root, "waste_schedule.csv"), "utf8"), Object.keys(types))
        .filter(event => event.location === "Chořelice");
    const sameDay = events.filter(event => event.date === "2027-01-25");
    assert.equal(sameDay.length, 3, "The municipal Chořelice calendar contains three collections that day");
    const result = await render(events);
    assertAllCollections(result, sameDay);
    if (process.argv[2]) fs.writeFileSync(process.argv[2], result.output);
    console.log("validated annual PDF colors for 0–4 collections per day and the Chořelice CSV");
}

main().catch(error => { console.error(error); process.exitCode = 1; });
