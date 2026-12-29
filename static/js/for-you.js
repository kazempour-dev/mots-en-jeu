// « Pour toi », on the page of the levels. An ordinary script placed right after its section,
// so that the browser never draws the page without it first.
(() => {
  const section = document.querySelector("#for-you");
  const { level, topic, name } = window.memory.choice();
  const { weak, old } = window.memory.suggestions();
  const address = (values) => `${section.dataset.address}?${new URLSearchParams(values)}`;
  const mistakes = (count) => `${count} erreur${count > 1 ? "s" : ""}`;

  function show(name) {
    const part = section.querySelector(`[data-part="${name}"]`);
    part.hidden = false;
    section.hidden = false;
    return part;
  }

  if (level) {
    const link = show("resume").querySelector("a");
    link.href = address({ niveau: level, ...(topic && { theme: topic }) });
    link.querySelector("span").textContent = `${level} · ${name || "Tous les thèmes"}`;
  }

  const reasons = [
    ...weak.map((item) => [item, `Tu as eu ${mistakes(item.last.wrong)} dans ce thème.`]),
    ...old.map((item) => [item, `Tu n'as pas revu ce thème depuis ${item.age} jours.`]),
  ].slice(0, 3);
  if (reasons.length) {
    const list = show("review").querySelector("ul");
    for (const [item, reason] of reasons) {
      const link = document.createElement("a");
      link.href = address({ niveau: item.level, theme: item.topic });
      link.textContent = `${item.level} · ${item.name}`;
      const row = document.createElement("li");
      row.append(link, ` ${reason}`);
      list.append(row);
    }
  }

  // One practice has one level: the level of the first topic to review.
  const all = [...weak, ...old];
  const mixed = all.filter((item) => item.level === all[0].level).slice(0, 5);
  if (mixed.length > 1) {
    const form = show("mix").querySelector("form");
    form.elements.niveau.value = mixed[0].level;
    for (const item of mixed) {
      const field = document.createElement("input");
      Object.assign(field, { type: "hidden", name: "mix", value: item.topic });
      form.append(field);
    }
    form.querySelector("[data-names]").textContent = mixed.map((item) => item.name).join(", ");
  }
})();
