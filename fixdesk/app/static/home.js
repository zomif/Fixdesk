// Review wheel: the cards sit on the rim of a big invisible wheel. Scrolling turns the wheel,
// so the next card swings in along an arc while the previous one swings out. One is visible at a time.
(() => {
  const sec = document.getElementById('reviews');
  if (!sec || matchMedia('(prefers-reduced-motion: reduce)').matches) return; // reduced motion: plain stacked cards
  const stage = sec.querySelector('.reviews-stage'), wheel = sec.querySelector('.wheel');
  const cards = [...sec.querySelectorAll('.review-card')], dots = [...sec.querySelectorAll('.reviews-dot')];
  const STEP = 26, n = cards.length; // degrees between cards (keep in sync with --step in CSS)
  sec.classList.add('wheel-on');
  cards.forEach((c, i) => c.style.setProperty('--i', i));
  let cur = 0, target = 0, raf = 0;

  const range = () => Math.max(1, sec.offsetHeight - stage.offsetHeight);
  const stickTop = () => parseFloat(getComputedStyle(stage).top) || 0; // where the stage pins, from the viewport top
  const measure = () => { target = Math.min(1, Math.max(0, (stickTop() - sec.getBoundingClientRect().top) / range())) * (n - 1); };
  function draw() {
    wheel.style.transform = `rotate(${-cur * STEP}deg)`;
    cards.forEach((c, i) => {
      const o = Math.max(0, 1 - Math.abs(i - cur) / 0.65);
      c.style.opacity = o.toFixed(3);
      c.style.visibility = o < 0.02 ? 'hidden' : 'visible';
      c.setAttribute('aria-hidden', o < 0.5 ? 'true' : 'false');
    });
    const active = Math.round(cur);
    dots.forEach((d, i) => d.classList.toggle('active', i === active));
  }
  function tick() {
    measure();
    cur += (target - cur) * 0.14; // ease toward the scroll position for a smooth turn
    if (Math.abs(target - cur) < 0.002) cur = target;
    draw();
    raf = cur !== target ? requestAnimationFrame(tick) : 0;
  }
  const kick = () => { if (!raf) raf = requestAnimationFrame(tick); };
  addEventListener('scroll', kick, { passive: true });
  addEventListener('resize', kick);
  dots.forEach((d, i) => d.addEventListener('click', () =>
    scrollTo({ top: sec.getBoundingClientRect().top + scrollY - stickTop() + range() * (i / (n - 1)), behavior: 'smooth' })));
  kick();
})();
