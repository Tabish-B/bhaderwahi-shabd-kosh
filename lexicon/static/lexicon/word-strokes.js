function enhanceWriting(panel) {
    const word = panel.dataset.brushWord.trim();
    // Force the font to draw a visible final halant instead of a half form.
    const finalHalant = /\u094d[\u200c\u200d]?$/u;
    const traceWord = word.replace(finalHalant, "\u094d\u200c");
    const stage = document.createElement("div");
    stage.className = "stroke-stage";
    if (finalHalant.test(word)) stage.classList.add("has-final-halant");
    stage.setAttribute("aria-hidden", "true");
    const guide = document.createElement("div");
    guide.className = "stroke-guide";
    guide.textContent = word;
    stage.append(guide);

    const replay = document.createElement("button");
    replay.type = "button";
    replay.className = "stroke-replay";
    replay.textContent = "Show brush strokes";
    panel.append(replay, stage);
    panel.hidden = false;

    let engine;
    let starting = false;
    async function play() {
        if (engine) {
            stage.classList.remove("is-complete");
            engine.restart();
            return;
        }
        if (starting) return;
        starting = true;
        try {
            const { TegakiEngine, tillana } = await import("./brush/engine.mjs");
            stage.replaceChildren();
            engine = new TegakiEngine(stage, {
                text: traceWord,
                font: tillana,
                color: "#252b43",
                fallbackFont: '"Tiro Devanagari", serif',
                quality: { clipText: 2 },
                time: {
                    mode: "uncontrolled",
                    duration: Math.min(3.8, 1.15 + word.length * .18),
                },
                onComplete: () => stage.classList.add("is-complete"),
            });
            replay.textContent = "Replay brush strokes";
        } catch {
            stage.replaceChildren(guide);
            stage.classList.add("is-complete");
            replay.hidden = true;
        }
    }

    replay.addEventListener("click", play);
    if ("IntersectionObserver" in window && !matchMedia("(prefers-reduced-motion: reduce)").matches) {
        const observer = new IntersectionObserver(([entry]) => {
            if (!entry.isIntersecting) return;
            observer.disconnect();
            if (!matchMedia("(prefers-reduced-motion: reduce)").matches) play();
        }, { threshold: .2 });
        observer.observe(panel);
    }
}

const panel = document.querySelector("[data-brush-word]");
if (panel) enhanceWriting(panel);
