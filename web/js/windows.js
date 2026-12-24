// Small windows that stay open beside the page, moved by their title bar.
export class FloatingWindow {
  constructor(element) {
    this.element = element;
    const title = element.querySelector(".titlebar");
    const close = document.createElement("button");
    close.type = "button";
    close.className = "button caption";
    close.textContent = "×";
    close.setAttribute("aria-label", "Close");
    close.addEventListener("click", () => this.close());
    title.append(close);
    // A click must not take the caret out of the formula, except into a text box.
    element.addEventListener("mousedown", (event) => {
      if (!event.target.closest("input")) event.preventDefault();
    });
    element.addEventListener("keydown", (event) => { if (event.key === "Escape") this.close(); });
    title.addEventListener("pointerdown", (event) => this.#move(event, title));
  }

  get isOpen() {
    return this.element.open;
  }

  toggle() {
    if (this.isOpen) this.close();
    else this.open();
  }

  // show() would take the focus from the formula; the attribute alone does not.
  open() {
    this.element.setAttribute("open", "");
    const {style, offsetWidth, offsetHeight} = this.element;
    if (!style.left) {
      style.left = `${Math.max(8, Math.round((innerWidth - offsetWidth) / 2))}px`;
      style.top = `${Math.max(8, Math.round((innerHeight - offsetHeight) / 2))}px`;
    }
  }

  close() {
    this.element.removeAttribute("open");
  }

  #move(event, title) {
    if (event.target.closest("button")) return;
    const {offsetLeft, offsetTop, offsetWidth} = this.element;
    title.setPointerCapture(event.pointerId);
    const follow = (now) => {
      const left = offsetLeft + now.clientX - event.clientX;
      const top = offsetTop + now.clientY - event.clientY;
      // The title bar always stays within reach.
      this.element.style.left = `${Math.min(innerWidth - 60, Math.max(60 - offsetWidth, left))}px`;
      this.element.style.top = `${Math.min(innerHeight - 30, Math.max(0, top))}px`;
    };
    title.addEventListener("pointermove", follow);
    title.addEventListener("lostpointercapture",
      () => title.removeEventListener("pointermove", follow), {once: true});
  }
}
