(() => {
  const times = [...document.querySelectorAll('.interview-relative')];
  const dateParts = value => new Intl.DateTimeFormat('en-CA', {timeZone:'Europe/Dublin', year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(value);
  const dayNumber = value => {const parts=Object.fromEntries(dateParts(value).map(p=>[p.type,p.value])); return Date.UTC(+parts.year,+parts.month-1,+parts.day)/86400000;};
  function update() {
    const now = new Date();
    for (const time of times) {
      const date = new Date(time.dateTime), minutes = Math.ceil((date-now)/60000);
      if (!Number.isFinite(minutes)) continue;
      const days = dayNumber(date)-dayNumber(now);
      let label;
      if (minutes < -60) label = 'Scheduled time has passed';
      else if (minutes <= 0) label = 'Starting now / in progress';
      else if (minutes === 1) label = 'In less than a minute';
      else if (minutes < 60) label = `In ${minutes} minutes`;
      else if (days === 1) label = 'Tomorrow';
      else if (days > 1) label = `In ${days} days`;
      else { const hours=Math.floor(minutes/60), remainder=minutes%60; label=`Today · in ${hours} ${hours===1?'hour':'hours'}${remainder?` ${remainder} min`:''}`; }
      time.textContent = label;
    }
  }
  update();
  if (times.length) setInterval(update, 30000);
})();

(() => {
  const carousel = document.querySelector(".interview-carousel");
  if (!carousel) return;

  const list = carousel.querySelector(".interview-cards");
  const cards = [...list.querySelectorAll(".interview-card")];
  const previous = carousel.querySelector("[data-interview-previous]");
  const next = carousel.querySelector("[data-interview-next]");
  const narrow = matchMedia("(max-width: 950px)");
  const maxScroll = () => list.scrollWidth - list.clientWidth;

  const updateArrows = () => {
    previous.setAttribute("aria-disabled", list.scrollLeft <= 1);
    next.setAttribute("aria-disabled", list.scrollLeft >= maxScroll() - 1);
  };

  const updateLayout = () => {
    const scrollable = cards.length > (narrow.matches ? 1 : 3);
    carousel.classList.toggle("is-scrollable", scrollable);
    previous.hidden = next.hidden = !scrollable;
    updateArrows();
  };

  const move = (button, direction) => {
    if (button.getAttribute("aria-disabled") === "true") return;
    const cardStep = cards[1].getBoundingClientRect().left - cards[0].getBoundingClientRect().left;
    const firstVisible = Math.round(list.scrollLeft / cardStep);
    list.scrollTo({left: (firstVisible + direction) * cardStep});
  };

  previous.addEventListener("click", () => move(previous, -1));
  next.addEventListener("click", () => move(next, 1));
  list.addEventListener("scroll", updateArrows, {passive: true});
  narrow.addEventListener("change", updateLayout);
  new ResizeObserver(updateArrows).observe(list);
  updateLayout();
})();
