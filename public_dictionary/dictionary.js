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

function appendMeaning(parent, title, text, lang) {
    parent.append(element("h2", { text: title }));
    for (const line of text.split("\n")) {
        if (line.trim()) parent.append(element("p", { text: line, lang }));
    }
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
    header.append(element("h1", { text: entry.headword, lang: "bhd-Deva" }));
    appendSpelling(header, entry);
    if (entry.ipa) header.append(element("p", { text: entry.ipa, className: "ipa" }));
    if (entry.part_of_speech) header.append(element("span", { text: entry.part_of_speech, className: "tag" }));

    const body = element("div", { className: "entry-body" });
    const meanings = element("section");
    appendMeaning(meanings, "Hindi meaning", entry.meaning_hi || "Meaning pending review.", entry.meaning_hi ? "hi" : "en");
    if (entry.meaning_en) appendMeaning(meanings, "English meaning", entry.meaning_en, "en");
    if (entry.variants) appendMeaning(meanings, "Variants", entry.variants, "bhd-Deva");
    body.append(meanings);
    wordPage.replaceChildren(header, body);
}

function wordCard(entry) {
    const item = element("li");
    const link = element("a", { className: "word-card" });
    link.href = `word.html?id=${entry.id}`;
    const title = element("span", { className: "word-title" });
    const arrow = element("span", { text: "↗" });
    arrow.setAttribute("aria-hidden", "true");
    title.append(element("span", { text: entry.headword, lang: "bhd-Deva" }), arrow);
    link.append(title);
    appendSpelling(link, entry);
    if (entry.ipa) link.append(element("span", { text: entry.ipa, className: "ipa" }));
    if (entry.meaning_hi) link.append(element("span", { text: entry.meaning_hi.slice(0, 110), lang: "hi" }));
    item.append(link);
    return item;
}

function showList(entries) {
    const rawQuery = (parameters.get("q") || "").slice(0, 150);
    document.querySelector("#search").value = rawQuery;
    const query = rawQuery.trim().normalize("NFC").toLowerCase();
    const matches = query ? entries.filter((entry) =>
        [entry.headword, entry.ipa, entry.meaning_hi, entry.meaning_en, entry.variants]
            .some((value) => value?.normalize("NFC").toLowerCase().includes(query))
    ) : entries;

    const pageSize = 24;
    const pages = Math.max(1, Math.ceil(matches.length / pageSize));
    const requestedPage = Number.parseInt(parameters.get("page"), 10) || 1;
    const page = Math.min(Math.max(1, requestedPage), pages);
    const start = (page - 1) * pageSize;
    status.textContent = query ? `${matches.length.toLocaleString()} results` : `${matches.length.toLocaleString()} word forms`;

    wordList.append(...matches.slice(start, start + pageSize).map(wordCard));
    if (!matches.length) wordList.append(element("li", { text: "No matching words.", className: "empty" }));

    const navigation = document.querySelector("#pagination");
    function addPage(text, number) {
        const link = element("a", { text });
        const search = new URLSearchParams({ page: number });
        if (rawQuery) search.set("q", rawQuery);
        link.href = `?${search}#browse`;
        navigation.append(link);
    }
    if (page > 1) addPage("Previous", page - 1);
    if (pages > 1) navigation.append(element("span", { text: `Page ${page} of ${pages}` }));
    if (page < pages) addPage("Next", page + 1);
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
