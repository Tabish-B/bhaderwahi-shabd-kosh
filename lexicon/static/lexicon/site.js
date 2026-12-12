let playing;

document.addEventListener("click", (event) => {
    const button = event.target.closest("[data-clip]");
    if (button) {
        if (playing) playing.pause();
        const player = document.createElement("audio");
        player.controls = true;
        player.setAttribute("aria-label", button.textContent.trim());
        player.src = button.dataset.clip;
        const status = document.createElement("span");
        status.className = "audio-status";
        status.setAttribute("role", "status");
        player.addEventListener("error", () => {
            status.textContent = "This audio clip is unavailable.";
        });
        player.addEventListener("play", () => {
            if (playing && playing !== player) playing.pause();
            playing = player;
        });
        button.replaceWith(player, status);
        player.play().catch(() => {
            if (!player.error) status.textContent = "Select play to listen.";
        });
    }
    const match = event.target.closest("[data-entry]");
    if (match && !event.ctrlKey && !event.metaKey && !event.shiftKey && !event.altKey) {
        const field = document.querySelector("#id_entry_id");
        if (field) {
            event.preventDefault();
            field.value = match.dataset.entry;
            field.focus();
        }
    }
});

const source = document.querySelector("#id_eaf");
if (source) {
    const ipaSource = document.querySelector("#id_ipa_eaf");
    const status = document.querySelector("#tier-status");

    const tierNames = async (file) => {
        if (!file || file.size > 20 * 1024 * 1024) return [];
        const documentXml = new DOMParser().parseFromString(await file.text(), "application/xml");
        return Array.from(documentXml.getElementsByTagName("TIER"))
            .map((tier) => tier.getAttribute("TIER_ID"))
            .filter(Boolean);
    };

    const updateTiers = async () => {
        const file = source.files[0];
        const ipaFile = ipaSource.files[0];
        const mainList = document.querySelector("#eaf-tiers");
        const ipaList = document.querySelector("#ipa-tiers");
        mainList.replaceChildren();
        ipaList.replaceChildren();
        status.textContent = "";
        try {
            const mainNames = await tierNames(file);
            const ipaNames = ipaFile ? await tierNames(ipaFile) : mainNames;
            if (file !== source.files[0] || ipaFile !== ipaSource.files[0]) return;
            for (const name of mainNames) mainList.append(new Option(name, name));
            for (const name of ipaNames) ipaList.append(new Option(name, name));
            const mainSummary = file ? "Main file tiers: " + (mainNames.join(", ") || "none found") + "." : "";
            const ipaSummary = ipaFile ? "IPA file tiers: " + (ipaNames.join(", ") || "none found") + "." : "";
            status.textContent = [mainSummary, ipaSummary].filter(Boolean).join(" ");
        } catch {
            status.textContent = "Tiers could not be listed. You can enter their exact names manually.";
        }
    };
    source.addEventListener("change", updateTiers);
    ipaSource.addEventListener("change", updateTiers);

    const preset = document.querySelector("#id_preset");
    const tierFields = ["#id_devanagari", "#id_ipa", "#id_word_aligned"].map((id) => document.querySelector(id));
    const toggle = () => {
        for (const field of tierFields) field.disabled = Boolean(preset.value);
    };
    preset.addEventListener("change", toggle);
    toggle();
}
