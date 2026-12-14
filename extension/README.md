# ShineEye browser extension

Warns you **before** a fake INEC website opens. Chrome, Edge, Brave and other Chromium browsers
(Manifest V3).

| What you open | What happens |
| --- | --- |
| An official INEC site (inecnigeria.org, cvr.inecnigeria.org, inecelectionresults.ng, inec.gov.ng) | Green ✓ on the ShineEye icon |
| An address that scores 60+ (e.g. `inec-pvc-verify.xyz`) | A warning page appears instead of the site, with the reasons in plain words, a button to the real INEC site, and "Open it anyway" behind "I understand the risk" |
| An address that scores 40–59 | Amber "!" on the icon; click it for the reasons |
| Anything else | Nothing. The popup says the address doesn't look like INEC, which is not the same as "safe" |

## How it decides

It runs exactly the same domain score as the ShineEye hunter and WhatsApp bot (brand name and
lookalikes, election words, cheap endings and free hosts, letters away from the real addresses,
a real address pasted into another one). `scorer.js` is a line-by-line port of
`shineeye_hunter/scorer.py`, and its word lists come from `rules.js`, generated from the Python file
(`python extension/build_rules.py`). `tests/test_extension.py` checks that both give identical scores
and reasons on the 319 evaluation domains plus 1,500 generated near-misses.

It only looks at the **address**. It never reads the page, so a fake with an innocent-looking address
(no "inec", no election words) gets through; the hunter's page scan is what catches those.

## Privacy

- Everything runs on your device. The extension makes no network requests at all (its content
  security policy blocks them), has no analytics and no remote code.
- It keeps no history. The only thing stored is the list of sites you chose to "Open anyway", and only
  until the browser closes (`storage.session`).
- Permissions: `webNavigation` (to see the address before a page loads), `storage` (that session list)
  and `activeTab` (so the popup can read the current tab's address when you click it). No host
  permissions and no content scripts: it cannot read or change any page.

## Install (developer mode)

1. Open `chrome://extensions` (or `edge://extensions`) and turn on **Developer mode**.
2. Click **Load unpacked** and pick this `extension` folder.
3. Visit `https://inec-pvc-verify.xyz/` to see the warning (the site doesn't exist; the warning appears
   before the browser even looks it up).

It is not in the Chrome Web Store yet.

## Tests

```bash
node --test extension/test
```
```bash
pytest -q tests/test_extension.py
```
