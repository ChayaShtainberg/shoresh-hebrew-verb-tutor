/* The card screen: a soft shadow above "לשאלה הבאה" while it floats at the bottom of the screen.

   The button's strip is "sticky" (style.css): while the end of the card is below the screen, it stays at the
   bottom of the screen, over the card; at the end of the card it stands in its own place. Only while it floats
   does it get the class "floating", whose shadow shows that the card goes on under it. */

"use strict";

(function () {
  const strip = document.querySelector(".card-actions");
  const sheet = document.querySelector(".sheet");

  // The strip floats while the bottom of the white sheet is below the bottom of the screen.
  function update() {
    const floating = sheet.getBoundingClientRect().bottom > window.innerHeight + 1;
    strip.classList.toggle("floating", floating);
  }

  window.addEventListener("scroll", update, { passive: true });
  window.addEventListener("resize", update);
  update();
}());
