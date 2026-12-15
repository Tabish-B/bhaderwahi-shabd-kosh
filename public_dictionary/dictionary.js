const parameters = new URLSearchParams(location.search);
const wordPage = document.querySelector("#word");
const wordList = document.querySelector("#words");
const status = document.querySelector("#status");
const spellings = {
    standard: "Standard Devanagari",
    dialect: "Non-standard Devanagari",
};

function element(tag, { text, className, lang } = {}) {
    const result = document.createElement(tag);
    if (text) result.textContent = text;
    if (className) result.className = className;
    if (lang) result.lang = lang;
    return result;
}

function appendSpelling(parent, entry) {
    if (spellings[entry.spelling]) {
        parent.append(element("span", { text: spellings[entry.spelling], className: "tag" }));
    }
}

function displayIpa(ipa) {
    const value = ipa?.trim() || "";
    return value && !/^(?:\[.*\]|\/.*\/)$/su.test(value) ? `[${value}]` : value;
}

function entryPanel(title, text, lang) {
    const panel = element("section", { className: "meaning-panel" });
    panel.append(element("h2", { text: title }));
    for (const line of text.split("\n")) {
        if (line.trim()) panel.append(element("p", { text: line, lang }));
    }
    return panel;
}

function showWord(entries) {
    const id = Number(parameters.get("id"));
    const entry = entries.find((word) => word.id === id);
    if (!entry) {
        wordPage.textContent = "Word not found.";
        return;
    }

    document.title = `${entry.headword} | Bhaderwahi Shabd Kosh`;
    const header = element("header", { className: "entry-header" });
    appendSpelling(header, entry);
    const heading = element("h1", { text: entry.headword, lang: "bhd-Deva" });
    header.append(heading);
    const transcription = element("p", { className: "pronunciation-ipa" });
    transcription.append(element("span", { text: "IPA" }), element("span", {
        text: displayIpa(entry.ipa) || "Pending review",
        className: entry.ipa ? "ipa" : "subtle",
    }));
    header.append(transcription);
    if (entry.part_of_speech) header.append(element("span", { text: entry.part_of_speech, className: "tag" }));

    if (entry.voice === `${entry.id}.mp3`) {
        const pronunciation = element("div", { className: "pronunciation" });
        const audio = element("audio");
        audio.controls = true;
        audio.preload = "none";
        audio.src = `voices/${entry.voice}`;
        audio.setAttribute("aria-label", "Word pronunciation");
        pronunciation.append(element("span", { text: "Pronunciation" }), audio);
        header.append(pronunciation);
    }

    const body = element("div", { className: "entry-body" });
    body.append(entryPanel("Hindi meaning", entry.meaning_hi || "Meaning pending review.", entry.meaning_hi ? "hi" : "en"));
    if (entry.meaning_en) body.append(entryPanel("English meaning", entry.meaning_en, "en"));
    if (entry.variants) body.append(entryPanel("Spelling variants", entry.variants, "bhd-Deva"));
    const brush = element("section", { className: "brush-study" });
    brush.hidden = true;
    brush.dataset.brushWord = entry.headword;
    brush.setAttribute("aria-labelledby", "brush-title");
    const brushTitle = element("h2", { text: "Brush strokes" });
    brushTitle.id = "brush-title";
    brush.append(brushTitle);
    wordPage.replaceChildren(header, body, brush);
    import("./word-strokes.js").catch(() => {});
}

function wordCard(entry) {
    const item = element("li");
    const link = element("a", { className: "word-card" });
    link.href = `word.html?id=${entry.id}`;
    const title = element("span", { className: "word-title" });
    const arrow = element("span", { text: "→", className: "word-arrow" });
    arrow.setAttribute("aria-hidden", "true");
    title.append(element("span", { text: entry.headword, lang: "bhd-Deva" }), arrow);
    link.append(title);
    link.append(element("span", { text: displayIpa(entry.ipa) || "IPA pending", className: "word-ipa" }));
    const meaning = entry.meaning_hi || entry.meaning_en;
    if (meaning) link.append(element("span", {
        text: meaning.length > 110 ? `${meaning.slice(0, 109)}…` : meaning,
        className: "word-meaning",
        lang: entry.meaning_hi ? "hi" : "en",
    }));
    if (entry.spelling === "dialect") appendSpelling(link, entry);
    item.append(link);
    return item;
}

const initials = "अ आ इ ई उ ऊ ऋ ए ऐ ओ औ अं अः क ख ग घ ङ च छ ज झ ञ ट ठ ड ढ ण त थ द ध न प फ ब भ म य र ल व श ष स ह ळ क्ष त्र श्र ज्ञ".split(" ");
const matras = "ा ि ी ु ू ृ ॄ ॅ ॉ े ै ो ौ ं ँ ः".split(" ");
const initialOrder = new Map(initials.map((letter, index) => [letter, index]));
const collator = new Intl.Collator("hi");

function initialOf(word) {
    const base = word.normalize("NFD").replace(/[\u093c\u200c\u200d]/g, "");
    return [3, 2, 1].map((length) => base.slice(0, length)).find((letter) => initialOrder.has(letter));
}

function showList(entries) {
    const rawQuery = (parameters.get("q") || "").slice(0, 150);
    document.querySelector("#search").value = rawQuery;
    const query = rawQuery.trim().normalize("NFC").toLowerCase();
    const letter = initials.includes(parameters.get("letter")) ? parameters.get("letter") : "";
    const matra = matras.includes(parameters.get("matra")) ? parameters.get("matra") : "";
    const order = parameters.get("order") === "desc" ? "desc" : "asc";
    const filters = document.querySelector("#filters");

    function fillSelect(name, values, selected, prefix = "") {
        const select = filters.elements.namedItem(name);
        for (const value of values) {
            const option = element("option", { text: prefix + value, lang: "hi" });
            option.value = value;
            select.append(option);
        }
        select.value = selected;
    }
    fillSelect("letter", initials, letter);
    fillSelect("matra", matras, matra, "◌");
    filters.elements.namedItem("order").value = order;
    const alphabet = document.querySelector("#alphabet-links");
    for (const initial of ["", ...initials]) {
        const link = element("a", { text: initial || "All", lang: initial ? "hi" : undefined });
        const search = new URLSearchParams();
        if (rawQuery) search.set("q", rawQuery);
        if (matra) search.set("matra", matra);
        if (order === "desc") search.set("order", order);
        if (initial) search.set("letter", initial);
        link.href = `?${search}#browse`;
        if (initial === letter) link.setAttribute("aria-current", "true");
        alphabet.append(link);
    }
    alphabet.parentElement.hidden = false;
    for (const [form, fields] of [
        [document.querySelector(".search"), { letter, matra, order }],
        [filters, { q: rawQuery }],
    ]) {
        for (const [name, value] of Object.entries(fields)) {
            if (!value) continue;
            const input = element("input");
            Object.assign(input, { type: "hidden", name, value });
            form.append(input);
        }
    }

    const activeFilters = document.querySelector("#active-filters");
    const selected = [
        ["q", rawQuery && `“${rawQuery}”`, "Remove search for"],
        ["letter", letter && `Starts with ${letter}`, "Remove filter"],
        ["matra", matra && `Contains ◌${matra}`, "Remove filter"],
        ["order", order === "desc" && "ज्ञ → अ", "Reset sort"],
    ].filter(([, text]) => text);
    for (const [key, text, label] of selected) {
        const item = element("li");
        const link = element("a");
        const current = new URLSearchParams(parameters);
        current.delete(key);
        current.delete("page");
        link.href = `?${current}#browse`;
        const mark = element("span", { text: "×" });
        mark.setAttribute("aria-hidden", "true");
        link.append(element("span", { text: `${label} `, className: "sr-only" }), document.createTextNode(text), mark);
        item.append(link);
        activeFilters.append(item);
    }
    activeFilters.hidden = document.querySelector("#clear-filters").hidden = !selected.length;

    const matches = entries.map((entry) => ({ entry, initial: initialOf(entry.headword) }))
        .filter(({ entry, initial }) =>
            (!letter || initial === letter) && (!matra || entry.headword.includes(matra)) &&
            (!query || [entry.headword, entry.ipa, entry.meaning_hi, entry.meaning_en, entry.variants]
                .some((value) => value?.normalize("NFC").toLowerCase().includes(query))))
        .sort((a, b) => {
            const alphabet = (initialOrder.get(a.initial) ?? initials.length) -
                (initialOrder.get(b.initial) ?? initials.length);
            return (alphabet || collator.compare(a.entry.headword, b.entry.headword)) *
                (order === "desc" ? -1 : 1);
        })
        .map(({ entry }) => entry);

    const pageSize = 32;
    const pages = Math.max(1, Math.ceil(matches.length / pageSize));
    const requestedPage = Number.parseInt(parameters.get("page"), 10) || 1;
    const page = Math.min(Math.max(1, requestedPage), pages);
    const start = (page - 1) * pageSize;
    status.textContent = query || letter || matra ? `${matches.length.toLocaleString()} results` : `${matches.length.toLocaleString()} word forms`;

    wordList.append(...matches.slice(start, start + pageSize).map(wordCard));
    if (!matches.length) {
        const empty = element("li", { className: "empty" });
        const reset = element("a", { text: "Browse all words" });
        reset.href = "./#browse";
        empty.append(
            element("h3", { text: "No matching words" }),
            element("p", { text: "Try a different spelling or clear the filters." }),
            reset,
        );
        wordList.append(empty);
    }

    const navigation = document.querySelector("#pagination");
    const pageFilters = { q: rawQuery, letter, matra, order: order === "desc" ? order : "" };
    function pageHref(number) {
        const search = new URLSearchParams({ page: number });
        for (const [name, value] of Object.entries(pageFilters)) {
            if (value) search.set(name, value);
        }
        return `?${search}#browse`;
    }
    function pageControl(text, symbol, number, direction) {
        const available = number >= 1 && number <= pages;
        const control = element(available ? "a" : "span", {
            className: available ? "page-control" : "page-control is-disabled",
        });
        const arrow = element("span", { text: symbol });
        arrow.setAttribute("aria-hidden", "true");
        const label = element("span", { text, className: "page-direction" });
        control.append(...(direction === "prev" ? [arrow, label] : [label, arrow]));
        control.setAttribute("aria-label", `${text} page`);
        if (available) {
            control.rel = direction;
            control.href = pageHref(number);
        } else {
            control.setAttribute("aria-disabled", "true");
        }
        return control;
    }
    if (pages > 1) {
        const links = element("div", { className: "page-links" });
        links.append(pageControl("Previous", "←", page - 1, "prev"));
        const first = Math.min(Math.max(1, page - 2), Math.max(1, pages - 4));
        const lastVisible = Math.min(first + 4, pages);
        for (let number = first; number <= lastVisible; number++) {
            const current = number === page;
            const control = element(current ? "span" : "a", {
                text: String(number), className: "page-control page-number",
            });
            control.setAttribute("aria-label", current ? `Page ${number} of ${pages}` : `Page ${number}`);
            if (current) control.setAttribute("aria-current", "page");
            else control.href = pageHref(number);
            links.append(control);
        }
        if (lastVisible < pages) {
            if (lastVisible + 1 < pages) {
                const gap = element("span", { text: "…", className: "page-ellipsis" });
                gap.setAttribute("aria-hidden", "true");
                links.append(gap);
            }
            const last = element("a", { text: String(pages), className: "page-control page-number" });
            last.href = pageHref(pages);
            last.setAttribute("aria-label", `Last page, ${pages}`);
            links.append(last);
        }
        links.append(pageControl("Next", "→", page + 1, "next"));
        const jump = element("form", { className: "page-jump" });
        jump.action = "#browse";
        jump.setAttribute("aria-label", "Jump to page");
        const label = element("label", { text: "Jump to page" });
        label.htmlFor = "page-number";
        const pageInput = element("input");
        Object.assign(pageInput, { id: "page-number", type: "number", name: "page", inputMode: "numeric",
            min: 1, max: pages, value: page, required: true });
        const submit = element("button", { text: "Go" });
        submit.type = "submit";
        for (const [name, value] of Object.entries(pageFilters)) {
            if (!value) continue;
            const input = element("input");
            Object.assign(input, { type: "hidden", name, value });
            jump.append(input);
        }
        jump.append(label, pageInput, submit);
        navigation.append(links, jump);
        navigation.hidden = false;
    }
}

fetch("words.json")
    .then((response) => {
        if (!response.ok) throw new Error("Dictionary data unavailable");
        return response.json();
    })
    .then(wordPage ? showWord : showList)
    .catch(() => {
        (wordPage || status).textContent = "Dictionary data is unavailable. Reload to try again.";
    });
