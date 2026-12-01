/** Scroll to a chart once it is on screen, and briefly outline it so the eye finds it. */
export function showChart(id: string) {
  window.setTimeout(() => {
    const element = document.getElementById(`chart-${id}`);
    if (!element) return;
    element.scrollIntoView({ behavior: "smooth", block: "start" });
    element.setAttribute("data-flash", "");
    window.setTimeout(() => element.removeAttribute("data-flash"), 1600);
  }, 50);
}
