from html.parser import HTMLParser
import json
from pathlib import Path
import shutil
import subprocess

import pytest


ROOT = Path(__file__).resolve().parents[3]
HTML = ROOT / "src" / "views" / "web" / "index.html"
JAVASCRIPT = ROOT / "src" / "views" / "web" / "app.0436ef08.js"
SCORE_STYLESHEET = ROOT / "src" / "views" / "web" / "scores.0436ef08.css"


class PortalParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = set()
        self.inline_handlers = []
        self.labels = set()
        self.inputs = set()

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if values.get("id"):
            self.ids.add(values["id"])
        self.inline_handlers.extend(name for name, _ in attrs if name.startswith("on") or name == "style")
        if tag == "label" and values.get("for"):
            self.labels.add(values["for"])
        if tag == "input" and values.get("id"):
            self.inputs.add(values["id"])


def test_html_has_complete_accessible_states_without_inline_code_or_remote_assets():
    source = HTML.read_text(encoding="utf-8")
    parser = PortalParser()
    parser.feed(source)

    required = {"loginPanel", "workspace", "dropzone", "previewPanel", "progressBar",
                "resultsPanel", "binaryHeatmap", "branchHeatmap", "pdfLink", "liveMessage"}
    assert required <= parser.ids
    assert parser.inputs <= parser.labels | {"fileInput"}
    assert not parser.inline_handlers
    assert "https://" not in source and "http://" not in source
    assert 'aria-live="polite"' in source and 'prefers-reduced-motion' not in source
    assert "/demo/assets/ifes-horizontal-cor.png" in source
    assert "/demo/assets/image-placeholder.svg" in source
    assert "Vitrella" not in source
    assert "Demonstração de pesquisa; não é diagnóstico" not in source


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js não está disponível")
def test_javascript_pure_contracts_and_syntax_without_browser_or_network():
    script = """
const assert = require('assert');
const portal = require(process.argv[1]);
assert.strictEqual(portal.delayForAttempt(1), 1000);
assert.strictEqual(portal.delayForAttempt(8), 5000);
assert.strictEqual(portal.isTerminal('finish'), true);
assert.strictEqual(portal.isTerminal('err_model'), true);
assert.strictEqual(portal.isTerminal('running_inference'), false);
assert.strictEqual(portal.formatBytes(1024), '1 KiB');
assert.strictEqual(portal.validateFile({type:'image/png',size:20*1024*1024}).size,20*1024*1024);
assert.throws(() => portal.validateFile({type:'image/gif',size:10}));
assert.throws(() => portal.validateFile({type:'image/jpeg',size:20*1024*1024+1}));
assert.deepStrictEqual(portal.splitReportParagraphs('primeiro\\n\\nsegundo'), ['primeiro','segundo']);
assert.strictEqual(portal.classificationTitle({classification_label:'Carcinoma papilar',final_class:'PC'}),'Carcinoma papilar (PC)');
console.log(JSON.stringify({ok:true}));
"""
    result = subprocess.run(
        [shutil.which("node"), "-e", script, str(JAVASCRIPT)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
        timeout=15,
    )
    assert json.loads(result.stdout) == {"ok": True}


def test_bootstrap_and_login_do_not_misreport_an_initial_401_as_session_expiry():
    source = JAVASCRIPT.read_text(encoding="utf-8")

    assert 'request("/api/portal/session", {}, false)' in source
    assert 'body:JSON.stringify({login:el("login").value.trim(), password:el("password").value})}, false)' in source
    assert 'handleExpiredSession ? "session_expired" : "unauthorized"' in source


def test_mobile_grid_can_shrink_and_login_clears_previous_result_data():
    javascript = JAVASCRIPT.read_text(encoding="utf-8")
    stylesheet = SCORE_STYLESHEET.read_text(encoding="utf-8")

    assert ".workspace-grid>*{min-width:0}" in stylesheet
    assert ".preview .button{grid-column:1/-1;width:100%}" in stylesheet
    assert "clearResult();" in javascript
    assert "discardSessionArtifacts();" in javascript
    assert "sessionStorage.removeItem(REPORT_KEY)" in javascript
    assert 'form.append("llm_version", "v3")' in javascript
    assert 'paragraph.textContent = text' in javascript
    assert 'paragraph.className = "report-review-note"' in javascript
    assert 'el("resultsPanel").hidden=true' in javascript
    assert '["sourceResultImage","binaryHeatmap","branchHeatmap"]' in javascript
    overrides = (ROOT / "src" / "views" / "web" / "portal-overrides.0436ef08.css").read_text(encoding="utf-8")
    assert "[hidden]" in overrides and "display: none !important" in overrides
    assert 'document.body.dataset.authenticated = "true"' in javascript
    assert 'el("previewImage").src = PLACEHOLDER_IMAGE' in javascript
    assert "grid-template-columns: repeat(3, minmax(220px, 1fr))" in overrides
    assert ".report-body .report-review-note" in overrides
    assert "font-style: italic" in overrides
    assert "font-weight: 700" in overrides
