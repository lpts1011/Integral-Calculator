// Keep the active sheet at the original storage keys so older saves still open.
// Only the browser session keeps undo stacks and transient line IDs.
const get = id => document.getElementById(id);

export class Workbook {
  constructor(saved, sheet, graph, list, changed) {
    Object.assign(this, {sheet, graph, list, changed});
    this.entries = Array.isArray(saved?.others)
      ? saved.others.filter(e => typeof e?.name === "string" && Array.isArray(e.sheet?.lines))
        .map(({name, sheet, view}) => ({name, sheet, view})) : [];
    this.active = {name:typeof saved?.name === "string" ? saved.name : "Sheet 1"};
    this.entries.splice(saved?.position ?? 0, 0, this.active);
    this.select = get("sheet-list");
    this.select.onchange = () => this.open(this.entries[this.select.selectedIndex]);
    get("add-sheet").onclick = () => {
      let n = 1;
      while (this.entries.some(e => e.name === "Sheet " + n)) n++;
      const entry = {name:"Sheet " + n};
      this.entries.push(entry);
      this.open(entry);
    };
    get("rename-sheet").onclick = () => this.ask(false);
    get("delete-sheet").onclick = () => this.ask(true);
    this.refresh();
  }

  contents() {
    const {active, entries, sheet, graph} = this;
    const others = entries.filter(e => e !== active).map(({name,sheet,view}) => ({name,sheet,view}));
    return {sheet, view:graph.view, name:active.name, position:entries.indexOf(active), others};
  }

  refresh() {
    this.select.replaceChildren(...this.entries.map(e => new Option(e.name)));
    this.select.selectedIndex = this.entries.indexOf(this.active);
    this.select.title = this.active.name;
    get("delete-sheet").disabled = this.entries.length === 1;
  }

  open(entry) {
    if (!entry || entry === this.active) return;
    const {sheet, graph} = this;
    this.list.settle();
    Object.assign(this.active, {session:sheet.park(), sheet:sheet.toJSON(), view:{...graph.view}});
    this.active = entry;
    graph.marked = null;
    graph.show(entry.view);
    sheet.switchTo(entry);
    this.refresh();
    this.changed();
  }

  ask(remove) {
    const dialog = get("sheet-dialog"), field = get("sheet-name");
    get("sheet-title").textContent = remove ? "Delete Sheet" : "Rename Sheet";
    get("sheet-question").textContent = remove
      ? 'Delete “' + this.active.name + '” and all its lines? This cannot be undone.' : "Sheet name";
    field.value = this.active.name;
    field.hidden = remove;
    field.setCustomValidity("");
    field.oninput = () => field.setCustomValidity("");
    get("sheet-ok").textContent = remove ? "Delete" : "Rename";
    dialog.querySelector("form").onsubmit = event => {
      if (event.submitter?.value !== "ok") return;
      const name = field.value.trim();
      if (!remove && (!name || this.entries.some(e => e !== this.active && e.name === name))) {
        event.preventDefault();
        field.setCustomValidity(name ? "That name is already in use." : "Enter a sheet name.");
        field.reportValidity();
      }
    };
    dialog.returnValue = "";
    dialog.onclose = () => {
      if (dialog.returnValue !== "ok") return;
      if (remove) {
        const i = this.entries.indexOf(this.active);
        this.entries.splice(i, 1);
        this.open(this.entries[i] ?? this.entries[i-1]);
      } else {
        this.active.name = field.value.trim();
        this.refresh();
        this.changed();
      }
    };
    dialog.showModal();
    if (remove) dialog.querySelector('[value="cancel"]').focus();
    else field.select();
  }
}
