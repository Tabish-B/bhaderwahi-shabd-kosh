export function enhanceWriting(heading) {
    const writing = document.createElement("div");
    writing.className = "word-writing";
    heading.before(writing);
    const stage = document.createElement("div");
    stage.className = "stroke-stage";
    stage.setAttribute("aria-hidden", "true");
    writing.append(heading, stage);

    const replay = document.createElement("button");
    replay.type = "button";
    replay.className = "stroke-replay";
    replay.textContent = "Show brush strokes";
    writing.after(replay);

    let engine;
    let starting = false;
    async function play() {
        if (engine) {
            engine.restart();
            return;
        }
        if (starting) return;
        starting = true;
        try {
            const { TegakiEngine, tillana } = await import("./brush/engine.mjs");
            const word = heading.textContent.trim();
            engine = new TegakiEngine(stage, {
                text: word,
                font: tillana,
                color: "#ffdfc4",
                time: {
                    mode: "uncontrolled",
                    duration: Math.min(3.8, 1.15 + word.length * .18),
                    onTimeChange: (time) => {
                        if (time <= 0 || writing.classList.contains("is-writing") || !engine?.strokes.length) return;
                        writing.classList.add("is-writing");
                        replay.textContent = "Replay brush strokes";
                    },
                },
            });
        } catch {
            replay.hidden = true;
        }
    }

    replay.addEventListener("click", play);
    if (!matchMedia("(prefers-reduced-motion: reduce)").matches) play();
}

const heading = document.querySelector("[data-auto-writing]");
if (heading) enhanceWriting(heading);
