import shutil
import subprocess
from pathlib import Path

import pytest


def test_pagination_ranges_and_navigation():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js is not installed")
    script = r'''
const fs = require("fs"), vm = require("vm"), assert = require("assert");
function element() { return { children: [], listeners: {}, append(...items) { this.children.push(...items); }, addEventListener(name, cb) { this.listeners[name] = cb; }, after(item) { this.next = item; } }; }
const document = {createElement: element, addEventListener() {}};
const context = {document, window: {}, localStorage: {getItem() { return null; }}, sessionStorage: {}, URLSearchParams, Event: function(){}};
vm.runInNewContext(fs.readFileSync("frontend/js/common.js", "utf8"), context);
const anchor = element(), items = Array.from({length: 84}, (_, i) => i + 1);
let pager; pager = context.window.BookRent.createPager(anchor, () => pager.slice(items));
assert.deepStrictEqual(Array.from(pager.slice(items)), items.slice(0, 30));
let controls = anchor.next.children;
assert.strictEqual(controls[0].textContent, "Showing 1–30 of 84");
controls[3].listeners.click();
assert.deepStrictEqual(Array.from(pager.slice(items)), items.slice(30, 60));
assert.strictEqual(controls[0].textContent, "Showing 31–60 of 84");
pager.showIndex(39); assert.deepStrictEqual(Array.from(pager.slice(items)), items.slice(30, 60));
assert.strictEqual(controls[2].textContent, "Page 2 of 3");
pager.reset(); assert.deepStrictEqual(Array.from(pager.slice(items.filter(x => x > 50))), items.slice(50, 80));
assert.strictEqual(controls[0].textContent, "Showing 1–30 of 34");
'''
    subprocess.run([node, "-e", script], check=True, cwd=Path(__file__).resolve().parents[1])


def test_catalog_action_selection():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js is not installed")
    script = r'''
const fs=require("fs"),vm=require("vm"),assert=require("assert");
const ctx={document:{addEventListener(){}},window:{},localStorage:{getItem(){return null;}},sessionStorage:{}};
vm.runInNewContext(fs.readFileSync("frontend/js/common.js","utf8"),ctx);
const actions=ctx.window.BookRent.bookActions;
assert.deepStrictEqual(Array.from(actions(1,false)),["rent"]);
assert.deepStrictEqual(Array.from(actions(0,false)),["reserve"]);
assert.deepStrictEqual(Array.from(actions(0,true)),["rent"]);
assert.deepStrictEqual(Array.from(actions(0,null)),["rent","reserve"]);
'''
    subprocess.run([node, "-e", script], check=True, cwd=Path(__file__).resolve().parents[1])
