import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { runInNewContext } from "node:vm";

// Exercise the page's own CSV parser, mapping and save handlers with synthetic data.
const html = readFileSync(new URL("./universal_csv_mapper.html", import.meta.url), "utf8");
const script = html.match(/<script>([\s\S]*?)<\/script>/)[1];

async function harvest(csv) {
  const controls = new Map();
  function getElementById(id) {
    if (!controls.has(id)) {
      controls.set(id, {
        value: "",
        addEventListener(event, handler) { this[event] = handler; },
      });
    }
    return controls.get(id);
  }

  let sequence = 0;
  const storage = new Map();
  runInNewContext(script, {
    document: { getElementById },
    crypto: { randomUUID: () => "synthetic-" + ++sequence },
    confirm: () => true,
    localStorage: {
      getItem: key => storage.get(key),
      setItem: (key, value) => storage.set(key, value),
    },
  });
  getElementById("target").value = "harvest";
  getElementById("target").change();
  const file = getElementById("file");
  file.files = [{ text: async () => csv }];
  await file.change();
  getElementById("transform").click();
  return {
    control: getElementById,
    save() {
      const button = getElementById("local");
      assert.equal(button.disabled, false);
      button.click();
      return JSON.parse(storage.get("cropcircuit_harvest_log_v1"));
    },
  };
}

test("a missing unit column requires an explicit fixed unit", async () => {
  const page = await harvest("date,item,quantity\n2026-06-01,peas,3");
  assert.match(page.control("status").innerHTML, /1 row warning/);
  for (const id of ["csv", "json", "local"]) assert.equal(page.control(id).disabled, true);
  page.control("fixed-unit").value = "kg";
  page.control("transform").click();
  const [row] = page.save();
  assert.equal(row.unit, "kg");
  assert.equal(row.quantity, 3);
});

const header = "date,item,quantity,unit\n";

test("mixed units stay separate and a unit in the quantity field is invalid", async () => {
  const page = await harvest(header + [
    '2026-06-01,"peas, snap",2.5,kg',
    "2026-06-01,beans,2.5,lb",
    "2026-06-01,beans,3 kg,kg",
  ].join("\r\n"));
  assert.match(page.control("status").innerHTML, /1 row warning/);
  assert.deepEqual(page.save().map(r => [r.item, r.quantity, r.unit]), [
    ["peas, snap", 2.5, "kg"],
    ["beans", 2.5, "lb"],
  ]);
});

test("ambiguous slash dates use the host parser, ISO dates stay literal", async () => {
  // Characterize the fallback without assuming the operator's intended date order.
  const ambiguous = "03/04/2026";
  const page = await harvest(header + [
    ambiguous + ",peas,1,kg",
    "2026-04-03,peas,2,kg",
    "unknown,peas,3,kg",
  ].join("\n"));
  assert.match(page.control("status").innerHTML, /1 row warning/);
  assert.deepEqual(page.save().map(r => r.date), [
    new Date(ambiguous).toISOString().slice(0, 10),
    "2026-04-03",
  ]);
});

test("identical source rows get distinct IDs, saving the same batch twice is idempotent", async () => {
  const row = "2026-06-01,peas,3,kg\n";
  const page = await harvest(header + row + row);
  const first = page.save();
  assert.equal(first.length, 2);
  assert.notEqual(first[0].id, first[1].id);
  assert.deepEqual(page.save(), first);
});
