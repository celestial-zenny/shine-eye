# Reference screenshots

`shineeye scan` compares each page it visits against the screenshots in this
directory (`.png`, `.jpg`, `.jpeg`, `.webp`). Put screenshots of **genuine**
INEC pages here: the pages phishing kits copy, such as the home page, the CVR
portal, the PVC status checker and the IReV results viewer.

Capture them with the same browser settings the scanner uses (1280×800
viewport, full page):

```bash
shineeye references add https://inecnigeria.org/ --name inec_home
shineeye references add https://cvr.inecnigeria.org/ --name cvr_portal
shineeye references add https://www.inecelectionresults.ng/ --name irev
```

`references add` refuses any page that does not end on an official INEC
domain. A phishing page saved here would make its copies look "similar to
INEC" for the wrong reason. `--force` overrides the check.

Re-capture the references when INEC redesigns a page, because an outdated
reference makes clones of the new design score lower.
