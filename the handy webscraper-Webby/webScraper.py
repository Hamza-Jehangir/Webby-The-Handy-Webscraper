# This really only required a single Python file.
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager
from datetime import datetime
from urllib.parse import urlparse
import csv
import json
import re
import time


# Generic keyword hints — maps what users type to likely field semantics (not site-specific).
COLUMN_KEYWORDS = {
    "headline": ("headline", "head", "title", "news", "story", "subject", "name", "heading"),
    "author": ("author", "writer", "user", "by", "posted", "submitter", "creator"),
    "comments": ("comment", "comments", "discussion", "replies", "reply"),
    "score": ("score", "points", "votes", "rating", "rank"),
    "link": ("link", "url", "href", "website", "source"),
    "date": ("date", "time", "ago", "posted", "when", "age", "timestamp"),
    "price": ("price", "cost", "amount"),
    "tags": ("tag", "tags", "label", "category", "categories"),
    "text": ("text", "body", "content", "description", "summary", "quote"),
}


# STEP UNO: Get user to provide URL needed for scraping.
def URL_fromUser():
    print("'Welcome, my name is Webby :>'\n")
    print("'I am your friendly everyday data scraper, I can gather data from any website you desire...'\n")
    URL = input("Enter the URL you want me to scrape = ").strip()

    domain = urlparse(URL).netloc
    dataSetName = input(f"Enter the name of the dataset for {domain} = ").strip()
    if not dataSetName:
        dataSetName = domain

    pages = input("Enter the number of pages to scrape (default is 1) = ").strip()
    if not pages:
        pages = 1
    else:
        pages = int(pages)

    maxPagez = pages
    return URL, dataSetName, maxPagez


# Auto-detect repeating list/card structure and fields inside each item.
DETECT_SCRIPT = """
const MIN_ITEMS = 3;
const MAX_SCAN = 3500;

function cleanClasses(el) {
    return Array.from(el.classList || []).filter(c => c && !/^\\d/.test(c));
}

function genericSelector(el) {
    const tag = el.tagName.toLowerCase();
    const cls = cleanClasses(el);
    if (!cls.length) return tag;
    const main = cls.find(c => /athing|item|product|quote|card|post|entry|story|listing|result|article/i.test(c));
    const pick = main ? [main] : [cls[0]];
    return tag + '.' + pick.map(c => CSS.escape(c)).join('.');
}

function isChrome(el) {
    return !!el.closest('nav, header, footer, .pagetop, [role="navigation"], .navbar, .site-header');
}

function textLen(el) {
    return (el.innerText || '').trim().length;
}

function semanticHint(el) {
    const t = (el.innerText || '').toLowerCase();
    const href = (el.href || '').toLowerCase();
    const cls = Array.from(el.classList || []).join(' ').toLowerCase();
    if (/\\d+\\s*comments?/.test(t)) return 'comments';
    if (/points?|score|votes?/i.test(t) || /score|points|voting/.test(cls)) return 'score';
    if (/user|author|profile|byline/.test(href + cls)) return 'author';
    if (el.closest('.titleline, .title, .headline') || /title|headline|story/.test(cls)) return 'headline';
    if (el.tagName === 'A' && el.href && textLen(el) > 10) return 'headline';
    if (/price|cost/.test(t + cls)) return 'price';
    if (/tag|label|category/.test(cls)) return 'tags';
    if (/date|time|ago|age/.test(cls + t)) return 'date';
    return null;
}

function relSelector(container, el) {
    const parts = [];
    let node = el;
    while (node && node !== container && node.nodeType === 1) {
        const tag = node.tagName.toLowerCase();
        const cls = cleanClasses(node).map(c => CSS.escape(c));
        let part = cls.length ? tag + '.' + cls.join('.') : tag;
        const parent = node.parentElement;
        if (parent && parent !== container) {
            const same = Array.from(parent.children).filter(
                ch => ch.tagName === node.tagName &&
                cleanClasses(ch).join(' ') === cleanClasses(node).join(' ')
            );
            if (same.length > 1) {
                part += ':nth-of-type(' + (same.indexOf(node) + 1) + ')';
            }
        }
        parts.unshift(part);
        node = node.parentElement;
    }
    return parts.join(' > ');
}

function fieldName(el, used, hint) {
    let base = hint || semanticHint(el);
    if (!base) {
        const tag = el.tagName.toLowerCase();
        if (tag === 'a') base = 'link';
        else if (tag === 'img') base = 'image';
        else if (['h1','h2','h3','h4','h5','h6'].includes(tag)) base = tag;
        else if (el.classList.length) base = Array.from(el.classList)[0].replace(/[^a-z0-9_-]/gi, '_');
        else base = tag;
    }
    let name = base.toLowerCase().replace(/[^a-z0-9_]/g, '_') || 'field';
    let n = 1;
    let candidate = name;
    while (used.has(candidate)) {
        n += 1;
        candidate = name + '_' + n;
    }
    used.add(candidate);
    return candidate;
}

function containerScore(el, groupLen, tlen) {
    let score = groupLen * 12 + Math.min(tlen, 200);
    const cls = cleanClasses(el).join(' ').toLowerCase();
    const tag = el.tagName;

    if (isChrome(el)) score *= 0.05;
    if (tag === 'TR' && !cls) score *= 0.15;
    if (/item|entry|card|post|story|athing|product|quote|listing|result|article|row/i.test(cls)) score *= 2.8;
    if (el.querySelector('a[href], .titleline, .title, h2 a, h3 a, h4 a')) score += 45;
    if (tag === 'TD' && groupLen > 10) score *= 0.3;

    return score;
}

function extractFields(container, limit) {
    const used = new Set();
    const fields = [];
    const seenSelectors = new Set();

    const leaves = Array.from(container.querySelectorAll('*')).filter(el => {
        if (['SCRIPT','STYLE','NOSCRIPT'].includes(el.tagName)) return false;
        const t = textLen(el);
        const hasAttr = (el.tagName === 'A' && el.href) || (el.tagName === 'IMG' && el.src);
        if (!t && !hasAttr) return false;
        for (const ch of el.children) {
            if (textLen(ch) > 8 || (ch.tagName === 'A' && ch.href) || (ch.tagName === 'IMG' && ch.src)) return false;
        }
        return true;
    });

    leaves.sort((a, b) => {
        const ha = semanticHint(a) ? 1 : 0;
        const hb = semanticHint(b) ? 1 : 0;
        if (hb !== ha) return hb - ha;
        return textLen(b) - textLen(a);
    });

    for (const el of leaves) {
        if (fields.length >= limit) break;
        const hint = semanticHint(el);
        if (hint === 'comments' && !/\\d+\\s*comments?/i.test(el.innerText || '')) continue;
        let selector = relSelector(container, el);
        if (!selector) continue;

        let multiple = false;
        const parent = el.parentElement;
        if (parent && parent !== container) {
            const siblings = Array.from(parent.children).filter(
                ch => ch.tagName === el.tagName &&
                cleanClasses(ch).join(' ') === cleanClasses(el).join(' ')
            );
            if (siblings.length > 1) {
                multiple = true;
                selector = relSelector(container, parent) + ' > ' + genericSelector(el);
            }
        }

        if (seenSelectors.has(selector)) continue;
        seenSelectors.add(selector);

        let attribute = null;
        if (el.tagName === 'A' && el.href) {
            attribute = (hint === 'headline' && textLen(el) > 12) || hint === 'author' || hint === 'comments' ? null : 'href';
        } else if (el.tagName === 'IMG' && el.src) {
            attribute = 'src';
        }

        const name = fieldName(el, used, hint);
        fields.push({ name, selector, attribute, multiple, hint });
    }

    if (!fields.length) {
        fields.push({ name: 'text', selector: ':scope', attribute: null, multiple: false, hint: 'text' });
    }
    return fields;
}

const candidates = [];
const all = Array.from(document.body.querySelectorAll('*')).slice(0, MAX_SCAN);

for (const el of all) {
    if (['SCRIPT','STYLE','NOSCRIPT','SVG','PATH','META','LINK','HEAD','HTML','BODY'].includes(el.tagName)) continue;
    if (isChrome(el)) continue;
    const tlen = textLen(el);
    if (tlen < 8) continue;
    const kids = Array.from(el.children).filter(c => !['SCRIPT','STYLE','NOSCRIPT'].includes(c.tagName));
    if (kids.length < 1 || kids.length > 40) continue;

    const sig = el.tagName + '|' + Array.from(el.classList).sort().join('.');
    candidates.push({ el, sig, tlen });
}

const bySig = {};
for (const c of candidates) {
    if (!bySig[c.sig]) bySig[c.sig] = [];
    bySig[c.sig].push(c);
}

let best = null;
for (const sig of Object.keys(bySig)) {
    const group = bySig[sig];
    if (group.length < MIN_ITEMS) continue;
    const score = containerScore(group[0].el, group.length, group[0].tlen);
    if (!best || score > best.score) {
        best = { el: group[0].el, count: group.length, score };
    }
}

if (!best) return null;

const container = best.el;
const containerSelector = genericSelector(container);
const fields = extractFields(container, 6);

let paired = null;
const items = Array.from(document.querySelectorAll(containerSelector)).filter(el => !isChrome(el));
if (items.length >= MIN_ITEMS) {
    const withMeta = items.filter(el => {
        const n = el.nextElementSibling;
        return n && (n.querySelector('.subline, .subtext, .meta, .metadata') || textLen(n) > 15);
    });
    if (withMeta.length >= items.length * 0.35) {
        const sampleNext = withMeta[0].nextElementSibling;
        if (sampleNext) {
            paired = { mode: 'next_sibling', fields: extractFields(sampleNext, 6) };
        }
    }
}

return {
    container: containerSelector,
    itemCount: items.length || best.count,
    fields: fields,
    paired: paired
};
"""


def fields_from_detection(result):
    """Turn JS detection payload into Python field config (primary + paired rows)."""
    fields = {}
    for f in result.get("fields", []):
        fields[f["name"]] = {
            "selector": f["selector"],
            "attribute": f["attribute"],
            "multiple": f.get("multiple", False),
            "scope": "primary",
            "hint": f.get("hint"),
        }
    paired = result.get("paired")
    if paired and paired.get("fields"):
        for f in paired["fields"]:
            key = f["name"]
            if key in fields:
                key = f"{key}_meta"
            fields[key] = {
                "selector": f["selector"],
                "attribute": f["attribute"],
                "multiple": f.get("multiple", False),
                "scope": "paired",
                "hint": f.get("hint"),
            }
    return fields


def normalize_column_name(name):
    name = re.sub(r"[^a-z0-9_]+", "_", name.lower().strip())
    return name.strip("_") or "column"


def tokens_from_name(name):
    return set(re.findall(r"[a-z0-9]+", name.lower()))


def score_field_match(user_column, detected_name, info, preview):
    """Score how well a user-named column matches a detected field."""
    user_tokens = tokens_from_name(user_column)
    det_tokens = tokens_from_name(detected_name)
    score = len(user_tokens & det_tokens) * 6

    hint = info.get("hint") or ""
    if hint:
        det_tokens.add(hint)
        score += len(user_tokens & {hint}) * 10

    preview_l = (preview or "").lower()
    for _key, keywords in COLUMN_KEYWORDS.items():
        if user_tokens & set(keywords):
            if det_tokens & set(keywords):
                score += 14
            if hint in keywords:
                score += 18
            if preview_l and any(k in preview_l for k in keywords):
                score += 4

    if info.get("attribute") == "href" and user_tokens & {"link", "url", "href"}:
        score += 8
    if user_tokens & set(COLUMN_KEYWORDS["headline"]):
        if info.get("hint") == "headline" and info.get("scope") == "primary":
            score += 22
        if info.get("attribute") == "href":
            score -= 18
    if user_tokens & set(COLUMN_KEYWORDS["comments"]):
        if info.get("hint") == "comments":
            score += 25
        if preview_l and re.search(r"\d+\s*comments?", preview_l):
            score += 30
    if user_tokens & set(COLUMN_KEYWORDS["author"]):
        if info.get("hint") == "author":
            score += 25
        if preview_l and preview_l.startswith("http"):
            score -= 12

    return score


def collect_previews(driver, container_selector, fields):
    previews = {}
    try:
        containers = driver.find_elements(By.CSS_SELECTOR, container_selector)
        if not containers:
            return previews
        first = containers[0]
        for name, info in fields.items():
            val = extractFieldValue(first, info)
            previews[name] = val if val else "N/A"
    except Exception:
        pass
    return previews


def pick_field_interactive(field_list, previews):
    """Fallback picker when fuzzy match is weak."""
    print("\nPick which detected field to use:")
    for i, (name, info) in enumerate(field_list, 1):
        attr = info.get("attribute") or "text"
        scope = info.get("scope", "primary")
        line = f"  {i}. {name} [{scope}] ({attr})"
        if name in previews and previews[name] != "N/A":
            sample = str(previews[name])[:65].replace("\n", " ")
            line += f' — "{sample}"'
        print(line)

    while True:
        raw = input("Enter number = ").strip()
        if raw.isdigit():
            idx = int(raw) - 1
            if 0 <= idx < len(field_list):
                return field_list[idx]
        print("Invalid choice, try again.\n")


def find_best_field_match(user_column, field_list, previews):
    best = None
    best_score = 0
    for name, info in field_list:
        s = score_field_match(user_column, name, info, previews.get(name))
        if s > best_score:
            best_score = s
            best = (name, info)
    if best_score >= 10:
        return best, best_score
    return None, best_score


def buildDatasetColumns(fields, driver, container_selector):
    """
    Interactive column builder: user names columns (e.g. news_headline, author_name).
    Webby fuzzy-matches each name to detected page fields and asks to add more.
    """
    previews = collect_previews(driver, container_selector, fields)
    field_list = list(fields.items())
    used_detected = set()
    selected = {}

    print("\n--- Build your dataset columns ---")
    print("Type the column names YOU want (e.g. news_headline, author_name, no_of_comments).")
    print("Webby will match each name to the best field on the page.")
    print("Type 'done' when finished, or 'list' to see detected fields again.\n")

    if field_list:
        print("Detected on this page:")
        for i, (name, info) in enumerate(field_list, 1):
            hint = f" [{info.get('hint')}]" if info.get("hint") else ""
            prev = previews.get(name, "")
            sample = f' — "{str(prev)[:55]}"' if prev and prev != "N/A" else ""
            print(f"  {i}. {name}{hint}{sample}")
        print()

    while True:
        user_col = input("Column name (or 'done') = ").strip()
        if not user_col:
            continue

        if user_col.lower() in ("done", "finish", "stop", "end"):
            if selected:
                break
            print("Add at least one column first.\n")
            continue

        if user_col.lower() == "list":
            for i, (name, info) in enumerate(field_list, 1):
                if name in used_detected:
                    continue
                prev = previews.get(name, "N/A")
                print(f"  {i}. {name} — {str(prev)[:60]}")
            print()
            continue

        col_key = normalize_column_name(user_col)
        if col_key in selected:
            print(f"'{col_key}' is already in your dataset.\n")
            continue

        available = [(n, i) for n, i in field_list if n not in used_detected]
        if not available:
            print("No more detected fields left to map.\n")
            break

        match, match_score = find_best_field_match(user_col, available, previews)

        if match:
            det_name, det_info = match
            preview = previews.get(det_name, "N/A")
            print(f"\n  Best match: '{det_name}' (score {match_score})")
            print(f'  Preview: "{str(preview)[:75]}"')
            confirm = input("  Use this field? (Y/n/pick) = ").strip().lower()
            if confirm in ("n", "no", "pick", "p"):
                det_name, det_info = pick_field_interactive(available, previews)
        else:
            print(f"\n  Could not auto-match '{user_col}'. Please pick manually:")
            det_name, det_info = pick_field_interactive(available, previews)

        selected[col_key] = det_info
        used_detected.add(det_name)
        print(f"  Added column '{col_key}' ✓\n")

        more = input("Add another column? (Y/n) = ").strip().lower()
        if more in ("n", "no"):
            break
        print()

    print(f"Dataset columns: {', '.join(selected.keys())}\n")
    return selected


def autoDetectSelectors(driver):
    """Analyze the live page DOM and guess container + field selectors."""
    print("\nAnalyzing the page to find repeating items automatically...")
    result = driver.execute_script(DETECT_SCRIPT)

    if not result or not result.get("container"):
        print("Could not auto-detect a list of items on this page.")
        return None, None

    container = result["container"]
    fields = fields_from_detection(result)

    print(f"\nAuto-detected ~{result.get('itemCount', '?')} similar items.")
    print(f"Container: {container}")
    if result.get("paired"):
        print("(Also found a metadata row under each item — author, score, comments, etc.)")
    print("\nDetected fields:")
    for name, info in fields.items():
        attr = info["attribute"] or "text"
        scope = info.get("scope", "primary")
        print(f"  - {name} [{scope}]: {info['selector']} ({attr})")

    confirm = input("\nUse this layout? (Y/n, or 'manual' for custom selectors): ").strip().lower()
    if confirm in ("n", "no", "manual", "m"):
        return definingFields(driver)

    fields = buildDatasetColumns(fields, driver, container)
    return container, fields


def get_scope_element(container_el, info):
    if info.get("scope") == "paired":
        try:
            return container_el.find_element(By.XPATH, "following-sibling::*[1]")
        except Exception:
            return None
    return container_el


def extractFieldValue(container_el, info):
    """Pull one field's value from a single repeating item element."""
    root = get_scope_element(container_el, info)
    if root is None:
        return None

    elements = root.find_elements(By.CSS_SELECTOR, info["selector"])
    if not elements:
        return None

    hint = info.get("hint")

    if hint == "comments":
        for element in elements:
            text = element.text.strip()
            if re.search(r"\d+\s*comments?", text, re.I):
                m = re.search(r"(\d+)", text)
                return m.group(1) if m else text
        return None

    if hint == "author":
        for element in elements:
            text = element.text.strip()
            if text and len(text) < 80:
                return text
        return None

    if len(elements) > 1 or info.get("multiple"):
        if info["attribute"]:
            parts = [e.get_attribute(info["attribute"]) for e in elements]
        else:
            parts = [e.text.strip() for e in elements if e.text.strip()]
        val = " | ".join(p for p in parts if p)
    else:
        element = elements[0]
        val = element.get_attribute(info["attribute"]) if info["attribute"] else element.text

    if hint == "headline" and val and str(val).startswith("http"):
        for element in elements:
            text = element.text.strip()
            if text and len(text) > 15:
                return text

    return val if val else None


def is_meaningful_record(record):
    vals = [str(v) for v in record.values() if v and v != "N/A"]
    if not vals:
        return False
    if len(set(vals)) == 1 and vals[0].startswith("http"):
        return False
    return True


def definingFields(driver=None):
    print("\nHOW TO FIND SELECTORS ==>")
    print("Right-click any element on the page → Inspect")
    print("Right-click the highlighted HTML → Copy → Copy selector\n")

    container = input("Container selector (the repeating card/row):\n> ").strip()
    print()
    fields = {}

    print("Now define your fields. Type 'done' when finished.\n")
    while True:
        field = input("Field name =  ").lower().strip()

        if field in ['stop', 'done', 'exit', 'enough', 'halt', 'finish', 'end']:
            if not fields:
                print("WARNING: Add at least one field!\n")
                continue
            break

        if field:
            selector = input(f"CSS selector for '{field}':\n ").strip()
            attr = input(f"Attribute (Enter for text) or e.g. 'href', 'src', 'title' =\n-> ").strip()
            fields[field] = {
                "selector": selector,
                "attribute": attr if attr else None,
                "multiple": False,
                "scope": "primary",
            }
            print(f"{field.upper()} was added to dataset-to-be-created!\n")

    if driver and container:
        fields = buildDatasetColumns(fields, driver, container)
    return container, fields


# STEP TRES: Handle multiple page web-scraping (If that happens, It's still a case :P)
def dealWithMultiplePages(driver):
    next_selectorz = ["a.morelink", "li.next a", "a[rel='next']", "a.next", "[class*= 'next'] a",
        "[aria-label='Next page']", "button[aria-label='Next page']", ".pagination a:last-child"]

    for s in next_selectorz:
        try:
            btn = driver.find_element(By.CSS_SELECTOR, s)
            if btn.is_displayed() and btn.is_enabled():
                print("Next button found automatically :D")
                return btn
        except Exception:
            continue

    print("ERROR! Couldn't auto-detect the next button.")
    custom = input("Paste the Next button selector (or Enter to stop):\n> ").strip()

    if custom:
        try:
            btn = driver.find_element(By.CSS_SELECTOR, custom)
            return btn
        except Exception:
            print("That selector didn't work either :<")
            return None
    return None


# STEP CUATRO: Scraping
def ScrapeyTime(driver, container_selector, fields):
    recordz = []
    try:
        containers = driver.find_elements(By.CSS_SELECTOR, container_selector)
        print(f"Found {len(containers)} items to scrape :D")

        for c in containers:
            record = {}
            for field, info in fields.items():
                try:
                    val = extractFieldValue(c, info)
                    record[field] = val if val else "N/A"
                except Exception:
                    record[field] = "N/A"

            if is_meaningful_record(record):
                recordz.append(record)

    except Exception as e:
        print(f"Error during scraping = {e}")

    return recordz


# STEP CINCO: Saving data to CSV & JSON
def saveCSV(data, FileName):
    if not data:
        print("Nothing to save, it's empty :<")
        return

    allKeys = []
    for d in data:
        for key in d:
            if key not in allKeys:
                allKeys.append(key)

    with open(FileName, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=allKeys, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(data)

    print(f"CSV named {FileName} saved :>")


def saveJSON(data, FileName):
    if not data:
        print("Nothing here, hella empty :<")
        return

    with open(FileName, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

    print(f"JSON named {FileName} saved :>")


# STEP SEIS: Making main function that'll run all functions :>
def ignition():
    URL, datasetName, maxPagez = URL_fromUser()
    driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()))
    wait = WebDriverWait(driver, 15)

    driver.get(URL)
    driver.maximize_window()
    print("\nPage loaded — Webby is analyzing what to scrape...")
    time.sleep(2)

    container, fields = autoDetectSelectors(driver)
    if not container or not fields:
        print("No scraping plan — exiting.")
        driver.quit()
        return

    allRecords = []
    currPage = 1

    try:
        while currPage <= maxPagez:
            print(f"scraping {currPage} / {maxPagez} ...")

            try:
                wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, container)))
            except Exception:
                print("Container not found on this page, halting grind :<")
                break

            pageRecords = ScrapeyTime(driver, container, fields)
            allRecords.extend(pageRecords)
            print(f"Running total = {len(allRecords)} records so far :>")
            if currPage < maxPagez:
                nextBtn = dealWithMultiplePages(driver)
                if nextBtn:
                    driver.execute_script("arguments[0].click();", nextBtn)
                    currPage += 1
                    time.sleep(3)
                else:
                    print("No next button found, stopping here :|")
                    break
            else:
                break

    finally:
        driver.quit()

    if not allRecords:
        print("\nGot nothing :< Check your selectors and try again!")
        return

    for i, r in enumerate(allRecords, 1):
        r["id"] = i

    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M")
    slug = datasetName.lower().replace(" ", "_").replace(".", "_")
    csvFile = f"{slug}_{timestamp}.csv"
    jsonFile = f"{slug}_{timestamp}.json"

    print("Saving your data....")
    saveCSV(allRecords, csvFile)
    saveJSON(allRecords, jsonFile)

    print("*~*~*~*~*~*~*~*~*~*~*~*~*~*~*~*~*~*~*~*~*")
    for r in allRecords[:3]:
        for key, value in r.items():
            val_str = str(value)[:80] + "..." if len(str(value)) > 80 else str(value)
            print(f"  {key:<15} = {val_str}")
        print("*~*~*~*~*~*~*~*~*~*~*~*~*~*~*~*~*~*~*~*~*")
    print(f"ALL DONE!\nCSV ==> {csvFile} &\nJSON ==> {jsonFile}\n")


if __name__ == "__main__":
    ignition()
