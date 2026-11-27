/* Confetti, on two screens: small, over the score, on the card of a question with a full score;
   big, falling over the whole screen, on the end screen from 60 up.

   The page marks the place with data-confetti="small" or "big" (_head.html, end.html). The confetti is drawn on a
   canvas over the page, which is removed when it ends; clicks pass through it. A student whose system asks for
   less motion (prefers-reduced-motion) sees no confetti. */

"use strict";

(function () {
  const COLORS = ["#236473", "#2E8696", "#4FA3B0", "#8DB3BB", "#C9A227", "#E9B949", "#D8E9EC"];
  const SIZES = {                      // how many pieces, how long (ms), and the size of a piece (px)
    small: { pieces: 55, life: 1100, min: 9, range: 6 },
    big: { pieces: 260, life: 2800, min: 11, range: 8 },
  };

  const place = document.querySelector("[data-confetti]");
  if (!place || window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
    return;
  }
  const kind = place.dataset.confetti === "big" ? "big" : "small";
  const size = SIZES[kind];

  const canvas = document.createElement("canvas");
  canvas.style.cssText = "position:fixed;inset:0;width:100%;height:100%;pointer-events:none;z-index:50";
  document.body.appendChild(canvas);
  const context = canvas.getContext("2d");
  const width = canvas.width = window.innerWidth;
  const height = canvas.height = window.innerHeight;

  // The small confetti bursts from the middle of the score; the big one falls from above the screen.
  const box = place.getBoundingClientRect();
  const origin = { x: box.left + box.width / 2, y: box.top + box.height / 2 };
  const pieces = [];
  for (let i = 0; i < size.pieces; i++) {
    const w = size.min + Math.random() * size.range;
    const piece = { w: w, h: w * (0.55 + Math.random() * 0.35), color: COLORS[i % COLORS.length],
                    turn: Math.random() * 6.28, spin: (Math.random() - 0.5) * 0.3 };
    if (kind === "big") {
      Object.assign(piece, { x: Math.random() * width, y: -20 - Math.random() * height * 0.6,
                             dx: (Math.random() - 0.5) * 1.6, dy: 2 + Math.random() * 3 });
    } else {
      const angle = Math.random() * 6.28;
      const speed = 2.5 + Math.random() * 5;
      Object.assign(piece, { x: origin.x, y: origin.y, dx: Math.cos(angle) * speed, dy: Math.sin(angle) * speed - 2.5 });
    }
    pieces.push(piece);
  }

  const start = performance.now();
  function frame(now) {
    const done = (now - start) / size.life;          // 0 at the start, 1 at the end
    context.clearRect(0, 0, width, height);
    context.globalAlpha = Math.max(0, 1 - done * done);
    for (const piece of pieces) {
      piece.x += piece.dx;
      piece.y += piece.dy;
      piece.dy += kind === "big" ? 0.02 : 0.12;     // the small burst falls back faster
      piece.turn += piece.spin;
      context.save();
      context.translate(piece.x, piece.y);
      context.rotate(piece.turn);
      context.fillStyle = piece.color;
      context.fillRect(-piece.w / 2, -piece.h / 2, piece.w, piece.h);
      context.restore();
    }
    if (done < 1) {
      requestAnimationFrame(frame);
    } else {
      canvas.remove();
    }
  }
  requestAnimationFrame(frame);
}());
