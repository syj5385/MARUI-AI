"""Replay browser scroll events without a server or a model."""
from pathlib import Path
import subprocess


def test_reader_reverses_while_the_composer_is_folding():
    source = (Path(__file__).parents[1] / "app/chat_web/app.js").read_text()
    controller = source[source.index("const chatBar ="):source.index("function clearTranscript()")]
    setup = """
const assert = require("node:assert/strict");
const bar = new EventTarget(), history = new EventTarget();
const style = () => ({setProperty(key, value) {this[key] = value}});
bar.style = style();
bar.getBoundingClientRect = () => ({height: 72});
const getComputedStyle = () => ({paddingTop: "20px"});
const document = {querySelector: () => bar};
const ResizeObserver = class { observe() {} };
Object.assign(history, {style: style(), scrollHeight: 2000, clientHeight: 600,
  scrollTop: 0, closest: () => null, classList: {toggle() {}}});
const el = id => id === "history" ? history : {hidden: true};
const intentTimeline = {enabled: () => false}, selected = {};
let programmaticScroll = false, followLatest = true, scrollHistoryAfterExpandUntil = 0;
let collapsed = false;
const setPromptCollapsed = value => {collapsed = value};
const isPromptCollapsed = () => collapsed;
"""
    events = """
followHistoryGestures();
function check(top, height, expected) {
  history.clientHeight = height;
  history.scrollTop = top;
  history.dispatchEvent(new Event("scroll"));
  for (const element of [bar, history])
    assert.equal(element.style["--bar-shift"], expected + "px");
}
check(26, 600, 26);
check(900, 600, 52);
history.dispatchEvent(Object.assign(new Event("keydown"), {key: "PageUp"}));
assert.ok(collapsed);
check(888, 620, 40);
check(830, 650, 0);
programmaticScroll = true;
check(1350, 650, 0);
"""
    subprocess.run(["node", "-e", setup + controller + events], check=True)
