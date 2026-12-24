import json
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from browser_engine import BrowserAdapter
from forms import (
    FormDiscoveryResult,
    discover_forms,
    load_saved_profile,
    map_prompt_to_fields,
    rank_and_identify_tab,
    run_smart_form_workflow,
)


def _start_form_server(root: Path) -> tuple[ThreadingHTTPServer, int]:
    handler = partial(SimpleHTTPRequestHandler, directory=str(root))
    srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    return srv, int(srv.server_address[1])


def _write_test_site(tmp_path: Path) -> Path:
    (tmp_path / "iframe_inner.html").write_text(
        """<!doctype html><html><body>
        <label for="dept">Department</label>
        <input id="dept" name="department" type="text" required />
        </body></html>""",
        encoding="utf-8",
    )

    (tmp_path / "landing.html").write_text(
        """<!doctype html><html><head><title>Dashboard Home</title></head>
        <body><h1>Welcome</h1><p>No form here.</p></body></html>""",
        encoding="utf-8",
    )

    (tmp_path / "complex_form.html").write_text(
        """<!doctype html><html><head><title>Employee Onboarding Form</title>
        <style>.error { color: red; font-size: 12px; }</style>
        </head><body>
        <h1>Onboarding Application</h1>
        <form id="mainForm" onsubmit="window.__submitted = true; return false;">
          <label for="fname">Full Name</label>
          <input id="fname" name="full_name" type="text" required />

          <label for="email">Email Address</label>
          <input id="email" name="email" type="email" required />
          <div id="emailErr" class="error" style="display:none;">Invalid email address</div>

          <label for="phone">Phone</label>
          <input id="phone" name="phone" type="tel" placeholder="555-0100" />

          <label for="sdate">Start Date</label>
          <input id="sdate" name="start_date" type="date" />

          <label for="country">Country</label>
          <select id="country" name="country">
            <option value="">--choose--</option>
            <option value="IN">India</option>
            <option value="US">United States</option>
          </select>

          <div id="planGroup">
            <span>Plan</span>
            <label><input type="radio" name="plan" value="free" /> Free</label>
            <label><input type="radio" name="plan" value="pro" /> Pro</label>
          </div>

          <label><input id="agree" type="checkbox" name="agree" /> Accept Terms</label>

          <label for="notes">Comments</label>
          <textarea id="notes" name="comments"></textarea>

          <label for="resume">Resume Upload</label>
          <input id="resume" name="resume" type="file" />

          <!-- Custom ARIA combobox -->
          <div id="roleWrap">
            <span id="roleLbl">Role</span>
            <div id="customRole" role="combobox" aria-labelledby="roleLbl" tabindex="0"
                 onclick="document.getElementById('roleMenu').style.display='block'">Select role</div>
            <div id="roleMenu" role="listbox" style="display:none;">
              <div role="option" onclick="var r=document.getElementById('customRole'); r.textContent='Engineer'; document.getElementById('roleMenu').style.display='none';">Engineer</div>
              <div role="option" onclick="var r=document.getElementById('customRole'); r.textContent='Designer'; document.getElementById('roleMenu').style.display='none';">Designer</div>
            </div>
          </div>

          <!-- Sensitive fields: MUST NOT fill without explicit confirmation -->
          <label for="pwd">Password</label>
          <input id="pwd" name="password" type="password" />
          <label for="otp">OTP Code</label>
          <input id="otp" name="otp_code" type="text" />

          <div id="shadowHost"></div>

          <iframe src="iframe_inner.html" width="300" height="80"></iframe>

          <button type="submit">Submit Application</button>
        </form>
        <script>
          window.__submitted = false;
          const host = document.getElementById('shadowHost');
          const sr = host.attachShadow({mode: 'open'});
          sr.innerHTML = `<label for="sc">Company</label><input id="sc" name="company" type="text" />`;
          document.getElementById('email').addEventListener('blur', (e) => {
            const bad = e.target.value && !e.target.value.includes('@');
            document.getElementById('emailErr').style.display = bad ? 'block' : 'none';
          });
        </script>
        </body></html>""",
        encoding="utf-8",
    )

    (tmp_path / "multistep.html").write_text(
        """<!doctype html><html><head><title>Two Step Form</title></head>
        <body>
        <form id="stepForm" onsubmit="window.__stepSubmitted = true; return false;">
          <div id="s1">
            <label for="u1">Full Name</label>
            <input id="u1" name="full_name" type="text" required />
            <button type="button" id="nextBtn" onclick="document.getElementById('s1').style.display='none'; document.getElementById('s2').style.display='block';">Next</button>
          </div>
          <div id="s2" style="display:none;">
            <label for="c1">Comments</label>
            <input id="c1" name="comments" type="text" />
            <button type="submit">Submit Step 2</button>
          </div>
        </form>
        </body></html>""",
        encoding="utf-8",
    )
    return tmp_path


@pytest.mark.asyncio
async def test_f1_f2_f3_f4_smart_form_discovery_mapping_fill_shadow_iframe_and_safety(tmp_path: Path):
    """End-to-end verification of F-1..F-4 across shadow DOM, iframe, custom dropdown, files, sensitive fields, and no auto-submit."""
    site_dir = _write_test_site(tmp_path)
    upload_doc = tmp_path / "sample_resume.txt"
    upload_doc.write_text("Kaushal Test Resume", encoding="utf-8")

    # Test opt-in profile rule (F-3): NEVER loaded implicitly
    priv_profile = tmp_path / "user_profile.json"
    priv_profile.write_text(json.dumps({"phone": "555-9999"}), encoding="utf-8")
    assert load_saved_profile(explicitly_requested=False, profile_path=priv_profile) == {}
    assert load_saved_profile(explicitly_requested=True, profile_path=priv_profile) == {"phone": "555-9999"}

    srv, port = _start_form_server(site_dir)
    adapter = BrowserAdapter(headless=True)
    try:
        # Open landing tab + form tab in another page so F-1 multi-tab ranking is tested
        await adapter.open(f"http://127.0.0.1:{port}/landing.html")
        form_page = await adapter._context.new_page()
        await form_page.goto(f"http://127.0.0.1:{port}/complex_form.html", wait_until="domcontentloaded")

        # Test F-1 cancellation leaves form untouched
        with pytest.raises(PermissionError):
            await run_smart_form_workflow(
                adapter=adapter,
                prompt_text="fill the onboarding form with email a@b.com",
                confirm_tab_fn=lambda _cands: False,
            )

        confirmed_tabs_seen = []
        sensitive_blocked = []

        def _confirm_tab(cands):
            confirmed_tabs_seen.extend(cands)
            form_cand = next(c for c in cands if "complex_form.html" in c.url)
            return form_cand.tab_index

        def _confirm_sensitive(row):
            sensitive_blocked.append(row.label)
            return False  # Deny password & OTP

        prompt = (
            f"Fill the form: Full Name: Ada Lovelace, email is ada@example.org, "
            f"Start Date: 2026-06-01, Country: United States, Plan: pro, "
            f"Accept Terms: true, Role: Engineer, Company: Analytical Engine Co, "
            f"Department: Research, Resume Upload: {upload_doc}, "
            f"Password: MySecret123, OTP Code: 123456"
        )
        # Note Comments and Phone are intentionally omitted to verify missing reporting (no fabrication)
        discovery, plan, report = await run_smart_form_workflow(
            adapter=adapter,
            prompt_text=prompt,
            confirm_tab_fn=_confirm_tab,
            confirm_sensitive_fn=_confirm_sensitive,
            confirm_submit_fn=lambda _rep: False,  # Hold at final review -> MUST NOT submit
            use_saved_profile=False,
        )

        # F-1 assertions
        assert len(confirmed_tabs_seen) == 2
        assert report.confirmed_tab is not None and "complex_form.html" in report.confirmed_tab.url

        # F-2 assertions ("I found N fields", shadow DOM + iframe + custom combobox + sensitive)
        assert discovery.message == f"I found {discovery.field_count} fields"
        assert discovery.field_count >= 12
        assert any(f.in_shadow_dom and "company" in f.label.lower() for f in discovery.fields)
        assert any(f.in_iframe and "department" in f.label.lower() for f in discovery.fields)
        assert any(f.sensitive and "password" in f.label.lower() for f in discovery.fields)
        assert any(f.sensitive and "otp" in f.label.lower() for f in discovery.fields)

        # F-3 assertions: omitted fields remain missing (never fabricated), confidence table built
        assert any("comments" in m.lower() for m in plan.missing_fields)
        assert "| Field | Value | Confidence | Status |" in plan.as_markdown_table()

        # F-4 assertions: read-back 100% on filled fields, sensitive blocked, NEVER auto-submitted
        assert report.filled_count >= 8
        assert report.verified_count == report.filled_count
        assert report.fill_accuracy == 1.0
        assert set(sensitive_blocked) >= {"Password", "OTP Code"}
        pwd_out = next(o for o in report.outcomes if "password" in o.label.lower())
        assert pwd_out.skipped_reason == "sensitive_field_requires_explicit_confirmation"
        assert report.submitted is False
        assert report.awaiting_submit_confirmation is True
        assert await form_page.evaluate("() => window.__submitted") is False
    finally:
        await adapter.close()
        srv.shutdown()


@pytest.mark.asyncio
async def test_f4_validation_errors_multistep_and_explicit_submit_gate(tmp_path: Path):
    """Tests single-tab still confirms (F-1), validation error detection, multi-step flow, and explicit final submit."""
    site_dir = _write_test_site(tmp_path)
    srv, port = _start_form_server(site_dir)
    adapter = BrowserAdapter(headless=True)
    try:
        # 1. Validation error surfaced on invalid email
        await adapter.open(f"http://127.0.0.1:{port}/complex_form.html")
        tab_prompt_count = 0

        def _confirm_single_tab(cands):
            nonlocal tab_prompt_count
            tab_prompt_count += 1
            assert len(cands) == 1
            return True

        _disc, _plan, rep_err = await run_smart_form_workflow(
            adapter=adapter,
            prompt_text="Email Address: not-an-email",
            confirm_tab_fn=_confirm_single_tab,
            confirm_submit_fn=lambda _rep: False,
        )
        assert tab_prompt_count == 1  # Even single-tab requires confirmation (F-1)
        assert any("email" in err.lower() for err in rep_err.validation_errors)
        assert rep_err.submitted is False

        # 2. Multi-step form + explicit final submit confirmation
        await adapter.open(f"http://127.0.0.1:{port}/multistep.html")
        _d1, _p1, r1 = await run_smart_form_workflow(
            adapter=adapter,
            prompt_text="Full Name: Grace Hopper",
            confirm_tab_fn=lambda _c: True,
            confirm_submit_fn=lambda _rep: False,
        )
        assert r1.verified_count == 1 and r1.submitted is False

        await adapter.page.click("#nextBtn")
        _d2, _p2, r2 = await run_smart_form_workflow(
            adapter=adapter,
            prompt_text="Comments: Compiler pioneer",
            confirm_tab_fn=lambda _c: True,
            confirm_submit_fn=lambda rep: rep.verified_count >= 1,
        )
        assert r2.submitted is True
        assert await adapter.page.evaluate("() => window.__stepSubmitted") is True
    finally:
        await adapter.close()
        srv.shutdown()
